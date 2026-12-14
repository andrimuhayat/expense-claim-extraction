"""RCP-6, layout: the navy band, the two-column page, the sticky band and column header, and the responsive rules."""
import pytest
from playwright.sync_api import expect

WIDE = {"width": 1440, "height": 900}
SETTLED = """() => {
    const h = document.querySelector('header').offsetHeight;
    const want = matchMedia('(min-width: 1280px)').matches && h <= 132 ? h + 'px' : '0px';
    return getComputedStyle(document.documentElement).getPropertyValue('--bar-h').trim() === want;
}"""


def bar_h(page):
    """Waits until --bar-h follows the band, then returns it in px."""
    page.wait_for_function(SETTLED)
    return int(page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--bar-h')").strip().removesuffix("px"))


def rect(page, selector):
    return page.evaluate("s => document.querySelector(s).getBoundingClientRect().toJSON()", selector)


def add_dated(page, model, add_samples, *days):
    for day in days:
        model.reply["date"] = day
        add_samples(1)


def test_the_band_is_sticky_from_1280px_while_132px_or_shorter(claim_page):
    claim_page.set_viewport_size(WIDE)
    height = bar_h(claim_page)
    assert height == claim_page.evaluate("document.querySelector('header').offsetHeight")
    assert 0 < height <= 132
    assert claim_page.evaluate("updateBarHeight()") == f"{height}px"
    expect(claim_page.locator("header")).to_have_css("position", "sticky")
    claim_page.set_viewport_size({"width": 1279, "height": 800})
    assert bar_h(claim_page) == 0
    assert claim_page.evaluate("updateBarHeight()") == "0px"
    expect(claim_page.locator("header")).to_have_css("position", "static")


def test_a_band_taller_than_132px_stops_being_sticky(claim_page, add_samples):
    claim_page.set_viewport_size(WIDE)
    add_samples(1)
    claim_page.add_style_tag(content="header { padding-bottom: 80px }")
    assert bar_h(claim_page) == 0
    assert claim_page.evaluate("document.querySelector('header').offsetHeight") > 132
    expect(claim_page.locator("header")).to_have_css("position", "static")
    expect(claim_page.locator("#sheet thead th").first).to_have_css("top", "0px")


def test_at_1440_the_page_has_two_columns_and_the_band_and_slip_stay_in_view(claim_page, model, add_samples):
    claim_page.set_viewport_size(WIDE)
    add_dated(claim_page, model, add_samples, "2026-10-01", "2026-10-02")
    claim_page.locator("#claimPanel summary").click()
    for photo in claim_page.locator("button.photo").all():
        photo.click()
    expect(claim_page.locator("tr.detail >> visible=true")).to_have_count(2)
    bar = bar_h(claim_page)
    assert len(claim_page.evaluate("getComputedStyle(document.querySelector('main')).gridTemplateColumns").split()) == 2
    slip, work = rect(claim_page, "#slip"), rect(claim_page, ".work")
    assert 320 <= slip["width"] <= 380
    assert slip["left"] >= work["right"] + 27
    claim_page.evaluate("window.scrollTo(0, 600)")
    assert claim_page.evaluate("scrollY") == 600, "page too short for the AC2 scroll"
    assert rect(claim_page, "header")["top"] == 0
    slip = rect(claim_page, "#slip")
    assert abs(slip["top"] - (bar + 28)) <= 1
    assert slip["top"] < 900
    assert abs(rect(claim_page, "#sheet thead th")["top"] - bar) <= 1


@pytest.mark.parametrize("size, widths", [
    (WIDE, {"employee_name": 190, "office": 190, "payout_currency": 190,
            "client": 170, "project": 170, "project_code": 170, "chargeable": 170}),
    ({"width": 1366, "height": 800}, {"employee_name": 160, "office": 160, "payout_currency": 160,
                                      "client": 190, "project": 190, "project_code": 130, "chargeable": 130}),
], ids=["1440", "1366"])
def test_header_inputs_follow_the_ticket_widths(claim_page, size, widths):
    claim_page.set_viewport_size(size)
    for name, width in widths.items():
        expect(claim_page.locator(f"#{name}")).to_have_css("width", f"{width}px")


def test_the_table_has_nine_fixed_columns_with_the_ticket_widths(claim_page, add_samples):
    claim_page.set_viewport_size(WIDE)
    add_samples(1)
    expect(claim_page.locator("#sheet table")).to_have_css("table-layout", "fixed")
    widths = claim_page.evaluate("[...document.querySelectorAll('#sheet thead th')].map((th) => Math.round(th.getBoundingClientRect().width))")
    assert widths[:4] + widths[5:] == [36, 46, 128, 120, 60, 92, 88, 120]
    assert widths[4] > 120


def test_at_1280_the_table_fits_its_column_so_the_slip_covers_no_cell(claim_page, add_samples):
    claim_page.set_viewport_size({"width": 1280, "height": 720})
    add_samples(1)
    table, work, slip = rect(claim_page, "#sheet table"), rect(claim_page, ".work"), rect(claim_page, "#slip")
    assert table["right"] <= work["right"] < slip["left"]


def test_focus_scrolls_clear_of_the_band_and_the_column_header(claim_page):
    claim_page.set_viewport_size(WIDE)
    bar = bar_h(claim_page)
    assert bar > 0
    expect(claim_page.locator("html")).to_have_css("scroll-padding-top", f"{bar + 40}px")
