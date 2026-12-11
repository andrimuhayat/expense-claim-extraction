"""RCP-5 part C: the stored-image lookup and the claim endpoints. No network, synthetic data."""
import io

import openpyxl
import pytest
from fastapi.testclient import TestClient
from PIL import Image

import main

client = TestClient(main.app, base_url="http://127.0.0.1")


@pytest.mark.parametrize("receipt_id", ["*", "a[b]", "a" * 65])
def test_image_route_rejects_unsafe_ids(receipt_id, tmp_path):
    (tmp_path / "abc.png").write_bytes(b"png-bytes")
    (tmp_path / f"{'a' * 65}.png").write_bytes(b"png-bytes")
    assert client.get(f"/api/receipts/{receipt_id}/image").status_code == 404


def test_short_id_image_is_served(tmp_path):
    (tmp_path / "abc-1.png").write_bytes(b"png-bytes")
    response = client.get("/api/receipts/abc-1/image")
    assert response.status_code == 200
    assert response.content == b"png-bytes"


# ---- POST /api/claims ---------------------------------------------------------------------------

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture(autouse=True)
def outputs(monkeypatch, tmp_path):
    """Claim files go to a temporary folder, never to app/outputs/."""
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(main, "OUTPUTS_DIR", out)
    return out


def store_image(tmp_path, receipt_id):
    Image.new("RGB", (300, 400), "white").save(tmp_path / f"{receipt_id}.png")


def item(receipt_id, n=0, **changes):
    fields = {"receipt_id": receipt_id, "receipt_date": "2026-09-01", "description": f"Item {n}",
              "actual_currency": "SGD", "amount_actual": 1.0, "category": "Coffee"}
    fields.update(changes)
    return fields


def claim_body(items, **changes):
    body = {"employee_name": "Alex Tan", "office": "SG", "claim_month": "2026-09", "items": items}
    body.update(changes)
    return body


def workbook(response):
    return openpyxl.load_workbook(io.BytesIO(response.content))


def test_claims_returns_workbook(tmp_path):
    ids = ["r-0", "r-1", "r-2"]
    for receipt_id in ids:
        store_image(tmp_path, receipt_id)
    response = client.post("/api/claims", json=claim_body([item(r, n) for n, r in enumerate(ids)]))
    assert response.status_code == 200
    assert response.headers["content-type"] == XLSX
    assert "Alex-Tan-2026-09-3receipts.xlsx" in response.headers["content-disposition"]
    wb = workbook(response)
    assert [wb["Expenses"][f"A{r}"].value for r in (12, 13, 14)] == [1, 2, 3]
    assert [wb["Expenses"][f"C{r}"].value for r in (12, 13, 14)] == ["Item 0", "Item 1", "Item 2"]
    assert len(wb["Receipt"]._images) == 3


def test_empty_items_422():
    response = client.post("/api/claims", json=claim_body([]))
    assert (response.status_code, response.json()["detail"]) == (422, "At least one receipt is required.")


def test_missing_required_field_is_a_framework_422():
    assert client.post("/api/claims", json={"items": []}).status_code == 422


def test_bad_claim_month_422(tmp_path):
    store_image(tmp_path, "r-0")
    response = client.post("/api/claims", json=claim_body([item("r-0")], claim_month="September"))
    assert response.status_code == 422
    assert response.json()["detail"].startswith("claim_month must be YYYY-MM: ")
    out_of_range = client.post("/api/claims", json=claim_body([item("r-0")], claim_month="2026-13"))
    assert out_of_range.status_code == 422


def test_missing_image_404_names_id():
    response = client.post("/api/claims", json=claim_body([item("not-uploaded-1")]))
    assert response.status_code == 404
    assert response.json()["detail"] == "Receipt image not found for not-uploaded-1; upload it again."


def test_wildcard_id_404(tmp_path):
    store_image(tmp_path, "real-one")
    assert client.post("/api/claims", json=claim_body([item("*")])).status_code == 404


def test_missing_image_is_checked_before_the_date(tmp_path):
    response = client.post("/api/claims", json=claim_body([item("gone", receipt_date="not-a-date")]))
    assert response.status_code == 404


def test_bad_date_422(tmp_path):
    store_image(tmp_path, "r-0")
    response = client.post("/api/claims", json=claim_body([item("r-0", receipt_date="not-a-date")]))
    assert (response.status_code, response.json()["detail"]) == (422, "date must be YYYY-MM-DD")


def test_bad_category_422(tmp_path):
    store_image(tmp_path, "r-0")
    response = client.post("/api/claims", json=claim_body([item("r-0", category="Not A Real Category")]))
    assert response.status_code == 422
    assert "'Not A Real Category' is not one of the template's fixed categories" in response.json()["detail"]


def test_unreadable_image_500(tmp_path):
    (tmp_path / "bad-1.png").write_bytes(b"not an image")
    response = client.post("/api/claims", json=claim_body([item("bad-1")]))
    assert response.status_code == 500
    assert response.json()["detail"].startswith("Could not build the claim file: ")


def test_more_than_54_items_500(tmp_path):
    store_image(tmp_path, "r-0")
    response = client.post("/api/claims", json=claim_body([item("r-0")] * 55))
    assert response.status_code == 500
    assert "55 claims exceed the template's data range" in response.json()["detail"]


def test_traversal_name_stays_in_outputs(tmp_path, outputs):
    store_image(tmp_path, "r-0")
    before = {p.name for p in tmp_path.iterdir()}
    response = client.post("/api/claims", json=claim_body([item("r-0")], employee_name="../evil"))
    assert response.status_code == 200
    assert {p.name for p in tmp_path.iterdir()} == before
    assert [p.parent for p in outputs.iterdir()] == [outputs]
    assert len(list(outputs.iterdir())) == 1


# ---- POST /api/claim ----------------------------------------------------------------------------

def single_body(receipt_id, **changes):
    body = {**item(receipt_id), "employee_name": "Alex Tan", "office": "ID"}
    body.update(changes)
    return body


def test_single_claim_unknown_id_404():
    response = client.post("/api/claim", json=single_body("nope-1"))
    assert response.status_code == 404
    assert "nope-1" in response.json()["detail"]


def test_single_claim_id_office(tmp_path):
    store_image(tmp_path, "abcdef12-3456")
    response = client.post("/api/claim", json=single_body("abcdef12-3456"))
    assert response.status_code == 200
    assert response.headers["content-type"] == XLSX
    assert "Alex-Tan-2026-09-abcdef12.xlsx" in response.headers["content-disposition"]
    wb = workbook(response)
    assert (wb["Expenses"]["D4"].value, wb["Expenses"]["D3"].value) == ("September", "IDR")
    assert len(wb["Receipt"]._images) == 1


def test_single_claim_bad_category_422(tmp_path):
    store_image(tmp_path, "r-0")
    response = client.post("/api/claim", json=single_body("r-0", category="Nope"))
    assert response.status_code == 422


def test_same_name_twice_writes_two_files_and_keeps_the_ticket_name(tmp_path, outputs):
    store_image(tmp_path, "r-0")
    responses = [client.post("/api/claims", json=claim_body([item("r-0")])) for _ in range(2)]
    for response in responses:
        assert response.status_code == 200
        assert 'filename="Alex-Tan-2026-09-1receipts.xlsx"' in response.headers["content-disposition"]
    assert len(list(outputs.iterdir())) == 2
