"""Tests for deterministic validation rules, field edits, and review blocking."""

from typing import Any, Dict

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.invoice_routes import get_ai_extractor
from app.dependencies.database import get_db
from app.main import create_app
from tests.conftest import make_stub_extractor
from tests.fixtures.sample_pdfs import build_digital_pdf


def _base_payload() -> Dict[str, Any]:
    return {
        "vendor": {"name": "Civic Supplies Ltd"},
        "invoice": {
            "invoice_number": "INV-2026-100",
            "invoice_date": "2026-12-01",
            "due_date": "2026-12-30",
            "currency": "INR",
            "subtotal": 1000.00,
            "tax_amount": 180.00,
            "discount_amount": 0.00,
            "other_charges": 0.00,
            "total_amount": 1180.00,
        },
        "line_items": [
            {
                "description": "Office Paper",
                "quantity": 10,
                "unit_price": 100.00,
                "tax_rate": 18,
                "tax_amount": 180.00,
                "discount_amount": 0.00,
                "line_total": 1180.00,
            }
        ],
        "taxes": [
            {
                "tax_name": "GST",
                "tax_rate": 18,
                "taxable_amount": 1000.00,
                "tax_amount": 180.00,
            }
        ],
        "extraction_metadata": {"missing_fields": [], "uncertain_fields": []},
    }


async def test_missing_invoice_number_requires_human_review(db_session: AsyncSession) -> None:
    """TEST 3: Missing invoice_number triggers critical validation and blocks approval until corrected."""
    payload = _base_payload()
    payload["invoice"]["invoice_number"] = None

    app = create_app()

    async def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_ai_extractor] = lambda: make_stub_extractor(payload)

    pdf_bytes = build_digital_pdf(
        [
            "SYNTHETIC TEST INVOICE",
            "Vendor: Civic Supplies Ltd",
            "Date: 2026-12-01  Due Date: 2026-12-30",
            "Office Paper Qty 10 Total 1180.00 INR",
        ]
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        up = await ac.post(
            "/api/v1/invoices/upload",
            files={"file": ("missing_num.pdf", pdf_bytes, "application/pdf")},
        )
        inv = up.json()
        assert inv["extraction_status"] == "completed"
        assert inv["review_status"] == "pending"
        assert inv["critical_error_count"] >= 1
        assert any(
            v["rule_code"] == "REQ_INVOICE_NUMBER" and v["validation_status"] == "failed"
            for v in inv["validation_results"]
        )

        # Attempting to approve with critical missing field must fail
        bad_rev = await ac.post(
            f"/api/v1/invoices/{inv['id']}/review",
            json={"decision": "approved", "comments": "Trying to approve early"},
        )
        assert bad_rev.status_code == 400

        # Clerk fills in the missing invoice_number; original_value stays None
        patched = await ac.patch(
            f"/api/v1/invoices/{inv['id']}/fields",
            json={
                "corrections": [
                    {
                        "field_name": "invoice_number",
                        "corrected_value": "INV-FIXED-100",
                        "verify": True,
                    }
                ]
            },
        )
        assert patched.status_code == 200
        patched_data = patched.json()
        assert patched_data["invoice_number"] == "INV-FIXED-100"
        assert patched_data["critical_error_count"] == 0
        inv_num_field = next(
            f for f in patched_data["extracted_fields"] if f["field_name"] == "invoice_number"
        )
        assert inv_num_field["extracted_value"] is None
        assert inv_num_field["corrected_value"] == "INV-FIXED-100"

        # Now human reviewer can approve workflow status
        ok_rev = await ac.post(
            f"/api/v1/invoices/{inv['id']}/review",
            json={"decision": "approved", "comments": "Verified by clerk"},
        )
        assert ok_rev.status_code == 200
        assert ok_rev.json()["review_status"] == "approved"

    app.dependency_overrides.clear()


async def test_incorrect_invoice_total_blocks_ready_for_review(db_session: AsyncSession) -> None:
    """TEST 4: Arithmetic total mismatch flags critical failure and prevents ready_for_review."""
    payload = _base_payload()
    payload["invoice"]["total_amount"] = 1500.00  # Expected 1180.00

    app = create_app()

    async def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_ai_extractor] = lambda: make_stub_extractor(payload)

    pdf_bytes = build_digital_pdf(
        [
            "SYNTHETIC TEST INVOICE",
            "Vendor: Civic Supplies Ltd",
            "Invoice Number: INV-2026-100",
            "Subtotal 1000.00 Tax 180.00 Total 1500.00 INR",
        ]
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        resp = await ac.post(
            "/api/v1/invoices/upload",
            files={"file": ("mismatch_total.pdf", pdf_bytes, "application/pdf")},
        )

    assert resp.status_code == 201
    data = resp.json()
    assert data["extraction_status"] == "completed"
    assert data["review_status"] == "pending"
    assert any(
        v["rule_code"] == "FIN_TOTAL_MISMATCH" and v["validation_status"] == "failed"
        for v in data["validation_results"]
    )
    app.dependency_overrides.clear()


async def test_invalid_dates_and_negative_quantity_detected(db_session: AsyncSession) -> None:
    """Due date before invoice date and negative line quantity trigger validation failures."""
    payload = _base_payload()
    payload["invoice"]["invoice_date"] = "2026-12-15"
    payload["invoice"]["due_date"] = "2026-12-01"
    payload["line_items"][0]["quantity"] = -2

    app = create_app()

    async def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_ai_extractor] = lambda: make_stub_extractor(payload)

    pdf_bytes = build_digital_pdf(
        [
            "SYNTHETIC TEST INVOICE",
            "Vendor: Civic Supplies Ltd",
            "Invoice Number: INV-2026-100",
            "Invoice Date: 2026-12-15  Due Date: 2026-12-01",
            "Office Paper Qty -2 Total 1180.00 INR",
        ]
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        resp = await ac.post(
            "/api/v1/invoices/upload",
            files={"file": ("bad_dates_qty.pdf", pdf_bytes, "application/pdf")},
        )

    assert resp.status_code == 201
    assert resp.json()["extraction_status"] == "completed"
    codes = {
        v["rule_code"]
        for v in resp.json()["validation_results"]
        if v["validation_status"] == "failed"
    }
    assert "DATE_DUE_BEFORE_INVOICE" in codes
    assert "LINE_NEGATIVE_OR_ZERO_QTY" in codes
    app.dependency_overrides.clear()
