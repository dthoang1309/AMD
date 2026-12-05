"""Interfaces the handlers depend on. Adapters implement them for production;
unit tests implement them in memory."""
from typing import Protocol


class JobRepository(Protocol):
    def find_by_request(self, owner: str, request_id: str) -> dict | None:
        """The job created for this owner's client request ID, if any."""

    def insert_with_event(self, job: dict, queue: str, event: dict) -> bool:
        """Insert the job and its outbox event in one transaction.

        Returns False, writing nothing, when the owner's request ID already exists.
        """

    def find_owned(self, job_id: str, owner: str) -> dict | None:
        """The job if it exists and belongs to the owner."""

    def has_active(self, document_id: str) -> bool:
        """Whether any job for the document is still queued, processing or previewing."""

    def expire_for_document(self, document_id: str) -> bool:
        """Atomically expire the document's jobs unless one is active.

        Returns False, changing nothing, when an active job exists.
        """


class DocumentDirectory(Protocol):
    def lookup(self, document_id: str, owner: str) -> dict:
        """Document metadata owned by ``owner``.

        Raises NotFound, Expired or Unavailable.
        """


class AssetStore(Protocol):
    def copy(self, source_key: str, target_key: str, content_type: str) -> None:
        """Copy a private object to another private key."""
