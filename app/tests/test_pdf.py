import io

import pypdfium2
import pytest
from PIL import Image

import pdf_pages

CANNOT_OPEN = ("Can't open this PDF: it is damaged or password-protected. "
               "Save or screenshot the receipt as an image and upload that.")


def blank_pdf(sizes):
    """A synthetic PDF with one blank page per (width, height) in points."""
    document = pypdfium2.PdfDocument.new()
    try:
        for width, height in sizes:
            document.new_page(width, height)
        buffer = io.BytesIO()
        document.save(buffer)
        return buffer.getvalue()
    finally:
        document.close()


def test_five_page_pdf_renders_the_first_three_pages_at_144_dpi():
    pages = pdf_pages.render_pages(blank_pdf([(200, 300)] * 5))
    assert [(p.size, p.mode) for p in pages] == [((400, 600), "RGB")] * 3
    assert pdf_pages.stack(pages).size == (400, 1800)


def test_one_page_pdf_stacks_to_that_same_image():
    pages = pdf_pages.render_pages(blank_pdf([(200, 300)]))
    assert [p.size for p in pages] == [(400, 600)]
    assert pdf_pages.stack(pages) is pages[0]


def test_unopenable_pdf_raises_pdf_error_with_advice():
    with pytest.raises(pdf_pages.PdfError) as info:
        pdf_pages.render_pages(b"%PDF-1.4 not really a pdf")
    assert isinstance(info.value, ValueError)
    assert str(info.value) == CANNOT_OPEN


def test_pdf_with_junk_before_its_header_is_detected_and_renders():
    data = b"J" * 40 + blank_pdf([(200, 300)])
    assert pdf_pages.is_pdf(data)
    assert [p.size for p in pdf_pages.render_pages(data)] == [(400, 600)]


def test_is_pdf_looks_only_at_the_first_1024_bytes():
    assert pdf_pages.is_pdf(b"x" * 1019 + b"%PDF-")
    assert not pdf_pages.is_pdf(b"x" * 1024 + b"%PDF-")
    assert not pdf_pages.is_pdf(b"\xff\xd8\xff\xe0 jpeg")


class FakeDocument:
    """Stands in for pypdfium2.PdfDocument: PDFium itself refuses to open a PDF with no pages."""

    def __init__(self, pages, closed):
        self._pages = pages
        self._closed = closed

    def __len__(self):
        return len(self._pages)

    def __getitem__(self, index):
        return self._pages[index]()

    def close(self):
        self._closed.append(True)


def test_pdf_without_pages_says_so_and_closes_the_document(monkeypatch):
    closed = []
    monkeypatch.setattr(pdf_pages, "PdfDocument", lambda data: FakeDocument([], closed))
    with pytest.raises(pdf_pages.PdfError, match=r"^This PDF has no pages\.$"):
        pdf_pages.render_pages(b"%PDF-1.4")
    assert closed == [True]


def test_page_that_fails_to_load_gives_the_open_advice_and_closes_the_document(monkeypatch):
    def broken_page():
        raise pypdfium2.PdfiumError("Failed to load page.")

    closed = []
    monkeypatch.setattr(pdf_pages, "PdfDocument", lambda data: FakeDocument([broken_page], closed))
    with pytest.raises(pdf_pages.PdfError) as info:
        pdf_pages.render_pages(b"%PDF-1.4")
    assert str(info.value) == CANNOT_OPEN
    assert closed == [True]


def test_stack_puts_pages_of_different_widths_left_on_white():
    image = pdf_pages.stack(pdf_pages.render_pages(blank_pdf([(200, 300), (100, 100)])))
    assert (image.size, image.mode) == ((400, 800), "RGB")
    assert image.getpixel((300, 700)) == (255, 255, 255)


def test_png_bytes_is_a_png_of_the_same_size():
    out = Image.open(io.BytesIO(pdf_pages.png_bytes(Image.new("RGB", (40, 60), "white"))))
    assert (out.format, out.size) == ("PNG", (40, 60))
