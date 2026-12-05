# Report Screenshot Checklist

The group report leaves a dashed red placeholder for every screenshot the team captures. Save each screenshot in `docs/report/screenshots/` with the exact file name below (`.png` or `.jpg`). When the report is rebuilt, each saved file replaces its placeholder automatically, with the caption shown here.

The velocity chart is drawn for the report from the sprint data, so no Jira velocity or full-backlog screenshot is needed.

## Before you start

- Start the stack: `.\scripts\setup.ps1` (first time), then `docker compose up -d --no-build`, and open http://localhost:8080.
- Use a full browser window (about 1920 × 1080) with the address bar visible, at 100% zoom.
- Hide anything personal: bookmarks bar, other tabs, e-mail addresses, notifications.
- Use a fresh browser session (a private window) so no earlier uploads appear.
- Capture with `Win + Shift + S` (window or full screen) and save as PNG.
- For terminal screenshots: maximise the PowerShell window, run `cls` first so only the test output shows, and make the text readable (`Ctrl` + mouse wheel to change the font size).

## Status

Saved on 5 December 2026: 13 of 19 screenshots. Still needed: `sprint2-03-cqrs-tests`, `run-01-unit-tests`, `run-02-smoke-tests`, `run-03-newman`, `github-01-actions`, `github-02-repository`. Step-by-step guides for each are below the tables.

## Sprint One

| # | File name | Status | Caption in the report |
|---|---|---|---|
| 1 | `sprint1-01-landing.png` | Saved | Landing page with the upload area (Sprint One increment) |
| 2 | `sprint1-02-editor.png` | Saved | Editor: the CONFIDENTIAL text watermark dragged into place on the sample PDF, rotated 45 degrees at 48% opacity |
| 3 | `sprint1-03-layering.png` | Saved | Live preview at 300% zoom: the native PDF text stays above a full-opacity watermark |
| 4 | `sprint1-04-result.png` | Saved | Processed result rendered from the real output, with the Download PDF button |
| 5 | `sprint1-05-jira-backlog.png` | Saved | Jira backlog of AM Sprint 1: 22 work items, 99 story points done |

## Sprint Two

| # | File name | Status | Caption in the report |
|---|---|---|---|
| 6 | `sprint2-01-detected-regions.png` | Saved | Detected regions on a photographed form: text lines in blue, the seal and the stamp in red |
| 7 | `sprint2-02-pdf-regions.png` | Saved | Detected text lines outlined on a native PDF page, drawn above an opaque watermark |
| 8 | `sprint2-03-cqrs-tests.png` | **Needed** (guide A) | CQRS handler and migration tests: 22 passed |
| 9 | `sprint2-04-jira-backlog.png` | Saved | Jira backlog of AM Sprint 2: 12 work items, 51 story points done |

## Sprint Three

| # | File name | Status | Caption in the report |
|---|---|---|---|
| 10 | `sprint3-01-editor-vietnamese.png` | Saved | Editor: Vietnamese watermark "BẢN NHÁP" at the top, italic Vietnamese note line and live preview |
| 11 | `sprint3-02-seal.png` | Saved | Image watermark at full opacity on a photographed form at 300% zoom: the red seal, the text and the dotted lines stay above it |
| 12 | `sprint3-03-pages.png` | Saved | Pages step: pages 1–4 of a 19-page PDF selected, with the Vietnamese watermark and note line |
| 13 | `sprint3-04-jira-backlog.png` | Saved | Jira backlog of AM Sprint 3: 9 work items, 38 story points done, US43 in progress |

## Other sections of the report

| # | File name | Section | Status |
|---|---|---|---|
| 14 | `run-01-unit-tests.png` | Integration Testing | **Needed** (guide B) |
| 15 | `run-02-smoke-tests.png` | Integration Testing | **Needed** (guide C) |
| 16 | `run-03-newman.png` | Integration Testing | **Needed** (guide D) |
| 17 | `github-01-actions.png` | Deployment and CI/CD | **Needed** (guide E, needs a push first) |
| 18 | `github-02-repository.png` | Deployment and CI/CD | **Needed** (guide F) |
| 19 | `run-04-docker.png` | Deployment and CI/CD | Saved |

## Step-by-step guides

Open PowerShell in the project folder for every guide:

```powershell
cd D:\BaTan\AMD201\AMD201\AMD
```

### 0. One-time preparation

The `.venv` folder in the project was created on another computer (it points to `C:\Users\Admin\...`), so it does not run here. Recreate it once (about 2 minutes):

```powershell
Remove-Item -Recurse -Force .venv
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
```

Guides B (frontend part) and D need Node.js, which is not installed on this computer. Install the Node.js 24 LTS version from https://nodejs.org, close and reopen PowerShell, then check it with `node --version`.

### A. `sprint2-03-cqrs-tests.png` – CQRS and migration tests

No Docker needed. These tests run the CQRS command and query handlers with in-memory fakes, plus the migration and HTTP rule tests.

```powershell
cls
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m pytest backend/tests/test_job_cqrs.py backend/tests/test_migrations_and_http.py -v
```

Expected result (about 6 seconds): 22 lines ending in `PASSED`, for example `test_t1_valid_command_is_accepted_and_visible_through_the_query PASSED`, and the last line `22 passed`. Capture the whole list from the first `PASSED` line to `22 passed`. If it does not fit, make the font smaller.

### B. `run-01-unit-tests.png` – backend and frontend unit tests

Backend (about 2.5 minutes):

```powershell
cls
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m pytest backend/tests -q
```

Expected: rows of green dots, then `197 passed`.

Frontend (in the same window, so both results are in one screenshot):

```powershell
cd frontend
npm ci
npm test
cd ..
```

`npm ci` is needed only the first time. Expected: `Test Files  5 passed (5)` and `Tests  25 passed (25)`. Capture the window so the backend `197 passed` line and the frontend `25 passed` line are both visible. If they do not fit, scroll so the end of the backend run and the frontend summary are both on screen, or put two terminal windows side by side.

### C. `run-02-smoke-tests.png` – smoke tests on the running stack

Start Docker Desktop first, then:

```powershell
cls
docker compose up -d --no-build
docker compose ps
```

Wait until every service shows `Up` and `(healthy)` (run `docker compose ps` again after 30 seconds if some say `starting`). Then run the four scripts:

```powershell
.\.venv\Scripts\python.exe scripts/smoke_test.py
.\.venv\Scripts\python.exe scripts/watermark_scope_smoke_test.py
.\.venv\Scripts\python.exe scripts/layers_smoke_test.py
.\.venv\Scripts\python.exe scripts/template_smoke_test.py
```

Each script ends with a line that starts with `PASS` (the layers script prints one for PDF, PNG and JPEG; the template script prints one for each template type). Capture the `docker compose ps` table and the `PASS` lines. If everything does not fit, run `cls` before the scripts and capture only the four commands with their `PASS` lines; `docker compose ps` is already shown by `run-04-docker.png`.

### D. `run-03-newman.png` – Postman collection with Newman

The stack must be running (guide C). Newman needs two files to upload: the sample PDF and a fake Word file used by a negative test. Prepare them in a temporary folder and run the collection:

```powershell
New-Item -ItemType Directory -Force "$env:TEMP\postman" | Out-Null
Invoke-WebRequest http://localhost:8080/api/sample -OutFile "$env:TEMP\postman\sample.pdf"
Set-Content "$env:TEMP\postman\notes.docx" 'not a Word document'
cls
npx --yes newman@6 run docs/postman/ClearDoc.postman_collection.json --working-dir "$env:TEMP\postman" --delay-request 1000
```

The first run downloads Newman (answer nothing; `--yes` accepts). It takes about one minute. Expected: a list of requests with green ticks, then a summary table with `requests 21`, `assertions 31` and `0` in the **failed** column. Capture the summary table, with as many green ticks above it as fit.

### E. `github-01-actions.png` – GitHub Actions run

The CI workflow runs on GitHub only after the code is pushed. The current changes are not committed or pushed yet, so do this step when the team is ready to push (ask me to commit and push, or push yourself).

1. After the push, open https://github.com/dthoang1309/AMD/actions.
2. Click the newest run of the **CI** workflow on `main`.
3. Wait about 10–15 minutes until every job has a green tick: Backend unit tests, Frontend type check and build, Docker Compose integration tests, and Publish images to GHCR (shown twice: backend and frontend).
4. Capture the run summary page with the job graph and the green **Success** status.

If a job fails, click it, copy the red error lines and send them to me. After a green run, tell me so I can change "first GitHub run pending" in the test table to the real result.

### F. `github-02-repository.png` – repository page

1. Open https://github.com/dthoang1309/AMD (after the push, so the latest files and commits show).
2. Capture the page with the file list, the latest commit message and the commit count, and the README below it.
3. Alternative: click the commit count (for example "5 Commits") and capture the **Commits** page with the commit history.

## Still to add (not screenshots)

- The video demonstration link and timestamps (cover page and Video Demonstration section).
- Signatures.
