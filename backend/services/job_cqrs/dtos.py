"""Read-focused response shapes returned by query and command handlers."""
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class JobAcceptedDto(BaseModel):
    """Response to an accepted (or idempotently repeated) job submission."""
    id: UUID
    status: str


class JobStatusDto(BaseModel):
    """Everything the editor needs to follow a job; no storage keys are exposed."""
    id: UUID
    document_id: UUID
    filename: str
    page_count: int
    status: str
    error: str | None
    created_at: datetime
    expires_at: datetime
    settings: dict
    operation: str
    layout: dict | None
    download_url: str | None
    preview_ready: bool
    text_mask_ready: bool
