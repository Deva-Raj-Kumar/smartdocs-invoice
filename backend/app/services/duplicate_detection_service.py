"""Conservative duplicate invoice detection service."""

from datetime import timedelta
from decimal import Decimal
from typing import List, Optional, Tuple

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.duplicate_match import DuplicateMatch
from app.models.invoice import Invoice
from app.models.invoice_document import InvoiceDocument
from app.models.vendor import Vendor
from app.utils.normalization import (
    normalize_invoice_number,
    normalize_vendor_name,
    vendor_name_similarity,
)


async def detect_and_store_duplicates(
    db: AsyncSession,
    invoice: Invoice,
    file_hash: str,
) -> List[DuplicateMatch]:
    """Detect candidate duplicates conservatively and persist unique canonical pairs.

    Rules:
    1. Exact SHA-256 file hash match -> 'exact_file' (100.00)
    2. Same vendor + normalized invoice number -> 'same_vendor_invoice' (95.00)
    3. Similar vendor name (>= 0.80) + same normalized invoice number -> 'similar_invoice' (85.00)
    4. Optional supporting evidence: similar vendor (>= 0.70) + near amount (<= 1%) + date (±7 days)
    """
    candidates: List[Tuple[int, str, Decimal]] = []

    # Rule 1: Exact SHA-256 file hash match against other invoices
    hash_stmt = (
        select(InvoiceDocument.invoice_id)
        .where(
            InvoiceDocument.sha256_hash == file_hash,
            InvoiceDocument.invoice_id != invoice.id,
        )
        .distinct()
    )
    exact_hash_ids = (await db.execute(hash_stmt)).scalars().all()
    for other_id in exact_hash_ids:
        candidates.append((other_id, "exact_file", Decimal("100.00")))

    # Fetch other invoices + vendors for rules 2, 3, and 4
    other_stmt = (
        select(Invoice, Vendor)
        .outerjoin(Vendor, Invoice.vendor_id == Vendor.id)
        .where(Invoice.id != invoice.id)
    )
    other_rows = (await db.execute(other_stmt)).all()

    current_norm_num = normalize_invoice_number(invoice.invoice_number)
    current_vendor_name = invoice.extracted_vendor_name or ""
    if invoice.vendor_id is not None:
        current_vendor = await db.get(Vendor, invoice.vendor_id)
        if current_vendor is not None:
            current_vendor_name = current_vendor.vendor_name
    current_norm_vendor = normalize_vendor_name(current_vendor_name)

    for other_inv, other_vendor in other_rows:
        other_vendor_name = (
            other_vendor.vendor_name if other_vendor else other_inv.extracted_vendor_name
        ) or ""
        other_norm_vendor = (
            other_vendor.normalized_name
            if other_vendor
            else normalize_vendor_name(other_vendor_name)
        )
        other_norm_num = normalize_invoice_number(other_inv.invoice_number)

        same_vendor_id = (
            invoice.vendor_id is not None
            and other_inv.vendor_id is not None
            and invoice.vendor_id == other_inv.vendor_id
        )
        same_norm_vendor = bool(
            current_norm_vendor and other_norm_vendor and current_norm_vendor == other_norm_vendor
        )
        name_sim = vendor_name_similarity(current_vendor_name, other_vendor_name)

        # Rule 2 & Rule 3 require matching normalized invoice number + same/similar vendor.
        if current_norm_num and other_norm_num and current_norm_num == other_norm_num:
            if same_vendor_id or same_norm_vendor:
                candidates.append((other_inv.id, "same_vendor_invoice", Decimal("95.00")))
                continue
            if name_sim >= 0.80:
                score = Decimal(str(round(name_sim * 100, 2)))
                candidates.append((other_inv.id, "similar_invoice", score))
                continue
            # Different vendor with same invoice number is explicitly allowed and NOT flagged.

        # Rule 4: Supporting amount + date + similar vendor heuristic (conservative)
        if (
            (same_vendor_id or name_sim >= 0.70)
            and invoice.total_amount is not None
            and other_inv.total_amount is not None
            and invoice.invoice_date is not None
            and other_inv.invoice_date is not None
        ):
            amt_a = invoice.total_amount
            amt_b = other_inv.total_amount
            if amt_b > Decimal("0"):
                pct_diff = abs(amt_a - amt_b) / amt_b
                days_diff = abs((invoice.invoice_date - other_inv.invoice_date).days)
                if pct_diff <= Decimal("0.01") and days_diff <= 7:
                    candidates.append((other_inv.id, "similar_invoice", Decimal("72.00")))

    created_matches: List[DuplicateMatch] = []
    seen_in_batch = set()

    for other_id, match_type, score in candidates:
        if other_id == invoice.id:
            continue
        batch_key = (min(invoice.id, other_id), max(invoice.id, other_id), match_type)
        if batch_key in seen_in_batch:
            continue
        seen_in_batch.add(batch_key)

        # Check both directions so reversed pairs are never inserted twice.
        existing_stmt = select(DuplicateMatch).where(
            DuplicateMatch.match_type == match_type,
            or_(
                and_(
                    DuplicateMatch.invoice_id == invoice.id,
                    DuplicateMatch.matched_invoice_id == other_id,
                ),
                and_(
                    DuplicateMatch.invoice_id == other_id,
                    DuplicateMatch.matched_invoice_id == invoice.id,
                ),
            ),
        )
        existing = (await db.execute(existing_stmt)).scalar_one_or_none()
        if existing is not None:
            continue

        match = DuplicateMatch(
            invoice_id=invoice.id,
            matched_invoice_id=other_id,
            match_type=match_type,
            similarity_score=score,
            review_status="pending",
        )
        db.add(match)
        created_matches.append(match)

    if created_matches:
        await db.flush()
    return created_matches
