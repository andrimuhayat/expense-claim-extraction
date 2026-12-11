# 0002. Bank Indonesia Sell rates read with Playwright and cached in a committed JSON file

## Status
accepted 2026-12-11

## Context
Every claim amount must convert at a rate an auditor can look up: Bank Indonesia's Kurs Transaksi,
Sell column. Bank Indonesia publishes no API; the series exists only in a Highcharts chart on
`https://www.bi.go.id/en/statistik/informasi-kurs/transaksi-bi/Default.aspx`, and the site's firewall
resets headless and bundled-Chromium connections. Tests must use no network. The app is a flat
FastAPI app in `app/`.

## Decision
- `app/bi_rates.py` is the single source of Bank Indonesia rates. It drives the page with Playwright's
  sync API on the installed Google Chrome (`channel="chrome"`, not headless), reads the chart's Sell
  series, and returns IDR per 1 unit (JPY divided by 100). Playwright is imported inside the fetch
  function only.
- Closed months are cached in `app/.bi_daily_cache.json` as `{"<CODE>:<YYYY-MM>": {"<YYYY-MM-DD>": rate}}`
  (indent 2, sorted keys), committed to the repository so the app and the tests need no browser for
  them. The running month is cached in memory only, keyed by today's date, and is fetched again each day.
- A claim uses one rate per currency: the highest daily Sell rate of the claim month (`RATE_RULE = "max"`).
- `app/convert.py` holds the claim-month rule and the IDR cross-rate into SGD and the reimbursement
  currency; it reaches rates only through `bi_rates`.
- `GET /api/rates` serves the month's rate to the page; unsupported currencies (INR) answer 422,
  any fetch failure 502.

Rejected: `requests` with HTML parsing, because the firewall resets non-browser clients and the rates
exist only in the rendered chart.

## Consequences
- New pinned dependency `playwright` (Apache-2.0). Fetching a month not in the cache needs Google Chrome
  on the machine and opens a visible browser window; scraping in a container or CI is not supported.
- A change to Bank Indonesia's page structure breaks fetching with a clear `RuntimeError`; cached months
  keep working.
- Rates and amounts are binary floats, unrounded, as the tickets specify; this departs from the code
  standard's decimal money rule. `/api/rates` follows the app's existing `/api/...` and
  `HTTPException(detail=...)` style rather than `/api/v1` and problem+json.
- Tests replace `bi_rates.fetch_daily_sell_rates` in an autouse fixture and point the cache path at a
  temporary folder when they write.
