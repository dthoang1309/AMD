"""Exercise the real HTTP API and queued workers. Requires Docker Compose to be running."""

from io import BytesIO
import json
import os
from pathlib import Path
import time
from uuid import uuid4

import httpx
import pymupdf
from PIL import Image, ImageDraw
from pillow_heif import register_heif_opener

register_heif_opener()  # Lets the test write a HEIC photo.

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
        (artifacts / "smoke-report.json").write_text(json.dumps({"job_id": identifier, "status": job["status"], "checks": ["upload", "invalid PDF", "unsupported DOCX", "idempotent submission", "conflicting request", "queued processing", "text preservation", "actual previews", "private access", "signed download", "Vietnamese text, corner preset and note line", "WebP, HEIC and multi-page TIFF uploads", "delete lifecycle"]}, indent=2), encoding="utf-8")

        # Vietnamese text, a corner preset and a note line, end to end; unsupported text is refused.
        note = "Tài liệu này không được phép sao chép"
        styled = client.post("/api/jobs", json={"document_id": document["id"], "request_id": str(uuid4()), "settings": {
            "text": "BẢN NHÁP", "position": "top_right", "rotation": 0, "schema_version": 3,
            "note": {"text": note, "position": "bottom", "align": "right"}}})
        styled.raise_for_status()
        styled_job = wait(client, styled.json()["id"])
        assert styled_job["status"] == "COMPLETED", styled_job
        with pymupdf.open(stream=client.get(styled_job["download_url"]).content) as processed:
            page = processed[0]
            mark, line = page.search_for("BẢN NHÁP")[0], page.search_for(note)[0]
            assert abs(mark.x1 - (page.rect.width - 24)) < 1.5 and abs(mark.y0 - 24) < 2.5
            assert abs(line.x1 - (page.rect.width - 24)) < 1.5 and abs(line.y1 - (page.rect.height - 24)) < 1.5
        unsupported_text = client.post("/api/jobs", json={"document_id": document["id"], "request_id": str(uuid4()), "settings": {"text": "LINE\nBREAK"}})
        assert unsupported_text.status_code == 422

        # Any common image format: stored as PNG/JPEG (a multi-page TIFF as PDF) and watermarked.
        frames = [Image.new("RGB", (900, 1200), "white") for _ in range(3)]
        for index, frame in enumerate(frames):
            ImageDraw.Draw(frame).rectangle((80, 120, 820, 160 + index * 40), fill="black")
        samples = {"page.webp": ("WEBP", {}, "png", 1), "photo.heic": ("HEIF", {}, "jpeg", 1),
                   "scan.tiff": ("TIFF", {"save_all": True, "append_images": frames[1:]}, "pdf", 3)}
        for name, (image_format, options, stored_type, pages) in samples.items():
            buffer = BytesIO()
            frames[0].save(buffer, format=image_format, **options)
            upload = client.post("/api/documents", files={"file": (name, buffer.getvalue(), "application/octet-stream")})
            upload.raise_for_status()
            converted = upload.json()
            assert (converted["source_type"], converted["page_count"]) == (stored_type, pages), converted
            layer = "under_content" if stored_type == "pdf" else "under_image"
            marked = client.post("/api/jobs", json={"document_id": converted["id"], "request_id": str(uuid4()),
                                                    "settings": {"text": "ANY FORMAT", "layer": layer}})
            marked.raise_for_status()
            finished = wait(client, marked.json()["id"], timeout=180)
            assert finished["status"] == "COMPLETED", (name, finished)
            with pymupdf.open(stream=client.get(finished["download_url"]).content) as processed:
                assert len(processed) == pages and all("ANY FORMAT" in page.get_text() for page in processed)
            assert client.delete(f"/api/documents/{converted['id']}").status_code == 204
        vector = client.post("/api/documents", files={"file": ("logo.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>", "image/svg+xml")})
        assert vector.status_code == 415

        # DELETE: refused while a job runs, owner-only, then the document and its jobs are gone.
        busy = client.post("/api/documents", files={"file": ("busy.pdf", source.content, "application/pdf")}).json()
        busy_job = client.post("/api/jobs", json={"document_id": busy["id"], "request_id": str(uuid4()), "settings": {"text": "BUSY"}}).json()
        assert client.delete(f"/api/documents/{busy['id']}").status_code == 409
        assert client.get(f"/api/documents/{busy['id']}").status_code == 200  # Refused delete changed nothing.
        assert wait(client, busy_job["id"])["status"] == "COMPLETED"
        assert client.delete(f"/api/documents/{busy['id']}").status_code == 204
        with httpx.Client(base_url=BASE_URL, headers={"Origin": BASE_URL}, timeout=30) as stranger:
            stranger.get("/api/session").raise_for_status()
            assert stranger.delete(f"/api/documents/{document['id']}").status_code == 404
        assert client.delete(f"/api/documents/{document['id']}", headers={"Origin": "https://evil.example"}).status_code == 403
        assert client.delete(f"/api/documents/{document['id']}").status_code == 204
        assert client.get(f"/api/documents/{document['id']}").status_code == 404
        assert client.get(f"/api/jobs/{identifier}").status_code == 410
        assert client.get(job["download_url"]).status_code == 410
        assert client.delete(f"/api/documents/{document['id']}").status_code == 404
        print("PASS: upload, queue, watermark, previews, download, validation, idempotency, session isolation, Vietnamese text with a corner preset and note line, WebP/HEIC/multi-page TIFF uploads, and delete lifecycle.")


if __name__ == "__main__":
    main()
