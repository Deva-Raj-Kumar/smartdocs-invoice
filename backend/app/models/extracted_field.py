"""SQLAlchemy 2.0 model for field-level extraction evidence and corrections."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, BigIntPK, UnsignedBigInt


class ExtractedField(Base):
    """Stores original AI extraction, evidence snippet, confidence score, and clerk edits."""

    __tablename__ = "extracted_fields"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    extraction_run_id: Mapped[int] = mapped_column(
        UnsignedBigInt,
        ForeignKey("extraction_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    field_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    extracted_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    normalized_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    confidence_score: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(5, 2), nullable=True
    )
    source_page: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    verification_status: Mapped[str] = mapped_column(
        Enum(
            "unverified",
            "verified",
            "corrected",
            "flagged",
            name="verification_status_enum",
        ),
        nullable=False,
        default="unverified",
    )
    corrected_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    verified_by: Mapped[Optional[int]] = mapped_column(
        UnsignedBigInt,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    verified_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )

    extraction_run = relationship("ExtractionRun", back_populates="fields")
