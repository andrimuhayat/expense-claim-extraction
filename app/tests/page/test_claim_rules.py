"""RCP-4's fixed page rules, each run over a case table in one page.evaluate."""

READ = {"date": "2026-10-05", "category": "Meal", "currency": "MYR", "amount": 12.5, "description": "Meals",
        "country": "Malaysia", "sha256": "1" * 64, "confirmed": False}
OK = {"state": "ok", "code": ""}


def test_flag_rules_1_to_7_give_their_texts_in_the_ticket_order(page):
    cases = [({}, OK, []), ({"date": ""}, OK, ["Date missing"]), ({"date": "2026-1"}, OK, ["Date missing"]),
             ({"category": ""}, OK, ["Pick a category"]), ({"currency": "MY"}, OK, ["Currency missing"]),
             ({"currency": ""}, OK, ["Currency missing"]), ({"currency": " rm "}, OK, []),
             ({"amount": None}, OK, ["Amount missing"]), ({"amount": 0}, OK, ["Amount missing"]),
             ({"amount": -5}, OK, ["Amount missing"]), ({"description": "  "}, OK, ["Description missing: open the photo"]),
             ({}, {"state": "error", "code": "INR"}, ["No Bank Indonesia rate for INR"]),
             ({}, {"state": "pending", "code": ""}, []), ({"country": ""}, OK, ["Country not set"])]
    page.goto("/")
    got = page.evaluate("cs => cs.map(([r, c]) => receiptFlags(r, [], c).map(f => f.text))",
                        [[{**READ, **over}, c] for over, c, _ in cases])
    assert got == [e for _, _, e in cases]


def test_flags_1_to_6_block_and_mark_a_field_and_country_only_asks_for_a_look(page):
    bare = {**READ, "date": "", "category": "", "currency": "", "amount": None, "description": "", "country": ""}
    page.goto("/")
    got = page.evaluate("([r, c]) => receiptFlags(r, [], c).map(f => [f.text, f.kind, f.field, f.rate])",
                        [bare, {"state": "error", "code": "SGD"}])
    assert got == [["Date missing", "block", "date", False], ["Pick a category", "block", "category", False],
                   ["Currency missing", "block", "currency", False], ["Amount missing", "block", "amount", False],
                   ["Description missing: open the photo", "block", "description", False],
                   ["No Bank Indonesia rate for SGD", "block", "currency", True], ["Country not set", "look", None, False]]
