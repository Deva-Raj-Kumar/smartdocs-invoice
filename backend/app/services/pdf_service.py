"""PDF text extraction and page rendering using PyMuPDF (fitz)."""

from dataclasses import dataclass
from pathlib import Path
import re
from typing import List

import pymupdf


@dataclass(frozen=True)
class PageText:
    """Extracted text and metrics for a single PDF page (1-indexed)."""

    page_number: int
    text: str
    alnum_count: int


@dataclass(frozen=True)
class PDFExtractionOutcome:
    """Aggregated text extracted via PyMuPDF across all pages."""

    pages: List[PageText]
    combined_text: str
    total_alnum_chars: int
    needs_ocr: bool


class PDFProcessingError(Exception):
    """Raised when PyMuPDF fails to read or render a PDF document."""


MIN_ALNUM_CHARS_PER_DOC = 20
MIN_ALNUM_WITH_IMAGES = 80


def extract_pdf_text(file_path: Path) -> PDFExtractionOutcome:
    """Extract text page-by-page with PyMuPDF and flag whether OCR fallback is needed."""
    try:
        pages: List[PageText] = []
        total_alnum = 0
        blank_pages = 0
        has_embedded_images = False

        with pymupdf.open(file_path) as doc:
            for idx in range(doc.page_count):
                page = doc.load_page(idx)
                text = page.get_text("text") or ""
                alnum_count = len(re.findall(r"[A-Za-z0-9]", text))
                total_alnum += alnum_count
                if len(page.get_images()) > 0:
                    has_embedded_images = True
                if alnum_count < 15:
                    blank_pages += 1
                pages.append(
                    PageText(
                        page_number=idx + 1,
                        text=text.strip(),
                        alnum_count=alnum_count,
                    )
                )

        combined_text = "\n\n".join(
            f"[Page {p.page_number}]\n{p.text}" for p in pages if p.text
        )
        # Trigger OCR when text layer is empty/sparse or when image pages lack sufficient text.
        needs_ocr = (
            total_alnum < MIN_ALNUM_CHARS_PER_DOC
            or (has_embedded_images and total_alnum < MIN_ALNUM_WITH_IMAGES)
            or (len(pages) > 0 and blank_pages == len(pages))
        )
        return PDFExtractionOutcome(
            pages=pages,
            combined_text=combined_text,
            total_alnum_chars=total_alnum,
            needs_ocr=needs_ocr,
        )
    except Exception as exc:
        raise PDFProcessingError(f"Failed to read PDF with PyMuPDF: {exc}") from exc


def render_pdf_page_png(file_path: Path, page_number: int = 1, dpi: int = 160) -> bytes:
    """Render a 1-indexed PDF page to PNG bytes for frontend preview or OCR."""
    try:
        with pymupdf.open(file_path) as doc:
            if page_number < 1 or page_number > doc.page_count:
                raise PDFProcessingError(
                    f"Page {page_number} out of range (1..{doc.page_count})."
                )
            page = doc.load_page(page_number - 1)
            pix = page.get_pixmap(dpi=dpi, alpha=False)
            return pix.tobytes("png")
    except PDFProcessingError:
        raise
    except Exception as exc:
        raise PDFProcessingError(f"Failed to render PDF page {page_number}: {exc}") from exc
