"""Shared async SQLite database, upload folder, and FastAPI AsyncClient test fixtures."""

from collections.abc import AsyncGenerator
import json
from pathlib import Path
from typing import Any, Callable, Dict

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.invoice_routes import get_ai_extractor
from app.core.config import get_settings
from app.database.base import Base
from app.dependencies.database import get_db
from app.main import create_app
import app.models  # noqa: F401
from app.services.ai_extraction_service import (
    AIExtractionResult,
    GeminiInvoiceExtractor,
)


class StubGeminiExtractor(GeminiInvoiceExtractor):
    """Deterministic test extractor returning controlled AI JSON or raising errors."""

    def __init__(self, handler: Callable[[str, str], AIExtractionResult]) -> None:
        super().__init__(api_key="test-key", model_name="gemini-3.8-flash")
        self._handler = handler

    async def extract_from_text(
        self,
        document_text: str,
        extraction_method: str,
    ) -> AIExtractionResult:
        return self._handler(document_text, extraction_method)


def make_stub_extractor(payload_dict: Dict[str, Any]) -> StubGeminiExtractor:
    """Create a StubGeminiExtractor returning validated structured JSON from a dict."""
    raw_str = json.dumps(payload_dict)

    def _handler(_text: str, _method: str) -> AIExtractionResult:
        return GeminiInvoiceExtractor.parse_and_validate_json(
            raw_str,
            provider="gemini_mock",
            model_name="gemini-2.5-flash",
        )

    return StubGeminiExtractor(_handler)


@pytest.fixture()
async def db_session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncGenerator[AsyncSession, None]:
    """Provide a fresh isolated SQLite async database and upload dir per test."""
    db_path = tmp_path / "test_smart_invoice.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path}")
    monkeypatch.setenv("UPLOAD_DIRECTORY", str(upload_dir))
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    get_settings.cache_clear()

    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}")
    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autocommit=False,
        autoflush=False,
    )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session_factory() as session:
        yield session

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()
    get_settings.cache_clear()


@pytest.fixture()
async def client(
    db_session: AsyncSession,
) -> AsyncGenerator[httpx.AsyncClient, None]:
    """Provide an HTTPX AsyncClient wired to FastAPI with isolated DB session."""
    app = create_app()

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac

    app.dependency_overrides.clear()
