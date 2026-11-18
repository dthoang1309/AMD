"""Local-only resilience checks. Restarts ClearDoc's processing worker and uses disposable test documents."""

import json
import subprocess
import time
from uuid import uuid4

import httpx
import pymupdf

from smoke_test import BASE_URL, wait


def docker(*arguments, code=None):
    result = subprocess.run(["docker", "compose", *arguments], input=code, capture_output=True, text=True, check=True)
    return result.stdout.strip()


def main():
    with httpx.Client(base_url=BASE_URL, headers={"Origin": BASE_URL}, timeout=30) as client:
        client.get("/api/session").raise_for_status()
        with pymupdf.open() as pdf:
            for index in range(30):
                page = pdf.new_page()
                page.insert_text((40, 70), f"Recovery test page {index + 1}")
            source = pdf.tobytes()
        response = client.post("/api/documents", files={"file": ("recovery.pdf", source, "application/pdf")})
        response.raise_for_status()
        document = response.json()
        response = client.post("/api/jobs", json={"document_id": document["id"], "request_id": str(uuid4()), "settings": {"text": "RECOVERY TEST"}})
        response.raise_for_status()
        identifier = response.json()["id"]
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            status = client.get(f"/api/jobs/{identifier}").json()["status"]
            if status == "PROCESSING":
                break
            if status not in ("QUEUED", "PROCESSING"):
                raise AssertionError("Processing finished before the interruption; rerun the test")
            time.sleep(.2)
        else:
            raise AssertionError("Worker never started")
        try:
            docker("kill", "-s", "SIGKILL", "processing")
        finally:
            docker("start", "processing")
        job = wait(client, identifier, timeout=120)
        assert job["status"] == "COMPLETED", job
        result = client.get(job["download_url"])
        result.raise_for_status()
        with pymupdf.open(stream=result.content) as processed:
            assert len(processed) == 30
            assert all("RECOVERY TEST" in page.get_text() for page in processed)

        replay_code = f"""
from common.db import connect
from common.broker import connection, topology, publish
with connect() as db:
    payload = db.execute("SELECT payload FROM outbox WHERE payload->>'job_id'=%s AND queue='processing'", ({identifier!r},)).fetchone()['payload']
with connection() as rabbit:
    channel = rabbit.channel()
    topology(channel)
    publish(channel, 'processing', payload)
    publish(channel, 'processing', payload)
print('Duplicate messages published')
"""
        docker("exec", "-T", "job", "python", "-", code=replay_code)
        time.sleep(3)
        count_code = f"""
from common.db import connect
with connect() as db:
    receipts = db.execute('SELECT count(*) AS n FROM receipts WHERE job_id=%s', ({identifier!r},)).fetchone()['n']
    events = db.execute("SELECT count(*) AS n FROM outbox WHERE payload->>'job_id'=%s AND payload->>'type'='ProcessingCompleted'", ({identifier!r},)).fetchone()['n']
print(receipts, events)
"""
        assert docker("exec", "-T", "processing", "python", "-", code=count_code) == "1 1"
        assert client.get(f"/api/jobs/{identifier}").json()["status"] == "COMPLETED"

        cleanup_code = f"""
from common.db import connect
from services.cleanup import sweep
from common import storage
from botocore.exceptions import ClientError
with connect() as db:
    db.execute("UPDATE documents SET expires_at=now()-interval '1 second' WHERE id=%s", ({document['id']!r},))
sweep()
with connect() as db:
    assert db.execute('SELECT deleted_at IS NOT NULL AS deleted FROM documents WHERE id=%s', ({document['id']!r},)).fetchone()['deleted']
try:
    storage.get({f"documents/{document['id']}/source.pdf"!r})
except ClientError as error:
    assert error.response['Error']['Code'] == 'NoSuchKey'
else:
    raise AssertionError('Expired file still exists')
print('Expired test artifacts removed')
"""
        docker("exec", "-T", "document", "python", "-", code=cleanup_code)
        assert client.get(f"/api/documents/{document['id']}/original").status_code == 410
        print("PASS: interrupted worker recovery, duplicate message handling, one completion, and expired-file cleanup.")


if __name__ == "__main__":
    main()
