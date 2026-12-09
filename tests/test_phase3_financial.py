"""Phase 3: financial calculations (backend/services/financial.py), the metrics and summary
documents, and the corrected legacy volatility.

Part 1 checks every formula on small hand-worked examples whose expected values are
written out here. Part 2 covers edge cases. Part 3 checks the real data against
independent brute-force/stdlib computations (no code shared with the service).
"""
from __future__ import annotations

import json
import math
import statistics as st

import pytest

from conftest import ROOT, TICKERS
from services import financial as fin
from services.financial import FinancialInputError, Unavailable

STATIC_V1 = ROOT / "data" / "api" / "v1"
D = [f"2024-01-{i:02d}" for i in range(1, 32)]  # dates for small examples


# ── Part 1: hand-calculated examples ─────────────────────────────────────────
#
# Closes P = [100, 110, 99, 99, 108.9]
#   simple returns  : 110/100-1 = +0.10 | 99/110-1 = -0.10 | 99/99-1 = 0 | 108.9/99-1 = +0.10
#   log returns     : ln 1.1 = 0.0953101798 | ln 0.9 = -0.1053605157 | 0 | ln 1.1
#   cumulative      : (108.9 - 100) / 100 = 0.089
#   running peak    : 100, 110, 110, 110, 110
#   drawdowns       : 0, 0, 99/110-1 = -0.10, -0.10, 108.9/110-1 = -0.01
#   max drawdown    : -0.10, peak 110 (day 2), trough 99 (day 3, first occurrence)
#   positive days   : 2 of 4 = 0.5
P = [100.0, 110.0, 99.0, 99.0, 108.9]


def test_simple_returns_hand():
    r = fin.simple_returns(P)
    assert r[0] is None
    assert r[1:] == pytest.approx([0.10, -0.10, 0.0, 0.10], abs=1e-12)


def test_log_returns_hand():
    r = fin.log_returns(P)
    assert r[0] is None
    assert r[1:] == pytest.approx([0.0953101798, -0.1053605157, 0.0, 0.0953101798], abs=1e-10)


def test_cumulative_price_return_hand():
    assert fin.cumulative_price_return(P) == pytest.approx(0.089, abs=1e-12)


def test_drawdown_hand():
    assert fin.drawdowns(P) == pytest.approx([0.0, 0.0, -0.10, -0.10, -0.01], abs=1e-12)
    dd = fin.max_drawdown(D[:5], P)
    assert dd["max_drawdown"] == pytest.approx(-0.10, abs=1e-12)
    assert (dd["peak_date"], dd["trough_date"]) == ("2024-01-02", "2024-01-03")
    assert dd["current_drawdown"] == pytest.approx(-0.01, abs=1e-12)


def test_best_worst_and_positive_days_hand():
    bw = fin.best_worst_day(D[:5], P)
    assert bw["best"] == pytest.approx(0.10) and bw["best_date"] == "2024-01-02"  # first of the tie
    assert bw["worst"] == pytest.approx(-0.10) and bw["worst_date"] == "2024-01-03"
    assert fin.positive_days_share(P) == 0.5


def test_volatility_hand():
    """Closes alternate 100, 101, 100, ... (21 closes = 20 returns).

    Log returns alternate +a, -a with a = ln(1.01): mean 0, so the sample variance is
    20·a² / 19 and the annualized volatility is a·√(20/19)·√252 = 0.1620601…
    """
    closes = [100.0, 101.0] * 10 + [100.0]
    a = math.log(1.01)
    expected = a * math.sqrt(20 / 19) * math.sqrt(252)
    vol, reason = fin.annualized_volatility(closes)
    assert reason is None
    assert vol == pytest.approx(expected, rel=1e-12)
    assert vol == pytest.approx(0.1620601, abs=1e-7)


def test_volatility_uses_sample_not_population_std():
    closes = [100.0, 101.0] * 10 + [100.0]
    a = math.log(1.01)
    population = a * math.sqrt(252)  # ddof=0 would give exactly a·√252
    assert fin.annualized_volatility(closes)[0] != pytest.approx(population, rel=1e-6)


def test_sma_hand():
    assert fin.sma([1, 2, 3, 4, 5], 3) == [None, None, 2.0, 3.0, 4.0]
    assert fin.sma([1, 2, 3, 4, 5], 1) == [1.0, 2.0, 3.0, 4.0, 5.0]
    assert fin.sma([1, 2, 3], 5) == [None, None, None]


def test_sma_has_no_look_ahead():
    closes = [float(x) for x in [5, 3, 8, 1, 9, 2, 7, 4, 6, 10]]
    full = fin.sma(closes, 3)
    for t in range(len(closes)):
        assert fin.sma(closes[:t + 1], 3)[t] == full[t]  # adding future days never changes day t


@pytest.mark.parametrize("window", [20, 50, 200])
def test_sma_window_boundaries(window):
    closes = [float(i) for i in range(1, window + 1)]
    s = fin.sma(closes, window)
    assert s[window - 2] is None                      # k-1 observations: not available
    assert s[window - 1] == (window + 1) / 2          # k observations: mean of 1..k


def test_annualized_return_hand():
    """P_t = 100·1.001^t. Over n daily returns R = 1.001^n − 1 and (1+R)^(252/n) − 1 = 1.001^252 − 1."""
    expected = 1.001 ** 252 - 1
    for n in (252, 504):
        closes = [100 * 1.001 ** t for t in range(n + 1)]
        value, reason = fin.annualized_return(closes)
        assert reason is None and value == pytest.approx(expected, rel=1e-9)
    assert fin.period_years([100 * 1.001 ** t for t in range(505)]) == 2.0


def test_annualized_return_is_null_under_one_year():
    closes = [100 * 1.001 ** t for t in range(252)]   # 251 daily returns
    assert fin.annualized_return(closes) == (None, Unavailable.PERIOD_UNDER_ONE_YEAR)
    assert fin.period_years(closes) == pytest.approx(251 / 252)


def test_median_hand():
    assert fin.median([3.0, 1.0, 2.0]) == 2.0
    assert fin.median([4.0, 1.0, 3.0, 2.0]) == 2.5     # even count: mean of the two middle values
    assert fin.median([]) is None


def test_trend_rules():
    up = [float(i) for i in range(1, 201)]            # close 200 > SMA50 175.5 > SMA200 100.5
    t = fin.trend(up)
    assert t["state"] == "alcista"
    assert (t["close"], t["sma_50"], t["sma_200"]) == (200.0, 175.5, 100.5)
    assert fin.trend(list(reversed(up)))["state"] == "bajista"
    mixed = up[:-1] + [150.0]                          # 150 < SMA50 but SMA50 > SMA200
    assert fin.trend(mixed)["state"] == "mixta"
    assert fin.trend(up[:-1])["state"] == Unavailable.INSUFFICIENT_DATA  # 199 closes
    assert "no es una previsión" in t["rule"]


# ── Part 2: edge cases ─────────────────────────────────────────────────────

@pytest.mark.parametrize("bad", [0.0, -5.0, float("inf")])
def test_invalid_prices_are_rejected(bad):
    with pytest.raises(FinancialInputError):
        fin.simple_returns([100.0, bad, 110.0])
    with pytest.raises(FinancialInputError):
        fin.annualized_volatility([100.0] * 30 + [bad])


def test_missing_values_never_bridge_a_gap():
    closes = [100.0, None, 110.0, 121.0]
    assert fin.simple_returns(closes) == [None, None, None, pytest.approx(0.1)]
    assert fin.log_returns(closes)[:3] == [None, None, None]
    assert fin.cumulative_price_return(closes) == pytest.approx(0.21)
    assert fin.period_daily_returns(closes) == 3
    assert fin.sma(closes, 2) == [None, None, None, pytest.approx(115.5)]
    assert fin.drawdowns(closes) == [0.0, None, 0.0, 0.0]


def test_nan_is_treated_as_missing():
    assert fin.simple_returns([100.0, float("nan"), 110.0]) == [None, None, None]


def test_missing_values_reduce_observations_for_volatility():
    closes = [100.0, 101.0] * 11            # 21 returns
    assert fin.annualized_volatility(closes)[1] is None
    closes[5] = None                         # removes 2 returns -> 19 < 20
    assert fin.annualized_volatility(closes) == (None, Unavailable.INSUFFICIENT_OBSERVATIONS)


def test_volatility_minimum_observations():
    assert fin.annualized_volatility([100.0, 101.0] * 10)[1] == Unavailable.INSUFFICIENT_OBSERVATIONS  # 19
    assert fin.annualized_volatility([100.0, 101.0] * 10 + [100.0])[1] is None                         # 20


def test_constant_prices():
    closes = [50.0] * 25
    assert fin.cumulative_price_return(closes) == 0.0
    assert fin.annualized_volatility(closes) == (0.0, None)
    dd = fin.max_drawdown(D[:25], closes)
    assert dd["max_drawdown"] == 0.0 and dd["peak_date"] is None and dd["trough_date"] is None
    assert fin.positive_days_share(closes) == 0.0
    assert fin.sma(closes, 20)[-1] == 50.0


@pytest.mark.parametrize("closes", [[], [100.0], [None, None]])
def test_short_histories(closes):
    assert fin.cumulative_price_return(closes) is None
    assert fin.period_years(closes) is None
    assert fin.annualized_return(closes) == (None, Unavailable.INSUFFICIENT_OBSERVATIONS)
    assert fin.annualized_volatility(closes) == (None, Unavailable.INSUFFICIENT_OBSERVATIONS)
    assert fin.max_drawdown(D[:len(closes)], closes)["reason"] == Unavailable.INSUFFICIENT_OBSERVATIONS
    assert fin.best_worst_day(D[:len(closes)], closes)["best"] is None
    assert fin.positive_days_share(closes) is None
    assert fin.trend(closes)["state"] == Unavailable.INSUFFICIENT_DATA
    assert all(v is None for v in fin.sma(closes, 20))


def test_two_observations():
    assert fin.cumulative_price_return([100.0, 105.0]) == pytest.approx(0.05)
    assert fin.annualized_volatility([100.0, 105.0])[0] is None


# ── Missing data: gaps are never bridged or annualized ─────────────────────

G = [100 * 1.001 ** t for t in range(301)]  # 300 daily returns, complete


def test_cumulative_price_return_uses_first_and_last_valid_close():
    """Missing closes in between don't change it; missing closes at the edges shorten the period."""
    with_gap = G[:150] + [None] + G[151:]
    assert fin.cumulative_price_return(with_gap) == fin.cumulative_price_return(G)
    assert fin.cumulative_price_return([None] + G[1:]) == pytest.approx(G[-1] / G[1] - 1)


def test_annualized_return_with_interior_gap_is_null():
    """A gap means n would not be the elapsed time of the valid returns: not annualized."""
    assert fin.annualized_return(G)[1] is None                      # complete: annualized
    with_gap = G[:150] + [None] + G[151:]
    assert fin.annualized_return(with_gap) == (None, Unavailable.DATA_GAPS)
    # elapsed time is still reported correctly: 300 intervals (301 sessions), 298 valid returns
    assert fin.elapsed_intervals(with_gap) == 300 and fin.valid_daily_returns(with_gap) == 298
    assert fin.interior_gaps(with_gap) == 1
    assert fin.period_years(with_gap) == pytest.approx(300 / 252)


def test_annualized_return_with_absent_sessions_is_null():
    """Sessions with no row at all (found with the calendar) are gaps too."""
    assert fin.annualized_return(G, absent_sessions=1) == (None, Unavailable.DATA_GAPS)
    assert fin.elapsed_intervals(G, absent_sessions=2) == 302
    assert fin.annualized_return(G, absent_sessions=None) == (None, Unavailable.CALENDAR_NOT_COVERED)


def test_gaps_reported_before_period_length():
    short_with_gap = G[:50] + [None] + G[51:100]
    assert fin.annualized_return(short_with_gap) == (None, Unavailable.DATA_GAPS)


def test_edge_missing_closes_are_not_gaps():
    value, reason = fin.annualized_return([None] + G + [None])
    assert reason is None and value == pytest.approx(fin.annualized_return(G)[0])


def _frame(dates, closes=None, ticker="GAP"):
    import pandas as pd
    closes = closes or [100 * 1.001 ** i for i in range(len(dates))]
    return pd.DataFrame({
        "fecha": dates, "ticker": ticker, "nombre_empresa": "Gap Co", "sector": "Test",
        "cierre": closes, "apertura": closes, "maximo": [c * 1.01 for c in closes],
        "minimo": [c * 0.99 for c in closes], "volumen": [1] * len(dates), "fecha_carga": "2026-01-01",
    })


def test_metrics_with_a_missing_session_row():
    """2024 sessions with one row absent: no return or SMA bridges it, no annualization."""
    from market_calendar import default_calendar
    from models import contract
    from datetime import date
    sessions = [d.isoformat() for d in default_calendar().trading_days(date(2024, 1, 1), date(2024, 12, 31))]
    assert len(sessions) == 246
    complete = contract.metrics(_frame(sessions), "GAP")
    assert (complete["missing_sessions"], complete["elapsed_intervals"], complete["daily_returns"]) == (0, 245, 245)
    assert complete["unavailable"]["annualized_return_pct"] == "period_under_one_year"

    gap = 100
    dates = sessions[:gap] + sessions[gap + 1:]
    closes = [100 * 1.001 ** i for i in range(len(sessions))]
    m = contract.metrics(_frame(dates, closes[:gap] + closes[gap + 1:]), "GAP")
    assert m["observations"] == 245
    assert (m["missing_sessions"], m["elapsed_intervals"], m["daily_returns"]) == (1, 245, 243)
    assert m["period_years"] == round(245 / 252, 4)
    assert m["annualized_return_pct"] is None
    assert m["unavailable"]["annualized_return_pct"] == "data_gaps"
    # series stay aligned with the rows that exist (prices/<TICKER>)
    assert m["series"]["dates"] == dates
    rets = m["series"]["daily_return_pct"]
    assert rets[gap] is None                     # the row after the gap: no return across it
    assert rets[gap - 1] is not None and rets[gap + 1] is not None
    sma20 = m["series"]["sma_20"]
    assert all(v is None for v in sma20[gap:gap + 19])   # windows containing the gap
    assert sma20[gap - 1] is not None and sma20[gap + 19] is not None
    # price return only uses the first and last valid close
    assert m["price_return_pct"] == complete["price_return_pct"]


def test_metrics_outside_the_calendar_are_not_annualized():
    """Years the holiday calendar doesn't cover: completeness can't be verified."""
    from models import contract
    import pandas as pd
    dates = [d.date().isoformat() for d in pd.bdate_range("2031-01-01", periods=300)]
    m = contract.metrics(_frame(dates), "GAP")
    assert m["missing_sessions"] is None
    assert m["unavailable"]["annualized_return_pct"] == "calendar_not_covered"
    assert m["volatility_annualized_pct"] is not None   # other metrics still computed


def test_metrics_document_reports_unavailable_reasons():
    """contract.metrics on a short history: nulls come with machine-readable reasons."""
    import pandas as pd
    from models import contract
    df = pd.DataFrame({
        "fecha": D[:10], "ticker": "AAA", "nombre_empresa": "Acme", "sector": "Test",
        "cierre": [100.0 + i for i in range(10)], "apertura": [100.0 + i for i in range(10)],
        "maximo": [101.0 + i for i in range(10)], "minimo": [99.0 + i for i in range(10)],
        "volumen": [1] * 10, "fecha_carga": "2026-01-01",
    })
    m = contract.metrics(df, "AAA")
    assert m["volatility_annualized_pct"] is None and m["annualized_return_pct"] is None
    assert m["sma_20"] is None and m["trend_state"]["state"] == "insufficient_data"
    assert "trend" not in m
    assert m["unavailable"] == {
        "annualized_return_pct": "period_under_one_year",
        "volatility_annualized_pct": "insufficient_observations",
        "trend_state": "insufficient_data",
        "sma_20": "insufficient_observations",
        "sma_50": "insufficient_observations",
        "sma_200": "insufficient_observations",
    }
    assert m["price_return_pct"] == 9.0


# ── Part 3: real data vs independent computations ──────────────────────────

def ohlc(csv_rows, ticker):
    rows = [r for r in csv_rows if r["ticker"] == ticker]
    return ([r["fecha"] for r in rows], [float(r["cierre"]) for r in rows],
            [float(r["maximo"]) for r in rows], [float(r["minimo"]) for r in rows])


@pytest.fixture(scope="module")
def served(flask_app):
    c = flask_app.app.test_client()
    return {t: c.get(f"/api/v1/metrics/{t}").get_json() for t in TICKERS}


@pytest.mark.parametrize("ticker", TICKERS)
def test_metrics_match_independent_calculation(served, csv_rows, ticker):
    dates, c, highs, lows = ohlc(csv_rows, ticker)
    m = served[ticker]
    n = len(c) - 1
    logs = [math.log(b / a) for a, b in zip(c, c[1:])]
    simple = [b / a - 1 for a, b in zip(c, c[1:])]
    # brute-force max drawdown: worst P_j / P_i - 1 over i <= j
    mdd, peak_i, trough_j = 0.0, None, None
    for j in range(len(c)):
        for i in range(j + 1):
            v = c[j] / c[i] - 1
            if v < mdd:
                mdd, peak_i, trough_j = v, i, j

    assert (m["start_date"], m["end_date"]) == (dates[0], dates[-1])
    assert m["observations"] == len(c) == 246 and m["daily_returns"] == n == 245
    assert m["period_years"] == round(245 / 252, 4)
    assert m["price_return_pct"] == round((c[-1] - c[0]) / c[0] * 100, 2)
    assert m["annualized_return_pct"] is None
    assert m["unavailable"] == {"annualized_return_pct": "period_under_one_year"}
    assert m["volatility_annualized_pct"] == pytest.approx(st.stdev(logs) * math.sqrt(252) * 100, abs=6e-5)
    assert m["max_drawdown_pct"] == pytest.approx(mdd * 100, abs=6e-5)
    assert (m["max_drawdown_peak_date"], m["max_drawdown_trough_date"]) == (dates[peak_i], dates[trough_j])
    assert m["best_day_return_pct"] == pytest.approx(max(simple) * 100, abs=6e-5)
    assert m["worst_day_return_pct"] == pytest.approx(min(simple) * 100, abs=6e-5)
    assert m["positive_days_pct"] == pytest.approx(sum(r > 0 for r in simple) / n * 100, abs=6e-5)
    assert (m["period_high"], m["period_low"]) == (max(highs), min(lows))
    assert (m["highest_close"], m["lowest_close"]) == (max(c), min(c))
    for k in (20, 50, 200):
        assert m[f"sma_{k}"] == pytest.approx(sum(c[-k:]) / k, abs=6e-5)
        series = m["series"][f"sma_{k}"]
        assert series[:k - 1] == [None] * (k - 1)
        assert series[k - 1:] == pytest.approx([sum(c[t - k + 1:t + 1]) / k for t in range(k - 1, len(c))], abs=6e-5)
    assert m["series"]["dates"] == dates
    assert m["series"]["daily_return_pct"][0] is None
    assert m["series"]["daily_return_pct"][1:] == pytest.approx([r * 100 for r in simple], abs=6e-5)
    s50, s200 = sum(c[-50:]) / 50, sum(c[-200:]) / 200
    expected_trend = ("alcista" if c[-1] > s50 > s200 else "bajista" if c[-1] < s50 < s200 else "mixta")
    assert m["trend_state"]["state"] == expected_trend


def test_volatility_is_annualized_log_return_std(client):
    """Was a strict xfail since Phase 0 (audit P0-4); passes since Phase 3."""
    r = client.get("/api/v1/metrics/ATW")
    assert r.status_code == 200
    assert r.get_json()["volatility_annualized_pct"] == pytest.approx(20.75, abs=0.01)


def test_metrics_consistent_with_companies_and_legacy(client, served):
    companies = {c["ticker"]: c for c in client.get("/api/v1/companies").get_json()}
    for t in TICKERS:
        m, legacy = served[t], client.get(f"/api/analysis/{t}").get_json()
        assert m["price_return_pct"] == companies[t]["price_return_pct"] == legacy["roi_2024"]
        assert (m["first_close"], m["last_close"]) == (companies[t]["first_close"], companies[t]["last_close"])
        assert legacy["volatility_pct"] == pytest.approx(m["volatility_annualized_pct"], abs=0.005)
        assert legacy["moving_avg_20d"] == pytest.approx(m["sma_20"], abs=0.005)


def test_summary_median_and_best(client, closes):
    returns = {t: (c[-1] - c[0]) / c[0] * 100 for t, c in closes.items()}
    ordered = sorted(returns.values())
    s = client.get("/api/v1/summary").get_json()
    assert s["company_count"] == 7
    assert s["median_price_return_pct"] == round(ordered[3], 2) == 0.9   # 4th of 7
    best = max(returns, key=returns.get)
    assert s["best_performer"] == {"ticker": best, "price_return_pct": round(returns[best], 2)}
    assert "Mediana" in s["definition"] and "sin dividendos" in s["definition"]


def test_metrics_unknown_ticker_is_json_404(client):
    r = client.get("/api/v1/metrics/XXX")
    assert r.status_code == 404 and r.get_json()["error"]["code"] == "TICKER_NOT_FOUND"
    assert client.get("/api/v1/metrics/atw").get_json() == client.get("/api/v1/metrics/ATW").get_json()


def test_static_metrics_and_summary_exist():
    for t in TICKERS:
        assert (STATIC_V1 / "metrics" / f"{t}.json").is_file()
    assert json.loads((STATIC_V1 / "summary.json").read_text())["company_count"] == 7
    assert json.loads((STATIC_V1 / "meta.json").read_text())["schema_version"] == "1.3"  # 1.2: Phase 4, 1.3: Phase 6.3


def test_methodology_is_documented(served):
    m = served["IAM"]["methodology"]
    assert m["trading_days_per_year"] == 252 and m["min_returns_for_volatility"] == 20
    assert m["min_returns_for_annualized_return"] == 252
    assert "ddof=1" in m["volatility"] and "not a total return" in m["price_return"]
    doc = (ROOT / "docs" / "METHODOLOGY.md").read_text(encoding="utf-8")
    for needle in ("ddof = 1", "√252", "252", "SMA 200", "drawdown", "mediana", "Sharpe",
                   "rentabilidad total", "period_under_one_year",
                   "data_gaps", "calendar_not_covered", "No return across a gap", "No window across a gap"):
        assert needle in doc, needle


def test_no_price_return_is_called_total_return():
    """Without dividends no figure may be presented as total / shareholder return or ROI."""
    import re
    for name in ("index.html", "stock.html", "compare.html", "js/main.js", "js/stock.js", "js/compare.js"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert not re.search(r"\bROI\b|total return|rentabilidad total|TSR", text), name
