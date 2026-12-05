# Architecture Decisions

## ADR 001: Python and FastAPI

**Status:** Accepted by the project owner.

Use Python 3.13 and FastAPI for the Document and Job APIs. Use Python worker processes for processing and previews. This keeps the language consistent without merging service ownership. A worker does not need an HTTP framework to consume RabbitMQ messages.

## ADR 002: First vertical slice

**Status:** Implemented.

Start with adding text watermarks to PDFs. This verifies the full distributed workflow before adding the harder removal and DOCX cases. Unsupported features are described as planned, not simulated. Five editable text presets ship in this milestone; logo templates remain unavailable.

## ADR 003: Durable messaging

**Status:** Implemented.

Use RabbitMQ durable queues with manual acknowledgements, publisher confirms, bounded delayed retries, and dead-letter queues. PostgreSQL outboxes pair state updates with event creation. Worker receipt records make successful work idempotent. Deterministic storage keys prevent duplicate logical artifacts when a crash requires reprocessing.

Delivery is at least once. This design does not claim exactly-once message delivery. A crash after publishing and before marking an outbox row can publish the same event again; consumers deduplicate it.

## ADR 004: Local S3 implementation

**Status:** Implemented.

Use the official RustFS container, pinned by image digest, for development. MinIO's previously available Docker Hub and Quay images could not be retrieved during setup. Services communicate through boto3's S3 interface so the storage backend can change for deployment.

The local setup uses one private bucket and shared storage credentials. Before public deployment, scope credentials to service responsibilities and use managed object storage where appropriate.

## ADR 005: Session access and gateway

**Status:** Implemented for local development.

Use signed anonymous-session cookies rather than introducing user registration in the first slice. File access requires the same session; result download links also carry a fifteen-minute signed token. Nginx exposes a single origin and keeps internal routes private. Service-to-service document lookups use an internal token.

The local gateway listens on loopback. The separate Vercel/Railway deployment requires deliberate origin, cookie, CORS or proxy, and HTTPS configuration before publication.

## ADR 006: PDF processing and previews

**Status:** Implemented for supported PDFs.

PyMuPDF handles PDF validation, text insertion, and final page rendering. PDF.js renders the original in the browser. A CSS overlay provides approximate editing feedback; final previews are server-rendered images from the processed PDF. Rotation is normalized while preserving page appearance. Watermark size is reduced when necessary to fit supported page dimensions.

The first implementation used Helvetica and printable ASCII watermark text. Since ADR 012 all watermark text uses Noto Sans. Uploaded document content is never translated. License review remains necessary before distribution.

## ADR 007: Containers and databases

**Status:** Implemented.

The business services use one reusable backend image with different entry points, but run in separate containers. PostgreSQL hosts four databases with separate owners. The Job API and its event consumer share only their own service database. Document cleanup is a process belonging to Document Service.

Schema initialization is sufficient for a fresh development deployment. Introduce versioned migrations before evolving a deployed schema. Keep all services local until the first release and hosting configuration are ready.

## ADR 008: CQRS inside the Job Service

**Status:** Implemented.

The Job API's write side (accepting jobs, releasing a document's jobs) carries business rules: idempotent request IDs, ownership, page and layer checks, and logo snapshots. Its read side (status polling every 1.6 seconds, downloads, previews) needs a compact, owner-checked view. Commands and queries therefore have separate request types and handlers in `backend/services/job_cqrs/`. Handlers depend on small ports (`JobRepository`, `DocumentDirectory`, `AssetStore`), which FastAPI dependency injection supplies in production and in-memory fakes replace in unit tests.

Both sides use the Job Service's one database. There is no separate read store and no eventual consistency introduced by CQRS itself; the asynchronous part of the system is the existing worker pipeline. A mediator library was not added, because each endpoint calls exactly one handler.

## ADR 009: Versioned SQL migrations

**Status:** Implemented.

Schemas were created by idempotent start-up SQL, which cannot express ordered, reviewed changes. Each service now applies numbered files from `backend/migrations/<service>/` and records them in `schema_migrations`, under an advisory lock. The baseline migration reproduces the previous schema with `IF NOT EXISTS`, so existing databases adopt versioning without data changes. Python services use plain SQL migrations rather than an ORM migration tool, because their data access is plain SQL.

## ADR 010: Owner-initiated deletion

**Status:** Implemented.

Users can delete a document instead of waiting for 24-hour expiry. The Document Service owns the document; the Job Service owns its jobs. Deletion is therefore coordinated through the Job Service's internal release command rather than by touching job tables. The order is: expire the document, so new jobs are refused; release the jobs, or restore the document and return 409 if one is active; delete files; delete the row. A job submitted in the instant before the document is expired can still be accepted; its processing then fails cleanly because the source file is gone.

## ADR 011: Anonymous sessions instead of accounts and JWT

**Status:** Accepted for the current scope.

The approved proposal has no sign-in. Every document, job, preview and download belongs to a signed, HttpOnly session cookie. Mutations also require the application Origin, and download links carry a 15-minute signed token. Bearer JWT authentication would require a trusted token issuer and user accounts, which the project does not have; issuing home-made tokens would add risk without protecting anything new. If accounts are introduced, use an established identity provider and validate issuer, audience, signature and expiry on the APIs.

## ADR 012: One Unicode font for watermark text and notes

**Status:** Implemented (December 2, 2026).

Users need Vietnamese as well as English watermark text and notes. PDF base-14 Helvetica has no Vietnamese glyphs, and MuPDF's built-in fallback for Vietnamese is a serif face. ClearDoc therefore draws all watermark text, captions and notes with Noto Sans Regular from the `pymupdf-fonts` package (SIL Open Font License), embedded as a subset in each exported PDF. The browser preview loads the same family from `@fontsource/noto-sans`, and both sides share the font's metrics and the 24 pt margin rules (`backend/common/fonts.py`, `backend/common/placement.py`, `frontend/src/watermark.ts`), so the preview box, fitting and clamping match the export. Text is validated against the font's glyph coverage instead of an ASCII allow-list.

## ADR 013: Convert other image formats on upload

**Status:** Implemented (December 5, 2026).

Users upload phone photos (HEIC), web images (WebP, AVIF), scans (TIFF, often multi-page) and older formats (GIF, BMP). Rather than teach every stage (layout analysis, layered export, previews, the browser editor) new formats, the Document service decodes them once on upload and stores PNG or JPEG, or a PDF for a multi-page TIFF. The rest of the pipeline is unchanged. Pillow decodes WebP, AVIF, GIF, BMP and TIFF; `pillow-heif` (1.8.1, compatible with the pinned Pillow 12.3) adds HEIC/HEIF. The trade-off: the stored copy of a converted image is a faithful re-encoding rather than the uploaded bytes, and lossy photos are re-encoded at JPEG quality 95. SVG stays unsupported because it is a vector format that can carry scripts and external references.
