"""Part B of RCP-3: conversion to SGD, detail rows, checking and removal in the review table."""
import io
import re
from pathlib import Path

import pypdfium2
from playwright.sync_api import expect

import vision

SAMPLES = sorted((Path(__file__).resolve().parents[3] / "samples").glob("receipt-0*"))
SAMPLE_01 = SAMPLES[0]
META_TAIL = ", from most of the receipts: the form's Month and the Bank Indonesia rates for every amount."


def field(page, column, no):
    return page.get_by_label(f"{column}, No. {no}", exact=True)


def sgd(page, no):
    return page.locator("tr.receipt").nth(no - 1).locator("td.sgd")


def photo(page, no):
    return page.locator("tr.receipt").nth(no - 1).locator("button.photo")


def detail(page, no):
    return page.locator("tr.receipt").nth(no - 1).locator("xpath=following-sibling::tr[1]")


def blank_pdf(sizes):
    """A synthetic PDF with one blank page per (width, height) in points (a copy of test_pdf's helper)."""
    document = pypdfium2.PdfDocument.new()
    try:
        for width, height in sizes:
            document.new_page(width, height)
        buffer = io.BytesIO()
        document.save(buffer)
        return buffer.getvalue()
    finally:
        document.close()


def msg(page):
    return page.locator("#status .msg")


def remove_button(page, no, name="Shop"):
    return page.get_by_role("button", name=f"Remove No. {no}, {name}", exact=True)


def amounts(page):
    return page.locator("tr.receipt input[inputmode='decimal']").evaluate_all("els => els.map(e => e.value)")


def rate_requests(page):
    urls = []
    page.on("request", lambda request: urls.append(request.url) if "/api/rates" in request.url else None)
    return urls


def test_three_myr_receipts_show_3_94_and_the_claim_month_line(claim_page, add_samples):
    add_samples(3)
    expect(claim_page.locator("tr.receipt td.sgd")).to_have_text(["3.94"] * 3)
    expect(claim_page.locator("#sheetMeta")).to_have_text("3 receipts dated Oct 2026. Claim month Oct 2026" + META_TAIL)


def test_typed_amounts_and_currencies_convert_and_no_date_gives_a_dash(claim_page, model, add_samples):
    for day in ("05", "06", "07"):   # RCP-4: distinct dates, so no row is a near-match duplicate
        model.reply["date"] = f"2026-10-{day}"
        add_samples(1)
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


def test_each_currency_and_month_is_requested_once(claim_page, model, add_samples, app_url):
    urls = rate_requests(claim_page)
    for day in ("05", "06", "07"):   # RCP-4: distinct dates, so no row is a near-match duplicate
        model.reply["date"] = f"2026-10-{day}"
        add_samples(1)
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
    claim_page.locator("#office").select_option("SG")   # RCP-4: reimbursed in SGD, so the slip needs no rate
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


def test_category_change_replaces_a_default_description_and_keeps_a_typed_one(claim_page, add_samples):
    add_samples(1)
    photo(claim_page, 1).click()
    description = detail(claim_page, 1).get_by_label("Claim description", exact=True)
    expect(description).to_have_value("Meals")
    category = field(claim_page, "Category", 1)
    category.select_option("Taxi")
    expect(description).to_have_value("Transport")
    description.fill("Team dinner")
    category.select_option("Meal")
    expect(description).to_have_value("Team dinner")
    description.fill("")
    category.select_option("Taxi")
    expect(description).to_have_value("Transport")


def test_the_photo_opens_a_detail_row_and_close_returns_focus_to_it(claim_page, model, add_samples):
    for day in ("05", "06"):   # RCP-4: distinct dates, so no row is a near-match duplicate
        model.reply["date"] = f"2026-10-{day}"
        add_samples(1)
    first, row = photo(claim_page, 1), detail(claim_page, 1)
    expect(row).to_be_hidden()
    first.click()
    expect(first).to_have_attribute("aria-expanded", "true")
    expect(row).to_be_visible()
    expect(row).to_have_class("detail")
    expect(row.locator('td[colspan="9"]')).to_have_count(1)
    expect(row.locator("img")).to_have_attribute("alt", "Receipt photo: Shop")
    link = row.get_by_role("link", name="Open full size", exact=True)
    expect(link).to_have_attribute("target", "_blank")
    assert link.get_attribute("href") == row.locator("img").get_attribute("src")
    remarks = row.get_by_label("Remarks", exact=True)
    expect(remarks).to_have_js_property("tagName", "TEXTAREA")
    expect(remarks).to_have_attribute("rows", "3")
    expect(remarks).to_have_value("Lunch at Shop")
    expect(row).to_contain_text("File: receipt-01-cafe-myr.png")
    photo(claim_page, 2).click()
    expect(row).to_be_visible()
    expect(detail(claim_page, 2)).to_be_visible()
    remarks.fill("Synthetic note")
    assert claim_page.evaluate("() => [receipts[0].remarks, receipts[0].touched]") == ["Synthetic note", True]
    row.get_by_role("button", name="Close", exact=True).click()
    expect(row).to_be_hidden()
    expect(first).to_have_attribute("aria-expanded", "false")
    expect(first).to_be_focused()


def test_a_pdf_the_server_rendered_shows_its_stored_png(claim_page, model):
    claim_page.set_input_files("#fileInput", {"name": "trip.pdf", "mimeType": "application/pdf",
                                              "buffer": blank_pdf([(200, 300)])})
    expect(photo(claim_page, 1).locator("img")).to_have_attribute(
        "src", re.compile(r"^/api/receipts/[0-9a-f-]{36}/image$"))
    photo(claim_page, 1).click()
    expect(detail(claim_page, 1).locator("img")).to_have_attribute("alt", "Receipt photo: Shop")
    expect(detail(claim_page, 1).locator("object")).to_have_count(0)


def test_a_pdf_named_file_the_server_did_not_render_previews_as_a_document(claim_page, model):
    claim_page.set_input_files("#fileInput", {"name": "scan.pdf", "mimeType": "application/pdf",
                                              "buffer": SAMPLE_01.read_bytes()})
    expect(photo(claim_page, 1).locator(".doc")).to_have_count(1)
    expect(photo(claim_page, 1).locator("img")).to_have_count(0)
    photo(claim_page, 1).click()
    expect(detail(claim_page, 1).locator('object[type="application/pdf"]')).to_have_attribute("aria-label", "Receipt Shop")


def test_accept_checks_every_converted_row_and_enables_download(claim_page, model, monkeypatch):
    days, read = iter(["2026-10-05", "2026-10-06", "2026-10-07"]), vision.extract_receipt_images

    def read_dated(images, timeout=60):   # RCP-4: one date per file, so no row is a near-match duplicate
        model.reply["date"] = next(days)
        return read(images, timeout)

    monkeypatch.setattr(vision, "extract_receipt_images", read_dated)
    claim_page.set_input_files("#fileInput", SAMPLES[:3])
    expect(claim_page.locator("tr.receipt td.sgd")).to_have_text(["3.94"] * 3)
    accept, download = claim_page.locator("#acceptAllBtn"), claim_page.locator("#downloadBtn")
    expect(accept).to_have_text("Accept 3 unflagged")
    expect(download).to_be_disabled()
    expect(claim_page.locator("#downloadLabel")).to_have_text("3 to check")
    expect(msg(claim_page)).to_have_text("All 3 receipts read. Check them against their photos, then accept 3 unflagged.")
    expect(claim_page.locator("#rows tr.group")).to_have_count(0)
    accept.click()
    expect(accept).to_be_hidden()
    for no in (1, 2, 3):
        expect(claim_page.get_by_label(f"Checked, No. {no}, Shop", exact=True)).to_be_checked()
    assert claim_page.evaluate("() => receipts.map(r => r.touched)") == [False] * 3
    expect(download).to_be_enabled()
    expect(claim_page.locator("#downloadLabel")).to_have_text("Download · 3 receipts")
    expect(msg(claim_page)).to_have_text("Accepted 3 receipts. Every receipt is checked; download when ready.")
    expect(download).to_be_focused()


def test_a_flagged_row_sits_under_needs_a_look_above_the_unflagged_group(claim_page, model):
    claim_page.evaluate("() => { window.rowFlags = r => r === receipts[0] ? ['synthetic flag'] : []; }")
    claim_page.set_input_files("#fileInput", SAMPLES[:4])
    expect(claim_page.locator("tr.receipt td.sgd")).to_have_text(["3.94"] * 4)
    expect(claim_page.locator("#rows tr.group .title")).to_have_text(["Needs a look · 1", "No issues found · 3"])
    expect(claim_page.locator("#rows tr.group .hint")).to_have_text(
        ["Fix what is red, compare possible duplicates, then accept.", "0 of 3 checked"])
    order = claim_page.eval_on_selector_all(
        "#rows > tr:not(.detail)", "trs => trs.map(tr => tr.matches('.group') ? 'group' : tr.querySelector('td.no').textContent)")
    assert order == ["group", "01", "group", "02", "03", "04"]
    expect(claim_page.locator("tr.receipt").first.locator('input[type="checkbox"]')).to_have_count(0)
    expect(msg(claim_page)).to_have_text("All 4 receipts read. 1 needs a look at the top of the table. "
                                         "Check the rest against their photos, then accept 3 unflagged.")
    expect(claim_page.locator("#acceptAllBtn")).to_have_text("Accept 3 unflagged")
    expect(claim_page.locator("#downloadLabel")).to_have_text("4 to check")
    claim_page.locator("#acceptAllBtn").click()
    expect(claim_page.locator("#rows tr.group .hint").nth(1)).to_have_text("3 of 3 checked")
    expect(claim_page.locator("#downloadLabel")).to_have_text("1 to check")
    expect(msg(claim_page)).to_have_text("Accepted 3 receipts. 1 still needs a look at the top of the table.")
    expect(claim_page.locator("#sheetTitle")).to_be_focused()


def test_a_checkbox_waits_for_a_converted_amount_and_an_edit_never_unchecks(claim_page, add_samples, hold):
    held = hold(re.compile(r"/api/rates\?"))
    add_samples(1)
    box = claim_page.get_by_label("Checked, No. 1, Shop", exact=True)
    expect(box).to_be_disabled()
    held.release()
    expect(box).to_be_enabled()
    assert claim_page.evaluate("() => receipts[0].touched") is False
    box.check()
    assert claim_page.evaluate("() => receipts[0].touched") is True
    expect(claim_page.locator("#downloadLabel")).to_have_text("Download · 1 receipt")
    expect(claim_page.locator("#downloadBtn")).to_be_enabled()
    field(claim_page, "Amount", 1).fill("20")
    expect(box).to_be_checked()
    field(claim_page, "Amount", 1).fill("")
    expect(sgd(claim_page, 1)).to_have_text("–")
    expect(box).not_to_be_checked()   # RCP-4: shown unticked while "Amount missing" blocks the row
    assert claim_page.evaluate("() => receipts[0].checked") is True   # the edit did not uncheck it
    expect(box).to_be_disabled()
    expect(claim_page.locator("#downloadLabel")).to_have_text("1 to check")
    expect(claim_page.locator("#downloadBtn")).to_be_disabled()


def test_download_label_follows_the_first_matching_situation(claim_page, model, hold):
    label, download = claim_page.locator("#downloadLabel"), claim_page.locator("#downloadBtn")
    expect(label).to_have_text("Download claim")
    expect(download).to_be_disabled()
    held = hold(re.compile(r"/api/extract$"))
    claim_page.set_input_files("#fileInput", SAMPLE_01)
    expect(label).to_have_text("Reading receipts…")
    expect(download).to_be_disabled()
    held.release()
    expect(label).to_have_text("1 to check")
    claim_page.get_by_label("Checked, No. 1, Shop", exact=True).check()
    expect(label).to_have_text("Download · 1 receipt")
    expect(download).to_be_enabled()


def test_removing_row_2_of_3_renumbers_and_undo_restores_it(claim_page, model, add_samples):
    for day in ("05", "06", "07"):   # RCP-4: distinct dates, so no row is a near-match duplicate
        model.reply["date"] = f"2026-10-{day}"
        add_samples(1)
    amount = field(claim_page, "Amount", 2)
    amount.fill("20")
    amount.blur()
    expect(amount).to_have_value("20.00")
    expect(remove_button(claim_page, 2)).to_have_attribute("title", "Remove")
    remove_button(claim_page, 2).click()
    expect(claim_page.locator("tr.receipt td.no")).to_have_text(["01", "02"])
    assert amounts(claim_page) == ["12.50", "12.50"]
    expect(msg(claim_page)).to_have_text("Removed No. 2, Shop. Later receipts moved up.")
    undo = claim_page.locator("#status").get_by_role("button", name="Undo", exact=True)
    expect(undo).to_be_visible()
    expect(remove_button(claim_page, 2)).to_be_focused()
    undo.click()
    expect(claim_page.locator("tr.receipt td.no")).to_have_text(["01", "02", "03"])
    assert amounts(claim_page) == ["12.50", "20.00", "12.50"]
    expect(msg(claim_page)).to_have_text("Restored No. 2, Shop.")
    expect(undo).to_have_count(0)
    expect(remove_button(claim_page, 2)).to_be_focused()


def test_removing_the_last_row_focuses_the_row_before(claim_page, add_samples):
    add_samples(3)
    remove_button(claim_page, 3).click()
    expect(msg(claim_page)).to_have_text("Removed No. 3, Shop.")
    expect(remove_button(claim_page, 2)).to_be_focused()


def test_removing_the_only_row_shows_the_empty_state_and_focuses_the_file_input(claim_page, add_samples):
    add_samples(1)
    remove_button(claim_page, 1).click()
    expect(claim_page.locator("#empty")).to_be_visible()
    expect(claim_page.locator("#sheet")).to_be_hidden()
    expect(claim_page.locator("#fileInput")).to_be_focused()
    expect(claim_page.locator("#downloadLabel")).to_have_text("Download claim")


def test_a_removed_row_takes_its_open_detail_row_and_undo_brings_both_back(claim_page, model, add_samples):
    for day in ("05", "06"):   # RCP-4: distinct dates, so no row is a near-match duplicate
        model.reply["date"] = f"2026-10-{day}"
        add_samples(1)
    photo(claim_page, 2).click()
    expect(detail(claim_page, 2)).to_be_visible()
    remove_button(claim_page, 2).click()
    expect(claim_page.locator("#rows tr.detail")).to_have_count(1)
    expect(claim_page.locator("#rows tr.detail").first).to_be_hidden()
    claim_page.locator("#status").get_by_role("button", name="Undo", exact=True).click()
    expect(detail(claim_page, 2)).to_be_visible()


def test_a_row_without_a_vendor_is_named_by_its_description_then_its_file(claim_page, model, add_samples):
    model.reply["vendor"] = None
    add_samples(1)
    expect(remove_button(claim_page, 1, "Meals")).to_have_count(1)
    expect(claim_page.get_by_role("checkbox", name="Checked, No. 1, Meals", exact=True)).to_have_count(1)
    expect(claim_page.get_by_role("button", name="Photo and remarks, No. 1, Meals", exact=True)).to_have_count(1)
    photo(claim_page, 1).click()
    detail(claim_page, 1).get_by_label("Claim description", exact=True).fill("")
    expect(remove_button(claim_page, 1, "receipt-01-cafe-myr.png")).to_have_count(1)


def test_only_the_last_removal_can_be_undone(claim_page, add_samples):
    add_samples(3)
    remove_button(claim_page, 1).click()
    remove_button(claim_page, 1).click()
    claim_page.locator("#status").get_by_role("button", name="Undo", exact=True).click()
    expect(claim_page.locator("tr.receipt")).to_have_count(2)
    expect(msg(claim_page)).to_have_text("Restored No. 1, Shop.")
    expect(claim_page.locator("#status button")).to_have_count(0)
