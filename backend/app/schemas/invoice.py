"""Pydantic v2 schemas for invoices, documents, validations, duplicates, and field edits."""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.extraction import ExtractedFieldResponse, ExtractionRunResponse
from app.schemas.vendor import VendorResponse


class InvoiceDocumentResponse(BaseModel):
    """Uploaded PDF document metadata."""

    id: int
    invoice_id: int
    original_filename: str
    stored_filename: str
    mime_type: str
    file_size: int
    sha256_hash: str
    page_count: Optional[int] = None
    document_status: str
    uploaded_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class InvoiceLineItemResponse(BaseModel):
    """Single invoice line item."""

    id: int
    line_number: int
    item_description: str
    quantity: Decimal
    unit_price: Optional[Decimal] = None
    tax_rate: Optional[Decimal] = None
    tax_amount: Optional[Decimal] = None
    discount_amount: Optional[Decimal] = None
    line_total: Decimal

    model_config = ConfigDict(from_attributes=True)


class InvoiceTaxResponse(BaseModel):
    """Single invoice tax entry."""

    id: int
    tax_name: str
    tax_rate: Optional[Decimal] = None
    taxable_amount: Optional[Decimal] = None
    tax_amount: Decimal

    model_config = ConfigDict(from_attributes=True)


class ValidationResultResponse(BaseModel):
    """Deterministic validation result entry."""

    id: int
    rule_code: str
    rule_name: str
    severity: str
    validation_status: str
    message: str
    expected_value: Optional[str] = None
    actual_value: Optional[str] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class DuplicateMatchResponse(BaseModel):
    """Candidate duplicate match linking an invoice to an existing invoice."""

    id: int
    invoice_id: int
    matched_invoice_id: int
    matched_invoice_number: Optional[str] = None
    matched_vendor_name: Optional[str] = None
    matched_total_amount: Optional[Decimal] = None
    matched_invoice_date: Optional[date] = None
    match_type: str
    similarity_score: Optional[Decimal] = None
    review_status: str
    reviewed_by: Optional[int] = None
    reviewed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class InvoiceSummaryResponse(BaseModel):
    """Compact invoice row used in lists, review queues, and dashboard tables."""

    id: int
    vendor_id: Optional[int] = None
    vendor_name: Optional[str] = None
    extracted_vendor_name: Optional[str] = None
    invoice_number: Optional[str] = None
    invoice_date: Optional[date] = None
    due_date: Optional[date] = None
    currency: str = "INR"
    subtotal: Optional[Decimal] = None
    tax_amount: Optional[Decimal] = None
    discount_amount: Optional[Decimal] = None
    other_charges: Optional[Decimal] = None
    total_amount: Optional[Decimal] = None
    extraction_status: str
    review_status: str
    warning_count: int = 0
    critical_error_count: int = 0
    duplicate_count: int = 0
    has_pending_duplicates: bool = False
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class InvoiceListResponse(BaseModel):
    """Paginated list of invoices."""

    total: int
    limit: int
    offset: int
    items: List[InvoiceSummaryResponse]


class InvoiceReviewEntryResponse(BaseModel):
    """Historical human review decision entry."""

    id: int
    invoice_id: int
    reviewer_id: int
    reviewer_name: Optional[str] = None
    decision: str
    comments: Optional[str] = None
    reviewed_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class InvoiceDetailResponse(InvoiceSummaryResponse):
    """Complete invoice workspace payload for human review."""

    vendor: Optional[VendorResponse] = None
    documents: List[InvoiceDocumentResponse] = Field(default_factory=list)
    line_items: List[InvoiceLineItemResponse] = Field(default_factory=list)
    taxes: List[InvoiceTaxResponse] = Field(default_factory=list)
    extracted_fields: List[ExtractedFieldResponse] = Field(default_factory=list)
    latest_extraction_run: Optional[ExtractionRunResponse] = None
    validation_results: List[ValidationResultResponse] = Field(default_factory=list)
    duplicate_matches: List[DuplicateMatchResponse] = Field(default_factory=list)
    reviews: List[InvoiceReviewEntryResponse] = Field(default_factory=list)
    workflow_notice: str = (
        "Human approval is a workflow verification decision only and NEVER authorizes payment."
    )


class FieldCorrectionInput(BaseModel):
    """Single field correction or verification submitted by a clerk."""

    field_name: str = Field(..., min_length=1, max_length=100)
    corrected_value: Optional[str] = None
    verify: bool = True


class PatchInvoiceFieldsRequest(BaseModel):
    """Payload for PATCH /api/v1/invoices/{invoice_id}/fields."""

    corrections: List[FieldCorrectionInput] = Field(..., min_length=1)
    user_id: Optional[int] = None
