"""RCP-4 part A: flag receipts that need a look."""
from playwright.sync_api import expect

from page_harness import SHOP, browser, claim_page  # noqa: F401

EMPTY = {**SHOP, "date": None, "amount": None, "currency": None, "category": "Coffee", "country_of_booking": None}


def test_unread_fields_flag_the_row_and_mark_fields_invalid(claim_page):
    cp = claim_page(extract=EMPTY)
    p = cp.page
    cp.add_receipts(1)
    row = p.locator("tbody.needs tr.receipt")
    expect(p.locator("tbody.needs tr.group")).to_contain_text("Needs a look · 1")
    expect(row.locator("p.flags")).to_have_text("Date missing · Currency missing · Amount missing · Country not set")
    expect(row.locator("p.flags")).to_have_attribute("data-kind", "block")
    for sel in ("input[type=date]", "input.currency", "input.amount"):
        expect(row.locator(sel)).to_have_attribute("aria-invalid", "true")
        expect(row.locator(sel)).to_have_attribute("aria-describedby", row.locator("p.flags").get_attribute("id"))
    expect(row.locator("select.category")).not_to_have_attribute("aria-invalid", "true")


def test_flag_rules_table(claim_page):
    cp = claim_page()
    p = cp.page
    good = {"date": "2026-10-05", "category": "Meal", "currency": "MYR", "amount": 12.5, "description": "Meals",
            "country": "Malaysia", "sha256": "", "confirmed": False}
    cases = [({"category": ""}, ["Pick a category"]),
             ({"currency": "X1"}, ["Currency missing"]),
             ({"currency": " rm"}, []),
             ({"amount": -1}, ["Amount missing"]),
             ({"amount": 0}, ["Amount missing"]),
             ({"description": "  "}, ["Description missing: open the photo"]),
             ({"date": ""}, ["Date missing"]),
             ({"country": ""}, ["Country not set"])]
    for change, texts in cases:
        assert p.evaluate("r => rowFlags(r).map(f => f.text)", {**good, **change}) == texts, change
    assert p.evaluate("r => rowFlags(r)[0].kind", {**good, "country": ""}) == "look"
    assert p.evaluate("r => rowFlags(r)[0].kind", {**good, "amount": None}) == "block"


def test_empty_description_marks_the_detail_field_invalid(claim_page):
    cp = claim_page()
    p = cp.page
    cp.add_receipts(1)
    p.locator("#sheet tr.receipt button.photo").click()
    desc = p.get_by_label("Claim description")
    desc.fill(" ")
    expect(desc).to_have_attribute("aria-invalid", "true")
    expect(p.locator("#sheet tr.receipt p.flags")).to_have_text("Description missing: open the photo")
    desc.fill("Lunch")
    expect(desc).not_to_have_attribute("aria-invalid", "true")
