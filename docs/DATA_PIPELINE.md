# Data pipeline (Phase 2)

```
fetch_data.py ──► data/stocks.csv ──► scripts/db.py ingest ──► backend/casabourse.db ──┬─► Flask  /api/v1/* and legacy /api/*
 (synthetic)        (input only)       (validate → UPSERT,        (single source of      └─► scripts/export_static_api.py
                                        one transaction)            truth, read-only)          ──► data/api/v1/*.json
```

* **CSV is the input source.** Nothing in the application reads it at run time.
* **SQLite is the application's data source.** `backend/repository.py` is the only reader;
  the Flask app (legacy and v1 endpoints) and the static export both use it, so they always
  serve the same data. The database is opened read-only and must be at the latest schema.
* All paths are resolved with `pathlib` from the project files (`backend/paths.py`), never
  from the current working directory. `CASABOURSE_DB` can point to another database file.

> No frontend page reads `data/stocks.csv`. Since Phase 3 every page reads the API v1 contract
> (`data/api/v1/*.json`, or Flask `/api/v1`) through `js/api.js`.

## Commands

```bash
python fetch_data.py                   # regenerate data/stocks.csv (synthetic, seed 42)
python scripts/validate_data.py        # validate the CSV (read-only)
python scripts/db.py init              # migrate + ingest (creates the DB if missing)
python scripts/db.py migrate           # apply pending schema migrations (backs up first)
python scripts/db.py ingest            # validate CSV, then UPSERT it in one transaction
python scripts/db.py ingest --prune    # DESTRUCTIVE: also delete DB rows absent from the CSV
python scripts/db.py status            # schema version and row counts
python scripts/export_static_api.py    # rewrite data/api/v1/*.json from SQLite
```

## Synthetic data methodology

The data is **simulated**. It is not market data from the Bourse de Casablanca and must never
be presented as such (the API labels it `"type": "synthetic"`).

For each company, with a fixed seed (`numpy.random.default_rng(42)`):

| Field | Rule |
|---|---|
| Trading days | Monday–Friday minus the holidays in the calendar below |
| Open(t) | Close(t−1), the previous **trading** day's close (no overnight gap). Day 1 opens at the base price |
| Close(t) | Open(t) × (1 + r), r ~ Normal(0, 1.2 %) |
| High(t) | max(Open, Close) × (1 + \|u\|), u ~ Normal(0, 0.6 %) |
| Low(t) | min(Open, Close) × (1 − \|w\|), w ~ Normal(0, 0.6 %) |
| Volume | integer, Uniform[10 000, 500 000) |

Prices are rounded to 2 decimals. Because High and Low are computed from the rounded Open and
Close, rounding can't break **High ≥ max(Open, Close)**, **Low ≤ min(Open, Close)** and
**High ≥ Low**. `fetch_data.generate` asserts this for every row.
`fecha_carga` is the generation date (`--generated-on`).

The previous generator (until Phase 1) drew Open/High/Low independently around the close,
which produced 481 OHLC violations, and it ignored holidays.

## Exchange holiday calendar

`data/calendar/casablanca_exchange_holidays.json`, loaded by `backend/market_calendar.py`.

* **Fixed** public holidays apply to every year (Amazigh New Year since 2024).
* **Movable** (lunar) holidays are listed per year, each year with its official source.

**2024 source:** Bourse de Casablanca, notice **AV-2024-035** (*jours non ouvrés*), published
**8 April 2024**; the file records it as `"status": "verified"`.

| Holiday | 2024 dates | Note |
|---|---|---|
| Eid al-Fitr | 10, 11 and 12 April | 3 days per the notice |
| Eid al-Adha | 17 and 18 June | |
| Islamic New Year 1446 | Sunday 7 July | The notice gave 7 July, movable by one day. The Ministry of Habous announced on 6 July 2024 that 1 Muharram 1446 was **Sunday 7 July**, so there was no weekday closure. **Monday 8 July 2024 was a trading session.** |
| Mawlid | 16 and 17 September | |
* The generator refuses to produce data for a year whose movable holidays are not listed.
* The validator warns about rows on a fixed holiday (`fixed_public_holiday`) or a movable one
  (`exchange_holiday`).

2024: 262 weekdays − 9 fixed holidays on weekdays − 7 movable holidays on weekdays
(10, 11, 12 Apr; 17, 18 Jun; 16, 17 Sep) = **246 trading days**.

Weekday holidays removed in 2024 (16): 1 Jan, 11 Jan, 10 Apr, 11 Apr, 12 Apr, 1 May, 17 Jun,
18 Jun, 30 Jul, 14 Aug, 20 Aug, 21 Aug, 16 Sep, 17 Sep, 6 Nov, 18 Nov. (14 January fell on a
Sunday, and so did 7 July.)

## Database schema (v2)

| Table | Key constraints |
|---|---|
| `companies` | `ticker` UNIQUE NOT NULL (A–Z/0–9, 1–10 chars); `nombre`, `sector` NOT NULL |
| `prices` | **UNIQUE(ticker, fecha)**; FK `ticker → companies(ticker)` (ON DELETE RESTRICT); valid ISO `fecha`; prices > 0; `volumen ≥ 0`; `maximo ≥ minimo`; index on `fecha` |
| `ingestion_runs` | one audit row per successful ingestion (source file relative path, SHA-256, counts) |
| `schema_migrations` | applied migrations; `PRAGMA user_version` mirrors the latest |

The full OHLC rule (High ≥ Open/Close ≥ Low) is enforced by validating the CSV before
ingestion, not by a table CHECK. That keeps migration v2 able to preserve legacy rows unchanged.

## Migrations

`backend/database.py`. Each migration runs in one `BEGIN IMMEDIATE … COMMIT` transaction and
is applied completely or not at all. `scripts/db.py migrate` first copies the database with
the SQLite backup API to `backend/backups/` (git-ignored).

| Version | Name | Change |
|---|---|---|
| 1 | `legacy_baseline` | The original tables. A database created by the pre-Phase-2 `app.py` is detected as v1 and recorded as "adopted". |
| 2 | `integrity_constraints` | Rebuilds `companies` and `prices` with the constraints above, adds `fecha_carga`, `idx_prices_fecha` and `ingestion_runs`. Every row is copied with its id; the copy is compared row by row. It **aborts without changes** on duplicate `(ticker, fecha)`, orphan tickers or NULLs, so a person decides what to do with them. |

## Ingestion

`backend/ingest.py`:

1. Validate the whole CSV (`scripts/validate_data.py`). Any error: abort, the database is not opened for writing.
2. In one transaction: UPSERT companies, then `INSERT … ON CONFLICT(ticker, fecha) DO UPDATE` changed prices.
   With `--prune`, delete price rows not in the CSV (and companies left without prices).
3. Post-check the row count, write the `ingestion_runs` row, then COMMIT. Any exception: ROLLBACK.

Re-ingesting the same file changes nothing (`unchanged = rows in source`).

## Continuous integration (Phase 5)

Every push and pull request runs the whole pipeline again in GitHub Actions
(`.github/workflows/ci.yml`, job `test`), without writing to the repository:

1. `scripts/export_static_api.py --check`: the committed snapshots match the committed database.
2. `scripts/validate_data.py --db backend/casabourse.db`: the database passes validation.
3. Rebuild from scratch in a temporary folder (`$RUNNER_TEMP`):
   * `fetch_data.py --generated-on <date>`, with the date read from `data/api/v1/meta.json`
     (`data_generated_on`), never hard-coded;
   * `cmp` with `data/stocks.csv`: the regenerated CSV must be **byte-identical**;
   * `scripts/db.py --db <temp> init --csv <temp> --no-backup`: a new database from that CSV;
   * `scripts/export_static_api.py --check --db <temp>`: it must produce the same JSON.
4. The working tree must still be clean, ignored files included.

So a change to the generator, the CSV, the database or the export that is not committed
consistently fails CI, and nothing is deployed. CI never regenerates or commits data: that
stays a manual step with the commands above. Deployment: [`DEPLOYMENT.md`](DEPLOYMENT.md).
