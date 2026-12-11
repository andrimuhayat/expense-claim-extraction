"""Part C of RCP-1: PDF receipts are read as images. Every PDF here is made in the test."""
import io
from pathlib import Path

import pypdfium2 as pdfium
import pytest
from fastapi.testclient import TestClient
from PIL import Image

import main
import pdf_pages
import vision

client = TestClient(main.app, base_url="http://127.0.0.1")
SAMPLE_JPEG = Path(__file__).resolve().parents[2] / "samples" / "receipt-05-taxi-idr.jpg"
DAMAGED = "Can't open this PDF: it is damaged or password-protected. Save or screenshot the receipt as an image and upload that."
FIELDS = vision.ExtractedReceipt(vendor="Bluebird", date="2026-10-05", amount=85000, currency="IDR",
                                 category="Taxi", description="Transport", country_of_booking="Indonesia",
                                 remarks="Bluebird taxi to the office")


def blank_pdf(pages: int, width: float = 200, height: float = 300) -> bytes:
    document = pdfium.PdfDocument.new()
    for _ in range(pages):
        document.new_page(width, height)
    buffer = io.BytesIO()
    document.save(buffer)
    document.close()
    return buffer.getvalue()


@pytest.fixture
def gemini(monkeypatch):
    calls = []

    def fake(images, timeout=60):
        calls.append(images)
        return FIELDS

    monkeypatch.setattr(vision, "extract_receipt_images", fake)
    return calls


# Module


def test_constants_read_three_pages_at_144_dpi():
    assert pdf_pages.MAX_PAGES == 3
    assert pdf_pages.SCALE == 2.0
    assert issubclass(pdf_pages.PdfError, ValueError)


def test_render_reads_only_the_first_three_pages_at_twice_their_point_size():
    pages = pdf_pages.render_pages(blank_pdf(5))
    assert [(p.size, p.mode) for p in pages] == [((400, 600), "RGB")] * 3
    assert pdf_pages.stack(pages).size == (400, 1800)


def test_render_of_a_one_page_pdf_stacks_to_that_same_page():
    pages = pdf_pages.render_pages(blank_pdf(1))
    assert [p.size for p in pages] == [(400, 600)]
    assert pdf_pages.stack(pages) is pages[0]


def test_stack_puts_pages_top_to_bottom_on_white_at_the_widest_width():
    narrow = Image.new("RGB", (10, 5), "red")
    wide = Image.new("RGB", (20, 7), "blue")
    stacked = pdf_pages.stack([narrow, wide])
    assert (stacked.size, stacked.mode) == ((20, 12), "RGB")
    assert stacked.getpixel((0, 0)) == (255, 0, 0)
    assert stacked.getpixel((15, 0)) == (255, 255, 255)
    assert stacked.getpixel((0, 5)) == (0, 0, 255)


def test_png_bytes_saves_a_png():
    data = pdf_pages.png_bytes(Image.new("RGB", (4, 4), "white"))
    assert data.startswith(b"\x89PNG")


def test_render_refuses_a_file_that_only_looks_like_a_pdf():
    with pytest.raises(pdf_pages.PdfError) as info:
        pdf_pages.render_pages(b"%PDF-1.4 not really a pdf")
    assert str(info.value) == DAMAGED
    assert "upload that" in str(info.value)


def test_a_pdf_with_junk_before_its_header_is_found_and_rendered():
    data = b"J" * 40 + blank_pdf(1)
    assert pdf_pages.is_pdf(data)
    assert [p.size for p in pdf_pages.render_pages(data)] == [(400, 600)]


def test_is_pdf_looks_only_at_the_first_1024_bytes():
    assert pdf_pages.is_pdf(b"x" * 1019 + b"%PDF-")
    assert not pdf_pages.is_pdf(b"x" * 1020 + b"%PDF-")
    assert not pdf_pages.is_pdf(b"\xff\xd8\xff jpeg")


class FakePage:
    def __init__(self, document, fail):
        self.document, self.fail = document, fail

    def render(self, scale):
        if self.fail:
            raise pdfium.PdfiumError("render failed")
        raise AssertionError("not reached")

    def close(self):
        self.document.closed.append("page")


class FakeDocument:
    def __init__(self, pages, fail_on_render=False):
        self.pages, self.fail_on_render, self.closed = pages, fail_on_render, []

    def __len__(self):
        return self.pages

    def __getitem__(self, index):
        return FakePage(self, self.fail_on_render)

    def close(self):
        self.closed.append("document")


def test_render_refuses_a_pdf_without_pages_and_closes_it(monkeypatch):
    document = FakeDocument(0)
    monkeypatch.setattr(pdf_pages.pdfium, "PdfDocument", lambda data: document)
    with pytest.raises(pdf_pages.PdfError, match="^This PDF has no pages.$"):
        pdf_pages.render_pages(b"%PDF-1.7")
    assert document.closed == ["document"]


def test_render_refuses_a_page_that_fails_to_render_and_closes_page_and_document(monkeypatch):
    document = FakeDocument(2, fail_on_render=True)
    monkeypatch.setattr(pdf_pages.pdfium, "PdfDocument", lambda data: document)
    with pytest.raises(pdf_pages.PdfError) as info:
        pdf_pages.render_pages(b"%PDF-1.7")
    assert str(info.value) == DAMAGED
    assert document.closed == ["page", "document"]


# Endpoint


def test_extract_reads_a_two_page_pdf_as_two_png_pages_and_stores_one_stacked_png(gemini, tmp_path):
    response = client.post("/api/extract", files={"file": ("ticket.pdf", blank_pdf(2), "application/pdf")})
    assert response.status_code == 200
    body = response.json()
    assert body["rendered_from_pdf"] is True
    assert body["pdf_pages_read"] == 2
    assert len(gemini) == 1
    assert [media for media, _ in gemini[0]] == ["image/png", "image/png"]
    assert [Image.open(io.BytesIO(data)).size for _, data in gemini[0]] == [(400, 600), (400, 600)]

    stored = list(tmp_path.iterdir())
    assert [p.name for p in stored] == [f"{body['receipt_id']}.png"]
    assert Image.open(stored[0]).size == (400, 1200)

    image = client.get(body["image_url"])
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"


def test_extract_sends_a_one_page_pdf_as_the_stored_png(gemini, tmp_path):
    body = client.post("/api/extract", files={"file": ("bill.pdf", blank_pdf(1), "application/pdf")}).json()
    assert body["pdf_pages_read"] == 1
    stored = tmp_path / f"{body['receipt_id']}.png"
    assert gemini == [[("image/png", stored.read_bytes())]]


def test_extract_reads_at_most_three_pages_of_a_long_pdf(gemini):
    body = client.post("/api/extract", files={"file": ("long.pdf", blank_pdf(5), "application/pdf")}).json()
    assert body["pdf_pages_read"] == 3
    assert len(gemini[0]) == 3


def test_extract_detects_a_pdf_by_content_not_by_name(gemini, tmp_path):
    body = client.post("/api/extract", files={"file": ("photo.jpg", blank_pdf(1), "image/jpeg")}).json()
    assert body["rendered_from_pdf"] is True
    assert [p.suffix for p in tmp_path.iterdir()] == [".png"]


def test_extract_refuses_a_broken_pdf_without_storing_it_or_calling_the_model(gemini, tmp_path):
    response = client.post("/api/extract", files={"file": ("broken.pdf", b"%PDF-1.4 broken", "application/pdf")})
    assert response.status_code == 422
    assert "upload that" in response.json()["detail"]
    assert gemini == []
    assert list(tmp_path.iterdir()) == []


def test_extract_of_a_jpeg_is_not_rendered_and_keeps_its_media_type(gemini, tmp_path):
    data = SAMPLE_JPEG.read_bytes()
    response = client.post("/api/extract", files={"file": ("receipt-05.jpg", data, "image/jpeg")})
    assert response.status_code == 200
    body = response.json()
    assert body["rendered_from_pdf"] is False
    assert body["pdf_pages_read"] is None
    assert gemini == [[("image/jpeg", data)]]
    assert [p.name for p in tmp_path.iterdir()] == [f"{body['receipt_id']}.jpg"]


# Prompt for several pages


def _capture_prompt(monkeypatch):
    seen = {}

    def fake_post(url, headers, json, timeout):
        seen["parts"] = json["messages"][0]["content"]
        return type("R", (), {"status_code": 200, "json": lambda self: {"choices": [{"message": {
            "content": '{"category": "Flight"}'}}]}})()

    monkeypatch.setattr(vision.requests, "post", fake_post)
    return seen


def test_prompt_says_several_images_are_pages_of_one_receipt(monkeypatch):
    seen = _capture_prompt(monkeypatch)
    vision.extract_receipt_images([("image/png", b"1"), ("image/png", b"2")])
    assert seen["parts"][0]["text"] == vision._PROMPT + " The 2 images are consecutive pages of this one receipt."
    assert len(seen["parts"]) == 3


def test_prompt_for_one_image_has_no_page_suffix(monkeypatch):
    seen = _capture_prompt(monkeypatch)
    vision.extract_receipt_images([("image/png", b"1")])
    assert seen["parts"][0]["text"] == vision._PROMPT


def test_no_image_is_refused(monkeypatch):
    with pytest.raises(vision.ExtractionError, match="^No receipt image to read.$"):
        vision.extract_receipt_images([])
