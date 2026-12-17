"""Pydantic v2 schemas for structured AI extraction and field confidence evidence."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class ExtractedVendorSchema(BaseModel):
    """Vendor details returned by structured AI extraction."""

    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    tax_registration_number: Optional[str] = None


class ExtractedInvoiceHeaderSchema(BaseModel):
    """Core header financials and dates returned by structured AI extraction."""

    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    due_date: Optional[str] = None
    currency: Optional[str] = None
    subtotal: Optional[Decimal] = None
    tax_amount: Optional[Decimal] = None
    discount_amount: Optional[Decimal] = None
    other_charges: Optional[Decimal] = None
    total_amount: Optional[Decimal] = None


class ExtractedLineItemSchema(BaseModel):
    """Single invoice line item returned by structured AI extraction."""

    description: Optional[str] = None
    quantity: Optional[Decimal] = None
    unit_price: Optional[Decimal] = None
    tax_rate: Optional[Decimal] = None
    tax_amount: Optional[Decimal] = None
    discount_amount: Optional[Decimal] = None
    line_total: Optional[Decimal] = None


class ExtractedTaxSchema(BaseModel):
    """Tax summary entry returned by structured AI extraction."""

    tax_name: Optional[str] = None
    tax_rate: Optional[Decimal] = None
    taxable_amount: Optional[Decimal] = None
    tax_amount: Optional[Decimal] = None


class ExtractionMetadataSchema(BaseModel):
    """Missing and uncertain field indicators reported during extraction."""

    missing_fields: List[str] = Field(default_factory=list)
    uncertain_fields: List[str] = Field(default_factory=list)


class AIExtractionPayload(BaseModel):
    """Complete structured invoice extraction JSON schema validated with Pydantic v2."""

    vendor: ExtractedVendorSchema = Field(default_factory=ExtractedVendorSchema)
    invoice: ExtractedInvoiceHeaderSchema = Field(default_factory=ExtractedInvoiceHeaderSchema)
    line_items: List[ExtractedLineItemSchema] = Field(default_factory=list)
    taxes: List[ExtractedTaxSchema] = Field(default_factory=list)
    extraction_metadata: ExtractionMetadataSchema = Field(
        default_factory=ExtractionMetadataSchema
    )


def score_to_confidence_label(score: Optional[Decimal]) -> Literal["HIGH", "MEDIUM", "LOW"]:
    """Map stored evidence score (0-100) to evidence-based HIGH/MEDIUM/LOW label."""
    if score is None:
        return "LOW"
    if score >= Decimal("80"):
        return "HIGH"
    if score >= Decimal("50"):
        return "MEDIUM"
    return "LOW"


class ExtractedFieldResponse(BaseModel):
    """Field-level extraction record with evidence, confidence label, and edits."""

    id: int
    field_name: str
    extracted_value: Optional[str] = None
    normalized_value: Optional[str] = None
    confidence_score: Optional[Decimal] = None
    confidence_label: Literal["HIGH", "MEDIUM", "LOW"] = "LOW"
    source_page: Optional[int] = None
    source_text: Optional[str] = None
    verification_status: str
    corrected_value: Optional[str] = None
    verified_by: Optional[int] = None
    verified_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class ExtractionRunResponse(BaseModel):
    """Extraction run metadata, raw AI JSON, and extracted fields."""

    id: int
    invoice_id: int
    document_id: int
    provider: Optional[str] = None
    model_name: Optional[str] = None
    extraction_method: str
    processing_status: str
    error_message: Optional[str] = None
    processing_time_ms: Optional[int] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    raw_ai_response: Optional[Dict[str, Any]] = None
    fields: List[ExtractedFieldResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)
