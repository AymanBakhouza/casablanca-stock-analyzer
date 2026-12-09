"""Phase 4 (decision D1): metrics.series.cumulative_price_return_pct, schema 1.2.

The cumulative price return of each date from a common starting point (the first valid
close), computed in Python (backend/services/financial.py) so the compare page can put
companies with very different price levels on one percentage scale without calculating.
"""
from __future__ import annotations

import json
from datetime import date

import pytest

from conftest import ROOT, TICKERS
from services import financial as fin

STATIC_V1 = ROOT / "data" / "api" / "v1"


# ── Service: hand-calculated examples ───────────────────────────────────────

def test_series_hand_calculation():
    # closes 100, 110, 99, 99, 108.9 -> 0, +10 %, -1 %, -1 %, +8.9 % (all from 100)
    got = fin.cumulative_price_return_series([100.0, 110.0, 99.0, 99.0, 108.9])
    assert got == pytest.approx([0.0, 0.10, -0.01, -0.01, 0.089], abs=1e-12)


def test_series_last_value_equals_cumulative_price_return():
    closes = [50.0, 55.5, 48.25, 61.0]
    assert fin.cumulative_price_return_series(closes)[-1] == fin.cumulative_price_return(closes)


def test_series_missing_values_and_leading_gaps():
    got = fin.cumulative_price_return_series([None, 100.0, None, 120.0])
    assert got[0] is None and got[2] is None            # nothing before the start, no value in a gap
    assert got[1] == 0.0 and got[3] == pytest.approx(0.20)


@pytest.mark.parametrize("closes", [[], [None, None]])
def test_series_without_valid_closes(closes):
    assert fin.cumulative_price_return_series(closes) == [None] * len(closes)


def test_series_has_no_look_ahead():
    closes = [100.0, 104.0, 97.0, 101.0, 110.0]
    full = fin.cumulative_price_return_series(closes)
    for t in range(len(closes)):
        assert fin.cumulative_price_return_series(closes[:t + 1])[t] == full[t]


def test_invalid_prices_are_rejected():
    with pytest.raises(fin.FinancialInputError):
        fin.cumulative_price_return_series([100.0, 0.0])


# ── Contract: served documents ─────────────────────────────────────────────

@pytest.fixture(scope="module")
def served(flask_app):
    c = flask_app.app.test_client()
    return {t: c.get(f"/api/v1/metrics/{t}").get_json() for t in TICKERS}


@pytest.mark.parametrize("ticker", TICKERS)
def test_served_series_matches_independent_calculation(served, closes, ticker):
    c = closes[ticker]
    m = served[ticker]
    series = m["series"]["cumulative_price_return_pct"]
    assert len(series) == len(m["series"]["dates"]) == len(c)
    assert series == pytest.approx([(p - c[0]) / c[0] * 100 for p in c], abs=5e-5)
    assert series[0] == 0.0
    assert round(series[-1], 2) == m["price_return_pct"]


def test_static_series_equals_flask(served):
    for t in TICKERS:
        static = json.loads((STATIC_V1 / "metrics" / f"{t}.json").read_text(encoding="utf-8"))
        assert static == served[t]


def test_schema_version_is_current(client):
    # 1.2 introduced the series; 1.3 (Phase 6.3) only adds summary fields, so it is still served.
    assert client.get("/api/v1/meta").get_json()["schema_version"] == "1.3"
    assert json.loads((STATIC_V1 / "meta.json").read_text())["schema_version"] == "1.3"


def test_series_is_documented(served):
    m = served["IAM"]["methodology"]
    assert "cumulative_price_return_series" in m
    assert "first valid close" in m["cumulative_price_return_series"]
    contract = (ROOT / "docs" / "API_CONTRACT.md").read_text(encoding="utf-8")
    method = (ROOT / "docs" / "METHODOLOGY.md").read_text(encoding="utf-8")
    assert "cumulative_price_return_pct" in contract and "1.2" in contract
    assert "cumulative_price_return_pct" in method


def test_series_with_a_missing_session():
    """A session with no row is a gap: the next row still has its value from the same start."""
    import pandas as pd
    from market_calendar import default_calendar
    from models import contract
    sessions = [d.isoformat() for d in default_calendar().trading_days(date(2024, 1, 1), date(2024, 3, 29))]
    closes = [100 * 1.001 ** i for i in range(len(sessions))]
    gap = 10
    dates, kept = sessions[:gap] + sessions[gap + 1:], closes[:gap] + closes[gap + 1:]
    df = pd.DataFrame({
        "fecha": dates, "ticker": "GAP", "nombre_empresa": "Gap Co", "sector": "Test",
        "cierre": kept, "apertura": kept, "maximo": [c * 1.01 for c in kept],
        "minimo": [c * 0.99 for c in kept], "volumen": [1] * len(dates), "fecha_carga": "2026-01-01",
    })
    series = contract.metrics(df, "GAP")["series"]["cumulative_price_return_pct"]
    assert len(series) == len(dates)                      # aligned with the rows that exist
    assert series[gap] == pytest.approx((kept[gap] / kept[0] - 1) * 100, abs=5e-5)
    assert all(v is not None for v in series)
