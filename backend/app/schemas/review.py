"""Pydantic v2 schemas for human review decisions, duplicates, dashboard, and audit logs."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.invoice import InvoiceSummaryResponse


class ReviewDecisionRequest(BaseModel):
    """Request payload for POST /api/v1/invoices/{invoice_id}/review."""

    decision: Literal["approved", "rejected", "on_hold", "correction_requested"]
    comments: Optional[str] = Field(default=None, max_length=2000)
    reviewer_id: Optional[int] = None


class ReviewDecisionResponse(BaseModel):
    """Response returned after recording a human review decision."""

    review_id: int
    invoice_id: int
    decision: str
    review_status: str
    comments: Optional[str] = None
    reviewed_at: datetime
    workflow_notice: str = (
        "Review decision recorded. Approval is a verification workflow status only and does not authorize payment."
    )


class DuplicateResolutionRequest(BaseModel):
    """Request payload for POST /api/v1/duplicates/{duplicate_id}/resolve."""

    resolution: Literal["confirmed_duplicate", "not_duplicate"]
    comments: Optional[str] = Field(default=None, max_length=2000)
    reviewer_id: Optional[int] = None


class DuplicateResolutionResponse(BaseModel):
    """Response returned after resolving a candidate duplicate warning."""

    duplicate_id: int
    invoice_id: int
    matched_invoice_id: int
    review_status: str
    invoice_review_status: str
    reviewed_at: datetime


class StatusCountItem(BaseModel):
    """Status breakdown entry for dashboard charts."""

    status: str
    count: int


class DashboardStatsResponse(BaseModel):
    """Aggregate operational metrics for the Smart Invoice dashboard."""

    total_invoices: int
    extracted_successfully: int
    pending_reviews: int
    duplicate_warnings: int
    failed_extractions: int
    status_distribution: List[StatusCountItem] = Field(default_factory=list)
    recent_invoices: List[InvoiceSummaryResponse] = Field(default_factory=list)


class AuditLogResponse(BaseModel):
    """Single audit trail entry."""

    id: int
    invoice_id: Optional[int] = None
    user_id: Optional[int] = None
    user_name: Optional[str] = None
    action: str
    entity_type: Optional[str] = None
    entity_id: Optional[int] = None
    old_values: Optional[Dict[str, Any]] = None
    new_values: Optional[Dict[str, Any]] = None
    ip_address: Optional[str] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class AuditLogListResponse(BaseModel):
    """Paginated list of audit logs."""

    total: int
    limit: int
    offset: int
    items: List[AuditLogResponse]
