# API and Event Contracts

## Public endpoints

All public API routes pass through the gateway. Mutating requests must include the configured Origin and the session cookie created by `GET /api/session`.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/session` | Create or reuse an anonymous session; return upload limits |
| GET | `/api/sample` | Download the built-in PDF sample |
| POST | `/api/documents` | Upload multipart field `file`; return document metadata |
| GET | `/api/documents/{id}/original` | Retrieve the original PDF for the owning session |
| POST | `/api/jobs` | Submit an addition job; return HTTP 202 and a job ID |
| GET | `/api/jobs/{id}` | Read job state, preview availability, and a fresh download URL |
| GET | `/api/jobs/{id}/preview/{original|result}/{page}` | Retrieve a zero-indexed PNG page |
| GET | `/api/jobs/{id}/download?token=...` | Download the processed PDF with a valid token and session |

Example job request:

```json
{
  "document_id": "<document UUID>",
  "request_id": "<unique client-generated UUID>",
  "operation": "add",
  "settings": {
    "schema_version": 1,
    "template_id": "draft",
    "text": "DRAFT",
    "color": "#64746c",
    "opacity": 0.2,
    "font_size": 60,
    "rotation": 45,
    "position": "center"
  }
}
```

Reusing a request ID with the same document and settings returns the existing job. Reusing it with different data returns 409. Invalid inputs return 415 or 422, oversized files return 413, missing sessions return 401, unauthorized or expired download tokens return 403, unknown or foreign-owned resources return 404, and expired documents return 410.

## Event envelope

Every event contains `event_id`, `job_id`, `correlation_id`, `schema_version`, `type`, `timestamp`, and `data`. IDs are UUIDs. Schema version is 1. The job ID is also the correlation ID for the first release.

| Event | Destination queue | Data |
| --- | --- | --- |
| ProcessingRequested | processing | document_id, source_key, settings snapshot |
| ProcessingStarted | job-events | empty object |
| ProcessingCompleted | job-events | result_key |
| ProcessingFailed | job-events | error |
| PreviewRequested | preview | document_id, source_key, result_key |
| PreviewReady | job-events | previews: original and result key arrays |
| PreviewFailed | job-events | error |

Queues also have `.retry` and `.dead` counterparts. Retry messages return to the original queue after five seconds. Publisher confirms and mandatory routing detect failed delivery. Consumers validate the envelope; malformed messages eventually go to the dead-letter queue.

## Job states

```mermaid
stateDiagram-v2
  [*] --> QUEUED
  QUEUED --> PROCESSING
  QUEUED --> GENERATING_PREVIEW: completion received before started
  PROCESSING --> GENERATING_PREVIEW
  QUEUED --> FAILED
  PROCESSING --> FAILED
  GENERATING_PREVIEW --> COMPLETED
  GENERATING_PREVIEW --> COMPLETED_WITH_PREVIEW_ERROR
```

Late start events cannot regress completed jobs. Duplicate event IDs are ignored. A processed PDF is available once the job reaches GENERATING_PREVIEW, even before the preview finishes. The UI presents a download button after a terminal success state.

## Internal interfaces

Document lookup and active-job lookup require the internal service token and are not exposed by the gateway. The gateway does not expose OpenAPI documentation or infrastructure management consoles in this first deployment.

## Observability

Worker logs include role, job ID, retry attempt, and error type. API health endpoints check database connectivity. Worker health checks use a heartbeat file. Distributed tracing, queue dashboards, and automated dead-letter replay are future work. Gateway access logs exclude query strings so signed download tokens are not logged.


## Operations

`POST /api/jobs` accepts three `operation` values. Request-ID conflict detection includes operation and settings, and `ProcessingRequested.data.operation` is propagated to workers; older events without it default to `add`.

| Operation | Source | Settings | Result |
| --- | --- | --- | --- |
| `add` | PDF, PNG, JPEG | Watermark settings (below) | Processed PDF, then previews |
| `prepare_layers` | PDF | `{ "page": 1 }`, one-based and validated against the document | Private foreground PNG and detected layout for one page |
| `prepare_image_layers` | PNG, JPEG | `{}` | Private foreground PNG and detected layout |

Preparation jobs use the same outbox, queue, subprocess limits, receipts, ownership and expiry rules. They finish at COMPLETED without a result PDF or preview job. Status reports `text_mask_ready`; authenticated `GET /api/jobs/{id}/text-mask` serves the PNG, or 409 while unavailable. Despite the historical endpoint and column names, the editing preview composites this foreground above the whole watermark; it is not a clipping mask. Export recomputes layers on the server rather than trusting a client artifact.

## Upload types

Upload accepts PDF, PNG, and JPEG. Document metadata includes `source_type` (`pdf`, `png`, `jpeg`); existing rows default to `pdf`. Original responses use the corresponding MIME type. Image conversion occurs in the processing subprocess; the preview worker also converts original images for PDF-page comparison.

## Watermark settings

- `layer`: `under_content` for PDFs (the default) or `under_image` for PNG/JPEG. The Job API rejects a layer that does not match the uploaded type.
  - `under_content` keeps a native vector watermark below original text, paths and images, moving only a recognized leading solid page background below it. Full-page image-only scans, including scans with an invisible OCR text layer, use the same raster layout analysis as `under_image` instead. Unrecognized opaque backgrounds may cover the watermark.
  - `under_image` classifies text, framed tables, figures and colour panels on a plain background, composites them above the whole watermark with matted (soft) edges, and paints a paper backing beneath the watermark under them. It cannot recover exact layers from a flattened photo.
- `page_scope` (`all`, `current`, `selected`) and `pages` (one-based numbers). All-page mode requires an empty list; current-page mode requires exactly one number; selected mode requires a nonempty unique list. The Job API validates document bounds and the worker validates again.
- `position` (`center`, `top`, `bottom`, `left`, `right`, `custom`) with `position_x` and `position_y` as finite percentages from 0 through 100 (default 50). Custom coordinates describe the watermark center in visible page coordinates, after rotation normalization. Each selected page clamps the rotated box inside the 24pt margin. Settings without coordinates keep preset behavior.
- `opacity` is 0–1. The queue carries the immutable settings snapshot; all placement remains in processing workers.

## Image and custom templates

`WatermarkSettings` accepts `kind` (`text`, `image`, `image_text`), `image_document_id`, `image_width` (24–400 points) and `image_aspect_ratio` (preview hint). Upload PNG/JPEG assets through the private Document API; image templates require an asset and use the same layer as the uploaded document. The server checks image type, 5 MB size, ownership and expiry through the Document service. It snapshots asset bytes to the target job's private object prefix and includes only the generated `asset_key` in the transactional ProcessingRequested event. The processing worker validates/decode-checks the image, uses its actual aspect ratio, and never accepts a client object-storage key. Native text captions are kept as text in exported PDFs. Existing request idempotency and immutable completed job settings apply. Template definitions (up to 20) are browser-local metadata, not a new service/database.

## Removed operations and layers (November 20, 2026)

The `analyze`, `remove`, `prepare_image`, and `prepare_background` operations and the `front`, `behind`, `protect_text`, `protect_image`, and `protect_background` layers were removed. Requests that use them return 422. Completed jobs created with them remain readable and downloadable until they expire, because status and download read the stored snapshot without revalidating it. A queued job with removed settings fails permanently instead of retrying. The worker image no longer installs Tesseract OCR.

## Detected layout (November 20, 2026)

Both preparation operations return a detected layout as well as the foreground PNG. `ProcessingCompleted.data.layout` is stored by the Job service in the nullable `jobs.layout` JSONB column and exposed as `layout` in `GET /api/jobs/{id}` (null for other operations and older jobs):

```json
{
  "version": 1,
  "counts": { "text": 4, "table": 0, "figure": 0, "panel": 2 },
  "regions": [{ "kind": "panel", "x0": 0.316, "y0": 0.368, "x1": 0.689, "y1": 0.833 }]
}
```

Raster pages (images and scans) also include `paper`, a `#rrggbb` colour: the foreground PNG has matted, semi-transparent edges, and clients draw this colour beneath the watermark under every non-transparent foreground pixel, as the export does with its per-pixel paper backing. Region kinds are `text`, `table`, `figure` and `panel`. A panel is a colour-filled card, callout or band; regions inside a panel are not listed separately. Jobs prepared before panel detection have no `panel` count.

Coordinates are fractions of the unrotated page (the same frame as the foreground PNG). At most 400 regions are returned. Regions are informational: export recomputes the layout independently and never trusts browser-supplied regions. The processing subprocess writes only its JSON result to stdout; library output is redirected to stderr.
