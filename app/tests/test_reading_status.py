"""The reading status line comes back when a read settles after Remove, Undo or Accept."""
from playwright.sync_api import expect

from page_harness import browser, claim_page  # noqa: F401


def synthetic(n):
    return [{"name": f"r{i}.png", "mimeType": "image/png", "buffer": f"receipt-{i}".encode()} for i in range(n)]


def wait_held(cp, n):
    # Each round trip to the page lets Playwright hand queued route events to the harness.
    for _ in range(1000):
        if len(cp.held_extracts) >= n:
            return
        cp.page.evaluate("0")
    raise AssertionError(f"expected {n} held reads, got {len(cp.held_extracts)}")


def test_read_settling_after_remove_shows_all_read(claim_page):
    cp = claim_page(hold_extract=True)
    p = cp.page
    cp.choose(*synthetic(3))
    wait_held(cp, 2)
    cp.release_extract(0)
    wait_held(cp, 3)
    expect(p.locator("#sheet tr.receipt")).to_have_count(1)
    p.get_by_role("button", name="Remove No. 1, Shop").click()
    expect(p.locator("#status")).to_contain_text("Removed No. 1, Shop.")
    cp.release_extract(1)
    cp.release_extract(2)
    expect(p.locator("#sheet tr.receipt")).to_have_count(2)
    expect(p.locator("#status")).to_have_text(
        "All 2 receipts read. Check them against their photos, then accept 2 unflagged.")


def test_read_failing_after_undo_shows_could_not_be_read(claim_page):
    cp = claim_page(hold_extract=True)
    p = cp.page
    cp.choose(*synthetic(2))
    wait_held(cp, 2)
    cp.release_extract(0)
    expect(p.locator("#sheet tr.receipt")).to_have_count(1)
    p.get_by_role("button", name="Remove No. 1, Shop").click()
    p.locator("#status").get_by_role("button", name="Undo").click()
    expect(p.locator("#status")).to_have_text("Restored No. 1, Shop.")
    cp.release_extract(1, status=502, body={"detail": "Gemini is busy."})
    expect(p.locator("#status")).to_have_text("1 receipt couldn't be read: Gemini is busy.")
