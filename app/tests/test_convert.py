import convert


def test_claim_month_is_the_month_with_most_receipts():
    assert convert.claim_month(["2026-09-30", "2026-09-12", "2026-10-02"]) == "2026-09"
    assert convert.claim_month([f"2026-09-{d % 30 + 1:02d}" for d in range(48)] + ["2026-10-01"] * 6) == "2026-09"


def test_claim_month_tie_goes_to_the_later_month():
    assert convert.claim_month(["2026-09-30", "2026-10-02"]) == "2026-10"


def test_claim_month_skips_unusable_dates():
    assert convert.claim_month(["", None, "2026-1"]) == ""
    assert convert.claim_month(["2026-1", "2026-09-05"]) == "2026-09"
