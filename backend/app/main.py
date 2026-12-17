"""FastAPI application entrypoint, middleware, lifespan, and error handling."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
import logging

from fastapi import APIRouter, FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.api.dashboard_routes import router as dashboard_router
from app.api.invoice_routes import router as invoice_router
from app.api.review_routes import router as review_router
from app.api.vendor_routes import router as vendor_router
from app.core.config import get_settings
from app.database.connection import check_db_connection, engine, init_db

logger = logging.getLogger("smart_invoice")
logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Ensure upload directory exists, verify DB readiness, and dispose pool cleanly."""
    settings = get_settings()
    settings.resolved_upload_dir.mkdir(parents=True, exist_ok=True)
    try:
        await init_db()
        logger.info("Smart Invoice database tables verified.")
    except Exception as exc:
        logger.warning("Database initialization skipped or unavailable on startup: %s", exc)

    yield

    await engine.dispose()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description=(
            "AI-assisted PDF invoice extraction, deterministic validation, duplicate detection, "
            "and human-in-the-loop verification workflow. Never authorizes payments."
        ),
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={
                "detail": "Request validation failed.",
                "errors": jsonable_encoder(exc.errors()),
            },
        )

    @application.exception_handler(SQLAlchemyError)
    async def sqlalchemy_exception_handler(
        _request: Request, exc: SQLAlchemyError
    ) -> JSONResponse:
        logger.error("Database error: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": "Database operation failed or database is temporarily unavailable."},
        )

    @application.exception_handler(Exception)
    async def generic_exception_handler(
        _request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception("Unhandled error: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An unexpected internal server error occurred."},
        )

    api_v1 = APIRouter(prefix="/api/v1")

    @api_v1.get("/health", tags=["Health"])
    async def health_check() -> dict[str, object]:
        """Return API, MySQL connectivity, and Gemini configuration status."""
        db_ok = await check_db_connection()
        gemini_configured = bool(
            settings.google_api_key
            and settings.google_api_key.strip().lower()
            not in {"", "your_gemini_api_key", "your_new_gemini_api_key", "changeme", "none", "null"}
        )
        return {
            "status": "healthy" if db_ok else "degraded",
            "app_name": settings.app_name,
            "environment": settings.environment,
            "database_connected": db_ok,
            "gemini_configured": gemini_configured,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    api_v1.include_router(invoice_router)
    api_v1.include_router(vendor_router)
    api_v1.include_router(review_router)
    api_v1.include_router(dashboard_router)
    application.include_router(api_v1)

    return application


app = create_app()
