"""The claim file endpoints and the stored-image lookup they share."""
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient
import main

client = TestClient(main.app, base_url="http://127.0.0.1")


@pytest.mark.parametrize("rid", ["*", "a[b]", "a" * 65, "abc\n"])
def test_image_route_refuses_ids_outside_the_charset(rid, tmp_path):
    (tmp_path / "abc.png").write_bytes(b"x")
    r = client.get(f"/api/receipts/{quote(rid, safe='')}/image")
    assert r.status_code == 404
    assert r.json()["detail"] == "No stored image for this receipt; upload it again."


def test_image_route_serves_a_non_uuid_id(tmp_path):
    (tmp_path / "r-1.png").write_bytes(b"x")
    assert client.get("/api/receipts/r-1/image").status_code == 200

