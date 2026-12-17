# AI Usage Disclosure — Smart Invoice Extraction & Verification System

## 1. AI Tools Used
- **Antigravity AI Coding Assistant (Google DeepMind):** Assisted with scaffolding project layout, SQLAlchemy 2.0 ORM definitions, FastAPI service/route boilerplate, Next.js App Router UI components, synthetic test PDF builders, and documentation structure.
- **Google Gemini API (`google-genai` SDK):** Used at runtime in `backend/app/services/ai_extraction_service.py` solely for extracting structured JSON fields from PDF/OCR text.

## 2. Human Modification & Engineering Review
- **Schema Alignment:** Inspected the live MySQL 8 `smart_invoice_db` DDL (`SHOW CREATE TABLE`) and manually aligned all 12 ORM models, `database/schema.sql`, and Alembic migration `0001_initial_schema` to match exact column names, `BIGINT UNSIGNED` keys, `DECIMAL(15,2)` columns, and `ENUM` definitions.
- **Alembic URL Escaping Fix:** Identified and fixed a `configparser` `%` interpolation crash in `backend/migrations/env.py` when `DATABASE_URL` contains URL-encoded special characters (e.g., `%40`), passing `sync_url` directly to `create_engine`.
- **SQLAlchemy Async Driver Normalization:** Added `async_database_url` and `sync_database_url` properties in `app/core/config.py` so `mysql+pymysql://` and `mysql+aiomysql://` both work cleanly without runtime crashes.
- **PyMuPDF Deprecation & Scanned PDF Detection Fix:** Replaced deprecated `import fitz` with `import pymupdf` and updated `extract_pdf_text()` to inspect embedded images alongside alphanumeric density so sparse digital PDFs are not misclassified as scanned images.

## 3. Independent Verification Performed
- Verified live MySQL 8 table compatibility across all 12 ORM models and stamped Alembic `0001_initial_schema (head)`.
- Ran `pytest -v` across 17 automated unit and integration tests covering clean digital invoices, OCR fallback, missing Tesseract error handling, Gemini unavailability, malformed AI JSON, arithmetic mismatches, missing invoice numbers, invalid dates/quantities, duplicate resolution, and distinct-vendor identical invoice numbers.
- Ran TypeScript typechecking (`tsc --noEmit`), ESLint (`next lint`), and Next.js production build (`next build`) on the frontend.

## 4. Known AI Limitations
- LLMs can misread noisy OCR text or hallucinate ungrounded fields if not strictly constrained; therefore, deterministic `Decimal` math validation, evidence-based `HIGH`/`MEDIUM`/`LOW` labeling, and mandatory human approval controls guard every workflow decision.
- Real live Gemini extraction accuracy depends on providing a valid `GOOGLE_API_KEY` and `GEMINI_MODEL` in `backend/.env` and reviewing supplier-specific invoice formats.
