"""PDF receipts read as page images, with pypdfium2 and Pillow.

PDFium is not thread-safe: call render_pages from one thread only (the async endpoint's event loop).
"""
from __future__ import annotations

import io

from PIL import Image
from pypdfium2 import PdfDocument, PdfiumError

MAX_PAGES = 3
SCALE = 2.0  # 144 dpi: a PDF point is 1/72 inch

_CANNOT_OPEN = ("Can't open this PDF: it is damaged or password-protected. "
                "Save or screenshot the receipt as an image and upload that.")


class PdfError(ValueError):
    """The PDF cannot be read. The message is shown to the user."""


def is_pdf(data: bytes) -> bool:
    return b"%PDF-" in data[:1024]


def render_pages(data: bytes, max_pages: int = MAX_PAGES, scale: float = SCALE) -> list[Image.Image]:
    """Pages 1 to max_pages, in order, each rendered at scale and converted to RGB."""
    try:
        document = PdfDocument(data)
    except PdfiumError as exc:
        raise PdfError(_CANNOT_OPEN) from exc
    try:
        if len(document) == 0:
            raise PdfError("This PDF has no pages.")
        return [_render(document, index, scale) for index in range(min(len(document), max_pages))]
    except PdfiumError as exc:
        raise PdfError(_CANNOT_OPEN) from exc
    finally:
        document.close()


def _render(document: PdfDocument, index: int, scale: float) -> Image.Image:
    page = document[index]
    try:
        bitmap = page.render(scale=scale)
        try:
            return bitmap.to_pil().convert("RGB")  # a copy: the bitmap's buffer is freed on close
        finally:
            bitmap.close()
    finally:
        page.close()


def stack(pages: list[Image.Image]) -> Image.Image:
    """One page unchanged; several pages top to bottom at the left edge, on white."""
    if len(pages) == 1:
        return pages[0]
    sheet = Image.new("RGB", (max(p.width for p in pages), sum(p.height for p in pages)), "white")
    top = 0
    for page in pages:
        sheet.paste(page, (0, top))
        top += page.height
    return sheet


def png_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()
