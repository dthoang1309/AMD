"""Verify that a preview failure does not discard a valid processed PDF. Local test data only."""

import time
from uuid import uuid4

import httpx

from resilience_test import docker
from smoke_test import BASE_URL, wait


def main():
    with httpx.Client(base_url=BASE_URL, headers={"Origin": BASE_URL}, timeout=30) as client:
        client.get("/api/session").raise_for_status()
        sample = client.get("/api/sample")
        sample.raise_for_status()
        uploaded = client.post("/api/documents", files={"file": ("preview-failure-test.pdf", sample.content, "application/pdf")})
        uploaded.raise_for_status()
        document_id = uploaded.json()["id"]
        docker("stop", "preview")
        try:
            response = client.post("/api/jobs", json={"document_id": document_id, "request_id": str(uuid4()), "settings": {"text": "PREVIEW FAILURE TEST"}})
            response.raise_for_status()
            identifier = response.json()["id"]
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline:
                job = client.get(f"/api/jobs/{identifier}").json()
                if job["status"] == "GENERATING_PREVIEW":
                    break
                time.sleep(1)
            else:
                raise AssertionError("Processing did not complete")
            sabotage = f"""
from common import config, storage
storage.client().delete_object(Bucket=config.BUCKET, Key={f'documents/{document_id}/source.pdf'!r})
print('Removed only the disposable test source')
"""
            docker("exec", "-T", "document", "python", "-", code=sabotage)
        finally:
            docker("start", "preview")
        job = wait(client, identifier, timeout=90)
        assert job["status"] == "COMPLETED_WITH_PREVIEW_ERROR", job
        result = client.get(job["download_url"])
        result.raise_for_status()
        assert result.content.startswith(b"%PDF-")
        assert not job["preview_ready"]
        print("PASS: preview retries exhausted; valid processed PDF remains downloadable.")


if __name__ == "__main__":
    main()
