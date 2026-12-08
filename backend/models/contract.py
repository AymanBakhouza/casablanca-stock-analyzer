"""API contract v1: builds every v1 payload from the price DataFrame.

Single source of truth for the JSON served by Flask (/api/v1/...) and for the
static snapshots written by scripts/export_static_api.py (data/api/v1/...).
See docs/API_CONTRACT.md §2.

The input DataFrame comes from SQLite via backend/repository.py and keeps the
column names of data/stocks.csv (Spanish names). Output field names are English and source-agnostic, so a licensed
data source can later be mapped onto the same contract.

Calculations here reuse the existing methodology unchanged (price return =
first close → last close, rounded to 2 decimals, as in backend/app.py).
"""
from __future__ import annotations

import re

SCHEMA_VERSION = "1.0"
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
            "price_return_pct": round((last_close - first_close) / first_close * 100, 2),
        })
    return out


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
    docs: dict[str, object] = {"meta": meta(df), "companies": companies(df)}
    for t in tickers(df):
        docs[f"prices/{t}"] = prices(df, t)
    return docs
