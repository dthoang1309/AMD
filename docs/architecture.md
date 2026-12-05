# ClearDoc Architecture (C4)

These diagrams describe the system as implemented on the `main` branch. Each diagram answers one question at one abstraction level. Element boxes give a name, an element type with technology where it matters, and a one-line responsibility. Arrows are labelled with the interaction and, at container level, the protocol.

| Notation | Meaning |
| --- | --- |
| Rounded box | Person |
| Rectangle | Software system, container or component |
| Cylinder | Data store |
| Dashed outline | System or container boundary |
| Solid arrow | Synchronous request (HTTP or SQL) |
| Dotted arrow | Asynchronous message (RabbitMQ) |

## Architecture review (before drawing)

| Question | Answer for ClearDoc |
| --- | --- |
| Decomposition | Four business services. **Document** owns uploads and originals. **Job** owns processing requests, job state, previews and downloads. **Processing** produces watermarked PDFs. **Preview** renders comparison images. A gateway and a static frontend complete the system. |
| Communication | The browser calls REST APIs through one Nginx gateway. Job calls Document synchronously for ownership checks. Work is handed to the Processing and Preview workers through RabbitMQ events written via transactional outboxes. |
| Data ownership | Each service owns its own PostgreSQL database and user. File bytes live only in private S3-compatible storage under generated keys. No service reads another service's tables. |
| Change surface | A new watermark option changes the settings contract (`common/contracts.py`), the Processing worker and the frontend. The Document and Preview services are unaffected. |
| Failure mode | Messages are durable and retried twice, then dead-lettered. Duplicate deliveries are deduplicated. If Document is unavailable, job submission returns 503. If preview rendering fails, the processed PDF stays downloadable. Workers restart on exit and report health through heartbeats. |

The backend is a **microservices** architecture: each service is a separately deployed container with its own database and an explicit HTTP or message interface. The Job API and its event consumer are two processes of the same Job service; they share that service's database. All services currently run on one Docker Compose host.

## Level 1: System Context

Question: who uses ClearDoc, and what does it depend on?

```mermaid
flowchart TB
  user(["<b>Document owner</b><br/>[Person]<br/>Student, office worker or small team<br/>who needs to mark a document"])
  cleardoc["<b>ClearDoc</b><br/>[Software system]<br/>Adds text or logo watermarks and a note line<br/>to PDFs and common image files,<br/>returns a watermarked PDF"]
  github["<b>GitHub</b><br/>[External software system]<br/>Hosts the source, runs CI workflows<br/>and stores container images (GHCR)"]
  developer(["<b>Developer</b><br/>[Person]<br/>Project team member"])

  user -- "Uploads a document, positions a watermark,<br/>downloads the result [HTTPS]" --> cleardoc
  developer -- "Pushes code and reviews CI results" --> github
  github -. "Publishes tested container images<br/>for deployment" .-> cleardoc
```

There is no account system (an approved design decision): each visitor receives an anonymous, signed session cookie and can only reach their own files. Payments, email and third-party identity providers are out of scope.

## Level 2: Container

Question: which applications and data stores make up ClearDoc, and how do they communicate?

```mermaid
flowchart LR
  user(["<b>Document owner</b><br/>[Person]"])

  subgraph cleardoc["ClearDoc [Software system]"]
    direction LR
    gateway["<b>Gateway</b><br/>[Nginx]<br/>Single public origin, rate limiting,<br/>security headers, hides internal routes"]
    web["<b>Web application</b><br/>[React, TypeScript, PDF.js]<br/>Upload, live watermark editor,<br/>comparison and download"]
    docapi["<b>Document Service API</b><br/>[Python, FastAPI]<br/>Validates uploads, stores originals,<br/>metadata, ownership and expiry"]
    cleanup["<b>Document cleanup</b><br/>[Python process]<br/>Deletes expired files<br/>when no job is active"]
    jobapi["<b>Job Service API</b><br/>[Python, FastAPI, CQRS]<br/>Accepts jobs (202), reports status,<br/>serves previews and signed downloads"]
    jobevents["<b>Job event consumer</b><br/>[Python worker]<br/>Applies worker events to job state<br/>and requests previews"]
    processing["<b>Processing worker</b><br/>[Python, PyMuPDF, pikepdf, OpenCV]<br/>Layout analysis and watermark<br/>composition in a bounded subprocess"]
    preview["<b>Preview worker</b><br/>[Python, PyMuPDF]<br/>Renders original and result<br/>pages to PNG"]
    broker[("<b>Message broker</b><br/>[RabbitMQ]<br/>Durable queues with retry<br/>and dead-letter queues")]
    docdb[("<b>Document database</b><br/>[PostgreSQL]<br/>Documents, outbox")]
    jobdb[("<b>Job database</b><br/>[PostgreSQL]<br/>Jobs, settings snapshots,<br/>received events, outbox")]
    procdb[("<b>Processing database</b><br/>[PostgreSQL]<br/>Receipts, outbox")]
    prevdb[("<b>Preview database</b><br/>[PostgreSQL]<br/>Receipts, outbox")]
    files[("<b>Private file storage</b><br/>[RustFS, S3 API]<br/>Originals, logo assets,<br/>results and previews")]
  end

  user -- "Uses [HTTPS]" --> gateway
  gateway -- "Serves static files" --> web
  gateway -- "/api/session, /api/documents [HTTP/JSON]" --> docapi
  gateway -- "/api/jobs [HTTP/JSON]" --> jobapi
  docapi -- "Reads/writes [SQL]" --> docdb
  docapi -- "Stores originals [S3]" --> files
  docapi -- "Releases jobs before a delete<br/>[internal HTTP]" --> jobapi
  cleanup -- "Finds expired documents [SQL]" --> docdb
  cleanup -- "Checks active jobs [internal HTTP]" --> jobapi
  cleanup -- "Deletes files [S3]" --> files
  jobapi -- "Checks document ownership<br/>[internal HTTP]" --> docapi
  jobapi -- "Writes jobs and outbox [SQL]" --> jobdb
  jobapi -. "ProcessingRequested [AMQP]" .-> broker
  broker -. "ProcessingRequested" .-> processing
  processing -- "Receipts [SQL]" --> procdb
  processing -- "Reads source, writes result [S3]" --> files
  processing -. "ProcessingStarted / Completed / Failed" .-> broker
  broker -. "Job events" .-> jobevents
  jobevents -- "Updates job state [SQL]" --> jobdb
  jobevents -. "PreviewRequested" .-> broker
  broker -. "PreviewRequested" .-> preview
  preview -- "Receipts [SQL]" --> prevdb
  preview -- "Writes preview PNGs [S3]" --> files
  preview -. "PreviewReady / PreviewFailed" .-> broker
  jobapi -- "Reads results and previews [S3]" --> files
```

All four databases run on one PostgreSQL server, but each has a separate owner and credentials; a service cannot open another service's database. The C4 containers above are applications and data stores. They map to Docker containers one to one today, but a C4 container is a logical concept, not a Docker container.

## Level 3: Component (Job Service API)

Question: how is the Job Service API organised internally? This container has the richest logic: it accepts commands, answers queries, and enforces ownership, expiry and idempotency.

```mermaid
flowchart TB
  gateway["<b>Gateway</b><br/>[Nginx]"]
  docapi["<b>Document Service API</b><br/>[Container]"]

  subgraph jobapi["Job Service API [Container: Python, FastAPI]"]
    direction TB
    routes["<b>HTTP endpoints</b><br/>[FastAPI routes, services/job.py]<br/>Bind and validate requests, call one handler,<br/>map domain errors to HTTP status codes"]
    auth["<b>Session and origin guard</b><br/>[common/auth.py]<br/>Signed session cookie, Origin check,<br/>signed download tokens, internal token"]
    contracts["<b>Request contracts</b><br/>[Pydantic, common/contracts.py]<br/>JobRequest and WatermarkSettings:<br/>allowed fields and value ranges"]
    subgraph write["Write side (commands)"]
      submit["<b>SubmitJobHandler</b><br/>Idempotent request ID, document checks,<br/>logo snapshot, job + outbox in one transaction"]
      release["<b>ReleaseDocumentJobsHandler</b><br/>Refuses while jobs are active,<br/>otherwise expires the document's jobs"]
    end
    subgraph read["Read side (queries)"]
      status["<b>GetJobStatusHandler</b><br/>Owned, unexpired job to JobStatusDto<br/>with a fresh signed download URL"]
      owned["<b>GetOwnedJobHandler</b><br/>Owned, unexpired job record<br/>for downloads and previews"]
      activity["<b>GetDocumentActivityHandler</b><br/>Reports whether a document<br/>has active jobs"]
    end
    repo["<b>PostgresJobRepository</b><br/>[psycopg]<br/>Job queries, inserts, releases;<br/>writes ProcessingRequested to the outbox"]
    directory["<b>HttpDocumentDirectory</b><br/>[httpx]<br/>Ownership and metadata lookups"]
    assets["<b>StorageAssetStore</b><br/>[boto3]<br/>Copies logo assets into the job prefix"]
    outbox["<b>Outbox publisher</b><br/>[background thread, common/broker.py]<br/>Publishes outbox rows with confirms"]
  end

  jobdb[("<b>Job database</b><br/>[PostgreSQL]")]
  broker[("<b>RabbitMQ</b>")]
  files[("<b>File storage</b><br/>[S3]")]

  gateway -- "/api/jobs [HTTP/JSON]" --> routes
  docapi -- "/internal/documents/{id}/release,<br/>/activity [HTTP]" --> routes
  routes -- "Authenticates caller" --> auth
  routes -- "Validates body" --> contracts
  routes -- "Sends command" --> submit
  routes -- "Sends command" --> release
  routes -- "Sends query" --> status
  routes -- "Sends query" --> owned
  routes -- "Sends query" --> activity
  submit --> repo
  submit --> directory
  submit --> assets
  release --> repo
  status --> repo
  owned --> repo
  activity --> repo
  repo -- "SQL" --> jobdb
  outbox -- "Reads unpublished rows [SQL]" --> jobdb
  outbox -. "AMQP" .-> broker
  directory -- "Internal HTTP" --> docapi
  assets -- "S3" --> files
```

Handlers depend on small interfaces (`JobRepository`, `DocumentDirectory`, `AssetStore`), which FastAPI's dependency injection provides at runtime and unit tests replace with in-memory fakes. These are components inside one deployed container, not separate microservices.

## Dynamic view: submit a watermark job

Question: what happens, in order, when a user applies a watermark?

```mermaid
sequenceDiagram
  autonumber
  actor U as Document owner
  participant W as Web application
  participant G as Gateway
  participant J as Job Service API
  participant D as Document Service API
  participant DB as Job database
  participant Q as RabbitMQ
  participant P as Processing worker
  participant E as Job event consumer
  participant V as Preview worker

  U->>W: Apply watermark
  W->>G: POST /api/jobs {document_id, request_id, settings}
  G->>J: forward (rate limited)
  J->>J: session + Origin check, validate JobRequest
  J->>D: GET /internal/documents/{id}?owner=...
  D-->>J: 200 metadata (404 or 410 if unavailable)
  J->>DB: INSERT job + outbox row (one transaction)
  J-->>W: 202 {id, status: QUEUED}
  J-)Q: outbox publisher sends ProcessingRequested
  Q-)P: deliver (prefetch 1, manual ack)
  P-)Q: ProcessingStarted, then ProcessingCompleted {result_key}
  Q-)E: deliver job events
  E->>DB: guarded state transition, dedupe event ID
  E-)Q: PreviewRequested
  Q-)V: deliver
  V-)Q: PreviewReady
  Q-)E: deliver
  E->>DB: status COMPLETED
  loop every 1.6 seconds until terminal
    W->>J: GET /api/jobs/{id}
    J-->>W: 200 JobStatusDto (download_url when ready)
  end
  U->>W: Download
  W->>J: GET /api/jobs/{id}/download?token=...
  J-->>W: 200 application/pdf
```

If processing fails, the worker retries twice after five seconds, then emits `ProcessingFailed` and the job ends in `FAILED`. If preview rendering fails, the job ends in `COMPLETED_WITH_PREVIEW_ERROR` and the PDF is still downloadable.

## Deployment view

Question: where do the containers run today, and where are they intended to run?

```mermaid
flowchart LR
  subgraph laptop["Developer machine: Docker Desktop (current)"]
    direction TB
    gw["gateway<br/>nginx:1.28-alpine<br/>127.0.0.1:8080 → 80"]
    fe["frontend<br/>multi-stage Node → Nginx"]
    be["document, job, job-events,<br/>processing, preview, cleanup<br/>cleardoc-backend image,<br/>read-only, non-root"]
    infra["postgres:17, rabbitmq:4.1,<br/>rustfs (pinned digest)<br/>named volumes"]
  end
  subgraph ci["GitHub Actions (current)"]
    tests["Unit tests, frontend build,<br/>Compose integration tests"]
    ghcr[("GHCR images<br/>cleardoc-backend, cleardoc-frontend")]
  end
  subgraph planned["Planned hosting (not deployed)"]
    vercel["Vercel: web application"]
    railway["Railway: gateway/APIs, workers,<br/>PostgreSQL, RabbitMQ"]
    s3[("Managed S3 bucket")]
  end
  tests -- "push to main passes" --> ghcr
  ghcr -. "future deploy step" .-> railway
```

Only the gateway publishes a port, and only on loopback. Public hosting needs HTTPS, `COOKIE_SECURE=true`, the public `PUBLIC_ORIGIN`, scoped storage credentials and a managed bucket before it is enabled.
