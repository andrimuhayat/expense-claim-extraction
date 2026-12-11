import convert


def test_claim_month_is_the_month_with_most_receipts():
    assert convert.claim_month(["2026-09-30", "2026-09-12", "2026-10-02"]) == "2026-09"


def test_claim_month_tie_goes_to_the_later_month():
    assert convert.claim_month(["2026-09-30", "2026-10-02"]) == "2026-10"


def test_claim_month_skips_empty_none_and_malformed_dates():
    assert convert.claim_month(["", None, "2026-1"]) == ""
    assert convert.claim_month([]) == ""
    assert convert.claim_month(["2026-1", "2026-09-04", "x"]) == "2026-09"


def test_claim_month_with_48_september_and_6_october_receipts():
    dates = [f"2026-09-{d % 30 + 1:02d}" for d in range(48)] + [f"2026-10-{d + 1:02d}" for d in range(6)]
    assert convert.claim_month(dates) == "2026-09"
