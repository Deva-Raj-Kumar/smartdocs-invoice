"""Dashboard statistics and audit log API routes."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies.database import get_db
from app.schemas.review import AuditLogListResponse, DashboardStatsResponse
from app.services import invoice_service

router = APIRouter(tags=["Dashboard & Audit"])


@router.get("/dashboard/stats", response_model=DashboardStatsResponse)
async def get_dashboard_stats(
    db: AsyncSession = Depends(get_db),
) -> DashboardStatsResponse:
    """Return aggregate invoice extraction, review, and duplicate metrics."""
    return await invoice_service.get_dashboard_stats(db)


@router.get("/audit-logs", response_model=AuditLogListResponse)
async def list_audit_logs(
    invoice_id: Optional[int] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> AuditLogListResponse:
    """List chronological audit trail logs."""
    total, items = await invoice_service.list_audit_logs(
        db,
        invoice_id=invoice_id,
        limit=limit,
        offset=offset,
    )
    return AuditLogListResponse(total=total, limit=limit, offset=offset, items=items)
