"""Tests for digital extraction, OCR fallback, Gemini unavailability, and invalid AI JSON."""

from typing import Any, Dict

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.invoice_routes import get_ai_extractor
from app.main import create_app
from app.services.ai_extraction_service import (
    GeminiInvoiceExtractor,
    GeminiUnavailableError,
)
from app.services.ocr_service import OCROutcome, OCRProcessingError
from app.services.pdf_service import PageText
from tests.conftest import StubGeminiExtractor, make_stub_extractor
from tests.fixtures.sample_pdfs import build_digital_pdf, build_scanned_image_pdf


def _clean_payload() -> Dict[str, Any]:
    return {
        "vendor": {
            "name": "ABC Technologies",
            "email": "billing@abctech.example",
            "phone": "+91-9800000000",
            "address": "100 Civic Plaza",
            "tax_registration_number": "29ABCDE1234F1Z5",
        },
        "invoice": {
            "invoice_number": "INV-2026-001",
            "invoice_date": "2026-12-10",
            "due_date": "2027-01-10",
            "currency": "INR",
            "subtotal": 10000.00,
            "tax_amount": 1800.00,
            "discount_amount": 0.00,
            "other_charges": 0.00,
            "total_amount": 11800.00,
        },
        "line_items": [
            {
                "description": "Software services",
                "quantity": 2,
                "unit_price": 5000.00,
                "tax_rate": 18,
                "tax_amount": 1800.00,
                "discount_amount": 0.00,
                "line_total": 11800.00,
            }
        ],
        "taxes": [
            {
                "tax_name": "GST",
                "tax_rate": 18,
                "taxable_amount": 10000.00,
                "tax_amount": 1800.00,
            }
        ],
        "extraction_metadata": {"missing_fields": [], "uncertain_fields": []},
    }


async def test_clean_digital_invoice_extraction(db_session: AsyncSession) -> None:
    """TEST 1: Clean digital invoice extracts vendor, number, dates, lines, and validates totals."""
    app = create_app()

    async def override_db():
        yield db_session

    app.dependency_overrides[get_ai_extractor] = lambda: make_stub_extractor(_clean_payload())
    from app.dependencies.database import get_db

    app.dependency_overrides[get_db] = override_db

    pdf_bytes = build_digital_pdf(
        [
            "SYNTHETIC TEST INVOICE",
            "ABC Technologies",
            "Invoice Number: INV-2026-001",
            "Invoice Date: 2026-12-10  Due Date: 2027-01-10",
            "Software services Qty 2 x 5000.00 = 11800.00",
            "Subtotal: 10000.00  Tax (GST 18%): 1800.00  Total: 11800.00 INR",
        ]
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        resp = await ac.post(
            "/api/v1/invoices/upload",
            files={"file": ("clean_invoice.pdf", pdf_bytes, "application/pdf")},
        )

    assert resp.status_code == 201
    data = resp.json()
    assert data["extraction_status"] == "completed"
    assert data["invoice_number"] == "INV-2026-001"
    assert data["extracted_vendor_name"] == "ABC Technologies"
    assert data["invoice_date"] == "2026-12-10"
    assert len(data["line_items"]) == 1
    assert data["total_amount"] == "11800.00"
    assert data["critical_error_count"] == 0
    assert any(
        f["field_name"] == "invoice_number" and f["confidence_label"] == "HIGH"
        for f in data["extracted_fields"]
    )
    app.dependency_overrides.clear()


async def test_scanned_invoice_triggers_ocr_fallback(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """TEST 2: Scanned image-only PDF falls back to OCR and flags uncertain fields."""
    payload = _clean_payload()
    payload["extraction_metadata"]["uncertain_fields"] = ["total_amount"]

    def fake_ocr(_path):
        text = "ABC Technologies INV-2026-001 2026-12-10 Total 11800.00 INR"
        return OCROutcome(
            pages=[PageText(page_number=1, text=text, alnum_count=len(text))],
            combined_text=text,
            total_alnum_chars=len(text),
        )

    monkeypatch.setattr("app.services.invoice_service.run_ocr_on_pdf", fake_ocr)

    app = create_app()
    from app.dependencies.database import get_db

    async def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_ai_extractor] = lambda: make_stub_extractor(payload)

    scanned_pdf = build_scanned_image_pdf(
        ["ABC Technologies", "Invoice: INV-2026-001", "Total: 11800.00 INR"]
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        resp = await ac.post(
            "/api/v1/invoices/upload",
            files={"file": ("scanned_invoice.pdf", scanned_pdf, "application/pdf")},
        )

    assert resp.status_code == 201
    data = resp.json()
    assert data["extraction_status"] == "completed"
    assert data["latest_extraction_run"]["extraction_method"] == "ocr"
    assert data["review_status"] == "under_review"
    assert any(
        r["rule_code"] == "OCR_HUMAN_VERIFICATION" for r in data["validation_results"]
    )
    assert any(
        f["field_name"] == "total_amount" and f["verification_status"] == "flagged"
        for f in data["extracted_fields"]
    )
    app.dependency_overrides.clear()


async def test_ocr_error_is_never_silently_ignored(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When scanned PDF hits missing Tesseract OCR, extraction_status records failed + error."""
    def fail_ocr(_path):
        raise OCRProcessingError("Tesseract OCR binary missing")

    monkeypatch.setattr("app.services.invoice_service.run_ocr_on_pdf", fail_ocr)

    app = create_app()
    from app.dependencies.database import get_db

    async def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    scanned_pdf = build_scanned_image_pdf(["Scanned invoice without text layer"])

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        resp = await ac.post(
            "/api/v1/invoices/upload",
            files={"file": ("scanned_missing_ocr.pdf", scanned_pdf, "application/pdf")},
        )

    assert resp.status_code == 201
    data = resp.json()
    assert data["extraction_status"] == "failed"
    assert "Tesseract OCR binary missing" in data["latest_extraction_run"]["error_message"]
    app.dependency_overrides.clear()


async def test_gemini_unavailable_records_failed_extraction(db_session: AsyncSession) -> None:
    """When Gemini is unavailable, upload persists cleanly with extraction_status='failed'."""
    def raise_unavailable(_text: str, _method: str):
        raise GeminiUnavailableError("Gemini API service unreachable")

    app = create_app()
    from app.dependencies.database import get_db

    async def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_ai_extractor] = lambda: StubGeminiExtractor(raise_unavailable)

    pdf_bytes = build_digital_pdf(["ABC Technologies Invoice INV-999 Total 500.00 INR"])
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        resp = await ac.post(
            "/api/v1/invoices/upload",
            files={"file": ("gemini_down.pdf", pdf_bytes, "application/pdf")},
        )
        stats = await ac.get("/api/v1/dashboard/stats")

    assert resp.status_code == 201
    data = resp.json()
    assert data["extraction_status"] == "failed"
    assert data["review_status"] == "pending"
    assert "unreachable" in data["latest_extraction_run"]["error_message"].lower()
    assert stats.json()["failed_extractions"] == 1
    app.dependency_overrides.clear()


async def test_invalid_ai_json_records_failed_extraction(db_session: AsyncSession) -> None:
    """Invalid JSON returned from AI fails Pydantic validation and sets failed status."""
    def return_bad_json(_text: str, _method: str):
        return GeminiInvoiceExtractor.parse_and_validate_json("{not valid json")

    app = create_app()
    from app.dependencies.database import get_db

    async def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_ai_extractor] = lambda: StubGeminiExtractor(return_bad_json)

    pdf_bytes = build_digital_pdf(["ABC Technologies Invoice INV-888 Total 500.00 INR"])
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        resp = await ac.post(
            "/api/v1/invoices/upload",
            files={"file": ("bad_ai_json.pdf", pdf_bytes, "application/pdf")},
        )

    assert resp.status_code == 201
    data = resp.json()
    assert data["extraction_status"] == "failed"
    assert "malformed json" in data["latest_extraction_run"]["error_message"].lower()
    app.dependency_overrides.clear()


def test_settings_loads_google_api_key_without_hardcoding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Settings maps GOOGLE_API_KEY into settings.google_api_key cleanly."""
    from app.core.config import get_settings

    monkeypatch.setenv("GOOGLE_API_KEY", "sample-env-key-123")
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.google_api_key == "sample-env-key-123"
    get_settings.cache_clear()


async def test_missing_or_placeholder_google_api_key_fails_clearly() -> None:
    """Missing or placeholder GOOGLE_API_KEY raises clear configuration message."""
    for bad_key in ("", "YOUR_NEW_GEMINI_API_KEY"):
        extractor = GeminiInvoiceExtractor(api_key=bad_key, model_name="gemini-3.8-flash")
        with pytest.raises(GeminiUnavailableError, match="Set GOOGLE_API_KEY"):
            await extractor.extract_from_text("Sample invoice text", "pdf_text")


async def test_invalid_api_key_error_never_leaks_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exceptions containing the API key redact the secret and report invalid key clearly."""
    secret = "fake-secret-value-xyz"

    class FakeModels:
        async def generate_content(self, **_kwargs):
            raise RuntimeError(f"400 API_KEY_INVALID for key={secret}")

    class FakeAio:
        models = FakeModels()

    class FakeClient:
        def __init__(self, api_key: str) -> None:
            self.aio = FakeAio()

    monkeypatch.setattr("app.services.ai_extraction_service.genai.Client", FakeClient)

    extractor = GeminiInvoiceExtractor(api_key=secret, model_name="gemini-3.8-flash")
    with pytest.raises(GeminiUnavailableError) as exc_info:
        await extractor.extract_from_text("Sample invoice text", "pdf_text")

    msg = str(exc_info.value)
    assert secret not in msg
    assert "rejected by the Gemini API" in msg

