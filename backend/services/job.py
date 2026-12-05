"""Job Service HTTP API.

Each endpoint binds and validates the request, sends exactly one command or
query to its handler (see ``services.job_cqrs``), and maps domain outcomes to
HTTP status codes. Handlers receive their dependencies through FastAPI
dependency injection, so tests can substitute in-memory implementations.
"""
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from common import storage
from common.auth import check_origin, download_token, internal, session, verify_download
from common.broker import start_outbox
from common.contracts import JobRequest
from common.db import connect, migrate
from common.web import allow_application_origin
from services.job_cqrs.adapters import HttpDocumentDirectory, PostgresJobRepository, StorageAssetStore
from services.job_cqrs.commands import (
    ReleaseDocumentJobsCommand, ReleaseDocumentJobsHandler, SubmitJobCommand, SubmitJobHandler)
from services.job_cqrs.dtos import JobAcceptedDto, JobStatusDto
from services.job_cqrs.errors import JobError
from services.job_cqrs.queries import (
    GetDocumentActivityHandler, GetDocumentActivityQuery, GetJobStatusHandler, GetJobStatusQuery,
    GetOwnedJobHandler, GetOwnedJobQuery)


@asynccontextmanager
async def lifespan(app: FastAPI):
    migrate("job")
    stop, thread = start_outbox()
    yield
    stop.set()
    thread.join(timeout=3)


app = FastAPI(title="ClearDoc Job Service", version="0.2.0", lifespan=lifespan)
allow_application_origin(app)


@app.exception_handler(JobError)
async def job_error(request: Request, error: JobError):
    return JSONResponse({"detail": error.message}, status_code=error.status_code)


# Dependency providers: the composition root for handlers and their adapters.
def job_repository():
    return PostgresJobRepository()


def submit_handler(jobs=Depends(job_repository)):
    return SubmitJobHandler(jobs, HttpDocumentDirectory(), StorageAssetStore())


def release_handler(jobs=Depends(job_repository)):
    return ReleaseDocumentJobsHandler(jobs)


def status_handler(jobs=Depends(job_repository)):
    return GetJobStatusHandler(jobs, download_token)


def owned_job_handler(jobs=Depends(job_repository)):
    return GetOwnedJobHandler(jobs)


def activity_handler(jobs=Depends(job_repository)):
    return GetDocumentActivityHandler(jobs)


@app.get("/health")
def health():
    with connect() as database:
        database.execute("SELECT 1")
    return {"status": "ok", "service": "job"}


# Commands --------------------------------------------------------------------

@app.post("/api/jobs", status_code=202, dependencies=[Depends(check_origin)], response_model=JobAcceptedDto)
def submit(body: JobRequest, owner: str = Depends(session), handler: SubmitJobHandler = Depends(submit_handler)):
    return handler.handle(SubmitJobCommand(owner=owner, request=body))


@app.post("/internal/documents/{identifier}/release", status_code=204, dependencies=[Depends(internal)])
def release(identifier: UUID, handler: ReleaseDocumentJobsHandler = Depends(release_handler)):
    handler.handle(ReleaseDocumentJobsCommand(document_id=str(identifier)))
    return Response(status_code=204)


# Queries ---------------------------------------------------------------------

@app.get("/api/jobs/{identifier}", response_model=JobStatusDto)
def status(identifier: UUID, response: Response, owner: str = Depends(session),
           handler: GetJobStatusHandler = Depends(status_handler)):
    response.headers["Cache-Control"] = "no-store"
    return handler.handle(GetJobStatusQuery(job_id=str(identifier), owner=owner))


@app.get("/api/jobs/{identifier}/download")
def download(identifier: UUID, token: str, owner: str = Depends(session),
             handler: GetOwnedJobHandler = Depends(owned_job_handler)):
    verify_download(token, str(identifier), owner)
    row = handler.handle(GetOwnedJobQuery(job_id=str(identifier), owner=owner))
    if not row["result_key"]:
        raise HTTPException(409, "Your document is still processing.")
    return Response(storage.get(row["result_key"]), media_type="application/pdf", headers={
        "Content-Disposition": 'attachment; filename="cleardoc-watermarked.pdf"', "Cache-Control": "no-store",
    })


@app.get("/api/jobs/{identifier}/preview/{variant}/{page}")
def preview(identifier: UUID, variant: str, page: int, owner: str = Depends(session),
            handler: GetOwnedJobHandler = Depends(owned_job_handler)):
    row = handler.handle(GetOwnedJobQuery(job_id=str(identifier), owner=owner))
    if variant not in ("original", "result") or not 0 <= page < row["page_count"]:
        raise HTTPException(404, "Preview page not found.")
    if not row["previews"]:
        raise HTTPException(409, "Your preview is not available yet.")
    return Response(storage.get(row["previews"][variant][page]), media_type="image/png",
                    headers={"Cache-Control": "private, no-store"})


@app.get("/api/jobs/{identifier}/text-mask")
def text_mask(identifier: UUID, owner: str = Depends(session),
              handler: GetOwnedJobHandler = Depends(owned_job_handler)):
    row = handler.handle(GetOwnedJobQuery(job_id=str(identifier), owner=owner))
    if not row["text_mask_key"]:
        raise HTTPException(409, "Layer preparation is not ready.")
    return Response(storage.get(row["text_mask_key"]), media_type="image/png",
                    headers={"Cache-Control": "private, no-store"})


@app.get("/internal/documents/{identifier}/activity", dependencies=[Depends(internal)])
def activity(identifier: UUID, handler: GetDocumentActivityHandler = Depends(activity_handler)):
    return {"active": handler.handle(GetDocumentActivityQuery(document_id=str(identifier)))}
