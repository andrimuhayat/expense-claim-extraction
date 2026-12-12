"""The page script's fixed rules, each run over a case table in one page.evaluate."""
import convert


def test_amount_parsing_follows_the_ticket_table(page):
    cases = [("1.234,56", 1234.56), ("1,234.56", 1234.56), ("12,5", 12.5), ("12,50", 12.5), ("44,000", 44000),
             ("1 250,00", 1250), ("", None), ("   ", None), (None, None), (12.5, 12.5), ("1,250.00", 1250),
             ("1.250.000", None), ("abc", None), ("0x10", None), ("1e3", None)]
    page.goto("/")
    assert page.evaluate("cs => cs.map(v => parseAmount(v))", [c for c, _ in cases]) == [e for _, e in cases]


def test_amounts_show_two_decimals_or_a_whole_number(page):
    cases = [((12.5, "MYR"), "12.50"), ((1250, "MYR"), "1250.00"), ((3, "SGD"), "3.00"), ((44000, "IDR"), "44000"),
             ((1500.4, "JPY"), "1500"), ((12000, "KRW"), "12000"), ((250000, "VND"), "250000")]
    page.goto("/")
    assert page.evaluate("cs => cs.map(([v, c]) => formatAmount(v, c))", [c for c, _ in cases]) == [e for _, e in cases]


def test_in_sgd_shows_two_decimals_with_thousands_separators(page):
    cases = [(393.5158, "393.52"), (1234.567, "1,234.57"), (17.3147, "17.31"), (0, "0.00")]
    page.goto("/")
    assert page.evaluate("cs => cs.map(v => formatSgd(v))", [c for c, _ in cases]) == [e for _, e in cases]


def test_claim_month_matches_the_server_rule(page):
    cases = [
        (["2026-09-30", "2026-09-12", "2026-10-02"], "2026-09"),
        ([f"2026-09-{d % 30 + 1:02d}" for d in range(48)] + ["2026-10-01"] * 6, "2026-09"),
        (["2026-09-30", "2026-10-02"], "2026-10"),
        (["", None, "2026-1"], ""),
        (["2026-1", "2026-09-05"], "2026-09"),
        (["2026-10-05"] * 3, "2026-10"),
        (["3 Oct 2026", "2026-10-05"], "2026-10"),
    ]
    page.goto("/")
    months = page.evaluate("cs => cs.map(dates => claimMonth(dates))", [dates for dates, _ in cases])
    assert months == [convert.claim_month(dates) for dates, _ in cases] == [e for _, e in cases]


def test_month_span_names_each_month_once(page):
    cases = [(["2026-10"], "Oct 2026"), (["2026-10", "2026-09", "2026-10"], "Sep and Oct 2026"),
             (["2026-08", "2026-09", "2026-10"], "Aug, Sep and Oct 2026"),
             (["2025-12", "2026-01"], "Dec 2025 and Jan 2026"),
             (["2025-11", "2025-12", "2026-01"], "Nov 2025, Dec 2025 and Jan 2026")]
    page.goto("/")
    assert page.evaluate("cs => cs.map(ms => monthSpan(ms))", [c for c, _ in cases]) == [e for _, e in cases]
    assert page.evaluate("monthLabel('2026-10')") == "Oct 2026"


def test_reading_text_counts_receipts(page):
    page.goto("/")
    assert page.evaluate("[readingText(1), readingText(3)]") == [
        "Reading 1 receipt… about 8 seconds each, 2 at a time. Each one joins the table once read.",
        "Reading 3 receipts… about 8 seconds each, 2 at a time. Each one joins the table once read.",
    ]


def test_read_and_accept_texts_follow_the_ticket_plurals(page):
    page.goto("/")
    read = page.evaluate("cs => cs.map(([n, k, r]) => readSummaryText(n, k, r))",
                         [[1, 0, 1], [4, 1, 3], [4, 2, 0], [2, 0, 0], [0, 0, 0]])
    assert read == [
        "All 1 receipt read. Check them against their photos, then accept 1 unflagged.",
        "All 4 receipts read. 1 needs a look at the top of the table. Check the rest against their photos, "
        "then accept 3 unflagged.",
        "All 4 receipts read. 2 need a look at the top of the table.",
        "All 2 receipts read.",
        "",
    ]
    accepted = page.evaluate("cs => cs.map(([n, k]) => acceptedText(n, k))", [[1, 0], [3, 1], [2, 2]])
    assert accepted == [
        "Accepted 1 receipt. Every receipt is checked; download when ready.",
        "Accepted 3 receipts. 1 still needs a look at the top of the table.",
        "Accepted 2 receipts. 2 still need a look at the top of the table.",
    ]


def test_failure_and_capacity_texts_follow_the_ticket_plurals(page):
    page.goto("/")
    assert page.evaluate("[failedText(1, 'X'), failedText(2, 'X'), capacityText(1), capacityText(6)]") == [
        "1 receipt couldn't be read: X",
        "2 receipts couldn't be read: X",
        "The claim template holds 54 receipts; 1 file left out.",
        "The claim template holds 54 receipts; 6 files left out.",
    ]
