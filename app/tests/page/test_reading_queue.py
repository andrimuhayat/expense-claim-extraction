"""Part B of RCP-3: receipts are read two at a time and join the review table."""
import hashlib
import re
from pathlib import Path

import pytest
from playwright.sync_api import expect

SAMPLES = Path(__file__).resolve().parents[3] / "samples"
FIRST_THREE = [SAMPLES / name for name in ("receipt-01-cafe-myr.png", "receipt-02-taxi-idr.png",
                                           "receipt-03-software-usd.png")]
LISTS_ERROR = "Couldn't load the template lists. Is the app server still running?"
DROP_TEXT = ("Drop the month's photos or PDFs here, or choose them all at once. "
             "Each one is read in about 8 seconds and joins the table below.")
EMPTY_TEXT = ("Add every receipt for the claim at once. Each one lands in a table with its date, country, category "
              "and amount. Rows that need you sit at the top; the rest take one click to accept.")


def field(page, column, no):
    return page.get_by_label(f"{column}, No. {no}", exact=True)


def msg(page):
    return page.locator("#status .msg")


def test_three_sample_images_join_as_rows_01_to_03_with_the_model_values(claim_page, model):
    expect(claim_page.locator("#empty h2")).to_have_text("Nothing on the claim yet")
    expect(claim_page.locator("#empty p")).to_have_text(EMPTY_TEXT)
    expect(claim_page.locator("#sheet")).to_be_hidden()
    claim_page.set_input_files("#fileInput", FIRST_THREE)
    expect(claim_page.locator("tr.receipt td.no")).to_have_text(["02", "03", "01"])   # RCP-4: 02 and 03 are near matches of 01
    for no in (1, 2, 3):
        expect(field(claim_page, "Date", no)).to_have_value("2026-10-05")
        expect(field(claim_page, "Country of booking", no)).to_have_value("Malaysia")
        expect(field(claim_page, "Category", no)).to_have_value("Meal")
        expect(field(claim_page, "Currency", no)).to_have_value("MYR")
        expect(field(claim_page, "Amount", no)).to_have_value("12.50")
    expect(claim_page.locator("#empty")).to_be_hidden()
    expect(claim_page.locator("#sheetTitle")).to_have_text("Receipts")
    expect(claim_page.locator("#queue")).to_be_hidden()


def test_two_files_are_read_at_a_time_and_the_status_counts_them(claim_page, model, hold):
    held = hold(re.compile(r"/api/extract$"))
    claim_page.set_input_files("#fileInput", FIRST_THREE)
    expect(claim_page.locator("#queue li .name")).to_have_text([path.name for path in FIRST_THREE])
    expect(claim_page.locator("#queue li .state")).to_have_text(["reading…", "reading…", "waiting"])
    expect(claim_page.locator("#status .msg")).to_have_text(
        "Reading 3 receipts… about 8 seconds each, 2 at a time. Each one joins the table once read.")
    expect(claim_page.locator("#status progress")).to_have_count(1)
    held.release()
    expect(claim_page.locator("tr.receipt")).to_have_count(3)
    expect(claim_page.locator("#queue")).to_be_hidden()
    expect(claim_page.locator("#status progress")).to_have_count(0)


def test_model_values_as_given_are_mapped_to_the_row(claim_page, model, add_samples):
    model.reply = {"vendor": "Kedai Contoh", "date": "3 Oct 2026", "amount": "1,250.00", "currency": " myr ",
                   "category": "Meal", "country_of_booking": None, "remarks": None}
    add_samples(1)
    expect(field(claim_page, "Date", 1)).to_have_value("")
    expect(field(claim_page, "Amount", 1)).to_have_value("1250.00")
    expect(field(claim_page, "Currency", 1)).to_have_value("MYR")
    expect(field(claim_page, "Country of booking", 1)).to_have_value("")
    expect(field(claim_page, "Category", 1)).to_have_value("Meal")
    model.reply = dict(model.reply, currency="RM", amount=None, date="2026-10-05")
    add_samples(1)
    expect(field(claim_page, "Currency", 2)).to_have_value("MYR")
    expect(field(claim_page, "Amount", 2)).to_have_value("")
    expect(claim_page.locator("tr.receipt td.sgd").nth(1)).to_have_text("–")
    expect(claim_page.locator("#rows")).not_to_contain_text("NaN")


def test_row_controls_are_named_by_column_and_number(claim_page, add_samples):
    add_samples(2)
    expect(claim_page.locator("#sheet thead th")).to_have_text(
        ["No.", "Photo", "Date", "Country", "Category", "Currency", "Amount", "In SGD", "Checked"])
    photo = claim_page.get_by_role("button", name="Photo and remarks, No. 2, Shop", exact=True)
    expect(photo).to_have_attribute("title", "Photo, description and remarks")
    expect(photo).to_have_attribute("aria-expanded", "false")
    expect(photo.locator("img")).to_have_attribute("alt", "Receipt photo: Shop")
    for column in ("Date", "Country of booking", "Category", "Currency", "Amount"):
        expect(field(claim_page, column, 2)).to_have_count(1)
    countries = field(claim_page, "Country of booking", 2).locator("option")
    expect(countries).to_have_count(16)
    expect(countries.first).to_have_text("Not set")
    expect(countries.first).to_have_attribute("value", "")
    categories = field(claim_page, "Category", 2).locator("option")
    expect(categories).to_have_count(30)
    expect(categories.first).to_have_text("Pick a category")
    expect(categories.first).to_have_attribute("value", "")
    expect(field(claim_page, "Date", 2)).to_have_attribute("type", "date")
    expect(field(claim_page, "Currency", 2)).to_have_attribute("maxlength", "3")
    expect(field(claim_page, "Amount", 2)).to_have_attribute("inputmode", "decimal")


def test_a_read_receipt_waits_for_the_template_lists(page, model, hold):
    held = hold(re.compile(r"/api/lists$"))
    page.goto("/")
    page.set_input_files("#fileInput", FIRST_THREE[0])
    entry = page.locator('#queue li[data-state="read"]')
    expect(entry).to_be_visible()
    expect(entry.locator(".state")).to_have_text("reading…")
    expect(page.locator("tr.receipt")).to_have_count(0)
    held.release()
    expect(page.locator("tr.receipt")).to_have_count(1)
    expect(page.locator("#queue")).to_be_hidden()


def test_each_receipt_keeps_the_sha256_of_its_bytes(claim_page, add_samples):
    add_samples(1)
    assert claim_page.evaluate("() => receipts.map(r => r.sha256)") == [
        hashlib.sha256(FIRST_THREE[0].read_bytes()).hexdigest()]


def test_the_drop_zone_takes_dropped_files_while_others_are_read(claim_page, model, hold):
    held = hold(re.compile(r"/api/extract$"))
    claim_page.set_input_files("#fileInput", FIRST_THREE[:2])
    data_transfer = claim_page.evaluate_handle("""() => {
        const dt = new DataTransfer();
        const png = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
        dt.items.add(new File([png], 'dropped.png', { type: 'image/png' }));
        return dt;
    }""")
    claim_page.dispatch_event("#drop", "drop", {"dataTransfer": data_transfer})
    expect(claim_page.locator("#queue li")).to_have_count(3)
    expect(claim_page.locator("#queue li").nth(2)).to_have_attribute("data-state", "waiting")
    expect(claim_page.locator("#queue li .name").nth(2)).to_have_text("dropped.png")
    expect(claim_page.locator("#fileInput")).to_have_attribute("multiple", "")
    expect(claim_page.locator("#fileInput")).to_have_attribute("accept", "image/*,.pdf")
    expect(claim_page.locator("#drop strong")).to_have_text("Add receipts")
    expect(claim_page.locator("#drop")).to_contain_text(DROP_TEXT)
    expect(claim_page.locator("#drop")).to_contain_text("Choose files")
    held.release()
    expect(claim_page.locator("tr.receipt")).to_have_count(3)


def test_a_failed_read_offers_retry_and_remove(claim_page, model):
    model.error = "Synthetic read failure"
    claim_page.set_input_files("#fileInput", FIRST_THREE[:2])
    entries = claim_page.locator("#queue li")
    expect(entries.locator(".state")).to_have_text(["couldn't read", "couldn't read"])
    for i in (0, 1):
        expect(entries.nth(i)).to_have_attribute("title", "Synthetic read failure")
    expect(msg(claim_page)).to_have_text("2 receipts couldn't be read: Synthetic read failure")
    expect(claim_page.locator("#status")).to_have_class("error")
    expect(claim_page.locator("#downloadLabel")).to_have_text("2 unread: retry or remove")
    expect(claim_page.locator("#downloadBtn")).to_be_disabled()
    model.error = None
    claim_page.get_by_role("button", name="Retry receipt-01-cafe-myr.png", exact=True).click()
    expect(claim_page.locator("tr.receipt")).to_have_count(1)
    expect(msg(claim_page)).to_have_text("1 receipt couldn't be read: Synthetic read failure")
    claim_page.get_by_role("button", name="Remove receipt-02-taxi-idr.png", exact=True).click()
    expect(claim_page.locator("#queue")).to_be_hidden()
    expect(msg(claim_page)).to_have_text("All 1 receipt read. Check them against their photos, then accept 1 unflagged.")


@pytest.mark.parametrize("answer, text", [
    (lambda route: route.fulfill(status=500, content_type="text/plain", body="Internal Server Error"),
     "The server could not read this receipt."),
    (lambda route: route.abort(), "The app did not answer."),
], ids=["no-detail", "no-answer"])
def test_an_error_without_detail_or_answer_names_the_cause(claim_page, model, answer, text):
    claim_page.route(re.compile(r"/api/extract$"), answer)
    claim_page.set_input_files("#fileInput", FIRST_THREE[0])
    expect(claim_page.locator("#queue li")).to_have_attribute("title", text)
    expect(msg(claim_page)).to_have_text(f"1 receipt couldn't be read: {text}")


def test_sixty_files_queue_54_and_report_6_left_out(claim_page, model, hold):
    hold(re.compile(r"/api/extract$"))
    payloads = [{"name": f"receipt-{i:02d}.png", "mimeType": "image/png", "buffer": b"\x89PNG\r\n\x1a\n"}
                for i in range(1, 62)]
    claim_page.set_input_files("#fileInput", payloads[:60])
    expect(claim_page.locator("#queue li")).to_have_count(54)
    expect(msg(claim_page)).to_have_text("The claim template holds 54 receipts; 6 files left out.")
    expect(claim_page.locator("#status")).to_have_class("error")
    claim_page.set_input_files("#fileInput", payloads[60:])
    expect(claim_page.locator("#queue li")).to_have_count(54)
    expect(msg(claim_page)).to_have_text("The claim template holds 54 receipts; 1 file left out.")


def test_a_receipt_read_after_the_lists_failed_does_not_join(page, model):
    page.route(re.compile(r"/api/countries$"), lambda route: route.fulfill(status=500, body=""))
    page.goto("/")
    expect(page.locator("body")).to_have_attribute("data-lists", "failed")
    page.set_input_files("#fileInput", FIRST_THREE[0])
    entry = page.locator("#queue li")
    expect(entry.locator(".state")).to_have_text("couldn't read")
    expect(entry).to_have_attribute("title", LISTS_ERROR)
    expect(page.locator("tr.receipt")).to_have_count(0)
