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

The first implementation uses Helvetica and printable ASCII watermark text. It does not translate uploaded document content. License review remains necessary before distribution.

## ADR 007: Containers and databases

**Status:** Implemented.

The business services use one reusable backend image with different entry points, but run in separate containers. PostgreSQL hosts four databases with separate owners. The Job API and its event consumer share only their own service database. Document cleanup is a process belonging to Document Service.

Schema initialization is sufficient for a fresh development deployment. Introduce versioned migrations before evolving a deployed schema. Keep all services local until the first release and hosting configuration are ready.
