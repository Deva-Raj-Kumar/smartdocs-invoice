"""Tests for PDF upload validation, security limits, and document endpoints."""

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.invoice_routes import get_ai_extractor
from app.core.config import get_settings
from app.dependencies.database import get_db
from app.main import create_app
from app.utils.file_validation import FileValidationError, validate_pdf_upload
from tests.conftest import make_stub_extractor
from tests.fixtures.sample_pdfs import build_digital_pdf


def test_reject_empty_pdf() -> None:
    with pytest.raises(FileValidationError) as exc:
        validate_pdf_upload("empty.pdf", "application/pdf", b"", 10 * 1024 * 1024, 20)
    assert exc.value.status_code == 400
    assert "empty" in exc.value.message.lower()


def test_reject_corrupted_pdf() -> None:
    with pytest.raises(FileValidationError) as exc:
        validate_pdf_upload(
            "corrupt.pdf",
            "application/pdf",
            b"%PDF-1.4\ncorrupted-binary-payload-not-valid-xref",
            10 * 1024 * 1024,
            20,
        )
    assert exc.value.status_code == 400
    assert "corrupt" in exc.value.message.lower()


def test_reject_oversized_pdf() -> None:
    pdf_bytes = build_digital_pdf(["Synthetic oversized check"])
    with pytest.raises(FileValidationError) as exc:
        validate_pdf_upload("big.pdf", "application/pdf", pdf_bytes, 100, 20)
    assert exc.value.status_code == 413


def test_reject_excessive_page_count() -> None:
    pdf_bytes = build_digital_pdf(["Synthetic multi-page invoice"], page_count=21)
    with pytest.raises(FileValidationError) as exc:
        validate_pdf_upload("many_pages.pdf", "application/pdf", pdf_bytes, 10 * 1024 * 1024, 20)
    assert exc.value.status_code == 400
    assert "21 pages" in exc.value.message


async def test_upload_rejects_non_pdf_extension(client: httpx.AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/invoices/upload",
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )
    assert resp.status_code == 415


async def test_upload_rejects_corrupted_pdf_http(client: httpx.AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/invoices/upload",
        files={"file": ("broken.pdf", b"%PDF-1.7\ngarbage", "application/pdf")},
    )
    assert resp.status_code == 400
    assert "corrupted" in resp.json()["detail"].lower()


async def test_upload_rejects_oversized_pdf_http(
    client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "1")
    get_settings.cache_clear()
    oversized = b"%PDF-1.4\n" + (b"0" * (1024 * 1024 + 50))
    resp = await client.post(
        "/api/v1/invoices/upload",
        files={"file": ("huge.pdf", oversized, "application/pdf")},
    )
    assert resp.status_code == 413
    get_settings.cache_clear()


async def test_all_invoice_sub_endpoints_and_audit_logs(
    db_session: AsyncSession,
) -> None:
    """Verify documents, preview PNG, PDF stream, extraction, validation, duplicates, vendors, and audit logs."""
    payload = {
        "vendor": {"name": "Northside Utilities"},
        "invoice": {
            "invoice_number": "NSU-401",
            "invoice_date": "2026-12-01",
            "due_date": "2026-12-20",
            "currency": "INR",
            "subtotal": 500.00,
            "tax_amount": 90.00,
            "discount_amount": 0.00,
            "other_charges": 0.00,
            "total_amount": 590.00,
        },
        "line_items": [
            {
                "description": "Utility maintenance",
                "quantity": 1,
                "unit_price": 500.00,
                "tax_rate": 18,
                "tax_amount": 90.00,
                "discount_amount": 0.00,
                "line_total": 590.00,
            }
        ],
        "taxes": [
            {
                "tax_name": "GST",
                "tax_rate": 18,
                "taxable_amount": 500.00,
                "tax_amount": 90.00,
            }
        ],
        "extraction_metadata": {"missing_fields": [], "uncertain_fields": []},
    }

    app = create_app()

    async def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_ai_extractor] = lambda: make_stub_extractor(payload)

    pdf_bytes = build_digital_pdf(
        [
            "SYNTHETIC TEST INVOICE",
            "Northside Utilities",
            "Invoice: NSU-401 Date: 2026-12-01",
            "Total: 590.00 INR",
        ]
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        up = await ac.post(
            "/api/v1/invoices/upload",
            files={"file": ("nsu_401.pdf", pdf_bytes, "application/pdf")},
        )
        assert up.status_code == 201
        inv_id = up.json()["id"]

        assert (await ac.get("/api/v1/invoices")).json()["total"] == 1
        assert (await ac.get(f"/api/v1/invoices/{inv_id}")).status_code == 200
        assert len((await ac.get(f"/api/v1/invoices/{inv_id}/documents")).json()) == 1

        preview = await ac.get(f"/api/v1/invoices/{inv_id}/documents/preview?page=1")
        assert preview.status_code == 200
        assert preview.headers["content-type"] == "image/png"

        pdf_stream = await ac.get(f"/api/v1/invoices/{inv_id}/documents/file")
        assert pdf_stream.status_code == 200
        assert pdf_stream.headers["content-type"] == "application/pdf"

        assert (await ac.get(f"/api/v1/invoices/{inv_id}/extraction")).status_code == 200
        assert (await ac.get(f"/api/v1/invoices/{inv_id}/validation")).status_code == 200
        assert (await ac.get(f"/api/v1/invoices/{inv_id}/duplicates")).status_code == 200

        # Approve to register vendor, then verify /vendors and /audit-logs
        rev = await ac.post(
            f"/api/v1/invoices/{inv_id}/review",
            json={"decision": "approved", "comments": "Verified"},
        )
        assert rev.status_code == 200
        assert (await ac.get("/api/v1/vendors")).json()["total"] == 1
        assert (await ac.get("/api/v1/audit-logs")).json()["total"] >= 3

    app.dependency_overrides.clear()
