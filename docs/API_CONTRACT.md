# API Contract

This document has two clearly separated parts:

1. **Current behaviour (recorded, Phase 0)** — what `backend/app.py` returns today,
   including known defects. Enforced by `tests/test_api_current.py` and the snapshots in
   `tests/snapshots/api_current/`. This is a record, not an endorsement.
2. **Future contract v1 (DRAFT — needs approval in Phase 1)** — the single JSON contract
   that both the Flask development API and the static GitHub Pages snapshots must serve.
   Encoded as strict-xfail tests in `tests/test_api_contract_future.py`.

---

## 1. Current behaviour (recorded)

Base URL: `http://127.0.0.1:5000` (Flask dev server, `debug=True`, CORS open to all origins).
All data comes from `data/stocks.csv` loaded at import time. SQLite is not read.

### `GET /api/stocks` → 200

Array of one summary per company, ordered by ticker (ATW, BCP, CIH, IAM, LBV, MNG, TQM).
Single-line JSON body.

```json
[{"ticker": "ATW", "nombre_empresa": "Attijariwafa Bank", "sector": "Banca",
  "precio_inicial": 547.87, "precio_final": 755.34, "roi": 37.87}, …]
```

| Field | Meaning |
|---|---|
| `precio_inicial` / `precio_final` | first / last **close** in the CSV |
| `roi` | price return in %, 2 decimals (no dividends) |

Known defect: `js/main.js` expects daily rows and parses this body as CSV → zero rows (audit P0-1/P0-2).

### `GET /api/stock/<ticker>` → 200 | 404

Case-insensitive ticker. Array of 262 daily rows in date order, all CSV columns:
`fecha, ticker, nombre_empresa, sector, cierre, apertura, maximo, minimo, volumen, fecha_carga`.
Not used by the frontend. Unknown ticker → `404 {"error": "Ticker not found"}`.

### `GET /api/analysis/<ticker>` → 200 | 404

```json
{"ticker": "IAM", "moving_avg_20d": 125.73, "volatility_pct": 5.66,
 "roi_2024": -1.16, "prediction_next": 127.27, "trend": "alcista"}
```

| Field | Current method | Status |
|---|---|---|
| `moving_avg_20d` | mean of last 20 closes | correct |
| `volatility_pct` | population std of **prices** / mean × 100 | **wrong** (P0-4) |
| `roi_2024` | first→last close price return | correct, mislabelled |
| `prediction_next` | last close + OLS slope over all closes | **approved for removal** |
| `trend` | sign of that slope | contradicts return for IAM (P1-3) |

Not used by the frontend. Unknown ticker → `404 {"error": "Ticker not found"}`.
Unknown routes return Flask's default HTML 404.

---

## 2. Future contract v1 (DRAFT)

> Status: **proposal for approval in Phase 1.** Nothing below is implemented yet.

### Principles

- **One contract, two transports.** Flask serves `GET /api/v1/<path>`; the static build serves
  the identical body at `data/api/v1/<path>.json` for GitHub Pages.
  Example: `/api/v1/prices/IAM` ⇔ `data/api/v1/prices/IAM.json`.
- **Source-agnostic, English snake_case fields**, so a licensed real data source can later be
  plugged in behind the same contract without frontend changes.
- **Provenance is mandatory.** Every payload can be traced to `meta.data_source`; while data is
  synthetic, `data_source.type` is `"synthetic"` and the UI must display the label.
- **No prediction or forecasting fields** (approved decision 3).
- All metrics are computed once, in Python. The frontend only renders.

### `meta` — `GET /api/v1/meta`

```json
{
  "schema_version": "1.0",
  "data_source": {"type": "synthetic", "label": "Datos simulados", "description": "…"},
  "generated_at": "2026-12-07T12:00:00Z",
  "currency": "MAD",
  "tickers": ["ATW", "BCP", "CIH", "IAM", "LBV", "MNG", "TQM"],
  "date_range": {"start": "2024-01-01", "end": "2024-12-31"}
}
```

### `companies` — `GET /api/v1/companies`

```json
[{"ticker": "ATW", "name": "Attijariwafa Bank", "sector": "Banca",
  "first_date": "2024-01-01", "last_date": "2024-12-31",
  "first_close": 547.87, "last_close": 755.34, "price_return_pct": 37.87}]
```

### `prices` — `GET /api/v1/prices/<TICKER>`

```json
{"ticker": "IAM", "currency": "MAD",
 "rows": [{"date": "2024-01-02", "open": 0.0, "high": 0.0, "low": 0.0, "close": 0.0, "volume": 0}]}
```

Rows in ascending date order; every row satisfies
`0 < low ≤ min(open, close) ≤ max(open, close) ≤ high` and `volume ≥ 0`
(enforced by `scripts/validate_data.py`).

### `metrics` — `GET /api/v1/metrics/<TICKER>`

```json
{"ticker": "IAM", "as_of": "2024-12-31",
 "price_return_pct": -1.16,
 "sma_20": 125.73,
 "volatility_annualized_pct": 18.52,
 "period_high": 0.0, "period_low": 0.0,
 "methodology": {
   "price_return": "last_close / first_close - 1, dividends excluded",
   "volatility": "sample std of daily log returns × sqrt(252)",
   "period_high_low": "max(high) / min(low) over the period"}}
```

### Errors

```json
{"error": {"code": "TICKER_NOT_FOUND", "message": "Unknown ticker: XYZ"}}
```

HTTP 404 for unknown tickers or routes under `/api/v1`, always JSON.

### Open questions for Phase 1 approval

1. English field names (proposed) vs keeping the current Spanish names.
2. Whether `prices` and `metrics` are merged into one per-ticker file for the static build.
3. Whether legacy `/api/stocks`, `/api/stock/<t>`, `/api/analysis/<t>` are kept temporarily.
