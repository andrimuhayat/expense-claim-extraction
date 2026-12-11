from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import main
import vision

client = TestClient(main.app, base_url="http://127.0.0.1")
SAMPLES = Path(__file__).resolve().parent.parent.parent / "samples"
RECEIPT = vision.ExtractedReceipt(
    "Kopi Satu", "2026-10-03", 18.5, "MYR", "Coffee at Kopi Satu",
    category="Coffee", description="Meals", country_of_booking="Malaysia")


@pytest.fixture
def gemini(monkeypatch):
    calls = []

    def fake(images, timeout=60):
        calls.append(images)
        return RECEIPT

    monkeypatch.setattr(vision, "extract_receipt_images", fake)
    return calls


def _post_sample(name="receipt-01-cafe-myr.png", content_type="image/png"):
    return client.post("/api/extract", files={"file": (name, (SAMPLES / name).read_bytes(), content_type)})


def test_extract_returns_category_description_and_country(gemini):
    response = _post_sample()
    assert response.status_code == 200
    body = response.json()
    assert (body["category"], body["description"], body["country_of_booking"]) == ("Coffee", "Meals", "Malaysia")
    assert "raw_response" not in body


def test_extract_maps_invalid_category_to_422(monkeypatch):
    def fake(images, timeout=60):
        raise vision.InvalidCategory("Model returned category 'Snacks', which is not one of the template's fixed values")

    monkeypatch.setattr(vision, "extract_receipt_images", fake)
    response = _post_sample()
    assert response.status_code == 422
    assert "'Snacks'" in response.json()["detail"]


def test_extract_refuses_without_a_key_before_storing(gemini, monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    response = _post_sample()
    assert response.status_code == 500
    assert response.json()["detail"] == "GEMINI_API_KEY is not set. Add it to app/.env."
    assert list(tmp_path.iterdir()) == []
    assert gemini == []


# --- PDF uploads ---

import io

from PIL import Image
from test_pdf import blank_pdf


def _id_of(response):
    return response.json()["receipt_id"]


def test_two_page_pdf_is_read_as_two_png_pages(gemini, tmp_path):
    response = client.post("/api/extract", files={"file": ("trip.pdf", blank_pdf(2), "application/pdf")})
    assert response.status_code == 200
    body = response.json()
    assert body["rendered_from_pdf"] is True
    assert body["pdf_pages_read"] == 2
    assert [media for media, _ in gemini[0]] == ["image/png", "image/png"]
    assert sorted(p.name for p in tmp_path.iterdir()) == [f"{_id_of(response)}.png"]
    assert Image.open(tmp_path / f"{_id_of(response)}.png").size == (400, 1200)
    image = client.get(body["image_url"])
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"


def test_one_page_pdf_sends_the_stored_png(gemini, tmp_path):
    response = client.post("/api/extract", files={"file": ("one.pdf", blank_pdf(1), "application/pdf")})
    stored = (tmp_path / f"{_id_of(response)}.png").read_bytes()
    assert gemini == [[("image/png", stored)]]
    assert response.json()["pdf_pages_read"] == 1


def test_pdf_is_detected_by_content_not_name(gemini):
    response = client.post("/api/extract", files={"file": ("photo.jpg", blank_pdf(1), "image/jpeg")})
    assert response.json()["rendered_from_pdf"] is True


def test_broken_pdf_is_refused_before_storing_or_calling(gemini, tmp_path):
    response = client.post("/api/extract", files={"file": ("x.pdf", b"%PDF-1.4 broken", "application/pdf")})
    assert response.status_code == 422
    assert "upload that" in response.json()["detail"]
    assert gemini == []
    assert list(tmp_path.iterdir()) == []


def test_jpeg_upload_is_not_rendered(gemini, tmp_path):
    response = _post_sample("receipt-05-taxi-idr.jpg", "image/jpeg")
    body = response.json()
    assert body["rendered_from_pdf"] is False
    assert body["pdf_pages_read"] is None
    assert [media for media, _ in gemini[0]] == ["image/jpeg"]
    assert [p.suffix for p in tmp_path.iterdir()] == [".jpg"]
