"""Part B of RCP-3: conversion to SGD, detail rows, checking and removal in the review table."""
import re

from playwright.sync_api import expect

META_TAIL = ", from most of the receipts: the form's Month and the Bank Indonesia rates for every amount."


def field(page, column, no):
    return page.get_by_label(f"{column}, No. {no}", exact=True)


def sgd(page, no):
    return page.locator("tr.receipt").nth(no - 1).locator("td.sgd")


def rate_requests(page):
    urls = []
    page.on("request", lambda request: urls.append(request.url) if "/api/rates" in request.url else None)
    return urls


def test_three_myr_receipts_show_3_94_and_the_claim_month_line(claim_page, add_samples):
    add_samples(3)
    expect(claim_page.locator("tr.receipt td.sgd")).to_have_text(["3.94"] * 3)
    expect(claim_page.locator("#sheetMeta")).to_have_text("3 receipts dated Oct 2026. Claim month Oct 2026" + META_TAIL)


def test_typed_amounts_and_currencies_convert_and_no_date_gives_a_dash(claim_page, add_samples):
    add_samples(3)
    amount = field(claim_page, "Amount", 1)
    amount.fill("")
    amount.press_sequentially("1.250,00")
    expect(amount).to_be_focused()
    expect(amount).to_have_value("1.250,00")
    expect(sgd(claim_page, 1)).to_have_text("393.52")
    assert claim_page.evaluate("() => receipts.map(r => r.touched)") == [True, False, False]
    amount.fill("12,5")
    expect(sgd(claim_page, 1)).to_have_text("3.94")
    field(claim_page, "Currency", 1).fill("IDR")
    amount.fill("44,000")
    expect(sgd(claim_page, 1)).to_have_text("3.09")
    for no in (1, 2, 3):
        field(claim_page, "Date", no).fill("")
    expect(claim_page.locator("tr.receipt td.sgd")).to_have_text(["–"] * 3)
    expect(claim_page.locator("#sheetMeta")).to_have_text("3 receipts.")


def test_amount_is_formatted_when_the_field_loses_focus(claim_page, add_samples):
    add_samples(1)
    amount = field(claim_page, "Amount", 1)
    amount.fill("12,5")
    amount.blur()
    expect(amount).to_have_value("12.50")
    field(claim_page, "Currency", 1).fill("IDR")
    amount.fill("44,000")
    amount.blur()
    expect(amount).to_have_value("44000")
    amount.fill("1.250.000")
    amount.blur()
    expect(amount).to_have_value("1.250.000")
    expect(sgd(claim_page, 1)).to_have_text("–")
    expect(sgd(claim_page, 1)).to_have_attribute("data-state", "incomplete")


def test_currency_is_upper_cased_and_rm_converts_as_myr(claim_page, add_samples):
    add_samples(1)
    currency = field(claim_page, "Currency", 1)
    currency.fill("IDR")
    expect(sgd(claim_page, 1)).to_have_text("0.00")
    currency.fill("rm")
    expect(currency).to_have_value("RM")
    expect(sgd(claim_page, 1)).to_have_text("3.94")
    currency.blur()
    expect(currency).to_have_value("MYR")
    currency.fill("MY")
    expect(sgd(claim_page, 1)).to_have_text("–")


def test_a_rate_still_loading_shows_rate_ellipsis(claim_page, add_samples, hold):
    held = hold(re.compile(r"/api/rates\?"))
    add_samples(1)
    expect(sgd(claim_page, 1)).to_have_text("rate…")
    expect(sgd(claim_page, 1)).to_have_attribute("data-state", "pending")
    held.release()
    expect(sgd(claim_page, 1)).to_have_text("3.94")
    expect(sgd(claim_page, 1)).to_have_attribute("data-state", "ok")


def test_an_unquoted_currency_shows_no_rate(claim_page, add_samples):
    add_samples(1)
    field(claim_page, "Currency", 1).fill("INR")
    expect(sgd(claim_page, 1)).to_have_text("no rate")
    expect(sgd(claim_page, 1)).to_have_attribute("data-state", "error")


def test_each_currency_and_month_is_requested_once(claim_page, add_samples, app_url):
    urls = rate_requests(claim_page)
    add_samples(3)
    expect(claim_page.locator("tr.receipt td.sgd")).to_have_text(["3.94"] * 3)
    assert sorted(urls) == [f"{app_url}/api/rates?currency=MYR&year=2026&month=10",
                            f"{app_url}/api/rates?currency=SGD&year=2026&month=10"]
    field(claim_page, "Currency", 1).fill("IDR")
    field(claim_page, "Currency", 2).fill("SGD")
    expect(sgd(claim_page, 1)).to_have_text("0.00")
    expect(sgd(claim_page, 2)).to_have_text("12.50")
    assert len(urls) == 2


def test_an_sgd_receipt_shows_its_own_amount_without_a_rate_request(claim_page, model, add_samples):
    urls = rate_requests(claim_page)
    model.reply["currency"] = "SGD"
    add_samples(1)
    expect(sgd(claim_page, 1)).to_have_text("12.50")
    expect(claim_page.locator("#sheetMeta")).to_have_text("1 receipt dated Oct 2026. Claim month Oct 2026" + META_TAIL)
    assert urls == []


def test_the_claim_month_follows_most_receipts_and_reconverts_every_row(claim_page, add_samples):
    add_samples(3)
    for no in (1, 2):
        field(claim_page, "Date", no).fill("2026-09-10")
    expect(claim_page.locator("tr.receipt td.sgd")).to_have_text(["3.92"] * 3)
    expect(claim_page.locator("#sheetMeta")).to_have_text(
        "3 receipts dated Sep and Oct 2026. Claim month Sep 2026" + META_TAIL)
