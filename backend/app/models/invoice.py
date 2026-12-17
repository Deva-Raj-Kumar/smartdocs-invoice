"""SQLAlchemy 2.0 model for invoices."""

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import Date, DateTime, Enum, ForeignKey, Index, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, BigIntPK, UnsignedBigInt


class Invoice(Base):
    """Master invoice record matching the smart_invoice_db invoices table."""

    __tablename__ = "invoices"
    __table_args__ = (
        Index("idx_invoice_vendor_number", "vendor_id", "invoice_number"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    vendor_id: Mapped[Optional[int]] = mapped_column(
        UnsignedBigInt,
        ForeignKey("vendors.id", ondelete="SET NULL"),
        nullable=True,
    )
    invoice_number: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True, index=True
    )
    invoice_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    subtotal: Mapped[Optional[Decimal]] = mapped_column(Numeric(15, 2), nullable=True)
    tax_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(15, 2), nullable=True)
    discount_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(15, 2), nullable=True)
    other_charges: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(15, 2), nullable=True, default=Decimal("0.00")
    )
    total_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(15, 2), nullable=True)
    extracted_vendor_name: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True
    )
    extraction_status: Mapped[str] = mapped_column(
        Enum("pending", "processing", "completed", "failed", name="extraction_status_enum"),
        nullable=False,
        default="pending",
    )
    review_status: Mapped[str] = mapped_column(
        Enum(
            "pending",
            "ready_for_review",
            "under_review",
            "approved",
            "rejected",
            "on_hold",
            name="review_status_enum",
        ),
        nullable=False,
        default="pending",
        index=True,
    )
    created_by: Mapped[Optional[int]] = mapped_column(
        UnsignedBigInt,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_by: Mapped[Optional[int]] = mapped_column(
        UnsignedBigInt,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        index=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )

    vendor = relationship("Vendor", back_populates="invoices")
    creator = relationship(
        "User", foreign_keys=[created_by], back_populates="created_invoices"
    )
    reviewer = relationship(
        "User", foreign_keys=[reviewed_by], back_populates="reviewed_invoices"
    )
    documents = relationship(
        "InvoiceDocument",
        back_populates="invoice",
        cascade="all, delete-orphan",
    )
    line_items = relationship(
        "InvoiceLineItem",
        back_populates="invoice",
        cascade="all, delete-orphan",
        order_by="InvoiceLineItem.line_number",
    )
    taxes = relationship(
        "InvoiceTax",
        back_populates="invoice",
        cascade="all, delete-orphan",
    )
    extraction_runs = relationship(
        "ExtractionRun",
        back_populates="invoice",
        cascade="all, delete-orphan",
    )
    validation_results = relationship(
        "ValidationResult",
        back_populates="invoice",
        cascade="all, delete-orphan",
    )
    reviews = relationship(
        "InvoiceReview",
        back_populates="invoice",
        cascade="all, delete-orphan",
    )
    audit_logs = relationship("AuditLog", back_populates="invoice")
