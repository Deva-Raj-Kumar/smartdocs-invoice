# System Architecture — Smart Invoice Extraction & Verification System

## 1. High-Level Architecture

Smart Invoice separates presentation, API orchestration, document/AI processing, deterministic validation, and MySQL persistence into clean layers:

```text
[Next.js 15 App Router UI]  (Port 3000)
        │  REST + Multipart Upload (/api/v1/*)
        ▼
[FastAPI Async API Layer]   (Port 8000)
        │
        ▼
[InvoiceService Orchestrator]
  ├── File Validation (ext, MIME, %PDF-, <=10MB, <=20p, SHA-256)
  ├── PyMuPDF Text Extraction  ──(if sparse/image)──▶ Pillow + Tesseract OCR
  ├── GeminiInvoiceExtractor (google-genai structured JSON + Pydantic v2)
  ├── Deterministic Decimal Validation Engine (Rules A–G)
  ├── Conservative Duplicate Detection (Hash, Vendor+Inv#, Fuzzy Vendor)
  └── AuditService (immutable JSON before/after audit_logs)
        │
        ▼
[Async SQLAlchemy 2.0 + MySQL 8 (smart_invoice_db — 12 tables)]
```

---

## 2. End-to-End Request Flow (`POST /api/v1/invoices/upload`)

1. **Upload Security Gate:** `validate_pdf_upload()` validates `.pdf` extension, MIME type, `%PDF-` signature, non-empty size `<= 10 MB`, and readable PDF structure `<= 20` pages via PyMuPDF, then computes the SHA-256 digest.
2. **Safe Storage:** File is stored inside `backend/uploads/` using a random UUID filename resolved with `resolve_safe_upload_path()` to prevent path traversal.
3. **Text & OCR Extraction:** `extract_pdf_text()` reads page-by-page text. When selectable text is insufficient or raster-image pages lack digital text, `run_ocr_on_pdf()` renders pages at 220 DPI, preprocesses grayscale/contrast/sharpness via Pillow, and invokes Tesseract OCR. Failures raise explicit errors recorded on `extraction_runs`.
4. **Structured AI Extraction:** `GeminiInvoiceExtractor.extract_from_text()` sends extracted text to `client.aio.models.generate_content(...)` with `response_json_schema=AIExtractionPayload.model_json_schema()` and validates output via Pydantic v2.
5. **Normalization & Evidence Scoring:** Dates, currencies, vendor names, and `Decimal` amounts are normalized. Each extracted field is checked against source text pages to assign evidence-based confidence (`HIGH`, `MEDIUM`, `LOW`) alongside `source_page` and `source_text`.
6. **Deterministic Validation Engine:** Independent of the LLM, `validate_invoice_deterministic()` verifies required fields, date order, `Subtotal + Tax - Discount + Other Charges == Total`, line-item arithmetic, tax breakdown reconciliation, and vendor completeness.
7. **Conservative Duplicate Detection:** `detect_and_store_duplicates()` checks exact file hash (`100.00`), same vendor + normalized invoice number (`95.00`), similar vendor + same invoice number (`85.00+`), and near amount/date matches (`72.00`), skipping pairs from unrelated vendors and checking both `(A, B)` and `(B, A)` symmetrically before insertion.
8. **Workflow Status Assignment & Review:** Critical validation errors lock `review_status` at `pending`; warnings/duplicates/OCR set `under_review`; clean invoices move to `ready_for_review`. Human reviewers resolve duplicates, correct fields (`PATCH /fields`, preserving `extracted_value`), and record workflow decisions (`POST /review`).

---

## 3. Database Relationships (12 Tables)

- `users` 1:N `invoices`, `invoice_reviews`, `audit_logs`
- `vendors` 1:N `invoices` (`vendor_id` nullable; `invoice_number` is never globally unique)
- `invoices` 1:N `invoice_documents`, `invoice_line_items`, `invoice_taxes`, `extraction_runs`, `validation_results`, `invoice_reviews`, `audit_logs`
- `extraction_runs` 1:N `extracted_fields`
- `duplicate_matches` links `invoice_id` ↔ `matched_invoice_id` with `CHECK (invoice_id <> matched_invoice_id)` and `UNIQUE (invoice_id, matched_invoice_id, match_type)`.
