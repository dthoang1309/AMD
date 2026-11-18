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


## Selective removal extension

`POST /api/jobs` now accepts `operation` values `add`, `analyze`, and `remove`.
- `add`: existing watermark settings.
- `analyze`: empty settings object `{}`. Queued processing returns a completed job with `candidates: [{id, text, pages}]`, using one-based page numbers. No result download is created.
- `remove`: settings `{ "candidate_ids": ["<sha256>"] }`. The worker independently revalidates all candidates and rejects stale or unsupported IDs.

Job status includes `operation` and nullable `candidates`. Request-ID conflict detection includes operation and settings. `ProcessingRequested.data.operation` is propagated to workers; older events without it default to `add`. Analysis `ProcessingCompleted` carries candidates and skips preview generation; normal processing still carries `result_key` and schedules preview generation. Result downloads use `cleardoc-cleaned.pdf` for removal. Ownership, signed downloads, retries, and retention rules remain unchanged.


## October 16 scope: image/PDF watermarking

Upload accepts PDF, PNG, and JPEG. Document metadata includes `source_type` (`pdf`, `png`, `jpeg`); existing rows default to `pdf`. Original responses use the corresponding MIME type. Image conversion occurs in the processing subprocess; the preview worker also converts original images for PDF-page comparison.

Watermark settings v2 adds `layer` (`front` or `behind`), `page_scope` (`all`, `current`, `selected`), `pages` (one-based numbers), and `left`/`right` positions. Opacity is 0–1. All-page mode requires an empty list; current-page mode requires exactly one number; selected mode requires a nonempty unique list. The Job API validates document bounds and the worker validates again. Version 1 requests default to foreground and all pages. The frontend exposes only addition under the revised product scope; legacy analysis/removal APIs are retained for compatibility.

## Custom placement (October 16, 2026)

### Background-only placement (November 13, 2026)

New UI submissions use `layer: "protect_background"` for PDF/PNG/JPEG. `operation: "prepare_background"` accepts `{ "page": 1 }` with a one-based page validated against the document, and uses the existing private `text_mask_key` / `text_mask_ready` / `/text-mask` transport. For this operation the artifact is an RGBA allowed-background mask, not an original-pixel cutout. Preparation retains the queue, outbox, receipt, ownership and expiry rules. It completes without a downloadable PDF; add jobs recompute selected-page masks and follow normal preview/download processing.

The detector estimates flat perimeter paper color, finds connected matching background and excludes native PDF drawing/image bounds except full-page backgrounds. It does not invoke OCR. Existing PDF content stays intact; only the added watermark is rasterized and alpha-masked. No clear background yields an explicit failure. This is approximate, conservative segmentation rather than semantic layer reconstruction. Prior prepare_image/protect_image/protect_text modes remain compatible.

### OCR-assisted PNG/JPEG text protection (November 13, 2026)

`POST /api/jobs` additionally accepts `operation: "prepare_image"` with `settings: {}` for PNG/JPEG documents only. It uses the existing transactional outbox, processing queue, subprocess limits, receipts and idempotent event consumer. The worker stores a private RGBA glyph cutout and emits `ProcessingCompleted.data.text_mask_key`. Job service owns the new nullable `jobs.text_mask_key` column. Preparation finishes at COMPLETED without generating a result PDF or preview job. Status adds `text_mask_ready`; authenticated `GET /api/jobs/{id}/text-mask` serves the PNG after ownership/expiry checks, or 409 while unavailable. Document retention deletes the cutout together with other document artifacts.

Add jobs accept `layer: "protect_image"` only for image uploads. The worker runs local Tesseract eng+vie OCR, estimates ink within detected word regions, inserts the watermark above the image, then restores original detected ink pixels on top. No OCR-recognized text is stored or logged. Preparation and export use the same algorithm; export recomputes rather than trusting a client mask. Timeout, unavailable OCR, too many regions, or no reliable words produce explicit failures. Detection is approximate and is not offered for scanned PDFs. Existing layers and completed snapshots remain compatible.

The additional `layer: "protect_text"` mode separates native text and background artwork, inserts the watermark, then overlays the original native text with embedded fonts. It no longer clips rectangular text bounds. Opaque glyphs stay above the watermark; original translucent text stays translucent. Text covered by artwork may become visible when lifted. Image/scan/outlined letters cannot be separated. Selected pages without visible native text or with pending redaction annotations fail with an explanatory error. Links are restored after separation. Image uploads disable this option. Live preview is approximate; processed output is authoritative. Queue delivery is unchanged.

WatermarkSettings accepts position `custom`, position_x and position_y as finite percentages from 0 through 100 (default 50). They describe the watermark center in visible page coordinates, after rotation normalization. Each selected page clamps the rotated text box inside the existing 24pt margin. Legacy settings without coordinates retain preset behavior. The queue carries the immutable settings snapshot; all placement remains in processing workers.


### Intact watermark layers (November 13 revision)

New PDF drafts use `layer: under_content`; standalone PNG/JPEG drafts use `layer: under_image`. PDF processing keeps native watermark text below original text, paths and images, moving only a recognized leading solid page background below it. Unrecognized opaque backgrounds may cover the watermark. Image processing approximates foreground pixels on a plain background; it cannot recover exact layers from a flattened photo.

`prepare_layers` accepts `{ "page": 1 }` for PDFs. `prepare_image_layers` accepts `{}` for PNG/JPEG. Both run through the existing queue and return a private foreground PNG through `/api/jobs/{id}/text-mask` when `text_mask_ready` is true. Despite the legacy endpoint name, the new preview composites this foreground above the intact watermark rather than clipping the watermark with a mask. Existing owner checks, expiration, outboxes and idempotency apply. Legacy operations remain compatible.


### Image and custom templates

`WatermarkSettings` accepts `kind` (`text`, `image`, `image_text`), `image_document_id`, `image_width` (24–400 points) and `image_aspect_ratio` (preview hint). Upload PNG/JPEG assets through the private Document API; image templates require an asset and support front/behind/under_content/under_image layers. The server checks image type, 5 MB size, ownership and expiry through the Document service. It snapshots asset bytes to the target job's private object prefix and includes only the generated `asset_key` in the transactional ProcessingRequested event. The processing worker validates/decode-checks the image, uses its actual aspect ratio, and never accepts a client object-storage key. Native text captions are kept as text in exported PDFs. Existing request idempotency and immutable completed job settings apply. Template definitions (up to 20) are browser-local metadata, not a new service/database.
