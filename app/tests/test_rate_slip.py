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
    expect(line.locator(".orig")).to_have_text("??? –")
    expect(p.locator("#totalNote")).to_have_text("Excludes 1 receipt missing a date, currency or amount.")
    expect(p.locator("#totalNote")).to_have_class("error")


def test_slip_heading_and_sheet_total(claim_page):
    p = two_receipt_claim(claim_page).page
    p.fill("#employee_name", "Alex Tan")
    p.select_option("#office", "SG")
    expect(p.locator("#slipMonth")).to_have_text("CLAIM · OCT 2026")
    expect(p.locator("#slipWho")).to_have_text("ALEX TAN · SG OFFICE")
    expect(p.locator("#sheetTotal")).to_have_text("TOTAL SGD 20.40")


def test_rates_block_and_reimbursed_line(claim_page):
    p = two_receipt_claim(claim_page).page
    expect(p.locator("#payLabel")).to_have_text("REIMBURSED IN IDR")
    expect(p.locator("#payValue")).to_have_text("290,865")
    expect(p.locator("#rates dt")).to_have_text(["SGD Oct 2026", "IDR Oct 2026", "MYR Oct 2026"])
    expect(p.locator("#rates dd .main")).to_have_text(["14,257.56 IDR", "base currency", "4,488.46 IDR"])
    expect(p.locator("#rates dd .small")).to_have_text(
        ["per 1 SGD · max of 22 days", "10,000 IDR = 0.7014 SGD", "max of 22 days · 1 MYR = 0.3148 SGD"])
    expect(p.locator("#ratesEmpty")).to_be_hidden()
    expect(p.locator("#slip")).to_contain_text("BI KURS TRANSAKSI · SELL MAX")
    expect(p.locator("#slip")).to_contain_text(
        "Highest daily BI Sell rate in the claim month, for every receipt, cross-rated through IDR.")


def test_sgd_payout_hides_reimbursed_line(claim_page):
    p = two_receipt_claim(claim_page).page
    p.select_option("#payout_currency", "SGD")
    expect(p.locator("#payTotal")).to_be_hidden()
    expect(p.locator("#rates dt")).to_contain_text(["IDR Oct 2026"])

    cp = claim_page(extract={**SHOP, "currency": "SGD", "amount": 20})
    p = cp.page
    p.select_option("#office", "SG")
    cp.add_receipts(1)
    expect(p.locator("#ratesEmpty")).to_have_text("Rates appear here once a receipt needs converting.")
    expect(p.locator("#rates dt")).to_have_count(0)
    assert cp.rate_calls == []


def test_unsupported_currency_excluded_from_total(claim_page):
    inr = {**SHOP, "vendor": "Chai Stall", "currency": "INR", "amount": 500}
    cp = two_receipt_claim(claim_page, inr)
    p = cp.page
    cp.choose({"name": "r2.png", "mimeType": "image/png", "buffer": b"receipt-2"})
    p.locator("#sheet tr.receipt").nth(2).wait_for()
    line = p.locator("#lines li").nth(2)
    expect(line).to_have_attribute("data-state", "error")
    expect(line.locator(".value")).to_have_text("no rate")
    expect(line.locator(".reason")).to_have_text("No Bank Indonesia rate. Remove it or convert by hand.")
    inr_rate = p.locator("#rates dt", has_text="INR Oct 2026").locator("xpath=following-sibling::dd[1]")
    expect(inr_rate).to_contain_text("Bank Indonesia Kurs Transaksi does not quote 'INR'; enter its rate manually.")
    expect(inr_rate.get_by_role("button")).to_have_count(0)
    expect(p.locator("#totalNote")).to_have_text("Excludes 1 receipt without a Bank Indonesia rate.")
    expect(p.locator("#totalNote")).to_have_class("error")
    expect(p.locator("#total")).to_have_text("20.40")


def test_try_again_fetches_the_rate_and_returns_the_row(claim_page):
    cp = claim_page(extract={**SHOP, "currency": "USD"})
    p = cp.page
    cp.add_receipts(1)
    expect(p.locator("tbody.needs tr.receipt p.flags")).to_have_text("No Bank Indonesia rate for USD")
    usd = p.locator("#rates dt", has_text="USD Oct 2026").locator("xpath=following-sibling::dd[1]")
    expect(usd.locator(".main")).to_have_text("no rate")
    cp.rates[("USD", 2026, 10)] = 16000.0
    p.get_by_role("button", name="Try again, USD Oct 2026").click()
    expect(p.locator("tbody.clean tr.receipt p.flags")).to_have_text("")
    assert cp.rate_calls.count(("USD", 2026, 10)) == 2


def test_reimbursed_waits_for_payout_rate(claim_page):
    cp = claim_page(extract={**SHOP, "currency": "SGD", "amount": 20}, hold_rates=True)
    p = cp.page
    p.select_option("#office", "MY")
    cp.add_receipts(1)
    expect(p.locator("#payValue")).to_have_text("rate…")
    expect(p.locator("#rates dd .main").first).to_have_text("reading Bank Indonesia…")
    expect(p.locator("#rates dd .small").first).to_have_text("first lookup of a month: about 10 s")
    cp.release_rates()
    expect(p.locator("#payValue")).to_have_text("63.53")
