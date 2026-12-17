"""Structured invoice extraction service powered by the Google Gemini API."""

from dataclasses import dataclass
import json
from typing import Any, Dict, Optional

from google import genai
from google.genai import types
from pydantic import ValidationError

from app.core.config import get_settings
from app.schemas.extraction import AIExtractionPayload


class AIExtractionError(Exception):
    """Base error for AI extraction failures."""


class GeminiUnavailableError(AIExtractionError):
    """Raised when the Gemini API key is missing/invalid or the API cannot be reached."""


class InvalidAIResponseError(AIExtractionError):
    """Raised when Gemini output is not valid JSON matching AIExtractionPayload."""


@dataclass(frozen=True)
class AIExtractionResult:
    """Validated structured extraction payload alongside raw response metadata."""

    payload: AIExtractionPayload
    raw_json: Dict[str, Any]
    provider: str
    model_name: str


_PLACEHOLDER_KEYS = {
    "",
    "your_gemini_api_key",
    "your_new_gemini_api_key",
    "changeme",
    "none",
    "null",
}

_SYSTEM_INSTRUCTIONS = (
    "You are an accounts-payable invoice extraction assistant for a city council. "
    "Extract only facts directly supported by the provided invoice text. "
    "Never invent missing values or fabricate totals; return null for any field not present. "
    "List any expected fields (vendor name, invoice number, invoice date, due date, currency, "
    "subtotal, tax amount, total amount) that are absent in extraction_metadata.missing_fields, "
    "and list any ambiguous or OCR-garbled fields in extraction_metadata.uncertain_fields. "
    "Format dates as YYYY-MM-DD when unambiguous."
)


class GeminiInvoiceExtractor:
    """Async wrapper around the google-genai SDK returning validated Pydantic schemas."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model_name: Optional[str] = None,
    ) -> None:
        settings = get_settings()
        self.api_key = (api_key if api_key is not None else settings.google_api_key).strip()
        resolved_model = (model_name if model_name is not None else settings.gemini_model).strip()
        if not resolved_model or resolved_model in {
            "your_supported_gemini_model",
            "YOUR_SUPPORTED_GEMINI_MODEL",
        }:
            resolved_model = "gemini-3.8-flash"
        self.model_name = resolved_model

    def _redact_secret(self, text: str) -> str:
        """Ensure the configured API key can never leak into error messages or logs."""
        if self.api_key and self.api_key in text:
            return text.replace(self.api_key, "[REDACTED]")
        return text

    def ensure_configured(self) -> None:
        """Verify that a non-placeholder Google Gemini API key is configured."""
        if self.api_key.lower() in _PLACEHOLDER_KEYS:
            raise GeminiUnavailableError(
                "Gemini API key is not configured. Set GOOGLE_API_KEY in backend/.env."
            )

    async def extract_from_text(
        self,
        document_text: str,
        extraction_method: str,
    ) -> AIExtractionResult:
        """Send extracted PDF/OCR text to Gemini and validate structured JSON via Pydantic."""
        if not document_text or not document_text.strip():
            raise InvalidAIResponseError(
                "Cannot run AI extraction because document text is empty."
            )

        self.ensure_configured()

        prompt = (
            f"Extraction source method: {extraction_method}.\n"
            "Extract all vendor details, invoice header amounts/dates, line items, and tax rows "
            "from the following invoice document text:\n\n"
            f"--- INVOICE TEXT START ---\n{document_text[:60000]}\n--- INVOICE TEXT END ---"
        )

        try:
            client = genai.Client(api_key=self.api_key)
            response = await client.aio.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=_SYSTEM_INSTRUCTIONS,
                    response_mime_type="application/json",
                    response_json_schema=AIExtractionPayload.model_json_schema(),
                ),
            )
        except GeminiUnavailableError:
            raise
        except Exception as exc:
            safe_detail = self._redact_secret(str(exc))
            lowered = safe_detail.lower()
            if (
                "api_key_invalid" in lowered
                or "api key not valid" in lowered
                or "permission_denied" in lowered
                or "401" in lowered
                or "403" in lowered
            ):
                raise GeminiUnavailableError(
                    "Configured GOOGLE_API_KEY was rejected by the Gemini API. "
                    "Verify or rotate your key in backend/.env."
                ) from exc
            raise GeminiUnavailableError(
                f"Gemini API request failed or service is unavailable: {safe_detail}"
            ) from exc

        raw_text = getattr(response, "text", None) or ""
        if not raw_text.strip():
            raise InvalidAIResponseError("Gemini returned an empty response payload.")

        return self.parse_and_validate_json(raw_text, provider="gemini", model_name=self.model_name)

    @staticmethod
    def parse_and_validate_json(
        raw_text: str,
        provider: str = "gemini",
        model_name: str = "gemini-3.8-flash",
    ) -> AIExtractionResult:
        """Parse raw JSON text and validate against AIExtractionPayload."""
        try:
            raw_dict = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise InvalidAIResponseError(
                f"AI extraction returned malformed JSON: {exc}"
            ) from exc

        if not isinstance(raw_dict, dict):
            raise InvalidAIResponseError("AI extraction JSON root must be an object.")

        try:
            payload = AIExtractionPayload.model_validate(raw_dict)
        except ValidationError as exc:
            raise InvalidAIResponseError(
                f"AI JSON failed Pydantic schema validation: {exc}"
            ) from exc

        return AIExtractionResult(
            payload=payload,
            raw_json=raw_dict,
            provider=provider,
            model_name=model_name,
        )
