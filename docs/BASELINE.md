# Phase 0 Baseline

Recorded on **2026-12-07**, before any application change. This is a snapshot of how
the project behaves today (bugs included), so later phases can prove what they changed.
Audit IDs (P0-x, P1-x) refer to the Task 00 technical audit.

Phase 0 added tooling, tests and docs only. **No existing file was modified**: application
code, `data/stocks.csv` and `backend/casabourse.db` are unchanged.

---

## 1. Environment

| Item | Value |
|---|---|
| Python | 3.11.8 (minimum 3.11, required by numpy 2.4) |
| Node.js (optional, for JS tests) | 24.12.0 |
| Runtime pins (`requirements.txt`) | Flask 3.1.2, Werkzeug 3.1.9, flask-cors 6.0.2, pandas 2.2.3, numpy 2.4.6 |
| Dev pins (`requirements-dev.txt`) | pytest 9.0.3 |

The pins were installed into a **clean virtualenv** and the full test suite passed there.
Resolved transitive versions in that venv: blinker 1.9.0, click 8.5.1, itsdangerous 2.2.0,
Jinja2 3.1.6, MarkupSafe 3.0.4, python-dateutil 4.0.0, pytz 2026.6, tzdata 2026.6,
iniconfig 2.3.1, packaging 26.4, pluggy 1.7.0, Pygments 2.21.0.

Notes:
- **numpy 2.4.0 (installed on the dev machine) is yanked on PyPI** ("backward compatibility bug"),
  so the pin is 2.4.6, the latest 2.4.x patch. The suite passes on both.
- pandas is kept on 2.2.x on purpose. pandas 3.x is available but changes copy and string
  semantics, so it needs its own approved change.

## 2. How to run

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements-dev.txt

pytest                                              # full suite
python scripts/validate_data.py --db backend/casabourse.db   # data report (read-only)
python scripts/validate_data.py --json              # machine-readable report
```

- Validator exit codes: `0` no errors, `1` errors found, `2` input unreadable.
- JS tests use Node to run the existing frontend files in a sandbox
  (`tests/js/harness.mjs`). If Node isn't installed they are skipped.
- To re-record API snapshots after an **approved** behaviour change:
  `UPDATE_SNAPSHOTS=1 pytest tests/test_api_current.py`.

## 3. Protected files

| File | SHA-256 |
|---|---|
| `data/stocks.csv` | `05becfa455ccc83fb2c6786454c5d1868c616c04a0637924ab96171d86be9c9b` |
| `backend/casabourse.db` | `e68b0cca7d25ae014c8a9c4baf669dcb669b4cdeb9d883fbd5ab8e462839aa51` |

Two layers protect these files:
- `tests/conftest.py` fails the test session if either file changes while tests run.
- `test_protected_file_hashes_match_baseline` fails if they differ from the hashes above.

Update those hashes only in an approved data phase (Phase 2).

`backend/app.py` is imported from inside `backend/`, and only when the DB already exists,
because it resolves paths from the working directory and creates the DB when it's missing.

## 4. Data baseline (`scripts/validate_data.py`)

| Metric | Value |
|---|---|
| Rows | 1,834 (7 tickers × 262 days) |
| Tickers | ATW, BCP, CIH, IAM, LBV, MNG, TQM |
| Date range | 2024-01-01 → 2024-12-31 (Mon–Fri only) |
| Duplicate (ticker, fecha) | 0 in CSV, 0 in DB |
| DB vs CSV | identical, row for row (0 missing, 0 extra, 0 mismatched) |
| **ERROR** `high_below_open_close` | **239** (audit P0-5) |
| **ERROR** `low_above_open_close` | **242** (audit P0-5) |
| WARNING `fixed_public_holiday` | 63 = 9 weekday holidays × 7 tickers (audit P1-9) |
| Result | **FAIL** (481 errors, 63 warnings): expected until Phase 2 |

The holiday check covers fixed-date Moroccan holidays only. Islamic holidays move each year
and aren't checked yet.

## 5. API baseline (`backend/app.py`)

Full details are in `docs/API_CONTRACT.md` §1. The exact responses are recorded in
`tests/snapshots/api_current/`.

| Endpoint | Status | Recorded behaviour |
|---|---|---|
| `GET /api/stocks` | 200 | 7 summary rows on a single line of JSON, not daily history |
| `GET /api/stock/<t>` | 200 / 404 | 262 rows in date order, ticker is case-insensitive; not used by the UI |
| `GET /api/analysis/<t>` | 200 / 404 | MA20, volatility, return, prediction, trend; not used by the UI |
| unknown route | 404 | Flask's HTML page, not JSON |
| any route | — | `Access-Control-Allow-Origin` accepts every origin; `app.run(debug=True)` hard-coded |

Recorded `/api/analysis` values:

| Ticker | roi_2024 % | moving_avg_20d | volatility_pct (current, wrong) | annualized log-return vol % (correct) | prediction_next | trend |
|---|---|---|---|---|---|---|
| ATW | 37.87 | 760.68 | 8.18 | 20.74 | 755.87 | alcista |
| BCP | 41.32 | 439.15 | 10.07 | 18.71 | 442.34 | alcista |
| CIH | -24.17 | 259.94 | 9.83 | 19.37 | 262.18 | bajista |
| IAM | -1.16 | 125.73 | 5.66 | 18.52 | 127.27 | alcista ⚠ |
| LBV | -7.28 | 4335.53 | 8.24 | 18.73 | 4415.32 | bajista |
| MNG | 21.67 | 233.14 | 7.54 | 18.99 | 239.22 | alcista |
| TQM | 34.14 | 1355.44 | 11.72 | 18.37 | 1385.75 | alcista |

⚠ IAM's trend is "alcista" (rising) even though its year return is negative.

## 6. Financial calculation baseline

Each method was checked against an independent hand calculation in `tests/test_financial_calcs.py`:

| Calculation | Where | Verdict |
|---|---|---|
| Price return (first → last close) | `app.py`, `stock.js`, `main.js`, `compare.js` | ✅ correct (labelled "ROI"; excludes dividends) |
| 20-day simple moving average | `app.py`, `stock.js:movingAverage` | ✅ correct; Python and JS agree |
| Daily variation (last 30 rows) | `stock.js:renderTable` | ✅ correct |
| High / Low KPI | `stock.js:renderKPIs` | ⚠ uses max/min of **closes**, not the `maximo`/`minimo` columns |
| Volatility | `app.py:get_analysis`, `stock.js:volatility` | ❌ spread of price levels (std/mean); understates true volatility by more than 1.5× and ranks stocks wrongly (P0-4) |
| Prediction / trend | `app.py:get_analysis` | ❌ last close + straight-line slope; approved for removal (P1-3) |
| Homepage data load | `main.js:loadCSV` | ❌ reads the API's JSON as CSV → 0 rows; `init()` logs an error before anything renders (P0-1) |
| Compare data load | `compare.js:loadData` | ✅ correct today, but reads columns by position (P1-8) |

## 7. Test suite

| File | Purpose | Result |
|---|---|---|
| `tests/test_validator.py` | Validator unit tests and recorded data baseline | 17 passed |
| `tests/test_api_current.py` | **Current** API behaviour (snapshots, known defects) | 21 passed |
| `tests/test_financial_calcs.py` | Python and JS calculations vs hand calculations | 36 passed |
| `tests/test_api_contract_future.py` | **Future** contract and approved decisions, strict xfail | 10 xfailed |

**Total: 74 passed, 10 xfailed** (local Python 3.11.8, and again in a clean venv with the pins).

The future tests are strict: when a phase makes one of them pass, the suite reports
`XPASS(strict)` as a failure. That phase then has to remove the marker on purpose.

| Future test | Unblocked by |
|---|---|
| static v1 snapshots exist; Flask and static serve identical data | Phase 1/5 |
| JSON errors under `/api/v1`; no localhost URLs in JS | Phase 1 |
| every page labelled "simulado"; no "tiempo real" / "mercado abierto" claims | Phase 1 |
| no prediction fields in the API; no prediction claims in the README | Phase 1 |
| CSV passes the validator with 0 errors | Phase 2 |
| volatility = annualized std of daily log returns (ATW ≈ 20.74%) | Phase 3 |

## 8. Not covered in Phase 0

- Browser rendering and layout (no headless browser in the toolchain). JS logic is tested in a
  Node sandbox with DOM stubs only.
- The live GitHub Pages deployment.
- Starting the real Flask server (tests use Flask's test client; `debug=True` is checked by reading the source).
