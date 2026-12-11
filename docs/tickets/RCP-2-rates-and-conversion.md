---
key: RCP-2
title: Fetch Bank Indonesia rates and convert every receipt to SGD
line: feature
ui: false
depends_on: []
files_expected: [app/bi_rates.py, app/.bi_daily_cache.json, app/api/rates.py, app/tests/conftest.py, app/tests/test_bi_rates.py, app/tests/test_rates_api.py, app/convert.py, app/tests/test_convert.py]
---

## Parts

| Part | Slice |
|---|---|
| A | Read Bank Indonesia Sell rates per currency and month |
| B | Convert amounts at the claim month's highest Sell rate |

Build the parts in order. Each part has its own behaviour section and its own acceptance criteria.

## Request

Every claim amount converts at a published rate that an auditor can look up: Bank Indonesia's Kurs Transaksi, Sell column. Build the module that returns the daily Sell series for a currency and month, caches it, and serves the month's rate to the page. Bank Indonesia quotes no INR, and the module must say so clearly so the page can flag such a receipt.

A claim covers one month and uses one rate per currency, so every receipt converts the same way and the total can be re-checked by hand. Build the conversion rules: which month a set of receipts belongs to, the rate of that month, the cross-rate through IDR into SGD, and the same amount in the currency the employee is reimbursed in.

The rate route goes in `app/api/rates.py`, which the skeleton includes with no route yet.

## Behaviour to reproduce

### Part A: Read Bank Indonesia Sell rates per currency and month

#### Currencies (module `app/bi_rates.py`)

```python
SUPPORTED_CURRENCIES = {
    "AED", "AUD", "BND", "CAD", "CHF", "CNH", "CNY", "DKK", "EUR", "GBP",
    "HKD", "JPY", "KRW", "KWD", "LAK", "MYR", "NOK", "NZD", "PGK", "PHP",
    "SAR", "SEK", "SGD", "THB", "USD", "VND",
}
ALIASES = {"RM": "MYR"}        # the template's currency dropdown offers RM
QUOTE_UNITS = {"JPY": 100}     # Bank Indonesia quotes JPY per 100 yen
```

`normalize_currency(currency) -> str`: upper-case, apply `ALIASES`, return the code when it is in `SUPPORTED_CURRENCIES`. Otherwise raise `UnsupportedCurrency` (a `ValueError`) with the text `Bank Indonesia Kurs Transaksi does not quote '<currency as given>'; enter its rate manually.` INR is unsupported. IDR is the base currency and is absent from the set; callers handle IDR before they normalize.

#### Source page
Bank Indonesia publishes no API. The series comes from the page `https://www.bi.go.id/en/statistik/informasi-kurs/transaksi-bi/Default.aspx`, driven with Playwright.

`fetch_daily_sell_rates(currency, year, month, headless=False) -> dict[date, float]`:

1. Launch Chromium with `channel="chrome"` (the installed Google Chrome) and `headless=False`. The site's firewall resets headless and bundled-Chromium connections.
2. Open the page and wait for network idle (30 s timeout).
3. Set `#selectPeriod` to `range` and dispatch a bubbling `change` event.
4. Select the currency by label in `#ctl00_ctl51_g_77b72e89_2f08_4fc3_9f8f_abc02ffe7737_ctl00_ddlmatauang1`.
5. Set `#txtFrom` to the first day and `#txtTo` to the last day of the month through each input's flatpickr instance (`el._flatpickr.setDate(date, true)`).
6. Click `#ctl00_ctl51_g_77b72e89_2f08_4fc3_9f8f_abc02ffe7737_ctl00_btnSearch1` and wait for the navigation to reach network idle (30 s). Wait 300 ms after each of steps 3, 4 and 5.
7. Read the first Highcharts chart that has series: `{categories: chart.xAxis[0].categories, sell: <y values of the series whose name matches /sell/i>}`.
8. No chart or no Sell series raises `RuntimeError("Bank Indonesia's page returned no chart for <code> <YYYY-MM>; its page structure may have changed since this module was written.")`.
9. Close the browser on every path.

`parse_chart_data(data, code="") -> dict[date, float]` is pure. Categories look like `Sep 01, 2026` (`%b %d, %Y`). Each Sell value is divided by `QUOTE_UNITS.get(code, 1)`, so the result is IDR per 1 unit of the currency. VND, KRW and LAK are quoted per 1 unit.

#### Daily series and caches

`daily_sell_rates(currency, year, month, headless=False) -> dict[date, float]` returns every published day of the month, oldest first.

| Month | Memory cache key | Disk |
|---|---|---|
| Closed (before the running month) | `daily:<CODE>:<YYYY-MM>` | read from and written to `app/.bi_daily_cache.json` |
| Running month | `daily:<CODE>:<YYYY-MM>@<today's ISO date>` | never read, never written |

- Lookup order: memory, then disk (closed months only), then `fetch_daily_sell_rates`.
- The running month is read again from the page on the first lookup of each new day, because it gains a rate every working day.
- An empty fetch raises `RuntimeError("Bank Indonesia published no <code> rate for <YYYY-MM>.")`.
- Disk format: one JSON object, `{"<CODE>:<YYYY-MM>": {"<YYYY-MM-DD>": rate, ...}}`, written with `indent=2, sort_keys=True`. A missing or unreadable file counts as empty. A failed write is ignored.
- The cache path is a module-level variable so a test can point it at a temporary folder.

#### Rate rule

```python
RATE_RULE = "max"
RATE_RULE_TEXT = {
    "max": "Bank Indonesia Kurs Transaksi, Sell, highest daily rate in the claim month",
    "avg": "Bank Indonesia Kurs Transaksi, Sell, average of the claim month's daily rates",
}
apply_rule(rates)                          # max of the daily values under "max"; their mean under "avg"
monthly_sell_rate(currency, year, month)   # apply_rule(daily_sell_rates(...)), IDR per 1 unit
```

#### Endpoint `GET /api/rates?currency=<code>&year=<int>&month=<int>`

| Case | Status | Body |
|---|---|---|
| `currency` is IDR (any letter case) | 200 | `{"currency": "IDR", "year", "month", "sell_rate_idr": 1.0, "days": null, "basis", "rule"}`; no lookup happens |
| Supported currency or alias | 200 | `{"currency": <normalized code>, "year", "month", "sell_rate_idr": <rule value>, "days": <number of published days>, "basis", "rule"}` |
| Unsupported currency | 422 | `detail` = the `UnsupportedCurrency` text |
| Any other failure (page, browser, network) | 502 | `detail` = `Could not read Bank Indonesia's <currency as given> rate for <YYYY-MM>: <error>` |

`basis` is `RATE_RULE_TEXT[RATE_RULE]` and `rule` is `RATE_RULE`. The endpoint calls `bi_rates.daily_sell_rates(code, year, month)` and `bi_rates.apply_rule`.

#### Committed cache and tests
The pilot commits `app/.bi_daily_cache.json` with the closed months below, so the app and the tests need no browser for September and October 2026. Keep the file if the repository already has it; otherwise create it with this content. An autouse fixture in `app/tests/conftest.py` replaces `bi_rates.fetch_daily_sell_rates` with a function that fails the test, so no test reaches the Bank Indonesia page. Tests that write a cache point the cache path at `tmp_path` and reset the memory cache.

```json
{
  "MYR:2026-09": {
    "2026-09-01": 4434.29, "2026-09-02": 4416.37, "2026-09-03": 4420.51, "2026-09-04": 4400.36,
    "2026-09-07": 4385, "2026-09-08": 4387.06, "2026-09-09": 4367.56, "2026-09-10": 4339.42,
    "2026-09-11": 4340.81, "2026-09-14": 4352.94, "2026-09-15": 4349.24, "2026-09-16": 4357.79,
    "2026-09-17": 4360.21, "2026-09-18": 4355.9, "2026-09-21": 4373.15, "2026-09-22": 4394.22,
    "2026-09-23": 4409.33, "2026-09-24": 4389.6, "2026-09-25": 4416.28, "2026-09-28": 4427.48,
    "2026-09-29": 4423.04, "2026-09-30": 4436.59
  },
  "MYR:2026-10": {
    "2026-10-01": 4403.52, "2026-10-02": 4415.06, "2026-10-05": 4407.62, "2026-10-06": 4406.9,
    "2026-10-07": 4407.33, "2026-10-08": 4397.8, "2026-10-09": 4398.1, "2026-10-12": 4399.86,
    "2026-10-13": 4408.94, "2026-10-14": 4413.34, "2026-10-15": 4409.24, "2026-10-16": 4423.18,
    "2026-10-19": 4447.72, "2026-10-20": 4446.14, "2026-10-21": 4433.67, "2026-10-22": 4432.55,
    "2026-10-23": 4445.4, "2026-10-26": 4447.55, "2026-10-27": 4458.03, "2026-10-28": 4462.59,
    "2026-10-29": 4483.3, "2026-10-30": 4488.46
  },
  "SGD:2026-09": {
    "2026-09-01": 14016.61, "2026-09-02": 13999.39, "2026-09-03": 14027.85, "2026-09-04": 13963.9,
    "2026-09-07": 13990.2, "2026-09-08": 14012.53, "2026-09-09": 13991.38, "2026-09-10": 13957.71,
    "2026-09-11": 13941.68, "2026-09-14": 13962.65, "2026-09-15": 13950.86, "2026-09-16": 13973.3,
    "2026-09-17": 13986.45, "2026-09-18": 13985.86, "2026-09-21": 13971.89, "2026-09-22": 14034.23,
    "2026-09-23": 14081.66, "2026-09-24": 14004.39, "2026-09-25": 14062.61, "2026-09-28": 14089.66,
    "2026-09-29": 14126.3, "2026-09-30": 14143.4
  },
  "SGD:2026-10": {
    "2026-10-01": 14073.62, "2026-10-02": 14081.15, "2026-10-05": 14071.42, "2026-10-06": 14064.34,
    "2026-10-07": 14081.95, "2026-10-08": 14046.28, "2026-10-09": 14033.29, "2026-10-12": 14047.22,
    "2026-10-13": 14057.9, "2026-10-14": 14077.85, "2026-10-15": 14038.47, "2026-10-16": 14063.42,
    "2026-10-19": 14175.86, "2026-10-20": 14173.18, "2026-10-21": 14160.76, "2026-10-22": 14148.35,
    "2026-10-23": 14208.57, "2026-10-26": 14208.08, "2026-10-27": 14231.67, "2026-10-28": 14225.28,
    "2026-10-29": 14257.56, "2026-10-30": 14227.75
  },
  "USD:2026-09": {
    "2026-09-01": 17834.73, "2026-09-02": 17815.63, "2026-09-03": 17858.85, "2026-09-04": 17777.44,
    "2026-09-07": 17724.18, "2026-09-08": 17741.26, "2026-09-09": 17706.09, "2026-09-10": 17639.76,
    "2026-09-11": 17623.68, "2026-09-14": 17699.06, "2026-09-15": 17723.17, "2026-09-16": 17775.44,
    "2026-09-17": 17800.56, "2026-09-18": 17841.76, "2026-09-21": 17833.72, "2026-09-22": 17902.06,
    "2026-09-23": 17972.42, "2026-09-24": 17892.01, "2026-09-25": 17987.49, "2026-09-28": 18006.58,
    "2026-09-29": 18054.83, "2026-09-30": 18087.99
  },
  "USD:2026-10": {
    "2026-10-01": 17966.38, "2026-10-02": 18026.69, "2026-10-05": 17987.49, "2026-10-06": 18006.58,
    "2026-10-07": 17999.55, "2026-10-08": 17969.4, "2026-10-09": 17979.45, "2026-10-12": 17973.42,
    "2026-10-13": 17988.49, "2026-10-14": 18019.65, "2026-10-15": 17987.49, "2026-10-16": 18037.74,
    "2026-10-19": 18142.26, "2026-10-20": 18140.25, "2026-10-21": 18096.03, "2026-10-22": 18075.93,
    "2026-10-23": 18137.24, "2026-10-26": 18159.35, "2026-10-27": 18206.58, "2026-10-28": 18229.69,
    "2026-10-29": 18273.92, "2026-10-30": 18218.64
  },
  "VND:2026-10": {
    "2026-10-01": 0.69, "2026-10-02": 0.69, "2026-10-05": 0.69, "2026-10-06": 0.69,
    "2026-10-07": 0.69, "2026-10-08": 0.69, "2026-10-09": 0.69, "2026-10-12": 0.69,
    "2026-10-13": 0.69, "2026-10-14": 0.7, "2026-10-15": 0.69, "2026-10-16": 0.7,
    "2026-10-19": 0.7, "2026-10-20": 0.7, "2026-10-21": 0.7, "2026-10-22": 0.7,
    "2026-10-23": 0.7, "2026-10-26": 0.7, "2026-10-27": 0.7, "2026-10-28": 0.71,
    "2026-10-29": 0.71, "2026-10-30": 0.71
  }
}
```

Highest daily Sell rate per cached month:

| Key | Days | Highest (IDR per unit) |
|---|---|---|
| SGD 2026-09 | 22 | 14143.4 |
| MYR 2026-09 | 22 | 4436.59 |
| USD 2026-09 | 22 | 18087.99 |
| SGD 2026-10 | 22 | 14257.56 |
| MYR 2026-10 | 22 | 4488.46 |
| USD 2026-10 | 22 | 18273.92 |
| VND 2026-10 | 22 | 0.71 |

### Part B: Convert amounts at the claim month's highest Sell rate

#### Claim month
The claim month comes from the receipts. The user never types it.

In the finished app this rule runs in the page (RCP-3 part B). The Python function below states the same rule as a tested reference; the page's result is the one the claim uses.

```python
def claim_month(dates: list[str | None]) -> str   # "YYYY-MM", or "" when no date is usable
```

- Take the first 7 characters of each date. Keep those that match `^\d{4}-\d{2}$`. Empty, `None` and malformed dates are skipped.
- The month with the most receipts wins.
- A tie goes to the later month.
- The claim month fills the form's Month cell, and every receipt converts at that month's rates, whatever its own date. A receipt dated 2 October on a September claim converts at September's rates.

The page applies the same rule in JavaScript on every render (RCP-3 part B) and sends the result as `claim_month` when the file is built (RCP-4 part C). `claim_month` in Python is the reference for the rule and its tests.

#### Rate of the month
The rate of a currency for the claim month is `bi_rates.monthly_sell_rate(code, year, month)`: the highest daily Sell rate Bank Indonesia published in that month, in IDR per 1 unit (part A).

#### Conversion

```python
DEFAULT_TARGET_CURRENCY = "SGD"

def convert(amount, source_currency, year, month,
            target_currency=DEFAULT_TARGET_CURRENCY,
            rate_lookup=bi_rates.monthly_sell_rate) -> float
```

```
amount_in_idr    = amount                                   when the source is IDR
                 = amount * rate(source, year, month)       otherwise
amount_in_target = amount_in_idr                            when the target is IDR
                 = amount_in_idr / rate(target, year, month) otherwise
```

- IDR is checked case-insensitively before normalizing, on both sides, and causes no lookup.
- Other codes pass through `bi_rates.normalize_currency`, so `RM` converts as `MYR` and `INR` raises `bi_rates.UnsupportedCurrency`.
- The result is unrounded. `rate_lookup` takes `(code, year, month)` and exists so tests can pass fixed rates.
- Claim amounts are always in SGD, the template's "Amount in SGD" column.

#### Rate table value

```python
def code(currency) -> str            # strip, upper-case, apply bi_rates.ALIASES; None gives ""
def rate_per_target(currency, target, year, month) -> float
```

`rate_per_target` returns the units of `currency` per 1 unit of `target`: the divisor the claim file uses.

```
rate_per_target = 1.0                      when code(currency) == code(target)
                = bi(target) / bi(currency) otherwise, with bi("IDR") = 1.0
                                            and bi(c) = monthly_sell_rate(c, year, month)
```

A same-currency call makes no lookup.

#### Reimbursement currency amount
The employee is reimbursed in the currency of cell D3 (default: the office's currency, RCP-3 part A). The amount in that currency is the SGD amount multiplied by `rate_per_target(payout, "SGD", year, month)`, which equals `convert(amount, source, year, month, target_currency=payout)`.

#### Reference figures

| Month | Currency | Highest Sell (IDR) | Units per 1 SGD |
|---|---|---|---|
| 2026-09 | SGD | 14143.4 | 1 |
| 2026-09 | IDR | 1 | 14143.4 |
| 2026-09 | MYR | 4436.59 | 3.187898814 |
| 2026-09 | USD | 18087.99 | 0.7819221483 |
| 2026-10 | IDR | 1 | 14257.56 |
| 2026-10 | MYR | 4488.46 | 3.1765 (four decimals) |
| 2026-10 | USD | 18273.92 | 0.7802 (four decimals) |

## Acceptance criteria

**Part A: Read Bank Indonesia Sell rates per currency and month**

1. `parse_chart_data({"categories": ["Sep 01, 2026", "Sep 02, 2026", "Sep 03, 2026", "Sep 30, 2026"], "sell": [14016.61, 13999.39, 14027.85, 14143.4]})` returns 4 entries keyed by `date`, with `date(2026, 9, 30)` mapped to 14143.4. `parse_chart_data({"categories": ["Oct 01, 2026", "Oct 02, 2026"], "sell": [11351.87, 11587.69]}, "JPY")` returns 113.5187 and 115.8769.
2. `normalize_currency("rm") == "MYR"`; every code in `SUPPORTED_CURRENCIES` normalizes to itself; `normalize_currency("INR")` raises `UnsupportedCurrency`.
3. From the committed cache, with the fetch function refused: `monthly_sell_rate("SGD", 2026, 9) == 14143.4`, `monthly_sell_rate("RM", 2026, 9) == 4436.59`, `monthly_sell_rate("USD", 2026, 10) == 18273.92`.
4. Cache behaviour with a stubbed fetch and a temporary cache path: a closed month is fetched once across three calls (one of them in lower case) and is written to the disk file as `{"SGD:2026-09": {"2026-09-01": 14100.0}}` for a one-day stub; a running month is fetched once per day (a second fetch after the clock moves to the next day) and the disk file is never created.
5. `GET /api/rates?currency=sgd&year=2026&month=9` returns 200 with `{"currency": "SGD", "year": 2026, "month": 9, "sell_rate_idr": 14143.4, "days": 22, "basis": "Bank Indonesia Kurs Transaksi, Sell, highest daily rate in the claim month", "rule": "max"}`. `currency=IDR` returns `sell_rate_idr` 1.0 without calling `daily_sell_rates`. `currency=INR` returns 422 with `INR` in the `detail`. A stub that raises `RuntimeError` gives 502.

**Part B: Convert amounts at the claim month's highest Sell rate**

6. `claim_month(["2026-09-30", "2026-09-12", "2026-10-02"]) == "2026-09"`; `claim_month(["2026-09-30", "2026-10-02"]) == "2026-10"` (tie, later month); `claim_month(["", None, "2026-1"]) == ""`; 48 September dates plus 6 October dates give `"2026-09"`.
7. With a stub lookup `{"SGD": 14143.4, "MYR": 4436.59, "USD": 18087.99}` for 2026-09: `convert(100, "MYR", 2026, 9)` equals `100 / 3.187898814` to a relative tolerance of 1e-9 (31.3686242); `convert(100, "RM", 2026, 9)` returns the same value; `convert(1_000_000, "IDR", 2026, 9)` equals `1_000_000 / 14143.4` (70.7043568); `convert(100, "USD", 2026, 9, target_currency="IDR")` equals 1,808,799.0.
8. `convert(100, "INR", 2026, 9, rate_lookup=stub)` raises `bi_rates.UnsupportedCurrency`.
9. From the committed rate cache, with no stub: `rate_per_target("SGD", "SGD", 2026, 9) == 1.0`; `rate_per_target("IDR", "SGD", 2026, 9) == 14143.4`; `rate_per_target("MYR", "SGD", 2026, 9)` is 3.187898814 and `rate_per_target("USD", "SGD", 2026, 9)` is 0.7819221483, each to a relative tolerance of 1e-6; `rate_per_target("RM", "SGD", 2026, 9)` equals the MYR value.
10. Reimbursement amount for 2026-10, payout IDR: MYR 55.00 converts to SGD 17.3147 (`55 * 4488.46 / 14257.56`), and that amount times `rate_per_target("IDR", "SGD", 2026, 10)` is IDR 246,865.30, equal to `convert(55, "MYR", 2026, 10, target_currency="IDR")`.

## Out of scope

- Rates in the page: the review table's converted column (RCP-3 part B) and the rate slip (RCP-4 part B).
- A manual rate field for INR. An INR receipt is flagged (RCP-4 part A).
- Running the scraper inside a container or in CI.
- The converted column in the review table and the claim month shown in the page (RCP-3 part B).
- The rate slip (RCP-4 part B).
- Writing the rate table and the amount formulas to the Excel file (RCP-5 part A).
