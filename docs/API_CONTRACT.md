# API Contract

| Part | Status | Enforced by |
|---|---|---|
| §1 Contract **v1.3** (`/api/v1`, `data/api/v1/*.json`) | **Implemented**: meta, companies, prices, errors (Phase 1); metrics and summary (Phase 3, schema 1.1); cumulative price return series (Phase 4, schema 1.2); summary medians of volatility and max drawdown (Phase 6.3, schema 1.3) | `tests/test_phase1_api_v1.py`, `tests/test_phase3_financial.py`, `tests/test_phase4_contract.py`, `tests/test_phase6_stock_analysis.py` |
| §1 Static delivery and *Flask configuration* (Phase 5; the configuration also applies to §2) | **Implemented**: static files published to GitHub Pages only by CI, after its checks; Flask debug off by default, CORS restricted to `/api/*` and an exact origin list | `tests/test_phase5_config.py`, `tests/test_phase5_ci.py`, `tests/test_phase5_pages.py` |
| §2 **Legacy** endpoints (`/api/stocks`, `/api/stock/<t>`, `/api/analysis/<t>`) | **Deprecated**, response shapes kept for backward compatibility. Phase 3 corrected the value of `volatility_pct` | `tests/test_api_current.py` + snapshots in `tests/snapshots/api_current/` |
| §3 Remaining future items | Not implemented | strict xfail in `tests/test_api_contract_future.py` |

Approved decisions (Phase 1): English field names in the API; Spanish user interface;
legacy endpoints preserved and documented, not removed; no prediction or forecasting in v1.

---

## 1. Contract v1

### Principles

- **One contract, two transports.** Flask serves `GET /api/v1/<path>`; the static build serves
  the identical JSON at `data/api/v1/<path>.json` for GitHub Pages.
  Example: `/api/v1/prices/IAM` ⇔ `data/api/v1/prices/IAM.json`.
  Both are produced by `backend/models/contract.py` from the **same SQLite database**
  (`backend/repository.py`, Phase 2). `scripts/export_static_api.py` writes the
  static files; a test asserts Flask and static output are equal for every document.
  Data flow and schema: [`DATA_PIPELINE.md`](DATA_PIPELINE.md).
- **The static transport is the production one** (Phase 5). The CI workflow publishes
  `data/api/v1/` to GitHub Pages together with the frontend, only for `main` and only after the
  tests and data checks pass (CI fails if the snapshots are stale). See
  [`DEPLOYMENT.md`](DEPLOYMENT.md).
- **Flask is a local development server** for the same contract; it is never deployed.
- **Source-agnostic English snake_case fields**, so a licensed data source can later be mapped
  onto the same contract without frontend changes.
- **Provenance is explicit.** `meta.data_source.type` is `"synthetic"` while data is simulated,
  and the UI shows a "Datos simulados" notice on every page.
- **No prediction or forecasting fields.**
- **All financial figures come from `backend/services/financial.py`** (Phase 3). Formulas,
  assumptions and limitations: [`METHODOLOGY.md`](METHODOLOGY.md). The frontend only displays them.
- **Schema versions:** 1.0 (Phase 1) has meta, companies and prices. 1.1 (Phase 3) adds
  `metrics/<TICKER>` and `summary`. **1.2** (Phase 4) adds
  `metrics/<TICKER>` → `series.cumulative_price_return_pct` (inside the existing top-level
  `series` object of each metrics document). **1.3** (Phase 6.3) adds `summary` →
  `median_volatility_annualized_pct` and `median_max_drawdown_pct`. Each version only adds
  fields, so it is backward compatible.

### `GET /api/v1/meta` · `data/api/v1/meta.json`

```json
{
  "schema_version": "1.3",
  "data_source": {"type": "synthetic", "label": "Datos simulados", "description": "…"},
  "data_generated_on": "2026-12-08",
  "currency": "MAD",
  "tickers": ["ATW", "BCP", "CIH", "IAM", "LBV", "MNG", "TQM"],
  "date_range": {"start": "2024-01-02", "end": "2024-12-31"}
}
```

`data_generated_on` is the date the synthetic dataset was generated (CSV column `fecha_carga`).
It is taken from the data rather than the export time, so snapshots are deterministic.

### `GET /api/v1/companies` · `data/api/v1/companies.json`

Array sorted by ticker:

```json
[{"ticker": "ATW", "name": "Attijariwafa Bank", "sector": "Banca",
  "first_date": "2024-01-02", "last_date": "2024-12-31",
  "first_close": 545.89, "last_close": 458.53, "price_return_pct": -16.0}]
```

`price_return_pct` = (last_close − first_close) / first_close × 100, rounded to 2 decimals
(same method and values as legacy `roi`; dividends excluded).

### `GET /api/v1/prices/<TICKER>` · `data/api/v1/prices/<TICKER>.json`

The ticker is case-insensitive in Flask (`iam` → `IAM`); static file names are upper-case.

```json
{"ticker": "IAM", "currency": "MAD",
 "rows": [{"date": "2024-01-02", "open": 128.0, "high": 129.27, "low": 127.42,
           "close": 128.47, "volume": 52113}]}
```

Rows are in ascending date order, one per trading day. Invariant (enforced since Phase 2 by
CSV validation before ingestion): `0 < low ≤ min(open, close) ≤ max(open, close) ≤ high`,
`volume ≥ 0`. In the synthetic data, `open` equals the previous trading day's `close`.

### Errors (Flask, everything under `/api/v1`)

Always JSON:

```json
{"error": {"code": "TICKER_NOT_FOUND", "message": "Unknown ticker."}}
```

| Situation | HTTP | `code` |
|---|---|---|
| Unknown or malformed ticker | 404 | `TICKER_NOT_FOUND` |
| Unknown path under `/api/v1` | 404 | `NOT_FOUND` |
| Wrong method (e.g. POST) | 405 | `METHOD_NOT_ALLOWED` |

The error message never echoes the requested value. On GitHub Pages a missing static file
returns the host's own 404 page. `js/api.js` turns any non-OK response into an `ApiError`, and
each page shows a Spanish error message.

### `GET /api/v1/metrics/<TICKER>` · `data/api/v1/metrics/<TICKER>.json` (Phase 3)

Price-based risk/return metrics. The ticker is case-insensitive in Flask; an unknown ticker
returns `404 TICKER_NOT_FOUND`. Percent fields end in `_pct`. Definitions are in
[`METHODOLOGY.md`](METHODOLOGY.md). Excerpt (ATW, 2024 synthetic data):

```json
{"ticker": "ATW", "currency": "MAD", "start_date": "2024-01-02", "end_date": "2024-12-31",
 "observations": 246, "daily_returns": 245, "elapsed_intervals": 245,
 "missing_sessions": 0, "period_years": 0.9722,
 "first_close": 545.89, "last_close": 458.53,
 "price_return_pct": -16.0, "annualized_return_pct": null,
 "volatility_annualized_pct": 20.7492,
 "max_drawdown_pct": -20.9634, "max_drawdown_peak_date": "2024-04-24",
 "max_drawdown_trough_date": "2024-12-30", "current_drawdown_pct": -20.7162,
 "best_day_return_pct": 3.4972, "best_day_date": "2024-11-25",
 "worst_day_return_pct": -3.5476, "worst_day_date": "2024-09-09", "positive_days_pct": 48.5714,
 "period_high": 578.98, "period_high_date": "2024-04-25", "period_low": 451.88,
 "period_low_date": "2024-12-30", "highest_close": 578.34, "lowest_close": 457.1,
 "sma_20": 485.203, "sma_50": 493.4454, "sma_200": 527.0155,
 "trend_state": {"state": "bajista", "rule": "Alcista: cierre > SMA50 > SMA200. …", "close": 458.53,
           "sma_50": 493.4454, "sma_200": 527.0155},
 "unavailable": {"annualized_return_pct": "period_under_one_year"},
 "methodology": {"volatility": "sample standard deviation (ddof=1) of daily log returns x sqrt(252); …", …},
 "series": {"dates": […], "daily_return_pct": [null, …], "sma_20": [null, …],
            "sma_50": [null, …], "sma_200": [null, …],
            "cumulative_price_return_pct": [0.0, …, -16.0032]}}
```

- **`null` values** come with a reason in `unavailable`: `insufficient_observations` (for
  example volatility needs ≥ 20 daily returns), `period_under_one_year` (no annualizing under
  252 elapsed intervals), `data_gaps` (a session is missing inside the period, so no
  annualizing), `calendar_not_covered` (the holiday calendar doesn't cover the period), or
  `insufficient_data` (the trend needs SMA 200).
- **Periods:** `observations` counts rows; `daily_returns` counts valid daily returns (none
  across a gap); `elapsed_intervals` counts session-to-session intervals from the first to the
  last valid close, including missing sessions (246 sessions → 245 intervals);
  `missing_sessions` counts the missing sessions (`null` if the calendar doesn't cover the
  period). `period_years` = `elapsed_intervals` / 252.
- **`series`** is aligned with `prices/<TICKER>.rows` (same dates, same order). The first
  `daily_return_pct` and the first k − 1 values of each `sma_k` are `null`, and so are the
  return after a missing session and every SMA window that contains one.
- **`series.cumulative_price_return_pct`** (schema 1.2) is the cumulative price return of each
  date from the first valid close: (closeₜ − first close) / first close × 100, rounded to 4
  decimals. It starts at 0, is `null` where the close is missing, and its last value equals
  `price_return_pct` (which is rounded to 2 decimals). The compare page uses it to put
  companies with very different price levels on one percentage scale.
- **`trend_state`** describes the current price relative to SMA 50 and SMA 200. It is **not a
  forecast**: states `alcista`, `bajista`, `mixta`, `insufficient_data`. It is deliberately not
  called `trend`, so it can't be confused with the deprecated legacy `/api/analysis` `trend`.
- **Price return only:** no dividends, so nothing here is a total return.

### `GET /api/v1/summary` · `data/api/v1/summary.json` (Phase 3)

```json
{"company_count": 7, "median_price_return_pct": 0.9,
 "best_performer": {"ticker": "CIH", "price_return_pct": 28.03},
 "median_volatility_annualized_pct": 19.2516, "median_max_drawdown_pct": -13.7569,
 "definition": "Mediana de la rentabilidad acumulada (solo precio, sin dividendos) …"}
```

`median_price_return_pct` is the median of the companies' cumulative price returns (with an
even count, the mean of the two middle values).

`median_volatility_annualized_pct` and `median_max_drawdown_pct` (schema 1.3) are the medians
of the companies' `volatility_annualized_pct` and `max_drawdown_pct`, computed with the same
rules as `metrics/<TICKER>` (4 decimals); companies whose value is `null` are left out.
The max drawdown is negative: a **more negative** value is a **deeper** fall. The stock page
compares depths (absolute values), never the raw signed numbers.

### Flask configuration (Phase 5, local development only)

Applies to the whole local Flask server: the v1 endpoints above **and** the legacy endpoints
in §2. It has no effect on GitHub Pages, which serves only static files.

| Setting | Behaviour |
|---|---|
| Host | Always `127.0.0.1`; port from `PORT` (default 5000, 1–65535). |
| Debug | Off unless `FLASK_DEBUG` is `1`, `true`, `yes` or `on`. |
| CORS | Applies only to `/api/*` (v1 and legacy). Allowed origins come from `CASABOURSE_CORS_ORIGINS` (comma-separated exact origins; default `http://localhost:8000` and `http://127.0.0.1:8000`). |
| CORS, other origins | A request from an origin not in the list gets no `Access-Control-Allow-Origin` header, so the browser blocks the response. |
| CORS, no `Origin` | Requests without an `Origin` header get no CORS headers. Examples: curl, and a browser's same-origin `GET`/`HEAD` requests (browsers do send `Origin` on other same-origin methods such as `POST`). |
| Invalid configuration | Wildcards, credentials, paths, query strings, fragments, non-http(s) schemes, IPv6 literals and malformed hosts or ports are rejected, as is an invalid `PORT`: the server does not start. |

Variables and examples: [`README.md`](../README.md), *Environment variables*
([`README.es.md`](../README.es.md), *Variables de entorno*).

---

## 2. Legacy endpoints (deprecated, kept temporarily)

> Response shapes kept for backward compatibility (approved decision). The frontend no longer
> uses any of them. Phase 3 changed one value: `/api/analysis` `volatility_pct` (see below).
> Don't build new features on them; they'll be removed in a later approved phase.

Base URL: the local Flask dev server (`cd backend && python3 app.py`, `http://127.0.0.1:5000`,
or the port in `PORT`). Not available on GitHub Pages.
Since Phase 2 the data comes from SQLite (`backend/casabourse.db`, read-only, loaded at
start-up), the same source as v1. Response shapes and field names are unchanged.

### `GET /api/stocks` → 200

Array of one summary per company, ordered by ticker. Spanish field names.

```json
[{"ticker": "ATW", "nombre_empresa": "Attijariwafa Bank", "sector": "Banca",
  "precio_inicial": 545.89, "precio_final": 458.53, "roi": -16.0}, …]
```

Replaced by `GET /api/v1/companies`.

### `GET /api/stock/<ticker>` → 200 | 404

Case-insensitive ticker. 246 daily rows in date order with the raw CSV columns
`fecha, ticker, nombre_empresa, sector, cierre, apertura, maximo, minimo, volumen, fecha_carga`.
Unknown ticker → `404 {"error": "Ticker not found"}` (legacy error format).
Replaced by `GET /api/v1/prices/<TICKER>`.

### `GET /api/analysis/<ticker>` → 200 | 404

```json
{"ticker": "IAM", "moving_avg_20d": 141.89, "volatility_pct": 19.71,
 "roi_2024": 16.2, "prediction_next": 149.36, "trend": "alcista"}
```

| Field | Method | Status |
|---|---|---|
| `moving_avg_20d` | mean of last 20 closes (SMA 20, from the financial service) | correct |
| `volatility_pct` | **since Phase 3:** annualized volatility, sample std (ddof=1) of daily log returns × √252, rounded to 2 decimals. Until Phase 3 it was std of **price levels** / mean × 100 (audit P0-4) | **corrected** |
| `roi_2024` | first → last close **price** return (no dividends) | correct, mislabelled ("ROI") |
| `prediction_next` | last close + straight-line slope | **deprecated, not a forecast.** Not shown in the UI. Kept only for compatibility; absent from v1 |
| `trend` | sign of that slope | **deprecated.** Can contradict the return (Phase 0 data: IAM "alcista" with −1.16%) |

Unknown ticker → `404 {"error": "Ticker not found"}`.
Unknown routes outside `/api/v1` return Flask's default HTML 404.

---

## 3. Remaining future items

| Item | Phase |
|---|---|
| Removing legacy endpoints (including `prediction_next`) | later approved phase |

Implemented in Phase 5 and no longer listed here: debug mode off by default and restricted
CORS (see *Flask configuration* in §1).
