"""SQLAlchemy 2.0 model for human invoice review decisions."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, Enum, ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, BigIntPK, UnsignedBigInt


class InvoiceReview(Base):
    """Records every human workflow decision (never a payment authorization)."""

    __tablename__ = "invoice_reviews"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    invoice_id: Mapped[int] = mapped_column(
        UnsignedBigInt,
        ForeignKey("invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reviewer_id: Mapped[int] = mapped_column(
        UnsignedBigInt,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    decision: Mapped[str] = mapped_column(
        Enum(
            "approved",
            "rejected",
            "on_hold",
            "correction_requested",
            name="review_decision_enum",
        ),
        nullable=False,
    )
    comments: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )

    invoice = relationship("Invoice", back_populates="reviews")
    reviewer = relationship("User", back_populates="reviews")
