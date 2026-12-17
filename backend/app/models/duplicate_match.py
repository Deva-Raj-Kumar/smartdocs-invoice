"""SQLAlchemy 2.0 model for candidate duplicate invoice matches."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Numeric,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, BigIntPK, UnsignedBigInt


class DuplicateMatch(Base):
    """Conservative duplicate candidate linking two distinct invoices."""

    __tablename__ = "duplicate_matches"
    __table_args__ = (
        UniqueConstraint(
            "invoice_id",
            "matched_invoice_id",
            "match_type",
            name="uq_duplicate_pair",
        ),
        CheckConstraint(
            "invoice_id != matched_invoice_id",
            name="chk_different_invoices",
        ),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    invoice_id: Mapped[int] = mapped_column(
        UnsignedBigInt,
        ForeignKey("invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    matched_invoice_id: Mapped[int] = mapped_column(
        UnsignedBigInt,
        ForeignKey("invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    match_type: Mapped[str] = mapped_column(
        Enum(
            "exact_file",
            "same_vendor_invoice",
            "similar_invoice",
            name="duplicate_match_type_enum",
        ),
        nullable=False,
    )
    similarity_score: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(5, 2), nullable=True
    )
    review_status: Mapped[str] = mapped_column(
        Enum(
            "pending",
            "confirmed_duplicate",
            "not_duplicate",
            name="duplicate_review_status_enum",
        ),
        nullable=False,
        default="pending",
    )
    reviewed_by: Mapped[Optional[int]] = mapped_column(
        UnsignedBigInt,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )

    invoice = relationship("Invoice", foreign_keys=[invoice_id])
    matched_invoice = relationship("Invoice", foreign_keys=[matched_invoice_id])
