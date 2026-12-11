"""RCP-4 part B: the rate slip beside the table, driven in headless Chrome.

The model is stubbed (live_app.model); the rates come from the committed Bank Indonesia cache.
"""
import json

from playwright.sync_api import expect

from live_app import SHOP_REPLY
from test_review_table import add, files, hold, label


def reply(**changes):
    return dict(SHOP_REPLY, **changes)


def two_receipt_claim(page, model):
    """MYR 55.00 and IDR 44,000, both dated 2026-10-05, both checked. Office ID, so IDR is reimbursed."""
    model["reply"] = reply(amount=55, currency="MYR")
    add(page, files(1, "a"), 1)
    model["reply"] = reply(amount=44000, currency="IDR")
    add(page, files(1, "b"), 2)
    page.click("#acceptAllBtn")
    expect(page.locator("#downloadBtn")).to_be_enabled()


def line(page, n):
    return page.locator("#lines li").nth(n - 1)


def test_slip_lines_show_converted_amounts(page, model):
    two_receipt_claim(page, model)
    expect(page.locator("#lines li")).to_have_count(2)
    first, second = line(page, 1), line(page, 2)
    expect(first.locator(".no")).to_have_text("01")
    expect(first.locator(".desc")).to_have_text("Shop")
    expect(first.locator(".sub")).to_have_text("05.10 · Meal")
    expect(first.locator(".value")).to_have_text("17.31")
    expect(first.locator(".orig")).to_have_text("MYR 55.00")
    expect(first.locator("img")).to_have_attribute("alt", "")
    expect(first).to_have_attribute("data-state", "ok")
    expect(second.locator(".no")).to_have_text("02")
    expect(second.locator(".value")).to_have_text("3.09")
    expect(second.locator(".orig")).to_have_text("IDR 44,000")
    expect(page.locator("#slipEmpty")).to_be_hidden()


def test_empty_slip_says_no_receipts_yet(page):
    expect(page.locator("#slip")).to_be_visible()
    expect(page.locator("#lines li")).to_have_count(0)
    expect(page.locator("#slipEmpty")).to_have_text(
        "No receipts yet. Each one prints here with its converted amount once it is read.")


def test_slip_lines_show_pending_incomplete_and_error_states(page, model):
    hold(page, "**/api/rates?currency=USD*")
    add(page, files(1, "a"), 1)
    model["reply"] = reply(amount=20, currency="USD")
    add(page, files(1, "b"), 2)
    model["reply"] = reply(amount=30, currency="INR")
    add(page, files(1, "c"), 3)
    model["reply"] = reply(amount=40, currency=None)
    add(page, files(1, "d"), 4)
    model["reply"] = reply(amount=None)
    add(page, files(1, "e"), 5)
    expect(page.locator("#lines li")).to_have_count(5)
    expect(line(page, 2)).to_have_attribute("data-state", "pending")
    expect(line(page, 2).locator(".value")).to_have_text("rate…")
    expect(line(page, 3)).to_have_attribute("data-state", "error")
    expect(line(page, 3).locator(".value")).to_have_text("no rate")
    expect(line(page, 3).locator(".orig")).to_have_text("INR 30.00")
    expect(line(page, 3).locator(".reason")).to_have_text("No Bank Indonesia rate. Remove it or convert by hand.")
    expect(line(page, 4)).to_have_attribute("data-state", "incomplete")
    expect(line(page, 4).locator(".value")).to_have_text("–")
    expect(line(page, 4).locator(".orig")).to_have_text("???")
    expect(line(page, 5).locator(".orig")).to_have_text("–")
    expect(line(page, 1).locator(".reason")).to_have_count(0)


def test_heading_names_the_month_and_the_employee(page, model):
    expect(page.locator("#slipMonth")).to_have_text("CLAIM")
    expect(page.locator("#slipWho")).to_have_text("EMPLOYEE · ID OFFICE")
    add(page, files(1), 1)
    expect(page.locator("#slipMonth")).to_have_text("CLAIM · OCT 2026")
    page.fill("#employee_name", "Alex Tan")
    page.select_option("#office", "SG")
    expect(page.locator("#slipWho")).to_have_text("ALEX TAN · SG OFFICE")


def rate_row(page, n):
    return page.locator("#rates dd").nth(n - 1)


def test_rates_rows_in_order(page, model):
    two_receipt_claim(page, model)
    expect(page.locator("#rates dt")).to_have_text(["SGD Oct 2026", "IDR Oct 2026", "MYR Oct 2026"])
    expect(rate_row(page, 1).locator(".main")).to_have_text("14,257.56 IDR")
    expect(rate_row(page, 1).locator("small")).to_have_text("per 1 SGD · max of 22 days")
    expect(rate_row(page, 2).locator(".main")).to_have_text("base currency")
    expect(rate_row(page, 2).locator("small")).to_have_text("10,000 IDR = 0.7014 SGD")
    expect(rate_row(page, 3).locator(".main")).to_have_text("4,488.46 IDR")
    expect(rate_row(page, 3).locator("small")).to_have_text("max of 22 days · 1 MYR = 0.3148 SGD")
    expect(page.locator("#ratesEmpty")).to_be_hidden()
    expect(page.locator("#slip")).to_contain_text("BI KURS TRANSAKSI · SELL MAX")
    expect(page.locator("#slip")).to_contain_text(
        "Highest daily BI Sell rate in the claim month, for every receipt, cross-rated through IDR.")


def test_sgd_only_claim_has_no_rates(page, model):
    page.select_option("#office", "SG")
    model["reply"] = reply(amount=20, currency="SGD")
    add(page, files(1), 1)
    expect(page.locator("#rates dt")).to_have_count(0)
    expect(page.locator("#ratesEmpty")).to_have_text("Rates appear here once a receipt needs converting.")


def test_inr_row_shows_server_detail_without_try_again(page, model):
    add(page, files(1, "a"), 1)
    model["reply"] = reply(amount=500, currency="INR")
    add(page, files(1, "b"), 2)
    detail = page.evaluate(
        "() => fetch('/api/rates?currency=INR&year=2026&month=10').then(r => r.json()).then(j => j.detail)")
    assert "INR" in detail
    expect(page.locator("#rates dt")).to_have_text(["SGD Oct 2026", "IDR Oct 2026", "INR Oct 2026", "MYR Oct 2026"])
    expect(rate_row(page, 3).locator(".main")).to_have_text(detail)
    expect(page.get_by_role("button", name="Try again")).to_have_count(0)


def test_try_again_refetches_and_row_returns(page, model):
    requests = []

    def flaky(route):
        requests.append(route.request.url)
        if len(requests) == 1:
            route.fulfill(status=502, content_type="application/json",
                          body=json.dumps({"detail": "Could not read Bank Indonesia's MYR rate for 2026-10: timeout"}))
        else:
            route.continue_()

    page.route("**/api/rates?currency=MYR*", flaky)
    model["reply"] = reply(amount=20, currency="SGD")
    add(page, files(1, "a"), 1)
    model["reply"] = reply()
    add(page, files(1, "b"), 2)
    expect(rate_row(page, 3).locator(".main")).to_have_text(
        "Could not read Bank Indonesia's MYR rate for 2026-10: timeout")
    expect(page.locator("#needsTitle")).to_have_text("Needs a look · 1")
    assert page.locator("#rows tr.receipt .no").all_inner_texts() == ["02", "01"]
    page.get_by_role("button", name="Try again").click()
    expect(rate_row(page, 3).locator(".main")).to_have_text("4,488.46 IDR")
    expect(page.locator("#needsHead")).to_be_hidden()
    assert page.locator("#rows tr.receipt .no").all_inner_texts() == ["01", "02"]
    assert len(requests) == 2
    expect(label(page, "Checked, No. 2, Shop")).to_be_enabled()


def test_slip_totals_and_reimbursed_idr(page, model):
    two_receipt_claim(page, model)
    expect(page.locator("#totalCur")).to_have_text("TOTAL SGD")
    expect(page.locator("#total")).to_have_text("20.40")
    expect(page.locator("#payTotal")).to_be_visible()
    expect(page.locator("#payLabel")).to_have_text("REIMBURSED IN IDR")
    expect(page.locator("#payValue")).to_have_text("290,865")
    expect(page.locator("#totalNote")).to_have_text("2 receipts · all checked · ready to download")
    expect(page.locator("#totalNote")).to_have_attribute("data-kind", "normal")


def test_sgd_payout_hides_reimbursed(page, model):
    two_receipt_claim(page, model)
    expect(page.locator("#payTotal")).to_be_visible()
    page.select_option("#payout_currency", "SGD")
    expect(page.locator("#payTotal")).to_be_hidden()
    expect(page.locator("#rates dt")).to_have_text(["SGD Oct 2026", "IDR Oct 2026", "MYR Oct 2026"])


def test_reimbursed_line_waits_for_its_rate(page, model):
    hold(page, "**/api/rates?currency=USD*")
    page.select_option("#payout_currency", "USD")
    model["reply"] = reply(amount=20, currency="SGD")
    add(page, files(1), 1)
    expect(page.locator("#payLabel")).to_have_text("REIMBURSED IN USD")
    expect(page.locator("#payValue")).to_have_text("rate…")


def test_inr_excluded_from_total(page, model):
    two_receipt_claim(page, model)
    model["reply"] = reply(amount=500, currency="INR")
    add(page, files(1, "c"), 3)
    expect(line(page, 3).locator(".value")).to_have_text("no rate")
    expect(line(page, 3).locator(".reason")).to_have_text("No Bank Indonesia rate. Remove it or convert by hand.")
    expect(page.locator("#totalNote")).to_have_text("Excludes 1 receipt without a Bank Indonesia rate.")
    expect(page.locator("#totalNote")).to_have_attribute("data-kind", "error")
    expect(page.locator("#total")).to_have_text("20.40")


def test_heading_and_sheet_total_match(page, model):
    two_receipt_claim(page, model)
    page.fill("#employee_name", "Alex Tan")
    page.select_option("#office", "SG")
    expect(page.locator("#slipMonth")).to_have_text("CLAIM · OCT 2026")
    expect(page.locator("#slipWho")).to_have_text("ALEX TAN · SG OFFICE")
    expect(page.locator(".sheet-head #sheetTotal")).to_have_text("TOTAL SGD 20.40")
    expect(page.locator("#total")).to_have_text("20.40")


def test_total_sums_unrounded(page, model):
    model["reply"] = reply(amount=12.50)
    add(page, files(1, "a"), 1)
    model["reply"] = reply(amount=12.51)
    add(page, files(1, "b"), 2)
    expect(line(page, 1).locator(".value")).to_have_text("3.94")
    expect(line(page, 2).locator(".value")).to_have_text("3.94")
    expect(page.locator("#total")).to_have_text("7.87")


def test_note_follows_the_first_matching_rule(page, model):
    expect(page.locator("#totalNote")).to_have_text("")
    add(page, files(1, "a"), 1)
    expect(page.locator("#totalNote")).to_have_text("1 receipt · 1 still to check")
    model["reply"] = reply(amount=None)
    add(page, files(1, "b"), 2)
    expect(page.locator("#totalNote")).to_have_text("Excludes 1 receipt missing a date, currency or amount.")
    expect(page.locator("#totalNote")).to_have_attribute("data-kind", "error")
    hold(page, "**/api/rates?currency=USD*")
    model["reply"] = reply(amount=30, currency="USD")
    add(page, files(1, "c"), 3)
    expect(page.locator("#totalNote")).to_have_text("Excludes 1 receipt missing a date, currency or amount.")
    label(page, "Remove No. 2, Shop").click()
    expect(page.locator("#totalNote")).to_have_text("Waiting for 1 conversion.")
    expect(page.locator("#totalNote")).to_have_attribute("data-kind", "normal")
