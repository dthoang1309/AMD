"""CQRS tests for the Job Service (Week 07 lab T1-T5 and related rules).

Handlers run against in-memory implementations of their ports, so the write
and read paths are exercised without PostgreSQL, RabbitMQ or HTTP.
"""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from common.contracts import JobRequest
from services.job_cqrs.commands import (
    ReleaseDocumentJobsCommand, ReleaseDocumentJobsHandler, SubmitJobCommand, SubmitJobHandler)
from services.job_cqrs.errors import Conflict, Expired, Invalid, NotFound, Unavailable
from services.job_cqrs.queries import (
    GetDocumentActivityHandler, GetDocumentActivityQuery, GetJobStatusHandler, GetJobStatusQuery)

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
OWNER = "session-a"


class MemoryJobs:
    def __init__(self):
        self.rows, self.outbox = {}, []

    def find_by_request(self, owner, request_id):
        return next((row for row in self.rows.values()
                     if row["owner"] == owner and row["request_id"] == request_id), None)

    def insert_with_event(self, job, queue, event):
        if self.find_by_request(job["owner"], job["request_id"]):
            return False
        self.rows[job["id"]] = {**job, "status": "QUEUED", "result_key": None, "previews": None, "error": None,
                                "created_at": NOW, "layout": None, "text_mask_key": None}
        self.outbox.append((queue, event))
        return True

    def find_owned(self, job_id, owner):
        row = self.rows.get(job_id)
        return row if row and row["owner"] == owner else None

    def has_active(self, document_id):
        return any(row["document_id"] == document_id and row["status"] in ("QUEUED", "PROCESSING", "GENERATING_PREVIEW")
                   for row in self.rows.values())

    def expire_for_document(self, document_id):
        if self.has_active(document_id):
            return False
        for row in self.rows.values():
            if row["document_id"] == document_id:
                row["expires_at"] = NOW
        return True


class MemoryDocuments:
    def __init__(self, *documents, failure=None):
        self.documents = {document["id"]: document for document in documents}
        self.failure = failure

    def lookup(self, document_id, owner):
        if self.failure:
            raise self.failure
        document = self.documents.get(document_id)
        if not document or document["owner"] != owner:
            raise NotFound("Document is unavailable. Please upload it again.")
        return document


class MemoryAssets:
    def __init__(self):
        self.copies = []

    def copy(self, source_key, target_key, content_type):
        self.copies.append((source_key, target_key, content_type))


def document(page_count=3, source_type="pdf", owner=OWNER, byte_size=1000):
    identifier = str(uuid4())
    return {"id": identifier, "owner": owner, "filename": "report.pdf", "page_count": page_count,
            "source_type": source_type, "source_key": f"documents/{identifier}/source.{source_type}",
            "expires_at": NOW + timedelta(hours=24), "byte_size": byte_size}


def request(document_id, request_id=None, **settings):
    return JobRequest.model_validate({
        "document_id": document_id, "request_id": request_id or str(uuid4()), "operation": "add",
        "settings": {"text": "DRAFT", **settings}})


def handlers(*documents, failure=None):
    jobs, assets = MemoryJobs(), MemoryAssets()
    submit = SubmitJobHandler(jobs, MemoryDocuments(*documents, failure=failure), assets)
    status = GetJobStatusHandler(jobs, lambda job_id, owner: f"signed-{job_id}", now=lambda: NOW)
    return jobs, assets, submit, status


def test_t1_valid_command_is_accepted_and_visible_through_the_query():
    pdf = document()
    jobs, _, submit, status = handlers(pdf)
    accepted = submit.handle(SubmitJobCommand(OWNER, request(pdf["id"], page_scope="selected", pages=[1, 3])))
    assert accepted.status == "QUEUED"
    queue, event = jobs.outbox[0]
    assert queue == "processing" and event["type"] == "ProcessingRequested" and event["job_id"] == str(accepted.id)
    assert event["data"]["settings"]["pages"] == [1, 3] and event["data"]["source_key"] == pdf["source_key"]
    dto = status.handle(GetJobStatusQuery(str(accepted.id), OWNER))
    assert dto.status == "QUEUED" and dto.filename == "report.pdf" and dto.download_url is None


@pytest.mark.parametrize("settings,message", [
    ({"page_scope": "selected", "pages": [4]}, "selected page does not exist"),
    ({"layer": "under_image"}, "requires a PNG or JPEG"),
])
def test_t2_invalid_command_is_rejected_without_a_write(settings, message):
    pdf = document(page_count=3)
    jobs, _, submit, _ = handlers(pdf)
    with pytest.raises(Invalid, match=message):
        submit.handle(SubmitJobCommand(OWNER, request(pdf["id"], **settings)))
    assert jobs.rows == {} and jobs.outbox == []


def test_t3_query_for_an_existing_job_returns_its_dto():
    pdf = document()
    jobs, _, submit, status = handlers(pdf)
    accepted = submit.handle(SubmitJobCommand(OWNER, request(pdf["id"], text="CONFIDENTIAL", opacity=0.5)))
    dto = status.handle(GetJobStatusQuery(str(accepted.id), OWNER))
    assert str(dto.document_id) == pdf["id"] and dto.page_count == 3 and dto.operation == "add"
    assert dto.settings["text"] == "CONFIDENTIAL" and dto.settings["opacity"] == 0.5
    assert not dto.preview_ready and not dto.text_mask_ready


def test_t4_query_for_a_missing_or_foreign_job_is_not_found():
    pdf = document()
    jobs, _, submit, status = handlers(pdf)
    accepted = submit.handle(SubmitJobCommand(OWNER, request(pdf["id"])))
    with pytest.raises(NotFound):
        status.handle(GetJobStatusQuery(str(uuid4()), OWNER))
    with pytest.raises(NotFound):  # Another session cannot learn the job exists.
        status.handle(GetJobStatusQuery(str(accepted.id), "session-b"))


def test_t5_query_after_a_write_reflects_the_latest_committed_state():
    pdf = document()
    jobs, _, submit, status = handlers(pdf)
    accepted = submit.handle(SubmitJobCommand(OWNER, request(pdf["id"])))
    jobs.rows[str(accepted.id)].update(status="COMPLETED", result_key="documents/x/result.pdf",
                                       previews={"original": ["a"], "result": ["b"]})
    dto = status.handle(GetJobStatusQuery(str(accepted.id), OWNER))
    assert dto.status == "COMPLETED" and dto.preview_ready
    assert dto.download_url == f"/api/jobs/{accepted.id}/download?token=signed-{accepted.id}"


def test_query_reports_expired_jobs():
    pdf = document()
    jobs, _, submit, status = handlers(pdf)
    accepted = submit.handle(SubmitJobCommand(OWNER, request(pdf["id"])))
    jobs.rows[str(accepted.id)]["expires_at"] = NOW
    with pytest.raises(Expired):
        status.handle(GetJobStatusQuery(str(accepted.id), OWNER))


def test_command_is_idempotent_per_request_id():
    pdf = document()
    jobs, _, submit, _ = handlers(pdf)
    request_id = str(uuid4())
    first = submit.handle(SubmitJobCommand(OWNER, request(pdf["id"], request_id=request_id)))
    again = submit.handle(SubmitJobCommand(OWNER, request(pdf["id"], request_id=request_id)))
    assert again.id == first.id and len(jobs.rows) == 1 and len(jobs.outbox) == 1
    with pytest.raises(Conflict):
        submit.handle(SubmitJobCommand(OWNER, request(pdf["id"], request_id=request_id, text="OTHER")))


def test_command_reports_an_unavailable_document_service():
    jobs, _, submit, _ = handlers(failure=Unavailable("Document service is temporarily unavailable. Please retry."))
    with pytest.raises(Unavailable):
        submit.handle(SubmitJobCommand(OWNER, request(str(uuid4()))))
    assert jobs.rows == {}


def test_logo_template_is_snapshotted_under_the_job():
    pdf, logo = document(), document(source_type="png")
    jobs, assets, submit, _ = handlers(pdf, logo)
    accepted = submit.handle(SubmitJobCommand(OWNER, request(pdf["id"], kind="image", image_document_id=logo["id"])))
    target = f"documents/{pdf['id']}/jobs/{accepted.id}/watermark-image"
    assert assets.copies == [(logo["source_key"], target, "image/png")]
    assert jobs.outbox[0][1]["data"]["asset_key"] == target


def test_logo_template_must_be_a_small_image():
    pdf, large = document(), document(source_type="png", byte_size=6 * 1024 * 1024)
    jobs, assets, submit, _ = handlers(pdf, large)
    with pytest.raises(Invalid, match="up to 5 MB"):
        submit.handle(SubmitJobCommand(OWNER, request(pdf["id"], kind="image", image_document_id=large["id"])))
    assert assets.copies == [] and jobs.rows == {}


def test_release_refuses_while_a_job_is_active_then_expires_finished_jobs():
    pdf = document()
    jobs, _, submit, status = handlers(pdf)
    accepted = submit.handle(SubmitJobCommand(OWNER, request(pdf["id"])))
    release, activity = ReleaseDocumentJobsHandler(jobs), GetDocumentActivityHandler(jobs)
    assert activity.handle(GetDocumentActivityQuery(pdf["id"]))
    with pytest.raises(Conflict):
        release.handle(ReleaseDocumentJobsCommand(pdf["id"]))
    jobs.rows[str(accepted.id)]["status"] = "COMPLETED"
    assert not activity.handle(GetDocumentActivityQuery(pdf["id"]))
    release.handle(ReleaseDocumentJobsCommand(pdf["id"]))
    with pytest.raises(Expired):
        status.handle(GetJobStatusQuery(str(accepted.id), OWNER))
