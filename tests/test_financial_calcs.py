"""Existing financial calculations, verified against independent hand computations.

Each test states whether the method is correct or is recorded as-is (audit section F).
Python: backend/app.py (legacy endpoints).

Phase 3: every figure now comes from backend/services/financial.py. The legacy
volatility_pct was corrected (audit P0-4), and the JavaScript formulas that used to be
tested here (movingAverage, volatility, ROI, daily variation, compare's CSV parsing)
were removed from the frontend; their display is tested in tests/test_phase3_frontend.py
and the formulas themselves in tests/test_phase3_financial.py.
"""
from __future__ import annotations

import math
import statistics as st

import pytest

from conftest import ROOT, TICKERS


def ols_slope(y):
    n = len(y)
    xbar, ybar = (n - 1) / 2, sum(y) / n
    return sum((i - xbar) * (v - ybar) for i, v in enumerate(y)) / sum((i - xbar) ** 2 for i in range(n))


def annualized_log_vol_pct(prices):
    rets = [math.log(b / a) for a, b in zip(prices, prices[1:])]
    return st.stdev(rets) * math.sqrt(252) * 100


# ── Python: /api/analysis and /api/stocks ───────────────────────────────────

@pytest.mark.parametrize("ticker", TICKERS)
def test_price_return_correct(client, closes, ticker):
    """CORRECT: simple price return, first close → last close (no dividends)."""
    c = closes[ticker]
    expected = round((c[-1] - c[0]) / c[0] * 100, 2)
    assert client.get(f"/api/analysis/{ticker}").get_json()["roi_2024"] == expected
    stocks = {s["ticker"]: s for s in client.get("/api/stocks").get_json()}
    assert stocks[ticker]["roi"] == expected
    assert stocks[ticker]["precio_inicial"] == c[0] and stocks[ticker]["precio_final"] == c[-1]


@pytest.mark.parametrize("ticker", TICKERS)
def test_moving_average_20d_correct(client, closes, ticker):
    """CORRECT: simple 20-day moving average of the latest 20 closes."""
    expected = round(sum(closes[ticker][-20:]) / 20, 2)
    assert client.get(f"/api/analysis/{ticker}").get_json()["moving_avg_20d"] == pytest.approx(expected, abs=0.005)


@pytest.mark.parametrize("ticker", TICKERS)
def test_legacy_volatility_is_annualized_log_return_std(client, closes, ticker):
    """CORRECTED in Phase 3 (audit P0-4): sample std (ddof=1) of daily log returns × √252.

    It used to be the population std of PRICE LEVELS / mean × 100, which understated
    volatility by more than 1.5× (asserted below against the old formula).
    """
    c = closes[ticker]
    served = client.get(f"/api/analysis/{ticker}").get_json()["volatility_pct"]
    assert served == round(annualized_log_vol_pct(c), 2)
    old_method = st.pstdev(c) / st.mean(c) * 100
    assert old_method < served / 1.5


def test_old_volatility_metric_ranked_stocks_wrongly(client, closes):
    """Audit P0-4 evidence: the removed metric ranked stocks differently from return volatility."""
    old = {t: st.pstdev(closes[t]) / st.mean(closes[t]) * 100 for t in TICKERS}
    served = {t: client.get(f"/api/analysis/{t}").get_json()["volatility_pct"] for t in TICKERS}
    correct = {t: annualized_log_vol_pct(closes[t]) for t in TICKERS}
    assert served == {t: round(v, 2) for t, v in correct.items()}
    # Values from the Phase 2 regenerated data (Phase 0 data: TQM / TQM / ATW).
    assert max(old, key=old.get) == "BCP"
    assert min(correct, key=correct.get) == "MNG"
    assert max(correct, key=correct.get) == "ATW"
    assert sorted(old, key=old.get)[:2] == ["MNG", "ATW"]  # the most volatile looked calm


@pytest.mark.parametrize("ticker", TICKERS)
def test_prediction_is_last_close_plus_ols_slope(client, closes, ticker):
    """RECORDED AS-IS (audit P1-3, approved for removal): naive linear extrapolation."""
    c = closes[ticker]
    slope = ols_slope(c)
    a = client.get(f"/api/analysis/{ticker}").get_json()
    assert a["prediction_next"] == pytest.approx(round(c[-1] + slope, 2), abs=0.005)
    assert a["trend"] == ("alcista" if slope > 0 else "bajista")


# ── JavaScript: no financial formulas in the frontend (Phase 3) ─────────────

@pytest.mark.parametrize("script", ["js/stock.js", "js/main.js", "js/compare.js"])
def test_frontend_has_no_financial_formulas(script):
    src = (ROOT / script).read_text(encoding="utf-8")
    for forbidden in ("function movingAverage", "function volatility", "Math.log", "Math.sqrt",
                      "data/stocks.csv", ".cierre - ", "/ first"):
        assert forbidden not in src, f"{script} contains {forbidden!r}"
