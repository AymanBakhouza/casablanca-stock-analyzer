"""API contract v1: builds every v1 payload from the price DataFrame.

Single source of truth for the JSON served by Flask (/api/v1/...) and for the
static snapshots written by scripts/export_static_api.py (data/api/v1/...).
See docs/API_CONTRACT.md §2.

The input DataFrame comes from SQLite via backend/repository.py and keeps the
column names of data/stocks.csv (Spanish names). Output field names are English and source-agnostic, so a licensed
data source can later be mapped onto the same contract.

Every financial figure comes from services/financial.py (Phase 3); this module only
selects the data, rounds and shapes the documents. Methodology: docs/METHODOLOGY.md.
"""
from __future__ import annotations

import re
from datetime import date

from market_calendar import default_calendar
from services import financial as fin

# 1.1 (Phase 3): adds metrics/<TICKER> and summary documents.
# 1.2 (Phase 4): adds metrics/<TICKER> → series.cumulative_price_return_pct (additive).
# 1.3 (Phase 6.3): adds summary → median_volatility_annualized_pct and median_max_drawdown_pct (additive).
SCHEMA_VERSION = "1.3"
CURRENCY = "MAD"
TICKER_PATTERN = re.compile(r"^[A-Z0-9]{1,10}$")

DATA_SOURCE = {
    "type": "synthetic",
    "label": "Datos simulados",
    "description": (
        "Precios generados artificialmente (paseo aleatorio) con fines académicos. "
        "No son cotizaciones reales de la Bolsa de Casablanca."
    ),
}


def _num(value) -> float:
    return float(value)


def _sorted(df):
    return df.sort_values(["ticker", "fecha"], kind="stable")


def tickers(df) -> list[str]:
    return sorted(str(t) for t in df["ticker"].unique())


def normalize_ticker(raw: str, df) -> str | None:
    """Upper-case and validate a ticker; return None if unknown or malformed."""
    candidate = (raw or "").strip().upper()
    if not TICKER_PATTERN.match(candidate):
        return None
    return candidate if candidate in set(tickers(df)) else None


def meta(df) -> dict:
    dates = sorted(str(d) for d in df["fecha"].unique())
    generated = (sorted(str(d) for d in df["fecha_carga"].dropna().unique())
                 if "fecha_carga" in df else [])
    return {
        "schema_version": SCHEMA_VERSION,
        "data_source": dict(DATA_SOURCE),
        "data_generated_on": generated[-1] if generated else None,
        "currency": CURRENCY,
        "tickers": tickers(df),
        "date_range": {"start": dates[0], "end": dates[-1]},
    }


def companies(df) -> list[dict]:
    out = []
    for ticker, group in _sorted(df).groupby("ticker", sort=True):
        first, last = group.iloc[0], group.iloc[-1]
        first_close, last_close = _num(first["cierre"]), _num(last["cierre"])
        out.append({
            "ticker": str(ticker),
            "name": str(first["nombre_empresa"]),
            "sector": str(first["sector"]),
            "first_date": str(first["fecha"]),
            "last_date": str(last["fecha"]),
            "first_close": first_close,
            "last_close": last_close,
            "price_return_pct": _pct2(fin.cumulative_price_return([first_close, last_close])),
        })
    return out


# ── Rounding (presentation only; calculations use full precision) ────────────

def _pct2(x):
    """Percent with 2 decimals: the existing precision of price_return_pct."""
    return None if x is None else round(x * 100, 2)


def _pct4(x):
    return None if x is None else round(x * 100, 4)


def _price4(x):
    return None if x is None else round(x, 4)


METHODOLOGY = {
    "price_type": "close",
    "price_return": "(last_close - first_close) / first_close over the first and last valid "
                    "closes; missing closes in between do not affect it; price return only, "
                    "dividends not included (not a total return)",
    "daily_return": "simple: P_t / P_(t-1) - 1; log: ln(P_t / P_(t-1)); never across a missing day",
    "cumulative_price_return_series": "(close_t - first_close) / first_close for every date, "
                                      "from the first valid close; null where the close is "
                                      "missing; the last value equals price_return",
    "annualized_return": "(1 + price_return)^(252 / n) - 1 with n = elapsed session intervals "
                         "(exchange calendar); null when any session is missing (data_gaps), "
                         "when the calendar does not cover the period (calendar_not_covered) "
                         "or when n < 252 (period_under_one_year)",
    "volatility": "sample standard deviation (ddof=1) of daily log returns x sqrt(252); "
                  "null when fewer than 20 daily returns",
    "trading_days_per_year": fin.TRADING_DAYS_PER_YEAR,
    "min_returns_for_volatility": fin.MIN_RETURNS_FOR_VOLATILITY,
    "min_returns_for_annualized_return": fin.MIN_RETURNS_FOR_ANNUALIZED_RETURN,
    "sma": "mean of the latest k closes up to and including the day (k = 20, 50, 200); null "
           "until k closes exist",
    "max_drawdown": "min over t of P_t / max(P_0..P_t) - 1, on closes",
    "trend_state": fin.TREND_RULE,
    "documentation": "docs/METHODOLOGY.md",
}


def _round4(value):
    return None if value is None else round(value, 4)


def on_session_calendar(dates: list[str], closes: list) -> tuple[list[str], list, bool]:
    """Place the closes on the exchange's trading sessions between the first and last row.

    A session with no row becomes a missing close (None), so the financial rules see it as
    a gap: no daily return across it, no SMA window over it, no annualization. Rows on
    non-session days are kept as they are. Returns (dates, closes, calendar_covered); when
    the holiday calendar does not cover the years, the rows are returned unchanged.
    """
    if len(dates) < 2:
        return dates, closes, True
    try:
        sessions = default_calendar().trading_days(date.fromisoformat(dates[0]),
                                                   date.fromisoformat(dates[-1]))
    except ValueError:
        return dates, closes, False
    by_date = dict(zip(dates, closes))
    full = sorted(set(dates) | {d.isoformat() for d in sessions})
    return full, [by_date.get(d) for d in full], True


def metrics(df, ticker: str) -> dict:
    """Price-based risk/return metrics for one (already normalized) ticker."""
    group = _sorted(df[df["ticker"] == ticker])
    dates = [str(d) for d in group["fecha"]]
    closes = [_num(c) for c in group["cierre"]]
    highs = [_num(h) for h in group["maximo"]]
    lows = [_num(l) for l in group["minimo"]]

    unavailable: dict[str, str] = {}
    # Calculations run on the full session calendar (missing sessions = None); the
    # per-day series are then reported for the rows that exist, aligned with prices/.
    cal_dates, cal_closes, covered = on_session_calendar(dates, closes)
    row_index = {d: i for i, d in enumerate(cal_dates)}
    rows = [row_index[d] for d in dates]

    def track(field, value, reason):
        if value is None and reason:
            unavailable[field] = reason
        return value

    ann_ret, ann_ret_reason = fin.annualized_return(cal_closes, 0 if covered else None)
    vol, vol_reason = fin.annualized_volatility(cal_closes)
    dd = fin.max_drawdown(cal_dates, cal_closes)
    bw = fin.best_worst_day(cal_dates, cal_closes)
    tr = fin.trend(cal_closes)
    smas = {k: [series[i] for i in rows]
            for k, series in ((k, fin.sma(cal_closes, k)) for k in fin.SMA_WINDOWS)}
    all_daily = fin.simple_returns(cal_closes)
    daily = [all_daily[i] for i in rows]
    all_cumulative = fin.cumulative_price_return_series(cal_closes)
    cumulative = [all_cumulative[i] for i in rows]
    hi = max(range(len(highs)), key=lambda i: (highs[i], -i))
    lo = min(range(len(lows)), key=lambda i: (lows[i], i))
    if tr["state"] == fin.Unavailable.INSUFFICIENT_DATA:
        unavailable["trend_state"] = fin.Unavailable.INSUFFICIENT_DATA
    for k in fin.SMA_WINDOWS:
        track(f"sma_{k}", smas[k][-1], fin.Unavailable.INSUFFICIENT_OBSERVATIONS)

    return {
        "ticker": ticker,
        "currency": CURRENCY,
        "start_date": dates[0],
        "end_date": dates[-1],
        "observations": len(closes),
        "daily_returns": fin.valid_daily_returns(cal_closes),
        "elapsed_intervals": fin.elapsed_intervals(cal_closes),
        "missing_sessions": fin.interior_gaps(cal_closes) if covered else None,
        "period_years": _round4(fin.period_years(cal_closes)),
        "first_close": closes[0],
        "last_close": closes[-1],
        "price_return_pct": track("price_return_pct", _pct2(fin.cumulative_price_return(closes)),
                                  fin.Unavailable.INSUFFICIENT_OBSERVATIONS),
        "annualized_return_pct": track("annualized_return_pct", _pct4(ann_ret), ann_ret_reason),
        "volatility_annualized_pct": track("volatility_annualized_pct", _pct4(vol), vol_reason),
        "max_drawdown_pct": track("max_drawdown_pct", _pct4(dd["max_drawdown"]), dd["reason"]),
        "max_drawdown_peak_date": dd["peak_date"],
        "max_drawdown_trough_date": dd["trough_date"],
        "current_drawdown_pct": _pct4(dd["current_drawdown"]),
        "best_day_return_pct": track("best_day_return_pct", _pct4(bw["best"]), bw["reason"]),
        "best_day_date": bw["best_date"],
        "worst_day_return_pct": _pct4(bw["worst"]),
        "worst_day_date": bw["worst_date"],
        "positive_days_pct": _pct4(fin.positive_days_share(cal_closes)),
        "period_high": highs[hi],
        "period_high_date": dates[hi],
        "period_low": lows[lo],
        "period_low_date": dates[lo],
        "highest_close": max(closes),
        "lowest_close": min(closes),
        "sma_20": _price4(smas[20][-1]),
        "sma_50": _price4(smas[50][-1]),
        "sma_200": _price4(smas[200][-1]),
        "trend_state": {"state": tr["state"], "rule": tr["rule"],
                  "close": tr["close"], "sma_50": _price4(tr["sma_50"]), "sma_200": _price4(tr["sma_200"])},
        "unavailable": unavailable,
        "methodology": dict(METHODOLOGY),
        "series": {
            "dates": dates,
            "daily_return_pct": [_pct4(v) for v in daily],
            "cumulative_price_return_pct": [_pct4(v) for v in cumulative],
            "sma_20": [_price4(v) for v in smas[20]],
            "sma_50": [_price4(v) for v in smas[50]],
            "sma_200": [_price4(v) for v in smas[200]],
        },
    }


def summary(df) -> dict:
    """Cross-company summary: median and best cumulative price return, and the medians of
    the annualized volatility and of the max drawdown (schema 1.3)."""
    rows = companies(df)
    raw, vols, drawdowns = {}, [], []
    for t, group in _sorted(df).groupby("ticker", sort=True):
        dates = [str(d) for d in group["fecha"]]
        closes = [_num(c) for c in group["cierre"]]
        raw[str(t)] = fin.cumulative_price_return(closes)
        # Same calendar and rules as metrics(), so each median is the middle of the
        # values that metrics/<TICKER> serves; unavailable values are left out.
        cal_dates, cal_closes, _ = on_session_calendar(dates, closes)
        vol, _reason = fin.annualized_volatility(cal_closes)
        dd = fin.max_drawdown(cal_dates, cal_closes)["max_drawdown"]
        vols += [vol] if vol is not None else []
        drawdowns += [dd] if dd is not None else []
    best = max(sorted(raw), key=lambda t: raw[t])
    return {
        "company_count": len(rows),
        "median_price_return_pct": _pct2(fin.median(list(raw.values()))),
        "best_performer": {"ticker": best, "price_return_pct": _pct2(raw[best])},
        "median_volatility_annualized_pct": _pct4(fin.median(vols)),
        "median_max_drawdown_pct": _pct4(fin.median(drawdowns)),
        "definition": "Mediana de la rentabilidad acumulada (solo precio, sin dividendos) de las "
                      "empresas: valor central ordenado; con un número par, media de los dos centrales.",
    }


def prices(df, ticker: str) -> dict:
    """Daily OHLCV rows for one (already normalized) ticker, ascending by date."""
    group = _sorted(df[df["ticker"] == ticker])
    return {
        "ticker": ticker,
        "currency": CURRENCY,
        "rows": [
            {
                "date": str(r.fecha),
                "open": _num(r.apertura),
                "high": _num(r.maximo),
                "low": _num(r.minimo),
                "close": _num(r.cierre),
                "volume": int(r.volumen),
            }
            for r in group.itertuples(index=False)
        ],
    }


def error(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


def all_documents(df) -> dict[str, object]:
    """Every v1 document keyed by its path relative to /api/v1 (no extension)."""
    docs: dict[str, object] = {"meta": meta(df), "companies": companies(df), "summary": summary(df)}
    for t in tickers(df):
        docs[f"prices/{t}"] = prices(df, t)
        docs[f"metrics/{t}"] = metrics(df, t)
    return docs
