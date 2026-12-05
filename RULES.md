# ClearDoc — Project Rules

## 1. Current Product Scope (October 16, 2026)

The user revised the project direction: upload an image or PDF, add a customizable text watermark, and export a PDF. This scope supersedes earlier removal, replacement, and Word-processing plans.

- Accept one PDF or image per upload: PNG, JPEG, WebP, AVIF, HEIC/HEIF, GIF, BMP or TIFF (December 5, 2026 revision). The file content decides the format, not its extension. PNG and JPEG are stored as uploaded; other formats are converted once on upload to PNG (lossless, keeps transparency) or JPEG (photos without transparency), applying EXIF orientation. A multi-page TIFF (up to 50 pages) becomes a PDF of scanned pages. Images over 16 megapixels or 12,000 pixels per side are scaled down to fit rather than refused. Animated images and SVG are refused. An image becomes a single-page PDF.
- Always export PDF, preserving the uploaded original separately.
- Let users save named templates of the current watermark (text, logo/image, or image plus caption), its color, size, rotation, opacity, position and note line. Watermark text, captions and notes accept any text the bundled Noto Sans font can draw, including Vietnamese; reject line breaks, control characters and characters the font lacks. An optional note line is one small italic line (Noto Sans Italic) at the top or bottom margin, aligned left, center or right and shrunk to fit the page width. Unlike the watermark, it is printed on top of all page content, in the export and in the editing preview. PNG/JPEG watermark assets are limited to 5 MB and inherit private session ownership and 24-hour expiry; the editor scales larger images down in the browser (at most 2,000 px on the longest side, same format) before upload instead of rejecting them. Template metadata is saved in this browser; never store image bytes in browser storage. Snapshot accepted image assets under the target job in private object storage.
- The editor is organized as Watermark (Text or Image, optional caption), Position, Style, Note line, Pages and Your templates (December 2, 2026 revision). Position offers a nine-spot grid (four corners, four sides, center); do not use a Placement dropdown. Every preset and dragged position keeps the whole rotated watermark inside the 24 pt margin; keep automatic text fitting.
- Also support custom placement by dragging the watermark on the preview, keyboard adjustments, and percentage coordinates. Persist its center as page-relative coordinates; clamp the rotated text within margins when exporting each selected page.
- Keep watermark artwork whole. PDF drafts use under_content: place native vector watermark beneath text, colored frames and embedded images; lift only a safely recognized leading solid page-background rectangle (including full-page rectangular clipping and explicit opaque alpha) below it. Do not use empty-background masks or rasterize original PDF content. Unrecognized opaque backgrounds can hide the watermark; disclose that limit.
- Standalone PNG/JPEG drafts use under_image (November 20 revision): enhance a detection copy (flatten scan lighting, sharpen, upscale small images), then classify text, framed tables, figures and colour panels. Protect text and table rules/cell text pixel by pixel, keep blank table-cell interiors eligible for the watermark, protect whole rectangles only for continuous-tone figures (photographs), and protect line art (maps, drawings) stroke by stroke. Protect coloured stamps and seals stroke by stroke as ink above the watermark (faded and text-crossing strokes included) and let the watermark show through the paper between their strokes; never protect a stamp or blurred bold print as a whole rectangle, and keep grouped small marks (dotted leader lines) above the watermark; only isolated specks with no nearby content count as scan dirt. Protect each colour panel (a uniform, sharply bounded card, callout or caption band, even when only slightly different from the paper) together with its text and images as one unit. Composite the original pixels of protected content above the whole watermark, alpha-matting anti-aliased edges against the local paper (with a paper backing beneath the watermark) so no paper halo surrounds letters, and leaving JPEG noise and colour fringes beside text under the watermark; never export the enhanced copy. Report detected region counts and allow outlining them on the preview. Do not claim exact reconstruction of flattened image layers or universal photo support. No rectangular text bands or connected-empty-background clipping.
- Full-page image-only PDF scans, including scans with an invisible OCR text layer, use the same layout analysis on plain backgrounds, preserving the original scan beneath a vector watermark and protected foreground pixels above it. Native PDF pages retain their vector processing path; unselected pages stay unchanged. Unsupported scan backgrounds must report a clear error.
- Do not expose Layer order. Prepare private foreground previews asynchronously; preserve immutable completed snapshots and originals.
- Support all pages, the current preview page, or a set of pages chosen with checkboxes. Unselected PDF pages must retain their content, appearance, and rotation.
- Show an approximate editing preview and actual processed previews, with comparison and a download action. On desktop the preview panel stays docked beside the controls while they scroll and fills the window height, so the whole page is visible at 100% zoom; on phones it follows the controls and fits the screen width.
- Provide preview-only zoom (50–300%), Fit, and internal scrolling for editing, results, and comparison. Zoom must not change exported watermark settings or normalized drag coordinates.
- Restore the current workspace on reload while its session and files remain valid.
- Let owners delete a document and all derived artifacts at any time; refuse while a job for it is still active.
- Watermark removal, replacement and DOCX are out of scope. The API accepts only the `under_content` (PDF) and `under_image` (PNG/JPEG) layers; the earlier removal, OCR text-protection, background-mask and front/behind modes were removed on November 20, 2026.

## 2. English-Only Project Language

All UI, code comments, identifiers, API fields, logs, documentation, tests, and commit messages must be English. Preserve user-provided text and filenames without translating them. Conversation may remain Vietnamese.

## 3. Workflow

1. Upload a PDF or image, or try a sample.
2. Write watermark text or choose an image, and optionally add a note line.
3. Pick a position or drag the watermark, then adjust color, size, rotation, and opacity.
4. Apply to all pages, the current page, or explicitly selected pages.
5. Submit an asynchronous processing job.
6. Review original versus processed pages and download the PDF.

Display real queued, processing, preview generation, completion, failure, and expiration states. Do not invent progress percentages or report mock output as processed. A preview failure must not prevent downloading a successfully processed PDF.

## 4. Validation and File Safety

- Validate actual content and file extension, not browser MIME alone.
- Limit uploads to 20 MB, PDFs to 50 pages, and images to 16 megapixels and 12,000 pixels per side.
- Reject unreadable images, animated images, password-protected or damaged PDFs, and unsupported formats.
- Normalize image orientation and preserve image aspect ratio. Do not rasterize existing PDF text merely to add a watermark.
- Validate watermark settings and page numbers on the server. Reject an empty selected-page list, duplicates, invalid scope, and out-of-range pages.
- Use versioned settings and preserve the exact settings snapshot associated with a job.
- Store file bytes in private object storage under generated keys, never in database rows or queue messages.
- Create a separate output artifact and keep originals unchanged.
- Keep document conversion in bounded worker subprocesses, not API request handlers or FastAPI BackgroundTasks.

## 5. Technology and Service Boundaries

- Frontend: React, TypeScript, Vite, CSS, PDF.js.
- APIs: Python and FastAPI. Workers: independently deployed Python processes.
- Gateway: Nginx. Queue: RabbitMQ. Metadata: PostgreSQL. Object storage: S3-compatible RustFS locally.
- Processing: PyMuPDF and pikepdf for PDF processing; Pillow for image validation and EXIF orientation; OpenCV (headless) with NumPy for raster layout analysis and edge matting.
- Local runtime: Docker Compose. Intended future hosting: Vercel frontend and Railway backend. Do not deploy publicly unless requested.

Four business services:

| Service | Responsibility |
| --- | --- |
| Document | Upload validation, private originals, metadata, expiration and cleanup |
| Job | Request acceptance, settings snapshots, state, preview/download access |
| Processing | Image-to-PDF conversion and PDF watermark application |
| Preview | Rendering original and processed artifacts for comparison |

Each service owns its database. A shared PostgreSQL server is acceptable with separate databases and permissions. Change schemas only through new numbered migration files in `backend/migrations/<service>/`. Keep the Job Service's command and query handlers separate (`backend/services/job_cqrs/`). Services must not read or write another service's tables. Keep expensive work asynchronous and workers private. Avoid unnecessary service splitting.

## 6. Distributed Reliability

- Return HTTP 202 and a job ID when accepting processing.
- Use transactional outboxes to keep persisted state and event publication consistent.
- Assume at-least-once delivery and implement idempotent submissions and consumers.
- Include event IDs, job IDs, correlation IDs, schema versions, and timestamps.
- Preserve request-ID conflict detection and per-job processing receipts.
- Serialize duplicate deliveries, acknowledge only after durable completion, and use bounded retries and a dead-letter queue.
- Guard state transitions against duplicate and out-of-order events.
- Use processing timeouts, resource limits, structured logs, and health checks.
- Keep active jobs protected from premature artifact cleanup.

## 7. Access and Retention

Use session-scoped ownership checks on every private document, job, preview, and download. Keep session credentials in signed HttpOnly cookies, check Origin on mutations, and never log file contents or signed URLs. Download links last 15 minutes and files expire after 24 hours. Workspace storage must contain only references and editing state, not file bytes, session credentials, or signed URLs. Never commit secrets, .env, dependency folders, or test artifacts.

## 8. Verification and Completion

Verify actual end-to-end image/PDF upload, queued processing, comparison and download. Test preset and custom positions, content layering for native PDFs, scans and images, opacity extremes, all/current/selected pages, page rotations, long text fitting, image conversion and orientation, invalid uploads and selections, original preservation, ownership, expiration, idempotency, worker recovery, and preview failure. Explain supported text/font limits and background occlusion honestly.

Keep README, API documentation and verification evidence consistent with actual behavior. Use self-created test documents. Resilience tests may restart only this project's local workers, never production. Do not declare the revised scope complete until its implemented behavior has been verified.
