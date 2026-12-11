"""Gate round 1: text from the user or the model is never stored as a live spreadsheet formula."""
from datetime import date

import openpyxl
from PIL import Image

import convert
import lists
import xlsx_writer
from xlsx_writer import Claim, ClaimHeader

EVIL = '=HYPERLINK("http://e","x")'


def write_evil(tmp_path, monkeypatch):
    monkeypatch.setattr(convert, "rate_per_target", lambda *args: 1.5)
    image = tmp_path / "r.jpg"
    Image.new("RGB", (100, 100), "white").save(image, "JPEG")
    claim = Claim(EVIL, EVIL, date(2026, 9, 1), "=1+1", "USD", 5.0, "Coffee", country_of_booking=EVIL,
                  client=EVIL, project=EVIL, project_code=EVIL, chargeable="Yes to other entity",
                  chargeable_other_entity=EVIL, remarks=EVIL)
    header = ClaimHeader(EVIL, EVIL, 2026, 9, payout_currency="IDR", validated_by=EVIL,
                         business_director=EVIL, director=EVIL)
    out = xlsx_writer.write_claims(lists.TEMPLATE_PATH, tmp_path / "evil.xlsx", [(claim, image)], header)
    return openpyxl.load_workbook(out)


def test_expenses_input_text_is_stored_as_text(tmp_path, monkeypatch):
    ws = write_evil(tmp_path, monkeypatch)["Expenses"]
    assert (ws["C12"].value, ws["C12"].data_type) == ("=1+1", "s")
    assert ws["M12"].value == EVIL
    for ref in ("D2", "D5", "C68", "B75", "D75", "D12", "I12", "J12", "K12", "M12", "N12"):
        assert (ws[ref].value, ws[ref].data_type) == (EVIL, "s"), ref


def test_glints_input_text_is_stored_as_text(tmp_path, monkeypatch):
    ws = write_evil(tmp_path, monkeypatch)["Expenses_for_Glints"]
    assert (ws["C12"].value, ws["C12"].data_type) == ("=1+1", "s")
    for ref in ("D2", "D5", "C68", "B75", "D75", "D12", "I12", "J12", "K12", "L12", "M12", "N12", "O12"):
        assert (ws[ref].value, ws[ref].data_type) == (EVIL if ref != "M12" else "Yes to other entity",
                                                      "s"), ref


def test_the_writers_own_formulas_stay_formulas(tmp_path, monkeypatch):
    wb = write_evil(tmp_path, monkeypatch)
    for ref in ("G12", "G66"):
        assert wb["Expenses"][ref].data_type == "f", ref
    for ref in ("G12", "H12", "G66", "H66"):
        assert wb["Expenses_for_Glints"][ref].data_type == "f", ref
