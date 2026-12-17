"""Tesseract OCR fallback service with Pillow image preprocessing."""

from dataclasses import dataclass
import io
from pathlib import Path
import re
from typing import List, Optional

import pymupdf
from PIL import Image, ImageFilter, ImageOps
import pytesseract

from app.core.config import get_settings
from app.services.pdf_service import PageText


class OCRProcessingError(Exception):
    """Raised when Tesseract OCR is unavailable or fails during page recognition."""


@dataclass(frozen=True)
class OCROutcome:
    """OCR recognition output across PDF pages."""

    pages: List[PageText]
    combined_text: str
    total_alnum_chars: int


def preprocess_image_for_ocr(image: Image.Image) -> Image.Image:
    """Convert image to enhanced grayscale to improve Tesseract OCR legibility."""
    gray = ImageOps.grayscale(image)
    contrasted = ImageOps.autocontrast(gray)
    sharpened = contrasted.filter(ImageFilter.SHARPEN)
    return sharpened


def run_ocr_on_pdf(
    file_path: Path,
    tesseract_cmd: Optional[str] = None,
    dpi: int = 220,
) -> OCROutcome:
    """Render PDF pages with PyMuPDF and extract text via Tesseract OCR."""
    settings = get_settings()
    configured_cmd = (tesseract_cmd or settings.tesseract_cmd or "").strip()
    if configured_cmd:
        pytesseract.pytesseract.tesseract_cmd = configured_cmd

    pages: List[PageText] = []
    total_alnum = 0

    try:
        with pymupdf.open(file_path) as doc:
            for idx in range(doc.page_count):
                page = doc.load_page(idx)
                pix = page.get_pixmap(dpi=dpi, alpha=False)
                raw_img = Image.open(io.BytesIO(pix.tobytes("png")))
                processed_img = preprocess_image_for_ocr(raw_img)
                text = pytesseract.image_to_string(processed_img) or ""
                cleaned = text.strip()
                alnum_count = len(re.findall(r"[A-Za-z0-9]", cleaned))
                total_alnum += alnum_count
                pages.append(
                    PageText(
                        page_number=idx + 1,
                        text=cleaned,
                        alnum_count=alnum_count,
                    )
                )
    except pytesseract.TesseractNotFoundError as exc:
        raise OCRProcessingError(
            "Tesseract OCR executable was not found on PATH or TESSERACT_CMD. "
            "Install Tesseract OCR to process scanned PDFs."
        ) from exc
    except Exception as exc:
        raise OCRProcessingError(f"Tesseract OCR failed on scanned PDF: {exc}") from exc

    combined_text = "\n\n".join(
        f"[Page {p.page_number} OCR]\n{p.text}" for p in pages if p.text
    )
    return OCROutcome(
        pages=pages,
        combined_text=combined_text,
        total_alnum_chars=total_alnum,
    )
