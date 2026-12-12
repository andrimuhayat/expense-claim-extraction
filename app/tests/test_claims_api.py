"""The claim file endpoints and the stored-image lookup they share."""
import logging
from datetime import date
from io import BytesIO
from pathlib import Path
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from PIL import Image

import bi_rates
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


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture
def outputs(tmp_path, monkeypatch):
    """Committed rates for closed months, and claim files kept in a temporary folder."""
    monkeypatch.setattr(bi_rates, "today", lambda: date(2026, 12, 11))
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(main, "OUTPUTS_DIR", out)
    return out


def stored(tmp_path, rid):
    Image.new("RGB", (40, 40), "white").save(tmp_path / f"{rid}.png")
    return rid


def item(rid, receipt_date="2026-09-05", currency="SGD", amount=10.0, category="Coffee", **extra):
    return {"receipt_id": rid, "receipt_date": receipt_date, "description": "Item", "actual_currency": currency,
            "amount_actual": amount, "category": category, **extra}


def body(items, **overrides):
    return {"employee_name": "Alex Tan", "office": "SG", "claim_month": "2026-09", "items": items, **overrides}


def workbook(response):
    return load_workbook(BytesIO(response.content))


def test_three_item_claim_returns_the_workbook(outputs, tmp_path):
    items = [{**item(stored(tmp_path, f"rid-{i}")), "description": f"Item {i}"} for i in range(3)]
    r = client.post("/api/claims", json=body(items))
    assert r.status_code == 200
    assert r.headers["content-type"] == XLSX
    assert 'filename="Alex-Tan-2026-09-3receipts.xlsx"' in r.headers["content-disposition"]
    wb = workbook(r)
    assert [wb["Expenses"][f"A{n}"].value for n in (12, 13, 14)] == [1, 2, 3]
    assert [wb["Expenses"][f"C{n}"].value for n in (12, 13, 14)] == ["Item 0", "Item 1", "Item 2"]
    assert len(wb["Receipt"]._images) == 3
    assert [p.name for p in outputs.iterdir()] == ["Alex-Tan-2026-09-3receipts.xlsx"]


def test_header_fields_reach_the_file(outputs, tmp_path):
    r = client.post("/api/claims", json=body(
        [item(stored(tmp_path, "rid-1"), currency="MYR", client="Client A", chargeable="Yes to other entity",
              chargeable_other_entity="Acme Sub")],
        office="ID", payout_currency="MYR", validated_by="Sam Lee", business_director="Jo Lim", director="Kim Park"))
    assert r.status_code == 200
    e = workbook(r)["Expenses"]
    assert [e[f"D{n}"].value for n in range(2, 6)] == ["Alex Tan", "MYR", "September", "ID"]
    assert (e["C68"].value, e["B75"].value, e["D75"].value) == ("Sam Lee", "Jo Lim", "Kim Park")
    assert (e["I12"].value, e["L12"].value, e["M12"].value) == ("Client A", "Yes to other entity", "Acme Sub")


def test_amounts_reach_column_f_unchanged(outputs, tmp_path):
    amounts = [1234567.89, 44000, 55, 12.34]
    r = client.post("/api/claims", json=body([item(stored(tmp_path, f"rid-{i}"), amount=a)
                                              for i, a in enumerate(amounts)]))
    assert r.status_code == 200
    assert [workbook(r)["Expenses"][f"F{n}"].value for n in range(12, 16)] == [1234567.89, 44000, 55, 12.34]


@pytest.mark.parametrize("amount", ["55", True])
def test_amount_of_wrong_type_is_422(outputs, tmp_path, amount):
    r = client.post("/api/claims", json=body([item(stored(tmp_path, "rid-1"), amount=amount)]))
    assert r.status_code == 422


def test_amount_nan_is_422(outputs, tmp_path):
    raw = ('{"employee_name": "Alex Tan", "office": "SG", "claim_month": "2026-09", "items": [{"receipt_id": "%s", '
           '"receipt_date": "2026-09-05", "description": "x", "actual_currency": "SGD", "amount_actual": NaN, '
           '"category": "Coffee"}]}') % stored(tmp_path, "rid-1")
    assert client.post("/api/claims", content=raw, headers={"content-type": "application/json"}).status_code == 422


def test_missing_field_is_422(outputs):
    assert client.post("/api/claims", json={"office": "SG", "claim_month": "2026-09", "items": []}).status_code == 422


@pytest.mark.parametrize("case, status, detail", [
    ("empty items", 422, "At least one receipt is required."),
    ("claim_month September", 422, "claim_month must be YYYY-MM: "),
    ("claim_month 2026-13", 422, "claim_month must be YYYY-MM: claim month must be 1-12, got 13"),
    ("receipt_id not-uploaded-1", 404, "Receipt image not found for not-uploaded-1; upload it again."),
    ("receipt_id * with a file present", 404, "Receipt image not found for *; upload it again."),
    ("receipt_date not-a-date", 422, "date must be YYYY-MM-DD"),
    ("category Not A Real Category", 422, "'Not A Real Category' is not one of the template's fixed categories"),
    ("chargeable Maybe", 422, "'Maybe' is not one of the template's fixed Chargeable? values"),
])
def test_checks_answer_with_the_ticket_texts(outputs, tmp_path, case, status, detail):
    rid = stored(tmp_path, "rid-1")
    payload = {
        "empty items": body([]),
        "claim_month September": body([item(rid)], claim_month="September"),
        "claim_month 2026-13": body([item(rid)], claim_month="2026-13"),
        "receipt_id not-uploaded-1": body([item("not-uploaded-1")]),
        "receipt_id * with a file present": body([item("*")]),
        "receipt_date not-a-date": body([item(rid, receipt_date="not-a-date")]),
        "category Not A Real Category": body([item(rid, category="Not A Real Category")]),
        "chargeable Maybe": body([item(rid, chargeable="Maybe")]),
    }[case]
    r = client.post("/api/claims", json=payload)
    assert r.status_code == status
    assert r.json()["detail"].startswith(detail)
    assert list(outputs.iterdir()) == []


def test_image_check_runs_before_date_check_for_one_item(outputs):
    r = client.post("/api/claims", json=body([item("not-uploaded-1", receipt_date="not-a-date")]))
    assert r.status_code == 404


def test_items_are_checked_in_order(outputs, tmp_path):
    rid = stored(tmp_path, "rid-1")
    r = client.post("/api/claims", json=body([item(rid, receipt_date="not-a-date"), item("not-uploaded-2")]))
    assert (r.status_code, r.json()["detail"]) == (422, "date must be YYYY-MM-DD")


def test_writer_failure_is_500(outputs, tmp_path):
    rid = stored(tmp_path, "rid-1")
    r = client.post("/api/claims", json=body([item(rid)] * 55))
    assert r.status_code == 500
    assert r.json()["detail"] == ("Could not build the claim file: "
                                  "55 claims exceed the template's data range (rows 12-65, 54 max)")


def test_unreadable_image_is_500_and_leaves_no_file(outputs, tmp_path):
    (tmp_path / "rid-bad.png").write_bytes(b"not an image")
    r = client.post("/api/claims", json=body([item("rid-bad")]))
    assert r.status_code == 500
    assert r.json()["detail"].startswith("Could not build the claim file: ")
    assert list(outputs.iterdir()) == []


@pytest.mark.parametrize("name", ["../../evil", "a/b\\c", "x\ty"])
def test_employee_name_cannot_leave_outputs(outputs, tmp_path, name):
    r = client.post("/api/claims", json=body([item(stored(tmp_path, "rid-1"))], employee_name=name))
    assert r.status_code == 200
    files = list(outputs.iterdir())
    assert len(files) == 1 and files[0].parent == outputs
    assert "/" not in files[0].name and "\\" not in files[0].name
    assert not (tmp_path / "evil-2026-09-1receipts.xlsx").exists()


def test_single_claim_unknown_id_is_404(outputs):
    r = client.post("/api/claim", json={**item("not-uploaded-1"), "employee_name": "Alex Tan", "office": "ID"})
    assert (r.status_code, r.json()["detail"]) == (404, "Receipt image not found for not-uploaded-1; upload it again.")


def test_single_claim_takes_month_and_payout_from_receipt_and_office(outputs, tmp_path):
    rid = stored(tmp_path, "abcdef12-3456")
    r = client.post("/api/claim", json={**item(rid, "2026-09-01", "SGD", 1.0, "Coffee"),
                                        "employee_name": "Alex Tan", "office": "ID"})
    assert r.status_code == 200 and r.headers["content-type"] == XLSX
    assert 'filename="Alex-Tan-2026-09-abcdef12.xlsx"' in r.headers["content-disposition"]
    wb = workbook(r)
    assert (wb["Expenses"]["D4"].value, wb["Expenses"]["D3"].value) == ("September", "IDR")
    assert len(wb["Receipt"]._images) == 1


@pytest.mark.parametrize("field, value, status, detail", [
    ("receipt_date", "not-a-date", 422, "date must be YYYY-MM-DD"),
    ("category", "Not A Real Category", 422, "'Not A Real Category' is not one of the template's fixed categories"),
])
def test_single_claim_checks(outputs, tmp_path, field, value, status, detail):
    r = client.post("/api/claim", json={**item(stored(tmp_path, "rid-1"), **{}), field: value,
                                        "employee_name": "Alex Tan", "office": "ID"})
    assert r.status_code == status and r.json()["detail"].startswith(detail)


def test_single_claim_writer_failure_is_500(outputs, tmp_path):
    (tmp_path / "rid-bad.png").write_bytes(b"not an image")
    r = client.post("/api/claim", json={**item("rid-bad"), "employee_name": "Alex Tan", "office": "ID"})
    assert r.status_code == 500 and r.json()["detail"].startswith("Could not build the claim file: ")


@pytest.mark.parametrize("field", ["payout_currency", "target_currency"])
def test_header_currency_that_is_not_a_3_letter_code_is_422(outputs, tmp_path, field):
    r = client.post("/api/claims", json=body([item(stored(tmp_path, "rid-1"))], **{field: 'X")'}))
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"] == ["body", field]
    assert list(outputs.iterdir()) == []


def test_single_claim_target_currency_that_is_not_a_3_letter_code_is_422(outputs, tmp_path):
    payload = {**item(stored(tmp_path, "rid-1")), "employee_name": "Alex Tan", "office": "SG",
               "target_currency": 'X")'}
    r = client.post("/api/claim", json=payload)
    assert (r.status_code, r.json()["detail"][0]["loc"]) == (422, ["body", "target_currency"])


@pytest.mark.parametrize("value", ["SGD", " sgd ", "rm", "RM"])
def test_header_currency_codes_and_aliases_are_accepted(outputs, tmp_path, value):
    r = client.post("/api/claims", json=body([item(stored(tmp_path, "rid-1"))], payout_currency=value))
    assert r.status_code == 200


@pytest.mark.parametrize("month", ["2026-9", "2026-09\n", " 2026-09"])
def test_claims_file_name_month_comes_from_the_parsed_month(outputs, tmp_path, month):
    r = client.post("/api/claims", json=body([item(stored(tmp_path, "rid-1"))], claim_month=month))
    assert r.status_code == 200
    assert 'filename="Alex-Tan-2026-09-1receipts.xlsx"' in r.headers["content-disposition"]
    assert [f.name for f in outputs.iterdir()] == ["Alex-Tan-2026-09-1receipts.xlsx"]


def test_single_claim_file_name_month_comes_from_the_parsed_date(outputs, tmp_path):
    payload = {**item(stored(tmp_path, "rid-1"), "2026-9-5"), "employee_name": "Alex Tan", "office": "SG"}
    r = client.post("/api/claim", json=payload)
    assert r.status_code == 200
    assert 'filename="Alex-Tan-2026-09-rid-1.xlsx"' in r.headers["content-disposition"]


@pytest.mark.parametrize("name", ["A" * 300, "\U0001F600" * 300])
def test_very_long_employee_name_still_gives_a_file(outputs, tmp_path, name):
    r = client.post("/api/claims", json=body([item(stored(tmp_path, "rid-1"))], employee_name=name))
    assert r.status_code == 200
    [saved] = outputs.iterdir()
    assert len(saved.name.encode()) <= 255 and saved.name.endswith("-2026-09-1receipts.xlsx")
    assert workbook(r)["Expenses"]["D2"].value == name


def test_failed_build_keeps_the_earlier_claim_file(outputs, tmp_path):
    earlier = outputs / "Alex-Tan-2026-09-1receipts.xlsx"
    earlier.write_bytes(b"earlier good claim")
    (tmp_path / "rid-bad.png").write_bytes(b"not an image")
    r = client.post("/api/claims", json=body([item("rid-bad")]))
    assert r.status_code == 500
    assert list(outputs.iterdir()) == [earlier] and earlier.read_bytes() == b"earlier good claim"


def test_unreadable_image_detail_is_short_and_the_cause_is_logged(outputs, tmp_path, caplog):
    (tmp_path / "rid-bad.png").write_bytes(b"not an image")
    with caplog.at_level(logging.ERROR, logger="main"):
        r = client.post("/api/claims", json=body([item("rid-bad")]))
    assert r.json()["detail"] == "Could not build the claim file: UnidentifiedImageError"
    [record] = [rec for rec in caplog.records if rec.name == "main"]
    assert record.levelno == logging.ERROR and record.exc_info[0].__name__ == "UnidentifiedImageError"
    assert str(tmp_path) in record.exc_text


def test_writer_value_error_text_is_kept_and_logged(outputs, tmp_path, caplog):
    rid = stored(tmp_path, "rid-1")
    with caplog.at_level(logging.ERROR, logger="main"):
        r = client.post("/api/claims", json=body([item(rid)] * 55))
    assert r.json()["detail"].endswith("55 claims exceed the template's data range (rows 12-65, 54 max)")
    assert [rec.exc_info[0] for rec in caplog.records if rec.name == "main"] == [ValueError]


def test_more_than_100_items_is_422_before_any_image_lookup(outputs, monkeypatch):
    looked_up = []
    monkeypatch.setattr(main, "_stored_image", lambda rid: looked_up.append(rid))
    r = client.post("/api/claims", json=body([item("rid-1")] * 101))
    assert r.status_code == 422 and r.json()["detail"][0]["loc"] == ["body", "items"]
    assert looked_up == []


@pytest.mark.parametrize("field", ["employee_name", "validated_by", "description", "remarks"])
def test_text_over_1000_characters_is_422(outputs, tmp_path, field):
    rid = stored(tmp_path, "rid-1")
    long = "x" * 1001
    payload = body([item(rid, **{field: long})]) if field in ("description", "remarks") else body(
        [item(rid)], **{field: long})
    r = client.post("/api/claims", json=payload)
    assert r.status_code == 422
    assert list(outputs.iterdir()) == []


def test_single_claim_text_over_1000_characters_is_422(outputs, tmp_path):
    payload = {**item(stored(tmp_path, "rid-1"), remarks="x" * 1001), "employee_name": "Alex Tan", "office": "SG"}
    assert client.post("/api/claim", json=payload).status_code == 422


def test_bank_indonesia_rate_failure_text_reaches_the_detail(outputs, tmp_path, monkeypatch):
    import convert

    def no_rate(currency, target, year, month):
        raise RuntimeError("Bank Indonesia published no THB rate for 2026-09.")

    monkeypatch.setattr(convert, "rate_per_target", no_rate)
    r = client.post("/api/claims", json=body([item(stored(tmp_path, "rid-1"), currency="THB")]))
    assert r.status_code == 500
    assert r.json()["detail"] == "Could not build the claim file: Bank Indonesia published no THB rate for 2026-09."
    assert list(outputs.iterdir()) == []


def test_writer_error_without_text_gives_its_type(outputs, tmp_path, monkeypatch):
    import convert

    def no_rate(currency, target, year, month):
        raise KeyError()

    monkeypatch.setattr(convert, "rate_per_target", no_rate)
    r = client.post("/api/claims", json=body([item(stored(tmp_path, "rid-1"), currency="THB")]))
    assert (r.status_code, r.json()["detail"]) == (500, "Could not build the claim file: KeyError")


@pytest.mark.parametrize("path", ["/api/claims", "/api/claim"])
def test_claim_body_over_the_size_limit_is_413_before_parsing(outputs, path):
    big = b'{"x": "' + b"a" * (main.MAX_CLAIM_BODY_BYTES + 1) + b'"}'
    r = client.post(path, content=big, headers={"content-type": "application/json"})
    assert (r.status_code, r.json()["detail"]) == (413, "The claim request is too large.")
    assert list(outputs.iterdir()) == []


def test_largest_valid_claim_body_fits_the_size_limit():
    one = {f: "\U0001F600" * main.MAX_TEXT_LENGTH for f in main.ClaimItemIn.model_fields}
    whole = {f: "\U0001F600" * main.MAX_TEXT_LENGTH for f in main.ClaimsRequest.model_fields if f != "items"}
    import json
    size = len(json.dumps({**whole, "items": [one] * main.MAX_ITEMS}, ensure_ascii=False).encode())
    assert size < main.MAX_CLAIM_BODY_BYTES


def test_response_carries_its_own_build_when_another_build_replaces_the_file(outputs, tmp_path, monkeypatch):
    real_replace = main.os.replace

    def replace_then_other_build_lands(src, dst):
        real_replace(src, dst)
        Path(dst).write_bytes(b"another request's claim")  # a concurrent build with the same name

    monkeypatch.setattr(main.os, "replace", replace_then_other_build_lands)
    r = client.post("/api/claims", json=body([item(stored(tmp_path, "rid-1"))]))
    assert r.status_code == 200 and r.headers["content-type"] == XLSX
    assert r.headers["content-disposition"] == 'attachment; filename="Alex-Tan-2026-09-1receipts.xlsx"'
    assert workbook(r)["Expenses"]["D2"].value == "Alex Tan"


def test_non_ascii_name_keeps_the_encoded_file_name_header(outputs, tmp_path):
    r = client.post("/api/claims", json=body([item(stored(tmp_path, "rid-1"))], employee_name="Zoë Tan"))
    assert r.headers["content-disposition"] == "attachment; filename*=utf-8''Zo%C3%AB-Tan-2026-09-1receipts.xlsx"
