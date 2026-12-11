"""RCP-5 part C: the Download button in the page, driven in headless Chrome.

The model is stubbed and the rates come from the committed Bank Indonesia cache. The receipts are
real (synthetic) PNGs, because the server embeds them in the claim file.
"""
import io

import openpyxl
import pytest
from PIL import Image
from playwright.sync_api import expect

import main
from test_rate_slip import reply
from test_review_table import add

DOWNLOADED = "Downloaded Alex-Tan-2026-10-2receipts.xlsx. The claim stays here if you need to change something and download again."


@pytest.fixture(autouse=True)
def outputs(monkeypatch, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(main, "OUTPUTS_DIR", out)


def png(color):
    buffer = io.BytesIO()
    Image.new("RGB", (120, 160), color).save(buffer, "PNG")
    return [{"name": f"{color}.png", "mimeType": "image/png", "buffer": buffer.getvalue()}]


def two_receipt_claim(page, model):
    """MYR 55.00 and IDR 44,000, both dated 2026-10-05, both checked. Office ID, so IDR is reimbursed."""
    model["reply"] = reply(amount=55, currency="MYR")
    add(page, png("red"), 1)
    model["reply"] = reply(amount=44000, currency="IDR")
    add(page, png("blue"), 2)
    page.click("#acceptAllBtn")
    expect(page.locator("#downloadBtn")).to_be_enabled()


def count_claim_requests(page):
    sent = []
    page.on("request", lambda request: sent.append(request.url) if "/api/claim" in request.url else None)
    return sent


def test_download_without_name_sends_nothing(page, model):
    two_receipt_claim(page, model)
    sent = count_claim_requests(page)
    page.click("#downloadBtn")
    expect(page.locator("#status")).to_have_text("Add your name in the header before downloading.")
    expect(page.locator("#status")).to_have_class("error")
    expect(page.locator("#employee_name")).to_have_attribute("aria-invalid", "true")
    expect(page.locator("#employee_name")).to_be_focused()
    assert sent == []
    page.keyboard.type("A")
    expect(page.locator("#employee_name")).not_to_have_attribute("aria-invalid", "true")


def test_download_saves_named_file(page, model):
    two_receipt_claim(page, model)
    page.fill("#employee_name", "Alex Tan")
    with page.expect_download() as info:
        page.click("#downloadBtn")
    assert info.value.suggested_filename == "Alex-Tan-2026-10-2receipts.xlsx"
    expect(page.locator("#status")).to_have_text(DOWNLOADED)
    expect(page.locator("#status")).not_to_have_class("error")
    expect(page.locator("#downloadBtn")).to_be_enabled()
    expect(page.locator("#downloadBtn")).not_to_have_attribute("aria-busy", "true")
    expect(page.locator("#downloadBtn")).to_have_text("Download · 2 receipts")
    expect(page.locator("#rows tr.receipt")).to_have_count(2)


def test_downloaded_totals_match_slip(page, model, tmp_path):
    two_receipt_claim(page, model)
    page.fill("#employee_name", "Alex Tan")
    with page.expect_download() as info:
        page.click("#downloadBtn")
    saved = tmp_path / "saved.xlsx"
    info.value.save_as(saved)
    wb = openpyxl.load_workbook(saved)
    plain, glints = wb["Expenses"], wb["Expenses_for_Glints"]
    assert (plain["D3"].value, plain["D4"].value) == ("IDR", "October")
    assert plain["G66"].value == "=SUM(G2:G65)"
    assert glints["H66"].value == "=SUM(H12:H65)"
    rates = {plain[f"H{r}"].value: plain[f"I{r}"].value for r in range(2, 10) if plain[f"H{r}"].value}
    sgd = sum(plain[f"F{r}"].value / rates[plain[f"E{r}"].value] for r in (12, 13))
    assert round(sgd, 2) == 20.40
    assert round(sgd * rates["IDR"], 2) == 290865.30
    expect(page.locator("#slip")).to_contain_text("20.40")


def test_download_error_shows_detail(page, model):
    two_receipt_claim(page, model)
    page.fill("#employee_name", "Alex Tan")
    page.route("**/api/claims", lambda route: route.fulfill(
        status=422, content_type="application/json", body='{"detail": "date must be YYYY-MM-DD"}'))
    page.click("#downloadBtn")
    expect(page.locator("#status")).to_have_text("Couldn't build the claim file: date must be YYYY-MM-DD")
    expect(page.locator("#status")).to_have_class("error")
    expect(page.locator("#downloadBtn")).to_be_enabled()
    expect(page.locator("#downloadBtn")).not_to_have_attribute("aria-busy", "true")
    expect(page.locator("#downloadBtn")).to_have_text("Download · 2 receipts")


def test_download_busy_state_while_the_server_works(page, model):
    two_receipt_claim(page, model)
    page.fill("#employee_name", "Alex Tan")
    held = []
    page.route("**/api/claims", held.append)
    page.click("#downloadBtn")
    expect(page.locator("#downloadBtn")).to_have_attribute("aria-busy", "true")
    expect(page.locator("#downloadBtn")).to_be_disabled()
    expect(page.locator("#downloadBtn")).to_have_text("Building claim…")
    expect(page.locator("#status")).to_have_text("Building the claim file for 2 receipts…")
    expect(page.locator("#status progress")).to_have_attribute("aria-label", "Building claim file")
    page.fill("#employee_name", "Alex Tan Two")
    expect(page.locator("#downloadBtn")).to_have_text("Building claim…")


def test_download_network_failure_shows_a_message(page, model):
    two_receipt_claim(page, model)
    page.fill("#employee_name", "Alex Tan")
    page.route("**/api/claims", lambda route: route.abort())
    page.click("#downloadBtn")
    expect(page.locator("#status")).to_have_text(
        "Couldn't build the claim file: the app server did not answer")
    expect(page.locator("#downloadBtn")).to_be_enabled()


def test_non_ascii_name_is_decoded_from_content_disposition(page, model):
    two_receipt_claim(page, model)
    page.fill("#employee_name", "Zoë Tan")
    with page.expect_download() as info:
        page.click("#downloadBtn")
    assert info.value.suggested_filename == "Zoë-Tan-2026-10-2receipts.xlsx"
    expect(page.locator("#status")).to_contain_text("Downloaded Zoë-Tan-2026-10-2receipts.xlsx.")


def test_unreadable_response_body_is_not_reported_as_a_dead_server(page, model):
    two_receipt_claim(page, model)
    page.fill("#employee_name", "Alex Tan")
    page.evaluate("() => { Response.prototype.blob = () => Promise.reject(new Error('cut off')); }")
    page.click("#downloadBtn")
    expect(page.locator("#status")).to_have_text("Couldn't save the claim file: the download was cut off")
    expect(page.locator("#status")).to_have_class("error")
    expect(page.locator("#downloadBtn")).to_be_enabled()


def test_focus_returns_to_download_after_success(page, model):
    two_receipt_claim(page, model)
    page.fill("#employee_name", "Alex Tan")
    with page.expect_download():
        page.click("#downloadBtn")
    expect(page.locator("#status")).to_have_text(DOWNLOADED)
    expect(page.locator("#downloadBtn")).to_be_focused()
    expect(page.locator("#downloadBtn")).to_have_text("Download · 2 receipts")


def test_focus_is_on_download_after_a_server_error(page, model):
    two_receipt_claim(page, model)
    page.fill("#employee_name", "Alex Tan")
    page.route("**/api/claims", lambda route: route.fulfill(
        status=500, content_type="application/json", body='{"detail": "Could not build the claim file: x"}'))
    page.click("#downloadBtn")
    expect(page.locator("#status")).to_have_class("error")
    expect(page.locator("#downloadBtn")).to_be_focused()
