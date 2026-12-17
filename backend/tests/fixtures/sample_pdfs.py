"""Synthetic PDF generators for isolated tests (clearly separated from production code)."""

import io
from typing import Iterable

from PIL import Image, ImageDraw
import pymupdf
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas


def build_digital_pdf(lines: Iterable[str], page_count: int = 1) -> bytes:
    """Create a synthetic digital PDF with selectable text using ReportLab."""
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    lines_list = list(lines)

    for page_idx in range(page_count):
        y = 750
        if page_idx == 0:
            for line in lines_list:
                c.drawString(50, y, line)
                y -= 18
        else:
            c.drawString(50, y, f"Synthetic Test Invoice Continuation - Page {page_idx + 1}")
        c.showPage()

    c.save()
    return buffer.getvalue()


def build_scanned_image_pdf(lines: Iterable[str]) -> bytes:
    """Create a synthetic image-only PDF (no selectable text layer) for OCR testing."""
    img = Image.new("RGB", (1000, 1300), color="white")
    draw = ImageDraw.Draw(img)
    y = 60
    for line in lines:
        draw.text((50, y), line, fill="black")
        y += 32

    img_bytes = io.BytesIO()
    img.save(img_bytes, format="PNG")
    img_bytes.seek(0)

    pdf_doc = pymupdf.open()
    page = pdf_doc.new_page(width=595, height=842)
    page.insert_image(page.rect, stream=img_bytes.getvalue())
    out = pdf_doc.tobytes()
    pdf_doc.close()
    return out
