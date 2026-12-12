from fastapi.testclient import TestClient

import main
import vision

server = TestClient(main.app, base_url="http://127.0.0.1", raise_server_exceptions=False)


def test_reply_without_a_category_key_ends_in_500(monkeypatch):
    monkeypatch.setattr(vision, "extract_receipt_images",
                        lambda images, timeout=60: vision.parse_extraction_response('{"vendor": "Kopi Satu"}'))
    response = server.post("/api/extract", files={"file": ("a.png", b"x", "image/png")})
    assert response.status_code == 500
