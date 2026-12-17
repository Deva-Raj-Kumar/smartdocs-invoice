"""Human review decisions and duplicate resolution API routes."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies.database import get_db
from app.schemas.review import (
    DuplicateResolutionRequest,
    DuplicateResolutionResponse,
    ReviewDecisionRequest,
    ReviewDecisionResponse,
)
from app.services import invoice_service

router = APIRouter(tags=["Reviews & Duplicates"])


@router.post("/invoices/{invoice_id}/review", response_model=ReviewDecisionResponse)
async def review_invoice(
    invoice_id: int,
    payload: ReviewDecisionRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> ReviewDecisionResponse:
    """Submit a human reviewer workflow decision (never authorizes payment)."""
    client_ip = request.client.host if request.client else None
    return await invoice_service.submit_review_decision(
        db,
        invoice_id,
        payload,
        ip_address=client_ip,
    )


@router.post("/duplicates/{duplicate_id}/resolve", response_model=DuplicateResolutionResponse)
async def resolve_duplicate(
    duplicate_id: int,
    payload: DuplicateResolutionRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> DuplicateResolutionResponse:
    """Confirm or dismiss a conservative duplicate warning."""
    client_ip = request.client.host if request.client else None
    return await invoice_service.resolve_duplicate(
        db,
        duplicate_id,
        payload,
        ip_address=client_ip,
    )
