"""The claim endpoints, part C: the stored-image lookup, POST /api/claims and POST /api/claim."""
import pytest
from fastapi.testclient import TestClient

import main
from api import receipts

client = TestClient(main.app, base_url="http://127.0.0.1")
NO_STORED_IMAGE = "No stored image for this receipt; upload it again."


def test_image_route_serves_a_stored_file_under_a_non_uuid_id(tmp_path):
    (tmp_path / "r-1.png").write_bytes(b"png-bytes")
    response = client.get("/api/receipts/r-1/image")
    assert response.status_code == 200
    assert response.content == b"png-bytes"


def test_image_route_serves_a_64_character_id(tmp_path):
    (tmp_path / ("a" * 64 + ".png")).write_bytes(b"png-bytes")
    assert client.get(f"/api/receipts/{'a' * 64}/image").status_code == 200


@pytest.mark.parametrize("receipt_id, stored", [("*", "x.png"), ("a[b]", "ab.png"), ("a" * 65, "a" * 65 + ".png")])
def test_image_route_refuses_ids_outside_the_rule_while_files_are_stored(tmp_path, receipt_id, stored):
    (tmp_path / stored).write_bytes(b"png-bytes")
    response = client.get(f"/api/receipts/{receipt_id}/image")
    assert response.status_code == 404
    assert response.json()["detail"] == NO_STORED_IMAGE


def test_find_stored_image_refuses_a_trailing_newline(tmp_path):
    (tmp_path / "abc\n.png").write_bytes(b"png-bytes")
    assert receipts.find_stored_image("abc\n") is None
    assert client.get("/api/receipts/abc%0A/image").status_code == 404


def test_find_stored_image_takes_the_first_sorted_match(tmp_path):
    for name in ("r-1.png", "r-1.jpg"):
        (tmp_path / name).write_bytes(b"png-bytes")
    assert receipts.find_stored_image("r-1") == tmp_path / "r-1.jpg"
