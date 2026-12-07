"""Existing financial calculations, verified against independent hand computations.

Nothing here changes the application code. Each test states whether the method is
correct or is recorded as-is pending an approved fix (audit section F).
Python: backend/app.py. JavaScript: js/stock.js, js/main.js, js/compare.js via Node.
"""
from __future__ import annotations

import math
import statistics as st

import pytest

from conftest import TICKERS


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
def test_volatility_is_coefficient_of_variation_of_prices(client, closes, ticker):
    """RECORDED AS-IS (audit P0-4): population std of PRICE LEVELS / mean × 100.

    This is not return volatility; the correct figure is shown in the assertion
    below for comparison and is tested as a future contract elsewhere.
    """
    c = closes[ticker]
    current = client.get(f"/api/analysis/{ticker}").get_json()["volatility_pct"]
    assert current == round(st.pstdev(c) / st.mean(c) * 100, 2)
    assert current < annualized_log_vol_pct(c) / 1.5  # understates true volatility by >1.5×


def test_volatility_ranking_differs_from_return_volatility(client, closes):
    """Audit P0-4 evidence: the current metric ranks stocks differently from return volatility."""
    current = {t: client.get(f"/api/analysis/{t}").get_json()["volatility_pct"] for t in TICKERS}
    correct = {t: annualized_log_vol_pct(closes[t]) for t in TICKERS}
    assert max(current, key=current.get) == "TQM"
    assert min(correct, key=correct.get) == "TQM"
    assert max(correct, key=correct.get) == "ATW"


@pytest.mark.parametrize("ticker", TICKERS)
def test_prediction_is_last_close_plus_ols_slope(client, closes, ticker):
    """RECORDED AS-IS (audit P1-3, approved for removal): naive linear extrapolation."""
    c = closes[ticker]
    slope = ols_slope(c)
    a = client.get(f"/api/analysis/{ticker}").get_json()
    assert a["prediction_next"] == pytest.approx(round(c[-1] + slope, 2), abs=0.005)
    assert a["trend"] == ("alcista" if slope > 0 else "bajista")


# ── JavaScript: js/stock.js ─────────────────────────────────────────────────

@pytest.mark.js
def test_js_moving_average_correct(run_js):
    series = list(range(1, 26))
    got = run_js("js/stock.js", f"movingAverage({series}, 20)")
    assert got[:19] == [None] * 19
    assert got[19:] == [sum(series[i - 19:i + 1]) / 20 for i in range(19, 25)]


@pytest.mark.js
def test_js_volatility_is_population_std_of_prices(run_js):
    prices = [100, 102, 98, 105, 101]
    assert run_js("js/stock.js", f"volatility({prices})") == pytest.approx(st.pstdev(prices))


@pytest.mark.js
def test_js_kpis_match_python_and_hand_calcs(run_js, client, closes):
    """stock.js renderKPIs (CSV path) and app.py (API path) agree, including the wrong volatility."""
    snippet = """
    loadCSV().then(raw => {
      const data = groupByTicker(raw), out = {};
      for (const t of Object.keys(data)) {
        renderKPIs(data[t]);
        out[t] = {roi: __elements.kpiROI.textContent, vol: __elements.kpiVol.textContent,
                  high: __elements.kpiHigh.textContent, low: __elements.kpiLow.textContent};
      }
      return out;
    })"""
    got = run_js("js/stock.js", snippet)
    assert sorted(got) == TICKERS
    for t in TICKERS:
        c = closes[t]
        api = client.get(f"/api/analysis/{t}").get_json()
        roi = (c[-1] - c[0]) / c[0] * 100
        assert got[t]["roi"] == f"{'+' if roi >= 0 else ''}{roi:.2f}%"
        assert got[t]["vol"] == f"{api['volatility_pct']:.1f}%"
        assert got[t]["high"] == f"{max(c):.2f} MAD"   # max/min of CLOSES, not of maximo/minimo
        assert got[t]["low"] == f"{min(c):.2f} MAD"


@pytest.mark.js
def test_js_daily_variation_correct(run_js, closes):
    """CORRECT: stock.js renderTable variation = close / previous close − 1, last 30 rows."""
    snippet = """
    loadCSV().then(raw => {
      renderTable(groupByTicker(raw).ATW);
      return [...__elements.dailyTableBody.innerHTML.matchAll(/<td class="variation-\\w+">([^<]+)<\\/td>/g)].map(m => m[1]);
    })"""
    got = run_js("js/stock.js", snippet)
    c = closes["ATW"]
    expected = []
    for i in range(len(c) - 1, len(c) - 31, -1):   # newest first, as rendered
        v = (c[i] - c[i - 1]) / c[i - 1] * 100
        expected.append(f"{'+' if v >= 0 else ''}{v:.2f}%")
    assert got == expected


# ── JavaScript: js/main.js and js/compare.js data loading ───────────────────

@pytest.mark.js
def test_js_main_loadcsv_returns_no_rows_from_api(run_js, client, tmp_path):
    """RECORDED AS-IS (audit P0-1): main.js parses the API's JSON as CSV → zero rows."""
    api_body = tmp_path / "api_stocks_body.json"
    api_body.write_bytes(client.get("/api/stocks").get_data())
    assert run_js("js/main.js", "loadCSV().then(r => r.length)", fetch_override=api_body) == 0


@pytest.mark.js
def test_js_main_init_fails_before_rendering(run_js, client, tmp_path):
    """RECORDED AS-IS (audit P0-1): init() logs an error; the table keeps its loading placeholder."""
    api_body = tmp_path / "api_stocks_body.json"
    api_body.write_bytes(client.get("/api/stocks").get_data())
    got = run_js("js/main.js",
                 "init().then(() => ({errors: __errors, table: __elements.stocksTableBody?.innerHTML ?? null}))",
                 fetch_override=api_body)
    assert len(got["errors"]) == 1 and "Error cargando datos" in got["errors"][0]
    assert not got["table"]  # renderTable never ran


@pytest.mark.js
def test_js_compare_positional_columns_currently_correct(run_js, csv_rows):
    """compare.js reads columns by index (0,1,4); correct for the current header only (audit P1-8)."""
    got = run_js("js/compare.js", "loadData().then(d => [d.length, d[0], d[d.length - 1]])")
    first, last = csv_rows[0], csv_rows[-1]
    assert got[0] == len(csv_rows)
    assert got[1] == {"ticker": first["ticker"], "fecha": first["fecha"], "cierre": float(first["cierre"])}
    assert got[2] == {"ticker": last["ticker"], "fecha": last["fecha"], "cierre": float(last["cierre"])}
