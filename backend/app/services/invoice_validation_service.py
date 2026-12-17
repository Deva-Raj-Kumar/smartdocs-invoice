"""Deterministic Decimal-based invoice validation and evidence confidence scoring."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional, Sequence, Tuple

from app.models.invoice import Invoice
from app.models.invoice_line_item import InvoiceLineItem
from app.models.invoice_tax import InvoiceTax
from app.models.vendor import Vendor
from app.services.pdf_service import PageText
from app.utils.normalization import parse_date_value


@dataclass(frozen=True)
class ValidationFinding:
    """Single deterministic rule evaluation result."""

    rule_code: str
    rule_name: str
    severity: str  # info | warning | error | critical
    validation_status: str  # passed | failed | needs_review
    message: str
    expected_value: Optional[str] = None
    actual_value: Optional[str] = None


@dataclass(frozen=True)
class EvidenceFieldData:
    """Evidence-backed confidence metadata for one extracted invoice field."""

    field_name: str
    extracted_value: Optional[str]
    normalized_value: Optional[str]
    confidence_score: Decimal
    source_page: Optional[int]
    source_text: Optional[str]
    verification_status: str  # unverified | flagged


def _q2(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _find_evidence_in_pages(
    value: Optional[str],
    pages: Sequence[PageText],
) -> Tuple[Optional[int], Optional[str]]:
    """Locate a value (or numeric variant) inside extracted PDF/OCR pages."""
    if not value or not value.strip():
        return None, None

    needle = value.strip().lower()
    numeric_needle = needle.replace(",", "")

    for page in pages:
        lines = page.text.splitlines()
        for line in lines:
            lowered = line.lower()
            if needle in lowered or (numeric_needle != needle and numeric_needle in lowered.replace(",", "")):
                snippet = line.strip()[:250]
                return page.page_number, snippet
    return None, None


def validate_invoice_deterministic(
    invoice: Invoice,
    line_items: Sequence[InvoiceLineItem],
    taxes: Sequence[InvoiceTax],
    vendor: Optional[Vendor],
    *,
    rounding_tolerance: Decimal = Decimal("0.05"),
    raw_invoice_date_str: Optional[str] = None,
    raw_due_date_str: Optional[str] = None,
    extraction_method: str = "pdf_text",
    uncertain_fields: Optional[Sequence[str]] = None,
) -> List[ValidationFinding]:
    """Run all deterministic financial, date, tax, line-item, file, and vendor checks."""
    findings: List[ValidationFinding] = []
    today = date.today()

    # F. File check (document reached validation after passing signature/size/page gates)
    findings.append(
        ValidationFinding(
            rule_code="FILE_FORMAT_VALID",
            rule_name="PDF Format and Security Check",
            severity="info",
            validation_status="passed",
            message=f"PDF passed format, signature, size, and page limits (method: {extraction_method}).",
            expected_value="Valid PDF <= limit",
            actual_value="Valid PDF",
        )
    )

    # A. Required fields
    vendor_name_value = (vendor.vendor_name if vendor else None) or invoice.extracted_vendor_name
    required_checks = [
        ("REQ_VENDOR_NAME", "Required Vendor Name", vendor_name_value),
        ("REQ_INVOICE_NUMBER", "Required Invoice Number", invoice.invoice_number),
        ("REQ_INVOICE_DATE", "Required Invoice Date", invoice.invoice_date),
        ("REQ_CURRENCY", "Required Currency", invoice.currency),
        ("REQ_TOTAL_AMOUNT", "Required Total Amount", invoice.total_amount),
    ]
    for code, name, val in required_checks:
        if val is None or (isinstance(val, str) and not val.strip()):
            findings.append(
                ValidationFinding(
                    rule_code=code,
                    rule_name=name,
                    severity="critical",
                    validation_status="failed",
                    message=f"{name} is missing and must be provided or verified by a clerk.",
                    expected_value="Non-empty value",
                    actual_value="Missing",
                )
            )
        else:
            findings.append(
                ValidationFinding(
                    rule_code=code,
                    rule_name=name,
                    severity="info",
                    validation_status="passed",
                    message=f"{name} is present.",
                    expected_value="Non-empty value",
                    actual_value=str(val),
                )
            )

    # B. Date validations
    if raw_invoice_date_str:
        _, inv_date_err = parse_date_value(raw_invoice_date_str)
        if inv_date_err:
            findings.append(
                ValidationFinding(
                    rule_code="DATE_INVOICE_FORMAT",
                    rule_name="Invoice Date Format",
                    severity="error",
                    validation_status="failed",
                    message=inv_date_err,
                    expected_value="YYYY-MM-DD",
                    actual_value=raw_invoice_date_str,
                )
            )

    if raw_due_date_str:
        _, due_date_err = parse_date_value(raw_due_date_str)
        if due_date_err:
            findings.append(
                ValidationFinding(
                    rule_code="DATE_DUE_FORMAT",
                    rule_name="Due Date Format",
                    severity="warning",
                    validation_status="needs_review",
                    message=due_date_err,
                    expected_value="YYYY-MM-DD",
                    actual_value=raw_due_date_str,
                )
            )

    if invoice.invoice_date and invoice.due_date:
        if invoice.due_date < invoice.invoice_date:
            findings.append(
                ValidationFinding(
                    rule_code="DATE_DUE_BEFORE_INVOICE",
                    rule_name="Due Date Order Check",
                    severity="error",
                    validation_status="failed",
                    message="Due date precedes invoice date.",
                    expected_value=f">= {invoice.invoice_date.isoformat()}",
                    actual_value=invoice.due_date.isoformat(),
                )
            )
        else:
            findings.append(
                ValidationFinding(
                    rule_code="DATE_DUE_BEFORE_INVOICE",
                    rule_name="Due Date Order Check",
                    severity="info",
                    validation_status="passed",
                    message="Due date is on or after invoice date.",
                    expected_value=f">= {invoice.invoice_date.isoformat()}",
                    actual_value=invoice.due_date.isoformat(),
                )
            )

    if invoice.invoice_date and invoice.invoice_date > today:
        findings.append(
            ValidationFinding(
                rule_code="DATE_FUTURE_INVOICE",
                rule_name="Future Invoice Date Check",
                severity="warning",
                validation_status="needs_review",
                message=f"Invoice date ({invoice.invoice_date.isoformat()}) is in the future and requires verification.",
                expected_value=f"<= {today.isoformat()}",
                actual_value=invoice.invoice_date.isoformat(),
            )
        )

    # C. Financial total reconciliation: Subtotal + Tax - Discount + Other Charges
    if invoice.subtotal is not None and invoice.total_amount is not None:
        subtotal = invoice.subtotal
        tax = invoice.tax_amount or Decimal("0.00")
        discount = invoice.discount_amount or Decimal("0.00")
        other = invoice.other_charges or Decimal("0.00")
        expected_total = _q2(subtotal + tax - discount + other)
        actual_total = _q2(invoice.total_amount)
        diff = abs(expected_total - actual_total)

        if diff > rounding_tolerance:
            findings.append(
                ValidationFinding(
                    rule_code="FIN_TOTAL_MISMATCH",
                    rule_name="Invoice Total Reconciliation",
                    severity="critical",
                    validation_status="failed",
                    message=(
                        f"Extracted total ({actual_total}) does not match "
                        f"subtotal + tax - discount + other charges ({expected_total})."
                    ),
                    expected_value=str(expected_total),
                    actual_value=str(actual_total),
                )
            )
        else:
            findings.append(
                ValidationFinding(
                    rule_code="FIN_TOTAL_MISMATCH",
                    rule_name="Invoice Total Reconciliation",
                    severity="info",
                    validation_status="passed",
                    message="Subtotal, tax, discount, and other charges reconcile with total amount.",
                    expected_value=str(expected_total),
                    actual_value=str(actual_total),
                )
            )
    elif invoice.total_amount is not None and invoice.subtotal is None:
        findings.append(
            ValidationFinding(
                rule_code="FIN_SUBTOTAL_MISSING",
                rule_name="Subtotal Availability Check",
                severity="warning",
                validation_status="needs_review",
                message="Subtotal was not extracted; full header arithmetic could not be verified.",
                expected_value="Numeric subtotal",
                actual_value="Missing",
            )
        )

    # D. Line item validations
    if line_items:
        sum_lines = Decimal("0.00")
        sum_pretax = Decimal("0.00")
        line_error_found = False

        for item in line_items:
            if item.quantity <= Decimal("0"):
                line_error_found = True
                findings.append(
                    ValidationFinding(
                        rule_code="LINE_NEGATIVE_OR_ZERO_QTY",
                        rule_name="Line Item Quantity Check",
                        severity="critical",
                        validation_status="failed",
                        message=f"Line #{item.line_number} ('{item.item_description}') has invalid quantity {item.quantity}.",
                        expected_value="> 0",
                        actual_value=str(item.quantity),
                    )
                )

            if item.unit_price is not None and item.unit_price < Decimal("0"):
                line_error_found = True
                findings.append(
                    ValidationFinding(
                        rule_code="LINE_NEGATIVE_PRICE",
                        rule_name="Line Item Unit Price Check",
                        severity="critical",
                        validation_status="failed",
                        message=f"Line #{item.line_number} has negative unit price {item.unit_price}.",
                        expected_value=">= 0.00",
                        actual_value=str(item.unit_price),
                    )
                )

            if item.unit_price is not None:
                base_amt = item.quantity * item.unit_price
                line_disc = item.discount_amount or Decimal("0.00")
                line_tax = item.tax_amount or Decimal("0.00")
                expected_with_tax = _q2(base_amt - line_disc + line_tax)
                expected_pre_tax = _q2(base_amt - line_disc)
                actual_line = _q2(item.line_total)
                sum_pretax += expected_pre_tax

                if (
                    abs(expected_with_tax - actual_line) > rounding_tolerance
                    and abs(expected_pre_tax - actual_line) > rounding_tolerance
                ):
                    line_error_found = True
                    findings.append(
                        ValidationFinding(
                            rule_code="LINE_ARITHMETIC_MISMATCH",
                            rule_name="Line Item Arithmetic Check",
                            severity="error",
                            validation_status="failed",
                            message=(
                                f"Line #{item.line_number} total ({actual_line}) disagrees with "
                                f"qty * unit_price calculations ({expected_pre_tax} pre-tax / {expected_with_tax} incl. tax)."
                            ),
                            expected_value=f"{expected_pre_tax} or {expected_with_tax}",
                            actual_value=str(actual_line),
                        )
                    )
            sum_lines += _q2(item.line_total)

        if not line_error_found:
            findings.append(
                ValidationFinding(
                    rule_code="LINE_ITEMS_VALID",
                    rule_name="Line Item Arithmetic Check",
                    severity="info",
                    validation_status="passed",
                    message=f"All {len(line_items)} line item(s) passed quantity, price, and arithmetic checks.",
                    expected_value="Valid line items",
                    actual_value=f"{len(line_items)} passed",
                )
            )

        if invoice.subtotal is not None:
            sub = _q2(invoice.subtotal)
            if (
                abs(sum_pretax - sub) > rounding_tolerance
                and abs(sum_lines - sub) > rounding_tolerance
                and (invoice.total_amount is None or abs(sum_lines - _q2(invoice.total_amount)) > rounding_tolerance)
            ):
                findings.append(
                    ValidationFinding(
                        rule_code="LINE_SUM_VS_SUBTOTAL",
                        rule_name="Line Totals vs Subtotal Reconciliation",
                        severity="warning",
                        validation_status="needs_review",
                        message=(
                            f"Sum of line items ({_q2(sum_lines)} / pre-tax {_q2(sum_pretax)}) "
                            f"differs from invoice subtotal ({sub})."
                        ),
                        expected_value=str(sub),
                        actual_value=str(_q2(sum_lines)),
                    )
                )

    # E. Tax validations
    if taxes:
        tax_sum = _q2(sum((t.tax_amount for t in taxes), Decimal("0.00")))
        if invoice.tax_amount is not None:
            inv_tax = _q2(invoice.tax_amount)
            if abs(tax_sum - inv_tax) > rounding_tolerance:
                findings.append(
                    ValidationFinding(
                        rule_code="TAX_BREAKDOWN_MISMATCH",
                        rule_name="Tax Breakdown Reconciliation",
                        severity="error",
                        validation_status="failed",
                        message=f"Sum of tax lines ({tax_sum}) differs from invoice tax_amount ({inv_tax}).",
                        expected_value=str(inv_tax),
                        actual_value=str(tax_sum),
                    )
                )
            else:
                findings.append(
                    ValidationFinding(
                        rule_code="TAX_BREAKDOWN_MISMATCH",
                        rule_name="Tax Breakdown Reconciliation",
                        severity="info",
                        validation_status="passed",
                        message="Tax breakdown sums reconcile with header tax amount.",
                        expected_value=str(inv_tax),
                        actual_value=str(tax_sum),
                    )
                )

        for t in taxes:
            if t.taxable_amount is not None and t.tax_rate is not None:
                expected_tax = _q2(t.taxable_amount * t.tax_rate / Decimal("100"))
                actual_tax = _q2(t.tax_amount)
                if abs(expected_tax - actual_tax) > rounding_tolerance:
                    findings.append(
                        ValidationFinding(
                            rule_code="TAX_RATE_CALCULATION",
                            rule_name="Tax Rate Calculation Check",
                            severity="warning",
                            validation_status="needs_review",
                            message=(
                                f"Tax '{t.tax_name}' amount ({actual_tax}) differs from "
                                f"{t.tax_rate}% of {t.taxable_amount} ({expected_tax})."
                            ),
                            expected_value=str(expected_tax),
                            actual_value=str(actual_tax),
                        )
                    )

    # G. Vendor validation
    if vendor is None:
        findings.append(
            ValidationFinding(
                rule_code="VENDOR_UNKNOWN",
                rule_name="Known Supplier Verification",
                severity="warning",
                validation_status="needs_review",
                message="Supplier was not matched to an existing verified vendor record; clerk verification required.",
                expected_value="Matched vendor",
                actual_value=invoice.extracted_vendor_name or "Unknown",
            )
        )
    else:
        missing_contact = [
            label
            for label, val in (
                ("email", vendor.email),
                ("phone", vendor.phone),
                ("tax_registration_number", vendor.tax_registration_number),
            )
            if not val
        ]
        if missing_contact:
            findings.append(
                ValidationFinding(
                    rule_code="VENDOR_INCOMPLETE_PROFILE",
                    rule_name="Vendor Profile Completeness",
                    severity="warning",
                    validation_status="needs_review",
                    message=f"Vendor '{vendor.vendor_name}' is missing: {', '.join(missing_contact)}.",
                    expected_value="Complete supplier contact/tax profile",
                    actual_value=f"Missing {len(missing_contact)} field(s)",
                )
            )
        else:
            findings.append(
                ValidationFinding(
                    rule_code="VENDOR_INCOMPLETE_PROFILE",
                    rule_name="Vendor Profile Completeness",
                    severity="info",
                    validation_status="passed",
                    message=f"Vendor '{vendor.vendor_name}' profile is complete.",
                    expected_value="Complete supplier profile",
                    actual_value="Complete",
                )
            )

    if extraction_method in {"ocr", "hybrid"}:
        findings.append(
            ValidationFinding(
                rule_code="OCR_HUMAN_VERIFICATION",
                rule_name="Scanned Document OCR Verification",
                severity="warning",
                validation_status="needs_review",
                message="Document required OCR fallback; verify extracted numbers and identifiers against the original PDF.",
                expected_value="Digital PDF text",
                actual_value=extraction_method,
            )
        )

    if uncertain_fields:
        findings.append(
            ValidationFinding(
                rule_code="UNCERTAIN_FIELDS_FLAGGED",
                rule_name="Uncertain Extraction Fields",
                severity="warning",
                validation_status="needs_review",
                message=f"Uncertain extracted fields flagged for review: {', '.join(uncertain_fields)}.",
                expected_value="All fields unambiguous",
                actual_value=", ".join(uncertain_fields),
            )
        )

    return findings


def build_evidence_fields(
    field_specs: Sequence[Tuple[str, Optional[str], Optional[str]]],
    pages: Sequence[PageText],
    findings: Sequence[ValidationFinding],
    *,
    extraction_method: str,
    uncertain_fields: Sequence[str],
) -> List[EvidenceFieldData]:
    """Assign evidence-based HIGH/MEDIUM/LOW scores rather than raw AI probabilities."""
    uncertain_set = {f.strip().lower() for f in uncertain_fields}
    failed_codes = {
        f.rule_code for f in findings if f.validation_status in {"failed", "needs_review"}
    }

    field_rule_map: Dict[str, set[str]] = {
        "vendor_name": {"REQ_VENDOR_NAME", "VENDOR_UNKNOWN"},
        "invoice_number": {"REQ_INVOICE_NUMBER"},
        "invoice_date": {"REQ_INVOICE_DATE", "DATE_INVOICE_FORMAT", "DATE_FUTURE_INVOICE"},
        "due_date": {"DATE_DUE_FORMAT", "DATE_DUE_BEFORE_INVOICE"},
        "currency": {"REQ_CURRENCY"},
        "subtotal": {"FIN_TOTAL_MISMATCH", "FIN_SUBTOTAL_MISSING", "LINE_SUM_VS_SUBTOTAL"},
        "tax_amount": {"TAX_BREAKDOWN_MISMATCH", "FIN_TOTAL_MISMATCH"},
        "total_amount": {"REQ_TOTAL_AMOUNT", "FIN_TOTAL_MISMATCH"},
    }

    results: List[EvidenceFieldData] = []
    for field_name, extracted_val, normalized_val in field_specs:
        is_missing = extracted_val is None or not str(extracted_val).strip()
        page_num, snippet = _find_evidence_in_pages(extracted_val, pages)
        has_rule_issue = bool(field_rule_map.get(field_name, set()) & failed_codes)
        is_uncertain = field_name.lower() in uncertain_set

        if is_missing or has_rule_issue:
            score = Decimal("30.00")  # LOW
            status = "flagged"
        elif is_uncertain or page_num is None or extraction_method == "ocr":
            score = Decimal("65.00")  # MEDIUM
            status = "flagged" if is_uncertain else "unverified"
        else:
            score = Decimal("95.00")  # HIGH: clearly found in source text + parsed + validated
            status = "unverified"

        results.append(
            EvidenceFieldData(
                field_name=field_name,
                extracted_value=extracted_val,
                normalized_value=normalized_val,
                confidence_score=score,
                source_page=page_num,
                source_text=snippet,
                verification_status=status,
            )
        )

    return results
