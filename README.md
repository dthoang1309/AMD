# ClearDoc

A document watermarking coursework project built with Python, FastAPI, React, and independently deployed workers.

## Current scope

Document preview includes 50–300% zoom in 25% steps, plus Fit to restore the responsive fitted width. Zoom is available in editing, results, and side-by-side comparison. Scroll inside the preview to explore enlarged pages. Zoom affects viewing only, resets for a new file, and is not saved across reloads. On desktop the preview panel stays in place while the controls scroll and fills the window height; 100% (Fit) shows the whole page. PDF editing canvases render at a higher bounded resolution when zoomed; processed preview images retain their existing resolution.

Upload a PDF or an image (PNG, JPEG, WebP, AVIF, HEIC/HEIF, GIF, BMP or TIFF), customize the watermark, and export PDF. Layer order is automatic and no longer uses the detected-empty-background mask. A whole vector watermark is placed beneath content rather than cut into disconnected pieces. The editor has one section per decision: **Watermark** (Text or Image, with optional caption), **Position** (a nine-spot grid plus free dragging), **Style**, an optional **Note line**, **Pages**, and **Your templates**. Opacity, rotation, page selection and preview zoom remain available.

**PDF:** native content remains above the watermark, including text, colored boxes and embedded PNG/JPEG images. A safely recognized leading solid rectangular page background is moved below the watermark. The parser handles page transforms and a near-full-page rectangle (at least 94% crop coverage); patterns, clipping/transparency state and nested-form backgrounds are not guessed. Unrecognized opaque backgrounds may still hide the watermark. Opaque figures hide the portion underneath; this is expected layer occlusion. Watermark text remains selectable/vector, original fonts and links are retained, and unselected pages remain unchanged. This is PDF paint order, not separately editable Photoshop layers.

**Standalone PNG/JPEG and scanned PDF pages: layout analysis.** Before watermarking, a detection copy of the page is enhanced: scan shading is flattened with a robust quadratic paper-illumination fit, and strokes are sharpened with unsharp masking (small images are upscaled for classification). The page is then classified into four kinds of content:

- **Text** – glyph pixels, grouped into lines by row profile. Letters are protected pixel by pixel, so the watermark remains visible between lines and letters.
- **Framed tables** – ruled grids with at least two horizontal and two vertical rules, one of them with three or more, and at least six rule intersections. Rules, cell text and shaded cells stay above the watermark; blank cell interiors show the watermark beneath the grid, matching native PDF behavior. A page border is not a table.
- **Figures** – photos, diagrams and other large non-text artwork. A photograph (mostly continuous tone) stays above the watermark as a whole rectangle, including light areas inside it. Line art – maps, drawings and diagrams inked on paper, typical of black-and-white scans – is protected stroke by stroke like text, because its light areas are the paper itself; the watermark then shows through them as one continuous shape.
- **Colour panels** – slide cards, callouts, caption bands and filled boxes, together with the text and images inside them. A panel is a large, uniformly coloured, nearly rectangular fill (rounded corners allowed) with a sharp edge; it may differ from the paper by only a few colour levels, such as a white card on an off-white slide. The whole panel stays above the watermark as one unit, as filled shapes do in native PDFs, so the watermark shows only on the surrounding paper. A pasted picture or card with a thin uniform frame counts too: the frame, a textured background inside it and everything drawn on it form one panel, and text that nearly fills a band does not split it. Soft scan shading and JPEG noise are not panels; shaded table rows belong to their table and flat areas inside photos to their figure.

Enhancement is used only for recognition: exported pixels always come from the untouched original. The original image remains below the whole vector watermark and the protected content is composited back above it. Edges are alpha-matted rather than cut with a hard mask: each anti-aliased letter edge is treated as a mix of the ink colour and the local paper colour, its coverage is solved from luminance, and it is stored in the clean ink colour. The watermark therefore runs right up to each letter with no pale paper ring, and small gaps (such as between the dot and stem of an "i") stay open. Compression noise is cleaned rather than kept: pale JPEG colour blotches and sub-pixel colour fringes beside dark text are not treated as content, and specks too faint to be ink are left under the watermark, as are isolated scan dirt marks far from any other content. Marks that come in groups, such as the dots of a "........" leader line, are content and stay above the watermark. Strongly coloured content (logos, coloured text) keeps its own colours. Coloured stamps and seals (for example a red round seal or a boxed red stamp) are treated as ink pressed onto the page: every stroke stays above the watermark, including faded pink strokes and strokes crossing black text, while the paper between the strokes lets the watermark through. Faded coloured ink is un-mixed into a deeper shade of the same ink, so it reads as a pink stroke on the watermark instead of a pale speck, and over plain paper it keeps its original colour. Blurred bold print and stamps count as ink on paper, not as photographs, because all their mid-tones lie on thin strokes beside paper. Photo glare lighter than the paper and pale colour halos are not content. A paper-coloured backing is painted beneath the watermark under every protected pixel, so where no watermark lies the result keeps the original brightness. The editor preview draws the same backing. The editor reports the detected counts and can outline the detected regions on the preview. Images whose paper colour cannot be identified fail explicitly. Low contrast, handwriting, photographs used as full-page backgrounds and text drawn over pictures remain approximate; inspect the preview and output. Image text is not made selectable.

A queued per-page preparation supplies a private transparent foreground preview; Apply waits until it is ready. Preview is approximate (rasterized foreground up to 2,000 pixels on its longest side for PDFs); export uses native PDF objects for PDF inputs. Switching pages or reloading may prepare again. Originals remain unchanged and all artifacts expire with the document. New exports must be generated to replace older masked results.

Limits: 20 MB per upload and 50 pages per PDF or multi-page TIFF. PNG and JPEG are stored as uploaded; WebP, AVIF, HEIC/HEIF (iPhone photos), GIF, BMP and TIFF are converted once on upload to PNG (lossless, keeps transparency) or JPEG (photos), and a multi-page TIFF becomes a PDF of scanned pages. Images larger than 16 megapixels or 12,000 pixels per side are scaled down to fit instead of being refused. The content decides the format, not the file extension. Animated images and SVG are not supported. Images are EXIF-normalized. Watermark text, captions and notes are drawn in Noto Sans, so English and Vietnamese (and other Latin-script text the font covers) appear exactly as typed; line breaks, control characters and characters the font cannot draw are rejected. Damaged/password-protected PDFs and animated images are rejected. Completed job snapshots remain readable until they expire.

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

Full C4 diagrams (System Context, Container, a Job Service Component view, a dynamic view of job submission and a deployment view) are in [docs/architecture.md](docs/architecture.md).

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

Each service applies versioned SQL migrations from `backend/migrations/<service>/NNNN_name.sql` at start-up. Applied versions are recorded in a `schema_migrations` table, and an advisory lock serializes concurrent starts. A schema change is a new numbered file, never an edit to an applied one. Migration `0001_baseline` is idempotent, so databases created before versioning adopt it without changes. Worker health checks report stalled processes; automatic remediation beyond container restart on process exit is not implemented.

## Privacy and retention

Anonymous sessions use signed, HttpOnly, SameSite cookies. Every document, result, and preview request checks session ownership. Mutations require the configured application Origin. Download links expire after 15 minutes and also require the original browser session. A new link can be generated while the document is available.

Owners can delete a document at any time (`DELETE /api/documents/{id}`, 204). Deletion is refused with 409 while a job for it is still running. It removes the original and every derived result and preview immediately; afterwards the document returns 404 and its jobs return 410. Otherwise, files become inaccessible after 24 hours. Cleanup runs every minute and postpones deleting documents with active jobs. Metadata is currently retained for coursework diagnostics; metadata retention is a future task. Local services share an object-store credential; per-service storage policies are required before public deployment.

Generated secrets live in ignored `.env`. Never commit that file or log signed URLs. Use `COOKIE_SECURE=true`, HTTPS, and the correct `PUBLIC_ORIGIN` when deploying publicly.

## Development and verification

Pick one of nine spots in the **Position** grid (corners, sides or center), or drag the outlined watermark in the editing preview for a custom position and fine-tune it with **Across %** and **Down %**. Every spot and every dragged position keeps the whole rotated watermark inside the 24 pt page margin, shrinking it only if it cannot fit. Coordinates locate its center relative to the visible page (left/top = 0, right/bottom = 100). Arrow keys move it by 1 percent; Shift+Arrow moves it by 5 percent. Each selected page uses the same relative position, constrained by text size and page margins. The editing outline stays visible over content even for transparent/background watermarks, but is never exported. **Use another file** appears immediately before **Apply watermark** or **Download PDF** in the bottom action bar. Placement uses the grid and dragging rather than a dropdown; browser Back/Forward navigation remains available.

Use browser Back and Forward to move through Upload (`#upload`), Customize (`#studio`), and Result (`#result`). Back from a result restores the editable draft; another Back returns to upload. Forward reopens the existing result without resubmitting. Processing continues in the background and does not navigate users away from their chosen step. Downloads do not navigate the tab. Only the current document and latest job are retained, not a history of previous files or result versions.

The workspace is English-only and opts out of automatic browser translation to prevent translation tools from replacing React-managed text nodes. If a previously translated tab turns blank, restore the original language and reload. A rendering error now shows a recovery screen; reloading restores available saved workspace references without clearing storage.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m pytest backend/tests -q
.\.venv\Scripts\python.exe scripts/smoke_test.py
.\.venv\Scripts\python.exe scripts/watermark_scope_smoke_test.py
.\.venv\Scripts\python.exe scripts/layers_smoke_test.py
.\.venv\Scripts\python.exe scripts/template_smoke_test.py
.\.venv\Scripts\python.exe scripts/resilience_test.py
.\.venv\Scripts\python.exe scripts/preview_failure_test.py
```

The smoke test requires the running Compose stack. It verifies actual processing, previews, validation, duplicate submissions, text preservation, private access, signed downloads and the delete lifecycle. Generated test artifacts are saved under ignored `artifacts/`.

Resilience tests are local-only: they restart this project's workers and alter only their own disposable documents. Do not run them while other users depend on the local instance or against a public deployment.

A Postman collection with the same checks (success path, negative tests and delete lifecycle, 21 requests with assertions, including Vietnamese text with a note line) is in [docs/postman/ClearDoc.postman_collection.json](docs/postman/ClearDoc.postman_collection.json). Import it, keep `baseUrl` and `origin` at `http://localhost:8080`, and run the folders in order with a 1000 ms delay. The same collection runs headless with `npx newman run`.

For frontend development, run `npm ci` followed by `npm run dev` inside `frontend/`. Run `npm test` for the Vitest unit tests. The Vite server proxies API calls to the local gateway. If using the Vite origin, set `PUBLIC_ORIGIN=http://localhost:5173` in `.env` and recreate API containers; restore it to port 8080 for the standard Compose UI.

## Continuous integration

GitHub Actions runs [`.github/workflows/ci.yml`](.github/workflows/ci.yml) on every push to `main`, every pull request, and on manual dispatch:

| Job | What it proves |
| --- | --- |
| Backend unit tests | `pytest backend/tests` passes on Python 3.13; the JUnit report is kept as a run artifact. |
| Frontend type check and build | `npm ci`, the Vitest unit tests (`npm test`) and `npm run build` (TypeScript check plus Vite production build) succeed on Node.js 24. |
| Docker Compose integration tests | The whole stack builds and starts with throwaway secrets generated on the runner (the same rule as `scripts/setup.ps1`), then the smoke, watermark scope, content layering and template scripts and the Postman collection (through Newman) run against the real gateway. Service logs are printed if a step fails, and the stack and its volumes are removed afterwards. |
| Publish images to GHCR | Only after a push to `main` passes every job: builds the backend and frontend images and pushes them to `ghcr.io/<owner>/cleardoc-backend` and `ghcr.io/<owner>/cleardoc-frontend`, tagged with the commit SHA and `latest`. It uses the built-in `GITHUB_TOKEN`; no repository secrets are needed. |

The resilience and preview-failure scripts restart workers deliberately and stay local-only. Automatic deployment is not configured yet; see the next section.

## Deployment direction

The agreed target is Vercel for the frontend and Railway for backend services, workers, and infrastructure. Nothing is deployed publicly yet. The current UI assumes a same-origin `/api` path. Before splitting hosts, configure a same-origin proxy or explicitly implement cross-origin authentication, API URLs, and CORS. Map Compose services individually to Railway, provision persistent storage, and use a managed S3 bucket where appropriate.

## Licenses

PyMuPDF is offered under AGPL/commercial terms. Review its current license and distribution obligations before publishing or distributing this application. This repository does not grant a license to third-party dependencies or claim that coursework use waives their terms. pillow-heif (BSD) bundles libheif and libde265 (LGPL); HEVC decoding may be subject to patents in some countries, so review this before distributing. Noto Sans (from `pymupdf-fonts` and `@fontsource/noto-sans`) is under the SIL Open Font License 1.1. RustFS and other dependencies retain their respective licenses.

## Roadmap

1. Complete and verify the image/PDF watermarking workflow.
2. Add longer-lived template libraries and stronger layout checks.
3. Expand only within the revised image/PDF watermarking scope agreed with the user.
4. Add versioned migrations, broader observability, dead-letter replay tooling, and deployment configuration.

All code, comments, user-facing content, and documentation must remain in English.


## Workspace recovery

The current tab saves the document reference, watermark settings, preview page, comparison mode, latest job, and pending request ID in sessionStorage. Reload restores the workspace and verifies document ownership and expiration through `GET /api/documents/{id}` before enabling editing. Saved jobs are refreshed from the API; active jobs resume polling. Unavailable files reset to upload with an explanation; temporary connection failures retain saved state for retry. File bytes, session credentials, and signed download URLs are not stored in sessionStorage. Closing a tab may clear this state; it is not an account-based document history.

Image background estimation samples inside page margins to tolerate thin scan/screenshot borders, after flattening uneven scan lighting. Complex backgrounds remain approximate.

Full-page image-only PDF scans, including scans with an invisible OCR text layer, use the same layout analysis per selected page; the OCR text layer is kept. Native PDF pages report text lines, ruled tables (PyMuPDF table finder) and image/vector figures for the editor, while their export path is unchanged: the vector watermark is painted beneath all native content. Mixed documents retain native text/vector processing for other pages. A native page whose full-page background is itself an image still hides the watermark under that image. Original scan pixels are preserved below the vector watermark, with detected foreground above it. This is approximate, not OCR reconstruction; opaque figures still cover the watermark. Unsupported scan backgrounds report an error. Scan output may be larger because it includes a protected foreground image.

### Watermark, note line and templates

Choose **Text** and type up to 60 characters, or tap a suggestion (DRAFT, CONFIDENTIAL, SAMPLE, COPY). Choose **Image** to upload a PNG or JPEG logo in place (PNG transparency is preserved) and optionally add a caption below it. Images up to 50 MB are accepted: anything larger than 2,000 px on its longest side or 5 MB is scaled down in the browser before upload (PNG stays PNG, JPEG stays JPEG), and the editor says so. The export draws watermark images at most 1,600 px, so no visible detail is lost. Placement, image width, caption size, rotation and opacity apply to preview and export.

**Note line** adds one small line of text, such as "Tài liệu này không được phép sao chép" or "Do not copy or distribute", at the top or bottom margin of every selected page, aligned left, center or right (6–24 pt, up to 120 characters). It shrinks to fit the page width, is set in italics, and is printed on top of all page content (it is not hidden behind text or images, unlike the watermark).

**Save as template** stores the current watermark, style, position and note under a name; the page selection is not saved. Applying a template replaces those settings at once.

Up to 20 template definitions are stored in this browser. Image assets are private to the upload session and expire after 24 hours; expired assets must be uploaded again. Deleting a template removes its browser entry; private files follow normal expiry. Jobs snapshot their image asset before queueing, so accepted results do not depend on a later template selection. No bytes are stored in settings, queue messages, or browser storage.
