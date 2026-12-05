# Verification Record

## December 5, 2026: Note line on top, docked preview, page copy review

**Changes**
- **Note line:** now printed last, above all page content, in Noto Sans Italic. `add_notes` runs after both layered exporters. The editing preview draws the note above the protected foreground, in italics.
- **Preview panel (desktop):** stays docked while the controls scroll and fills the window height. At 100% (Fit) the page width is limited by the panel height as well as its width, so the whole page is visible. Phones keep the stacked layout. A later rule in `landing.css` had reset the panel to `position: relative`; the docked rule now overrides it.
- **Page copy** was reviewed and updated:
  - hero and studio intro;
  - step 2;
  - feature cards;
  - the FAQ on layering, which now covers images of any format, stamps, dotted lines and the note on top;
  - the FAQ on preview accuracy;
  - the meta description.

**Verification**
- Two new backend tests print a white note over a solid black footer band, in a native PDF and in an uploaded image, check that the note glyphs are visible, and check that the note uses an italic font. The full backend suite passed: 197 tests.
- 3 new Vitest tests cover `fittedPageWidth` (25 in total). TypeScript and the build passed. All four smoke tests passed.
- Browser at 1600 × 900:
  - the panel stayed at 16 px from the top while the page scrolled;
  - the page (372 × 496 px) fitted in the 545 px preview area;
  - the note was italic with z-index 6.
- Browser at 375 × 812: the panel followed the controls with no horizontal overflow.

## December 5, 2026: Any common image format as input

**Changes**
- Upload accepts PDF plus PNG, JPEG, WebP, AVIF, HEIC/HEIF, GIF, BMP and TIFF (ADR 013).
- Other formats are converted on upload to PNG or JPEG, and a multi-page TIFF to a PDF of scanned pages.
- Oversized images are scaled down to 16 megapixels instead of refused.
- The watermark image picker accepts the same formats. The browser converts what it can decode; HEIC and TIFF are converted by the server.
- `pillow-heif` 1.8.1 was added. Version 1.9.0 requires Pillow 13, while the project pins Pillow 12.3.

**Verification**
- 17 new backend tests (`test_image_formats.py`) cover:
  - each format converted with its pixels and size intact;
  - PNG/JPEG stored unchanged;
  - transparency kept;
  - a 3-page TIFF becoming a 3-page scanned PDF that is watermarked;
  - 24-megapixel photos scaled down;
  - 16-bit and CMYK TIFFs;
  - EXIF orientation;
  - unreadable and animated files refused;
  - a WebP document watermarked like a PNG.
- The full backend suite passed: 195 tests.
- 3 new Vitest tests cover the accepted extensions (22 in total). TypeScript and the build passed.
- `smoke_test.py` now uploads a WebP page, a HEIC photo and a 3-page TIFF through the real API, checks the stored type and page count, watermarks each one and checks every page. It also checks that an SVG returns 415.
- `watermark_scope_smoke_test.py` now expects a PNG named `.jpg` to be stored as PNG instead of refused.
- All four smoke tests passed.
- In the browser, a WebP page uploaded through the main picker was analyzed and shown as "WEBP → PDF".

## December 2, 2026: Simpler watermark editor, position grid, note line and Vietnamese text

**Changes**
- **Editor:** the template cards and the "Add template" form are replaced by sections: Watermark (Text or Image toggle, text suggestions, in-place image upload, optional caption), Position (nine-spot grid plus dragging), Style (color swatches, size, opacity, rotation presets), Note line, Pages, and Your templates ("Save as template" saves the current setup).
- **Placement:** four corner presets were added. Presets and dragged positions share one placement rule on the server (`placement.py`) and in the preview (`watermark.ts`): the rotated watermark always stays inside the 24 pt margin.
- **Note line:** an optional `note` setting (schema version 3) draws one small line at the top or bottom margin, aligned left, center or right, shrunk to fit the page width.
- **Text:** watermark text, captions and notes use Noto Sans (ADR 012), so Vietnamese is drawn exactly as typed. Unsupported characters and line breaks return 422.

**Verification**
- Backend: 28 new tests (`test_note_and_placement.py`) cover:
  - Vietnamese text, NFC normalization and the embedded font;
  - rejection of line breaks, tabs and unsupported characters;
  - the four corners touching the margins;
  - no ink inside the margin for large rotated watermarks;
  - every note position and alignment;
  - long notes shrinking to fit;
  - notes following page selection in the layered PDF export;
  - notes with an image watermark on an uploaded image;
  - settings saved before notes existed.
- Frontend: 9 new Vitest tests (`watermark.test.ts`) cover placement, fitting, note sizing, validation and the submitted settings. TypeScript and the production build passed.
- `smoke_test.py` now submits "BẢN NHÁP" at `top_right` with a right-aligned Vietnamese note through the real API and checks their positions in the downloaded PDF. It also checks that a line break returns 422. All four smoke tests passed on the rebuilt stack.
- Newman ran the 21-request Postman collection (25 executed requests, 35 assertions) with no failures. The full backend suite passed: 178 tests.
- A 42 MB, 6000 × 6000 px PNG watermark image (previously refused with "Images must be at most 16 megapixels") was scaled down in the browser to 1500 × 1500 px to fit under 5 MB, uploaded and exported. A real logo compresses better and keeps 2,000 px. `imageResize.test.ts` covers the sizing rule (3 Vitest tests; 19 in total).
- The frontend now sends `Cache-Control: no-cache` for the page and long-lived caching for hashed build files, so a rebuilt editor is picked up without a hard refresh.
- In the browser, the sample PDF was edited with "BẢN NHÁP" at the top right and the note "Tài liệu này không được phép sao chép". The processed preview matched the editing preview. Saving a template stored the text, position and note; the Image toggle showed the in-place upload.

## December 1, 2026: Red seals and dotted leader lines on image uploads

A photographed Vietnamese form (JPEG) showed two problems: the red round seal and the "........" leader lines went under the watermark.

**First pass: causes and changes**
- The scan-dirt rule treated every small mark far from larger content as dirt, so leader dots were dropped. Now a small mark is dirt only when no two other small marks lie nearby.
- Coverage was solved from luminance alone, and faded pink seal ink is close to paper in brightness. Strongly hued ink is now detected, and compact, dense clusters of it are reported as stamps (figure regions).

**Second pass, after review in the editor**
The first pass protected each stamp as one solid unit, paper included, and the boxed stamp was protected as a whole rectangle. The watermark then stopped in a hard line at the seal and the box. The user's requirement: a stamp is ink pressed on top, so the watermark must show between its strokes.
- **Stamps are protected stroke by stroke.** Inside a stamp's outline, coverage is measured along the full colour vector from paper to ink, then raised by a square root. Faded ink is un-mixed into a deeper shade of the same ink. Over paper it composites back to its original colour; over the watermark it reads as a pink stroke, not a pale speck.
- **`line_art()` no longer calls blurred ink a photograph.** The boxed stamp and the bold "Doc lap - Tu do - Hanh phuc" heading had 27-30% mid-tones and were protected as photograph rectangles. A figure that is at least 50% paper is now line art when at most 6% of its non-paper pixels lie farther than `max(4, short side / 300)` px from paper. On this image the boxed stamp and the heading measured 1-2%, while the photographs in the test images measured 22-80%.
- **Ink about as bright as the paper must be clearly coloured.** Photo glare lighter than the paper and pale colour halos are no longer content.

**Results on the form image**
- Paper inside the round seal, inside the boxed stamp and around the heading lets the watermark through: 100%.
- Red ink kept above the watermark: round seal 99.8% (mean opacity 0.90), boxed stamp 100% (mean opacity 0.94).
- Leader dots: 0% unprotected.
- Pale protected specks on the whole page fell from 69,548 px to 238 px.
- Exports with a horizontal "AAAAAAAA" watermark at opacity 1 were reviewed at zoom. Watermark letters run through the seal and the box. No hard cut lines at stamp edges, no white specks around the star.

**Verification**
- 150 backend tests passed.
- The new and updated tests were checked to fail on the previous code. They cover:
  - dotted leaders kept while lone dust goes under the watermark;
  - a red seal over black text: ink and crossed text above, paper inside eligible, colour fringes form no stamp;
  - a blurred rectangular stamp is line art while a photograph is not;
  - glare and pale halos are not content.
- On the rebuilt stack, `smoke_test.py`, `layers_smoke_test.py`, `watermark_scope_smoke_test.py` and `template_smoke_test.py` passed.

**Limits**
- Very faint stamps, and stamps under 0.2% or over 15% of the page, are not detected as stamps. Their strokes are then handled as ordinary coloured content.
- Grey or black stamps are handled as ordinary text.
- Black text under a stamp keeps the stamp ink's appearance where they overlap.

## November 30, 2026: CQRS, delete endpoint, CORS, migrations, Postman and frontend tests

Closed the remaining gaps that could be closed without new hosting accounts or a technology change.

**Architecture and code**
- `docs/architecture.md`: C4 System Context, Container and Job Service Component diagrams, a dynamic view of job submission, a deployment view, and the five-question architecture review.
- **CQRS in the Job Service** (`backend/services/job_cqrs/`): commands `SubmitJobCommand` and `ReleaseDocumentJobsCommand`; queries `GetJobStatusQuery`, `GetOwnedJobQuery` and `GetDocumentActivityQuery`, each with its own handler. Handlers return DTOs (`JobAcceptedDto`, `JobStatusDto`) and depend on ports that FastAPI dependency injection supplies. HTTP endpoints only bind, dispatch and map domain errors to status codes.
- **`DELETE /api/documents/{id}`**: owner-only, returns 204 and removes all derived artifacts. It returns 409 while a job is active and restores the document in that case. Afterwards the document returns 404 and its jobs 410.
- **CORS** restricted to `PUBLIC_ORIGIN`, with credentials.
- **Versioned SQL migrations** for all four services, recorded in `schema_migrations`.
- A Postman collection and Vitest frontend tests.

**Results**
- **Unit tests:**
  - 146 backend tests passed (124 earlier plus 22 new: CQRS T1–T5 and related rules, the migration loader, CORS, and the delete and release guards).
  - 7 frontend tests passed (workspace restore and storage safety).
  - The production frontend build still type-checks.
- **Migrations on the existing local databases:** all four recorded `1:baseline` without data changes.
- **Integration on the rebuilt stack:**
  - `smoke_test.py` passed, now including the delete lifecycle: 409 while busy, then 204, 404, 410, a 404 on repeat, and 404 for a stranger.
  - `watermark_scope_smoke_test.py`, `layers_smoke_test.py`, `template_smoke_test.py`, `preview_failure_test.py` and `resilience_test.py` passed.
- **Postman collection, run with Newman 6 inside the Compose network:** 23 requests and 33 assertions, 0 failures.
- **Through the gateway:**
  - Malformed JSON returns 422.
  - A preflight from `http://localhost:8080` receives `Access-Control-Allow-Origin`; a preflight from `https://evil.example` does not.
- **CI:** the workflow now also runs the frontend unit tests and the Newman collection, and still validates against the GitHub Actions schema. It has not yet run on GitHub.
- **Not changed:**
  - **JWT bearer authentication:** not added; see ADR 011.
  - **Backend technology:** still Python/FastAPI rather than ASP.NET Core; this needs the lecturer's decision.
  - **Deployment:** none configured.

## November 30, 2026: GitHub Actions continuous integration

Added `.github/workflows/ci.yml` with four jobs: backend unit tests, the frontend type check and build, Docker Compose integration tests, and image publishing to GitHub Container Registry. Publishing runs only after a push to `main` passes the other jobs. Writing the integration job's secret step exposed a bug in `scripts/setup.ps1`: its pattern `^([A-Z_]+)=replace-me$` skipped names containing digits, so `S3_PASSWORD` kept the placeholder value `replace-me` in generated `.env` files. Both the script and the workflow now match `[A-Z0-9_]+`, and the workflow fails if any placeholder survives. Existing `.env` files are preserved by the script and must be corrected by hand.

- The workflow validates against the GitHub Actions workflow schema (`check-jsonschema --builtin-schema vendor.github-workflows`).
- The secret-generation step, run in bash on a copy of `.env.example`, produced all 9 secrets and left no placeholders. The fixed PowerShell pattern matches the same 9 names.
- The backend unit tests the first job runs passed locally on the same commit: 124 passed.
- Not yet verified: no GitHub-hosted run has happened, so the frontend build, the Compose integration job and the GHCR push await the first push. Automatic deployment is not configured.

## November 20, 2026: scanned line art (maps) protected stroke by stroke

A black-and-white scanned map (714×850 JPEG) produced six overlapping figure rectangles, each protected whole, so the logo template appeared only in rectangular fragments. Inside those rectangles 71–84% of pixels were paper and only 7–10% mid-tones; the photograph in the test suite has 8% paper. Figures with at least 50% paper and at most 20% mid-tones are now line art. Their strokes, labels and stippling stay above the watermark pixel by pixel, and their paper areas let the watermark through; photographs are still protected as whole rectangles. Isolated scan dirt (small marks with no other content nearby) is no longer protected. The scanned map had 82 such marks, and every clean slide and document image had none.

- The user's map exported through the stack with the logo template showed the logo as one continuous shape, with map lines and Japanese labels above it. Opaque foreground covers 3.1% of the page.
- 124 backend unit tests passed, including a line-art drawing test (paper inside shapes shows the watermark, outlines and labels stay above, scan dirt goes under it, the heading's full stop is kept) and a test that photographs stay whole. `smoke_test.py`, `layers_smoke_test.py`, `watermark_scope_smoke_test.py` and `template_smoke_test.py` passed on the rebuilt stack.
- Limits: single-pixel stippling is removed as compression noise, as before. Rotated pages (vertical text) are protected correctly, but their text is reported as many small line fragments.

## November 20, 2026: clean letter edges on JPEG slides

At 300% zoom, the user's ShopWave JPEG showed a dotted rim of pale JPEG specks around every word on top of the logo. Three things caused it. Matting considered pixels up to 2 px beyond the protected mask. An "ink" colour estimated from noise alone hit a nearest-colour fallback, which kept specks at 40–100% opacity. And un-mixing preserved each pixel's own colour noise. In addition, pale chroma blotches more than 24 levels from paper counted as content.

The fix:
- Matting now covers only pixels within 1 px of recognised ink.
- The ink colour comes only from recognised ink pixels.
- Coverage is solved from luminance, and letter edges take the clean ink colour.
- Specks below 12% coverage, and "ink" within 40 levels of paper, become transparent.
- Strongly saturated content keeps its own colours.
- Content detection ignores pale, weakly saturated colour pixels beside dark text.

Results:
- The user's slide: foreground pixels away from the letters dropped from 2,979 to 7; luminance still matches the original (mean error 0.007).
- Other images keep their luminance (p99.9 ≤ 1 level). The earlier logo-halo check is still 0 of 395 pale edge pixels.
- 121 backend unit tests passed, including a new JPEG test that leaves noise beside letters under the watermark. The reconstruction test now checks luminance, because colour fringes are intentionally cleaned. `smoke_test.py`, `layers_smoke_test.py`, `watermark_scope_smoke_test.py` and `template_smoke_test.py` passed on the rebuilt stack. An export with the user's logo template was checked visually.
- Limit: extreme colour fringes (whole RGB channels shifted by a pixel) combined with JPEG quality 60 or lower can still be classified as figures.

## November 20, 2026: framed pictures and text-filled bands as whole panels

A slide JPEG with a pasted diagram showed the logo cut into a stepped shape inside the picture. The picture has a white frame about 12 px wide, only 4–5 levels from the slide background, and a light diagonal-hatch background. The frame alone was under the panel area threshold, and closed rings were rejected, so only two overlapping fragments around the arrows were protected. The caption band was also split, because its text nearly fills the band's height. Panel detection now works one colour at a time. It bridges gaps only across non-paper pixels and adds non-paper pixels inside the convex outline. It accepts closed frames, and it grows an accepted panel outward across non-paper pixels by up to 8 detection pixels, which takes in a thin frame and stops at paper.

- The user's slide: the picture (frame, hatch, people, arrows, cylinder) is one panel and 100% covered; the caption band is one panel; no figure fragments remain. An export with the user's logo template placed across the picture showed the picture and band above the logo with straight edges.
- Earlier images keep their results (requirements page: 1 table and no panels; the other slides: same panel counts, with boxes a few pixels wider to cover anti-aliased edges, which matting keeps transparent over paper).
- 120 backend unit tests passed, including a new PNG/JPEG test for a framed, hatched picture with content drawn to its frame and a band almost filled by text. `smoke_test.py`, `layers_smoke_test.py`, `watermark_scope_smoke_test.py` and `template_smoke_test.py` passed on the rebuilt stack.

## November 20, 2026: layout work rebased onto the legacy-mode cleanup

The local folder was moved onto GitHub `main` (`b7f46e2`, which removed the legacy removal, OCR, background-mask and front/behind modes), and today's layout analysis, colour panels, edge matting and image zoom fix were re-applied on top with a three-way merge. Code that referred to removed pieces was adapted: helpers come from `common.image_layers` instead of the deleted `common.image_text`, the job status no longer reports `candidates`, the processing subprocess returns the layout through GitHub's `prepare()` structure, and no code passes the removed `front` layer. Docs keep GitHub's structure and drop legacy references.

- 118 backend unit tests passed (GitHub's 97 plus 21 layout tests).
- The rebuilt stack passed `smoke_test.py`, `watermark_scope_smoke_test.py`, `layers_smoke_test.py`, `template_smoke_test.py`, `preview_failure_test.py` and `resilience_test.py`. The frontend type check and build ran inside the image build.
- The user's slide again reported 4 text lines and 2 panels, with 0 watermark pixels inside either panel. Their logo template exported successfully.

## November 20, 2026: matted letter edges (no paper halo)

Zoomed previews of an image template under a slide showed a pale paper ring around every letter. The protected mask was binary and widened by one pixel, so anti-aliased edge pixels, which are part paper, were kept opaque on top of the watermark. On the user's slide with a large opaque logo, 211 of 395 edge pixels next to the heading over the logo showed paper. Layout analysis now mattes edges. It solves each edge pixel's coverage against the local paper colour, raising it where sub-pixel colour fringes need it, and stores the un-mixed colour `(C − (1 − a)·P)/a` with a soft alpha. Ink interiors (taken from the raw content pixels, so small gaps stay open), figure interiors and panel interiors stay opaque. Export inserts a paper backing beneath the watermark under every protected pixel. The browser preview draws the same backing with an SVG filter, using the new `layout.paper` colour.

- Edge pixels showing paper over the logo on the user's slide: 211 of 395 before, 0 after. Without a watermark, the composite matches the original to at most 6 levels on that slide (mean 0.03), at most 5 on the Vietnamese requirements page, and at most 1 on the text JPEG.
- 149 backend unit tests passed. New tests cover: no paper ring over a watermark for PNG and JPEG text with colour fringes; reconstruction of the original where no watermark lies; and an "i"-style 2-pixel gap staying transparent. The export test now expects two masked layers (backing and foreground) and checks that transparent pixels keep a paper colour.
- A 16-megapixel page analyses in about 8.4 s, with a traced peak of 321 MB (64-row strips; detection copies are released first).
- Integration: the layers, smoke, background, image-text and template smoke scripts passed on the rebuilt stack. The user's slide and logo template were exported through the stack and checked visually. In the browser preview at 300% zoom, letters sat directly on a 100%-opacity yellow watermark.
- Limits: paper is assumed to be the local background of a soft edge. Text drawn over a photo or a non-panel coloured fill can be matted against the wrong colour and look slightly lighter at its edges.

## November 20, 2026: colour panels stay above the watermark

Slide images showed the watermark over light cards and caption bands, because their fills differ from the paper by only 4–14 colour levels, below the content threshold. Layout analysis now detects colour panels (uniform, nearly rectangular fills with a sharp edge, at least 1% of the page) and protects each panel with its text and images as one unit. Panel contents are reported as part of the panel. A detected "figure" that is just such a fill is reported as a panel. Thin solid stripes are no longer reported as text lines. Native PDF pages report filled rectangles that contain text or images as panels; their export path is unchanged, since the vector watermark already lies beneath those fills. The zoom preview for PNG/JPEG no longer stays at "Loading document..." and keeps the watermark overlay after zooming.

- 144 backend unit tests passed, including six new tests: two panels (white card and rounded grey band) found in PNG and JPEG quality 70 slides with their contents grouped and fully masked; soft shading on a JPEG quality 50 page not reported as a panel; exported watermark absent inside both panels in PNG and JPEG; and native PDF filled panels reported.
- `scripts/layers_smoke_test.py` (now expecting two panels), `scripts/smoke_test.py`, `scripts/background_smoke_test.py` and `scripts/image_text_smoke_test.py` passed against the rebuilt local stack.
- The uploaded slide image (1599×888) through the stack: 4 text lines and 2 panels; a 100%-opacity green watermark left 21,003 pixels on the paper and 0 inside either panel. Earlier artifacts: the Vietnamese requirements page still reports 1 table and no panels; the dark slide box and the framed boxes in the background test image are now panels.
- Limits: panels must be nearly rectangular and uniformly filled; gradient or textured cards are treated as figures or paper. A large card covering most of the page leaves the watermark visible only in the margins. A fill covering 90% or more of the page is treated as paper.

## November 20, 2026: layout analysis before watermarking

PNG/JPEG drafts and scanned PDF pages are now classified before watermarking. A detection copy is enhanced (quadratic paper-illumination flattening, unsharp masking, upscaling of small images); exported pixels still come from the original. Text and table rules/cell text are protected pixel by pixel, blank table cells keep the watermark beneath the grid, and whole figure rectangles stay above it. Scans with an invisible OCR text layer now use this raster path instead of hiding the watermark under the scan image. Native PDF export is unchanged; native pages report text lines, ruled tables and figures. Preparation jobs return a `layout` summary, shown in the editor with optional region outlines.

- 138 backend unit tests passed, including ten new layout tests: text/table/figure classification for PNG, JPEG quality 55 and blurred JPEG; faint text on an unevenly lit scan; page frames not reported as tables or figures; exported red watermark absent inside figures, present on paper and in blank table cells, with glyph pixels unchanged; OCR-layer scans keeping their text layer while showing the watermark; and native PDF layout reporting with a page-sized background fill and no stdout output.
- All nine integration scripts passed against the rebuilt local Compose stack, including the extended `scripts/layers_smoke_test.py` layout assertions and `scripts/resilience_test.py`.
- Browser check: the sample PDF reported 18 text lines; an uploaded generated PNG reported 32 text lines, 1 framed table and 1 figure, with region outlines displayed. The processed result at 100% opacity had 0 red watermark pixels inside the figure and 563 in the table area (blank cells). Screenshots could not be captured because the browser pane was hidden; pixel counts were read from the processed preview.
- Also checked on existing local artifacts: a Vietnamese requirements page (paragraphs and a ruled table) and a slide render (dark panel as figure).
- Limits: classification is heuristic. Tables need visible rules; borderless tables are treated as text. Large headings, logos and diagrams can be reported as text or figures. A framed box is treated as a figure, so the watermark is hidden inside it. Native PDF pages whose background is a full-page image still hide the watermark beneath that image.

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
