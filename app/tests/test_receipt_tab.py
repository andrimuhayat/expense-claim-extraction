"""The claim writer, part B: each receipt's picture beside its number on the Receipt sheet."""
import hashlib
from datetime import date

import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.drawing.image import Image
from PIL import Image as PILImage
from PIL import UnidentifiedImageError

import lists
from xlsx_writer import Claim, _fit_image_to_cell, write_claims


def sgd_claim(i=0):
    return Claim("Alex Tan", "SG", date(2026, 9, 1), f"Item {i}", "SGD", 1.0, "Coffee")


def jpeg(tmp_path, name, size):
    path = tmp_path / name
    PILImage.new("RGB", size, "white").save(path, "JPEG")
    return path


def anchors(path):
    sheet = load_workbook(path)["Receipt"]
    return sorted((i.anchor._from.col, i.anchor._from.row, i.anchor.ext.cx / 9525, i.anchor.ext.cy / 9525)
                  for i in sheet._images)


def template_images():
    return load_workbook(lists.TEMPLATE_PATH)["Receipt"]._images


def test_three_receipts_sit_beside_their_numbers_sized_to_the_cell(tmp_path):
    items = [(sgd_claim(i), jpeg(tmp_path, f"r{i}.jpg", (960, 1280))) for i in range(3)]
    found = anchors(write_claims(lists.TEMPLATE_PATH, tmp_path / "c.xlsx", items))
    assert found == [(1, 10, 376, 501), (1, 11, 376, 501), (1, 12, 376, 501)]
    assert all(w < 960 and h <= 545 for _, _, w, h in found)


def test_fit_never_enlarges_a_small_image(tmp_path):
    path = tmp_path / "small.png"
    PILImage.new("RGB", (50, 50), "white").save(path)
    img, ws = Image(path), Workbook().active
    ws.row_dimensions[1].height = 400
    ws.column_dimensions["A"].width = 100
    _fit_image_to_cell(img, ws, 1, "A")
    assert (img.width, img.height) == (50, 50)


def test_one_receipt_keeps_the_numbers_and_the_template_has_no_image(tmp_path):
    before = hashlib.sha256(lists.TEMPLATE_PATH.read_bytes()).hexdigest()
    assert template_images() == []
    path = write_claims(lists.TEMPLATE_PATH, tmp_path / "c.xlsx", [(sgd_claim(), jpeg(tmp_path, "r.jpg", (960, 1280)))])
    receipt = load_workbook(path)["Receipt"]
    assert len(receipt._images) == 1
    assert (receipt["A11"].value, receipt["A64"].value) == (1, 54)
    assert template_images() == []
    assert hashlib.sha256(lists.TEMPLATE_PATH.read_bytes()).hexdigest() == before


def test_pictures_follow_the_claim_order(tmp_path):
    sizes = [(960, 1280), (100, 100), (1280, 960)]
    items = [(sgd_claim(i), jpeg(tmp_path, f"r{i}.jpg", size)) for i, size in enumerate(sizes)]
    found = anchors(write_claims(lists.TEMPLATE_PATH, tmp_path / "c.xlsx", items))
    assert found == [(1, 10, 376, 501), (1, 11, 100, 100), (1, 12, 668, 501)]


def test_images_already_on_the_receipt_sheet_are_removed(tmp_path):
    image = jpeg(tmp_path, "r.jpg", (960, 1280))
    used = write_claims(lists.TEMPLATE_PATH, tmp_path / "used.xlsx", [(sgd_claim(i), image) for i in range(3)])
    found = anchors(write_claims(used, tmp_path / "c.xlsx", [(sgd_claim(), image)]))
    assert found == [(1, 10, 376, 501)]


def test_row_heights_and_column_b_width_stay_as_the_template_has_them(tmp_path):
    path = write_claims(lists.TEMPLATE_PATH, tmp_path / "c.xlsx", [(sgd_claim(), jpeg(tmp_path, "r.jpg", (960, 1280)))])
    receipt = load_workbook(path)["Receipt"]
    assert receipt.column_dimensions["B"].width == 114.67
    assert (receipt.row_dimensions[11].height, receipt.row_dimensions[12].height) == (408.75, 408.75)


def test_a_file_that_is_no_image_raises_the_image_error_and_leaves_no_file(tmp_path):
    bad = tmp_path / "x.png"
    bad.write_bytes(b"not an image")
    output = tmp_path / "c.xlsx"
    with pytest.raises(UnidentifiedImageError):
        write_claims(lists.TEMPLATE_PATH, output, [(sgd_claim(), bad)])
    assert not output.exists()
