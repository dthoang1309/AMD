# Verification Record

## November 20, 2026: removed legacy modes

- Removed the `analyze`, `remove`, `prepare_image`, and `prepare_background` operations; the `front`, `behind`, `protect_text`, `protect_image`, and `protect_background` layers; the OCR and background-mask modules; and Tesseract from the worker image. The API now returns 422 for them.
- 97 backend tests passed, including new contract tests that reject every removed operation and layer. Tests for the removed modules were deleted with them.
- TypeScript check and Vite production build passed. Backend and frontend images were rebuilt and the local services recreated.
- `smoke_test.py`, `watermark_scope_smoke_test.py` (now also checking the 422 responses), `layers_smoke_test.py`, and `template_smoke_test.py` passed against the local stack.
- Browser check: sample upload showed the watermark under the prepared foreground; Apply watermark completed with the processed preview and Download PDF available; no console errors.
- Not rerun: `resilience_test.py` and `preview_failure_test.py`, because queue delivery and preview failure handling were unchanged.

## November 13, 2026: background-only watermark placement

This supersedes the text-only/OCR defaults. New PDF/PNG/JPEG drafts prepare a per-page allowed-background mask through `prepare_background` and submit `protect_background`. Perimeter color and connected flat background identify eligible regions; native PDF image/drawing bounds additionally protect figures. Original PDF content is not reordered or rasterized. Only the new watermark overlay is rasterized at a bounded resolution.

- 103 unit tests passed, including native text preservation, exact protected-figure pixels across all rotations, unchanged unselected pages, PNG/JPEG card/frame masks, and blank-paper support.
- `scripts/background_smoke_test.py` passed through real APIs/workers for PDF, PNG and JPEG: private masks, idempotency, protected colored figures, visible watermark on surrounding paper, and PDF download. Generated artifacts use `artifacts/background-*`.
- Browser verified per-page preparation, protected live preview, and actual processed PDF at 100% opacity. Screenshot: `artifacts/background-ui.jpg`.
- TypeScript/Vite and Docker builds passed; local services recreated. Resilience tests were not rerun. Legacy mode tests continue to pass.
- Limits: not general semantic segmentation or editable Photoshop layers. Low-contrast foreground similar to paper, complex photographs/gradients and ambiguous full-page graphics can be misclassified. Watermarks entirely over protected content intentionally disappear. Only the current preview page is prepared before Apply; export validates every selected page. Large-zoom watermark edges are limited by the raster overlay resolution. The user's actual slide PDF was not supplied; validation used generated fixtures.

## November 13, 2026: OCR-assisted image text protection

This supersedes the behind-image default. PNG/JPEG drafts now prepare a private text-pixel cutout through a queued `prepare_image` job and use `protect_image` for export. Tesseract eng+vie runs locally; no image is sent to cloud OCR. Preparation failures disable Apply and expose retry. The live preview and export share the cutout algorithm; export recomputes it independently.

- 96 backend unit tests passed, including mask transparency, preservation of opaque dark glyphs at opacity 0/20/100 for PNG/JPEG, OCR timeout/no-text failures, and preparation contracts. OCR is mocked in unit tests.
- Actual Docker OCR integration passed for generated bilingual English/Vietnamese PNG and JPEG: 99.88% of dark source-ink pixels covered by the mask, over 98% kept dark after fully opaque red watermarking, visible watermark on background, completed preview/download, request idempotency, private-mask isolation, and explicit failure for a blank image. These fixture metrics are not general OCR accuracy guarantees.
- Existing watermark scope integration suite passed. TypeScript/Vite and Docker builds passed; OCR-enabled local services were recreated. The full resilience suite was not rerun.
- Browser verified PNG upload, detecting/ready states, protected preview, Apply at 100% opacity and processed output. Screenshot: `artifacts/image-text-ui.jpg`. PDF and raster evidence: `artifacts/image-text-png-result.pdf`, `artifacts/image-text-jpeg-result.pdf` and matching PNGs.
- Known limits: clear upright text on plain backgrounds works best; OCR may miss letters and the luminance mask can misclassify complex backgrounds. No handwriting guarantee, no scanned-PDF OCR, no selectable image text, no editable PSD layers. A one-pixel safety margin can create a small halo. Large detection images are resized to a 2,400-pixel longest side; output restores original-resolution pixels.

## November 13, 2026: behind-image default

- New/restored PNG and JPEG drafts and new submissions use the existing behind layer. Completed job snapshots remain unchanged. UI and documentation explain opaque-image occlusion; no background removal or OCR was added.
- TypeScript/Vite and frontend Docker build passed; local frontend recreated.
- Generated JPEG, opaque PNG and transparent PNG fixtures were converted and watermarked with the production processing functions. Pixel comparisons confirmed unchanged opaque images and visible watermark through transparency; all outputs retain the native watermark text. Browser interaction and the full queue smoke suite were not rerun for this default change.

## November 13, 2026: zoom slider

- Replaced fixed minus/plus controls with a styled 50–300% slider in 1% steps, a percentage readout, and Fit. Native range keyboard controls remain available.
- Preview size updates immediately; PDF raster redraw waits 120 ms after slider changes to reduce repeated rendering while dragging.
- TypeScript/Vite and frontend Docker builds passed; local frontend recreated. Browser interaction was not rerun for this control replacement.

## November 13, 2026: document preview zoom

- Added 50–300% zoom, 25% increments, Fit, and a keyboard-focusable scroll region for editing, results, and comparison. New uploads reset zoom. Export settings are unchanged.
- Editing PDF canvases increase raster resolution with zoom, capped at 2,800 pixels wide and six megapixels per canvas. Processed images retain their server-rendered resolution.
- TypeScript/Vite and frontend Docker build passed; local frontend recreated.
- Browser verified editing at 200%, horizontal/vertical overflow contained in the preview, Fit reset to 100%, successful PDF processing, and comparison at 150%. Screenshot: `artifacts/document-zoom.jpg`.
- No backend changes or backend test rerun. Mobile layout rules were added but not device-tested.

## November 13, 2026: automatic PDF text layering

- Removed Layer order from the editor. New uploads and restored PDF drafts use protect_text; submission also normalizes the layer. Completed job settings retain their original values.
- Image uploads retain a foreground overlay with explicit guidance because native text separation is unavailable. Scanned PDFs still receive the existing processing error when no native text is available.
- Updated landing copy, README, and product rules. TypeScript/Vite and frontend Docker builds passed; local frontend was recreated. No backend behavior changed, and backend tests were not rerun for this UI change.

## November 13, 2026: separate text before watermarking

This revision supersedes rectangular text protection below. Processing now separates native text from artwork, inserts the watermark, and overlays the original text. Fonts and selectable text remain native; links are restored. Original text transparency is preserved, and lifting text can reveal text previously covered by artwork.

- 87 backend tests passed. Updated assertions check opaque glyph interiors at four opacity levels, cropped/rotated pages, no duplicate original text, unchanged unselected pages, and zero-opacity appearance on the fixtures. A new regression verifies that watermark ink remains between widely spaced letters and URI links survive.
- TypeScript/Vite and Docker builds passed. The existing bundle-size warning remains. Local services were recreated.
- Updated watermark scope smoke test passed through API, queue, workers, preview and download, including native text above the watermark.
- Browser verified the separated live preview and processed sample PDF at 100% opacity. Screenshot: `artifacts/text-layer-result.jpg`.
- No OCR or reconstruction of image/scan/outlined text is included. The user's Lecture8.pdf was not available as a source file; testing used generated fixtures and the built-in sample. Live rendering remains approximate for complex clipping, fonts and transparency. Existing resilience tests were not rerun.

## November 13, 2026: native PDF text protection

- 86 backend tests passed, including exact text-area pixel comparisons at opacity 0%, 20%, 60%, and 100%, rotated/cropped pages, overlapping text bounds, unchanged unselected pages, and rejection of empty or invisible-only text pages.
- TypeScript/Vite production Docker build passed; local services were recreated.
- Extended `scripts/watermark_scope_smoke_test.py` passed through APIs, queues, workers, previews, and downloads, including protected text pixels on opaque backgrounds and visible watermark changes outside text.
- Browser verification completed sample upload, Behind text (protect readability), opacity 100%, Apply watermark, and the actual processed preview with Download PDF available.
- Intentional gaps protect native text only. Image/scan/outlined letters are unsupported; live preview bounds are approximate. Resilience tests were not rerun because queue delivery behavior was unchanged.

Verified on October 14, 2026 against the local Docker Compose deployment.

## Automated checks

| Check | Result |
| --- | --- |
| Python unit tests | 26 passed |
| TypeScript check and Vite production build | Passed in the frontend Docker build |
| Real upload-to-download smoke test | Passed |
| Invalid PDF and unsupported DOCX rejection | Passed |
| Duplicate submission and conflicting request ID | Passed |
| Session isolation and signed downloads | Passed |
| Fifteen-minute token expiry | Passed in a unit test with controlled timestamps |
| Worker interruption and restart | Completed successfully after restart |
| Duplicate queue messages | One receipt and one completion event |
| Expired-file cleanup | Disposable test artifacts removed; original endpoint returned 410 |
| Preview retries exhausted | COMPLETED_WITH_PREVIEW_ERROR; processed PDF still downloadable |

The unit suite covers text preservation and visible page dimensions across page rotations, watermark placement and rotation settings, long watermark fitting, encrypted/invalid PDFs, PNG previews, invalid settings, and download-token binding/expiry.

## Browser verification

- Opened the real local application.
- Uploaded the built-in sample through the interface.
- Selected the Confidential template and applied it.
- Observed completion and compared original/result page images.
- Downloaded the generated PDF through the Download PDF button.
- Returned to editing successfully.
- Reviewed desktop and mobile layouts at 1440 and 390 pixels wide.
- Fixed incorrect JavaScript MIME handling for the PDF.js module worker and verified the live PDF preview loaded afterward.

Screenshots and generated verification artifacts are in the ignored `artifacts/` directory. They are demonstration outputs, not required runtime files.

## Verification limits

- The October 14 checks covered PDF addition. See the October 15 selective-removal extension below. DOCX, general watermark removal, replacement, and logo insertion remain unsupported.
- No public deployment, production load benchmark, or extended soak test has been performed.
- The local environment uses shared storage credentials; production storage access policies are not yet implemented.
- PDF dependency distribution/license decisions remain to be finalized before publication.
- The frontend build reports a large bundle warning due to PDF.js; code splitting is a future optimization.
- Workspace restoration now preserves the current tab across reloads; see the recovery checks below.

## Reproduce

Follow `README.md` to start the stack, then run:

```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m pytest backend/tests -q
.\.venv\Scripts\python.exe scripts/smoke_test.py
.\.venv\Scripts\python.exe scripts/resilience_test.py
.\.venv\Scripts\python.exe scripts/preview_failure_test.py
```

The last two tests restart local workers and manipulate only test-created documents. They are not production tests.


## October 15, 2026: selective removal and action selection

- 37 Python tests passed, including exact rendered-pixel restoration across page rotations, preservation of overlapping original content and an unselected second watermark, rejection of merged content and unknown candidates, and operation-specific request validation.
- Frontend TypeScript and production Vite build passed (existing bundle-size warning remains).
- `scripts/removal_smoke_test.py` passed against the real local queue: addition, empty analysis, supported analysis, removal, original pixel equality, generated PNG preview, cleaned PDF download, repeated submission, invalid candidate failure, and cross-session denial.
- Browser verification: upload a deliberately watermarked sample, select Remove watermark, scan, select the returned candidate, process, and compare the original with the cleaned result.
- Removal is a bounded feature for isolated PyMuPDF-style text streams. It does not cover arbitrary PDF watermarks, scans, images, or Word files.


### Workspace recovery checks

Browser checks confirmed that reload preserves the sample PDF, Add watermark selection, custom text, and opacity. Reloading an accepted queued job fetched its completed result without another upload. Recovery verifies ownership and expiration server-side and does not persist signed URLs.

## October 16, 2026: image/PDF to watermarked PDF

The revised addition-only workflow supersedes the earlier removal UI milestone.

- 57 backend tests passed: five positions, front/behind layering, zero opacity, all/current/selected pages, preservation of unselected page pixels and rotation, PNG/JPEG conversion, EXIF orientation, invalid selections, oversized and animated image rejection.
- Frontend TypeScript and production Docker build passed. The existing bundle-size warning remains.
- `scripts/watermark_scope_smoke_test.py` passed through the local APIs, queue, workers, storage and previews: PNG/JPEG to PDF, selected/current pages, background layer, original preservation, validation, idempotency and downloads.
- `scripts/smoke_test.py` passed, including session isolation and signed downloads.
- Browser verification confirmed five placement options, behind-content guidance, page checkboxes, and reload preservation of page 2 and selected pages 1 and 3. Fixed transparent PDF canvas rendering and removed sticky positioning that made the action button inaccessible on short viewports.
- Image input currently accepts one PNG/JPEG per upload. Text remains printable ASCII using the bundled PDF font. Behind-content watermarks can be obscured by opaque backgrounds or images.
- Existing worker resilience tests were not rerun; this change retains the established outbox, retry and idempotent-consumer paths.
- Browser end-to-end processing also completed for both a three-page PDF and a PNG, with real processed previews and Download PDF available. Edit again returns to the editor. A 390px mobile viewport had no horizontal overflow. Final screenshot: `artifacts/watermark-scope-ui.jpg`.

## October 16, 2026: translated-page rendering protection

- User screenshots show Chrome translating the editor immediately before a blank page. Translation-induced DOM replacement is the suspected trigger; the affected Chrome console and exact translated crash were not captured.
- Added document/root translation opt-outs, a stable span around changing action labels, and a React error boundary with workspace reload recovery. No global DOM method patches or storage clearing.
- TypeScript and Vite production build passed through Docker; local frontend recreated successfully.
- Browser verified deployed translation attributes, Apply watermark -> queued -> completed with real preview and Download PDF, with no captured console errors. The original Chrome translation scenario and error-boundary fault injection were not reproduced.
- Screenshot: `artifacts/apply-watermark-recovery.jpg`.

## October 16, 2026: continuing with another file

- Added Use another file controls and Return to current document. Returning to upload retains the current workspace until a replacement upload succeeds.
- Added upload/studio browser-history entries, including migration of restored root-URL workspaces. Back can return to upload; it is not intercepted to trap users on the site. Only the current file is retained.
- Download now fetches the authenticated PDF and saves it via a temporary blob download link without navigating the application tab. Failure remains visible in the workspace and the download button prevents duplicate concurrent requests.
- TypeScript/Vite production Docker build passed. Browser verified a real PDF download while staying at #studio, Back to #upload, reload on upload, return to the existing result, Use another file, and a successful replacement sample upload. Final build was reloaded and the upload navigation rechecked.
- Screenshot: `artifacts/another-file-navigation.jpg`.

## October 16, 2026: browser navigation through workflow steps

- Upload, customization and results now have distinct history entries. The result entry is added when a job is accepted; polling never changes the chosen screen.
- Removed Use another file shortcuts. Browser Back from Result restores the editable draft, then Back returns to Upload; Forward reopens the existing result. Edit again also returns to the previous customization step.
- Preserved draft settings separately from the submitted job settings, so Forward shows the actual output settings without discarding draft edits. Only the latest document/job is retained; this is workflow navigation, not an archive of every previous output.
- TypeScript/Vite production build passed. Browser verified result -> customize -> upload, Forward twice to result, reload on customization with changed text, and submission followed by Back while processing.

## October 16, 2026: draggable watermark and another-file shortcut

- Restored Use another file in the editor and results while retaining browser Back/Forward.
- Added custom normalized center coordinates, pointer dragging with capture, keyboard arrows, numeric percentage controls, persistence, and server-side margin clamping. The edit-only drag outline is above content even when the watermark is behind it; it is not part of output PDFs.
- 69 backend tests passed, including all four page rotations, four custom edge placements and invalid coordinate rejection. TypeScript/Vite production Docker build passed.
- Extended watermark_scope_smoke_test passed through real APIs/workers/previews/downloads, including custom-position centers on every page.
- Browser dragged the watermark to x=35%, y=45.88%, reloaded, applied, and downloaded. PyMuPDF inspection of that exact downloaded PDF confirmed its text bounding-box center at 35.00%, 45.88%.
- Verified restored shortcut returns to upload, Back returns through result/customization, and keyboard movement behind content changes x from 35% to 36%.
- Screenshot: `artifacts/custom-watermark-drag.jpg`. Editing text size remains approximate; processed preview is authoritative. Touch events are implemented but were not device-tested.


## Intact content layers — November 13, 2026

- Backend suite: 113 passed (PYTHONPATH=backend). Includes rotated/cropped PDF pages, unchanged unselected pages, original text and embedded image preservation, and whole native watermark text.
- `scripts/layers_smoke_test.py`: passed for PDF, PNG and JPG through the local API and queue-backed workers. Verified idempotent submission, private foreground access, opaque figure protection, visible background watermark, whole native watermark text and signed PDF downloads.
- Frontend Docker build passed and local containers were updated. Exported PDF render was visually inspected: the intact watermark is naturally occluded by the original navy box and white framed figure. No browser interaction check was performed in this verification pass.
- Limits: only recognized leading solid PDF backgrounds are lifted; other opaque backgrounds can hide the watermark. Flat-image foreground estimation assumes a plain background and is not exact semantic reconstruction of image layers.


### Slide background regression

The supplied 25-page slide deck used a full-page rectangular clipping path and an explicit opaque ExtGState before its background fill. The previous conservative parser rejected both, leaving the entire watermark below an opaque page background. The parser now accepts full-page rectangular clips and alpha-only states set to 1, while continuing to reject partial clips and translucent/unsupported graphics states. All 25 page backgrounds were recognized; native text was preserved. Poppler rendering of the corrected first page was visually checked: watermark visible on the page background and covered by the navy panel. Backend suite: 116 passed, including regression cases for full/partial clips and opaque/translucent alpha.


### Bordered document image regression

The supplied `hinh.jpg` failed foreground preparation because its thin gray outer frame dominated perimeter samples. Background estimation now samples three inset margin rings (2%, 4%, 6%), preserving the existing majority requirement and foreground protection. Regression fixtures cover PNG and JPEG gray frames; actual uploaded image checks confirm transparent blank paper and protected dark table header. Backend suite: 118 passed.


### Image export transparency fringe regression

Direct RGBA PNG embedding discarded RGB values under zero alpha, producing dark interpolation outlines around the foreground mask. Image-layer export now embeds original RGB and a separate grayscale soft mask. PNG/JPEG regression tests verify that hidden RGB values remain identical to the decoded source. The supplied image was exported and rendered at 2x: added gray outlines disappeared, while original table borders remained. Backend suite: 120 passed.


### Full-page scan support

Image-only pages with a full-page image now prepare an approximate foreground using the same plain-background estimator as PNG/JPEG uploads. Native/vector pages keep their existing path. The original scan remains below a whole vector watermark; RGB foreground and a separate soft mask sit above it. Unselected pages remain unchanged. Tests include rotated scan pages mixed with native pages and page selection: 122 passed.

The supplied 33-page scan was processed locally in about 20 seconds (about 0.5 seconds for first-page foreground preparation). The first-page render was inspected: DRAFT visible on paper, with the black title panel above it. Through local API/queue, first-page preparation and foreground retrieval took about 2.75 seconds. Output size increased to approximately 11 MB because of additional foreground images. This remains approximate separation, not OCR or exact recovery of scan layers.


### Custom text/logo/image templates

Added a browser-local named template library and editor with Text, Logo / image and Image + text modes, PNG/JPEG upload, removal of saved entries, and reuse after reload. Image width, opacity, rotation, caption text/color/size, drag placement and page selection are supported.

Backend suite: 128 passed. New tests cover transparent image stamps, opacity zero/one, native caption text and fitted font size, original/unselected page preservation, image-document output and missing asset rejection. TypeScript/Vite production build passed. `scripts/template_smoke_test.py` verified image and image-plus-text exports through the local queue, private asset access/foreign-session rejection, duplicate request reuse, previews and signed downloads. Export renders were reviewed; a caption scaling defect found during review was fixed and covered by a font-size regression assertion.

Browser verification created a named image-plus-text template using the generated transparent test logo, saved it, reloaded, selected the saved template and observed its logo/caption in the document preview. Screenshot: `artifacts/custom-template-ui.png`. Image assets expire after 24 hours and remain tied to their originating session; names/settings are local browser metadata. Text/captions retain the existing printable-English restriction.
