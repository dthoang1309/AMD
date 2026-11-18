# ClearDoc

A document watermarking coursework project built with Python, FastAPI, React, and independently deployed workers.

## Current scope

Document preview includes 50–300% zoom in 25% steps, plus Fit to restore the responsive fitted width. Zoom is available in editing, results, and side-by-side comparison. Scroll inside the preview to explore enlarged pages. Zoom affects viewing only, resets for a new file, and is not saved across reloads. PDF editing canvases render at a higher bounded resolution when zoomed; processed preview images retain their existing resolution.

Upload PDF/PNG/JPEG, customize watermark text, and export PDF. Layer order is automatic and no longer uses the detected-empty-background mask. A whole vector watermark is placed beneath content rather than cut into disconnected pieces. Templates, opacity, rotation, dragging, page selection and preview zoom remain available.

**PDF:** native content remains above the watermark, including text, colored boxes and embedded PNG/JPEG images. A safely recognized leading solid rectangular page background is moved below the watermark. The parser handles page transforms and a near-full-page rectangle (at least 94% crop coverage); patterns, clipping/transparency state and nested-form backgrounds are not guessed. Unrecognized opaque backgrounds may still hide the watermark. Opaque figures hide the portion underneath; this is expected layer occlusion. Watermark text remains selectable/vector, original fonts and links are retained, and unselected pages remain unchanged. This is PDF paint order, not separately editable Photoshop layers.

**Standalone PNG/JPEG:** a local approximation separates original foreground pixels from a dominant plain edge-background color. The original image remains below the whole vector watermark; detected foreground pixels (text and colored artwork) are composited back above it. It does not erase rectangular word bands or restrict watermark visibility to border-connected empty regions. A one-pixel margin protects antialiased edges. Images with complex edge backgrounds fail explicitly. Background-colored details, white interiors of figures, gradients, low contrast, photographs and transparency can be ambiguous; inspect the preview and output. This cannot reconstruct true layers from every flattened image and does not make image text selectable. No OCR is required by the current default; legacy OCR APIs remain compatible.

A queued per-page preparation supplies a private transparent foreground preview; Apply waits until it is ready. Preview is approximate (rasterized foreground up to 2,000 pixels on its longest side for PDFs); export uses native PDF objects for PDF inputs. Switching pages or reloading may prepare again. Originals remain unchanged and all artifacts expire with the document. New exports must be generated to replace older masked results.

Limits: 20 MB per upload, 50 PDF pages, 16 megapixels / 12,000 pixels per side for images. Images are EXIF-normalized. Watermark input uses printable ASCII with Helvetica. Damaged/password-protected PDFs and animated images are rejected. Legacy modes and completed job snapshots remain API-compatible.

## Start locally

Requirements: Docker Desktop with Linux containers and Docker Compose. Local Python 3.13 and Node.js 24 are useful for tests and development but are not required to run the containers.

From the project root in PowerShell:

```powershell
.\scripts\setup.ps1
docker compose build document frontend
docker compose up -d --no-build
```

Open **http://localhost:8080**. Select **Try a sample** to exercise the workflow without preparing a file.

Only the gateway is exposed, on loopback port 8080. PostgreSQL, RabbitMQ, object storage, and internal service endpoints are not published to the host network.

```powershell
docker compose ps
docker compose logs --tail 50 processing preview job-events
docker compose stop
docker compose start
```

`docker compose stop` preserves stored files and database volumes. Do not remove volumes unless you intend to discard the local data. Database initialization credentials apply when the volume is first created; editing `.env` does not rotate existing database passwords.

## Architecture

```mermaid
flowchart LR
  Browser --> Gateway[Nginx gateway]
  Gateway --> Web[React frontend]
  Gateway --> Documents[Document API]
  Gateway --> Jobs[Job API]
  Documents --> DocumentDB[(Document database)]
  Jobs --> JobDB[(Job database and outbox)]
  Jobs --> Rabbit[RabbitMQ]
  Rabbit --> Processing[Python processing worker]
  Processing --> ProcessingDB[(Receipt database and outbox)]
  Processing --> Rabbit
  Rabbit --> Events[Job event consumer]
  Events --> JobDB
  Events --> Rabbit
  Rabbit --> Preview[Python preview worker]
  Preview --> PreviewDB[(Receipt database and outbox)]
  Preview --> Rabbit
  Documents --> Storage[(Private S3 storage)]
  Processing --> Storage
  Preview --> Storage
  Jobs --> Storage
```

The Job API and event consumer belong to the same service and own the same database. The cleanup process belongs to Document Service. Each business service has a separate database and database user. Common code contains technical helpers and message contracts, not shared database access across services.

RustFS supplies S3-compatible local object storage. Its image is pinned by digest. The original MinIO image was unavailable during setup; the S3 client abstraction allows a managed provider to replace RustFS later.

## Reliability

- The Job API writes job state and the processing request to a transactional outbox.
- Workers use manual acknowledgements, durable queues, publisher confirmations, and a prefetch count of one.
- Result receipts and completion events are stored in a single database transaction.
- Duplicate deliveries are serialized by a PostgreSQL transaction lock and deduplicated by job ID.
- Job events are deduplicated by event ID and applied through guarded state transitions.
- Transient failures receive two retries after the initial attempt, with a five-second delay. Exhausted messages enter a dead-letter queue.
- Document processing runs in a subprocess with a 60-second timeout; preview rendering has a 120-second timeout.
- If preview generation fails, the processed PDF remains downloadable.
- API submissions include a client request ID to safely retry interrupted requests.

The first release uses SQL initialization guarded by an advisory lock. Versioned database migrations should be introduced before changing deployed schemas. Worker health checks report stalled processes; automatic remediation beyond container restart on process exit is not implemented.

## Privacy and retention

Anonymous sessions use signed, HttpOnly, SameSite cookies. Every document, result, and preview request checks session ownership. Mutations require the configured application Origin. Download links expire after 15 minutes and also require the original browser session. A new link can be generated while the document is available.

Files become inaccessible after 24 hours. Cleanup runs every minute and postpones deleting documents with active jobs. Metadata is currently retained for coursework diagnostics; metadata retention is a future task. Local services share an object-store credential; per-service storage policies are required before public deployment.

Generated secrets live in ignored `.env`. Never commit that file or log signed URLs. Use `COOKIE_SECURE=true`, HTTPS, and the correct `PUBLIC_ORIGIN` when deploying publicly.

## Development and verification

Drag the outlined watermark in the editing preview to set a custom position, or enter **Horizontal %** and **Vertical %**. Coordinates locate its center relative to the visible page (left/top = 0, right/bottom = 100). Arrow keys move it by 1 percent; Shift+Arrow moves it by 5 percent. Each selected page uses the same relative position, constrained by text size and page margins. The editing outline stays visible over content even for transparent/background watermarks, but is never exported. **Use another file** appears immediately before **Apply watermark** or **Download PDF** in the bottom action bar. There is no Placement dropdown; browser Back/Forward navigation remains available.

Use browser Back and Forward to move through Upload (`#upload`), Customize (`#studio`), and Result (`#result`). Back from a result restores the editable draft; another Back returns to upload. Forward reopens the existing result without resubmitting. Processing continues in the background and does not navigate users away from their chosen step. Downloads do not navigate the tab. Only the current document and latest job are retained, not a history of previous files or result versions.

The workspace is English-only and opts out of automatic browser translation to prevent translation tools from replacing React-managed text nodes. If a previously translated tab turns blank, restore the original language and reload. A rendering error now shows a recovery screen; reloading restores available saved workspace references without clearing storage.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m pytest backend/tests -q
.\.venv\Scripts\python.exe scripts/smoke_test.py
.\.venv\Scripts\python.exe scripts/watermark_scope_smoke_test.py
.\.venv\Scripts\python.exe scripts/image_text_smoke_test.py
.\.venv\Scripts\python.exe scripts/background_smoke_test.py
.\.venv\Scripts\python.exe scripts/layers_smoke_test.py
.\.venv\Scripts\python.exe scripts/template_smoke_test.py
.\.venv\Scripts\python.exe scripts/removal_smoke_test.py
.\.venv\Scripts\python.exe scripts/resilience_test.py
.\.venv\Scripts\python.exe scripts/preview_failure_test.py
```

The image-text smoke test uses Windows Arial to generate bilingual fixtures and requires the updated OCR-enabled Compose stack. The unit tests mock OCR calls; actual detection is verified by the integration smoke test.

The smoke test requires the running Compose stack. It verifies actual processing, previews, validation, duplicate submissions, text preservation, private access, and signed downloads. Generated test artifacts are saved under ignored `artifacts/`.

Resilience tests are local-only: they restart this project's workers and alter only their own disposable documents. Do not run them while other users depend on the local instance or against a public deployment.

For frontend development, run `npm ci` followed by `npm run dev` inside `frontend/`. The Vite server proxies API calls to the local gateway. If using the Vite origin, set `PUBLIC_ORIGIN=http://localhost:5173` in `.env` and recreate API containers; restore it to port 8080 for the standard Compose UI.

## Deployment direction

The agreed target is Vercel for the frontend and Railway for backend services, workers, and infrastructure. Nothing is deployed publicly yet. The current UI assumes a same-origin `/api` path. Before splitting hosts, configure a same-origin proxy or explicitly implement cross-origin authentication, API URLs, and CORS. Map Compose services individually to Railway, provision persistent storage, and use a managed S3 bucket where appropriate.

## Licenses

PyMuPDF is offered under AGPL/commercial terms. Review its current license and distribution obligations before publishing or distributing this application. This repository does not grant a license to third-party dependencies or claim that coursework use waives their terms. RustFS and other dependencies retain their respective licenses.

## Roadmap

1. Complete and verify the first PDF addition workflow.
2. Add longer-lived template libraries and stronger layout checks.
3. Implement supported DOCX operations and isolated conversion previews.
4. Expand only within the revised image/PDF watermarking scope agreed with the user.
5. Add versioned migrations, broader observability, dead-letter replay tooling, and deployment configuration.

All code, comments, user-facing content, and documentation must remain in English.


## Workspace recovery

The current tab saves document references, selected action, watermark settings, removal selections, preview page, comparison mode, and job ID in sessionStorage. Reload restores the workspace and verifies document ownership and expiration through `GET /api/documents/{id}` before enabling editing. Saved jobs are refreshed from the API; active jobs resume polling. Unavailable files reset to upload with an explanation; temporary connection failures retain saved state for retry. File bytes, session credentials, and signed download URLs are not stored in sessionStorage. Closing a tab may clear this state; it is not an account-based document history.

Image background estimation samples inside page margins to tolerate thin scan/screenshot borders. Complex or nonuniform backgrounds remain approximate.

Full-page image-only PDF scans now use plain-background foreground separation per selected page. Mixed documents retain native text/vector processing for other pages. Original scan pixels are preserved below the vector watermark, with detected foreground above it. This is approximate, not OCR reconstruction; opaque figures still cover the watermark. Unsupported scan backgrounds report an error. Scan output may be larger because it includes a protected foreground image.

### Custom watermark templates

Choose **Add template** to save a named Text, Logo / image, or Image + text template. PNG transparency is preserved; JPEG images keep their opaque background. PNG/JPEG assets are limited to 5 MB and existing image validation limits. Drag placement, image width, caption size, rotation, opacity, and page selection apply to preview and export. Text/captions currently support printable English characters (up to 60).

Up to 20 template definitions are stored in this browser. Image assets are private to the upload session and expire after 24 hours; expired assets must be uploaded again. Deleting a template removes its browser entry; private files follow normal expiry. Jobs snapshot their image asset before queueing, so accepted results do not depend on a later template selection. No bytes are stored in settings, queue messages, or browser storage.
