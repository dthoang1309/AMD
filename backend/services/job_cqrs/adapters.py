"""Production implementations of the handler ports."""
import httpx
from psycopg.types.json import Jsonb

from common import config, storage
from common.db import connect, enqueue
from services.job_cqrs.errors import Expired, NotFound, Unavailable

ACTIVE_STATUSES = ("QUEUED", "PROCESSING", "GENERATING_PREVIEW")


class PostgresJobRepository:
    """Job rows in the Job Service's own database."""

    def find_by_request(self, owner, request_id):
        with connect() as database:
            return database.execute(
                "SELECT * FROM jobs WHERE owner=%s AND request_id=%s", (owner, request_id)).fetchone()

    def insert_with_event(self, job, queue, event):
        with connect() as database:  # One transaction: the job and its outbox row.
            inserted = database.execute(
                """INSERT INTO jobs(id, owner, request_id, document_id, filename, source_key, page_count,
                                   settings, expires_at, operation)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(owner, request_id) DO NOTHING RETURNING id""",
                (job["id"], job["owner"], job["request_id"], job["document_id"], job["filename"],
                 job["source_key"], job["page_count"], Jsonb(job["settings"]), job["expires_at"], job["operation"]),
            ).fetchone()
            if inserted:
                enqueue(database, queue, event)
            return bool(inserted)

    def find_owned(self, job_id, owner):
        with connect() as database:
            return database.execute("SELECT * FROM jobs WHERE id=%s AND owner=%s", (job_id, owner)).fetchone()

    def has_active(self, document_id):
        with connect() as database:
            return database.execute(
                "SELECT EXISTS(SELECT 1 FROM jobs WHERE document_id=%s AND status = ANY(%s)) AS active",
                (document_id, list(ACTIVE_STATUSES)),
            ).fetchone()["active"]

    def expire_for_document(self, document_id):
        with connect() as database:
            # Lock the document's jobs so a concurrent state change cannot slip
            # between the activity check and the expiry update.
            rows = database.execute(
                "SELECT status FROM jobs WHERE document_id=%s FOR UPDATE", (document_id,)).fetchall()
            if any(row["status"] in ACTIVE_STATUSES for row in rows):
                return False
            database.execute(
                "UPDATE jobs SET expires_at=now(), updated_at=now() WHERE document_id=%s AND expires_at > now()",
                (document_id,))
            return True


class HttpDocumentDirectory:
    """Ownership and metadata lookups through the Document Service's internal API."""

    def lookup(self, document_id, owner):
        try:
            response = httpx.get(
                f"{config.DOCUMENT_URL}/internal/documents/{document_id}", params={"owner": owner},
                headers={"x-internal-token": config.INTERNAL_TOKEN}, timeout=15,
            )
        except httpx.HTTPError:
            raise Unavailable("Document service is temporarily unavailable. Please retry.")
        if response.status_code == 404:
            raise NotFound("Document is unavailable. Please upload it again.")
        if response.status_code == 410:
            raise Expired("Document is unavailable. Please upload it again.")
        if response.status_code != 200:
            raise Unavailable("Document is unavailable. Please upload it again.")
        return response.json()


class StorageAssetStore:
    def copy(self, source_key, target_key, content_type):
        storage.put(target_key, storage.get(source_key), content_type)
