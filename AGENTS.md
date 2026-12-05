# Contributor Instructions

Read `RULES.md` before changing the project. It defines the agreed product scope, service boundaries, and English-only project language.

The current scope is PDF or common image input (PNG, JPEG, WebP, AVIF, HEIC/HEIF, GIF, BMP, TIFF; other formats are converted to PNG/JPEG on upload) and watermarked PDF output, with an optional note line, Vietnamese and English text, with text, logo/image, and image-plus-text templates; color, size, rotation, and opacity; drag-to-place positioning with percentage coordinates; automatic content layering; and all/current/selected-page application. The UI has no Placement dropdown and no Layer order control. Removal, replacement, and DOCX are out of scope; the API no longer accepts the earlier removal, OCR and background-mask modes. Read the current product scope in section 1 of RULES.md.

- Keep API services on Python/FastAPI and document processing in queue-backed Python workers.
- Preserve per-service database ownership, transactional outboxes, and idempotent consumers.
- Never commit `.env`, test artifacts, dependency directories, or credentials.
- Keep README instructions and the supported-feature matrix aligned with actual behavior.
- Use the commands in `README.md` for verification. Resilience tests restart only this project's local workers and must not run against production.
- Keep the application local unless deployment is requested. The intended future hosting is Vercel and Railway.
