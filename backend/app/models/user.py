"""SQLAlchemy 2.0 model for users (clerks, reviewers, admins)."""

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Enum, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, BigIntPK


class User(Base):
    """Accounts department clerk, reviewer, or administrator."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(
        Enum("admin", "clerk", "reviewer", name="user_role_enum"),
        nullable=False,
        default="clerk",
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )

    created_invoices = relationship(
        "Invoice", foreign_keys="Invoice.created_by", back_populates="creator"
    )
    reviewed_invoices = relationship(
        "Invoice", foreign_keys="Invoice.reviewed_by", back_populates="reviewer"
    )
    reviews = relationship("InvoiceReview", back_populates="reviewer")
    audit_logs = relationship("AuditLog", back_populates="user")
