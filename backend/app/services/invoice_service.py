"""Core business logic orchestrating upload, extraction, validation, duplicates, and review."""

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.security import hash_password, resolve_safe_upload_path
from app.models.audit_log import AuditLog
from app.models.duplicate_match import DuplicateMatch
from app.models.extracted_field import ExtractedField
from app.models.extraction_run import ExtractionRun
from app.models.invoice import Invoice
from app.models.invoice_document import InvoiceDocument
from app.models.invoice_line_item import InvoiceLineItem
from app.models.invoice_review import InvoiceReview
from app.models.invoice_tax import InvoiceTax
from app.models.user import User
from app.models.validation_result import ValidationResult
from app.models.vendor import Vendor
from app.schemas.extraction import (
    ExtractedFieldResponse,
    ExtractionRunResponse,
    score_to_confidence_label,
)
from app.schemas.invoice import (
    DuplicateMatchResponse,
    InvoiceDetailResponse,
    InvoiceDocumentResponse,
    InvoiceLineItemResponse,
    InvoiceReviewEntryResponse,
    InvoiceSummaryResponse,
    InvoiceTaxResponse,
    PatchInvoiceFieldsRequest,
    ValidationResultResponse,
)
from app.schemas.review import (
    AuditLogResponse,
    DashboardStatsResponse,
    DuplicateResolutionRequest,
    DuplicateResolutionResponse,
    ReviewDecisionRequest,
    ReviewDecisionResponse,
    StatusCountItem,
)
from app.schemas.vendor import VendorResponse
from app.services.ai_extraction_service import (
    AIExtractionError,
    AIExtractionResult,
    GeminiInvoiceExtractor,
)
from app.services.audit_service import record_audit_log
from app.services.duplicate_detection_service import detect_and_store_duplicates
from app.services.invoice_validation_service import (
    build_evidence_fields,
    validate_invoice_deterministic,
)
from app.services.ocr_service import OCRProcessingError, run_ocr_on_pdf
from app.services.pdf_service import PDFProcessingError, PageText, extract_pdf_text
from app.utils.file_validation import FileValidationError, validate_pdf_upload
from app.utils.normalization import (
    normalize_currency,
    normalize_vendor_name,
    parse_date_value,
    parse_decimal,
)


async def ensure_default_users(db: AsyncSession) -> Tuple[User, User]:
    """Ensure default clerk and reviewer users exist for audit & FK integrity."""
    clerk = (
        await db.execute(select(User).where(User.email == "clerk@smartdocs.local"))
    ).scalar_one_or_none()
    if clerk is None:
        clerk = User(
            full_name="Accounts Clerk",
            email="clerk@smartdocs.local",
            password_hash=hash_password("SmartDocsClerk!2026"),
            role="clerk",
            is_active=True,
        )
        db.add(clerk)

    reviewer = (
        await db.execute(select(User).where(User.email == "reviewer@smartdocs.local"))
    ).scalar_one_or_none()
    if reviewer is None:
        reviewer = User(
            full_name="Senior Accounts Reviewer",
            email="reviewer@smartdocs.local",
            password_hash=hash_password("SmartDocsReviewer!2026"),
            role="reviewer",
            is_active=True,
        )
        db.add(reviewer)

    await db.flush()
    return clerk, reviewer


async def _find_matching_vendor(
    db: AsyncSession,
    vendor_name: Optional[str],
    tax_reg_num: Optional[str],
) -> Optional[Vendor]:
    """Match an extracted supplier against existing active vendors conservatively."""
    if tax_reg_num and tax_reg_num.strip():
        by_tax = (
            await db.execute(
                select(Vendor).where(
                    Vendor.tax_registration_number == tax_reg_num.strip(),
                    Vendor.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()
        if by_tax is not None:
            return by_tax

    norm_name = normalize_vendor_name(vendor_name)
    if norm_name:
        by_name = (
            await db.execute(
                select(Vendor).where(
                    Vendor.normalized_name == norm_name,
                    Vendor.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()
        if by_name is not None:
            return by_name

    return None


def _compute_review_status(
    findings: Sequence[ValidationResult],
    duplicates: Sequence[DuplicateMatch],
    *,
    extraction_status: str,
    current_review_status: str = "pending",
) -> str:
    """Apply conservative workflow transition rules for human review readiness."""
    if extraction_status != "completed":
        return "pending"

    if current_review_status in {"approved", "rejected", "on_hold"}:
        return current_review_status

    has_critical_or_failed = any(
        r.validation_status == "failed" and r.severity in {"critical", "error"}
        for r in findings
    )
    if has_critical_or_failed:
        # Critical validation errors prevent an invoice from being marked ready_for_review.
        return "pending"

    has_pending_duplicates = any(d.review_status == "pending" for d in duplicates)
    has_confirmed_duplicate = any(d.review_status == "confirmed_duplicate" for d in duplicates)
    has_needs_review = any(r.validation_status in {"needs_review", "failed"} for r in findings)

    if has_pending_duplicates or has_confirmed_duplicate or has_needs_review:
        return "under_review"

    return "ready_for_review"


async def process_invoice_upload(
    db: AsyncSession,
    *,
    filename: Optional[str],
    content_type: Optional[str],
    file_bytes: bytes,
    extractor: Optional[GeminiInvoiceExtractor] = None,
    ip_address: Optional[str] = None,
    user_id: Optional[int] = None,
) -> InvoiceDetailResponse:
    """Execute the full 12-step PDF upload, OCR fallback, AI extraction, validation, and duplicate check."""
    settings = get_settings()
    clerk, _ = await ensure_default_users(db)
    actor_id = user_id or clerk.id

    try:
        pdf_info = validate_pdf_upload(
            filename=filename,
            content_type=content_type,
            data=file_bytes,
            max_size_bytes=settings.max_upload_size_bytes,
            max_pages=settings.max_pdf_pages,
        )
    except FileValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    upload_dir = settings.resolved_upload_dir
    upload_dir.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{uuid4().hex}.pdf"
    safe_path = resolve_safe_upload_path(upload_dir, stored_filename)
    safe_path.write_bytes(file_bytes)

    invoice = Invoice(
        currency="INR",
        other_charges=Decimal("0.00"),
        extraction_status="processing",
        review_status="pending",
        created_by=actor_id,
    )
    db.add(invoice)
    await db.flush()

    document = InvoiceDocument(
        invoice_id=invoice.id,
        original_filename=pdf_info.original_filename,
        stored_filename=stored_filename,
        file_path=str(safe_path),
        mime_type=pdf_info.mime_type,
        file_size=pdf_info.file_size,
        sha256_hash=pdf_info.sha256_hash,
        page_count=pdf_info.page_count,
        document_status="processing",
        uploaded_by=actor_id,
    )
    db.add(document)
    await db.flush()

    await record_audit_log(
        db,
        action="INVOICE_UPLOADED",
        entity_type="invoice",
        entity_id=invoice.id,
        invoice_id=invoice.id,
        user_id=actor_id,
        new_values={
            "original_filename": pdf_info.original_filename,
            "sha256_hash": pdf_info.sha256_hash,
            "page_count": pdf_info.page_count,
            "file_size": pdf_info.file_size,
        },
        ip_address=ip_address,
    )

    started_ms = time.perf_counter()
    extraction_method = "pdf_text"
    pages: List[PageText] = []
    combined_text = ""

    run = ExtractionRun(
        invoice_id=invoice.id,
        document_id=document.id,
        provider="gemini",
        model_name=settings.gemini_model,
        extraction_method=extraction_method,
        processing_status="started",
    )
    db.add(run)
    await db.flush()

    try:
        pdf_outcome = extract_pdf_text(safe_path)
        pages = pdf_outcome.pages
        combined_text = pdf_outcome.combined_text

        if pdf_outcome.needs_ocr:
            ocr_outcome = run_ocr_on_pdf(safe_path)
            if pdf_outcome.total_alnum_chars > 0 and ocr_outcome.total_alnum_chars > 0:
                extraction_method = "hybrid"
                combined_text = f"{pdf_outcome.combined_text}\n\n{ocr_outcome.combined_text}".strip()
                pages = ocr_outcome.pages if ocr_outcome.total_alnum_chars >= pdf_outcome.total_alnum_chars else pdf_outcome.pages
            else:
                extraction_method = "ocr"
                combined_text = ocr_outcome.combined_text
                pages = ocr_outcome.pages

        run.extraction_method = extraction_method

        if not combined_text.strip():
            raise OCRProcessingError(
                "Neither PyMuPDF nor Tesseract OCR could extract readable text from this PDF."
            )

        ai_client = extractor or GeminiInvoiceExtractor()
        ai_result: AIExtractionResult = await ai_client.extract_from_text(
            document_text=combined_text,
            extraction_method=extraction_method,
        )

    except (PDFProcessingError, OCRProcessingError, AIExtractionError) as exc:
        elapsed_ms = int((time.perf_counter() - started_ms) * 1000)
        run.processing_status = "failed"
        run.error_message = str(exc)
        run.processing_time_ms = elapsed_ms
        run.completed_at = datetime.now(timezone.utc)
        invoice.extraction_status = "failed"
        invoice.review_status = "pending"
        document.document_status = "failed"

        # Still check file-hash duplicates even when extraction fails
        await detect_and_store_duplicates(db, invoice, pdf_info.sha256_hash)

        await record_audit_log(
            db,
            action="EXTRACTION_FAILED",
            entity_type="extraction_run",
            entity_id=run.id,
            invoice_id=invoice.id,
            user_id=actor_id,
            new_values={"error": str(exc), "extraction_method": extraction_method},
            ip_address=ip_address,
        )
        await db.commit()
        return await get_invoice_detail(db, invoice.id)

    # AI Extraction succeeded — validate & normalize into structured DB tables
    payload = ai_result.payload
    elapsed_ms = int((time.perf_counter() - started_ms) * 1000)
    run.provider = ai_result.provider
    run.model_name = ai_result.model_name
    run.raw_ai_response = ai_result.raw_json
    run.processing_status = "completed"
    run.processing_time_ms = elapsed_ms
    run.completed_at = datetime.now(timezone.utc)
    document.document_status = "processed"

    vendor_name = payload.vendor.name.strip() if payload.vendor.name else None
    matched_vendor = await _find_matching_vendor(
        db,
        vendor_name=vendor_name,
        tax_reg_num=payload.vendor.tax_registration_number,
    )

    parsed_inv_date, _ = parse_date_value(payload.invoice.invoice_date)
    parsed_due_date, _ = parse_date_value(payload.invoice.due_date)
    norm_currency = normalize_currency(payload.invoice.currency, default="INR")

    invoice.vendor_id = matched_vendor.id if matched_vendor else None
    invoice.extracted_vendor_name = vendor_name
    invoice.invoice_number = (
        payload.invoice.invoice_number.strip() if payload.invoice.invoice_number else None
    )
    invoice.invoice_date = parsed_inv_date
    invoice.due_date = parsed_due_date
    invoice.currency = norm_currency
    invoice.subtotal = parse_decimal(payload.invoice.subtotal)
    invoice.tax_amount = parse_decimal(payload.invoice.tax_amount)
    invoice.discount_amount = parse_decimal(payload.invoice.discount_amount)
    invoice.other_charges = parse_decimal(payload.invoice.other_charges, default=Decimal("0.00"))
    invoice.total_amount = parse_decimal(payload.invoice.total_amount)
    invoice.extraction_status = "completed"

    line_models: List[InvoiceLineItem] = []
    for idx, item in enumerate(payload.line_items, start=1):
        qty = parse_decimal(item.quantity, places="0.0001", default=Decimal("1.0000")) or Decimal("1.0000")
        unit_p = parse_decimal(item.unit_price)
        line_total = parse_decimal(item.line_total, default=Decimal("0.00")) or Decimal("0.00")
        line_model = InvoiceLineItem(
            invoice_id=invoice.id,
            line_number=idx,
            item_description=(item.description or f"Line Item {idx}").strip(),
            quantity=qty,
            unit_price=unit_p,
            tax_rate=parse_decimal(item.tax_rate, places="0.0001"),
            tax_amount=parse_decimal(item.tax_amount),
            discount_amount=parse_decimal(item.discount_amount),
            line_total=line_total,
        )
        db.add(line_model)
        line_models.append(line_model)

    tax_models: List[InvoiceTax] = []
    for t in payload.taxes:
        tax_amt = parse_decimal(t.tax_amount, default=Decimal("0.00")) or Decimal("0.00")
        tax_model = InvoiceTax(
            invoice_id=invoice.id,
            tax_name=(t.tax_name or "Tax").strip(),
            tax_rate=parse_decimal(t.tax_rate, places="0.0001"),
            taxable_amount=parse_decimal(t.taxable_amount),
            tax_amount=tax_amt,
        )
        db.add(tax_model)
        tax_models.append(tax_model)

    await db.flush()

    findings = validate_invoice_deterministic(
        invoice,
        line_models,
        tax_models,
        matched_vendor,
        rounding_tolerance=settings.rounding_tolerance,
        raw_invoice_date_str=payload.invoice.invoice_date,
        raw_due_date_str=payload.invoice.due_date,
        extraction_method=extraction_method,
        uncertain_fields=payload.extraction_metadata.uncertain_fields,
    )

    val_models: List[ValidationResult] = []
    for f in findings:
        vm = ValidationResult(
            invoice_id=invoice.id,
            rule_code=f.rule_code,
            rule_name=f.rule_name,
            severity=f.severity,
            validation_status=f.validation_status,
            message=f.message,
            expected_value=f.expected_value,
            actual_value=f.actual_value,
        )
        db.add(vm)
        val_models.append(vm)

    field_specs = [
        ("vendor_name", vendor_name, normalize_vendor_name(vendor_name) or None),
        ("invoice_number", invoice.invoice_number, invoice.invoice_number),
        ("invoice_date", payload.invoice.invoice_date, parsed_inv_date.isoformat() if parsed_inv_date else None),
        ("due_date", payload.invoice.due_date, parsed_due_date.isoformat() if parsed_due_date else None),
        ("currency", payload.invoice.currency, norm_currency),
        ("subtotal", str(payload.invoice.subtotal) if payload.invoice.subtotal is not None else None, str(invoice.subtotal) if invoice.subtotal is not None else None),
        ("tax_amount", str(payload.invoice.tax_amount) if payload.invoice.tax_amount is not None else None, str(invoice.tax_amount) if invoice.tax_amount is not None else None),
        ("discount_amount", str(payload.invoice.discount_amount) if payload.invoice.discount_amount is not None else None, str(invoice.discount_amount) if invoice.discount_amount is not None else None),
        ("other_charges", str(payload.invoice.other_charges) if payload.invoice.other_charges is not None else None, str(invoice.other_charges) if invoice.other_charges is not None else None),
        ("total_amount", str(payload.invoice.total_amount) if payload.invoice.total_amount is not None else None, str(invoice.total_amount) if invoice.total_amount is not None else None),
    ]
    evidence_items = build_evidence_fields(
        field_specs,
        pages,
        findings,
        extraction_method=extraction_method,
        uncertain_fields=payload.extraction_metadata.uncertain_fields,
    )
    for ev in evidence_items:
        db.add(
            ExtractedField(
                extraction_run_id=run.id,
                field_name=ev.field_name,
                extracted_value=ev.extracted_value,
                normalized_value=ev.normalized_value,
                confidence_score=ev.confidence_score,
                source_page=ev.source_page,
                source_text=ev.source_text,
                verification_status=ev.verification_status,
            )
        )

    duplicates = await detect_and_store_duplicates(db, invoice, pdf_info.sha256_hash)
    invoice.review_status = _compute_review_status(
        val_models,
        duplicates,
        extraction_status=invoice.extraction_status,
        current_review_status=invoice.review_status,
    )

    await record_audit_log(
        db,
        action="EXTRACTION_COMPLETED",
        entity_type="invoice",
        entity_id=invoice.id,
        invoice_id=invoice.id,
        user_id=actor_id,
        new_values={
            "invoice_number": invoice.invoice_number,
            "total_amount": str(invoice.total_amount) if invoice.total_amount is not None else None,
            "extraction_method": extraction_method,
            "review_status": invoice.review_status,
            "duplicate_matches": len(duplicates),
        },
        ip_address=ip_address,
    )

    await db.commit()
    return await get_invoice_detail(db, invoice.id)


async def _fetch_duplicates_for_invoice(
    db: AsyncSession, invoice_id: int
) -> List[DuplicateMatchResponse]:
    """Fetch duplicate matches involving invoice_id in either column."""
    stmt = (
        select(DuplicateMatch)
        .where(
            or_(
                DuplicateMatch.invoice_id == invoice_id,
                DuplicateMatch.matched_invoice_id == invoice_id,
            )
        )
        .order_by(desc(DuplicateMatch.created_at))
    )
    rows = (await db.execute(stmt)).scalars().all()
    results: List[DuplicateMatchResponse] = []

    for row in rows:
        other_id = row.matched_invoice_id if row.invoice_id == invoice_id else row.invoice_id
        other_inv = await db.get(Invoice, other_id)
        other_vendor = (
            await db.get(Vendor, other_inv.vendor_id)
            if other_inv and other_inv.vendor_id
            else None
        )
        results.append(
            DuplicateMatchResponse(
                id=row.id,
                invoice_id=row.invoice_id,
                matched_invoice_id=other_id,
                matched_invoice_number=other_inv.invoice_number if other_inv else None,
                matched_vendor_name=(
                    other_vendor.vendor_name
                    if other_vendor
                    else (other_inv.extracted_vendor_name if other_inv else None)
                ),
                matched_total_amount=other_inv.total_amount if other_inv else None,
                matched_invoice_date=other_inv.invoice_date if other_inv else None,
                match_type=row.match_type,
                similarity_score=row.similarity_score,
                review_status=row.review_status,
                reviewed_by=row.reviewed_by,
                reviewed_at=row.reviewed_at,
                created_at=row.created_at,
            )
        )
    return results


async def _build_summary(db: AsyncSession, invoice: Invoice) -> InvoiceSummaryResponse:
    vendor = await db.get(Vendor, invoice.vendor_id) if invoice.vendor_id else None
    val_rows = (
        await db.execute(
            select(ValidationResult).where(ValidationResult.invoice_id == invoice.id)
        )
    ).scalars().all()
    dup_rows = (
        await db.execute(
            select(DuplicateMatch).where(
                or_(
                    DuplicateMatch.invoice_id == invoice.id,
                    DuplicateMatch.matched_invoice_id == invoice.id,
                )
            )
        )
    ).scalars().all()

    warning_count = sum(
        1 for v in val_rows if v.validation_status in {"needs_review", "failed"}
    )
    critical_error_count = sum(
        1
        for v in val_rows
        if v.validation_status == "failed" and v.severity in {"critical", "error"}
    )
    has_pending_dup = any(d.review_status == "pending" for d in dup_rows)

    return InvoiceSummaryResponse(
        id=invoice.id,
        vendor_id=invoice.vendor_id,
        vendor_name=vendor.vendor_name if vendor else invoice.extracted_vendor_name,
        extracted_vendor_name=invoice.extracted_vendor_name,
        invoice_number=invoice.invoice_number,
        invoice_date=invoice.invoice_date,
        due_date=invoice.due_date,
        currency=invoice.currency,
        subtotal=invoice.subtotal,
        tax_amount=invoice.tax_amount,
        discount_amount=invoice.discount_amount,
        other_charges=invoice.other_charges,
        total_amount=invoice.total_amount,
        extraction_status=invoice.extraction_status,
        review_status=invoice.review_status,
        warning_count=warning_count,
        critical_error_count=critical_error_count,
        duplicate_count=len(dup_rows),
        has_pending_duplicates=has_pending_dup,
        created_at=invoice.created_at,
        updated_at=invoice.updated_at,
    )


async def list_invoices(
    db: AsyncSession,
    *,
    limit: int = 20,
    offset: int = 0,
    review_status: Optional[str] = None,
    extraction_status: Optional[str] = None,
    search: Optional[str] = None,
) -> Tuple[int, List[InvoiceSummaryResponse]]:
    """Return paginated invoices ordered newest first with optional status/text filters."""
    filters = []
    if review_status:
        filters.append(Invoice.review_status == review_status)
    if extraction_status:
        filters.append(Invoice.extraction_status == extraction_status)
    if search and search.strip():
        pat = f"%{search.strip()}%"
        filters.append(
            or_(
                Invoice.invoice_number.ilike(pat),
                Invoice.extracted_vendor_name.ilike(pat),
            )
        )

    count_stmt = select(func.count(Invoice.id))
    data_stmt = select(Invoice)
    for f in filters:
        count_stmt = count_stmt.where(f)
        data_stmt = data_stmt.where(f)

    total = int((await db.execute(count_stmt)).scalar_one())
    rows = (
        await db.execute(
            data_stmt.order_by(desc(Invoice.created_at), desc(Invoice.id))
            .offset(offset)
            .limit(limit)
        )
    ).scalars().all()

    items = [await _build_summary(db, inv) for inv in rows]
    return total, items


async def get_invoice_detail(db: AsyncSession, invoice_id: int) -> InvoiceDetailResponse:
    """Return complete invoice details including documents, fields, validations, duplicates, and reviews."""
    stmt = (
        select(Invoice)
        .options(
            selectinload(Invoice.vendor),
            selectinload(Invoice.documents),
            selectinload(Invoice.line_items),
            selectinload(Invoice.taxes),
            selectinload(Invoice.validation_results),
            selectinload(Invoice.extraction_runs).selectinload(ExtractionRun.fields),
            selectinload(Invoice.reviews).selectinload(InvoiceReview.reviewer),
        )
        .where(Invoice.id == invoice_id)
    )
    invoice = (await db.execute(stmt)).scalar_one_or_none()
    if invoice is None:
        raise HTTPException(status_code=404, detail=f"Invoice {invoice_id} not found.")

    summary = await _build_summary(db, invoice)
    duplicates = await _fetch_duplicates_for_invoice(db, invoice_id)

    sorted_runs = sorted(invoice.extraction_runs, key=lambda r: r.id, reverse=True)
    latest_run = sorted_runs[0] if sorted_runs else None

    extracted_field_responses: List[ExtractedFieldResponse] = []
    latest_run_resp: Optional[ExtractionRunResponse] = None
    if latest_run is not None:
        for fld in latest_run.fields:
            extracted_field_responses.append(
                ExtractedFieldResponse(
                    id=fld.id,
                    field_name=fld.field_name,
                    extracted_value=fld.extracted_value,
                    normalized_value=fld.normalized_value,
                    confidence_score=fld.confidence_score,
                    confidence_label=score_to_confidence_label(fld.confidence_score),
                    source_page=fld.source_page,
                    source_text=fld.source_text,
                    verification_status=fld.verification_status,
                    corrected_value=fld.corrected_value,
                    verified_by=fld.verified_by,
                    verified_at=fld.verified_at,
                )
            )
        latest_run_resp = ExtractionRunResponse(
            id=latest_run.id,
            invoice_id=latest_run.invoice_id,
            document_id=latest_run.document_id,
            provider=latest_run.provider,
            model_name=latest_run.model_name,
            extraction_method=latest_run.extraction_method,
            processing_status=latest_run.processing_status,
            error_message=latest_run.error_message,
            processing_time_ms=latest_run.processing_time_ms,
            started_at=latest_run.started_at,
            completed_at=latest_run.completed_at,
            raw_ai_response=latest_run.raw_ai_response,
            fields=extracted_field_responses,
        )

    vendor_resp = (
        VendorResponse(
            id=invoice.vendor.id,
            vendor_name=invoice.vendor.vendor_name,
            normalized_name=invoice.vendor.normalized_name,
            email=invoice.vendor.email,
            phone=invoice.vendor.phone,
            address=invoice.vendor.address,
            tax_registration_number=invoice.vendor.tax_registration_number,
            bank_account_last4=invoice.vendor.bank_account_last4,
            is_active=invoice.vendor.is_active,
            created_at=invoice.vendor.created_at,
        )
        if invoice.vendor
        else None
    )

    review_entries = [
        InvoiceReviewEntryResponse(
            id=rev.id,
            invoice_id=rev.invoice_id,
            reviewer_id=rev.reviewer_id,
            reviewer_name=rev.reviewer.full_name if rev.reviewer else None,
            decision=rev.decision,
            comments=rev.comments,
            reviewed_at=rev.reviewed_at,
        )
        for rev in sorted(invoice.reviews, key=lambda r: r.id, reverse=True)
    ]

    return InvoiceDetailResponse(
        **summary.model_dump(),
        vendor=vendor_resp,
        documents=[InvoiceDocumentResponse.model_validate(d) for d in invoice.documents],
        line_items=[InvoiceLineItemResponse.model_validate(li) for li in invoice.line_items],
        taxes=[InvoiceTaxResponse.model_validate(tx) for tx in invoice.taxes],
        extracted_fields=extracted_field_responses,
        latest_extraction_run=latest_run_resp,
        validation_results=[
            ValidationResultResponse.model_validate(vr) for vr in invoice.validation_results
        ],
        duplicate_matches=duplicates,
        reviews=review_entries,
    )


async def get_invoice_document_path(db: AsyncSession, invoice_id: int) -> Tuple[Path, InvoiceDocument]:
    """Safely locate the uploaded PDF path for document viewing/downloading."""
    settings = get_settings()
    doc = (
        await db.execute(
            select(InvoiceDocument)
            .where(InvoiceDocument.invoice_id == invoice_id)
            .order_by(desc(InvoiceDocument.id))
            .limit(1)
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=404, detail="Invoice document not found.")

    safe_path = resolve_safe_upload_path(settings.resolved_upload_dir, doc.stored_filename)
    if not safe_path.exists():
        raise HTTPException(status_code=404, detail="Stored PDF document is unavailable.")
    return safe_path, doc


async def patch_invoice_fields(
    db: AsyncSession,
    invoice_id: int,
    payload: PatchInvoiceFieldsRequest,
    *,
    ip_address: Optional[str] = None,
) -> InvoiceDetailResponse:
    """Apply clerk corrections/verifications while preserving original AI values and revalidating."""
    settings = get_settings()
    clerk, _ = await ensure_default_users(db)
    actor_id = payload.user_id or clerk.id

    stmt = (
        select(Invoice)
        .options(
            selectinload(Invoice.vendor),
            selectinload(Invoice.documents),
            selectinload(Invoice.line_items),
            selectinload(Invoice.taxes),
            selectinload(Invoice.extraction_runs).selectinload(ExtractionRun.fields),
            selectinload(Invoice.validation_results),
        )
        .where(Invoice.id == invoice_id)
    )
    invoice = (await db.execute(stmt)).scalar_one_or_none()
    if invoice is None:
        raise HTTPException(status_code=404, detail=f"Invoice {invoice_id} not found.")

    sorted_runs = sorted(invoice.extraction_runs, key=lambda r: r.id, reverse=True)
    latest_run = sorted_runs[0] if sorted_runs else None
    field_map: Dict[str, ExtractedField] = (
        {f.field_name: f for f in latest_run.fields} if latest_run else {}
    )

    old_snapshot: Dict[str, Any] = {}
    new_snapshot: Dict[str, Any] = {}
    now = datetime.now(timezone.utc)

    for item in payload.corrections:
        fname = item.field_name.strip()
        corrected = item.corrected_value.strip() if item.corrected_value is not None else None
        existing_field = field_map.get(fname)

        if existing_field is not None:
            old_snapshot[fname] = existing_field.corrected_value or existing_field.extracted_value
            if corrected is not None and corrected != existing_field.extracted_value:
                existing_field.corrected_value = corrected
                existing_field.normalized_value = corrected
                existing_field.verification_status = "corrected"
                existing_field.confidence_score = Decimal("100.00")
            elif item.verify:
                existing_field.verification_status = "verified"
            existing_field.verified_by = actor_id
            existing_field.verified_at = now
            new_snapshot[fname] = existing_field.corrected_value or existing_field.extracted_value
        elif latest_run is not None:
            created = ExtractedField(
                extraction_run_id=latest_run.id,
                field_name=fname,
                extracted_value=None,
                normalized_value=corrected,
                corrected_value=corrected,
                confidence_score=Decimal("100.00"),
                verification_status="corrected" if corrected else "verified",
                verified_by=actor_id,
                verified_at=now,
            )
            db.add(created)
            new_snapshot[fname] = corrected

        # Mirror header corrections onto the Invoice record
        if fname == "vendor_name" and corrected is not None:
            invoice.extracted_vendor_name = corrected or None
            matched_v = await _find_matching_vendor(db, corrected, None)
            invoice.vendor_id = matched_v.id if matched_v else None
        elif fname == "invoice_number":
            invoice.invoice_number = corrected or None
        elif fname == "invoice_date":
            parsed_d, err = parse_date_value(corrected)
            if err:
                raise HTTPException(status_code=422, detail=err)
            invoice.invoice_date = parsed_d
        elif fname == "due_date":
            parsed_d, err = parse_date_value(corrected)
            if err:
                raise HTTPException(status_code=422, detail=err)
            invoice.due_date = parsed_d
        elif fname == "currency" and corrected:
            invoice.currency = normalize_currency(corrected, default=invoice.currency)
        elif fname == "subtotal":
            invoice.subtotal = parse_decimal(corrected)
        elif fname == "tax_amount":
            invoice.tax_amount = parse_decimal(corrected)
        elif fname == "discount_amount":
            invoice.discount_amount = parse_decimal(corrected)
        elif fname == "other_charges":
            invoice.other_charges = parse_decimal(corrected, default=Decimal("0.00"))
        elif fname == "total_amount":
            invoice.total_amount = parse_decimal(corrected)

    # Clear and recompute deterministic validations after correction
    for old_val in list(invoice.validation_results):
        await db.delete(old_val)
    await db.flush()

    matched_vendor = await db.get(Vendor, invoice.vendor_id) if invoice.vendor_id else None
    extraction_method = latest_run.extraction_method if latest_run else "pdf_text"
    findings = validate_invoice_deterministic(
        invoice,
        invoice.line_items,
        invoice.taxes,
        matched_vendor,
        rounding_tolerance=settings.rounding_tolerance,
        extraction_method=extraction_method,
    )
    new_vals: List[ValidationResult] = []
    for f in findings:
        vm = ValidationResult(
            invoice_id=invoice.id,
            rule_code=f.rule_code,
            rule_name=f.rule_name,
            severity=f.severity,
            validation_status=f.validation_status,
            message=f.message,
            expected_value=f.expected_value,
            actual_value=f.actual_value,
        )
        db.add(vm)
        new_vals.append(vm)

    if invoice.documents:
        latest_doc = sorted(invoice.documents, key=lambda d: d.id, reverse=True)[0]
        await detect_and_store_duplicates(db, invoice, latest_doc.sha256_hash)

    dup_rows = (
        await db.execute(
            select(DuplicateMatch).where(
                or_(
                    DuplicateMatch.invoice_id == invoice.id,
                    DuplicateMatch.matched_invoice_id == invoice.id,
                )
            )
        )
    ).scalars().all()

    if invoice.extraction_status == "completed":
        invoice.review_status = _compute_review_status(
            new_vals,
            dup_rows,
            extraction_status=invoice.extraction_status,
            current_review_status="pending"
            if invoice.review_status in {"pending", "under_review", "ready_for_review"}
            else invoice.review_status,
        )

    await record_audit_log(
        db,
        action="FIELDS_CORRECTED_OR_VERIFIED",
        entity_type="invoice",
        entity_id=invoice.id,
        invoice_id=invoice.id,
        user_id=actor_id,
        old_values=old_snapshot,
        new_values=new_snapshot,
        ip_address=ip_address,
    )

    await db.commit()
    return await get_invoice_detail(db, invoice.id)


async def resolve_duplicate(
    db: AsyncSession,
    duplicate_id: int,
    payload: DuplicateResolutionRequest,
    *,
    ip_address: Optional[str] = None,
) -> DuplicateResolutionResponse:
    """Confirm or dismiss a duplicate candidate warning and update invoice status."""
    _, reviewer = await ensure_default_users(db)
    actor_id = payload.reviewer_id or reviewer.id

    match = await db.get(DuplicateMatch, duplicate_id)
    if match is None:
        raise HTTPException(status_code=404, detail=f"Duplicate match {duplicate_id} not found.")

    old_status = match.review_status
    match.review_status = payload.resolution
    match.reviewed_by = actor_id
    match.reviewed_at = datetime.now(timezone.utc)

    invoice = await db.get(Invoice, match.invoice_id)
    if invoice is None:
        raise HTTPException(status_code=404, detail="Linked invoice not found.")

    val_rows = (
        await db.execute(
            select(ValidationResult).where(ValidationResult.invoice_id == invoice.id)
        )
    ).scalars().all()
    dup_rows = (
        await db.execute(
            select(DuplicateMatch).where(
                or_(
                    DuplicateMatch.invoice_id == invoice.id,
                    DuplicateMatch.matched_invoice_id == invoice.id,
                )
            )
        )
    ).scalars().all()

    if payload.resolution == "confirmed_duplicate" and invoice.review_status not in {
        "rejected",
        "on_hold",
    }:
        invoice.review_status = "on_hold"
    elif invoice.extraction_status == "completed":
        invoice.review_status = _compute_review_status(
            val_rows,
            dup_rows,
            extraction_status=invoice.extraction_status,
            current_review_status=invoice.review_status,
        )

    await record_audit_log(
        db,
        action="DUPLICATE_RESOLVED",
        entity_type="duplicate_match",
        entity_id=match.id,
        invoice_id=invoice.id,
        user_id=actor_id,
        old_values={"review_status": old_status},
        new_values={
            "review_status": payload.resolution,
            "comments": payload.comments,
            "invoice_review_status": invoice.review_status,
        },
        ip_address=ip_address,
    )

    await db.commit()
    return DuplicateResolutionResponse(
        duplicate_id=match.id,
        invoice_id=match.invoice_id,
        matched_invoice_id=match.matched_invoice_id,
        review_status=match.review_status,
        invoice_review_status=invoice.review_status,
        reviewed_at=match.reviewed_at,
    )


async def submit_review_decision(
    db: AsyncSession,
    invoice_id: int,
    payload: ReviewDecisionRequest,
    *,
    ip_address: Optional[str] = None,
) -> ReviewDecisionResponse:
    """Record a human reviewer's workflow decision (never an AI payment authorization)."""
    _, default_reviewer = await ensure_default_users(db)
    reviewer_id = payload.reviewer_id or default_reviewer.id

    reviewer_user = await db.get(User, reviewer_id)
    if reviewer_user is None:
        reviewer_user = default_reviewer
        reviewer_id = default_reviewer.id

    invoice = await db.get(Invoice, invoice_id)
    if invoice is None:
        raise HTTPException(status_code=404, detail=f"Invoice {invoice_id} not found.")

    val_rows = (
        await db.execute(
            select(ValidationResult).where(ValidationResult.invoice_id == invoice.id)
        )
    ).scalars().all()
    dup_rows = (
        await db.execute(
            select(DuplicateMatch).where(
                or_(
                    DuplicateMatch.invoice_id == invoice.id,
                    DuplicateMatch.matched_invoice_id == invoice.id,
                )
            )
        )
    ).scalars().all()

    if payload.decision == "approved":
        if invoice.extraction_status != "completed":
            raise HTTPException(
                status_code=400,
                detail="Cannot approve an invoice whose extraction has not completed.",
            )
        critical_errors = [
            v
            for v in val_rows
            if v.validation_status == "failed" and v.severity in {"critical", "error"}
        ]
        if critical_errors:
            raise HTTPException(
                status_code=400,
                detail="Cannot approve invoice while critical/error validation failures remain unresolved.",
            )
        pending_dups = [d for d in dup_rows if d.review_status == "pending"]
        if pending_dups:
            raise HTTPException(
                status_code=400,
                detail="Resolve all pending duplicate warnings before approving this invoice.",
            )
        confirmed_dups = [d for d in dup_rows if d.review_status == "confirmed_duplicate"]
        if confirmed_dups:
            raise HTTPException(
                status_code=400,
                detail="Cannot approve an invoice marked as a confirmed duplicate.",
            )

        # If vendor was unknown and extracted_vendor_name exists, register verified vendor on approval
        if invoice.vendor_id is None and invoice.extracted_vendor_name:
            norm_v = normalize_vendor_name(invoice.extracted_vendor_name)
            if norm_v:
                existing_v = await _find_matching_vendor(db, invoice.extracted_vendor_name, None)
                if existing_v is None:
                    existing_v = Vendor(
                        vendor_name=invoice.extracted_vendor_name,
                        normalized_name=norm_v,
                        is_active=True,
                    )
                    db.add(existing_v)
                    await db.flush()
                invoice.vendor_id = existing_v.id

    status_map = {
        "approved": "approved",
        "rejected": "rejected",
        "on_hold": "on_hold",
        "correction_requested": "under_review",
    }
    previous_status = invoice.review_status
    new_status = status_map[payload.decision]
    invoice.review_status = new_status
    invoice.reviewed_by = reviewer_id

    review_row = InvoiceReview(
        invoice_id=invoice.id,
        reviewer_id=reviewer_id,
        decision=payload.decision,
        comments=payload.comments,
    )
    db.add(review_row)
    await db.flush()

    await record_audit_log(
        db,
        action="REVIEW_DECISION_SUBMITTED",
        entity_type="invoice_review",
        entity_id=review_row.id,
        invoice_id=invoice.id,
        user_id=reviewer_id,
        old_values={"review_status": previous_status},
        new_values={
            "decision": payload.decision,
            "review_status": new_status,
            "comments": payload.comments,
        },
        ip_address=ip_address,
    )

    await db.commit()
    return ReviewDecisionResponse(
        review_id=review_row.id,
        invoice_id=invoice.id,
        decision=review_row.decision,
        review_status=invoice.review_status,
        comments=review_row.comments,
        reviewed_at=review_row.reviewed_at or datetime.now(timezone.utc),
    )


async def list_vendors(
    db: AsyncSession, *, limit: int = 50, offset: int = 0
) -> Tuple[int, List[VendorResponse]]:
    """Return active/registered vendors with invoice counts."""
    total = int((await db.execute(select(func.count(Vendor.id)))).scalar_one())
    vendors = (
        await db.execute(
            select(Vendor)
            .order_by(Vendor.vendor_name.asc())
            .offset(offset)
            .limit(limit)
        )
    ).scalars().all()

    items: List[VendorResponse] = []
    for v in vendors:
        inv_cnt = int(
            (
                await db.execute(
                    select(func.count(Invoice.id)).where(Invoice.vendor_id == v.id)
                )
            ).scalar_one()
        )
        items.append(
            VendorResponse(
                id=v.id,
                vendor_name=v.vendor_name,
                normalized_name=v.normalized_name,
                email=v.email,
                phone=v.phone,
                address=v.address,
                tax_registration_number=v.tax_registration_number,
                bank_account_last4=v.bank_account_last4,
                is_active=v.is_active,
                invoice_count=inv_cnt,
                created_at=v.created_at,
            )
        )
    return total, items


async def get_dashboard_stats(db: AsyncSession) -> DashboardStatsResponse:
    """Compute operational summary statistics and recent invoices."""
    total_invoices = int((await db.execute(select(func.count(Invoice.id)))).scalar_one())
    extracted_successfully = int(
        (
            await db.execute(
                select(func.count(Invoice.id)).where(
                    Invoice.extraction_status == "completed"
                )
            )
        ).scalar_one()
    )
    failed_extractions = int(
        (
            await db.execute(
                select(func.count(Invoice.id)).where(
                    Invoice.extraction_status == "failed"
                )
            )
        ).scalar_one()
    )
    pending_reviews = int(
        (
            await db.execute(
                select(func.count(Invoice.id)).where(
                    Invoice.review_status.in_(
                        ["pending", "ready_for_review", "under_review"]
                    )
                )
            )
        ).scalar_one()
    )
    duplicate_warnings = int(
        (
            await db.execute(
                select(func.count(DuplicateMatch.id)).where(
                    DuplicateMatch.review_status == "pending"
                )
            )
        ).scalar_one()
    )

    dist_rows = (
        await db.execute(
            select(Invoice.review_status, func.count(Invoice.id)).group_by(
                Invoice.review_status
            )
        )
    ).all()
    status_distribution = [
        StatusCountItem(status=str(row[0]), count=int(row[1])) for row in dist_rows
    ]

    _, recent = await list_invoices(db, limit=6, offset=0)
    return DashboardStatsResponse(
        total_invoices=total_invoices,
        extracted_successfully=extracted_successfully,
        pending_reviews=pending_reviews,
        duplicate_warnings=duplicate_warnings,
        failed_extractions=failed_extractions,
        status_distribution=status_distribution,
        recent_invoices=recent,
    )


async def list_audit_logs(
    db: AsyncSession,
    *,
    invoice_id: Optional[int] = None,
    limit: int = 50,
    offset: int = 0,
) -> Tuple[int, List[AuditLogResponse]]:
    """Return audit trail entries ordered newest first."""
    count_stmt = select(func.count(AuditLog.id))
    data_stmt = select(AuditLog).options(selectinload(AuditLog.user))
    if invoice_id is not None:
        count_stmt = count_stmt.where(AuditLog.invoice_id == invoice_id)
        data_stmt = data_stmt.where(AuditLog.invoice_id == invoice_id)

    total = int((await db.execute(count_stmt)).scalar_one())
    rows = (
        await db.execute(
            data_stmt.order_by(desc(AuditLog.created_at), desc(AuditLog.id))
            .offset(offset)
            .limit(limit)
        )
    ).scalars().all()

    return total, [
        AuditLogResponse(
            id=row.id,
            invoice_id=row.invoice_id,
            user_id=row.user_id,
            user_name=row.user.full_name if row.user else None,
            action=row.action,
            entity_type=row.entity_type,
            entity_id=row.entity_id,
            old_values=row.old_values,
            new_values=row.new_values,
            ip_address=row.ip_address,
            created_at=row.created_at,
        )
        for row in rows
    ]
