"""PDF receipts as images: the first pages rendered with pypdfium2, stacked with Pillow."""
from __future__ import annotations

import io

import pypdfium2 as pdfium
from PIL import Image

MAX_PAGES = 3
SCALE = 2.0  # 144 dpi: a PDF point is 1/72 inch

CANT_OPEN = ("Can't open this PDF: it is damaged or password-protected. "
             "Save or screenshot the receipt as an image and upload that.")
NO_PAGES = "This PDF has no pages."


class PdfError(ValueError):
    """The PDF cannot be read. The message is shown to the user."""


def is_pdf(data: bytes) -> bool:
    return b"%PDF-" in data[:1024]


def render_pages(data: bytes, max_pages: int = MAX_PAGES, scale: float = SCALE) -> list[Image.Image]:
    """Pages 1 to max_pages, in order, rendered at scale, in RGB."""
    try:
        document = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        raise PdfError(CANT_OPEN) from exc
    try:
        count = len(document)
        if count == 0:
            raise PdfError(NO_PAGES)
        return [_render(document, index, scale) for index in range(min(count, max_pages))]
    finally:
        document.close()


def _render(document, index: int, scale: float) -> Image.Image:
    try:
        page = document[index]
    except pdfium.PdfiumError as exc:
        raise PdfError(CANT_OPEN) from exc
    try:
        bitmap = page.render(scale=scale)
        try:
            return bitmap.to_pil().convert("RGB")
        finally:
            bitmap.close()
    except pdfium.PdfiumError as exc:
        raise PdfError(CANT_OPEN) from exc
    finally:
        page.close()


def stack(pages: list[Image.Image]) -> Image.Image:
    """One page unchanged; several pages top to bottom on white at the left edge."""
    if len(pages) == 1:
        return pages[0]
    width = max(page.width for page in pages)
    height = sum(page.height for page in pages)
    sheet = Image.new("RGB", (width, height), "white")
    top = 0
    for page in pages:
        sheet.paste(page, (0, top))
        top += page.height
    return sheet


def png_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()
