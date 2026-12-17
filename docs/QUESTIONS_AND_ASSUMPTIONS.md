# Questions, Answers, and Implementation Assumptions

This document separates requirements/answers explicitly stated in the SmartDocs hiring challenge brief from unanswered operational questions and assumptions made during prototype construction.

---

## 1. Requirements Answered by the SmartDocs Challenge Specification

| Topic | Answer Provided in SmartDocs Specification |
| --- | --- |
| **Core Purpose** | Extract, validate, detect duplicates, and support human verification of supplier PDFs—**never** auto-authorize payments. |
| **Database & Schema** | MySQL 8 (`smart_invoice_db`), 12 tables, `BIGINT UNSIGNED` keys, `DECIMAL` financial fields (never `FLOAT`), no global unique constraint on `invoice_number`. |
| **Supported Input Format** | PDF upload (`.pdf`, MIME `application/pdf`, `%PDF-` signature, max 10 MB, max 20 pages). |
| **Extraction Pipeline** | PyMuPDF primary text extraction → Tesseract OCR fallback on scanned PDFs → Google Gemini structured JSON validated via Pydantic v2. |
| **Confidence Semantics** | Uncalibrated AI probabilities must not be presented as probabilities; use evidence-based `HIGH`, `MEDIUM`, and `LOW` labels. |
| **Duplicate Philosophy** | Conservative matching combining SHA-256 hash, vendor identity, and normalized invoice number; clerks confirm or dismiss warnings. |

---

## 2. Unanswered Questions I Would Ask the Hiring / Accounts Team

1. **Data Privacy & PII/Financial Governance:**
   - Are supplier invoices permitted to be sent to an external cloud LLM API (Google Gemini), or does municipal policy require a VPC-hosted / on-premise model or PII/bank-account redaction before inference?
2. **Supported Formats Beyond PDF:**
   - Do suppliers also submit standalone images (`.png`, `.jpg`, `.tiff`), multi-invoice batch PDFs (multiple invoices concatenated in one PDF), or e-invoice XML/UBL?
3. **Currency & Tax Jurisdiction Rules:**
   - Should the system support multi-currency FX conversion against a base municipal currency (`INR`), and are GST/CGST/SGST/IGST state-code tax rules required?
4. **Duplicate Scope & Amendments:**
   - How should credit notes, revised invoices (`INV-001-REV1`), or recurring monthly retainers with identical amounts be distinguished from true accidental duplicates?
5. **Vendor Master Authority:**
   - Should unknown vendors be strictly blocked until approved in an external ERP/supplier registry, or can senior accounts reviewers onboard new vendors directly after verification?
6. **Authentication & Role-Based Access Control (RBAC):**
   - What authentication provider (SSO / OIDC / municipal Active Directory) governs `clerk`, `reviewer`, and `admin` permissions, and can the uploader of an invoice also approve their own upload (segregation of duties)?
7. **Document Retention & Audit Compliance:**
   - How many years must raw PDF documents, `extraction_runs` raw JSON, and `audit_logs` be retained, and are audit logs required to be exported to immutable WORM storage?

---

## 3. Assumptions Made in This Prototype

1. **Privacy Assumption for External AI:** In this prototype, extracted invoice text is sent to the Google Gemini API (`GOOGLE_API_KEY` in `backend/.env`) strictly when configured by the operator. No API keys are exposed to the browser or committed to Git.
2. **Authentication Scope:** Complete login/JWT RBAC flows were outside the 4–6 hour core extraction/verification priority; instead, `users` includes PBKDF2-SHA256 hashed seed accounts (`clerk@smartdocs.local`, `reviewer@smartdocs.local`) to preserve foreign-key integrity in `invoice_reviews` and `audit_logs`. Production deployment should enforce SSO/JWT and segregation-of-duties checks.
3. **Currency Default & Rounding Tolerance:** `invoices.currency` defaults to `INR` (`CHAR(3)`) when missing, and arithmetic reconciliation uses `Decimal` with a configurable `ROUNDING_TOLERANCE` of `0.05`.
4. **Conservative Vendor Matching:** Unknown vendors remain unlinked (`vendor_id = NULL`, triggering `VENDOR_UNKNOWN`) until a human reviewer approves the invoice, at which point the vendor profile is registered cleanly in `vendors`.
5. **Tesseract OCR Availability:** On Windows hosts without `tesseract.exe` installed on `PATH`, scanned PDFs fail explicitly with an `OCRProcessingError` stored in `extraction_runs.error_message` (never silently ignored), while unit tests verify the OCR path with synthetic scanned PDFs.
