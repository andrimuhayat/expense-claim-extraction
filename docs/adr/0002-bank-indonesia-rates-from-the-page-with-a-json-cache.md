# 0002. Bank Indonesia rates come from its page through Chrome, cached in a JSON file

## Status
accepted 2026-12-13

## Context
A claim converts every receipt at a rate an auditor can look up: Bank Indonesia's Kurs Transaksi, Sell column. Bank Indonesia publishes no API for it. The series is only on the page https://www.bi.go.id/en/statistik/informasi-kurs/transaksi-bi/Default.aspx, and the site's firewall resets headless and bundled-Chromium connections. A claim covers one month and uses one rate per currency, so the total can be checked again by hand. The test suite must run offline. The app runs on the user's own machine (`make run`). Running the fetch in a container or in CI is out of scope.

## Decision
- `app/bi_rates.py` reads the daily Sell series of one currency and month with Playwright. Playwright drives the installed Google Chrome (`channel="chrome"`) in a visible window. Playwright is pinned in `app/requirements.txt` and imported only inside `fetch_daily_sell_rates`.
- The pure function `parse_chart_data` turns the page's chart data into IDR per 1 unit of the currency. JPY is quoted per 100 yen.
- A lookup tries memory first, then disk, then the page. Closed months are stored in `app/.bi_daily_cache.json` as `{"<CODE>:<YYYY-MM>": {"<YYYY-MM-DD>": rate}}`, written with `indent=2, sort_keys=True` under a lock with an atomic replace. The running month stays in memory only, keyed by today's date, so it is read again once a day.
- The repository commits the cache file with September and October 2026 for MYR, SGD and USD, and October 2026 for VND. The app and the tests therefore need no browser for those months. An autouse test fixture refuses any page fetch.
- The rate of a currency for a claim month is the highest daily Sell rate in that month (`RATE_RULE = "max"`). The one alternative is `"avg"`. `app/convert.py` converts through IDR as `amount * rate(source) / rate(target)`, without rounding.
- `GET /api/rates?currency=&year=&month=` serves that rate. An unsupported currency (INR) gets 422, and any other failure gets 502.
- Rates and converted amounts are `float`, routes stay under `/api/`, and errors use FastAPI's `detail`. This matches the rest of the repository and the ticket's criteria. It departs from the code standard's rules on decimal money, `/api/v1` and problem+json.
- Rejected: a third-party exchange-rate API, because its numbers are not the published Bank Indonesia rate an auditor checks. Rejected: headless or bundled Chromium, because the site's firewall resets those connections.

## Consequences
- No API key or paid service is needed, and every rate traces back to a page an auditor can open.
- A change in the structure of Bank Indonesia's page breaks the fetch. The error message says so, and the fix stays inside `fetch_daily_sell_rates`. Cached months keep working.
- The fetch needs Google Chrome and a desktop session, and it opens a window for a few seconds. It cannot run headless, in a container or in CI.
- Using the app for a new closed month writes that month into a tracked file. Such changes are committed only on purpose.
- `float` keeps rates exactly as Bank Indonesia publishes them. Rounding to money happens where the claim file shows amounts (RCP-5). A later move to `Decimal` would change `bi_rates`, `convert` and their tests together.
- Switching to the monthly average means changing `RATE_RULE`. The route reports the rule and its description in `rule` and `basis`.
