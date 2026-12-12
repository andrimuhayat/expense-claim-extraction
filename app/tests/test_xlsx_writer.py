"""The claim writer, part A: claim validation, the data sheets, the rate table and the column widths."""
import hashlib
import shutil
from datetime import date
from pathlib import Path

import pytest
from openpyxl import load_workbook
from PIL import Image as PILImage

import bi_rates
import convert
import lists
import xlsx_writer
from xlsx_writer import Claim, ClaimHeader, InvalidClaim, write_claim, write_claims

AC1_HEADER = ClaimHeader("Alex Tan", "ID", 2026, 9)
DATA_SHEETS = ("Expenses", "Expenses_for_Glints")
SEAMS = [(xlsx_writer, "rate_per_target"), (convert, "rate_per_target"), (bi_rates, "monthly_sell_rate")]


def claim(**over):
    fields = dict(employee_name="Alex Tan", office="ID", receipt_date=date(2026, 9, 30), description="Transport",
                  actual_currency="MYR", amount_actual=55.0, category="Taxi")
    return Claim(**{**fields, **over})


@pytest.fixture
def png(tmp_path):
    path = tmp_path / "receipt.png"
    PILImage.new("RGB", (40, 40), "white").save(path)
    return path


def ac1_items(png):
    return [
        (claim(client="Client A", project="Project A", project_code="PRJ-0001", chargeable="Yes to client",
               remarks="KLIA Ekspres: single trip"), png),
        (claim(receipt_date=date(2026, 10, 2), description="Meals", actual_currency="IDR", amount_actual=44000,
               category="Coffee"), png),
    ]


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(tmp_path, items, header=None, template=lists.TEMPLATE_PATH, name="c.xlsx"):
    return load_workbook(write_claims(template, tmp_path / name, items, header))


def template_cells(sheet, *cells):
    wb = load_workbook(lists.TEMPLATE_PATH, read_only=True)
    try:
        return [wb[sheet][c].value for c in cells]
    finally:
        wb.close()


def empty_rows(ws, first, last=65):
    return all(v is None for row in ws.iter_rows(min_row=first, max_row=last, values_only=True) for v in row)


def test_category_outside_the_template_list_is_refused():
    with pytest.raises(InvalidClaim) as error:
        claim(category="Not A Real Category")
    assert isinstance(error.value, ValueError)
    assert str(error.value) == f"'Not A Real Category' is not one of the template's fixed categories: {lists.CATEGORIES}"


def test_chargeable_outside_the_template_list_is_refused():
    with pytest.raises(InvalidClaim) as error:
        claim(chargeable="Maybe")
    assert str(error.value) == f"'Maybe' is not one of the template's fixed Chargeable? values: {lists.CHARGEABLE_OPTIONS}"


@pytest.mark.parametrize("month", [0, 13])
def test_claim_month_outside_1_to_12_is_refused(month):
    with pytest.raises(InvalidClaim) as error:
        ClaimHeader("Alex Tan", "ID", 2026, month)
    assert str(error.value) == f"claim month must be 1-12, got {month}"


@pytest.mark.parametrize("value", lists.CHARGEABLE_OPTIONS + [None, ""])
def test_each_chargeable_option_and_a_blank_value_are_accepted(value):
    assert claim(chargeable=value).chargeable == value


def test_header_normalizes_currencies_and_defaults_payout_to_the_office_currency():
    def currencies(header):
        return header.target_currency, header.payout_currency

    assert currencies(ClaimHeader("Alex Tan", "ID", 2026, 9)) == ("SGD", "IDR")
    assert ClaimHeader("Alex Tan", "ID", 2026, 9, target_currency=" sgd ").target_currency == "SGD"
    assert ClaimHeader("Alex Tan", "ID", 2026, 9, payout_currency="rm").payout_currency == "MYR"
    assert ClaimHeader("Alex Tan", "MY", 2026, 9).payout_currency == "MYR"
    assert ClaimHeader("Alex Tan", "XX", 2026, 9).payout_currency == "SGD"
    assert ClaimHeader("Alex Tan", "ID", 2026, 9, payout_currency="").payout_currency == "IDR"


def test_header_from_first_claim_takes_employee_office_target_and_receipt_month():
    header = ClaimHeader.from_first_claim(claim(receipt_date=date(2026, 10, 2)))
    assert (header.employee_name, header.office, header.claim_year, header.claim_month,
            header.target_currency, header.payout_currency) == ("Alex Tan", "ID", 2026, 10, "SGD", "IDR")


def test_header_cells_and_expenses_rows_hold_the_claim(tmp_path, png):
    wb = write(tmp_path, ac1_items(png), AC1_HEADER)
    for name in DATA_SHEETS:
        assert [wb[name][f"D{r}"].value for r in range(2, 7)] == ["Alex Tan", "IDR", "September", "ID", "In 'Receipt' tab"]
    ws = wb["Expenses"]
    assert [ws["A12"].value, ws["A13"].value] == [1, 2]
    assert ws["B12"].value.date() == date(2026, 9, 30)
    assert [ws[f"{c}12"].value for c in "CEFHIJKLN"] == ["Transport", "MYR", 55.0, "Taxi", "Client A", "Project A",
                                                       "PRJ-0001", "Yes to client", "KLIA Ekspres: single trip"]
    assert ws["G12"].value == '=IF(E12="","",F12/INDEX($I$2:$I$9,MATCH(E12,$H$2:$H$9,0)))'
    assert ws["G13"].value == '=IF(E13="","",F13/INDEX($I$2:$I$9,MATCH(E13,$H$2:$H$9,0)))'
    assert [ws[f"{c}13"].value for c in "CDEFH"] == ["Meals", None, "IDR", 44000, "Coffee"]


def test_client_sheet_repeats_the_rows_with_the_payout_formula(tmp_path, png):
    wb = write(tmp_path, ac1_items(png), AC1_HEADER)
    expenses, glints = wb["Expenses"], wb["Expenses_for_Glints"]
    for r in (12, 13):
        assert [glints[f"{c}{r}"].value for c in "ABCDEF"] == [expenses[f"{c}{r}"].value for c in "ABCDEF"]
    assert [glints[f"{c}12"].value for c in "IJKLMO"] == ["Client A", "Client A", "Project A", "PRJ-0001",
                                                         "Yes to client", expenses["N12"].value]
    assert glints["G12"].value == '=IF(E12="","",F12/INDEX(Expenses!$I$2:$I$9,MATCH(E12,Expenses!$H$2:$H$9,0)))'
    assert glints["H12"].value == '=IF(G12="","",G12*INDEX(Expenses!$I$2:$I$9,MATCH("IDR",Expenses!$H$2:$H$9,0)))'
    assert glints["H13"].value == '=IF(G13="","",G13*INDEX(Expenses!$I$2:$I$9,MATCH("IDR",Expenses!$H$2:$H$9,0)))'


@pytest.mark.parametrize("header, target, payout", [
    (AC1_HEADER, "SGD", "IDR"),
    (ClaimHeader("Alex Tan", "ID", 2026, 9, target_currency="USD", payout_currency="MYR"), "USD", "MYR"),
])
def test_labels_follow_the_target_and_payout_currencies(tmp_path, png, header, target, payout):
    wb = write(tmp_path, ac1_items(png), header)
    expenses, glints = wb["Expenses"], wb["Expenses_for_Glints"]
    assert (expenses["G11"].value, expenses["G67"].value) == (f"Amount in {target}", f"Total {target}")
    assert [glints[c].value for c in ("G11", "H11", "G67", "H67")] == [
        f"Amount in {target}", f"Amount in {payout}", f"Total {target}", f"Total {payout}"]
    assert expenses["G66"].value == template_cells("Expenses", "G66")[0]
    assert [glints["G66"].value, glints["H66"].value] == template_cells("Expenses_for_Glints", "G66", "H66")


def test_sign_off_names_are_written_on_both_sheets(tmp_path, png):
    header = ClaimHeader("Alex Tan", "ID", 2026, 9, validated_by="Sam Lee", business_director="Jo Lim",
                         director="Kim Park")
    wb = write(tmp_path, ac1_items(png), header)
    for name in DATA_SHEETS:
        assert [wb[name][c].value for c in ("C68", "B75", "D75")] == ["Sam Lee", "Jo Lim", "Kim Park"]


@pytest.fixture
def signed_template(tmp_path):
    path = tmp_path / "signed-template.xlsx"
    shutil.copyfile(lists.TEMPLATE_PATH, path)
    wb = load_workbook(path)
    for name in DATA_SHEETS:
        wb[name]["C68"] = "Finance Lead"
    wb.save(path)
    return path


@pytest.mark.parametrize("validated_by, expected", [(None, "Finance Lead"), ("", None), ("Sam Lee", "Sam Lee")])
def test_validated_by_none_keeps_c68_and_an_empty_string_empties_it(tmp_path, png, signed_template,
                                                                    validated_by, expected):
    header = ClaimHeader("Alex Tan", "ID", 2026, 9, validated_by=validated_by)
    wb = write(tmp_path, ac1_items(png), header, template=signed_template)
    assert [wb[name]["C68"].value for name in DATA_SHEETS] == [expected, expected]


def test_blank_directors_keep_the_template_text(tmp_path, png):
    header = ClaimHeader("Alex Tan", "ID", 2026, 9, business_director="", director=None)
    wb = write(tmp_path, ac1_items(png), header)
    for name in DATA_SHEETS:
        assert [wb[name]["B75"].value, wb[name]["D75"].value] == template_cells(name, "B75", "D75")


def test_rows_after_the_claim_stay_empty_and_the_template_is_untouched(tmp_path, png):
    before = sha256(lists.TEMPLATE_PATH)
    wb = write(tmp_path, ac1_items(png), AC1_HEADER)
    assert all(empty_rows(wb[name], 14) for name in DATA_SHEETS)
    assert wb.sheetnames == ["Expenses", "Expenses_for_Glints", "Receipt", "Lists"]
    assert sha256(lists.TEMPLATE_PATH) == before


def test_a_reused_claim_file_is_cleared_before_writing(tmp_path, png):
    used = write_claims(lists.TEMPLATE_PATH, tmp_path / "used.xlsx", [(claim(), png)] * 3, AC1_HEADER)
    wb = write(tmp_path, [(claim(description="Again"), png)], AC1_HEADER, template=used)
    for name in DATA_SHEETS:
        assert (wb[name]["A12"].value, wb[name]["C12"].value) == (1, "Again")
        assert empty_rows(wb[name], 13)


def test_a_template_without_the_client_sheet_fills_expenses_only(tmp_path, png):
    path = tmp_path / "no-client-sheet.xlsx"
    shutil.copyfile(lists.TEMPLATE_PATH, path)
    wb = load_workbook(path)
    del wb["Expenses_for_Glints"]
    wb.save(path)
    wb = write(tmp_path, ac1_items(png), AC1_HEADER, template=path)
    assert wb.sheetnames == ["Expenses", "Receipt", "Lists"]
    assert wb["Expenses"]["D2"].value == "Alex Tan"


def test_54_items_fill_rows_12_to_65(tmp_path, png):
    ws = write(tmp_path, [(claim(), png)] * 54, AC1_HEADER)["Expenses"]
    assert (ws["A65"].value, ws["C65"].value) == (54, "Transport")


def test_empty_and_oversized_item_lists_are_refused_without_a_file(tmp_path, png):
    output = tmp_path / "c.xlsx"
    with pytest.raises(InvalidClaim) as error:
        write_claims(lists.TEMPLATE_PATH, output, [])
    assert str(error.value) == "write_claims needs at least one (Claim, receipt_image_path) item"
    with pytest.raises(InvalidClaim) as error:
        write_claims(lists.TEMPLATE_PATH, output, [(claim(), png)] * 55)
    assert str(error.value) == "55 claims exceed the template's data range (rows 12-65, 54 max)"
    assert not output.exists()


def test_write_claim_takes_the_header_from_the_claim(tmp_path, png):
    path = write_claim(lists.TEMPLATE_PATH, tmp_path / "one.xlsx", claim(receipt_date=date(2026, 9, 1)), png)
    ws = load_workbook(path)["Expenses"]
    assert (ws["D3"].value, ws["D4"].value, ws["A12"].value) == ("IDR", "September", 1)


def test_rate_table_comes_from_the_committed_cache_at_the_header_month(monkeypatch, tmp_path, png):
    months, real = [], bi_rates.monthly_sell_rate

    def recorder(currency, year, month):
        months.append((year, month))
        return real(currency, year, month)

    monkeypatch.setattr(bi_rates, "monthly_sell_rate", recorder)
    ws = write(tmp_path, ac1_items(png), AC1_HEADER)["Expenses"]
    # openpyxl saves numbers as "%.16g", so a reloaded rate matches to 16 significant digits.
    assert [(ws[f"H{r}"].value, ws[f"I{r}"].value) for r in (2, 3, 4)] == [
        ("SGD", 1), ("IDR", 14143.4), ("MYR", pytest.approx(14143.4 / 4436.59, rel=1e-15))]
    assert type(ws["I2"].value) is int
    assert {ws[f"I{r}"].number_format for r in (2, 3, 4)} == {"#,##0.0000"}
    assert all(ws[c].value is None for c in ["H1"] + [f"{col}{r}" for col in "HI" for r in range(5, 10)])
    assert months and set(months) == {(2026, 9)}


def test_sgd_only_claim_makes_no_rate_lookup(monkeypatch, tmp_path, png):
    for module, name in SEAMS:
        monkeypatch.setattr(module, name, lambda *a: pytest.fail("a rate lookup was made"))
    sgd = claim(office="SG", actual_currency="SGD", amount_actual=12.0, category="Coffee")
    ws = write(tmp_path, [(sgd, png)])["Expenses"]
    assert (ws["H2"].value, ws["I2"].value, ws["H3"].value) == ("SGD", 1, None)


class LookupReached(Exception):
    pass


@pytest.mark.parametrize("module, name", SEAMS)
def test_every_rate_seam_is_on_the_lookup_path(monkeypatch, tmp_path, png, module, name):
    def reached(*args):
        raise LookupReached

    monkeypatch.setattr(module, name, reached)
    output = tmp_path / "c.xlsx"
    with pytest.raises(LookupReached):
        write_claims(lists.TEMPLATE_PATH, output, [(claim(office="SG"), png)])
    assert not output.exists()


def test_more_than_8_currencies_are_refused_before_any_lookup(tmp_path, png):
    items = [(claim(actual_currency=c), png) for c in ("AUD", "CAD", "CHF", "EUR", "GBP", "HKD", "JPY")]
    output = tmp_path / "c.xlsx"
    with pytest.raises(InvalidClaim) as error:
        write_claims(lists.TEMPLATE_PATH, output, items)
    assert str(error.value) == "9 currencies need rates, but the template's rate table (H2:I9) holds 8."
    assert not output.exists()


def test_currency_codes_are_normalized_and_listed_once(tmp_path, png):
    items = [(claim(actual_currency=c), png) for c in (" rm ", "MYR", "usd")]
    ws = write(tmp_path, items, AC1_HEADER)["Expenses"]
    assert [ws[f"E{r}"].value for r in (12, 13, 14)] == ["MYR", "MYR", "USD"]
    assert [ws[f"H{r}"].value for r in (2, 3, 4, 5, 6)] == ["SGD", "IDR", "MYR", "USD", None]


def test_a_reused_rate_table_is_cleared(tmp_path, png):
    used = write_claims(lists.TEMPLATE_PATH, tmp_path / "used.xlsx", ac1_items(png), AC1_HEADER)
    sgd = claim(office="SG", actual_currency="SGD", category="Coffee")
    ws = write(tmp_path, [(sgd, png)], template=used)["Expenses"]
    assert (ws["H2"].value, ws["I2"].value) == ("SGD", 1)
    assert all(ws[f"{col}{r}"].value is None for col in "HI" for r in range(3, 10))


def test_long_remark_widens_its_column_and_short_values_keep_the_template_width(tmp_path, png):
    item = claim(remarks="R" * 82, project_code="PRJ-0001", client="Client A")
    wb = write(tmp_path, [(item, png)])
    assert wb["Expenses"].column_dimensions["N"].width == 84
    assert wb["Expenses_for_Glints"].column_dimensions["O"].width == 84
    assert wb["Expenses"].column_dimensions["K"].width == 31.1
    assert wb["Expenses"].column_dimensions["I"].width == 12.7
    assert wb["Expenses_for_Glints"].column_dimensions["L"].width == 31.1


def test_a_column_the_template_leaves_unset_counts_as_8_43(tmp_path, png):
    wb = write(tmp_path, ac1_items(png), AC1_HEADER)
    assert wb["Expenses"].column_dimensions["J"].width == 11
    assert wb["Expenses_for_Glints"].column_dimensions["J"].width == 10
    assert wb["Expenses_for_Glints"].column_dimensions["K"].width == 11
    wb = write(tmp_path, [(claim(project="P1", client=None), png)], name="short.xlsx")
    assert "J" not in wb["Expenses"].column_dimensions
    assert "J" not in wb["Expenses_for_Glints"].column_dimensions
    assert "K" not in wb["Expenses_for_Glints"].column_dimensions


def test_width_is_capped_at_120(tmp_path, png):
    wb = write(tmp_path, [(claim(remarks="R" * 200), png)])
    assert wb["Expenses"].column_dimensions["N"].width == 120
    assert wb["Expenses_for_Glints"].column_dimensions["O"].width == 120


def test_text_that_starts_with_an_equals_sign_is_written_as_text_not_as_a_formula(tmp_path, png):
    item = claim(description="=1+1", country_of_booking="=2+2", client="=HYPERLINK(\"http://x.invalid\")",
                 project="=A1", project_code="=B1", chargeable_other_entity="=C1", remarks="=D1")
    header = ClaimHeader("=E1", "=F1", 2026, 9, payout_currency="SGD", validated_by="=G1",
                         business_director="=H1", director="=I1")
    wb = write(tmp_path, [(item, png)], header)
    for name, columns in (("Expenses", "CDIJKMN"), ("Expenses_for_Glints", "CDIJKLNO")):
        ws = wb[name]
        cells = [ws[c] for c in ("D2", "D5", "C68", "B75", "D75")] + [ws[f"{c}12"] for c in columns]
        assert [(c.coordinate, c.data_type) for c in cells] == [(c.coordinate, "s") for c in cells]
        assert ws["C12"].value == "=1+1"
    assert wb["Expenses"]["G12"].data_type == "f"
    assert wb["Expenses_for_Glints"]["H12"].data_type == "f"
