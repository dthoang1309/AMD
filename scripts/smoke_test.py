"""Exercise the real HTTP API and queued workers. Requires Docker Compose to be running."""

import json
import os
from pathlib import Path
import time
from uuid import uuid4

import httpx
import pymupdf

BASE_URL = os.getenv("CLEARDOC_URL", "http://localhost:8080")


def wait(client, identifier, timeout=90):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get(f"/api/jobs/{identifier}")
        response.raise_for_status()
        job = response.json()
        if job["status"] in ("COMPLETED", "COMPLETED_WITH_PREVIEW_ERROR", "FAILED"):
            return job
        time.sleep(1)
    raise AssertionError("Job did not reach a terminal state in time")


def main():
    with httpx.Client(base_url=BASE_URL, headers={"Origin": BASE_URL}, timeout=30) as client:
        response = client.get("/api/session")
        response.raise_for_status()
        assert "cleardoc_session" in client.cookies
        source = client.get("/api/sample")
        source.raise_for_status()
        invalid = client.post("/api/documents", files={"file": ("fake.pdf", b"not a PDF", "application/pdf")})
        assert invalid.status_code == 422
        unsupported = client.post("/api/documents", files={"file": ("test.docx", b"not a DOCX", "application/octet-stream")})
        assert unsupported.status_code == 415
        uploaded = client.post("/api/documents", files={"file": ("proposal.pdf", source.content, "application/pdf")})
        uploaded.raise_for_status()
        document = uploaded.json()
        metadata = client.get(f"/api/documents/{document['id']}")
        metadata.raise_for_status()
        assert metadata.json()['id'] == document['id']
        assert 'source_key' not in metadata.json()
        assert metadata.headers['cache-control'] == 'no-store' 
        body = {"document_id": document["id"], "request_id": str(uuid4()), "settings": {"text": "COURSEWORK DRAFT"}}
        response = client.post("/api/jobs", json=body)
        response.raise_for_status()
        identifier = response.json()["id"]
        duplicate = client.post("/api/jobs", json=body)
        duplicate.raise_for_status()
        assert duplicate.json()["id"] == identifier
        conflict = client.post("/api/jobs", json={**body, "settings": {"text": "DIFFERENT"}})
        assert conflict.status_code == 409
        job = wait(client, identifier)
        assert job["status"] == "COMPLETED", job
        result = client.get(job["download_url"])
        result.raise_for_status()
        with pymupdf.open(stream=result.content) as processed, pymupdf.open(stream=source.content) as original:
            assert len(processed) == len(original)
            assert "COURSEWORK DRAFT" in processed[0].get_text()
            assert "Making room" in processed[0].get_text()
            assert "COURSEWORK DRAFT" not in original[0].get_text()
        for variant in ("original", "result"):
            preview = client.get(f"/api/jobs/{identifier}/preview/{variant}/0")
            preview.raise_for_status()
            assert preview.content.startswith(b"\x89PNG")
        assert client.get(f"/api/jobs/{identifier}/download", params={"token": "invalid"}).status_code == 403
        with httpx.Client(base_url=BASE_URL, headers={"Origin": BASE_URL}, timeout=30) as stranger:
            stranger.get("/api/session").raise_for_status()
            assert stranger.get(f"/api/jobs/{identifier}").status_code == 404
            assert stranger.get(f"/api/documents/{document['id']}/original").status_code == 404
            assert stranger.get(f"/api/documents/{document['id']}").status_code == 404
            assert stranger.get(job["download_url"]).status_code == 403
        assert client.get("/internal/documents/anything").status_code == 404
        artifacts = Path("artifacts")
        artifacts.mkdir(exist_ok=True)
        (artifacts / "smoke-result.pdf").write_bytes(result.content)
        (artifacts / "smoke-preview.png").write_bytes(client.get(f"/api/jobs/{identifier}/preview/result/0").content)
        (artifacts / "smoke-report.json").write_text(json.dumps({"job_id": identifier, "status": job["status"], "checks": ["upload", "invalid PDF", "unsupported DOCX", "idempotent submission", "conflicting request", "queued processing", "text preservation", "actual previews", "private access", "signed download"]}, indent=2), encoding="utf-8")
        print("PASS: upload, queue, watermark, previews, download, validation, idempotency, and session isolation.")


if __name__ == "__main__":
    main()
