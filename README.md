# Expense claim extraction

A pilot exercise: rebuild a receipt-to-expense-claim web app, ticket by ticket, on top of this working skeleton.

The finished app takes a month of receipt photos, reads each one with Gemini, converts every amount to SGD at Bank Indonesia's rate, lets the user check each row, and downloads one Excel claim file with every receipt image embedded.

## What the skeleton does today

- Runs on http://127.0.0.1:8000/ with one command.
- Shows a basic page: choose or drop receipt images, see one table row per receipt.
- Sends each image to Gemini (`gemini-3.5-flash`) and shows vendor, date, currency, amount and remarks.
- Ships 21 passing tests, a blank claim template and five synthetic sample receipts.

Everything else is in the tickets.

## Quick start

Needs Python 3.11 or newer, `make` and Google Chrome (the page tests and the rate fetch drive it).

```bash
make setup          # creates app/.venv, installs packages, copies app/.env.example to app/.env
# put your Gemini API key in app/.env (next section)
make check-gemini   # sends one sample receipt to Gemini and prints the fields
make run            # http://127.0.0.1:8000/
make test           # 21 tests, no network
```

Then open the page and choose a file from `samples/`.

## Gemini API key

The app calls Gemini over Google's public endpoint with an API key.

1. Open the Google Cloud console in project `agentic-practice-e3fd`.
2. Enable the "Generative Language API" (APIs & Services, Library).
3. Create a key: APIs & Services, Credentials, Create credentials, API key. Restrict it to the Generative Language API.
4. Put it in `app/.env`:

```
GEMINI_API_KEY=<your key>
GEMINI_MODEL=gemini-3.5-flash
GEMINI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
```

`app/.env` is git-ignored. Keep the key out of commits, issues and chat. The page header shows "Gemini ready" once the key is set, and `make check-gemini` proves the key, the model name and the endpoint with one live call.

## Layout

| Path | What it holds |
|---|---|
| `app/main.py` | FastAPI app: `GET /`, `GET /api/health`; includes the routers of `app/api/` |
| `app/api/receipts.py` | `POST /api/extract`, and `GET /api/receipts/{id}/image` through `find_stored_image` (ids `[A-Za-z0-9-]{1,64}`) |
| `app/api/rates.py` | `GET /api/rates`: Bank Indonesia's highest Sell rate of a claim month per currency |
| `app/api/claims.py` | `POST /api/claims` (whole claim) and `POST /api/claim` (one receipt) return the Excel claim file |
| `app/vision.py` | the Gemini call and the parser for its answer |
| `app/bi_rates.py` | Bank Indonesia Kurs Transaksi Sell rates through Playwright in the installed Google Chrome, closed months cached in `app/.bi_daily_cache.json` |
| `app/convert.py` | claim month, conversion to SGD through IDR, rate per target |
| `app/xlsx_writer.py` | the claim-file writer: fills a copy of the template with the header, the rate table H2:I9, one formula row per receipt and the sign-off names, and puts each receipt's picture on the Receipt sheet |
| `app/outputs/` | the claim files the routes build; git-ignored and created at start-up |
| `app/static/index.html` | the claim page: header form and review table (one file, inline CSS and JS) |
| `app/tests/` | pytest suite; the Gemini call is stubbed and any network call fails the test; `app/tests/page/` drives the page in the installed Google Chrome, headless |
| `template/expense-claim-template.xlsx` | blank claim form: sheets Expenses, Expenses_for_Glints, Receipt, Lists |
| `samples/` | five synthetic receipts (MYR, IDR, USD, SGD; one as JPEG) |
| `app/.bi_daily_cache.json` | Bank Indonesia daily Sell rates for September and October 2026 (MYR, SGD, USD; VND for October), the fixture for the rate tickets |
| `tools/` | `make_template.py`, `make_sample_receipts.py`, `check_gemini.py` |
| `docs/tickets/` | the 6 tickets of the rebuild, also filed as GitHub issues |

## Tickets

Each ticket is one part of the finished app with its behaviour and numbered acceptance criteria. Work them in dependency order.

| Ticket | Covers | Depends on |
|---|---|---|
| [RCP-1](docs/tickets/RCP-1-receipt-reading.md) | template lists, full extraction rules, PDF receipts | skeleton |
| [RCP-2](docs/tickets/RCP-2-rates-and-conversion.md) | Bank Indonesia daily Sell rates with cache, claim month, cross-rate to SGD | skeleton |
| [RCP-3](docs/tickets/RCP-3-claim-screen.md) | claim header form, review table | RCP-1, RCP-2 |
| [RCP-4](docs/tickets/RCP-4-flags-and-rate-slip.md) | flags, possible duplicates, rate slip, the Download action | RCP-2, RCP-3, RCP-5 |
| [RCP-5](docs/tickets/RCP-5-excel-claim-file.md) | Excel writer, Receipt tab with images, claim endpoints | RCP-1, RCP-2 |
| [RCP-6](docs/tickets/RCP-6-visual-finish.md) | the finish in Artefact's style | RCP-3, RCP-4 |

The tickets run in four waves, and the tickets of one wave touch different files, so they run side by side:

| Wave | Tickets |
|---|---|
| 1 | RCP-1, RCP-2 |
| 2 | RCP-3, RCP-5 |
| 3 | RCP-4 |
| 4 | RCP-6 |

The same tickets are filed as GitHub issues.

## Rules for the exercise

- Every ticket lands through a pull request with its tests.
- `make test` stays green and offline: tests never call Gemini or Bank Indonesia.
- Receipts, names and client data in this repo are synthetic. Add only synthetic data.
- The template in `template/` is read-only for the app; claim files are new copies.
