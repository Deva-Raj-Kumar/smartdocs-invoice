"""PDF upload validation (extension, MIME, signature, size, page count, SHA-256)."""

from dataclasses import dataclass
import hashlib
from pathlib import Path
from typing import Optional

import pymupdf

ALLOWED_MIME_TYPES = {
    "application/pdf",
    "application/x-pdf",
    "application/acrobat",
    "applications/vnd.pdf",
    "application/octet-stream",
}


class FileValidationError(Exception):
    """Raised when an uploaded invoice file fails security or format checks."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class ValidatedPDFInfo:
    """Metadata produced after validating an uploaded PDF payload."""

    original_filename: str
    mime_type: str
    file_size: int
    page_count: int
    sha256_hash: str


def validate_pdf_upload(
    filename: Optional[str],
    content_type: Optional[str],
    data: bytes,
    max_size_bytes: int,
    max_pages: int,
) -> ValidatedPDFInfo:
    """Validate filename, MIME type, PDF signature, size, readability, and page limit."""
    safe_name = Path(filename or "").name.strip()
    if not safe_name:
        raise FileValidationError("Uploaded file must have a valid filename.", 400)

    if Path(safe_name).suffix.lower() != ".pdf":
        raise FileValidationError(
            "Unsupported file extension. Only PDF (.pdf) files are accepted.",
            415,
        )

    normalized_mime = (content_type or "application/pdf").split(";")[0].strip().lower()
    if normalized_mime and normalized_mime not in ALLOWED_MIME_TYPES:
        raise FileValidationError(
            f"Unsupported MIME type '{normalized_mime}'. Expected application/pdf.",
            415,
        )

    file_size = len(data)
    if file_size == 0:
        raise FileValidationError("Uploaded PDF file is empty.", 400)

    if file_size > max_size_bytes:
        max_mb = max_size_bytes // (1024 * 1024)
        raise FileValidationError(
            f"Uploaded PDF exceeds the maximum allowed size of {max_mb} MB.",
            413,
        )

    if not data.lstrip()[:5].startswith(b"%PDF-"):
        raise FileValidationError(
            "Invalid file signature. File does not start with a valid %PDF- header.",
            400,
        )

    try:
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            page_count = doc.page_count
            if page_count <= 0:
                raise FileValidationError("PDF document contains zero pages.", 400)
            if page_count > max_pages:
                raise FileValidationError(
                    f"PDF has {page_count} pages, exceeding the limit of {max_pages} pages.",
                    400,
                )
            # Touch the first page to verify the cross-reference table is readable.
            _ = doc.load_page(0)
    except FileValidationError:
        raise
    except Exception as exc:
        raise FileValidationError(
            f"Corrupted or unreadable PDF document: {exc}",
            400,
        ) from exc

    sha256_hash = hashlib.sha256(data).hexdigest()
    return ValidatedPDFInfo(
        original_filename=safe_name,
        mime_type="application/pdf" if normalized_mime == "application/octet-stream" else normalized_mime,
        file_size=file_size,
        page_count=page_count,
        sha256_hash=sha256_hash,
    )
