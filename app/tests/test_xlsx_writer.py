"""The claim writer: types, the Expenses and Expenses_for_Glints sheets and the rate table."""
import hashlib
from datetime import date
from pathlib import Path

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


def test_glints_sheet_mirrors_rows_and_converts_to_payout(committed_cache, alex_tan_items, tmp_path):
    header = ClaimHeader("Alex Tan", "ID", 2026, 9, validated_by="Sam Lee", business_director="Jo Lim",
                         director="Kim Park")
    wb = load_workbook(write_claims(lists.TEMPLATE_PATH, tmp_path / "c.xlsx", alex_tan_items, header))
    e, g = wb["Expenses"], wb["Expenses_for_Glints"]
    for r in (12, 13):
        assert [g[f"{c}{r}"].value for c in "ABCDEF"] == [e[f"{c}{r}"].value for c in "ABCDEF"]
    assert g["G12"].value == '=IF(E12="","",F12/INDEX(Expenses!$I$2:$I$9,MATCH(E12,Expenses!$H$2:$H$9,0)))'
    assert g["H12"].value == '=IF(G12="","",G12*INDEX(Expenses!$I$2:$I$9,MATCH("IDR",Expenses!$H$2:$H$9,0)))'
    assert g["I12"].value == g["J12"].value == "Client A"
    assert (g["K12"].value, g["L12"].value, g["M12"].value, g["O12"].value) == (
        "Project A", "PRJ-0001", "Yes to client", e["N12"].value)
    assert (g["G11"].value, g["H11"].value, g["G67"].value, g["H67"].value) == (
        "Amount in SGD", "Amount in IDR", "Total SGD", "Total IDR")
    for ws in (e, g):
        assert (ws["C68"].value, ws["B75"].value, ws["D75"].value) == ("Sam Lee", "Jo Lim", "Kim Park")
        assert [ws[f"D{r}"].value for r in range(2, 7)] == ["Alex Tan", "IDR", "September", "ID", "In 'Receipt' tab"]
    assert (e["G66"].value, g["G66"].value, g["H66"].value) == ("=SUM(G2:G65)", "=SUM(G2:G65)", "=SUM(H12:H65)")


def test_empty_validated_by_empties_c68_and_none_keeps_template(committed_cache, alex_tan_items, tmp_path):
    header = ClaimHeader("Alex Tan", "ID", 2026, 9, validated_by="")
    wb = load_workbook(write_claims(lists.TEMPLATE_PATH, tmp_path / "c.xlsx", alex_tan_items, header))
    assert wb["Expenses"]["C68"].value is None
    template = load_workbook(lists.TEMPLATE_PATH)["Expenses"]
    kept = load_workbook(write_claims(lists.TEMPLATE_PATH, tmp_path / "d.xlsx", alex_tan_items))["Expenses"]
    assert (kept["C68"].value, kept["B75"].value) == (template["C68"].value, template["B75"].value)


def test_refused_writes_leave_no_file(tmp_path, committed_cache):
    out = tmp_path / "c.xlsx"
    with pytest.raises(ValueError, match="write_claims needs at least one \\(Claim, receipt_image_path\\) item"):
        write_claims(lists.TEMPLATE_PATH, out, [])
    with pytest.raises(ValueError, match="55 claims exceed the template's data range \\(rows 12-65, 54 max\\)"):
        write_claims(lists.TEMPLATE_PATH, out, [(claim(), png(tmp_path, "a"))] * 55)
    seven = ["USD", "EUR", "GBP", "AUD", "JPY", "THB", "MYR"]  # plus SGD and IDR makes 9
    with pytest.raises(ValueError, match="9 currencies need rates, but the template's rate table \\(H2:I9\\) holds 8."):
        write_claims(lists.TEMPLATE_PATH, out, [(claim(actual_currency=c), png(tmp_path, "a")) for c in seven])
    assert not out.exists()


def test_long_remark_widens_and_short_values_keep_width(committed_cache, tmp_path):
    item = (claim(remarks="x" * 82, project_code="PRJ-0001", project="P" * 20), png(tmp_path, "a"))
    wb = load_workbook(write_claims(lists.TEMPLATE_PATH, tmp_path / "c.xlsx", [item]))
    assert wb["Expenses"].column_dimensions["N"].width == 84
    assert wb["Expenses_for_Glints"].column_dimensions["O"].width == 84
    assert wb["Expenses"].column_dimensions["K"].width == pytest.approx(31.1)
    assert wb["Expenses"].column_dimensions["J"].width == 22  # the template sets no width for J


def test_width_is_capped_at_120(committed_cache, tmp_path):
    wb = load_workbook(write_claims(lists.TEMPLATE_PATH, tmp_path / "c.xlsx",
                                    [(claim(remarks="x" * 300), png(tmp_path, "a"))]))
    assert wb["Expenses"].column_dimensions["N"].width == 120


def test_user_text_starting_with_equals_is_saved_as_text(committed_cache, tmp_path):
    """A description or name such as =HYPERLINK(...) must not become a live formula in finance's Excel."""
    evil = "=1+1"
    text = dict(description=evil, country_of_booking=evil, client=evil, project=evil, project_code=evil,
                chargeable_other_entity=evil, remarks=evil)
    header = ClaimHeader(evil, "ID", 2026, 9, validated_by=evil, business_director=evil, director=evil)
    wb = load_workbook(write_claims(lists.TEMPLATE_PATH, tmp_path / "c.xlsx",
                                    [(claim(**text), png(tmp_path, "r1"))], header))
    cells = {"Expenses": ["D2", "C68", "B75", "D75", "C12", "D12", "I12", "J12", "K12", "M12", "N12"],
             "Expenses_for_Glints": ["D2", "C68", "B75", "D75", "C12", "D12", "I12", "J12", "K12", "L12", "N12",
                                     "O12"]}
    for sheet, refs in cells.items():
        for ref in refs:
            assert (sheet, ref, wb[sheet][ref].value, wb[sheet][ref].data_type) == (sheet, ref, evil, "s")


@pytest.mark.parametrize("field", ["target_currency", "payout_currency"])
def test_header_currency_that_is_not_a_3_letter_code_is_refused(field):
    with pytest.raises(ValueError, match="is not a 3-letter currency code"):
        ClaimHeader("Alex Tan", "ID", 2026, 9, **{field: 'X")'})


def test_failed_template_copy_leaves_no_file(tmp_path, monkeypatch):
    import xlsx_writer

    def disk_full(src, dst):
        Path(dst).write_bytes(b"half a template")
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(xlsx_writer.shutil, "copyfile", disk_full)
    out = tmp_path / "c.xlsx"
    with pytest.raises(OSError):
        write_claims(lists.TEMPLATE_PATH, out, [(claim(), png(tmp_path, "r1"))])
    assert not out.exists()
