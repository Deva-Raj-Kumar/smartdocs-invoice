"""Invoice upload, retrieval, extraction, validation, duplicate, and field edit routes."""

from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies.database import get_db
from app.schemas.extraction import ExtractionRunResponse
from app.schemas.invoice import (
    DuplicateMatchResponse,
    InvoiceDetailResponse,
    InvoiceDocumentResponse,
    InvoiceListResponse,
    PatchInvoiceFieldsRequest,
    ValidationResultResponse,
)
from app.services import invoice_service
from app.services.ai_extraction_service import GeminiInvoiceExtractor
from app.services.pdf_service import PDFProcessingError, render_pdf_page_png

router = APIRouter(prefix="/invoices", tags=["Invoices"])


def get_ai_extractor() -> Optional[GeminiInvoiceExtractor]:
    """Dependency provider allowing tests to inject a deterministic mock extractor."""
    return None


@router.post(
    "/upload",
    response_model=InvoiceDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_invoice(
    request: Request,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    extractor: Optional[GeminiInvoiceExtractor] = Depends(get_ai_extractor),
) -> InvoiceDetailResponse:
    """Upload a PDF invoice and run the extraction, validation, and duplicate pipeline."""
    file_bytes = await file.read()
    client_ip = request.client.host if request.client else None
    return await invoice_service.process_invoice_upload(
        db,
        filename=file.filename,
        content_type=file.content_type,
        file_bytes=file_bytes,
        extractor=extractor,
        ip_address=client_ip,
    )


@router.get("", response_model=InvoiceListResponse)
async def list_invoices(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    review_status: Optional[str] = Query(default=None),
    extraction_status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> InvoiceListResponse:
    """List invoices with pagination and optional status or search filters."""
    total, items = await invoice_service.list_invoices(
        db,
        limit=limit,
        offset=offset,
        review_status=review_status,
        extraction_status=extraction_status,
        search=search,
    )
    return InvoiceListResponse(total=total, limit=limit, offset=offset, items=items)


@router.get("/{invoice_id}", response_model=InvoiceDetailResponse)
async def get_invoice(
    invoice_id: int,
    db: AsyncSession = Depends(get_db),
) -> InvoiceDetailResponse:
    """Retrieve complete invoice detail workspace data."""
    return await invoice_service.get_invoice_detail(db, invoice_id)


@router.get("/{invoice_id}/documents", response_model=List[InvoiceDocumentResponse])
async def get_invoice_documents(
    invoice_id: int,
    db: AsyncSession = Depends(get_db),
) -> List[InvoiceDocumentResponse]:
    """List uploaded documents associated with an invoice."""
    detail = await invoice_service.get_invoice_detail(db, invoice_id)
    return detail.documents


@router.get("/{invoice_id}/documents/file")
async def stream_invoice_pdf(
    invoice_id: int,
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    """Serve the stored PDF safely for inline preview without exposing server paths."""
    safe_path, doc = await invoice_service.get_invoice_document_path(db, invoice_id)
    return FileResponse(
        path=safe_path,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{doc.original_filename}"'},
    )


@router.get("/{invoice_id}/documents/preview")
async def preview_invoice_page(
    invoice_id: int,
    page: int = Query(default=1, ge=1),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Render a single PDF page as PNG for crisp cross-browser page-by-page preview."""
    safe_path, _ = await invoice_service.get_invoice_document_path(db, invoice_id)
    try:
        png_bytes = render_pdf_page_png(safe_path, page_number=page, dpi=160)
    except PDFProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(content=png_bytes, media_type="image/png")


@router.get("/{invoice_id}/extraction", response_model=ExtractionRunResponse)
async def get_invoice_extraction(
    invoice_id: int,
    db: AsyncSession = Depends(get_db),
) -> ExtractionRunResponse:
    """Retrieve the latest AI extraction run and field evidence for an invoice."""
    detail = await invoice_service.get_invoice_detail(db, invoice_id)
    if detail.latest_extraction_run is None:
        raise HTTPException(
            status_code=404,
            detail=f"No extraction run recorded for invoice {invoice_id}.",
        )
    return detail.latest_extraction_run


@router.get("/{invoice_id}/validation", response_model=List[ValidationResultResponse])
async def get_invoice_validation(
    invoice_id: int,
    db: AsyncSession = Depends(get_db),
) -> List[ValidationResultResponse]:
    """Retrieve deterministic validation results for an invoice."""
    detail = await invoice_service.get_invoice_detail(db, invoice_id)
    return detail.validation_results


@router.get("/{invoice_id}/duplicates", response_model=List[DuplicateMatchResponse])
async def get_invoice_duplicates(
    invoice_id: int,
    db: AsyncSession = Depends(get_db),
) -> List[DuplicateMatchResponse]:
    """Retrieve candidate duplicate matches linked to an invoice."""
    detail = await invoice_service.get_invoice_detail(db, invoice_id)
    return detail.duplicate_matches


@router.patch("/{invoice_id}/fields", response_model=InvoiceDetailResponse)
async def patch_invoice_fields(
    invoice_id: int,
    payload: PatchInvoiceFieldsRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> InvoiceDetailResponse:
    """Verify or correct extracted fields while preserving original AI values."""
    client_ip = request.client.host if request.client else None
    return await invoice_service.patch_invoice_fields(
        db,
        invoice_id,
        payload,
        ip_address=client_ip,
    )
