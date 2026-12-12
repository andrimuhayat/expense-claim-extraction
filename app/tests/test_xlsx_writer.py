"""The claim writer: types, the Expenses and Expenses_for_Glints sheets and the rate table."""
import hashlib
from datetime import date

import pytest
from openpyxl import load_workbook
from PIL import Image

import bi_rates
import convert
import lists
from xlsx_writer import Claim, ClaimHeader, write_claims


def claim(**overrides) -> Claim:
    fields = dict(employee_name="Alex Tan", office="ID", receipt_date=date(2026, 9, 30), description="Transport",
                  actual_currency="MYR", amount_actual=55.0, category="Taxi")
    return Claim(**{**fields, **overrides})


def test_category_outside_template_list_is_refused():
    with pytest.raises(ValueError, match="'Not A Real Category' is not one of the template's fixed categories"):
        claim(category="Not A Real Category")


def test_chargeable_outside_template_list_is_refused_and_each_option_accepted():
    with pytest.raises(ValueError, match="'Maybe' is not one of the template's fixed Chargeable\\? values"):
        claim(chargeable="Maybe")
    for option in lists.CHARGEABLE_OPTIONS:
        assert claim(chargeable=option).chargeable == option


def test_claim_month_outside_1_to_12_is_refused():
    with pytest.raises(ValueError, match="claim month must be 1-12, got 13"):
        ClaimHeader("Alex Tan", "ID", 2026, 13)


def test_header_normalizes_currencies_and_defaults_payout_to_office():
    assert ClaimHeader("Alex Tan", "ID", 2026, 9).payout_currency == "IDR"
    assert ClaimHeader("A", "MY", 2026, 9, payout_currency=" rm ").payout_currency == "MYR"
    h = ClaimHeader.from_first_claim(claim(receipt_date=date(2026, 9, 30)))
    assert (h.employee_name, h.office, h.claim_year, h.claim_month, h.target_currency) == (
        "Alex Tan", "ID", 2026, 9, "SGD")


@pytest.fixture
def committed_cache(monkeypatch):
    """Rates come from the committed app/.bi_daily_cache.json: September and October 2026 are closed months."""
    monkeypatch.setattr(bi_rates, "today", lambda: date(2026, 12, 11))


def png(tmp_path, name, size=(40, 40)):
    path = tmp_path / f"{name}.png"
    Image.new("RGB", size, "white").save(path)
    return path


@pytest.fixture
def alex_tan_items(tmp_path):
    common = dict(client="Client A", project="Project A", project_code="PRJ-0001")
    return [
        (claim(chargeable="Yes to client", remarks="KLIA Ekspres: single trip", **common), png(tmp_path, "r1")),
        (claim(receipt_date=date(2026, 10, 2), description="Meals", actual_currency="IDR", amount_actual=44000,
               category="Coffee", **common), png(tmp_path, "r2")),
    ]


def test_expenses_header_and_rows(committed_cache, alex_tan_items, tmp_path):
    ws = load_workbook(write_claims(lists.TEMPLATE_PATH, tmp_path / "c.xlsx", alex_tan_items))["Expenses"]
    assert [ws[f"D{r}"].value for r in range(2, 7)] == ["Alex Tan", "IDR", "September", "ID", "In 'Receipt' tab"]
    assert [ws["A12"].value, ws["A13"].value] == [1, 2]
    assert ws["B12"].value.date() == date(2026, 9, 30)
    assert (ws["C12"].value, ws["E12"].value, ws["F12"].value, ws["H12"].value) == ("Transport", "MYR", 55.0, "Taxi")
    assert (ws["I12"].value, ws["K12"].value, ws["L12"].value, ws["N12"].value) == (
        "Client A", "PRJ-0001", "Yes to client", "KLIA Ekspres: single trip")
    assert ws["G12"].value == '=IF(E12="","",F12/INDEX($I$2:$I$9,MATCH(E12,$H$2:$H$9,0)))'
    assert ws["G13"].value == '=IF(E13="","",F13/INDEX($I$2:$I$9,MATCH(E13,$H$2:$H$9,0)))'


def test_rm_is_written_as_myr(committed_cache, tmp_path):
    out = write_claims(lists.TEMPLATE_PATH, tmp_path / "c.xlsx", [(claim(actual_currency="RM"), png(tmp_path, "a"))])
    ws = load_workbook(out)["Expenses"]
    assert ws["E12"].value == "MYR"
    assert [ws[f"H{r}"].value for r in (2, 3, 4, 5)] == ["SGD", "IDR", "MYR", None]


def test_rate_table_from_committed_cache(committed_cache, alex_tan_items, tmp_path, monkeypatch):
    calls = []
    real = convert.rate_per_target
    monkeypatch.setattr(convert, "rate_per_target", lambda c, t, y, m: calls.append((y, m)) or real(c, t, y, m))
    ws = load_workbook(write_claims(lists.TEMPLATE_PATH, tmp_path / "c.xlsx", alex_tan_items))["Expenses"]
    # openpyxl saves floats as "%.16g": one digit more than Excel keeps, one less than repr.
    assert [(ws[f"H{r}"].value, ws[f"I{r}"].value) for r in (2, 3, 4)] == [
        ("SGD", 1), ("IDR", 14143.4), ("MYR", pytest.approx(14143.4 / 4436.59, rel=1e-15))]
    assert ws["I4"].value == pytest.approx(3.187898814, rel=1e-9)
    assert all(ws[f"I{r}"].number_format == "#,##0.0000" for r in (2, 3, 4))
    assert ws["H1"].value is None and all(ws[f"{c}{r}"].value is None for c in "HI" for r in range(5, 10))
    assert (ws["G11"].value, ws["G67"].value) == ("Amount in SGD", "Total SGD")
    assert calls and set(calls) == {(2026, 9)}


def test_unused_rows_empty_sheets_kept_template_unchanged(committed_cache, alex_tan_items, tmp_path):
    before = hashlib.sha256(lists.TEMPLATE_PATH.read_bytes()).hexdigest()
    wb = load_workbook(write_claims(lists.TEMPLATE_PATH, tmp_path / "c.xlsx", alex_tan_items))
    assert hashlib.sha256(lists.TEMPLATE_PATH.read_bytes()).hexdigest() == before
    assert wb.sheetnames == ["Expenses", "Expenses_for_Glints", "Receipt", "Lists"]
    for name in ("Expenses", "Expenses_for_Glints"):
        ws = wb[name]
        assert all(ws.cell(r, c).value is None for r in range(14, 66) for c in range(1, ws.max_column + 1))


def test_sgd_only_claim_makes_no_rate_lookup(tmp_path, monkeypatch):
    def fail(*a):
        raise AssertionError("rate lookup called")

    monkeypatch.setattr(convert, "rate_per_target", fail)
    monkeypatch.setattr(bi_rates, "monthly_sell_rate", fail)
    item = (claim(office="SG", actual_currency="SGD", amount_actual=20.0), png(tmp_path, "a"))
    ws = load_workbook(write_claims(lists.TEMPLATE_PATH, tmp_path / "c.xlsx", [item]))["Expenses"]
    assert (ws["H2"].value, ws["I2"].value, ws["H3"].value) == ("SGD", 1, None)
