"""Application settings loaded from environment variables."""

from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Typed environment settings for Smart Invoice Verification."""

    app_name: str = Field(default="Smart Invoice Verification")
    environment: str = Field(default="development")
    database_url: str = Field(
        default="mysql+aiomysql://root:password@localhost:3306/smart_invoice_db"
    )
    google_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("GOOGLE_API_KEY", "GEMINI_API_KEY"),
    )
    gemini_model: str = Field(default="gemini-3.8-flash")
    max_upload_size_mb: int = Field(default=10, ge=1, le=50)
    max_pdf_pages: int = Field(default=20, ge=1, le=100)
    upload_directory: str = Field(default="uploads")
    frontend_origin: str = Field(default="http://localhost:3000")
    rounding_tolerance: Decimal = Field(default=Decimal("0.05"))
    tesseract_cmd: str = Field(default="")

    model_config = SettingsConfigDict(
        env_file=(str(BACKEND_DIR / ".env"), str(BACKEND_DIR.parent / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def resolved_upload_dir(self) -> Path:
        path = Path(self.upload_directory)
        if path.is_absolute():
            return path
        return BACKEND_DIR / path

    @property
    def cors_origins(self) -> List[str]:
        origins = [origin.strip() for origin in self.frontend_origin.split(",") if origin.strip()]
        if "http://127.0.0.1:3000" not in origins and "http://localhost:3000" in origins:
            origins.append("http://127.0.0.1:3000")
        return origins

    @property
    def async_database_url(self) -> str:
        """Ensure an async SQLAlchemy driver scheme is used for AsyncEngine."""
        url = self.database_url
        if url.startswith("mysql+pymysql://"):
            return url.replace("mysql+pymysql://", "mysql+aiomysql://", 1)
        if url.startswith("mysql://"):
            return url.replace("mysql://", "mysql+aiomysql://", 1)
        if url.startswith("sqlite://") and not url.startswith("sqlite+aiosqlite://"):
            return url.replace("sqlite://", "sqlite+aiosqlite://", 1)
        return url

    @property
    def sync_database_url(self) -> str:
        """Convert async driver URL into sync driver URL for Alembic migrations."""
        url = self.database_url
        if url.startswith("mysql+aiomysql://"):
            return url.replace("mysql+aiomysql://", "mysql+pymysql://", 1)
        if url.startswith("mysql://"):
            return url.replace("mysql://", "mysql+pymysql://", 1)
        if url.startswith("sqlite+aiosqlite://"):
            return url.replace("sqlite+aiosqlite://", "sqlite://", 1)
        return url


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
