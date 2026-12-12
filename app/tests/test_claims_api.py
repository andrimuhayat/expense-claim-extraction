"""The claim endpoints, part C: the stored-image lookup, POST /api/claims and POST /api/claim."""
import io
import shutil

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from PIL import Image as PILImage

import lists
import main
from api import claims, receipts

client = TestClient(main.app, base_url="http://127.0.0.1")
NO_STORED_IMAGE = "No stored image for this receipt; upload it again."
CATEGORY_TEXT = f"'Not A Real Category' is not one of the template's fixed categories: {lists.CATEGORIES}"
CHARGEABLE_TEXT = f"'Maybe' is not one of the template's fixed Chargeable? values: {lists.CHARGEABLE_OPTIONS}"
INR_TEXT = ("Could not build the claim file: Bank Indonesia Kurs Transaksi does not quote 'INR'; "
            "enter its rate manually.")


@pytest.fixture(autouse=True)
def outputs(monkeypatch, tmp_path):
    folder = tmp_path / "outputs"
    folder.mkdir()
    monkeypatch.setattr(claims, "OUTPUTS_DIR", folder)
    return folder


def stored_image(tmp_path, receipt_id, size=(60, 80)):
    PILImage.new("RGB", size, "white").save(tmp_path / f"{receipt_id}.png")
    return receipt_id


def item(receipt_id, **over):
    return {"receipt_id": receipt_id, "receipt_date": "2026-09-01", "description": "Item", "actual_currency": "SGD",
            "amount_actual": 1.0, "category": "Coffee", **over}


def claims_body(**over):
    return {"employee_name": "Alex Tan", "office": "SG", "claim_month": "2026-09", "items": [], **over}


def post_claims(**over):
    return client.post("/api/claims", json=claims_body(**over))


def workbook(response):
    return load_workbook(io.BytesIO(response.content))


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


def test_claims_route_returns_the_filled_workbook_as_a_download(tmp_path, outputs):
    ids = [stored_image(tmp_path, f"r-{i}") for i in range(3)]
    response = post_claims(items=[item(rid, description=f"Item {i}") for i, rid in enumerate(ids)])
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert 'filename="Alex-Tan-2026-09-3receipts.xlsx"' in response.headers["content-disposition"]
    wb = workbook(response)
    assert [wb["Expenses"][f"A{r}"].value for r in (12, 13, 14)] == [1, 2, 3]
    assert [wb["Expenses"][f"C{r}"].value for r in (12, 13, 14)] == ["Item 0", "Item 1", "Item 2"]
    assert len(wb["Receipt"]._images) == 3
    assert (outputs / "Alex-Tan-2026-09-3receipts.xlsx").exists()


def test_missing_field_or_wrong_type_gives_the_framework_422(tmp_path):
    body = claims_body(items=[item(stored_image(tmp_path, "r-1"))])
    del body["employee_name"]
    assert client.post("/api/claims", json=body).status_code == 422
    assert post_claims(items=[item("r-1", amount_actual="abc")]).status_code == 422


def test_empty_items_gives_422_before_the_claim_month_check():
    response = post_claims(items=[], claim_month="September")
    assert (response.status_code, response.json()["detail"]) == (422, "At least one receipt is required.")


@pytest.mark.parametrize("month", ["September", "2026-09-01", "2026"])
def test_claim_month_that_is_not_yyyy_mm_gives_422(tmp_path, month):
    response = post_claims(claim_month=month, items=[item(stored_image(tmp_path, "r-1"))])
    assert response.status_code == 422
    assert response.json()["detail"].startswith("claim_month must be YYYY-MM: ")


def test_claim_month_outside_1_to_12_gives_422_with_the_writer_text(tmp_path):
    response = post_claims(claim_month="2026-13", items=[item(stored_image(tmp_path, "r-1"))])
    assert (response.status_code, response.json()["detail"]) == (
        422, "claim_month must be YYYY-MM: claim month must be 1-12, got 13")


def test_claim_month_answers_before_the_items():
    response = post_claims(claim_month="September", items=[item("not-uploaded-1")])
    assert response.status_code == 422
    assert response.json()["detail"].startswith("claim_month must be YYYY-MM: ")


def test_unknown_receipt_gives_404_naming_it():
    response = post_claims(items=[item("not-uploaded-1")])
    assert (response.status_code, response.json()["detail"]) == (
        404, "Receipt image not found for not-uploaded-1; upload it again.")


def test_wildcard_receipt_id_gives_404_while_files_are_stored(tmp_path):
    stored_image(tmp_path, "r-0")
    response = post_claims(items=[item("*")])
    assert (response.status_code, response.json()["detail"]) == (404, "Receipt image not found for *; upload it again.")


def test_bad_receipt_date_gives_422(tmp_path):
    response = post_claims(items=[item(stored_image(tmp_path, "r-1"), receipt_date="not-a-date")])
    assert (response.status_code, response.json()["detail"]) == (422, "date must be YYYY-MM-DD")


def test_category_outside_the_list_gives_422_with_the_writer_text(tmp_path):
    response = post_claims(items=[item(stored_image(tmp_path, "r-1"), category="Not A Real Category")])
    assert (response.status_code, response.json()["detail"]) == (422, CATEGORY_TEXT)


def test_chargeable_outside_the_list_gives_422_with_the_writer_text(tmp_path):
    response = post_claims(items=[item(stored_image(tmp_path, "r-1"), chargeable="Maybe")])
    assert (response.status_code, response.json()["detail"]) == (422, CHARGEABLE_TEXT)


def test_one_item_without_an_image_answers_404_before_its_date_and_category():
    response = post_claims(items=[item("not-uploaded-1", receipt_date="not-a-date", category="Not A Real Category")])
    assert (response.status_code, response.json()["detail"]) == (
        404, "Receipt image not found for not-uploaded-1; upload it again.")


def test_date_answers_before_category_for_one_item(tmp_path):
    response = post_claims(items=[item(stored_image(tmp_path, "r-1"), receipt_date="not-a-date",
                                       category="Not A Real Category")])
    assert (response.status_code, response.json()["detail"]) == (422, "date must be YYYY-MM-DD")


def test_items_are_checked_in_claim_order(tmp_path):
    response = post_claims(items=[item(stored_image(tmp_path, "r-1"), receipt_date="not-a-date"),
                                  item("not-uploaded-1")])
    assert (response.status_code, response.json()["detail"]) == (422, "date must be YYYY-MM-DD")


def test_unsupported_currency_gives_500_not_422(tmp_path):
    response = post_claims(items=[item(stored_image(tmp_path, "r-1"), actual_currency="INR")])
    assert (response.status_code, response.json()["detail"]) == (500, INR_TEXT)


def test_55_items_give_500_from_the_writer(tmp_path):
    response = post_claims(items=[item(stored_image(tmp_path, "r-1"))] * 55)
    assert (response.status_code, response.json()["detail"]) == (
        500, "Could not build the claim file: 55 claims exceed the template's data range (rows 12-65, 54 max)")


def test_9_currencies_give_500_from_the_writer(tmp_path):
    rid = stored_image(tmp_path, "r-1")
    response = post_claims(office="ID", items=[item(rid, actual_currency=c)
                                               for c in ("AUD", "CAD", "CHF", "EUR", "GBP", "HKD", "JPY")])
    assert (response.status_code, response.json()["detail"]) == (
        500, "Could not build the claim file: 9 currencies need rates, but the template's rate table (H2:I9) holds 8.")


def test_a_stored_file_that_is_no_image_gives_500(tmp_path):
    (tmp_path / "r-1.png").write_bytes(b"not an image")
    response = post_claims(items=[item("r-1")])
    assert response.status_code == 500
    assert response.json()["detail"].startswith("Could not build the claim file: ")


def test_claim_month_sets_the_month_and_payout_defaults_to_the_office(tmp_path):
    response = post_claims(office="ID", items=[item(stored_image(tmp_path, "r-1"), receipt_date="2026-10-02")])
    ws = workbook(response)["Expenses"]
    assert (ws["D4"].value, ws["D3"].value, ws["D5"].value) == ("September", "IDR", "ID")


@pytest.fixture
def signed_template(monkeypatch, tmp_path):
    path = tmp_path / "signed-template.xlsx"
    shutil.copyfile(lists.TEMPLATE_PATH, path)
    wb = load_workbook(path)
    for name in ("Expenses", "Expenses_for_Glints"):
        wb[name]["C68"] = "Finance Lead"
    wb.save(path)
    monkeypatch.setattr(lists, "TEMPLATE_PATH", path)


@pytest.mark.parametrize("validated_by, expected", [("", None), (None, "Finance Lead")])
def test_validated_by_empty_string_empties_c68_and_null_keeps_the_template_value(tmp_path, signed_template,
                                                                                 validated_by, expected):
    response = post_claims(validated_by=validated_by, items=[item(stored_image(tmp_path, "r-1"))])
    assert workbook(response)["Expenses"]["C68"].value == expected


def test_outputs_folder_is_created_when_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(claims, "OUTPUTS_DIR", tmp_path / "gone")
    response = post_claims(items=[item(stored_image(tmp_path, "r-1"))])
    assert response.status_code == 200
    assert (tmp_path / "gone" / "Alex-Tan-2026-09-1receipts.xlsx").exists()


def test_claim_file_name_turns_spaces_and_path_separators_into_hyphens():
    assert claims.claim_file_name("Alex Tan", "2026-09", "3receipts") == "Alex-Tan-2026-09-3receipts.xlsx"
    assert claims.claim_file_name("a/../..\\x", "2026-09", "1receipts") == "a-..-..-x-2026-09-1receipts.xlsx"


def test_employee_name_with_a_path_separator_stays_in_outputs(tmp_path, outputs):
    response = post_claims(employee_name="a/../../x", items=[item(stored_image(tmp_path, "r-1"))])
    assert response.status_code == 200
    assert [p.name for p in outputs.iterdir()] == ["a-..-..-x-2026-09-1receipts.xlsx"]


def single_body(receipt_id, **over):
    return {**item(receipt_id), "employee_name": "Alex Tan", "office": "ID", **over}


def post_claim(receipt_id, **over):
    return client.post("/api/claim", json=single_body(receipt_id, **over))


def test_single_claim_route_builds_a_one_receipt_file(tmp_path, outputs):
    rid = stored_image(tmp_path, "r-000001-abc")
    response = post_claim(rid)
    assert response.status_code == 200
    assert response.headers["content-type"] == claims.XLSX_MEDIA_TYPE
    assert 'filename="Alex-Tan-2026-09-r-000001.xlsx"' in response.headers["content-disposition"]
    wb = workbook(response)
    assert (wb["Expenses"]["D4"].value, wb["Expenses"]["D3"].value) == ("September", "IDR")
    assert len(wb["Receipt"]._images) == 1
    assert (outputs / "Alex-Tan-2026-09-r-000001.xlsx").exists()


def test_single_claim_missing_field_gives_the_framework_422(tmp_path):
    body = single_body(stored_image(tmp_path, "r-1"))
    del body["office"]
    assert client.post("/api/claim", json=body).status_code == 422


def test_single_claim_unknown_receipt_gives_404():
    response = post_claim("not-uploaded-1")
    assert (response.status_code, response.json()["detail"]) == (
        404, "Receipt image not found for not-uploaded-1; upload it again.")


def test_single_claim_wildcard_id_gives_404_while_files_are_stored(tmp_path):
    stored_image(tmp_path, "r-0")
    response = post_claim("*")
    assert (response.status_code, response.json()["detail"]) == (404, "Receipt image not found for *; upload it again.")


def test_single_claim_bad_date_gives_422(tmp_path):
    response = post_claim(stored_image(tmp_path, "r-1"), receipt_date="not-a-date")
    assert (response.status_code, response.json()["detail"]) == (422, "date must be YYYY-MM-DD")


@pytest.mark.parametrize("field, value, text", [("category", "Not A Real Category", CATEGORY_TEXT),
                                                ("chargeable", "Maybe", CHARGEABLE_TEXT)])
def test_single_claim_category_or_chargeable_outside_the_lists_gives_422(tmp_path, field, value, text):
    response = post_claim(stored_image(tmp_path, "r-1"), **{field: value})
    assert (response.status_code, response.json()["detail"]) == (422, text)


def test_single_claim_checks_the_image_before_date_and_category():
    response = post_claim("not-uploaded-1", receipt_date="not-a-date", category="Not A Real Category")
    assert (response.status_code, response.json()["detail"]) == (
        404, "Receipt image not found for not-uploaded-1; upload it again.")


def test_single_claim_writer_failure_gives_500(tmp_path):
    response = post_claim(stored_image(tmp_path, "r-1"), actual_currency="INR")
    assert (response.status_code, response.json()["detail"]) == (500, INR_TEXT)
    (tmp_path / "r-2.png").write_bytes(b"not an image")
    response = post_claim("r-2")
    assert response.status_code == 500
    assert response.json()["detail"].startswith("Could not build the claim file: ")
