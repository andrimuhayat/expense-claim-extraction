"""RCP-6, tokens and type: the page's colour tokens, ground, band colour, fonts and browser surfaces."""
import re
from pathlib import Path

from playwright.sync_api import expect

TOKENS = {"--brand": "#0E1737", "--ink": "#0E1737", "--ink-hover": "#1B2550", "--accent": "#FF6436", "--surface": "#FFFFFF",
          "--canvas": "#F4F5F8", "--subtle": "#EEF0F5", "--line": "#E2E5EC", "--line-strong": "#8B92A8", "--muted": "#5A6178",
          "--on-brand": "#FFFFFF", "--on-brand-muted": "#AEB4C8", "--danger": "#B42318", "--danger-on-brand": "#FCA5A5",
          "--warning": "#B54708", "--success": "#6CE9A6"}
GEIST = 'Geist, system-ui, -apple-system, "Segoe UI", sans-serif'
GARAMOND = '"EB Garamond", Georgia, "Times New Roman", serif'
FONTS_CSS = "https://fonts.googleapis.com/css2?family=EB+Garamond:wght@500&family=Geist:wght@400;500;600&display=swap"
SAMPLE = sorted((Path(__file__).resolve().parents[3] / "samples").glob("receipt-0*.png"))[0]


def test_root_holds_the_16_colour_tokens_of_the_ticket(claim_page):
    tokens = claim_page.evaluate("""names => {
        const style = getComputedStyle(document.documentElement);
        return Object.fromEntries(names.map((n) => [n, style.getPropertyValue(n).trim()]));
    }""", list(TOKENS))
    assert tokens == TOKENS
    expect(claim_page.locator("html")).to_have_css("color-scheme", "light")


def test_the_ground_is_cool_grey_and_the_header_band_navy(claim_page):
    expect(claim_page.locator("body")).to_have_css("background-color", "rgb(244, 245, 248)")
    expect(claim_page.locator("body")).to_have_css("color", "rgb(14, 23, 55)")
    expect(claim_page.locator("header")).to_have_css("background-color", "rgb(14, 23, 55)")
    expect(claim_page.locator("header")).to_have_css("color", "rgb(255, 255, 255)")


def test_the_only_request_off_the_local_server_is_the_google_fonts_stylesheet(page, model, app_url):
    requested, failed = [], []
    page.on("request", lambda request: requested.append(request.url))
    page.on("requestfailed", lambda request: failed.append(request.url))
    page.goto("/")
    expect(page.locator("body")).to_have_attribute("data-lists", "ready")
    page.set_input_files("#fileInput", SAMPLE)
    expect(page.locator("tr.receipt")).to_have_count(1)
    outside = [url for url in requested if not url.startswith((app_url, "blob:", "data:"))]
    assert outside == [FONTS_CSS]
    assert FONTS_CSS in failed
    expect(page.locator('link[rel="stylesheet"]')).to_have_count(1)
    expect(page.locator('link[rel="stylesheet"]')).to_have_attribute("href", FONTS_CSS)
    expect(page.locator('link[rel="preconnect"]')).to_have_count(0)


def test_the_interface_is_set_in_geist_and_the_form_title_in_eb_garamond(claim_page, add_samples):
    body, h1 = claim_page.locator("body"), claim_page.locator("h1")
    expect(body).to_have_css("font-family", GEIST)
    expect(body).to_have_css("font-size", "15px")
    expect(body).to_have_css("line-height", "22.5px")
    expect(h1).to_have_css("font-family", GARAMOND)
    expect(h1).to_have_css("font-size", "22px")
    expect(h1).to_have_css("font-weight", "500")
    add_samples(1)
    claim_page.locator("button.photo").click()
    remarks = claim_page.locator("tr.detail textarea")
    expect(remarks).to_be_visible()
    for control in (claim_page.locator("#employee_name"), claim_page.locator("#downloadBtn"), remarks):
        expect(control).to_have_css("font-family", GEIST)


def test_browser_surfaces_follow_the_ink(claim_page):
    html = claim_page.locator("html")
    expect(html).to_have_css("accent-color", "rgb(14, 23, 55)")
    expect(html).to_have_css("caret-color", "rgb(14, 23, 55)")
    expect(html).to_have_css("scrollbar-width", "thin")
    expect(html).to_have_css("scrollbar-color", re.compile(r"^rgb\(139, 146, 168\)"))
    selection = claim_page.evaluate("""() => Object.fromEntries([...document.querySelector('style').sheet.cssRules]
        .filter((rule) => rule.selectorText === '::selection' || rule.selectorText === '#slip ::selection')
        .map((rule) => [rule.selectorText, rule.style.backgroundColor]))""")
    assert selection == {"::selection": "rgba(14, 23, 55, 0.14)", "#slip ::selection": "rgba(255, 255, 255, 0.24)"}
