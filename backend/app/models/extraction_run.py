"""SQLAlchemy 2.0 model for AI extraction execution runs."""

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, BigIntPK, UnsignedBigInt


class ExtractionRun(Base):
    """Audit record of each PDF/OCR + Gemini extraction run and raw JSON output."""

    __tablename__ = "extraction_runs"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    invoice_id: Mapped[int] = mapped_column(
        UnsignedBigInt,
        ForeignKey("invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_id: Mapped[int] = mapped_column(
        UnsignedBigInt,
        ForeignKey("invoice_documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    model_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    extraction_method: Mapped[str] = mapped_column(
        Enum("pdf_text", "ocr", "ai_vision", "hybrid", name="run_extraction_method_enum"),
        nullable=False,
    )
    raw_ai_response: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    processing_status: Mapped[str] = mapped_column(
        Enum("started", "completed", "failed", name="processing_status_enum"),
        nullable=False,
        default="started",
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    processing_time_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    invoice = relationship("Invoice", back_populates="extraction_runs")
    document = relationship("InvoiceDocument", back_populates="extraction_runs")
    fields = relationship(
        "ExtractedField",
        back_populates="extraction_run",
        cascade="all, delete-orphan",
    )
