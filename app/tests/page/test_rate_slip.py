"""Part B of RCP-4: the rate slip prints each receipt, the month's rates and the totals."""
import re

import pytest
from playwright.sync_api import expect

MYR_55 = {"vendor": "Kedai Satu", "date": "2026-10-05", "amount": 55.0, "currency": "MYR", "category": "Meal",
          "country_of_booking": "Malaysia", "remarks": None}
IDR_44000 = {"vendor": "Warung Dua", "date": "2026-10-05", "amount": 44000, "currency": "IDR", "category": "Meal",
             "country_of_booking": "Indonesia", "remarks": None}


def add_checked_claim(page, model, add_samples):
    for reply in (MYR_55, IDR_44000):
        model.reply = dict(reply)
        add_samples(1)
    expect(page.locator("#acceptAllBtn")).to_have_text("Accept 2 unflagged")
    page.locator("#acceptAllBtn").click()
    expect(page.locator("#downloadLabel")).to_have_text("Download · 2 receipts")


def test_the_slip_prints_each_receipt_the_sgd_total_and_the_idr_reimbursed(claim_page, model, add_samples):
    add_checked_claim(claim_page, model, add_samples)
    lines = claim_page.locator("#lines li")
    expect(lines.locator(".no")).to_have_text(["01", "02"])
    expect(lines.locator(".desc")).to_have_text(["Kedai Satu", "Warung Dua"])
    expect(lines.locator(".when")).to_have_text(["05.10 · Meal", "05.10 · Meal"])
    expect(lines.locator(".value")).to_have_text(["17.31", "3.09"])
    expect(lines.locator(".orig")).to_have_text(["MYR 55.00", "IDR 44,000"])
    expect(lines.first).to_have_attribute("data-state", "ok")
    expect(claim_page.locator("#totalCur")).to_have_text("TOTAL SGD")
    expect(claim_page.locator("#total")).to_have_text("20.40")
    expect(claim_page.locator("#payLabel")).to_have_text("REIMBURSED IN IDR")
    expect(claim_page.locator("#payValue")).to_have_text("290,865")
    expect(claim_page.locator("#totalNote")).to_have_text("2 receipts · all checked · ready to download")


def test_the_rates_block_lists_sgd_idr_and_myr_with_their_rates(claim_page, model, add_samples):
    add_checked_claim(claim_page, model, add_samples)
    rows = claim_page.locator("#rates > div")
    expect(rows.locator("dt")).to_have_text(["SGD Oct 2026", "IDR Oct 2026", "MYR Oct 2026"])
    expect(rows.locator(".main")).to_have_text(["14,257.56 IDR", "base currency", "4,488.46 IDR"])
    expect(rows.locator(".small")).to_have_text(
        ["per 1 SGD · max of 22 days", "10,000 IDR = 0.7014 SGD", "max of 22 days · 1 MYR = 0.3148 SGD"])
    expect(claim_page.locator("#slip h3")).to_have_text("BI KURS TRANSAKSI · SELL MAX")
    expect(claim_page.locator("#slip .note")).to_have_text(
        "Highest daily BI Sell rate in the claim month, for every receipt, cross-rated through IDR.")


def test_reimbursed_in_sgd_hides_the_reimbursed_line_and_keeps_the_idr_rate(claim_page, model, add_samples):
    add_checked_claim(claim_page, model, add_samples)
    expect(claim_page.locator("#payTotal")).to_be_visible()
    claim_page.locator("#payout_currency").select_option("SGD")
    expect(claim_page.locator("#payTotal")).to_be_hidden()
    expect(claim_page.locator("#rates > div dt")).to_have_text(["SGD Oct 2026", "IDR Oct 2026", "MYR Oct 2026"])


def test_one_sgd_receipt_reimbursed_in_sgd_needs_no_rate(claim_page, model, add_samples):
    claim_page.locator("#office").select_option("SG")
    model.reply["currency"] = "SGD"
    add_samples(1)
    expect(claim_page.locator("#ratesEmpty")).to_be_visible()
    expect(claim_page.locator("#ratesEmpty")).to_have_text("Rates appear here once a receipt needs converting.")
    expect(claim_page.locator("#rates > div")).to_have_count(0)
    expect(claim_page.locator("#payTotal")).to_be_hidden()
    expect(claim_page.locator("#total")).to_have_text("12.50")


def test_the_heading_and_the_table_header_follow_the_claim(claim_page, model, add_samples):
    add_checked_claim(claim_page, model, add_samples)
    claim_page.locator("#employee_name").fill("Alex Tan")
    claim_page.locator("#office").select_option("SG")
    expect(claim_page.locator("#slipMonth")).to_have_text("CLAIM · OCT 2026")
    expect(claim_page.locator("#slipWho")).to_have_text("ALEX TAN · SG OFFICE")
    expect(claim_page.get_by_role("complementary", name="CLAIM · OCT 2026")).to_have_count(1)
    expect(claim_page.locator("#sheetTotal")).to_have_text("TOTAL SGD 20.40")
    expect(claim_page.locator("#total")).to_have_text("20.40")


def test_an_empty_claim_prints_an_empty_slip(claim_page):
    expect(claim_page.locator("#slipMonth")).to_have_text("CLAIM")
    expect(claim_page.locator("#slipWho")).to_have_text("EMPLOYEE · ID OFFICE")
    expect(claim_page.locator("#linesEmpty")).to_have_text(
        "No receipts yet. Each one prints here with its converted amount once it is read.")
    expect(claim_page.locator("#ratesEmpty")).to_be_visible()
    expect(claim_page.locator("#payTotal")).to_be_hidden()
    expect(claim_page.locator("#totalNote")).to_have_text("")
    expect(claim_page.locator("#total")).to_have_text("0.00")


def test_the_slip_shows_its_loading_texts_while_a_rate_is_read(claim_page, add_samples, hold):
    held = hold(re.compile(r"/api/rates\?"))
    add_samples(1)
    line, myr = claim_page.locator("#lines li").first, claim_page.locator('#rates > div[data-code="MYR"]')
    expect(line.locator(".value")).to_have_text("rate…")
    expect(line).to_have_attribute("data-state", "pending")
    expect(myr.locator(".main")).to_have_text("reading Bank Indonesia…")
    expect(myr.locator(".small")).to_have_text("first lookup of a month: about 10 s")
    expect(claim_page.locator("#payValue")).to_have_text("rate…")
    expect(claim_page.locator("#totalNote")).to_have_text("Waiting for 1 conversion.")
    held.release()
    expect(line.locator(".value")).to_have_text("3.94")


INR_DETAIL = "Bank Indonesia Kurs Transaksi does not quote 'INR'; enter its rate manually."
BAD = "rgb(252, 165, 165)"   # --danger-on-brand


def test_an_inr_receipt_prints_no_rate_and_is_left_out_of_the_total(claim_page, model, add_samples):
    add_checked_claim(claim_page, model, add_samples)
    model.reply = {**MYR_55, "vendor": "Chai Corner", "amount": 500.0, "currency": "INR", "country_of_booking": "India"}
    add_samples(1)
    line = claim_page.locator("#lines li").nth(2)
    expect(line).to_have_attribute("data-state", "error")
    expect(line.locator(".value")).to_have_text("no rate")
    expect(line.locator(".value")).to_have_css("color", BAD)
    expect(line.locator(".reason")).to_have_text("No Bank Indonesia rate. Remove it or convert by hand.")
    expect(line.locator(".reason")).to_have_css("color", BAD)
    expect(claim_page.locator("#rates > div dt")).to_have_text(["SGD Oct 2026", "IDR Oct 2026", "INR Oct 2026", "MYR Oct 2026"])
    inr = claim_page.locator('#rates > div[data-code="INR"]')
    expect(inr.locator(".main")).to_have_text(INR_DETAIL)
    expect(inr.locator("button")).to_have_count(0)
    expect(claim_page.locator("#totalNote")).to_have_text("Excludes 1 receipt without a Bank Indonesia rate.")
    expect(claim_page.locator("#totalNote")).to_have_class("error")
    expect(claim_page.locator("#total")).to_have_text("20.40")


@pytest.mark.parametrize("answer, text", [
    (lambda route: route.fulfill(status=502, json={
        "detail": "Could not read Bank Indonesia's MYR rate for 2026-10: synthetic outage"}),
     "Could not read Bank Indonesia's MYR rate for 2026-10: synthetic outage"),
    (lambda route: route.abort(), "The app did not answer."),
], ids=["502", "no-answer"])
def test_a_failed_rate_offers_try_again_and_the_row_returns_once_the_rate_arrives(claim_page, add_samples, answer, text):
    claim_page.route(re.compile(r"/api/rates\?currency=MYR&"), answer, times=1)
    add_samples(1)
    myr, flags = claim_page.locator('#rates > div[data-code="MYR"]'), claim_page.locator("tr.receipt p.flags")
    expect(myr.locator(".main")).to_have_text(text)
    expect(flags).to_have_text("No Bank Indonesia rate for MYR")
    expect(claim_page.locator("#rows tr.group .title")).to_have_text(["Needs a look · 1"])
    claim_page.get_by_role("button", name="Try again, MYR Oct 2026", exact=True).click()
    expect(claim_page.locator("tr.receipt td.sgd")).to_have_text("3.94")
    expect(flags).to_have_text("")
    expect(claim_page.locator("#rows tr.group")).to_have_count(0)
    expect(myr.locator(".main")).to_have_text("4,488.46 IDR")


def test_a_failed_sgd_rate_flags_an_idr_receipt_with_sgd(claim_page, model, add_samples):
    claim_page.route(re.compile(r"/api/rates\?currency=SGD&"), lambda route: route.abort(), times=1)
    model.reply.update(vendor="Warung Dua", amount=44000, currency="IDR", country_of_booking="Indonesia")
    add_samples(1)
    expect(claim_page.locator("tr.receipt p.flags")).to_have_text("No Bank Indonesia rate for SGD")
    claim_page.get_by_role("button", name="Try again, SGD Oct 2026", exact=True).click()
    expect(claim_page.locator("tr.receipt td.sgd")).to_have_text("3.09")


def test_a_row_that_moved_up_for_a_failed_rate_returns_only_once_the_rate_arrives(claim_page, add_samples, hold):
    claim_page.route(re.compile(r"/api/rates\?currency=MYR&"), lambda route: route.abort(), times=1)
    add_samples(1)
    titles = claim_page.locator("#rows tr.group .title")
    expect(titles).to_have_text(["Needs a look · 1"])
    held = hold(re.compile(r"/api/rates\?currency=MYR&"))
    claim_page.get_by_role("button", name="Try again, MYR Oct 2026", exact=True).click()
    expect(claim_page.locator("tr.receipt td.sgd")).to_have_text("rate…")
    expect(titles).to_have_text(["Needs a look · 1"])
    held.release()
    expect(claim_page.locator("#rows tr.group")).to_have_count(0)
