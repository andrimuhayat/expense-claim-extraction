"""RCP-3 part B: the receipt review table."""
import hashlib
from pathlib import Path

from playwright.sync_api import expect

from page_harness import SHOP, browser, claim_page  # noqa: F401

SAMPLES = Path(__file__).resolve().parents[2] / "samples"


def synthetic(n, start=0):
    return [{"name": f"r{i}.png", "mimeType": "image/png", "buffer": f"receipt-{i}".encode()}
            for i in range(start, start + n)]


def test_three_receipts_join_numbered_with_fields(claim_page):
    cp = claim_page()
    p = cp.page
    expect(p.get_by_role("heading", name="Nothing on the claim yet")).to_be_visible()
    expect(p.locator("#sheet")).to_be_hidden()
    cp.choose(*[str(SAMPLES / n) for n in
                ("receipt-01-cafe-myr.png", "receipt-02-taxi-idr.png", "receipt-03-software-usd.png")])
    rows = p.locator("#sheet tr.receipt")
    expect(rows).to_have_count(3)
    # RCP-4 ticket lines 46, 51 and 68: Nos. 2 and 3 are near duplicates of No. 1, so they sit first, under "Needs a look".
    expect(rows.locator("td.no")).to_have_text(["02", "03", "01"])
    for i in range(3):
        r = rows.nth(i)
        expect(r.locator("input[type=date]")).to_have_value("2026-10-05")
        expect(r.locator("select.country")).to_have_value("Malaysia")
        expect(r.locator("select.category")).to_have_value("Meal")
        expect(r.locator("input.currency")).to_have_value("MYR")
        expect(r.locator("input.amount")).to_have_value("12.50")
    expect(p.locator("#sheet h2")).to_have_text("Receipts")
    expect(p.get_by_role("heading", name="Nothing on the claim yet")).to_be_hidden()
    expect(p.locator("#queue")).to_be_hidden()
    expect(p.locator("#status")).to_have_text(
        "All 3 receipts read. 2 need a look at the top of the table. "
        "Check the rest against their photos, then accept 1 unflagged.")


def test_drop_zone_takes_many_images_and_pdfs(claim_page):
    p = claim_page().page
    picker = p.locator("#drop #fileInput")
    assert picker.get_attribute("multiple") is not None
    assert picker.get_attribute("accept") == "image/*,.pdf"
    expect(p.locator("#drop")).to_contain_text("Add receipts")
    expect(p.locator("#drop")).to_contain_text(
        "Drop the month's photos or PDFs here, or choose them all at once. "
        "Each one is read in about 8 seconds and joins the table below.")
    expect(p.locator("#drop")).to_contain_text("Choose files")


def test_two_files_read_at_a_time(claim_page):
    cp = claim_page(hold_extract=True)
    p = cp.page
    cp.choose(*synthetic(3))
    expect(p.locator("#queue li .state")).to_have_text(["reading…", "reading…", "waiting"])
    assert len(cp.held_extracts) == 2
    expect(p.locator("#status")).to_have_text(
        "Reading 3 receipts… about 8 seconds each, 2 at a time. Each one joins the table once read.")
    expect(p.locator("#status progress")).to_be_visible()
    with p.expect_request("**/api/extract"):
        cp.release_extract(0)
    expect(p.locator("#queue li .state")).to_have_text(["reading…", "reading…"])
    assert len(cp.held_extracts) == 3
    expect(p.locator("#sheet tr.receipt")).to_have_count(1)
    expect(p.locator("#fileInput")).to_be_enabled()


def test_failed_read_offers_retry_and_remove(claim_page):
    def extract(i):
        return (422, {"detail": "Gemini answered 400: bad image"}) if i in (0, 2) else (200, SHOP)

    cp = claim_page(extract=extract)
    p = cp.page
    cp.choose(*synthetic(1))
    entry = p.locator("#queue li")
    expect(entry.locator(".state")).to_have_text("couldn't read")
    expect(entry).to_have_attribute("title", "Gemini answered 400: bad image")
    expect(p.locator("#status")).to_have_text("1 receipt couldn't be read: Gemini answered 400: bad image")
    expect(p.locator("#status")).to_have_class("error")
    p.get_by_role("button", name="Retry r0.png").click()
    expect(p.locator("#sheet tr.receipt")).to_have_count(1)
    expect(p.locator("#queue")).to_be_hidden()
    cp.choose(*synthetic(1, start=1))
    expect(entry.locator(".state")).to_have_text("couldn't read")
    p.get_by_role("button", name="Remove r1.png").click()
    expect(p.locator("#queue")).to_be_hidden()
    expect(p.locator("#queue li")).to_have_count(0)


def test_error_without_detail_reads_generic_text(claim_page):
    cp = claim_page(extract=lambda i: (500, {}))
    p = cp.page
    cp.choose(*synthetic(1))
    expect(p.locator("#queue li")).to_have_attribute("title", "The server could not read this receipt.")


def test_receipt_waits_for_lists(claim_page):
    cp = claim_page(hold_lists=True)
    p = cp.page
    cp.choose(*synthetic(1))
    p.wait_for_function("() => true")
    expect(p.locator("#queue li .state")).to_have_text("reading…")
    assert cp.extract_calls == [0]
    expect(p.locator("#sheet tr.receipt")).to_have_count(0)
    cp.release_lists()
    expect(p.locator("#sheet tr.receipt")).to_have_count(1)
    expect(p.locator("#sheet tr.receipt select.category")).to_have_value("Meal")


def test_sha256_kept_per_receipt(claim_page):
    cp = claim_page()
    p = cp.page
    cp.choose({"name": "a.png", "mimeType": "image/png", "buffer": b"receipt-a"})
    expect(p.locator("#sheet tr.receipt")).to_have_count(1)
    assert p.evaluate("claim.rows[0].sha256") == hashlib.sha256(b"receipt-a").hexdigest()


def test_capacity_leaves_out_files_beyond_54(claim_page):
    cp = claim_page(hold_extract=True)
    p = cp.page
    cp.choose(*synthetic(60))
    expect(p.locator("#queue li")).to_have_count(54)
    expect(p.locator("#status")).to_have_text("The claim template holds 54 receipts; 6 files left out.")
    expect(p.locator("#status")).to_have_class("error")
    assert p.evaluate("capacityText(1)") == "The claim template holds 54 receipts; 1 file left out."
    assert p.evaluate("fitCapacity(50, 3, 4)") == {"take": 1, "leftOut": 3}


def test_three_myr_receipts_convert_at_october_rates(claim_page):
    cp = claim_page()
    p = cp.page
    cp.add_receipts(3)
    expect(p.locator("#sheet tr.receipt td.sgd")).to_have_text(["3.94", "3.94", "3.94"])
    expect(p.locator("#sheetMeta")).to_have_text(
        "3 receipts dated Oct 2026. Claim month Oct 2026, from most of the receipts: "
        "the form's Month and the Bank Indonesia rates for every amount.")
    assert sorted(cp.rate_calls) == [("MYR", 2026, 10), ("SGD", 2026, 10)]


def test_amount_edits_reconvert(claim_page):
    cp = claim_page()
    p = cp.page
    cp.add_receipts(1)
    row = p.locator("#sheet tr.receipt").first
    sgd = row.locator("td.sgd")
    amount = row.locator("input.amount")
    amount.fill("1.250,00")
    amount.press("Tab")
    expect(sgd).to_have_text("393.52")
    expect(amount).to_have_value("1250.00")
    amount.fill("12,5")
    expect(sgd).to_have_text("3.94")
    row.locator("input.currency").fill("IDR")
    amount.fill("44,000")
    amount.press("Tab")
    expect(sgd).to_have_text("3.09")
    expect(amount).to_have_value("44000")
    row.locator("input[type=date]").fill("")
    expect(sgd).to_have_text("–")
    expect(p.locator("#sheetMeta")).to_have_text("1 receipt.")


def test_emptied_amount_shows_dash(claim_page):
    cp = claim_page()
    p = cp.page
    cp.add_receipts(1)
    row = p.locator("#sheet tr.receipt").first
    row.locator("input.amount").fill("")
    expect(row.locator("td.sgd")).to_have_text("–")


def test_parse_amount_table(claim_page):
    p = claim_page().page
    cases = {"1.234,56": 1234.56, "1,234.56": 1234.56, "12,5": 12.5, "12,50": 12.5, "44,000": 44000,
             "1 250,00": 1250, "": None, "abc": None}
    assert p.evaluate("cases => Object.keys(cases).map(parseAmount)", cases) == list(cases.values())


def test_currency_input_upper_cases_and_maps_rm(claim_page):
    cp = claim_page()
    p = cp.page
    cp.add_receipts(1)
    row = p.locator("#sheet tr.receipt").first
    currency = row.locator("input.currency")
    currency.fill("XX")
    expect(row.locator("td.sgd")).to_have_text("–")
    currency.fill("rm")
    currency.press("Tab")
    expect(currency).to_have_value("MYR")
    expect(row.locator("td.sgd")).to_have_text("3.94")
    assert p.evaluate("claim.rows[0].currency") == "MYR"


def test_pending_rates_show_rate_then_amount(claim_page):
    cp = claim_page(hold_rates=True)
    p = cp.page
    cp.add_receipts(1)
    expect(p.locator("td.sgd")).to_have_text("rate…")
    cp.release_rates()
    expect(p.locator("td.sgd")).to_have_text("3.94")


def test_failed_rate_shows_no_rate(claim_page):
    cp = claim_page(rates={("SGD", 2026, 10): 14257.56})
    p = cp.page
    cp.add_receipts(1)
    expect(p.locator("td.sgd")).to_have_text("no rate")


def test_sgd_row_needs_no_rate_request(claim_page):
    cp = claim_page(extract={**SHOP, "currency": "SGD", "amount": 20})
    p = cp.page
    cp.add_receipts(1)
    expect(p.locator("td.sgd")).to_have_text("20.00")
    # RCP-4 ticket line 119: the slip's rates block shows SGD for a claim reimbursed in IDR (office ID).
    assert cp.rate_calls == [("SGD", 2026, 10)]


def test_sheet_meta_month_spans(claim_page):
    p = claim_page().page
    rows = [{"date": d} for d in ("2026-08-03", "2026-09-04", "2026-10-05")]
    assert p.evaluate("rows => sheetMetaText(rows, '')", rows) == "3 receipts dated Aug, Sep and Oct 2026."
    two = [{"date": "2025-12-30"}, {"date": "2026-01-02"}]
    assert p.evaluate("rows => sheetMetaText(rows, claimMonth(rows.map(r => r.date)))", two) == (
        "2 receipts dated Dec 2025 and Jan 2026. Claim month Jan 2026, from most of the receipts: "
        "the form's Month and the Bank Indonesia rates for every amount.")
    assert p.evaluate("claimMonth(['2026-09-01', '2026-10-01', '2026-10-02', '2026-09-03', null])") == "2026-10"
    assert p.evaluate("claimMonth(['', null])") == ""


def test_category_change_swaps_default_description_only(claim_page):
    cp = claim_page()
    p = cp.page
    cp.add_receipts(1)
    row = p.locator("#sheet tr.receipt").first
    row.locator("button.photo").click()
    desc = p.get_by_label("Claim description")
    expect(desc).to_have_value("Meals")
    row.locator("select.category").select_option("Taxi")
    expect(desc).to_have_value("Transport")
    desc.fill("Team dinner")
    row.locator("select.category").select_option("Meal")
    expect(desc).to_have_value("Team dinner")


def test_detail_row_opens_and_closes(claim_page):
    cp = claim_page()
    p = cp.page
    cp.add_receipts(2)
    photos = p.locator("#sheet tr.receipt button.photo")
    expect(photos.first).to_have_attribute("aria-expanded", "false")
    photos.first.click()
    expect(photos.first).to_have_attribute("aria-expanded", "true")
    detail = p.locator("#sheet tr.detail")
    expect(detail).to_have_count(1)
    expect(detail.locator("td")).to_have_attribute("colspan", "9")
    expect(detail.get_by_role("link", name="Open full size")).to_have_attribute("target", "_blank")
    # RCP-4 ticket lines 51 and 58: the first row shown is No. 2, a near duplicate, so its detail row also
    # holds the duplicate box with No. 1's picture after its own photo; line 68 puts it first.
    expect(detail.locator("img").first).to_have_attribute("alt", "Receipt photo: Shop")
    remarks = detail.get_by_label("Remarks")
    expect(remarks).to_have_attribute("rows", "3")
    expect(remarks).to_have_value("Lunch at Shop")
    expect(detail).to_contain_text("File: r1.png")
    photos.nth(1).click()
    expect(p.locator("#sheet tr.detail")).to_have_count(2)
    detail.first.get_by_role("button", name="Close").click()
    expect(p.locator("#sheet tr.detail")).to_have_count(1)
    expect(photos.first).to_have_attribute("aria-expanded", "false")
    assert p.evaluate("document.activeElement === document.querySelector('#sheet tr.receipt button.photo')")
    photos.first.click()
    expect(photos.first).to_have_attribute("aria-expanded", "true")
    photos.first.click()
    expect(photos.first).to_have_attribute("aria-expanded", "false")


def test_row_controls_carry_aria_labels(claim_page):
    cp = claim_page()
    p = cp.page
    cp.add_receipts(1)
    for label in ("Photo and remarks, No. 1, Shop", "Date, No. 1", "Country of booking, No. 1", "Category, No. 1",
                  "Currency, No. 1", "Amount, No. 1", "Remove No. 1, Shop", "Checked, No. 1, Shop"):
        expect(p.locator(f'#sheet [aria-label="{label}"]')).to_have_count(1)
    served = cp.served
    country = p.locator("#sheet select.country option")
    expect(country).to_have_text(["Not set", *served["/api/countries"]])
    assert country.first.get_attribute("value") == ""
    category = p.locator("#sheet select.category option")
    expect(category).to_have_text(["Pick a category", *served["/api/categories"]])
    assert category.first.get_attribute("value") == ""


def test_unrendered_pdf_previews_as_object(claim_page):
    cp = claim_page(extract={**SHOP, "rendered_from_pdf": False})
    p = cp.page
    cp.choose({"name": "scan.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-1.4 synthetic"})
    p.locator("#sheet button.photo").click()
    expect(p.locator('#sheet tr.detail object[type="application/pdf"]')).to_have_attribute("aria-label", "Receipt Shop")


def test_rendered_pdf_previews_the_stored_png(claim_page):
    cp = claim_page(extract={**SHOP, "rendered_from_pdf": True, "image_url": "/api/receipts/x/image"})
    p = cp.page
    cp.choose({"name": "scan.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-1.4 synthetic"})
    p.locator("#sheet button.photo").click()
    expect(p.locator("#sheet tr.detail img")).to_have_attribute("src", "/api/receipts/x/image")


def test_editing_marks_row_touched(claim_page):
    cp = claim_page()
    p = cp.page
    cp.add_receipts(1)
    assert p.evaluate("claim.rows[0].touched") is False
    p.locator("#sheet input[type=date]").fill("2026-10-06")
    assert p.evaluate("claim.rows[0].touched") is True


def test_accept_unflagged_checks_rows_and_enables_download(claim_page):
    cp = claim_page()
    p = cp.page
    cp.add_receipts(3)
    # RCP-4 ticket lines 51, 88 and 89: Nos. 2 and 3 are near duplicates of No. 1, so "Accept N unflagged"
    # skips them and Download stays disabled until they are accepted.
    expect(p.locator("#acceptAllBtn")).to_have_text("Accept 1 unflagged")
    expect(p.locator("#downloadBtn")).to_be_disabled()
    expect(p.locator("#downloadLabel")).to_have_text("3 to check")
    p.click("#acceptAllBtn")
    expect(p.locator("#acceptAllBtn")).to_be_hidden()
    expect(p.locator("tbody.clean .hint")).to_have_text("1 of 1 checked")
    expect(p.locator("tbody.clean tr.group")).to_be_visible()
    expect(p.locator("#sheet tr.receipt input.check:checked")).to_have_count(1)
    expect(p.locator("#downloadBtn")).to_be_disabled()
    expect(p.locator("#downloadLabel")).to_have_text("2 to check")
    expect(p.locator("#status")).to_have_text("Accepted 1 receipt. 2 still need a look at the top of the table.")
    assert p.evaluate("document.activeElement.tagName") == "H2"


def test_download_label_table(claim_page):
    p = claim_page().page
    cases = [({"rows": 0, "active": 0, "failed": 0, "open": 0}, {"disabled": True, "label": "Download claim"}),
             ({"rows": 3, "active": 2, "failed": 1, "open": 3}, {"disabled": True, "label": "Reading receipts…"}),
             ({"rows": 3, "active": 0, "failed": 2, "open": 3}, {"disabled": True, "label": "2 unread: retry or remove"}),
             ({"rows": 3, "active": 0, "failed": 0, "open": 1}, {"disabled": True, "label": "1 to check"}),
             ({"rows": 1, "active": 0, "failed": 0, "open": 0}, {"disabled": False, "label": "Download · 1 receipt"})]
    for state, expected in cases:
        assert p.evaluate("s => downloadState(s)", state) == expected


def test_download_shows_reading_while_files_are_read(claim_page):
    cp = claim_page(hold_extract=True)
    p = cp.page
    cp.choose(*synthetic(2))
    expect(p.locator("#downloadLabel")).to_have_text("Download claim")
    cp.release_extract(0)
    expect(p.locator("#sheet tr.receipt")).to_have_count(1)
    expect(p.locator("#downloadLabel")).to_have_text("Reading receipts…")
    expect(p.locator("#downloadBtn")).to_be_disabled()


def test_checkbox_disabled_until_converted(claim_page):
    cp = claim_page(hold_rates=True)
    p = cp.page
    cp.add_receipts(1)
    check = p.locator("#sheet tr.receipt input.check")
    expect(check).to_be_disabled()
    cp.release_rates()
    expect(check).to_be_enabled()
    check.check()
    assert p.evaluate("claim.rows[0].checked && claim.rows[0].touched") is True
    expect(p.locator("tbody.clean .hint")).to_have_text("1 of 1 checked")
    expect(p.locator("#downloadLabel")).to_have_text("Download · 1 receipt")


def test_editing_never_unchecks(claim_page):
    cp = claim_page()
    p = cp.page
    cp.add_receipts(1)
    check = p.locator("#sheet tr.receipt input.check")
    check.check()
    p.locator("#sheet input.amount").fill("20")
    expect(p.locator("#sheet td.sgd")).to_have_text("6.30")
    expect(check).to_be_checked()


def test_row_flags_empty_until_rcp4(claim_page):
    cp = claim_page()
    p = cp.page
    cp.add_receipts(1)
    assert p.evaluate("rowFlags(claim.rows[0])") == []
    expect(p.locator("tbody.needs tr.group")).to_be_hidden()
    expect(p.locator("tbody.needs tr.receipt")).to_have_count(0)
    expect(p.locator("tbody.clean tr.receipt")).to_have_count(1)


def test_flagged_rows_sit_under_needs_a_look(claim_page):
    cp = claim_page()
    p = cp.page
    cp.add_receipts(3)
    p.evaluate("rowFlags = (row) => (row.fileName === 'r1.png' ? ['test flag'] : []); render()")
    # RCP-4 ticket lines 41, 51, 68 and 71: Nos. 2 and 3 arrived as near duplicates of No. 1, so both went
    # under "Needs a look" and stay there until accepted.
    expect(p.locator("tbody.needs tr.receipt td.no")).to_have_text(["02", "03"])
    expect(p.locator("tbody.needs tr.group")).to_contain_text("Needs a look · 2")
    expect(p.locator("tbody.needs tr.group")).to_contain_text("Fix what is red, compare possible duplicates, then accept.")
    expect(p.locator("tbody.clean tr.group")).to_be_visible()
    expect(p.locator("tbody.clean tr.group")).to_contain_text("No issues found · 1")
    expect(p.locator("tbody.clean tr.receipt td.no")).to_have_text(["01"])
    expect(p.locator("#acceptAllBtn")).to_have_text("Accept 1 unflagged")
    p.click("#acceptAllBtn")
    expect(p.locator("#status")).to_have_text("Accepted 1 receipt. 2 still need a look at the top of the table.")
    assert p.evaluate("document.activeElement.tagName") == "H2"
    assert p.evaluate("readingStatusText({active: 0, failed: 0, total: 3, needsLook: 2, ready: 1}).text") == (
        "All 3 receipts read. 2 need a look at the top of the table. "
        "Check the rest against their photos, then accept 1 unflagged.")


def test_accept_focuses_heading_while_rows_unchecked(claim_page):
    cp = claim_page(extract=lambda i: (200, SHOP if i == 0 else {**SHOP, "currency": "USD"}))
    p = cp.page
    cp.add_receipts(2)
    # RCP-4 ticket lines 39 and 68: the USD row's rate flag blocks, so it sits first, under "Needs a look".
    expect(p.locator("#sheet td.sgd")).to_have_text(["no rate", "3.94"])
    p.click("#acceptAllBtn")
    assert p.evaluate("document.activeElement === document.querySelector('#sheet h2')")
    assert p.get_attribute("#sheet h2", "tabindex") == "-1"
    expect(p.locator("#downloadLabel")).to_have_text("1 to check")


def focused_label(p):
    return p.evaluate("document.activeElement.getAttribute('aria-label')")


def test_remove_renumbers_and_undo_restores(claim_page):
    cp = claim_page()
    p = cp.page
    cp.add_receipts(3)
    p.get_by_role("button", name="Remove No. 2, Shop").click()
    # RCP-4 ticket lines 46, 51 and 68: the near duplicates of No. 1 sit first, under "Needs a look".
    expect(p.locator("#sheet tr.receipt td.no")).to_have_text(["02", "01"])
    expect(p.locator("#status")).to_contain_text("Removed No. 2, Shop. Later receipts moved up.")
    assert p.evaluate("claim.rows.map(r => r.fileName)") == ["r0.png", "r2.png"]
    assert focused_label(p) == "Remove No. 2, Shop"
    p.locator("#status").get_by_role("button", name="Undo").click()
    expect(p.locator("#sheet tr.receipt td.no")).to_have_text(["02", "03", "01"])
    expect(p.locator("#status")).to_have_text("Restored No. 2, Shop.")
    assert p.evaluate("claim.rows.map(r => r.fileName)") == ["r0.png", "r1.png", "r2.png"]
    assert focused_label(p) == "Remove No. 2, Shop"


def test_remove_last_row_focuses_previous_then_file_input(claim_page):
    cp = claim_page()
    p = cp.page
    cp.add_receipts(2)
    p.get_by_role("button", name="Remove No. 2, Shop").click()
    expect(p.locator("#status")).to_have_text("Removed No. 2, Shop. Undo")
    assert focused_label(p) == "Remove No. 1, Shop"
    p.get_by_role("button", name="Remove No. 1, Shop").click()
    expect(p.locator("#status")).to_contain_text("Removed No. 1, Shop.")
    expect(p.get_by_role("heading", name="Nothing on the claim yet")).to_be_visible()
    assert p.evaluate("document.activeElement.id") == "fileInput"


def test_only_last_removal_undoes(claim_page):
    cp = claim_page()
    p = cp.page
    cp.add_receipts(3)
    p.get_by_role("button", name="Remove No. 3, Shop").click()
    p.get_by_role("button", name="Remove No. 1, Shop").click()
    p.locator("#status").get_by_role("button", name="Undo").click()
    assert p.evaluate("claim.rows.map(r => r.fileName)") == ["r0.png", "r1.png"]
    expect(p.locator("#status").get_by_role("button", name="Undo")).to_have_count(0)


def test_removed_name_falls_back_to_description_then_file(claim_page):
    p = claim_page().page
    assert p.evaluate("receiptName({vendor: '', description: 'Taxi home', fileName: 'a.png'})") == "Taxi home"
    assert p.evaluate("receiptName({vendor: '', description: '', fileName: 'a.png'})") == "a.png"
