# Casablanca Stock Analyzer

English · [Español](README.es.md)

**CasaBourse** is a financial data dashboard for seven companies listed on the Casablanca Stock
Exchange. It shows prices, returns and risk metrics for 2024 on four pages: market overview,
single-company analysis, company comparison and a watchlist. It is an academic portfolio
project: the data pipeline, the metric definitions, the API contract and the tests matter as
much as the interface.

> **Simulated 2024 data.** The company names are real, but every price is generated: a seeded
> random walk (`fetch_data.py`) from approximate starting prices, on the real 2024 trading
> calendar of the exchange. The prices are **not real market quotes** from the Casablanca Stock
> Exchange, and nothing in this project is investment advice.

## Live demo

> **The published demo still serves the old version.** Until the release in Phase 5.5 is done
> (first switch the GitHub Pages source to GitHub Actions, then merge into `main`; that push
> runs the workflow that publishes the site), the URL below serves the previous version from
> the `main` branch, not the one described in this README.

https://aymanbakhouza.github.io/casablanca-stock-analyzer

To see the current version, run it locally (see [Getting started](#getting-started)).

## What this project demonstrates

- **A data pipeline with validation:** generated CSV → validated, transactional ingest →
  SQLite, checked against the official 2024 holiday calendar of the exchange.
- **Documented financial metrics:** every figure is computed in one Python module
  (`backend/services/financial.py`), with written formulas, conventions and limitations.
- **A versioned API contract:** the same JSON from a local Flask API and from static
  snapshots, so the published site needs no server.
- **A frontend that only displays:** the JavaScript formats and charts values from the API; it
  contains no financial formulas.
- **Testing and CI/CD:** pytest for the backend and data, Node.js for the real frontend
  scripts, and a GitHub Actions workflow that tests, rebuilds the data from scratch, builds
  the site and deploys it to GitHub Pages.

## Screenshots

Screenshots will be added in the release phase. Until then, run the site locally.

<!-- SCREENSHOT market-desktop
     file: docs/images/market-desktop.png (1440 × 900)
     page: index.html, default state, top of the page
     alt: Market page: median cards, 2024 return bars and price chart (simulated data)
-->
<!-- SCREENSHOT stock-desktop
     file: docs/images/stock-desktop.png (1440 × 900)
     page: stock.html?ticker=IAM, price view with SMA 20 and a best-day tooltip
     alt: Stock analysis for Maroc Telecom: KPI groups and price chart (simulated data)
-->
<!-- SCREENSHOT compare-desktop
     file: docs/images/compare-desktop.png (1440 × 900)
     page: compare.html?tickers=ATW,BCP,CIH,IAM, return view
     alt: Comparison of four companies: cumulative price return chart (simulated data)
-->
<!-- SCREENSHOT watchlist-desktop
     file: docs/images/watchlist-desktop.png (1440 × 900)
     page: watchlist.html with two favourites
     alt: Watchlist with two favourite companies (simulated data)
-->
<!-- SCREENSHOT market-mobile
     file: docs/images/market-mobile.png (390 × 844)
     page: index.html at 390 px, cards and return bars
     alt: Market page on a phone (simulated data)
-->

## Features

The interface is in Spanish; the labels below are quoted as they appear on the pages. Every
page shows the simulated-data notice, and dates are day-first (DD/MM/YYYY, or DD/MM on
chart axes).

### Market (`index.html`)

- Summary cards: the median price return, median annualized volatility and median max drawdown
  of the seven companies, and the best and worst 2024 price return (every tied company is named).
- A bar chart of the 2024 price return of every company.
- A price chart for one company at a time, chosen with chips.
- A sortable table of all companies: sector, first and last price, 2024 price return,
  annualized volatility and max drawdown. Max drawdown sorts by depth (see
  [Metrics and methodology](#metrics-and-methodology)).

### Stock analysis (`stock.html`)

- One company per page (`?ticker=IAM`), chosen from a list.
- KPI groups: period return, risk, sessions, and trend with moving averages.
- Volatility and max drawdown placed relative to the median of the seven companies.
- Two chart views, price (MAD) and cumulative price return (%), with SMA 20, 50 and 200
  toggles and markers on the best and worst day.
- «Observaciones»: short factual sentences built from the API values, with no recommendations.
- The daily data table.

### Compare (`compare.html`)

- Two to four companies, chosen with chips. The selection is kept in the link
  (`?tickers=IAM,ATW`), so a comparison can be shared.
- Two chart views: cumulative price return from a common start (every line starts at 0 %),
  useful for companies with very different price levels, and price in MAD. Lines are told
  apart by colour and by marker shape.
- A metrics table with a neutral column for the median of all seven companies.
- Bar charts of price return, annualized volatility and max drawdown, and a short summary of
  the selection that handles ties.

### Watchlist (`watchlist.html`)

- A card per company with its sector, last close and 2024 price return, and a link to its
  analysis. Star the companies to follow.
- Favourites are stored only in this browser (`localStorage`). If the browser does not allow
  it, they are kept in memory while the page stays open, and the page says so.

## Metrics and methodology

Every metric is computed in `backend/services/financial.py` from the daily **close** and
served by the API; the frontend only displays it. Full formulas, edge cases and worked
examples: [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md).

| Metric | Definition | Notes |
|---|---|---|
| Price return | (last close − first close) / first close | Price only: there is no dividend data, so it is never presented as a total return. The UI says «Rentabilidad (precio)» |
| Annualized return | (1 + R)^(252 / n) − 1, only for a complete period of n ≥ 252 daily intervals | Not available for 2024 (see below) |
| Annualized volatility | Sample standard deviation (`ddof = 1`) of daily log returns × √252 | Needs at least 20 daily returns |
| Moving averages | SMA 20, 50 and 200 of the close, with no look-ahead | Empty until the window is full: SMA 200 exists for the last 47 sessions of 2024 only |
| Max drawdown | The largest fall of the close from a previous peak, with peak and trough dates | Negative: −20 % is a deeper fall than −10 % |
| Current drawdown | The same ratio on the last day | 0 when the period ends at its highest close |
| Trend state | Last close compared with SMA 50 and SMA 200 | Describes the current position only; it is not a forecast |
| Best and worst day, up sessions | Largest and smallest daily return, and the share of positive days | With dates |
| Cross-company medians | Median of the seven companies' price return, volatility and max drawdown | Used on Market, Stock analysis and Compare |

**Annualized return: why it is not shown.** 2024 has 246 trading sessions, so each company
has 245 daily intervals, fewer than the 252 of a full year. Scaling part of a year up to a full
year exaggerates the result, so the API returns `null` with a reason
(`period_under_one_year`), and the pages show that reason instead of a figure.

**Volatility.** It uses daily log returns, which add up over time. Annualizing with √252
assumes independent, identically distributed returns and follows the usual 252-day market
convention. The exchange actually had 246 sessions in 2024; using 246 would lower every
volatility by a factor of about 0.988.

**Drawdown depth.** Drawdowns are negative, so comparisons use the depth |D|: one drawdown is
deeper than another when its |D| is larger. The Market table sorts by depth, and the stock page
says whether a company's drawdown is deeper or shallower than the median.

**No Sharpe ratio.** A Sharpe ratio needs a risk-free rate for the Moroccan dirham (for
example 2024 Treasury bill yields), which this project does not have. Using 0 % would overstate
risk-adjusted performance, so it is left out until a sourced series exists.

**Medians are a position, not a rating.** Above or below the median places a company among
seven simulated companies only. It is not a risk rating or a recommendation.

## Data

| Ticker | Company | Sector |
|---|---|---|
| ATW | Attijariwafa Bank | Banking |
| BCP | Banque Centrale Populaire | Banking |
| CIH | CIH Bank | Banking |
| IAM | Maroc Telecom | Telecommunications |
| LBV | Label Vie | Retail |
| MNG | Managem | Mining |
| TQM | Taqa Morocco | Energy |

- **Period:** 02/01/2024 to 31/12/2024, 246 trading sessions.
- **Calendar:** weekdays minus the exchange holidays published by the Bourse de Casablanca
  (notice AV-2024-035), stored in `data/calendar/`.
- **Generation:** each day opens at the previous close and moves by a normally distributed
  random return (standard deviation 1.2 %), with a fixed seed, so the data is reproducible.
  High, low and volume are generated too. Details: [`docs/DATA_PIPELINE.md`](docs/DATA_PIPELINE.md).
- The API labels the data as synthetic, and every page says so.

## Architecture

```mermaid
flowchart LR
  cal["Exchange holiday calendar"] --> gen["fetch_data.py: seeded generator"]
  gen --> csv["data/stocks.csv (input only)"]
  csv --> ingest["scripts/db.py: validate and ingest"]
  ingest --> db[("SQLite: backend/casabourse.db")]
  db --> fin["repository.py and services/financial.py"]
  fin --> flask["Flask /api/v1 (local development only)"]
  fin --> export["scripts/export_static_api.py"]
  export --> json["data/api/v1/*.json"]
  json --> fe["HTML, CSS, JavaScript, Chart.js"]
  flask -.->|"optional, local"| fe
  fe --> build["scripts/build_site.py (CI)"]
  build --> pages["GitHub Pages: 29 static files"]
```

- **Published site (static):** the pages read the JSON snapshots in `data/api/v1/` through
  `js/api.js`. GitHub Pages serves only static files; there is no server.
- **Local development (Flask):** `backend/app.py` serves the same contract at `/api/v1`, from
  the same SQLite database and the same calculation code. It is never deployed.
- **One source for every figure:** Flask and the static export both use
  `backend/services/financial.py`, and a check fails if the snapshots are out of date.

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | HTML5, CSS3, JavaScript (no framework), Chart.js 4.6.3 |
| Backend (local) | Python 3.11, Flask, flask-cors |
| Data | SQLite, pandas, numpy |
| Tests | pytest, Node.js 24 for the frontend scripts |
| CI and hosting | GitHub Actions, GitHub Pages |

## Getting started

### Requirements

| Tool | Version | Notes |
|---|---|---|
| Python | **3.11** | The version CI tests. numpy 2.4 needs 3.11 or later; other versions are not tested. |
| Node.js | **24** | Only for the frontend tests. Optional locally (without Node they are skipped); required in CI. |

### Installation

```bash
git clone https://github.com/AymanBakhouza/casablanca-stock-analyzer.git
cd casablanca-stock-analyzer
python3.11 -m venv venv && source venv/bin/activate
python -m pip install -r requirements-dev.txt -c constraints.txt
```

`requirements*.txt` list *what* is installed; `constraints.txt` pins the exact version of every
package, indirect dependencies included, so local and CI use the same environment.

### Run the static site

The frontend needs no application server: it reads the JSON snapshots in `data/api/v1/`. Serve
it from the project root (opening the `.html` files with `file://` does not work):

```bash
python3 -m http.server 8000   # http://localhost:8000
```

### Local Flask API

> **Flask is for local development only.** The published site does not use it: it reads the
> static snapshots. The server listens only on `127.0.0.1`, and debug mode is off by default.

```bash
cd backend
python3 app.py                    # http://127.0.0.1:5000
```

#### Environment variables

| Variable | Default | Use |
|---|---|---|
| `CASABOURSE_DB` | `backend/casabourse.db` | SQLite file the application reads (used by tests and tools). |
| `FLASK_DEBUG` | off | `1`, `true`, `yes` or `on` turn on the debugger and auto-reload. Never outside your own machine. |
| `PORT` | `5000` | Port for `python3 app.py` (1–65535). The host is always `127.0.0.1`. |
| `CASABOURSE_CORS_ORIGINS` | `http://localhost:8000,http://127.0.0.1:8000` | Comma-separated origins allowed to call `/api/*` from a browser. |

`CASABOURSE_CORS_ORIGINS` accepts exact origins only (`scheme://host[:port]`, http or https).
Wildcards (`*`), paths, credentials, `?`/`#`, IPv6 literals and invalid ports are rejected, and
Flask does not start with an invalid value. CORS applies only to `/api/*`.

```bash
PORT=5050 CASABOURSE_CORS_ORIGINS=http://localhost:3000 python3 app.py
```

### Use the Flask API from the frontend

Flask does not serve the HTML pages. Start Flask and the static server, then add this line
temporarily, before `<script src="js/api.js">`, in the page you want to test:

```html
<script>window.CASABOURSE_API = 'http://127.0.0.1:5000/api/v1';</script>
```

Do not commit it: there is no Flask server on GitHub Pages. The browser can call Flask only from
an allowed origin; the defaults are exactly the static server above. For another port or
origin, set `CASABOURSE_CORS_ORIGINS`.

## Data pipeline

`data/stocks.csv` is only the input. The application reads SQLite (`backend/casabourse.db`).

```bash
python3 fetch_data.py                          # regenerate the simulated data (fixed seed)
python3 scripts/db.py init                     # migrate the schema and import the CSV (validated, one transaction)
python3 scripts/db.py status                   # schema version and row counts
python3 scripts/export_static_api.py           # rewrite data/api/v1/ from SQLite
python3 scripts/export_static_api.py --check   # check the snapshots are up to date
```

Details: [`docs/DATA_PIPELINE.md`](docs/DATA_PIPELINE.md).

## Tests and data validation

```bash
python -m pytest                                             # full suite
CASABOURSE_REQUIRE_NODE=1 python -m pytest                   # as in CI: frontend tests fail instead of being skipped
python3 scripts/validate_data.py --db backend/casabourse.db  # data quality report (read-only)
python3 scripts/build_site.py --out ../site-check            # assemble and verify the Pages site
```

- **Backend and data:** the financial formulas against worked examples, the API contract, the
  ingest, the calendar and the static snapshots.
- **Frontend:** the real page scripts run in Node against the real snapshots, and check that
  every figure shown is the API value, as well as empty, error and keyboard states.
- **Documentation:** both READMEs are tested: the two languages must keep the same sections,
  commands and links, and the facts they state (versions, defaults, sessions, companies,
  published files) are read from their sources.

Without Node the frontend tests are **skipped** locally; with `CASABOURSE_REQUIRE_NODE=1` (as CI
runs them) they **fail** instead. `--out` must be a new or empty folder outside the repository.

## Deployment

One GitHub Actions workflow (`.github/workflows/ci.yml`) tests and publishes:

1. **`test`**: on every push, pull request or manual run: the test suite with Node required,
   the snapshot check, data validation and a full rebuild from scratch.
2. **`build-site`**: assembles the site from the frontend files only and verifies it.
3. **`deploy`**: only on a push or manual run on `main`, and only if both jobs above pass. It is
   the only job with write permission (Pages).

**What Pages publishes:** the 4 `.html` pages, `css/`, `js/` and `data/api/v1/`: 29 files in
all. Nothing else: not `backend/` (including the database), `data/stocks.csv`, `scripts/`,
`tests/`, `docs/` or these READMEs. *Not published* does not mean *private*: the repository is
public and all its files can be seen on GitHub; they are just not part of the website.

- Changes on other branches appear only after they are merged into `main`.
- CI does not regenerate the snapshots, but it **fails** if they are out of date.
- Chart.js is loaded from jsDelivr, pinned to version 4.6.3 with an integrity hash (SRI).
  Without access to jsDelivr the charts do not show; the rest of the page does.
- Pages caches files for a few minutes. Just after a release a browser may mix old HTML with new
  JavaScript; reloading the page fixes it.

Release checklist, dependency updates and SHA-pinned actions:
[`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).

## API

Contract v1 (schema 1.3), the same from Flask and from the static files. Full contract:
[`docs/API_CONTRACT.md`](docs/API_CONTRACT.md).

| Endpoint (Flask, local) | Static snapshot (published) |
|---|---|
| `GET /api/v1/meta` | `data/api/v1/meta.json` |
| `GET /api/v1/companies` | `data/api/v1/companies.json` |
| `GET /api/v1/prices/<TICKER>` | `data/api/v1/prices/<TICKER>.json` |
| `GET /api/v1/metrics/<TICKER>` | `data/api/v1/metrics/<TICKER>.json` |
| `GET /api/v1/summary` | `data/api/v1/summary.json` |

Flask errors under `/api/v1` are JSON: `{"error": {"code": "TICKER_NOT_FOUND", "message": "..."}}`.
The legacy endpoints `GET /api/stocks`, `GET /api/stock/<ticker>` and `GET /api/analysis/<ticker>`
are deprecated and kept temporarily for compatibility; see *Legacy endpoints* in the contract.

## Project structure

```
casablanca-stock-analyzer/
├── .github/workflows/ci.yml   # CI (tests and data checks) and deployment to GitHub Pages
├── index.html / stock.html / compare.html / watchlist.html
├── css/
│   ├── style.css       # design system and shared styles
│   └── stock.css       # stock page
├── js/
│   ├── api.js          # data access (API contract v1)
│   ├── common.js       # shared presentation (formats, colours, chart theme)
│   ├── main.js         # Market
│   ├── stock.js        # Stock analysis
│   ├── compare.js      # Compare
│   └── watchlist.js    # Watchlist
├── data/
│   ├── stocks.csv      # simulated data (ingest input)
│   ├── calendar/       # exchange holiday calendar
│   └── api/v1/         # static JSON snapshots
├── backend/
│   ├── app.py          # Flask: API v1 and legacy endpoints
│   ├── paths.py / database.py / ingest.py / repository.py / market_calendar.py
│   ├── services/financial.py   # financial calculations (single source)
│   ├── models/contract.py
│   ├── routes/api_v1.py
│   └── casabourse.db   # application data source (schema v2)
├── scripts/
│   ├── db.py           # migrations and ingest
│   ├── export_static_api.py
│   ├── build_site.py   # assembles and verifies the GitHub Pages site
│   └── validate_data.py
├── tests/
├── docs/               # API contract, data pipeline, methodology, deployment, baseline
├── fetch_data.py       # generates the simulated data
├── requirements.txt / requirements-dev.txt
├── constraints.txt     # exact versions of every dependency
├── pytest.ini
├── README.md           # English
└── README.es.md        # Spanish
```

## Limitations

- **Simulated prices:** real company names with generated prices. No conclusion about the real
  companies or the real market can be drawn from them.
- **One year only:** every metric covers 2024, so the annualized return is not available and
  drawdowns depend on that window.
- **Price return only:** dividends, fees, taxes and liquidity are not taken into account.
- **Statistical assumptions:** volatility assumes independent returns and the 252-day
  convention.
- **External library:** the charts need the jsDelivr CDN.
- **Live demo:** it serves the old version until Phase 5.5.
- **Not investment advice:** the observations and comparisons describe simulated data only.

## Roadmap

- **Phase 5.5:** switch the Pages source to GitHub Actions and merge into `main`, so the live
  demo serves this version.
- **Release:** final QA and screenshots.
- **Possible later work:** a licensed source of real prices, dividend data for total return,
  and a sourced risk-free rate for a Sharpe ratio.

## Documentation

| Document | Content |
|---|---|
| [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md) | Formulas, conventions, missing data and limitations of every metric |
| [`docs/DATA_PIPELINE.md`](docs/DATA_PIPELINE.md) | Data generation, holiday calendar, database schema, migrations and ingest |
| [`docs/API_CONTRACT.md`](docs/API_CONTRACT.md) | API v1 and legacy endpoints |
| [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) | CI, what is published, release checklist and maintenance |
| [`docs/BASELINE.md`](docs/BASELINE.md) | Phase 0 snapshot of the original project (historical) |

## Author

**Ayman Bakhouza**\
Higher Vocational Training in Web Application Development (DAW)\
ITP Granada · 2026
