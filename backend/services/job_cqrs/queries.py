"""Read side: queries return information and never change job state."""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from services.job_cqrs.dtos import JobStatusDto
from services.job_cqrs.errors import Expired, NotFound
from services.job_cqrs.ports import JobRepository


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class GetOwnedJobQuery:
    """The stored job record, for serving its downloads and previews."""
    job_id: str
    owner: str


@dataclass(frozen=True)
class GetJobStatusQuery:
    """The job's state as the editor displays it."""
    job_id: str
    owner: str


@dataclass(frozen=True)
class GetDocumentActivityQuery:
    """Whether a document still has queued or running jobs."""
    document_id: str


class GetOwnedJobHandler:
    def __init__(self, jobs: JobRepository, now: Callable[[], datetime] = utc_now):
        self.jobs, self.now = jobs, now

    def handle(self, query: GetOwnedJobQuery) -> dict:
        # Ownership failures look identical to missing jobs: never reveal
        # that another session's job exists.
        row = self.jobs.find_owned(query.job_id, query.owner)
        if not row:
            raise NotFound("Job not found.")
        if row["expires_at"] <= self.now():
            raise Expired("This result has expired. Upload your document again.")
        return row


class GetJobStatusHandler:
    def __init__(self, jobs: JobRepository, download_token: Callable[[str, str], str],
                 now: Callable[[], datetime] = utc_now):
        self.owned = GetOwnedJobHandler(jobs, now)
        self.download_token = download_token

    def handle(self, query: GetJobStatusQuery) -> JobStatusDto:
        row = self.owned.handle(GetOwnedJobQuery(query.job_id, query.owner))
        identifier = str(row["id"])
        download_url = None
        if row["result_key"]:
            download_url = f"/api/jobs/{identifier}/download?token={self.download_token(identifier, query.owner)}"
        return JobStatusDto(
            id=row["id"], document_id=row["document_id"], filename=row["filename"],
            page_count=row["page_count"], status=row["status"], error=row["error"],
            created_at=row["created_at"], expires_at=row["expires_at"], settings=row["settings"],
            operation=row["operation"], layout=row["layout"], download_url=download_url,
            preview_ready=bool(row["previews"]), text_mask_ready=bool(row["text_mask_key"]),
        )


class GetDocumentActivityHandler:
    def __init__(self, jobs: JobRepository):
        self.jobs = jobs

    def handle(self, query: GetDocumentActivityQuery) -> bool:
        return self.jobs.has_active(query.document_id)
