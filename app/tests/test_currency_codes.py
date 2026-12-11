"""Gate round 2: a currency code is three letters, so it can never carry text into a formula."""
from datetime import date

import openpyxl
import pytest
from fastapi.testclient import TestClient
from PIL import Image

import convert
import lists
import main
import xlsx_writer
from xlsx_writer import Claim, ClaimHeader

client = TestClient(main.app, base_url="http://127.0.0.1")
EVIL = 'X"),1)+HYPERLINK("http://e","c")+MATCH("Y'


def make_claim(**changes):
    fields = dict(employee_name="Alex Tan", office="SG", receipt_date=date(2026, 9, 1), description="Lunch",
                  actual_currency="SGD", amount_actual=5.0, category="Coffee")
    fields.update(changes)
    return Claim(**fields)


@pytest.mark.parametrize("bad", [EVIL, "SG", "SGDX", "S1D", "", "=SGD", "S GD"])
def test_header_rejects_a_bad_currency_code(bad):
    with pytest.raises(ValueError, match="three-letter currency code"):
        ClaimHeader("Alex Tan", "SG", 2026, 9, target_currency=bad, payout_currency=bad or "SGD")
    with pytest.raises(ValueError, match="three-letter currency code"):
        ClaimHeader("Alex Tan", "SG", 2026, 9, payout_currency=bad or "!!!")


@pytest.mark.parametrize("bad", [EVIL, "MY", "RMB1", "=X"])
def test_claim_rejects_a_bad_actual_currency(bad):
    with pytest.raises(ValueError, match="three-letter currency code"):
        make_claim(actual_currency=bad)


@pytest.mark.parametrize("good", ["SGD", "IDR", "MYR", "RM", "myr", " rm "])
def test_normal_codes_still_work(good):
    assert make_claim(actual_currency=good).actual_currency == good
    header = ClaimHeader("Alex Tan", "SG", 2026, 9, payout_currency=good)
    assert header.payout_currency == convert.code(good)


def test_a_month_error_keeps_its_text():
    with pytest.raises(ValueError, match="claim month must be 1-12, got 13"):
        ClaimHeader("Alex Tan", "SG", 2026, 13, target_currency=EVIL)


@pytest.fixture
def outputs(monkeypatch, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(main, "OUTPUTS_DIR", out)
    return out


def stored(tmp_path):
    Image.new("RGB", (60, 80), "white").save(tmp_path / "r-0.png")


def body(**changes):
    item = {"receipt_id": "r-0", "receipt_date": "2026-09-01", "description": "Lunch", "actual_currency": "SGD",
            "amount_actual": 5.0, "category": "Coffee"}
    request = {"employee_name": "Alex Tan", "office": "SG", "claim_month": "2026-09", "items": [item]}
    request.update(changes)
    return request


def test_api_rejects_an_injected_header_currency(tmp_path, outputs):
    stored(tmp_path)
    response = client.post("/api/claims", json=body(target_currency=EVIL, payout_currency=EVIL))
    assert response.status_code == 422
    assert "three-letter currency code" in response.json()["detail"]
    assert not response.json()["detail"].startswith("claim_month must be YYYY-MM")
    assert list(outputs.iterdir()) == []


def test_api_rejects_an_injected_item_currency(tmp_path, outputs):
    stored(tmp_path)
    request = body()
    request["items"][0]["actual_currency"] = EVIL
    response = client.post("/api/claims", json=request)
    assert response.status_code == 422
    assert "three-letter currency code" in response.json()["detail"]
    assert list(outputs.iterdir()) == []


def test_api_single_claim_rejects_an_injected_currency(tmp_path, outputs):
    stored(tmp_path)
    request = dict(body()["items"][0], employee_name="Alex Tan", office="SG", target_currency=EVIL)
    response = client.post("/api/claim", json=request)
    assert response.status_code == 422
    assert list(outputs.iterdir()) == []


def test_glints_formula_holds_only_the_payout_code(tmp_path):
    header = ClaimHeader("Alex Tan", "SG", 2026, 9)
    image = tmp_path / "r.png"
    Image.new("RGB", (60, 80), "white").save(image)
    out = xlsx_writer.write_claims(lists.TEMPLATE_PATH, tmp_path / "c.xlsx", [(make_claim(), image)], header)
    cell = openpyxl.load_workbook(out)["Expenses_for_Glints"]["H12"]
    assert cell.value == '=IF(G12="","",G12*INDEX(Expenses!$I$2:$I$9,MATCH("SGD",Expenses!$H$2:$H$9,0)))'
