"""RCP-5 part B: each receipt's picture sits beside its number on the Receipt sheet."""
from datetime import date

import openpyxl
from PIL import Image

import lists
import xlsx_writer
from xlsx_writer import Claim

TEMPLATE = lists.TEMPLATE_PATH
EMU_PER_PIXEL = 9525


def claim(n=0):
    return Claim("Alex Tan", "SG", date(2026, 9, 1), f"Item {n}", "SGD", 1.0, "Coffee")


def jpeg(tmp_path, name="r.jpg", size=(960, 1280)):
    path = tmp_path / name
    Image.new("RGB", size, "white").save(path, "JPEG")
    return path


def write(tmp_path, count, size=(960, 1280)):
    image = jpeg(tmp_path, size=size)
    out = xlsx_writer.write_claims(TEMPLATE, tmp_path / "c.xlsx", [(claim(i), image) for i in range(count)])
    return openpyxl.load_workbook(out)["Receipt"]


def test_three_images_anchored_b11_to_b13(tmp_path):
    ws = write(tmp_path, 3)
    assert len(ws._images) == 3
    assert [(img.anchor._from.col, img.anchor._from.row) for img in ws._images] == [(1, 10), (1, 11), (1, 12)]


def test_image_extent_376_by_501(tmp_path):
    ws = write(tmp_path, 3)
    assert len(ws._images) == 3
    for img in ws._images:
        assert (img.anchor.ext.width // EMU_PER_PIXEL, img.anchor.ext.height // EMU_PER_PIXEL) == (376, 501)


def test_small_image_not_enlarged():
    class Sheet:
        row_dimensions = {1: type("D", (), {"height": 400})()}
        column_dimensions = {"A": type("D", (), {"width": 100})()}

    img = type("I", (), {"width": 50, "height": 50})()
    xlsx_writer._fit_image_to_cell(img, Sheet, 1, "A")
    assert (img.width, img.height) == (50, 50)


def test_one_item_keeps_numbers_template_has_no_image(tmp_path):
    assert openpyxl.load_workbook(TEMPLATE)["Receipt"]._images == []
    ws = write(tmp_path, 1)
    assert len(ws._images) == 1
    assert (ws["A11"].value, ws["A64"].value) == (1, 54)
    assert openpyxl.load_workbook(TEMPLATE)["Receipt"]._images == []
