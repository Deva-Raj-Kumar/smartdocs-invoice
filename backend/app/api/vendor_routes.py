"""Vendor listing API routes."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies.database import get_db
from app.schemas.vendor import VendorListResponse
from app.services import invoice_service

router = APIRouter(prefix="/vendors", tags=["Vendors"])


@router.get("", response_model=VendorListResponse)
async def list_vendors(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> VendorListResponse:
    """List verified suppliers and their invoice counts."""
    total, items = await invoice_service.list_vendors(db, limit=limit, offset=offset)
    return VendorListResponse(total=total, limit=limit, offset=offset, items=items)
