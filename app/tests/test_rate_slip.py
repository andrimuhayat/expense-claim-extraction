"""RCP-4 part B: print the claim on the rate slip."""
from playwright.sync_api import expect

from page_harness import SHOP, browser, claim_page  # noqa: F401

MYR55 = {**SHOP, "amount": 55}
IDR44K = {**SHOP, "vendor": "Taxi Co", "currency": "IDR", "amount": 44000, "category": "Taxi"}


def two_receipt_claim(claim_page, *more):
    bodies = [MYR55, IDR44K, *more]
    cp = claim_page(extract=lambda i: (200, bodies[i]))
    cp.add_receipts(2)
    cp.page.click("#acceptAllBtn")
    return cp


def test_slip_vectors(claim_page):
    p = claim_page().page
    assert p.evaluate("slipAmount(44000, 'IDR')") == "44,000"
    assert p.evaluate("slipAmount(55, 'MYR')") == "55.00"
    assert p.evaluate("slipAmount(1234.5, 'USD')") == "1,234.50"
    assert p.evaluate("slipHeading('', '', 'ID')") == {"month": "CLAIM", "who": "EMPLOYEE · ID OFFICE"}
    assert p.evaluate("slipHeading('2026-10', 'Alex Tan', 'SG')") == {"month": "CLAIM · OCT 2026",
                                                                      "who": "ALEX TAN · SG OFFICE"}
    notes = [({"receipts": 3, "error": 1, "incomplete": 1, "pending": 1, "open": 1},
              {"text": "Excludes 1 receipt without a Bank Indonesia rate.", "error": True}),
             ({"receipts": 3, "error": 0, "incomplete": 2, "pending": 1, "open": 1},
              {"text": "Excludes 2 receipts missing a date, currency or amount.", "error": True}),
             ({"receipts": 3, "error": 0, "incomplete": 0, "pending": 2, "open": 1},
              {"text": "Waiting for 2 conversions.", "error": False}),
             ({"receipts": 2, "error": 0, "incomplete": 0, "pending": 0, "open": 1},
              {"text": "2 receipts · 1 still to check", "error": False}),
             ({"receipts": 1, "error": 0, "incomplete": 0, "pending": 0, "open": 0},
              {"text": "1 receipt · all checked · ready to download", "error": False}),
             ({"receipts": 0, "error": 0, "incomplete": 0, "pending": 0, "open": 0}, {"text": "", "error": False})]
    for state, expected in notes:
        assert p.evaluate("s => slipNoteText(s)", state) == expected
    expect(p.locator("#lines li")).to_have_count(0)
    expect(p.locator("#linesEmpty")).to_have_text(
        "No receipts yet. Each one prints here with its converted amount once it is read.")
    expect(p.locator("#slipMonth")).to_have_text("CLAIM")
    expect(p.locator("#slipWho")).to_have_text("EMPLOYEE · ID OFFICE")
    assert p.evaluate("document.querySelector('aside#slip').getAttribute('aria-labelledby')") == "slipMonth"


def test_slip_prints_lines_total_and_note(claim_page):
    p = two_receipt_claim(claim_page).page
    lines = p.locator("#lines li")
    expect(lines.locator(".no")).to_have_text(["01", "02"])
    expect(lines.locator(".desc")).to_have_text(["Shop", "Taxi Co"])
    expect(lines.locator(".value")).to_have_text(["17.31", "3.09"])
    expect(lines.locator(".orig")).to_have_text(["MYR 55.00", "IDR 44,000"])
    expect(lines.locator(".sub")).to_have_text(["05.10 · Meal", "05.10 · Taxi"])
    expect(lines.first).to_have_attribute("data-state", "ok")
    expect(lines.first.locator("img")).to_have_attribute("alt", "")
    expect(p.locator("#linesEmpty")).to_be_hidden()
    expect(p.locator("#totalCur")).to_have_text("TOTAL SGD")
    expect(p.locator("#total")).to_have_text("20.40")
    expect(p.locator("#totalNote")).to_have_text("2 receipts · all checked · ready to download")


def test_slip_line_fallbacks(claim_page):
    cp = claim_page(extract={**SHOP, "date": None, "category": "", "currency": None, "amount": None})
    p = cp.page
    cp.add_receipts(1)
    line = p.locator("#lines li")
    expect(line).to_have_attribute("data-state", "incomplete")
    expect(line.locator(".sub")).to_have_text("no date · no category")
    expect(line.locator(".value")).to_have_text("–")
    expect(line.locator(".orig")).to_have_text("???")
    expect(p.locator("#totalNote")).to_have_text("Excludes 1 receipt missing a date, currency or amount.")
    expect(p.locator("#totalNote")).to_have_class("error")


def test_slip_heading_and_sheet_total(claim_page):
    p = two_receipt_claim(claim_page).page
    p.fill("#employee_name", "Alex Tan")
    p.select_option("#office", "SG")
    expect(p.locator("#slipMonth")).to_have_text("CLAIM · OCT 2026")
    expect(p.locator("#slipWho")).to_have_text("ALEX TAN · SG OFFICE")
    expect(p.locator("#sheetTotal")).to_have_text("TOTAL SGD 20.40")
