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
    expect(rows.locator("td.no")).to_have_text(["01", "02", "03"])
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
    expect(p.locator("#status")).to_contain_text("All 3 receipts read.")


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
