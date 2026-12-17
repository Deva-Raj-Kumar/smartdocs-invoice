"""Tests for conservative duplicate detection and human resolution."""

from typing import Any, Dict

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.invoice_routes import get_ai_extractor
from app.dependencies.database import get_db
from app.main import create_app
from tests.conftest import make_stub_extractor
from tests.fixtures.sample_pdfs import build_digital_pdf


def _invoice_payload(vendor_name: str, inv_num: str) -> Dict[str, Any]:
    return {
        "vendor": {"name": vendor_name},
        "invoice": {
            "invoice_number": inv_num,
            "invoice_date": "2026-12-05",
            "due_date": "2027-01-05",
            "currency": "INR",
            "subtotal": 2000.00,
            "tax_amount": 360.00,
            "discount_amount": 0.00,
            "other_charges": 0.00,
            "total_amount": 2360.00,
        },
        "line_items": [
            {
                "description": "Road Maintenance",
                "quantity": 1,
                "unit_price": 2000.00,
                "tax_rate": 18,
                "tax_amount": 360.00,
                "discount_amount": 0.00,
                "line_total": 2360.00,
            }
        ],
        "taxes": [
            {
                "tax_name": "GST",
                "tax_rate": 18,
                "taxable_amount": 2000.00,
                "tax_amount": 360.00,
            }
        ],
        "extraction_metadata": {"missing_fields": [], "uncertain_fields": []},
    }


async def test_duplicate_invoice_detection_and_resolution(db_session: AsyncSession) -> None:
    """TEST 5: Duplicate invoice triggers warning, blocks approval, and supports resolution."""
    app = create_app()

    async def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_ai_extractor] = lambda: make_stub_extractor(
        _invoice_payload("Metro Civil Works Pvt Ltd", "INV-5001")
    )

    pdf_one = build_digital_pdf(
        ["SYNTHETIC INVOICE", "Metro Civil Works Pvt Ltd", "Invoice: INV-5001", "Total 2360.00 INR"]
    )
    pdf_two = build_digital_pdf(
        ["SYNTHETIC INVOICE", "Metro Civil Works Limited", "Invoice: inv 5001", "Total 2360.00 INR"]
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        r1 = await ac.post(
            "/api/v1/invoices/upload",
            files={"file": ("metro_1.pdf", pdf_one, "application/pdf")},
        )
        assert r1.status_code == 201
        assert r1.json()["extraction_status"] == "completed"

        r2 = await ac.post(
            "/api/v1/invoices/upload",
            files={"file": ("metro_2.pdf", pdf_two, "application/pdf")},
        )
        assert r2.status_code == 201
        inv2 = r2.json()
        assert inv2["extraction_status"] == "completed"
        assert inv2["duplicate_count"] >= 1
        assert inv2["has_pending_duplicates"] is True
        assert inv2["review_status"] == "under_review"

        dup_id = inv2["duplicate_matches"][0]["id"]

        # Cannot approve while duplicate is pending
        blocked = await ac.post(
            f"/api/v1/invoices/{inv2['id']}/review",
            json={"decision": "approved"},
        )
        assert blocked.status_code == 400

        # Dismiss duplicate as false alarm, then approve
        res = await ac.post(
            f"/api/v1/duplicates/{dup_id}/resolve",
            json={"resolution": "not_duplicate", "comments": "Verified separate shipment"},
        )
        assert res.status_code == 200
        assert res.json()["review_status"] == "not_duplicate"

        approved = await ac.post(
            f"/api/v1/invoices/{inv2['id']}/review",
            json={"decision": "approved", "comments": "Duplicate dismissed, verified ok"},
        )
        assert approved.status_code == 200
        assert approved.json()["review_status"] == "approved"

    app.dependency_overrides.clear()


async def test_same_invoice_number_different_vendors_not_duplicate(
    db_session: AsyncSession,
) -> None:
    """Identical invoice numbers from unrelated vendors must NOT trigger false duplicates."""
    app = create_app()

    async def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        app.dependency_overrides[get_ai_extractor] = lambda: make_stub_extractor(
            _invoice_payload("Alpha Engineering Services", "INV-001")
        )
        pdf_a = build_digital_pdf(["Alpha Engineering Services", "INV-001", "Total 2360.00"])
        r_a = await ac.post(
            "/api/v1/invoices/upload",
            files={"file": ("alpha.pdf", pdf_a, "application/pdf")},
        )
        assert r_a.status_code == 201

        app.dependency_overrides[get_ai_extractor] = lambda: make_stub_extractor(
            _invoice_payload("Zeta Water Utilities", "INV-001")
        )
        pdf_b = build_digital_pdf(["Zeta Water Utilities", "INV-001", "Total 2360.00"])
        r_b = await ac.post(
            "/api/v1/invoices/upload",
            files={"file": ("zeta.pdf", pdf_b, "application/pdf")},
        )
        assert r_b.status_code == 201
        assert r_b.json()["duplicate_count"] == 0

    app.dependency_overrides.clear()
