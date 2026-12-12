import io
from pathlib import Path

import pypdfium2
import pytest
from fastapi.testclient import TestClient
from PIL import Image

import main
import vision

SAMPLES = Path(__file__).resolve().parents[2] / "samples"
REPLY = ('{"vendor": "Kopi Satu", "date": "2026-10-03", "amount": 18.5, "currency": "MYR", "category": "Coffee", '
         '"country_of_booking": "Malaysia", "remarks": "Iced latte at Kopi Satu"}')

client = TestClient(main.app, base_url="http://127.0.0.1")
server = TestClient(main.app, base_url="http://127.0.0.1", raise_server_exceptions=False)


@pytest.fixture
def model(monkeypatch):
    """The model call, stubbed: records the image list of each call and answers REPLY."""
    calls = []

    def fake(images, timeout=60):
        calls.append(images)
        return vision.parse_extraction_response(REPLY)

    monkeypatch.setattr(vision, "extract_receipt_images", fake)
    return calls


def test_reply_without_a_category_key_ends_in_500(monkeypatch):
    monkeypatch.setattr(vision, "extract_receipt_images",
                        lambda images, timeout=60: vision.parse_extraction_response('{"vendor": "Kopi Satu"}'))
    response = server.post("/api/extract", files={"file": ("a.png", b"x", "image/png")})
    assert response.status_code == 500


def test_extract_returns_category_description_and_country(model):
    data = (SAMPLES / "receipt-01-cafe-myr.png").read_bytes()
    response = client.post("/api/extract", files={"file": ("receipt-01-cafe-myr.png", data, "image/png")})
    assert response.status_code == 200
    body = response.json()
    assert (body["category"], body["description"], body["country_of_booking"]) == ("Coffee", "Meals", "Malaysia")
    assert "raw_response" not in body


def test_extract_refuses_a_category_outside_the_template(monkeypatch):
    monkeypatch.setattr(vision, "extract_receipt_images",
                        lambda images, timeout=60: vision.parse_extraction_response('{"category": "Snacks"}'))
    response = client.post("/api/extract", files={"file": ("a.png", b"x", "image/png")})
    assert response.status_code == 422
    assert "'Snacks'" in response.json()["detail"]


def test_missing_key_is_500_before_the_upload_is_stored(monkeypatch, model, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    response = client.post("/api/extract", files={"file": ("a.png", b"x", "image/png")})
    assert response.status_code == 500
    assert response.json()["detail"] == "GEMINI_API_KEY is not set. Add it to app/.env."
    assert model == []
    assert list(tmp_path.iterdir()) == []


def blank_pdf(sizes):
    """A synthetic PDF with one blank page per (width, height) in points (a copy of test_pdf's helper)."""
    document = pypdfium2.PdfDocument.new()
    try:
        for width, height in sizes:
            document.new_page(width, height)
        buffer = io.BytesIO()
        document.save(buffer)
        return buffer.getvalue()
    finally:
        document.close()


def post(name, data, content_type):
    return client.post("/api/extract", files={"file": (name, data, content_type)})


def test_two_page_pdf_is_read_as_two_png_pages_and_stored_as_one_png(model, tmp_path):
    response = post("trip.pdf", blank_pdf([(200, 300)] * 2), "application/pdf")
    assert response.status_code == 200
    body = response.json()
    assert (body["rendered_from_pdf"], body["pdf_pages_read"]) == (True, 2)
    assert [media_type for media_type, _ in model[0]] == ["image/png", "image/png"]
    assert [p.name for p in tmp_path.iterdir()] == [f"{body['receipt_id']}.png"]
    assert Image.open(tmp_path / f"{body['receipt_id']}.png").size == (400, 1200)
    image = client.get(body["image_url"])
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"


def test_broken_pdf_is_refused_before_the_model_and_nothing_is_stored(model, tmp_path):
    response = post("bill.pdf", b"%PDF-1.4 broken", "application/pdf")
    assert response.status_code == 422
    assert "upload that" in response.json()["detail"]
    assert model == []
    assert list(tmp_path.iterdir()) == []


def test_jpeg_upload_keeps_the_image_path(model, tmp_path):
    data = (SAMPLES / "receipt-05-taxi-idr.jpg").read_bytes()
    body = post("receipt-05-taxi-idr.jpg", data, "image/jpeg").json()
    assert (body["rendered_from_pdf"], body["pdf_pages_read"]) == (False, None)
    assert model == [[("image/jpeg", data)]]
    assert [p.suffix for p in tmp_path.iterdir()] == [".jpg"]


def test_one_page_pdf_sends_the_stored_png(model, tmp_path):
    body = post("hotel.pdf", blank_pdf([(200, 300)]), "application/pdf").json()
    assert body["pdf_pages_read"] == 1
    assert model == [[("image/png", (tmp_path / f"{body['receipt_id']}.png").read_bytes())]]


def test_pages_after_the_third_are_never_read(model, tmp_path):
    body = post("long.pdf", blank_pdf([(200, 300)] * 5), "application/pdf").json()
    assert body["pdf_pages_read"] == 3
    assert len(model[0]) == 3
    assert Image.open(tmp_path / f"{body['receipt_id']}.png").size == (400, 1800)


def test_pdf_named_as_jpeg_is_read_by_content(model, tmp_path):
    body = post("scan.jpg", blank_pdf([(200, 300)]), "image/jpeg").json()
    assert body["rendered_from_pdf"] is True
    assert [p.suffix for p in tmp_path.iterdir()] == [".png"]
