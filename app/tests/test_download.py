"""RCP-5 part C: the page's Download sends the whole claim and saves the Excel file."""
import shutil
import subprocess
from datetime import date

import pytest
from openpyxl import load_workbook
from PIL import Image
from playwright.sync_api import expect

import bi_rates
import main
from page_harness import SHOP, browser, claim_page  # noqa: F401

MYR55 = {**SHOP, "amount": 55, "receipt_id": "rid-1"}
IDR44K = {**SHOP, "vendor": "Taxi Co", "currency": "IDR", "amount": 44000, "category": "Taxi", "receipt_id": "rid-2"}
SAVED = "Downloaded Alex-Tan-2026-10-2receipts.xlsx. The claim stays here if you need to change something and download again."


@pytest.fixture
def stored_claim(tmp_path, monkeypatch):
    """Two stored receipt images, committed October rates and claim files kept in a temporary folder."""
    monkeypatch.setattr(bi_rates, "today", lambda: date(2026, 12, 11))
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(main, "OUTPUTS_DIR", out)
    for rid in ("rid-1", "rid-2"):
        Image.new("RGB", (40, 40), "white").save(tmp_path / f"{rid}.png")
    return out


def two_checked(claim_page, **options):
    bodies = [MYR55, IDR44K]
    cp = claim_page(extract=lambda i: (200, bodies[i]), **options)
    cp.add_receipts(2)
    cp.page.click("#acceptAllBtn")
    return cp


def test_empty_name_stops_with_message_and_no_request(claim_page, stored_claim):
    cp = two_checked(claim_page)
    p = cp.page
    p.click("#downloadBtn")
    expect(p.locator("#status")).to_have_text("Add your name in the header before downloading.")
    expect(p.locator("#status")).to_have_class("error")
    expect(p.locator("#employee_name")).to_have_attribute("aria-invalid", "true")
    assert p.evaluate("document.activeElement.id") == "employee_name"
    assert cp.claims_calls == []
    p.type("#employee_name", "A")
    expect(p.locator("#employee_name")).not_to_have_attribute("aria-invalid", "true")


def test_download_saves_the_named_file(claim_page, stored_claim):
    cp = two_checked(claim_page)
    p = cp.page
    p.fill("#employee_name", "Alex Tan")
    with p.expect_download() as d:
        p.click("#downloadBtn")
    assert d.value.suggested_filename == "Alex-Tan-2026-10-2receipts.xlsx"
    expect(p.locator("#status")).to_have_text(SAVED)
    expect(p.locator("#status")).not_to_have_class("error")
    expect(p.locator("#sheet tr.receipt")).to_have_count(2)
    req = cp.claims_calls[0]
    assert (req["employee_name"], req["office"], req["claim_month"], req["target_currency"],
            req["payout_currency"]) == ("Alex Tan", "ID", "2026-10", "SGD", "IDR")
    assert [(i["receipt_id"], i["receipt_date"], i["actual_currency"], i["amount_actual"]) for i in req["items"]] == [
        ("rid-1", "2026-10-05", "MYR", 55), ("rid-2", "2026-10-05", "IDR", 44000)]


def test_request_maps_header_fields(claim_page, stored_claim):
    cp = two_checked(claim_page, claims=(500, {"detail": "stub"}))
    p = cp.page
    p.fill("#employee_name", "  Alex Tan ")
    p.fill("#client", "  Client A ")
    p.fill("#project_code", "PRJ-0001")
    p.click("#claimPanel summary")
    p.fill("#validated_by", "")
    p.select_option("#chargeable", "Yes to other entity")
    p.fill("#chargeable_other_entity", " Acme Sub ")
    p.evaluate("claim.rows[1].remarks = '   '")
    p.click("#downloadBtn")
    expect(p.locator("#status")).to_contain_text("Couldn't build the claim file")
    req = cp.claims_calls[0]
    assert req["employee_name"] == "Alex Tan"
    assert (req["validated_by"], req["business_director"], req["director"]) == ("", None, None)
    first, second = req["items"]
    assert (first["client"], first["project"], first["project_code"]) == ("Client A", None, "PRJ-0001")
    assert all((i["chargeable"], i["chargeable_other_entity"]) == ("Yes to other entity", "Acme Sub")
               for i in req["items"])
    assert (first["description"], first["category"], first["remarks"]) == ("Meals", "Meal", "Lunch at Shop")
    assert (first["country_of_booking"], second["remarks"]) == ("Malaysia", None)
    p.select_option("#chargeable", "Yes to client")
    p.click("#downloadBtn")
    expect(p.locator("#downloadBtn")).to_be_enabled()
    assert cp.claims_calls[1]["items"][0]["chargeable_other_entity"] is None


def test_rm_is_sent_as_myr(claim_page, stored_claim):
    cp = claim_page(extract=lambda i: (200, {**MYR55, "currency": "RM"}), claims=(500, {"detail": "stub"}))
    cp.add_receipts(1)
    p = cp.page
    p.click("#acceptAllBtn")
    p.fill("#employee_name", "Alex Tan")
    p.click("#downloadBtn")
    expect(p.locator("#status")).to_contain_text("Couldn't build the claim file")
    assert cp.claims_calls[0]["items"][0]["actual_currency"] == "MYR"


def test_no_claim_month_stops(claim_page, stored_claim):
    cp = two_checked(claim_page)
    p = cp.page
    p.fill("#employee_name", "Alex Tan")
    p.evaluate("async () => { claim.rows.forEach((r) => { r.date = ''; }); await downloadClaim(); }")
    expect(p.locator("#status")).to_have_text("Add the receipt dates first: the claim month comes from them.")
    expect(p.locator("#status")).to_have_class("error")
    assert cp.claims_calls == []


def test_file_name_from_header(claim_page):
    p = claim_page().page
    assert p.evaluate("fileNameFrom(\"attachment; filename*=utf-8''Zo%C3%AB-Lim-2026-10-1receipts.xlsx\")") == \
        "Zoë-Lim-2026-10-1receipts.xlsx"
    assert p.evaluate("fileNameFrom('attachment; filename=\"a.xlsx\"')") == "a.xlsx"
    assert p.evaluate("fileNameFrom(null)") == "claim.xlsx"


def test_non_ascii_name_saves_under_the_decoded_name(claim_page, stored_claim):
    cp = two_checked(claim_page)
    p = cp.page
    p.fill("#employee_name", "Zoë Lim")
    with p.expect_download() as d:
        p.click("#downloadBtn")
    assert d.value.suggested_filename == "Zoë-Lim-2026-10-2receipts.xlsx"


def test_busy_survives_renders_and_blocks_a_second_click(claim_page, stored_claim):
    cp = two_checked(claim_page, hold_claims=True)
    p = cp.page
    p.fill("#employee_name", "Alex Tan")
    p.click("#downloadBtn")
    expect(p.locator("#downloadBtn")).to_have_attribute("aria-busy", "true")
    expect(p.locator("#downloadLabel")).to_have_text("Building claim…")
    expect(p.locator("#downloadBtn")).to_be_disabled()
    expect(p.locator("#status")).to_contain_text("Building the claim file for 2 receipt(s)…")
    expect(p.locator("#status progress")).to_have_count(1)
    p.type("#employee_name", "x")
    expect(p.locator("#downloadLabel")).to_have_text("Building claim…")
    expect(p.locator("#downloadBtn")).to_be_disabled()
    p.evaluate("document.getElementById('downloadBtn').click()")
    p.evaluate("0")
    assert len(cp.claims_calls) == 1
    with p.expect_download():
        cp.release_claims()
    expect(p.locator("#downloadBtn")).not_to_have_attribute("aria-busy", "true")
    expect(p.locator("#downloadLabel")).to_have_text("Download · 2 receipts")
    expect(p.locator("#downloadBtn")).to_be_enabled()


def test_server_error_shows_detail_and_clears_busy(claim_page, stored_claim):
    cp = two_checked(claim_page, claims=(500, {"detail": "Could not build the claim file: boom"}))
    p = cp.page
    p.fill("#employee_name", "Alex Tan")
    p.click("#downloadBtn")
    expect(p.locator("#status")).to_have_text("Couldn't build the claim file: Could not build the claim file: boom")
    expect(p.locator("#status")).to_have_class("error")
    expect(p.locator("#downloadBtn")).not_to_have_attribute("aria-busy", "true")
    expect(p.locator("#downloadLabel")).to_have_text("Download · 2 receipts")


def test_non_string_detail_shows_status_text(claim_page, stored_claim):
    cp = two_checked(claim_page, claims=(422, {"detail": [{"msg": "x"}]}))
    p = cp.page
    p.fill("#employee_name", "Alex Tan")
    p.click("#downloadBtn")
    expect(p.locator("#status")).to_have_class("error")
    text = p.locator("#status").inner_text()
    assert text.startswith("Couldn't build the claim file: ") and "[object" not in text
    assert text != "Couldn't build the claim file: "


def test_network_failure_shows_error_and_clears_busy(claim_page, stored_claim):
    cp = two_checked(claim_page, claims="abort")
    p = cp.page
    p.fill("#employee_name", "Alex Tan")
    p.click("#downloadBtn")
    expect(p.locator("#status")).to_have_text("Couldn't build the claim file: the app server did not answer.")
    expect(p.locator("#status")).to_have_class("error")
    expect(p.locator("#downloadLabel")).to_have_text("Download · 2 receipts")
    expect(p.locator("#downloadBtn")).not_to_have_attribute("aria-busy", "true")


def test_connection_drop_while_reading_the_file_shows_error_and_clears_busy(claim_page, stored_claim):
    cp = two_checked(claim_page)
    p = cp.page
    # The headers arrive, then the body read fails as it does when the connection drops mid-download.
    p.evaluate("() => { Response.prototype.blob = () => Promise.reject(new TypeError('network error')); }")
    p.fill("#employee_name", "Alex Tan")
    p.click("#downloadBtn")
    expect(p.locator("#status")).to_have_text("Couldn't build the claim file: the app server did not answer.")
    expect(p.locator("#status")).to_have_class("error")
    expect(p.locator("#downloadLabel")).to_have_text("Download · 2 receipts")
    expect(p.locator("#downloadBtn")).not_to_have_attribute("aria-busy", "true")


def wait_held(cp, n):
    for _ in range(1000):
        if len(cp.held_extracts) >= n:
            return
        cp.page.evaluate("0")
    raise AssertionError(f"expected {n} held reads, got {len(cp.held_extracts)}")


def test_read_settling_after_download_shows_reading_status(claim_page, stored_claim):
    cp = claim_page(hold_extract=True, hold_claims=True)
    p = cp.page
    cp.choose(*[{"name": f"r{i}.png", "mimeType": "image/png", "buffer": f"receipt-{i}".encode()} for i in range(2)])
    wait_held(cp, 2)
    cp.release_extract(0, body=MYR55)
    cp.release_extract(1, body=IDR44K)
    expect(p.locator("#sheet tr.receipt")).to_have_count(2)
    p.click("#acceptAllBtn")
    p.fill("#employee_name", "Alex Tan")
    p.click("#downloadBtn")
    expect(p.locator("#downloadLabel")).to_have_text("Building claim…")
    cp.choose({"name": "r2.png", "mimeType": "image/png", "buffer": b"receipt-2"})
    wait_held(cp, 3)
    with p.expect_download():
        cp.release_claims()
    expect(p.locator("#status")).to_have_text(SAVED)
    cp.release_extract(2, body={**SHOP, "receipt_id": "rid-3"})
    expect(p.locator("#sheet tr.receipt")).to_have_count(3)
    expect(p.locator("#status")).to_contain_text("All 3 receipts read.")


def download_alex_tan(claim_page, path):
    cp = two_checked(claim_page)
    p = cp.page
    p.fill("#employee_name", "Alex Tan")
    with p.expect_download() as d:
        p.click("#downloadBtn")
    d.value.save_as(path)
    return p


def test_downloaded_totals_equal_the_slip(claim_page, stored_claim, tmp_path):
    p = download_alex_tan(claim_page, tmp_path / "dl.xlsx")
    wb = load_workbook(tmp_path / "dl.xlsx")
    e, g = wb["Expenses"], wb["Expenses_for_Glints"]
    rates = {e[f"H{r}"].value: e[f"I{r}"].value for r in range(2, 10) if e[f"H{r}"].value}
    rows = [r for r in range(12, 66) if e[f"E{r}"].value]
    assert all(e[f"G{r}"].value == f'=IF(E{r}="","",F{r}/INDEX($I$2:$I$9,MATCH(E{r},$H$2:$H$9,0)))' for r in rows)
    assert (e["G66"].value, g["H66"].value) == ("=SUM(G2:G65)", "=SUM(H12:H65)")
    # What a spreadsheet program computes from those formulas: G2:G11 hold no number.
    g66 = sum(e[f"F{r}"].value / rates[e[f"E{r}"].value] for r in rows)
    h66 = sum(e[f"F{r}"].value / rates[e[f"E{r}"].value] * rates[g["D3"].value] for r in rows)
    assert format(g66, ",.2f") == "20.40" == p.locator("#total").inner_text()
    assert p.locator("#totalCur").inner_text() == "TOTAL SGD"
    assert format(h66, ",.2f") == "290,865.30"
    assert e["G66"].number_format == g["H66"].number_format == "#,##0.00"
    assert (e["D3"].value, e["D4"].value) == ("IDR", "October")


def test_libreoffice_recalculates_the_same_totals(claim_page, stored_claim, tmp_path):
    soffice = shutil.which("soffice")
    if not soffice:
        pytest.skip("soffice not installed: LibreOffice recalculation not run; a person checks AC14 in a spreadsheet")
    download_alex_tan(claim_page, tmp_path / "dl.xlsx")
    subprocess.run([soffice, "--headless", "--convert-to", "xlsx", "--outdir", str(tmp_path / "lo"),
                    str(tmp_path / "dl.xlsx")], check=True, timeout=120)
    wb = load_workbook(tmp_path / "lo" / "dl.xlsx", data_only=True)
    assert round(wb["Expenses"]["G66"].value, 2) == 20.40
    assert round(wb["Expenses_for_Glints"]["H66"].value, 2) == 290865.30
