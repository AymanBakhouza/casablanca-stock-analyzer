# API Contract

| Part | Status | Enforced by |
|---|---|---|
| §1 Contract **v1** (`/api/v1`, `data/api/v1/*.json`) | **Implemented in Phase 1** (meta, companies, prices, errors). `metrics` scheduled for Phase 3 | `tests/test_phase1_api_v1.py` |
| §2 **Legacy** endpoints (`/api/stocks`, `/api/stock/<t>`, `/api/analysis/<t>`) | **Deprecated**, kept unchanged temporarily for backward compatibility | `tests/test_api_current.py` + snapshots in `tests/snapshots/api_current/` |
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
- **Source-agnostic English snake_case fields**, so a licensed data source can later be mapped
  onto the same contract without frontend changes.
- **Provenance is explicit.** `meta.data_source.type` is `"synthetic"` while data is simulated,
  and the UI shows a "Datos simulados" notice on every page.
- **No prediction or forecasting fields.**
- Calculations reuse the existing methodology unchanged (Phase 1 does not change methodology).

### `GET /api/v1/meta` · `data/api/v1/meta.json`

```json
{
  "schema_version": "1.0",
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
**Known gap:** the current synthetic data violates the OHLC part in 481 rows (audit P0-5).
Values are served as stored until the generator is fixed in Phase 2.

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

### `metrics` (scheduled for Phase 3)

A per-ticker metrics document (`price_return_pct`, `sma_20`, `volatility_annualized_pct`,
period high/low, methodology notes) is part of the target contract. It isn't served yet
because correcting the volatility methodology is Phase 3 work. Until then the stock page keeps
computing its KPIs client-side, unchanged.

---

## 2. Legacy endpoints (deprecated, kept temporarily)

> Kept **unchanged** for backward compatibility (approved decision). The frontend no longer
> uses any of them. Don't build new features on them; they'll be removed in a later approved phase.

Base URL: the local Flask dev server (`cd backend && python3 app.py`, port 5000).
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
{"ticker": "IAM", "moving_avg_20d": 141.89, "volatility_pct": 5.9,
 "roi_2024": 16.2, "prediction_next": 149.36, "trend": "alcista"}
```

| Field | Method | Status |
|---|---|---|
| `moving_avg_20d` | mean of last 20 closes | correct |
| `volatility_pct` | population std of **prices** / mean × 100 | **incorrect methodology** (audit P0-4, Phase 3) |
| `roi_2024` | first → last close price return | correct, mislabelled |
| `prediction_next` | last close + straight-line slope | **deprecated, not a forecast.** Not shown in the UI. Kept only for compatibility; absent from v1 |
| `trend` | sign of that slope | **deprecated.** Can contradict the return (Phase 0 data: IAM "alcista" with −1.16%) |

Unknown ticker → `404 {"error": "Ticker not found"}`.
Unknown routes outside `/api/v1` return Flask's default HTML 404.

---

## 3. Remaining future items

| Item | Phase |
|---|---|
| `metrics` document with annualized log-return volatility | 3 |
| Synthetic data satisfying the OHLC invariant | 2 |
| Removing legacy endpoints (including `prediction_next`) | later approved phase |
| Debug mode off by default, restricted CORS | 5 |
