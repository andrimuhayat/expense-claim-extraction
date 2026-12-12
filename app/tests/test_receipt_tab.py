"""Receipt pictures sit on the Receipt sheet beside their numbers, sized to their cells."""
from datetime import date

import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.drawing.image import Image as XlImage
from PIL import Image, UnidentifiedImageError

import bi_rates
import lists
from xlsx_writer import Claim, _fit_image_to_cell, write_claims

EMU_PER_PIXEL = 9525


@pytest.fixture(autouse=True)
def committed_cache(monkeypatch):
    monkeypatch.setattr(bi_rates, "today", lambda: date(2026, 12, 11))


def jpeg(tmp_path, name, size=(960, 1280)):
    path = tmp_path / f"{name}.jpg"
    Image.new("RGB", size, "white").save(path, "JPEG")
    return path


def claim_file(tmp_path, n):
    item = Claim("Alex Tan", "ID", date(2026, 9, 30), "Transport", "MYR", 55.0, "Taxi")
    return write_claims(lists.TEMPLATE_PATH, tmp_path / "c.xlsx", [(item, jpeg(tmp_path, f"r{i}")) for i in range(n)])


def test_three_images_anchor_beside_numbers_1_to_3(tmp_path):
    ws = load_workbook(claim_file(tmp_path, 3))["Receipt"]
    assert len(ws._images) == 3
    assert sorted((i.anchor._from.col, i.anchor._from.row) for i in ws._images) == [(1, 10), (1, 11), (1, 12)]


def test_images_are_scaled_to_fit_the_cell(tmp_path):
    ws = load_workbook(claim_file(tmp_path, 3))["Receipt"]
    for i in ws._images:
        assert (i.anchor.ext.width / EMU_PER_PIXEL, i.anchor.ext.height / EMU_PER_PIXEL) == (376, 501)


def test_small_image_is_never_enlarged(tmp_path):
    ws = Workbook().active
    ws.row_dimensions[1].height = 400
    ws.column_dimensions["B"].width = 100
    img = XlImage(str(jpeg(tmp_path, "small", (50, 50))))
    _fit_image_to_cell(img, ws, 1, "B")
    assert (img.width, img.height) == (50, 50)


def test_one_image_keeps_numbers_and_template_holds_none(tmp_path):
    assert load_workbook(lists.TEMPLATE_PATH)["Receipt"]._images == []
    ws = load_workbook(claim_file(tmp_path, 1))["Receipt"]
    assert len(ws._images) == 1
    assert (ws["A11"].value, ws["A64"].value) == (1, 54)
    assert load_workbook(lists.TEMPLATE_PATH)["Receipt"]._images == []


def test_unreadable_image_raises(tmp_path):
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"not an image")
    item = Claim("Alex Tan", "ID", date(2026, 9, 30), "Transport", "MYR", 55.0, "Taxi")
    out = tmp_path / "c.xlsx"
    with pytest.raises(UnidentifiedImageError):
        write_claims(lists.TEMPLATE_PATH, out, [(item, bad)])
    assert not out.exists()
