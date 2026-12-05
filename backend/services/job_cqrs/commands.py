"""Write side: commands express an intention to change job state."""
from dataclasses import dataclass
from typing import Callable
from uuid import uuid4

from common.contracts import JobRequest, event
from services.job_cqrs.dtos import JobAcceptedDto
from services.job_cqrs.errors import Conflict, Expired, Invalid, NotFound, Unavailable
from services.job_cqrs.ports import AssetStore, DocumentDirectory, JobRepository

MAX_TEMPLATE_IMAGE_BYTES = 5 * 1024 * 1024


@dataclass(frozen=True)
class SubmitJobCommand:
    """Ask for a document to be prepared or watermarked asynchronously."""
    owner: str
    request: JobRequest


@dataclass(frozen=True)
class ReleaseDocumentJobsCommand:
    """Expire a document's jobs so the document can be deleted."""
    document_id: str


class SubmitJobHandler:
    """Validates the business rules, then stores the job and its
    ProcessingRequested event in one transaction (transactional outbox).

    The client request ID makes the command idempotent: repeating it with the
    same data returns the original job; reusing it with different data is a
    conflict.
    """

    def __init__(self, jobs: JobRepository, documents: DocumentDirectory, assets: AssetStore,
                 new_id: Callable[[], str] = lambda: str(uuid4())):
        self.jobs, self.documents, self.assets, self.new_id = jobs, documents, assets, new_id

    def handle(self, command: SubmitJobCommand) -> JobAcceptedDto:
        owner, body = command.owner, command.request
        settings = body.settings.model_dump()
        previous = self.jobs.find_by_request(owner, str(body.request_id))
        if previous:
            return self._repeat(previous, body, settings)
        document = self.documents.lookup(str(body.document_id), owner)
        self._check_rules(body, document)
        identifier = self.new_id()
        asset_key = self._snapshot_template_image(owner, body, identifier)
        job = {
            "id": identifier, "owner": owner, "request_id": str(body.request_id),
            "document_id": str(body.document_id), "filename": document["filename"],
            "source_key": document["source_key"], "page_count": document["page_count"],
            "settings": settings, "expires_at": document["expires_at"], "operation": body.operation,
        }
        requested = event("ProcessingRequested", identifier, {
            "document_id": str(body.document_id), "source_key": document["source_key"],
            "settings": settings, "operation": body.operation, "asset_key": asset_key,
        })
        if not self.jobs.insert_with_event(job, "processing", requested):
            # A concurrent identical request won the insert.
            return self._repeat(self.jobs.find_by_request(owner, str(body.request_id)), body, settings)
        return JobAcceptedDto(id=identifier, status="QUEUED")

    @staticmethod
    def _repeat(previous: dict, body: JobRequest, settings: dict) -> JobAcceptedDto:
        if (str(previous["document_id"]) != str(body.document_id) or previous["settings"] != settings
                or previous["operation"] != body.operation):
            raise Conflict("This request ID has already been used for different settings.")
        return JobAcceptedDto(id=previous["id"], status=previous["status"])

    @staticmethod
    def _check_rules(body: JobRequest, document: dict) -> None:
        if body.operation == "add" and any(number > document["page_count"] for number in body.settings.pages):
            raise Invalid("A selected page does not exist in this document.")
        is_pdf = document.get("source_type", "pdf") == "pdf"
        image_layers = body.operation == "prepare_image_layers" or (
            body.operation == "add" and body.settings.layer == "under_image")
        if image_layers and is_pdf:
            raise Invalid("Image layering requires a PNG or JPEG upload.")
        if not image_layers and not is_pdf:
            raise Invalid("Native layering requires a PDF.")
        if body.operation == "prepare_layers" and body.settings.page > document["page_count"]:
            raise Invalid("The selected preview page does not exist.")

    def _snapshot_template_image(self, owner: str, body: JobRequest, identifier: str) -> str | None:
        if body.operation != "add" or body.settings.kind == "text":
            return None
        try:
            asset = self.documents.lookup(body.settings.image_document_id, owner)
        except Unavailable:
            raise Unavailable("Template service is unavailable. Please retry.")
        except (NotFound, Expired) as error:
            raise type(error)("Template image is unavailable or expired. Upload it again.")
        if asset.get("source_type") not in ("png", "jpeg") or asset["byte_size"] > MAX_TEMPLATE_IMAGE_BYTES:
            raise Invalid("Choose a PNG or JPEG template image up to 5 MB.")
        # Snapshot private bytes under the target document so asset expiration
        # cannot change an accepted job. File bytes never enter messages or DBs.
        key = f"documents/{body.document_id}/jobs/{identifier}/watermark-image"
        self.assets.copy(asset["source_key"], key, f"image/{asset['source_type']}")
        return key


class ReleaseDocumentJobsHandler:
    """Lets the Document Service delete a document only when no job is active."""

    def __init__(self, jobs: JobRepository):
        self.jobs = jobs

    def handle(self, command: ReleaseDocumentJobsCommand) -> None:
        if not self.jobs.expire_for_document(command.document_id):
            raise Conflict("This document is still being processed. Try again when the job finishes.")
