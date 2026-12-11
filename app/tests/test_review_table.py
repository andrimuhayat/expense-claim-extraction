"""RCP-3 part B: the receipt review table, driven in headless Chrome.

The model is stubbed (live_app.model); the rates come from the committed Bank Indonesia cache.
"""
import hashlib
import json
import re
from pathlib import Path

from playwright.sync_api import expect

import vision
from live_app import FakeGeminiResponse


SAMPLES = Path(__file__).resolve().parent.parent.parent / "samples"
SAMPLE_PNGS = sorted(SAMPLES.glob("*.png"))[:3]
ERROR = re.compile(r"\berror\b")
META_TAIL = "from most of the receipts: the form's Month and the Bank Indonesia rates for every amount."


def files(count, prefix="receipt"):
    return [{"name": f"{prefix}-{i:02d}.png", "mimeType": "image/png", "buffer": f"png {prefix} {i}".encode()}
            for i in range(1, count + 1)]


def rows(page):
    return page.locator("#rows tr.receipt")


def add(page, payload, expected_rows):
    page.set_input_files("#fileInput", payload)
    expect(rows(page)).to_have_count(expected_rows)
    expect(page.locator("#queue li")).to_have_count(0)


def spread_dates(model, monkeypatch):
    """The model reads each file on its own day (the 5th, the 6th, ...), so no receipt is a near match of another."""
    def answer(*args, **kwargs):
        model["calls"] += 1
        return FakeGeminiResponse(dict(model["reply"], date=f"2026-10-{4 + model['calls']:02d}"))

    monkeypatch.setattr(vision.requests, "post", answer)


def sgd(page, n):
    return rows(page).nth(n - 1).locator(".sgd")


def label(page, text):
    return page.get_by_label(text, exact=True)


def hold(page, pattern):
    """Routes that are never answered, so the requests stay pending."""
    held = []
    page.route(pattern, held.append)
    return held


# Empty state and the drop zone

def test_empty_state_shows_before_the_first_receipt(page):
    expect(page.get_by_role("heading", name="Nothing on the claim yet")).to_be_visible()
    expect(page.locator("#emptyState")).to_contain_text(
        "Add every receipt for the claim at once. Each one lands in a table with its date, country, category and "
        "amount. Rows that need you sit at the top; the rest take one click to accept.")
    expect(page.locator("#sheet")).to_be_hidden()
    expect(page.locator("#queue")).to_be_hidden()


def test_drop_zone_takes_many_images_and_pdfs(page):
    expect(page.locator("#fileInput")).to_have_attribute("multiple", "")
    expect(page.locator("#fileInput")).to_have_attribute("accept", "image/*,.pdf")
    expect(page.locator("#drop")).to_contain_text("Add receipts")
    expect(page.locator("#drop")).to_contain_text(
        "Drop the month's photos or PDFs here, or choose them all at once. Each one is read in about 8 seconds "
        "and joins the table below.")
    expect(page.locator("#drop").get_by_role("button", name="Choose files")).to_be_visible()


# AC6: three receipts join the table

def test_three_sample_receipts_join_the_table_converted(page, model):
    for n, path in enumerate(SAMPLE_PNGS, 1):  # one at a time, each read on its own day: no near matches
        model["reply"] = dict(model["reply"], date=f"2026-10-{4 + n:02d}")
        add(page, [str(path)], n)
    expect(page.locator("#emptyState")).to_be_hidden()
    expect(page.locator("#sheet")).to_be_visible()
    expect(page.get_by_role("heading", name="Receipts")).to_be_visible()
    for n in (1, 2, 3):
        row = rows(page).nth(n - 1)
        expect(row.locator(".no")).to_have_text(f"0{n}")
        expect(label(page, f"Date, No. {n}")).to_have_value(f"2026-10-{4 + n:02d}")
        expect(label(page, f"Country of booking, No. {n}")).to_have_value("Malaysia")
        expect(label(page, f"Category, No. {n}")).to_have_value("Meal")
        expect(label(page, f"Currency, No. {n}")).to_have_value("MYR")
        expect(label(page, f"Amount, No. {n}")).to_have_value("12.50")
        expect(sgd(page, n)).to_have_text("3.94")
    expect(page.locator("#sheetMeta")).to_have_text(f"3 receipts dated Oct 2026. Claim month Oct 2026, {META_TAIL}")


def test_status_after_reading_points_to_the_accept_button(page, model, monkeypatch):
    spread_dates(model, monkeypatch)
    add(page, files(3), 3)
    expect(page.locator("#status")).to_have_text(
        "All 3 receipts read. Check them against their photos, then accept 3 unflagged.")


def test_each_receipt_keeps_the_sha256_of_its_file(page, model):
    payload = files(1)
    add(page, payload, 1)
    expect(rows(page).nth(0)).to_have_attribute("data-sha256", hashlib.sha256(payload[0]["buffer"]).hexdigest())


def test_row_values_fall_back_and_normalise(page):
    body = {"receipt_id": "z", "image_url": "/api/receipts/z/image", "vendor": "Shop", "date": None,
            "amount": 44000, "currency": " idr ", "category": None, "description": None,
            "country_of_booking": None, "remarks": None, "rendered_from_pdf": False, "pdf_pages_read": None}
    page.route("**/api/extract", lambda route: route.fulfill(status=200, content_type="application/json",
                                                             body=json.dumps(body)))
    add(page, files(1), 1)
    expect(label(page, "Date, No. 1")).to_have_value("")
    expect(label(page, "Country of booking, No. 1")).to_have_value("")
    expect(label(page, "Category, No. 1")).to_have_value("")
    expect(label(page, "Currency, No. 1")).to_have_value("IDR")
    expect(label(page, "Amount, No. 1")).to_have_value("44000")
    rows(page).nth(0).locator("button.photo").click()
    expect(page.get_by_label("Claim description", exact=True)).to_have_value("Shop")


def test_rm_from_the_model_becomes_myr(page, model):
    model["reply"] = dict(model["reply"], currency="RM")
    add(page, files(1), 1)
    expect(label(page, "Currency, No. 1")).to_have_value("MYR")
    expect(sgd(page, 1)).to_have_text("3.94")


def test_country_and_category_selects_list_the_served_values(page, model):
    add(page, files(1), 1)
    countries = page.eval_on_selector_all('[aria-label="Country of booking, No. 1"] option', "o => o.map(x => x.text)")
    categories = page.eval_on_selector_all('[aria-label="Category, No. 1"] option', "o => o.map(x => x.text)")
    assert countries[0] == "Not set" and len(countries) == 16
    assert categories[0] == "Pick a category" and len(categories) == 30


# AC7: amounts, currencies and the In SGD cell

def test_typed_amounts_convert_as_typed(page, model, monkeypatch):
    spread_dates(model, monkeypatch)
    add(page, files(3), 3)
    amount = label(page, "Amount, No. 1")
    amount.fill("1.250,00")
    expect(sgd(page, 1)).to_have_text("393.52")
    amount.fill("12,5")
    expect(sgd(page, 1)).to_have_text("3.94")
    label(page, "Currency, No. 1").fill("IDR")
    amount.fill("44,000")
    expect(sgd(page, 1)).to_have_text("3.09")
    for n in (1, 2, 3):
        label(page, f"Date, No. {n}").fill("")
    for n in (1, 2, 3):
        expect(sgd(page, n)).to_have_text("–")


def test_dot_last_amount_and_sgd_row_need_no_rate(page, model):
    add(page, files(1), 1)
    label(page, "Currency, No. 1").fill("SGD")
    label(page, "Amount, No. 1").fill("1,234.56")
    expect(sgd(page, 1)).to_have_text("1,234.56")
    label(page, "Amount, No. 1").fill("1 234,5")
    expect(sgd(page, 1)).to_have_text("1,234.50")


def test_amount_is_formatted_when_it_loses_focus(page, model):
    add(page, files(1), 1)
    amount = label(page, "Amount, No. 1")
    amount.fill("1.250,00")
    amount.blur()
    expect(amount).to_have_value("1250.00")
    label(page, "Currency, No. 1").fill("VND")
    amount.fill("44,000")
    amount.blur()
    expect(amount).to_have_value("44000")


def test_empty_amount_or_bad_currency_shows_a_dash(page, model, monkeypatch):
    spread_dates(model, monkeypatch)
    add(page, files(2), 2)
    label(page, "Amount, No. 1").fill("")
    expect(sgd(page, 1)).to_have_text("–")
    label(page, "Currency, No. 2").fill("M1")
    expect(sgd(page, 2)).to_have_text("–")


def test_currency_is_upper_cased_and_rm_stored_as_myr(page, model):
    add(page, files(1), 1)
    currency = label(page, "Currency, No. 1")
    expect(currency).to_have_attribute("maxlength", "3")
    currency.fill("usd")
    expect(currency).to_have_value("USD")
    expect(sgd(page, 1)).to_have_text("16.02")
    currency.fill("rm")
    expect(sgd(page, 1)).to_have_text("3.94")
    currency.blur()
    expect(currency).to_have_value("MYR")


def test_pending_and_failed_rates_show_their_state(page, model, monkeypatch):
    spread_dates(model, monkeypatch)
    held = hold(page, "**/api/rates?currency=USD*")
    add(page, files(2), 2)
    label(page, "Currency, No. 1").fill("USD")
    expect(sgd(page, 1)).to_have_text("rate…")
    expect(label(page, "Checked, No. 1, Shop")).to_be_disabled()
    label(page, "Currency, No. 2").fill("INR")
    expect(sgd(page, 2)).to_have_text("no rate")
    expect(label(page, "Checked, No. 2, Shop")).to_be_disabled()
    assert held


def test_rates_are_requested_once_per_currency_and_month(page, model, monkeypatch):
    spread_dates(model, monkeypatch)
    requested = []
    page.on("request", lambda r: requested.append(r.url) if "/api/rates" in r.url else None)
    add(page, files(3), 3)
    expect(sgd(page, 3)).to_have_text("3.94")
    label(page, "Amount, No. 1").fill("20")
    label(page, "Currency, No. 2").fill("IDR")
    expect(sgd(page, 2)).to_have_text("0.00")
    assert sorted(re.sub(r"^.*\?", "", u) for u in requested) == [
        "currency=MYR&year=2026&month=10", "currency=SGD&year=2026&month=10"]


# Claim month and the summary line

def test_claim_month_is_the_most_common_month(page, model):
    add(page, files(3), 3)
    label(page, "Date, No. 1").fill("2026-09-10")
    label(page, "Date, No. 2").fill("2026-09-12")
    expect(page.locator("#sheetMeta")).to_have_text(
        f"3 receipts dated Sep and Oct 2026. Claim month Sep 2026, {META_TAIL}")
    expect(sgd(page, 3)).to_have_text("3.92")


def test_a_tie_between_months_goes_to_the_later_one(page, model):
    add(page, files(2), 2)
    label(page, "Date, No. 1").fill("2026-09-10")
    expect(page.locator("#sheetMeta")).to_have_text(
        f"2 receipts dated Sep and Oct 2026. Claim month Oct 2026, {META_TAIL}")


def test_summary_line_names_three_months_and_years(page, model):
    add(page, files(3), 3)
    label(page, "Date, No. 1").fill("2026-08-10")
    label(page, "Date, No. 2").fill("2026-09-10")
    expect(page.locator("#sheetMeta")).to_contain_text("3 receipts dated Aug, Sep and Oct 2026.")
    label(page, "Date, No. 1").fill("2025-12-30")
    label(page, "Date, No. 2").fill("2026-10-01")
    expect(page.locator("#sheetMeta")).to_contain_text("3 receipts dated Dec 2025 and Oct 2026.")


def test_summary_line_without_dates_counts_the_receipts(page, model):
    add(page, files(1), 1)
    label(page, "Date, No. 1").fill("")
    expect(page.locator("#sheetMeta")).to_have_text("1 receipt.")


# AC8: the category's default description

def test_category_change_replaces_only_the_default_description(page, model):
    add(page, files(1), 1)
    rows(page).nth(0).locator("button.photo").click()
    description = page.get_by_label("Claim description", exact=True)
    expect(description).to_have_value("Meals")
    label(page, "Category, No. 1").select_option("Taxi")
    expect(description).to_have_value("Transport")
    description.fill("Team dinner")
    label(page, "Category, No. 1").select_option("Meal")
    expect(description).to_have_value("Team dinner")


# The detail row

def test_photo_opens_and_closes_the_detail_row(page, model):
    add(page, [str(SAMPLE_PNGS[0])], 1)
    photo = label(page, "Photo and remarks, No. 1, Shop")
    expect(photo).to_have_attribute("aria-expanded", "false")
    photo.click()
    expect(photo).to_have_attribute("aria-expanded", "true")
    detail = page.locator("#rows tr.detail").nth(0)
    expect(detail.locator("td")).to_have_attribute("colspan", "9")
    expect(detail.get_by_role("img", name="Receipt photo: Shop")).to_be_visible()
    expect(detail.get_by_role("link", name="Open full size")).to_have_attribute("target", "_blank")
    expect(detail.get_by_label("Remarks", exact=True)).to_have_value("Lunch at Shop")
    expect(detail.get_by_label("Remarks", exact=True)).to_have_attribute("rows", "3")
    expect(detail).to_contain_text(f"File: {SAMPLE_PNGS[0].name}")
    detail.get_by_role("button", name="Close").click()
    expect(detail).to_be_hidden()
    expect(photo).to_be_focused()
    expect(photo).to_have_attribute("aria-expanded", "false")


def test_several_detail_rows_open_at_once(page, model):
    add(page, files(2), 2)
    label(page, "Photo and remarks, No. 1, Shop").click()
    label(page, "Photo and remarks, No. 2, Shop").click()
    expect(page.locator("#rows tr.detail:visible")).to_have_count(2)


def test_a_pdf_the_server_did_not_render_previews_as_a_document(page):
    body = {"receipt_id": "x", "image_url": "/api/receipts/x/image", "vendor": "Shop", "date": "2026-10-05",
            "amount": 12.5, "currency": "MYR", "category": "Meal", "description": "Meals",
            "country_of_booking": "Malaysia", "remarks": "", "rendered_from_pdf": False, "pdf_pages_read": None}
    page.route("**/api/extract", lambda route: route.fulfill(status=200, content_type="application/json",
                                                             body=json.dumps(body)))
    add(page, [{"name": "bill.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-1.4 synthetic"}], 1)
    expect(rows(page).nth(0).locator("button.photo .doc")).to_be_visible()
    rows(page).nth(0).locator("button.photo").click()
    preview = page.locator('#rows tr.detail object[type="application/pdf"]')
    expect(preview).to_have_attribute("aria-label", "Receipt Shop")


def test_a_rendered_pdf_previews_its_stored_png(page):
    body = {"receipt_id": "y", "image_url": "/api/receipts/y/image", "vendor": "Shop", "date": "2026-10-05",
            "amount": 12.5, "currency": "MYR", "category": "Meal", "description": "Meals",
            "country_of_booking": "Malaysia", "remarks": "", "rendered_from_pdf": True, "pdf_pages_read": 1}
    page.route("**/api/extract", lambda route: route.fulfill(status=200, content_type="application/json",
                                                             body=json.dumps(body)))
    add(page, [{"name": "bill.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-1.4 synthetic"}], 1)
    rows(page).nth(0).locator("button.photo").click()
    expect(page.locator("#rows tr.detail img")).to_have_attribute("src", "/api/receipts/y/image")


def test_row_controls_carry_column_and_row_labels(page, model):
    add(page, files(1), 1)
    for text in ["Photo and remarks, No. 1, Shop", "Date, No. 1", "Country of booking, No. 1", "Category, No. 1",
                 "Currency, No. 1", "Amount, No. 1", "Remove No. 1, Shop", "Checked, No. 1, Shop"]:
        expect(label(page, text)).to_have_count(1)
    expect(label(page, "Amount, No. 1")).to_have_attribute("inputmode", "decimal")


# AC9: groups, checking and the Download button

def test_accept_unflagged_checks_every_converted_row(page, model, monkeypatch):
    spread_dates(model, monkeypatch)
    add(page, files(3), 3)
    accept = page.locator("#acceptAllBtn")
    expect(accept).to_have_text("Accept 3 unflagged")
    expect(page.locator("#downloadBtn")).to_be_disabled()
    expect(page.locator("#downloadLabel")).to_have_text("3 to check")
    accept.click()
    expect(accept).to_be_hidden()
    expect(page.locator("#okHint")).to_have_text("3 of 3 checked")
    expect(page.locator("#downloadBtn")).to_be_enabled()
    expect(page.locator("#downloadLabel")).to_have_text("Download · 3 receipts")
    expect(page.locator("#status")).to_have_text("Accepted 3 receipts. Every receipt is checked; download when ready.")
    expect(page.locator("#downloadBtn")).to_be_focused()


def test_accept_moves_focus_to_the_heading_while_a_row_is_unchecked(page, model, monkeypatch):
    spread_dates(model, monkeypatch)
    add(page, files(2), 2)
    label(page, "Currency, No. 2").fill("INR")
    expect(sgd(page, 2)).to_have_text("no rate")
    expect(page.locator("#acceptAllBtn")).to_have_text("Accept 1 unflagged")
    page.click("#acceptAllBtn")
    expect(page.locator("#status")).to_have_text("Accepted 1 receipt. 1 still needs a look at the top of the table.")
    expect(page.get_by_role("heading", name="Receipts")).to_be_focused()
    expect(page.locator("#downloadLabel")).to_have_text("1 to check")


def test_only_the_unflagged_group_shows_no_group_header(page, model, monkeypatch):
    spread_dates(model, monkeypatch)
    add(page, files(2), 2)
    expect(page.locator("#needsHead")).to_be_hidden()
    expect(page.locator("#okHead")).to_be_hidden()
    expect(page.locator("#okHead")).to_contain_text("No issues found · 2")
    expect(page.locator("#okHint")).to_have_text("0 of 2 checked")


def test_editing_a_checked_row_keeps_it_checked(page, model):
    add(page, files(1), 1)
    box = label(page, "Checked, No. 1, Shop")
    expect(box).not_to_be_checked()
    box.check()
    label(page, "Amount, No. 1").fill("15")
    label(page, "Date, No. 1").fill("2026-10-06")
    expect(box).to_be_checked()
    expect(page.locator("#downloadLabel")).to_have_text("Download · 1 receipt")


# AC10: removing and capacity

def test_remove_renumbers_and_undo_restores_the_position(page, model, monkeypatch):
    spread_dates(model, monkeypatch)
    add(page, files(3), 3)
    label(page, "Amount, No. 2").fill("20")
    label(page, "Remove No. 2, Shop").click()
    expect(rows(page)).to_have_count(2)
    expect(rows(page).nth(1).locator(".no")).to_have_text("02")
    expect(label(page, "Amount, No. 2")).to_have_value("12.50")
    expect(page.locator("#status")).to_contain_text("Removed No. 2, Shop. Later receipts moved up.")
    expect(label(page, "Remove No. 2, Shop")).to_be_focused()
    page.locator("#status").get_by_role("button", name="Undo").click()
    expect(rows(page)).to_have_count(3)
    expect(label(page, "Amount, No. 2")).to_have_value("20.00")
    expect(rows(page).nth(2).locator(".no")).to_have_text("03")
    expect(page.locator("#status")).to_have_text("Restored No. 2, Shop.")
    expect(label(page, "Remove No. 2, Shop")).to_be_focused()


def test_removing_the_last_row_names_no_moved_receipts(page, model):
    add(page, files(2), 2)
    label(page, "Remove No. 2, Shop").click()
    expect(page.locator("#status")).to_contain_text("Removed No. 2, Shop.")
    expect(page.locator("#status")).not_to_contain_text("moved up")
    expect(label(page, "Remove No. 1, Shop")).to_be_focused()
    label(page, "Remove No. 1, Shop").click()
    expect(page.locator("#fileInput")).to_be_focused()
    expect(page.locator("#emptyState")).to_be_visible()


def test_sixty_files_leave_six_out(page):
    hold(page, "**/api/extract")
    page.set_input_files("#fileInput", files(60))
    expect(page.locator("#queue li")).to_have_count(54)
    expect(page.locator("#status")).to_contain_text("The claim template holds 54 receipts; 6 files left out.")
    expect(page.locator("#status")).to_have_class(ERROR)


def test_capacity_counts_the_rows_already_in_the_table(page, model):
    add(page, files(3), 3)
    hold(page, "**/api/extract")
    page.set_input_files("#fileInput", files(52, prefix="more"))
    expect(page.locator("#queue li")).to_have_count(51)
    expect(page.locator("#status")).to_contain_text("The claim template holds 54 receipts; 1 file left out.")


# The reading queue

def test_two_files_are_read_at_a_time(page, model):
    add(page, files(1, prefix="first"), 1)
    hold(page, "**/api/extract")
    page.set_input_files("#fileInput", files(3))
    entries = page.locator("#queue li")
    expect(entries).to_have_count(3)
    expect(entries.filter(has_text="reading…")).to_have_count(2)
    expect(entries.filter(has_text="waiting")).to_have_count(1)
    expect(page.locator("#status")).to_contain_text(
        "Reading 3 receipts… about 8 seconds each, 2 at a time. Each one joins the table once read.")
    expect(page.locator("#status progress")).to_have_count(1)
    expect(page.locator("#downloadLabel")).to_have_text("Reading receipts…")
    expect(page.locator("#fileInput")).to_be_enabled()


def test_a_failed_read_offers_retry_and_remove(page, model):
    add(page, files(1, prefix="good"), 1)

    def refuse(route):
        if b'filename="bad.png"' in (route.request.post_data_buffer or b""):
            route.fulfill(status=422, content_type="application/json",
                          body=json.dumps({"detail": "Gemini answered 400: bad key."}))
        else:
            route.continue_()

    page.route("**/api/extract", refuse)
    page.set_input_files("#fileInput", [{"name": "bad.png", "mimeType": "image/png", "buffer": b"bad"}])
    entry = page.locator("#queue li")
    expect(entry).to_contain_text("couldn't read")
    expect(entry).to_have_attribute("title", "Gemini answered 400: bad key.")
    expect(page.locator("#status")).to_have_text("1 receipt couldn't be read: Gemini answered 400: bad key.")
    expect(page.locator("#status")).to_have_class(ERROR)
    expect(page.locator("#downloadLabel")).to_have_text("1 unread: retry or remove")
    page.unroute("**/api/extract")
    label(page, "Retry bad.png").click()
    expect(rows(page)).to_have_count(2)
    expect(page.locator("#queue")).to_be_hidden()


def test_a_failed_read_can_leave_the_queue(page):
    page.route("**/api/extract", lambda route: route.fulfill(status=500, body="oops"))
    page.set_input_files("#fileInput", [{"name": "bad.png", "mimeType": "image/png", "buffer": b"bad"}])
    entry = page.locator("#queue li")
    expect(entry).to_have_attribute("title", "The server could not read this receipt.")
    label(page, "Remove bad.png").click()
    expect(page.locator("#queue")).to_be_hidden()


def test_a_read_receipt_waits_for_the_template_lists(page, model):
    held = hold(page, "**/api/lists")
    page.reload()
    with page.expect_response("**/api/extract"):
        page.set_input_files("#fileInput", files(1))
    page.evaluate("() => fetch('/api/health').then(r => r.json())")
    expect(rows(page)).to_have_count(0)
    assert model["calls"] == 1
    held[0].continue_()
    expect(rows(page)).to_have_count(1)
    expect(label(page, "Category, No. 1")).to_have_value("Meal")
