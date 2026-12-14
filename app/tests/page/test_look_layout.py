"""RCP-6, layout: the navy band, the two-column page, the sticky band and column header, and the responsive rules."""
import re
from pathlib import Path

import pytest
from playwright.sync_api import expect

WIDE = {"width": 1440, "height": 900}
PNGS = sorted((Path(__file__).resolve().parents[3] / "samples").glob("receipt-0*.png"))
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


def add_receipts(page, model, n):
    """n receipts, each with its own October date and its own bytes, so no flag regroups them."""
    rows = page.locator("tr.receipt")
    for i in range(n):
        model.reply["date"] = f"2026-10-{i + 1:02d}"
        page.set_input_files("#fileInput", {"name": f"look-{i + 1:02d}.png", "mimeType": "image/png",
                                            "buffer": PNGS[i % len(PNGS)].read_bytes() + bytes([i])})
        expect(rows).to_have_count(i + 1)


def no_sideways_scroll(page):
    return page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")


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


def test_at_1024_the_slip_sits_below_the_table_at_most_560px_wide(claim_page, model, add_samples):
    claim_page.set_viewport_size(WIDE)
    add_dated(claim_page, model, add_samples, "2026-10-01", "2026-10-02")
    claim_page.set_viewport_size({"width": 1024, "height": 800})
    slip = claim_page.locator("#slip")
    expect(slip).to_have_css("position", "static")
    assert rect(claim_page, "#slip")["top"] >= rect(claim_page, "#sheet")["bottom"]
    assert rect(claim_page, "#slip")["width"] <= 560
    expect(claim_page.locator("#slipScroll")).to_have_css("max-height", "368px")
    total = claim_page.locator("#sheetTotal")
    expect(total).to_be_visible()
    expect(total).to_have_text(re.compile(r"^TOTAL SGD \d"))
    expect(total).to_have_css("font-size", "20px")
    expect(total).to_have_css("font-weight", "600")


def test_the_table_header_repeats_the_total_beside_the_slip_too(claim_page, model, add_samples):
    """RCP-4 part B: the table repeats the total, so the compact figure stays in the table header at every width."""
    add_dated(claim_page, model, add_samples, "2026-10-01", "2026-10-02")
    for size in ({"width": 1280, "height": 720}, WIDE):
        claim_page.set_viewport_size(size)
        expect(claim_page.locator("#sheet")).to_contain_text(re.compile(r"TOTAL SGD\s*\d"), use_inner_text=True)


def test_at_1024_the_header_scrolls_away_and_the_column_header_sticks_to_the_window(claim_page, model):
    claim_page.set_viewport_size({"width": 1024, "height": 800})
    add_receipts(claim_page, model, 12)
    assert bar_h(claim_page) == 0
    assert rect(claim_page, "#sheet thead th")["top"] + claim_page.evaluate("scrollY") < 600, "table starts below 600px"
    claim_page.evaluate("window.scrollTo(0, 600)")
    assert claim_page.evaluate("scrollY") == 600
    assert rect(claim_page, "header")["bottom"] <= 0
    assert abs(rect(claim_page, "#sheet thead th")["top"]) <= 1


def test_at_900_the_table_scrolls_sideways_inside_its_panel_only(claim_page, model, add_samples):
    claim_page.set_viewport_size({"width": 900, "height": 800})
    add_dated(claim_page, model, add_samples, "2026-10-01", "2026-10-02")
    assert claim_page.locator(".table-wrap").evaluate("e => e.scrollWidth > e.clientWidth")
    assert rect(claim_page, "#sheet table")["width"] >= 860
    assert no_sideways_scroll(claim_page)


def test_at_480_download_spans_the_header_and_the_page_never_scrolls_sideways(claim_page, add_samples):
    claim_page.set_viewport_size({"width": 480, "height": 800})
    add_samples(1)
    bar = claim_page.locator(".bar")
    content = bar.evaluate("e => e.clientWidth - parseFloat(getComputedStyle(e).paddingLeft) - parseFloat(getComputedStyle(e).paddingRight)")
    assert abs(rect(claim_page, "#downloadBtn")["width"] - content) <= 1
    expect(bar).to_have_css("padding-left", "16px")
    expect(claim_page.locator("main")).to_have_css("padding-left", "16px")
    assert rect(claim_page, "#employee_name")["width"] <= 240
    expect(claim_page.locator("#total")).to_have_css("font-size", "40px")
    assert no_sideways_scroll(claim_page)


def test_a_detail_row_puts_the_photo_well_beside_the_fields_and_stacks_it_below_860px(claim_page, add_samples):
    claim_page.set_viewport_size(WIDE)
    add_samples(1)
    claim_page.locator("button.photo").click()
    detail = claim_page.locator("tr.detail")
    expect(detail.locator("td")).to_have_css("background-color", "rgb(238, 240, 245)")
    well = detail.locator(".well")
    for prop, value in [("background-color", "rgb(244, 245, 248)"), ("max-height", "560px"), ("overflow-y", "auto"),
                        ("border-top-left-radius", "6px")]:
        expect(well).to_have_css(prop, value)
    description = detail.get_by_label("Claim description", exact=True)
    assert well.bounding_box()["width"] >= 280
    assert well.bounding_box()["x"] + well.bounding_box()["width"] <= description.bounding_box()["x"]
    claim_page.set_viewport_size({"width": 800, "height": 800})
    expect(detail.locator(".detail-grid")).to_have_css("max-width", "420px")
    assert well.bounding_box()["y"] + well.bounding_box()["height"] <= description.bounding_box()["y"]


def test_every_column_header_fits_its_column(claim_page, add_samples):
    claim_page.set_viewport_size(WIDE)
    add_samples(1)
    overflow = claim_page.eval_on_selector_all(
        "#sheet thead th", "ths => ths.filter((th) => th.scrollWidth > th.clientWidth).map((th) => th.textContent)")
    assert overflow == []


def test_at_390_the_sign_off_label_stays_on_one_line(claim_page):
    claim_page.set_viewport_size({"width": 390, "height": 844})
    lines = claim_page.eval_on_selector("#claimPanel summary", """s => {
        const range = document.createRange();
        range.selectNodeContents(s.firstChild);
        return new Set([...range.getClientRects()].map((r) => Math.round(r.top))).size;
    }""")
    assert lines == 1


def test_at_480_the_drop_zone_puts_its_button_under_the_text(claim_page):
    claim_page.set_viewport_size({"width": 480, "height": 800})
    assert rect(claim_page, "#drop .choose")["top"] >= rect(claim_page, "#drop .drop-text")["bottom"]


def test_focus_scrolls_clear_of_the_band_and_the_column_header(claim_page):
    claim_page.set_viewport_size(WIDE)
    bar = bar_h(claim_page)
    assert bar > 0
    expect(claim_page.locator("html")).to_have_css("scroll-padding-top", f"{bar + 40}px")
