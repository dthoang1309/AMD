# Contributor Instructions

Read `RULES.md` before changing the project. It defines the agreed product scope, service boundaries, and English-only project language.

The current scope is image/PDF input and watermarked PDF output, with custom text, five positions, opacity, foreground/background layers, and all/current/selected-page application. Removal, replacement, DOCX, and logo uploads are outside the current frontend scope. Read the October 16 scope revision in RULES.md.

- Keep API services on Python/FastAPI and document processing in queue-backed Python workers.
- Preserve per-service database ownership, transactional outboxes, and idempotent consumers.
- Never commit `.env`, test artifacts, dependency directories, or credentials.
- Keep README instructions and the supported-feature matrix aligned with actual behavior.
- Use the commands in `README.md` for verification. Resilience tests restart only this project's local workers and must not run against production.
- Keep the application local unless deployment is requested. The intended future hosting is Vercel and Railway.
