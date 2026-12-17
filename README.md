# The Invoice That Almost Got Paid: Deva Raj

## The problem, in my words

A municipal accounts department processes hundreds of supplier PDFs and scanned invoices every week. Clerks manually transcribe vendor details, invoice numbers, dates, line items, taxes, and totals into payment systems—which inevitably leads to typos, arithmetic oversights, and accidental duplicate payments when the same supplier invoice arrives twice (for example, once via email as a digital PDF and later as a rescanned attachment).

**Smart Invoice Extraction & Verification System** solves this by automating PDF ingestion, OCR fallback, structured AI extraction, deterministic financial verification, and conservative duplicate detection—while keeping a human clerk firmly in control. **The AI never authorizes payments.**

---

## Questions I asked (and the answers), and questions I'd still ask

See [docs/QUESTIONS_AND_ASSUMPTIONS.md](docs/QUESTIONS_AND_ASSUMPTIONS.md) for the complete breakdown.

**Answered by the SmartDocs specification:**
- AI must extract structured invoice data, surface evidence and warnings, and never independently approve payments.
- Persistence uses MySQL 8 (`smart_invoice_db`) with 12 normalized tables, `BIGINT UNSIGNED` primary keys, `DECIMAL` financial columns (never `FLOAT`), and no global unique constraint on `invoice_number`.
- Extraction uses PyMuPDF, Tesseract OCR fallback for scanned PDFs, and Google Gemini structured JSON validated with Pydantic v2.
- Confidence uses evidence-based `HIGH` / `MEDIUM` / `LOW` labels rather than uncalibrated LLM probabilities.

**Questions I would still ask the accounts/hiring team before production rollout:**
1. Can municipal supplier invoices be sent to an external cloud LLM API (Google Gemini), or must PII/banking fields be redacted or processed inside an isolated VPC?
2. Should multi-invoice combined PDFs or non-PDF image uploads (`.jpg`, `.png`) be supported?
3. How should credit notes and revised invoices (`INV-001-R1`) be modeled in duplicate detection?
4. Should SSO/OIDC enforce segregation of duties so the uploader cannot also be the final approver?

---

## Assumptions I made

1. **External AI Privacy:** Invoice text is transmitted to Google Gemini only when a valid `GOOGLE_API_KEY` is configured in `backend/.env`; no keys are stored in frontend code or Git.
2. **Authentication Scope:** Full login/JWT RBAC flows were deferred to stay focused on core extraction, validation, duplicate detection, and review workflows. Default `clerk` and `reviewer` accounts (`users` table with PBKDF2-SHA256 password hashes) maintain foreign-key integrity in `invoice_reviews` and `audit_logs`.
3. **Currency & Rounding:** Missing currency defaults to `INR` (`CHAR(3)`), and `Decimal` reconciliation uses a `0.05` rounding tolerance.
4. **Vendor Verification:** Extracted suppliers not found in `vendors` stay unlinked (`VENDOR_UNKNOWN` warning) until a human reviewer approves the invoice.
5. **Tesseract OCR on Windows:** Scanned PDFs require the `tesseract.exe` binary installed on `PATH` or `TESSERACT_CMD`; if missing, OCR failures are explicitly logged on `extraction_runs` rather than silently ignored.

---

## What I built and how to run it

- **Backend (`backend/`):** Async FastAPI + SQLAlchemy 2.0 + Pydantic v2 + Alembic + PyMuPDF + Pillow/Tesseract OCR + `google-genai` structured output + deterministic `Decimal` validation engine + conservative duplicate detection + audit logging across 12 MySQL 8 tables (`database/schema.sql`).
- **Frontend (`frontend/`):** Next.js 15 (App Router, TypeScript strict, Tailwind CSS, React Hook Form, Lucide React) with a dark-navy enterprise sidebar covering Dashboard, Invoices, Upload Dropzone, Two-Column PDF + Verification Workspace, Vendors, Review Queue, and Audit Logs.

### Setup & Run Commands (Windows PowerShell)

1. **MySQL 8 Database Setup:**
   ```powershell
   & "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" -u root -p -e "SOURCE c:/Users/G RUCHITHA/python pro/smart-invoice/database/schema.sql;"
   ```

2. **Backend Setup & Migrations:**
   ```powershell
   cd "c:\Users\G RUCHITHA\python pro\smart-invoice\backend"
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install --upgrade pip
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   Copy-Item .env.example .env
   # Edit backend\.env with your DATABASE_URL, GOOGLE_API_KEY, and GEMINI_MODEL (e.g. gemini-3.8-flash)
   .\.venv\Scripts\alembic.exe upgrade head
   .\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
   ```

3. **Frontend Setup & Startup:**
   ```powershell
   cd "c:\Users\G RUCHITHA\python pro\smart-invoice\frontend"
   Copy-Item .env.example .env.local
   npm.cmd install
   npm.cmd run dev
   ```
   Open `http://localhost:3000` (and `http://127.0.0.1:8000/docs` for Swagger API docs).

4. **Docker Compose Option:** `docker compose up --build` (see `docker-compose.yml`).

---

## How I checked it works

See [docs/VERIFICATION_LOG.md](docs/VERIFICATION_LOG.md) for the full test-by-test matrix and observed bugs fixed.

- **Backend Automated Tests (`pytest -v`):**
  ```powershell
  cd "c:\Users\G RUCHITHA\python pro\smart-invoice\backend"
  .\.venv\Scripts\python.exe -m pytest -v
  ```
  Verified **18 passed in 18.15s** covering clean digital extraction, scanned OCR fallback, missing Tesseract error surfacing, Gemini unavailable, invalid AI JSON, missing invoice number + correction + approval, arithmetic mismatch blocking approval, invalid dates/negative quantities, duplicate confirmation/dismissal, and identical invoice numbers across unrelated vendors.
- **Live MySQL 8 Verification:** Confirmed async SQLAlchemy connectivity (`check_db_connection() == True`), queried all 12 tables in `smart_invoice_db`, and stamped Alembic `0001_initial_schema (head)`.
- **Frontend Verification:** Verified `npm.cmd run typecheck` (`tsc --noEmit`), `npm.cmd run lint` (`next lint` — 0 warnings/errors), and `npm.cmd run build` (`next build` — compiled in 33.1s, 10/10 routes built cleanly).

---

## How I used AI tools

See [docs/AI_USAGE.md](docs/AI_USAGE.md) for full details. Antigravity AI assisted with scaffolding models, services, routes, frontend components, synthetic test PDF builders, and documentation; every SQLAlchemy column was manually audited against live `smart_invoice_db` `SHOW CREATE TABLE` output, and several integration bugs (`greenlet`, async URL scheme conversion, Alembic `%` password escaping, and PyMuPDF sparse-text OCR detection) were found and fixed through real execution.

---

## What I'd do next with more time

1. **Authentication & Segregation of Duties:** Add JWT/OIDC login so clerks can upload/correct fields while only separate `reviewer` accounts can submit final approvals.
2. **Real-Time Async Job Queue:** Offload large multi-page OCR + Gemini extractions to Celery/Redis or ARQ background workers with WebSocket/SSE progress updates.
3. **Bounding-Box Evidence Highlighting:** Store OCR word bounding coordinates (`pytesseract.image_to_data` / PyMuPDF word rects) to draw highlight boxes directly on the left-column PDF viewer when hovering a field.
4. **Live Deployment:** Deploy frontend on Vercel and backend + MySQL on Railway/Render/Cloud Run (note free-tier cold starts and ephemeral local disk require object storage like S3/GCS instead of local `uploads/`).

---

## Demo: <link to a 3–5 minute video>

*Placeholder for your recorded 3–5 minute walkthrough video demonstrating upload, extraction, duplicate warning resolution, field correction, human decision, and audit trail.*
