# ClearDoc: MoSCoW prioritisation, Jira backlog and contribution assessment

Prepared for the AMD201 group report. The sprints are reconstructed from the project history: the verification log (`docs/verification.md`), the commit history and the two proposals. Dates are the start and end of each block of work. The Jira board was built from this table after the work was done; say so in the report rather than presenting it as a live board.

## 1. MoSCoW prioritisation

Must have: the minimum for a working, assessable product that meets the AMD201 core features. Should have: important value that the product can ship without. Could have: desirable improvements, done only if time allows. Won't have (this release): agreed to be out of scope.

### Must have (21 of 22 done)

| ID | Story | Epic | Points | Status |
|---|---|---|---|---|
| US01 | Upload and validate a PDF | E1 | 5 | Done |
| US02 | Upload a PNG or JPEG as a single-page PDF | E1 | 3 | Done |
| US03 | Submit a watermark job asynchronously | E5 | 8 | Done |
| US04 | Follow the job status | E5 | 3 | Done |
| US05 | Outbox, idempotent consumers and a database per service | E5 | 8 | Done |
| US06 | Add a text watermark with colour, size, opacity and rotation | E2 | 5 | Done |
| US07 | Generate previews from the processed PDF | E6 | 5 | Done |
| US08 | Download through a signed link | E6 | 3 | Done |
| US09 | Keep each visitor's files private with an anonymous session | E7 | 5 | Done |
| US10 | Expire files after 24 hours | E7 | 3 | Done |
| US11 | Run every service with Docker Compose behind an Nginx gateway | E8 | 5 | Done |
| US12 | Design the landing page and upload experience | E1 | 5 | Done |
| US13 | Drag the watermark on the preview | E3 | 5 | Done |
| US14 | Apply the watermark to all, the current or selected pages | E3 | 3 | Done |
| US16 | Keep native PDF content above the watermark | E4 | 8 | Done |
| US22 | Smoke and integration test scripts | E8 | 5 | Done |
| US23 | Publish the code on GitHub and remove the legacy modes | E8 | 3 | Done |
| US24 | Layout analysis for images and scanned pages | E4 | 13 | Done |
| US27 | Continuous integration with GitHub Actions | E8 | 5 | Done |
| US32 | C4 diagrams and architecture decision records | E8 | 3 | Done |
| US37 | Pick a corner or side from a nine-spot grid | E3 | 3 | Done |
| US43 | Group report, demonstration video and presentation | E8 | 5 | In Progress |

### Should have (20 of 20 done)

| ID | Story | Epic | Points | Status |
|---|---|---|---|---|
| US15 | Move between steps with Back and Forward and restore the workspace | E6 | 3 | Done |
| US17 | Zoom the preview from 50% to 300% | E6 | 3 | Done |
| US18 | Compare original and processed pages | E6 | 3 | Done |
| US19 | Watermark with a logo or image and optional caption (server) | E2 | 5 | Done |
| US20 | Choose and manage image templates (interface) | E2 | 3 | Done |
| US21 | Save named templates in the browser | E2 | 3 | Done |
| US25 | Clean letter edges without a paper halo | E4 | 5 | Done |
| US26 | Outline detected regions on the preview | E4 | 2 | Done |
| US28 | CQRS in the Job Service | E5 | 8 | Done |
| US29 | Versioned SQL migrations | E5 | 3 | Done |
| US30 | Delete a document and everything derived from it | E7 | 3 | Done |
| US31 | Restrict browser access to the application origin | E7 | 1 | Done |
| US33 | Postman collection run with Newman | E8 | 3 | Done |
| US34 | Frontend unit tests with Vitest | E8 | 2 | Done |
| US35 | Keep red seals and dotted leader lines above the watermark | E4 | 8 | Done |
| US36 | Simpler editor in clear steps with a template library | E2 | 8 | Done |
| US38 | Add a note line on every page | E2 | 5 | Done |
| US39 | Write watermark text in Vietnamese or English | E2 | 5 | Done |
| US40 | Upload any common image format | E1 | 5 | Done |
| US41 | Scale down large watermark images automatically | E2 | 2 | Done |

### Could have (1 of 7 done)

| ID | Story | Epic | Points | Status |
|---|---|---|---|---|
| US42 | Keep the preview docked and fitted to the window | E6 | 2 | Done |
| US44 | Deploy to the cloud (Vercel and Railway) | E9 | 8 | To Do |
| US45 | Split large scanned documents across several workers | E9 | 8 | To Do |
| US46 | User accounts through an identity provider (JWT) | E7 | 8 | To Do |
| US47 | Local paper tint inside stamps | E4 | 3 | To Do |
| US48 | Tiled watermark pattern | E2 | 3 | To Do |
| US49 | Monitoring dashboards and alerts | E9 | 5 | To Do |

### Won't have (this release)

| Item | Reason |
|---|---|
| Remove existing watermarks | Dropped in the revised scope (16 Oct 2026); the API rejects removal modes. |
| Edit Word (DOCX) documents | Out of scope; users export to PDF first. |
| SVG and animated images | Vector files can carry scripts; animations have no single page to watermark. |
| Reconstruct editable layers from flattened photos | Not reliably possible; layering on images is an approximation. |

## 2. Epics

| Key | Epic | Goal | Stories | Points |
|---|---|---|---|---|
| E1 | Document intake and validation | Accept PDFs and images safely and turn them into a document the pipeline can process. | 4 | 18 |
| E2 | Watermark design | Text and image watermarks, style, templates and the note line. | 9 | 39 |
| E3 | Placement and page selection | Where the watermark goes and on which pages. | 3 | 11 |
| E4 | Content layering and layout analysis | Keep document content above the watermark for PDFs, images and scans. | 6 | 39 |
| E5 | Asynchronous processing and reliability | Queue-based jobs, outbox, idempotency, CQRS and migrations. | 5 | 30 |
| E6 | Preview, comparison and download | Editing preview, processed previews, comparison and signed downloads. | 6 | 19 |
| E7 | Security, privacy and retention | Session ownership, origin checks, deletion and expiry. | 5 | 20 |
| E8 | Quality, CI/CD and documentation | Tests, Docker, GitHub Actions, Postman, C4 and the coursework deliverables. | 8 | 31 |
| E9 | Deployment and scaling | Future work beyond the local release. | 3 | 21 |

## 3. Sprints

In Jira the sprints are named AM Sprint 1, AM Sprint 2 and AM Sprint 3; paste the goal below into the Sprint goal field of each sprint.

| Sprint | Jira name | Dates | Goal | Stories | Points | Done |
|---|---|---|---|---|---|---|
| Sprint 1 - Foundation, layering and preview | AM Sprint 1 (id 72) | 13 Oct 2026 - 14 Nov 2026 | A visitor can upload a PDF or image, add a text or logo watermark beneath the content, follow the job, compare and download the result privately. | 22 | 99 | 99 |
| Sprint 2 - Layout analysis, architecture and CI | AM Sprint 2 (id 73) | 16 Nov 2026 - 30 Nov 2026 | Images and scans keep their content above the watermark, and the system has CQRS, migrations, CI and documentation. | 12 | 51 | 51 |
| Sprint 3 - Editor, formats and release | AM Sprint 3 (id 74) | 1 Dec 2026 - 6 Dec 2026 | A simpler editor with a note line, Vietnamese text and any common image format, ready for submission. | 9 | 43 | 38 |
| Product backlog (not started) | Backlog | - | Future work | 6 | 35 | 0 |

## 4. Jira backlog

Story points use the Fibonacci scale. Priority maps Must to Highest, Should to High and Could to Medium. The same data is in `jira-import.csv`.

| ID | Epic | Story | Acceptance criteria | MoSCoW | Points | Assignee | Sprint | Status |
|---|---|---|---|---|---|---|---|---|
| US01 | E1 | **Upload and validate a PDF**. As a user, I want to upload a PDF so that I can watermark it. | Real PDF structure checked; 20 MB and 50-page limits; password-protected and damaged files refused with a clear message. | Must | 5 | Dau Tuan Hoang | 1 | Done |
| US02 | E1 | **Upload a PNG or JPEG as a single-page PDF**. As a user, I want to upload an image so that I get a watermarked PDF from it. | PNG/JPEG content verified; EXIF orientation applied; output is a one-page PDF. | Must | 3 | Dau Tuan Hoang | 1 | Done |
| US03 | E5 | **Submit a watermark job asynchronously**. As a user, I want processing to run in the background so that the page stays responsive. | POST /api/jobs returns 202 with a job ID; work is queued in RabbitMQ and done by the processing worker. | Must | 8 | Dau Tuan Hoang | 1 | Done |
| US04 | E5 | **Follow the job status**. As a user, I want to see real progress so that I know when my file is ready. | States QUEUED, PROCESSING, GENERATING_PREVIEW, COMPLETED, COMPLETED_WITH_PREVIEW_ERROR and FAILED; no invented percentages. | Must | 3 | Dau Tuan Hoang | 1 | Done |
| US05 | E5 | **Outbox, idempotent consumers and a database per service**. As the team, we want reliable messaging so that no job is lost or done twice. | Transactional outbox per service; duplicate deliveries ignored; each service owns its PostgreSQL database. | Must | 8 | Dau Tuan Hoang | 1 | Done |
| US06 | E2 | **Add a text watermark with colour, size, opacity and rotation**. As a user, I want to style my watermark text so that it fits my document. | Text up to 60 characters; colour, size 12-120 pt, opacity 0-100% and rotation -90 to 90 degrees applied in the export. | Must | 5 | Dau Tuan Hoang | 1 | Done |
| US07 | E6 | **Generate previews from the processed PDF**. As a user, I want previews made from the real result so that I can trust them. | Preview worker renders the processed PDF; a preview failure still allows the download. | Must | 5 | Dau Tuan Hoang | 1 | Done |
| US08 | E6 | **Download through a signed link**. As a user, I want a private download link so that only I can get my result. | Signed token valid for 15 minutes; invalid or expired tokens return 403. | Must | 3 | Dau Tuan Hoang | 1 | Done |
| US09 | E7 | **Keep each visitor's files private with an anonymous session**. As a user, I want my files to be visible only to me without creating an account. | Signed HttpOnly session cookie; another session gets 404 for my documents and jobs. | Must | 5 | Dau Tuan Hoang | 1 | Done |
| US10 | E7 | **Expire files after 24 hours**. As a user, I want my files removed automatically so that they are not kept longer than needed. | Cleanup worker removes expired originals, results and previews; expired jobs return 410. | Must | 3 | Dau Tuan Hoang | 1 | Done |
| US11 | E8 | **Run every service with Docker Compose behind an Nginx gateway**. As the team, we want one command to start the system so that everyone runs the same stack. | docker compose up starts gateway, frontend, APIs, workers, RabbitMQ, PostgreSQL and RustFS with health checks. | Must | 5 | Dau Tuan Hoang | 1 | Done |
| US12 | E1 | **Design the landing page and upload experience**. As a user, I want a clear start page so that I know what to upload and what happens next. | Drag-and-drop or browse; sample PDF; limits shown; how-it-works, benefits and FAQ sections. | Must | 5 | Doan Khanh Dang | 1 | Done |
| US13 | E3 | **Drag the watermark on the preview**. As a user, I want to move the watermark directly on the page so that I can place it exactly. | Outline can be dragged and moved with arrow keys; position stored as page percentages and used in the export. | Must | 5 | Vo Thien Phuc | 1 | Done |
| US14 | E3 | **Apply the watermark to all, the current or selected pages**. As a user, I want to choose pages so that other pages stay unchanged. | All, current page or ticked pages; unselected pages keep their content, appearance and rotation. | Must | 3 | Vo Thien Phuc | 1 | Done |
| US15 | E6 | **Move between steps with Back and Forward and restore the workspace**. As a user, I want to reload without losing my work. | Upload, customise and result steps follow browser history; reload restores the document, settings and job while they are valid. | Should | 3 | Doan Khanh Dang | 1 | Done |
| US16 | E4 | **Keep native PDF content above the watermark**. As a user, I want the watermark beneath text and images so that my document stays readable. | Vector watermark placed beneath text, frames and embedded images; a recognised solid page background moves below it. | Must | 8 | Dau Tuan Hoang | 1 | Done |
| US17 | E6 | **Zoom the preview from 50% to 300%**. As a user, I want to zoom so that I can check details. | Slider and Fit button; scrolling inside the preview; zoom never changes the export. | Should | 3 | Doan Khanh Dang | 1 | Done |
| US18 | E6 | **Compare original and processed pages**. As a user, I want to see before and after side by side. | Result and Compare views use server-rendered previews of the actual output. | Should | 3 | Vo Thien Phuc | 1 | Done |
| US19 | E2 | **Watermark with a logo or image and optional caption (server)**. As a user, I want to use my own logo so that the watermark carries my brand. | PNG/JPEG up to 5 MB; asset snapshotted into the job; transparency kept; native text caption. | Should | 5 | Dau Tuan Hoang | 1 | Done |
| US20 | E2 | **Choose and manage image templates (interface)**. As a user, I want to pick my logo template in the editor. | Template list with image thumbnails, expiry state and delete; preview shows the logo and caption. | Should | 3 | Vo Thien Phuc | 1 | Done |
| US21 | E2 | **Save named templates in the browser**. As a user, I want to reuse my watermark setup on other documents. | Up to 20 templates in browser storage; no file bytes stored; expired image templates disabled. | Should | 3 | Doan Khanh Dang | 1 | Done |
| US22 | E8 | **Smoke and integration test scripts**. As the team, we want end-to-end checks against the running stack. | Scripts cover upload, queue, watermark, previews, download, validation, idempotency and session isolation. | Must | 5 | Dau Tuan Hoang | 1 | Done |
| US23 | E8 | **Publish the code on GitHub and remove the legacy modes**. As the team, we want one clean, version-controlled scope. | Repository created; removal, OCR and background-mask modes removed; documentation aligned with the scope. | Must | 3 | Dau Tuan Hoang | 2 | Done |
| US24 | E4 | **Layout analysis for images and scanned pages**. As a user, I want text, tables, figures and colour panels kept above the watermark on images and scans. | Detection copy enhanced; text and table rules protected pixel by pixel; photos as whole rectangles; line art stroke by stroke; region counts reported. | Must | 13 | Nguyen Ba Tan | 2 | Done |
| US25 | E4 | **Clean letter edges without a paper halo**. As a user, I want the watermark to meet each letter cleanly. | Anti-aliased edges alpha-matted against local paper; JPEG noise and colour fringes left under the watermark. | Should | 5 | Nguyen Ba Tan | 2 | Done |
| US26 | E4 | **Outline detected regions on the preview**. As a user, I want to see what was detected so that I can trust the result. | Show/Hide detected regions toggles coloured outlines for text, tables, figures and panels. | Should | 2 | Nguyen Ba Tan | 2 | Done |
| US27 | E8 | **Continuous integration with GitHub Actions**. As the team, we want every push tested automatically. | Backend tests, frontend tests and build, Compose integration tests with Newman, and image publishing to GHCR on main. | Must | 5 | Nguyen Ba Tan | 2 | Done |
| US28 | E5 | **CQRS in the Job Service**. As the team, we want commands and queries separated so that the API stays thin and testable. | Submit and release commands, status, ownership and activity queries, each with a handler, DTOs and ports injected by FastAPI. | Should | 8 | Nguyen Ba Tan | 2 | Done |
| US29 | E5 | **Versioned SQL migrations**. As the team, we want schema changes recorded and repeatable. | Numbered migrations per service, applied once under an advisory lock and recorded in schema_migrations. | Should | 3 | Nguyen Ba Tan | 2 | Done |
| US30 | E7 | **Delete a document and everything derived from it**. As a user, I want to remove my file before it expires. | DELETE /api/documents/{id} returns 204; 409 while a job is active; afterwards 404 for the document and 410 for its jobs. | Should | 3 | Nguyen Ba Tan | 2 | Done |
| US31 | E7 | **Restrict browser access to the application origin**. As the team, we want cross-site requests refused. | CORS allows only PUBLIC_ORIGIN; mutations without the application Origin return 403. | Should | 1 | Nguyen Ba Tan | 2 | Done |
| US32 | E8 | **C4 diagrams and architecture decision records**. As a reader, I want to understand the architecture and why it was chosen. | Context, Container and Component diagrams, a dynamic view, deployment view and ADRs. | Must | 3 | Nguyen Ba Tan | 2 | Done |
| US33 | E8 | **Postman collection run with Newman**. As the team, we want repeatable API checks. | Success path, negative tests and delete lifecycle with assertions; runs headless in CI. | Should | 3 | Nguyen Ba Tan | 2 | Done |
| US34 | E8 | **Frontend unit tests with Vitest**. As the team, we want the editor logic tested. | Tests for workspace restore, placement, validation, image resizing and formats. | Should | 2 | Nguyen Ba Tan | 2 | Done |
| US35 | E4 | **Keep red seals and dotted leader lines above the watermark**. As a user of official forms, I want stamps and dotted lines to stay visible. | Seal ink kept stroke by stroke while the watermark shows through the paper inside; grouped dots kept, lone dust dropped. | Should | 8 | Nguyen Ba Tan | 3 | Done |
| US36 | E2 | **Simpler editor in clear steps with a template library**. As a user, I want fewer, clearer controls. | Watermark (Text or Image), Position, Style, Note line, Pages and Your templates; Save as template stores the whole setup. | Should | 8 | Nguyen Ba Tan | 3 | Done |
| US37 | E3 | **Pick a corner or side from a nine-spot grid**. As a user, I want quick placement that never leaves the page. | Nine presets plus dragging; the rotated watermark always stays inside the 24 pt margin in preview and export. | Must | 3 | Nguyen Ba Tan | 3 | Done |
| US38 | E2 | **Add a note line on every page**. As a user, I want a small notice such as "Do not copy" on each page. | Top or bottom, left/centre/right, 6-24 pt, italic, printed on top of all page content. | Should | 5 | Nguyen Ba Tan | 3 | Done |
| US39 | E2 | **Write watermark text in Vietnamese or English**. As a Vietnamese user, I want my text drawn exactly as typed. | Noto Sans embedded in the export and loaded in the preview; unsupported characters and line breaks rejected. | Should | 5 | Nguyen Ba Tan | 3 | Done |
| US40 | E1 | **Upload any common image format**. As a user, I want to upload phone photos and web images directly. | WebP, AVIF, HEIC, GIF, BMP and TIFF converted on upload; multi-page TIFF becomes a PDF; large photos scaled down. | Should | 5 | Nguyen Ba Tan | 3 | Done |
| US41 | E2 | **Scale down large watermark images automatically**. As a user, I want big logos accepted instead of refused. | Images up to 50 MB resized in the browser to 2,000 px or 5 MB before upload, keeping PNG transparency. | Should | 2 | Nguyen Ba Tan | 3 | Done |
| US42 | E6 | **Keep the preview docked and fitted to the window**. As a user, I want to see the whole page while I change settings. | Desktop preview stays in place while the controls scroll; 100% shows the whole page; phones keep a stacked layout. | Could | 2 | Nguyen Ba Tan | 3 | Done |
| US43 | E8 | **Group report, demonstration video and presentation**. As the team, we want to submit and present the project. | Report (Word and PDF) with the six sections, video with timestamps, slides, AI declaration and contribution evidence. | Must | 5 | Nguyen Ba Tan | 3 | In Progress |
| US44 | E9 | **Deploy to the cloud (Vercel and Railway)**. As a user, I want to use ClearDoc without installing anything. | Frontend on Vercel, services on Railway, HTTPS, managed secrets and a public URL. | Could | 8 | Unassigned | Backlog | To Do |
| US45 | E9 | **Split large scanned documents across several workers**. As a user, I want 50-page scans processed reliably and quickly. | Page chunks processed in parallel and merged; measured against the 60-second processing limit. | Could | 8 | Unassigned | Backlog | To Do |
| US46 | E7 | **User accounts through an identity provider (JWT)**. As a returning user, I want my documents kept in an account. | Established identity provider; APIs validate issuer, audience, signature and expiry. | Could | 8 | Unassigned | Backlog | To Do |
| US47 | E4 | **Local paper tint inside stamps**. As a user, I want no pink fragments where a seal overlaps text. | Coverage measured against the local paper colour inside stamp outlines. | Could | 3 | Unassigned | Backlog | To Do |
| US48 | E2 | **Tiled watermark pattern**. As a user, I want the watermark repeated across the page. | Grid of repeated text or logo with spacing and rotation; same layering rules. | Could | 3 | Unassigned | Backlog | To Do |
| US49 | E9 | **Monitoring dashboards and alerts**. As an operator, I want to see queue depth, failures and latency. | Metrics and traces exported; alerts for failed jobs and dead letters. | Could | 5 | Unassigned | Backlog | To Do |

### Importing into Jira

1. Create a Scrum project (company-managed is easiest for imports) and enable the Story Points field.
2. Create users or invite the four members so the Assignee names can be mapped.
3. In Jira, open the project, then Project settings or the top menu: **Import issues from CSV** (System > External system import > CSV for company-managed).
4. Upload `jira-import.csv` (UTF-8). Map: Issue Id, Parent Id (links stories to epics), Issue Type, Summary, Description, Priority, Story Points, Assignee, Sprint, Status, Labels.
5. Sprints are created by name. Close Sprints 1 and 2 after import so the board shows Sprint 3 as active and the remaining items in the backlog.
6. Take screenshots of the backlog, the sprint boards and the burndown/velocity reports for the report. Note that the board was compiled on 5 December 2026 from the project history.

## 5. Contribution assessment

Measured from the repository (added bytes of source, excluding the npm lock file) and from the delivered story points. Volume is one input; the final percentages should be agreed by the whole team.

| Member | Role | Delivered story points | Share of points | Source code added | Main work |
|---|---|---|---|---|---|
| Nguyen Ba Tan (GCS230446) | Team leader, Scrum Master, developer | 91 | 47% | about 230 KB code, 70 KB docs | Layout analysis and stamp protection, CQRS, migrations, delete, CORS, CI/CD, Postman, Vitest, C4 and ADRs, editor redesign, note line, Vietnamese text, image formats, report |
| Dau Tuan Hoang (GCS230239) | Developer, original codebase | 74 | 38% | about 154 KB code, 39 KB docs | Microservices, RabbitMQ, outbox and idempotency, PostgreSQL per service, RustFS, Nginx, Docker Compose, PDF/image processing, previews, sessions, cleanup, smoke tests |
| Doan Khanh Dang (GCS240046) | UI/UX and frontend | 14 | 7% | shares about 99 KB of frontend code with Phuc | Landing page and upload experience, navigation and workspace restore, zoom, template saving |
| Vo Thien Phuc (GCS250093) | UI/UX and frontend | 14 | 7% | shares about 99 KB of frontend code with Dang | Drag-to-place watermark, page selection, compare view, image template interface |

**Proposed split (by amount of work):** Nguyen Ba Tan 45%, Dau Tuan Hoang 35%, Doan Khanh Dang 10%, Vo Thien Phuc 10%.

How it was scored: the two measures agree closely. Story points give 47% / 38% / 7% / 7%, and added source code gives about 48% / 32% / 10% / 10%. The proposed split is close to their average. Tan also led the team, ran the Scrum process and wrote the report. Hoang's share reflects the architecture foundation that every later feature depends on. The frontend in the first commit is credited to Dang and Phuc as the team reported; nothing in the repository separates their individual shares, so they are split equally. Adjust if the team knows otherwise. Note in the AI declaration that much of the later implementation was AI-assisted.
