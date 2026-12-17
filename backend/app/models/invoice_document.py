"""SQLAlchemy 2.0 model for uploaded PDF invoice documents."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, BigIntPK, UnsignedBigInt


class InvoiceDocument(Base):
    """Metadata and file hash for an uploaded invoice PDF."""

    __tablename__ = "invoice_documents"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    invoice_id: Mapped[int] = mapped_column(
        UnsignedBigInt,
        ForeignKey("invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size: Mapped[int] = mapped_column(UnsignedBigInt, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    page_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    document_status: Mapped[str] = mapped_column(
        Enum(
            "uploaded",
            "processing",
            "processed",
            "failed",
            name="document_status_enum",
        ),
        nullable=False,
        default="uploaded",
    )
    uploaded_by: Mapped[Optional[int]] = mapped_column(
        UnsignedBigInt,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )

    invoice = relationship("Invoice", back_populates="documents")
    extraction_runs = relationship("ExtractionRun", back_populates="document")
