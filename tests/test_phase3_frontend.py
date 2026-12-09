"""Phase 3: the frontend displays backend results and never recomputes them.

Runs the real page scripts in Node (tests/js/harness.mjs) against the static API v1
files and compares every displayed figure with the served JSON (display consistency)
and with an independent hand calculation where one is simple to state.
"""
from __future__ import annotations

import json

import pytest

from conftest import ROOT, TICKERS, es_mad, es_num, es_pct


def es_date(iso):
    y, m, d = iso.split("-")
    return f"{d}/{m}/{y}"  # Phase 6.3: dates shown as CasaUI.fmtDate

V1 = ROOT / "data" / "api" / "v1"
STOCK = "js/api.js,js/common.js,js/stock.js"
HOME = "js/api.js,js/common.js,js/main.js"
COMPARE = "js/api.js,js/common.js,js/compare.js"

pytestmark = pytest.mark.js

IDS = ["kpiOpen", "kpiClose", "kpiROI", "kpiAnnualized", "kpiHigh", "kpiHighDate", "kpiLow",
       "kpiLowDate", "kpiVol", "kpiDrawdown", "kpiDrawdownDates", "kpiTrend", "currentPrice",
       "priceChange"]
STOCK_SNIPPET = """%s(window.location.search = %r, init()).then(() => ({
  text: Object.fromEntries(%s.map(id => [id, __elements[id].textContent])),
  annualizedHidden: __elements.kpiAnnualized.hidden,
  trendTitle: __elements.kpiTrend.title,
  volTitle: __elements.kpiVol.title,
  table: __elements.dailyTableBody.innerHTML,
  sma: __charts.length ? __charts[__charts.length - 1].config.data.datasets[1].data : null,
  closes: __charts.length ? __charts[__charts.length - 1].config.data.datasets[0].data : null,
  fetched: __fetched,
  errors: __errors,
}))"""


def stock_page(run_js, ticker, patch=""):
    return run_js(STOCK, STOCK_SNIPPET % (patch, f"?ticker={ticker}", json.dumps(IDS)))


def metrics(ticker):
    return json.loads((V1 / "metrics" / f"{ticker}.json").read_text(encoding="utf-8"))


def pct(v, d=2, signed=True):
    return es_pct(v, d, signed)  # Phase 6.1: Spanish format, as CasaUI.fmtPct


@pytest.mark.parametrize("ticker", TICKERS)
def test_stock_page_displays_backend_metrics(run_js, csv_rows, ticker):
    m = metrics(ticker)
    got = stock_page(run_js, ticker)
    t = got["text"]
    assert got["errors"] == []
    # Phase 6.3 (D1): the summary is read once for the cross-company medians.
    assert got["fetched"] == ["data/api/v1/companies.json", "data/api/v1/summary.json",
                              f"data/api/v1/prices/{ticker}.json", f"data/api/v1/metrics/{ticker}.json"]
    assert t["kpiOpen"] == es_mad(m['first_close']) and t["kpiClose"] == es_mad(m['last_close'])
    assert t["kpiROI"] == pct(m["price_return_pct"])
    assert t["kpiHigh"] == es_mad(m['period_high']) and t["kpiHighDate"] == "Intradía, " + es_date(m["period_high_date"])
    assert t["kpiLow"] == es_mad(m['period_low']) and t["kpiLowDate"] == "Intradía, " + es_date(m["period_low_date"])
    assert t["kpiVol"] == pct(m["volatility_annualized_pct"], signed=False)
    assert t["kpiDrawdown"] == pct(m["max_drawdown_pct"], signed=False)
    assert t["kpiDrawdownDates"] == f"{es_date(m['max_drawdown_peak_date'])} → {es_date(m['max_drawdown_trough_date'])}"
    labels = {"alcista": "Alcista", "bajista": "Bajista", "mixta": "Mixta"}
    assert t["kpiTrend"] == labels[m["trend_state"]["state"]] and got["trendTitle"] == m["trend_state"]["rule"]
    assert t["currentPrice"] == es_num(m['last_close'])
    assert t["priceChange"] == pct(m["series"]["daily_return_pct"][-1])
    # Annualized return is null for < 1 year of data (decision A). Phase 6.3: the sub-line
    # gives the reason instead of staying hidden.
    assert m["annualized_return_pct"] is None
    assert got["annualizedHidden"] is False
    assert t["kpiAnnualized"] == "Periodo inferior a un año: no se anualiza"
    # Chart: closes and SMA 20 straight from the API.
    assert got["sma"] == m["series"]["sma_20"]
    assert got["closes"] == [float(r["cierre"]) for r in csv_rows if r["ticker"] == ticker]


@pytest.mark.parametrize("ticker", ["ATW", "MNG"])
def test_stock_table_variation_matches_hand_calculation(run_js, csv_rows, ticker):
    c = [float(r["cierre"]) for r in csv_rows if r["ticker"] == ticker]
    got = stock_page(run_js, ticker)
    import re
    shown = re.findall(r'<td class="variation-\w+">([^<]+)</td>', got["table"])
    expected = [pct(round((c[i] / c[i - 1] - 1) * 100, 4)) for i in range(len(c) - 1, len(c) - 31, -1)]
    assert shown == expected  # newest first, 30 rows


def test_stock_page_shows_annualized_return_when_available(run_js):
    patch = ("(() => { const orig = CasaAPI.getMetrics; CasaAPI.getMetrics = t => orig(t).then(m => "
             "Object.assign(m, {annualized_return_pct: 12.3456})); })(), ")
    got = stock_page(run_js, "IAM", patch)
    assert got["annualizedHidden"] is False
    assert got["text"]["kpiAnnualized"] == "Anualizada: +12,35%"


def test_stock_page_shows_insufficient_data_states(run_js):
    patch = ("(() => { const orig = CasaAPI.getMetrics; CasaAPI.getMetrics = t => orig(t).then(m => "
             "Object.assign(m, {volatility_annualized_pct: null, max_drawdown_pct: null, "
             "max_drawdown_peak_date: null, unavailable: {volatility_annualized_pct: 'insufficient_observations'}, "
             "trend_state: Object.assign(m.trend_state, {state: 'insufficient_data'})})); })(), ")
    got = stock_page(run_js, "IAM", patch)
    t = got["text"]
    assert t["kpiVol"] == "—" and got["volTitle"] == "Observaciones insuficientes"
    assert t["kpiDrawdown"] == "—" and t["kpiDrawdownDates"] == ""
    assert t["kpiTrend"] == "Datos insuficientes"


def test_homepage_displays_backend_returns_and_median(run_js):
    snippet = """init().then(() => ({table: __elements.stocksTableBody.innerHTML,
      median: __elements.medianReturn.textContent, medianTitle: __elements.medianReturn.title,
      best: __elements.bestStock.textContent, bestReturn: __elements.bestReturn.textContent}))"""
    got = run_js(HOME, snippet)
    companies = json.loads((V1 / "companies.json").read_text())
    summary = json.loads((V1 / "summary.json").read_text())
    for c in companies:
        assert pct(c["price_return_pct"]) in got["table"]
    assert got["median"] == pct(summary["median_price_return_pct"]) == "+0,90%"
    assert got["medianTitle"] == summary["definition"]
    assert got["best"] == summary["best_performer"]["ticker"]
    assert got["bestReturn"] == f"{pct(summary['best_performer']['price_return_pct'], 1)} rentabilidad (precio) 2024"


def test_compare_page_displays_backend_returns(run_js):
    snippet = ("init().then(() => setSelection(['CIH', 'MNG']))"  # Phase 6.4: chip selection
               ".then(() => ({body: __elements.compareBody.innerHTML, fetched: __fetched,"
               " datasets: __charts.filter(c => !c.destroyed && c.config.type === 'line')[0]"
               ".config.data.datasets.map(d => [d.label, d.data.length])}))")
    got = run_js(COMPARE, snippet)
    companies = {c["ticker"]: c for c in json.loads((V1 / "companies.json").read_text())}
    for t in ("CIH", "MNG"):
        c = companies[t]
        assert pct(c['price_return_pct']) in got["body"]
        assert es_mad(c['first_close']) in got["body"] and es_mad(c['last_close']) in got["body"]
    assert got["datasets"] == [["CIH", 246], ["MNG", 246]]
    assert not any("stocks.csv" in u for u in got["fetched"])


def test_pages_load_api_client_before_page_script():
    for page, script in (("stock.html", "js/stock.js"), ("compare.html", "js/compare.js"),
                         ("index.html", "js/main.js")):
        html = (ROOT / page).read_text(encoding="utf-8")
        assert html.index('src="js/api.js"') < html.index(f'src="{script}"'), page
