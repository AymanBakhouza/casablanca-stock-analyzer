"""Phase 6.1: the eight P1 interface bugs from the Phase 6 audit.

1 colours of daily changes / returns hidden by `.stocks-table td`   5 smoothed price lines
2 stock legend colour fixed to IAM's green                         6 unlabelled daily change
3 today's date shown as the market data date                       7 IAM hard-coded on the market page
4 number formatting depended on the browser language               8 a 0 % return shown in green

Pages run in Node (tests/js/harness.mjs) against the static API v1 files. Data is altered in
memory through CasaAPI wrappers, never on disk. Expected values come from the JSON files.
"""
from __future__ import annotations

import json
import re

import pytest

from conftest import ROOT, TICKERS, es_num, es_pct

V1 = ROOT / "data" / "api" / "v1"
COMMON = "js/api.js,js/common.js"
HOME = COMMON + ",js/main.js"
STOCK = COMMON + ",js/stock.js"
COMPARE = COMMON + ",js/compare.js"
PAGE_SCRIPTS = ["main.js", "stock.js", "compare.js", "watchlist.js"]

TICKER_COLORS = dict(re.findall(r"(\w+): '(#[0-9a-f]{6})'",
                                re.search(r"TICKER_COLORS = \{(.*?)\}", (ROOT / "js/common.js").read_text(),
                                          re.S).group(1)))


def load(name):
    return json.loads((V1 / name).read_text(encoding="utf-8"))


def source(name):
    return (ROOT / "js" / name).read_text(encoding="utf-8")


def css_rule(path, selector):
    """The declarations of the first rule whose selector list is exactly `selector`."""
    text = (ROOT / path).read_text(encoding="utf-8")
    match = re.search(r"(?:^|\})\s*" + re.escape(selector) + r"\s*\{([^}]*)\}", text, re.M)
    assert match, f"{selector} not found in {path}"
    return match.group(1)


def patch_api(method, body):
    """JS that wraps CasaAPI.<method> so its result goes through `body` (a function of r)."""
    return (f"(() => {{ const orig = CasaAPI.{method}; "
            f"CasaAPI.{method} = (...a) => orig(...a).then(r => ({body})(r)); }})(), ")


STOCK_STATE = """({
  text: Object.fromEntries(['currentPrice', 'priceChange', 'priceCaption', 'kpiROI']
                           .map(id => [id, __elements[id].textContent])),
  changeClass: __elements.priceChange.className,
  roiClass: __elements.kpiROI.className,
  table: __elements.dailyTableBody.innerHTML,
  select: __elements.tickerSelect.value,
  legendPrice: __elements.legendPrice.style.background ?? null,
  legendSma: __elements.legendSma.style.background ?? null,
  datasets: __charts.filter(c => !c.destroyed).flatMap(c => c.config.data.datasets
    .map(d => ({label: d.label, color: d.borderColor, tension: d.tension}))),
  notice: __elements.pageNotice.textContent, noticeHidden: __elements.pageNotice.hidden,
  errors: __errors,
})"""

HOME_STATE = """({
  period: __elements.dataPeriod.textContent,
  table: __elements.stocksTableBody.innerHTML,
  chips: __elements.chartChips.innerHTML,
  heroLabel: __elements.heroMiniChart.getAttribute('aria-label'),
  heroCaption: __elements.heroChartCaption.textContent,
  charts: __charts.filter(c => !c.destroyed && c.config.type === 'line').map(c => ({canvas: c.canvasId ?? null,
    datasets: c.config.data.datasets.map(d => ({label: d.label ?? null, color: d.borderColor,
                                                 tension: d.tension, n: d.data.length}))})),
  notice: __elements.pageNotice.textContent, noticeHidden: __elements.pageNotice.hidden,
  errors: __errors,
})"""


def stock(run_js, search="?ticker=IAM", patch=""):
    return run_js(STOCK, f"{patch}(window.location.search = {search!r}, init()).then(() => {STOCK_STATE})")


def home(run_js, patch=""):
    return run_js(HOME, f"{patch}init().then(() => {HOME_STATE})")


def without_iam():
    return patch_api("getCompanies", "list => list.filter(c => c.ticker !== 'IAM')")


# ── Bug 1: cell colours are not overridden by the table rule ──

def test_stocks_table_cells_do_not_set_colour():
    assert "color" not in css_rule("css/style.css", ".stocks-table td")
    assert "color: var(--text)" in css_rule("css/style.css", ".stocks-table")


def test_sign_classes_are_defined_for_every_case():
    for cls in ("variation-positive", "variation-negative", "variation-neutral"):
        assert "color:" in css_rule("css/stock.css", "." + cls)
    for cls in ("roi-positive", "roi-negative", "roi-neutral"):
        assert "color:" in css_rule("css/style.css", "." + cls)
        assert "color:" in css_rule("css/stock.css", ".price-change." + cls)
    old = (ROOT / "css/stock.css").read_text() + source("stock.js")
    assert not re.search(r"variation-(pos|neg|neu)\b", old)


@pytest.mark.js
def test_daily_change_classes(run_js):
    body = ("m => { const d = m.series.daily_return_pct, n = d.length; "
            "d[n - 4] = -1.5; d[n - 3] = 1.5; d[n - 2] = null; d[n - 1] = 0; return m; }")
    got = stock(run_js, patch=patch_api("getMetrics", body))
    cells = re.findall(r'<td class="(variation-\w+)">([^<]+)</td>', got["table"])[:4]
    assert cells == [("variation-neutral", "+0,00%"), ("variation-neutral", "—"),
                     ("variation-positive", "+1,50%"), ("variation-negative", "-1,50%")]


@pytest.mark.js
def test_market_table_return_classes(run_js):
    got = home(run_js)
    for c in load("companies.json"):
        cls = "roi-positive" if c["price_return_pct"] > 0 else "roi-negative"
        assert f'<td class="{cls}">{es_pct(c["price_return_pct"])}</td>' in got["table"]


# ── Bug 2: legend colours follow the lines ──

@pytest.mark.js
@pytest.mark.parametrize("ticker", ["ATW", "IAM"])
def test_legend_matches_lines(run_js, ticker):
    got = stock(run_js, f"?ticker={ticker}")
    # Phase 6.3: price, SMA 20, SMA 50, SMA 200, best-day and worst-day markers.
    price, sma = got["datasets"][:2]
    assert len(got["datasets"]) == 6
    assert got["legendPrice"] == price["color"] == TICKER_COLORS[ticker]
    # Phase 6.2 (D2): the moving average uses the neutral CHART_THEME.sma, never a company colour.
    assert got["legendSma"] == sma["color"] == re.search(r"sma: '(#[0-9a-f]{6})'", source("common.js")).group(1)
    assert sma["color"] not in TICKER_COLORS.values()
    assert "#00c896" not in (ROOT / "stock.html").read_text()


# ── Bug 3: the data period comes from meta.json ──

@pytest.mark.js
def test_market_period_comes_from_meta(run_js):
    start, end = load("meta.json")["date_range"]["start"], load("meta.json")["date_range"]["end"]
    expected = "/".join(reversed(start.split("-"))) + " – " + "/".join(reversed(end.split("-")))
    got = home(run_js)
    assert got["errors"] == []
    assert got["period"] == f"Periodo de datos simulados: {expected}"
    assert got["period"] == "Periodo de datos simulados: 02/01/2024 – 31/12/2024"


def test_no_current_date_in_market_page():
    text = source("main.js")
    assert "new Date(" not in text and "toLocaleDateString" not in text and "fechaHoy" not in text
    assert 'id="dataPeriod"' in (ROOT / "index.html").read_text() and "fechaHoy" not in (ROOT / "index.html").read_text()


# ── Bug 4: Spanish number formatting ──

@pytest.mark.js
def test_spanish_formatters(run_js):
    got = run_js(COMMON, """({
      num: [CasaUI.fmtNumber(457.1), CasaUI.fmtNumber(-0), CasaUI.fmtNumber(-0.001), CasaUI.fmtNumber(null),
            CasaUI.fmtNumber(undefined), CasaUI.fmtNumber(NaN), CasaUI.fmtNumber(12345.675), CasaUI.fmtNumber(2.5, 0)],
      int: [CasaUI.fmtInt(230270), CasaUI.fmtInt(1722), CasaUI.fmtInt(1234567), CasaUI.fmtInt(null)],
      pct: [CasaUI.fmtPct(16.2), CasaUI.fmtPct(-16), CasaUI.fmtPct(0), CasaUI.fmtPct(-0.001),
            CasaUI.fmtPct(20.7492, 2, false), CasaUI.fmtPct(0.9, 1), CasaUI.fmtPct(null)],
      mad: [CasaUI.fmtMAD(457.1), CasaUI.fmtMAD(12345.6), CasaUI.fmtMAD(null)],
      date: [CasaUI.fmtDate('2024-12-31'), CasaUI.fmtDate('2024-1-2'), CasaUI.fmtDate(null)],
    })""")
    assert got["num"] == ["457,10", "0,00", "0,00", "—", "—", "—", "12.345,68", "3"]
    assert got["int"] == ["230.270", "1722", "1.234.567", "—"]
    assert got["pct"] == ["+16,20%", "-16,00%", "+0,00%", "+0,00%", "20,75%", "+0,9%", "—"]
    assert got["mad"] == ["457,10 MAD", "12.345,60 MAD", "—"]
    assert got["date"] == ["31/12/2024", "—", "—"]
    # The Python helpers used across the tests agree with the browser formatter.
    assert [es_num(457.1), es_num(-0.001), es_num(12345.675), es_num(230270, 0), es_num(1722, 0)] == \
           ["457,10", "0,00", "12.345,68", "230.270", "1722"]


@pytest.mark.js
def test_volume_uses_spanish_grouping(run_js):
    prices = load("prices/ATW.json")
    rows = prices["rows"] if isinstance(prices, dict) else prices
    last = rows[-1]
    assert last["date"] == "2024-12-31" and last["volume"] == 230270
    got = stock(run_js, "?ticker=ATW")
    assert '<td class="num cell-muted">230.270</td>' in got["table"]  # Phase 6.2: classes, no inline style


@pytest.mark.js
@pytest.mark.parametrize("ticker", ["ATW", "TQM"])
def test_daily_table_dates_are_day_first(run_js, ticker):
    """Phase 6.8 (m1): the daily table writes DD/MM/YYYY like every other date, never ISO."""
    rows = load(f"prices/{ticker}.json")
    rows = rows["rows"] if isinstance(rows, dict) else rows
    got = stock(run_js, f"?ticker={ticker}")
    dates = re.findall(r'<tr>\s*<td class="num cell-muted">([^<]+)</td>', got["table"])
    expected = ["/".join(reversed(r["date"].split("-"))) for r in reversed(rows[-30:])]
    assert dates == expected and dates[0] == "31/12/2024"
    assert not re.search(r"\d{4}-\d{2}-\d{2}", got["table"])


@pytest.mark.js
def test_tooltips_and_axes_use_spanish_format(run_js):
    call = """(c => ({tick: c.config.options.scales.y.ticks.callback(12345),
      label: c.config.options.plugins.tooltip.callbacks.label({parsed: {y: 457.1}, dataset: {label: 'ATW'}})}))"""
    main = "__charts.filter(c => c.config.type === 'line' && c.config.data.datasets[0].label)[0]"  # 6.5
    home_got = run_js(HOME, f"init().then(() => {call}({main}))")
    assert home_got == {"tick": "12.345 MAD", "label": "  457,10 MAD"}
    stock_got = run_js(STOCK, f"(window.location.search = '?ticker=ATW', init()).then(() => {call}(__charts[0]))")
    assert stock_got == {"tick": "12.345 MAD", "label": "  ATW: 457,10 MAD"}
    line = "__charts.filter(c => !c.destroyed && c.config.type === 'line')[0]"  # 6.4: + bar charts
    compare = ("init()"
               f".then(() => {{ const r = {call}({line}); setView('price');"
               f" return [r, {call}({line})]; }})")
    ret, price = run_js(COMPARE, compare)
    assert ret == {"tick": "12.345%", "label": "  ATW: +457,10%"}
    assert price == {"tick": "12.345 MAD", "label": "  ATW: 457,10 MAD"}


def test_no_raw_number_formatting_in_pages():
    for name in PAGE_SCRIPTS:
        text = source(name)
        assert ".toFixed(" not in text and ".toLocaleString(" not in text, name


# ── Bug 5: straight price lines ──

@pytest.mark.js
def test_all_chart_lines_are_straight(run_js):
    tensions = [d["tension"] for c in home(run_js)["charts"] for d in c["datasets"]]
    tensions += [d["tension"] for d in stock(run_js, "?ticker=ATW")["datasets"]]
    compare = ("init()"
               ".then(() => { const t = () => __charts.filter(c => !c.destroyed && c.config.type === 'line')"
               ".flatMap(c => c.config.data.datasets.map(d => d.tension));"
               " const r = t(); setView('price'); return r.concat(t()); })")
    tensions += run_js(COMPARE, compare)
    assert len(tensions) == 2 + 6 + 4 and set(tensions) == {0}  # stock: 6 datasets (Phase 6.3)


def test_no_smoothing_left_in_source():
    for name in PAGE_SCRIPTS + ["common.js"]:
        values = re.findall(r"tension:\s*([^,\s}]+)", source(name))
        assert all(v == "0" for v in values), (name, values)


# ── Bug 6: the stock header says which day the price and change belong to ──

@pytest.mark.js
@pytest.mark.parametrize("ticker", TICKERS)
def test_stock_header_caption_names_the_close_date(run_js, ticker):
    m = load(f"metrics/{ticker}.json")
    got = stock(run_js, f"?ticker={ticker}")
    day = "/".join(reversed(m["end_date"].split("-")))
    assert got["text"]["priceCaption"] == f"Cierre del {day} · variación diaria (datos simulados)"
    assert got["text"]["currentPrice"] == es_num(m["last_close"])
    assert got["text"]["priceChange"] == es_pct(m["series"]["daily_return_pct"][-1])


@pytest.mark.js
@pytest.mark.parametrize("value,cls", [(1.25, "roi-positive"), (-1.25, "roi-negative"),
                                       (0, "roi-neutral"), (None, "roi-neutral")])
def test_price_change_class_follows_sign(run_js, value, cls):
    body = f"m => {{ const d = m.series.daily_return_pct; d[d.length - 1] = {json.dumps(value)}; return m; }}"
    got = stock(run_js, patch=patch_api("getMetrics", body))
    assert got["changeClass"] == f"price-change {cls}"
    assert got["text"]["priceChange"] == es_pct(value)


@pytest.mark.js
def test_missing_last_close_shows_dash(run_js):
    got = stock(run_js, patch=patch_api("getMetrics", "m => Object.assign(m, {last_close: null})"))
    assert got["errors"] == [] and got["text"]["currentPrice"] == "—"


@pytest.mark.js
def test_empty_state_clears_caption(run_js):
    got = stock(run_js, "?ticker=ZZZ")
    assert got["noticeHidden"] is False and got["text"]["priceCaption"] == ""


# ── Bug 7: no hard-coded IAM ──

@pytest.mark.js
def test_default_ticker(run_js):
    got = run_js(COMMON, """[CasaUI.defaultTicker([{ticker: 'ATW'}, {ticker: 'IAM'}]),
      CasaUI.defaultTicker([{ticker: 'ATW'}, {ticker: 'BCP'}]), CasaUI.defaultTicker([]),
      CasaUI.defaultTicker(null), CasaUI.defaultTicker([{ticker: 'ATW'}], 'ATW')]""")
    assert got == ["IAM", "ATW", None, None, "ATW"]


@pytest.mark.js
def test_hero_colour_matches_company(run_js):
    # Phase 6.2 (D1): company colours only on chart lines with a legend; the hero chart is neutral
    # and its caption names the company and the period.
    got = home(run_js)
    hero, main = got["charts"]
    assert main["datasets"][0]["color"] == TICKER_COLORS["IAM"]
    assert hero["datasets"][0]["color"] == re.search(r"heroLine: '(#[0-9a-f]{6})'", source("common.js")).group(1)
    assert hero["datasets"][0]["color"] not in TICKER_COLORS.values()
    assert got["heroLabel"] == "Evolución del precio de cierre de IAM en 2024"
    assert got["heroCaption"] == "IAM · Maroc Telecom · 02/01/2024 – 31/12/2024"


@pytest.mark.js
def test_market_page_without_iam(run_js):
    got = home(run_js, without_iam())
    first = next(c["ticker"] for c in load("companies.json") if c["ticker"] != "IAM")
    assert got["errors"] == [] and got["notice"] == ""  # no load-error or "not found" notice
    hero, main = got["charts"]
    assert main["datasets"][0]["label"] == first and hero["datasets"][0]["n"] == main["datasets"][0]["n"] > 0
    assert main["datasets"][0]["color"] == TICKER_COLORS[first]
    assert hero["datasets"][0]["color"] not in TICKER_COLORS.values()  # Phase 6.2: neutral hero
    assert got["heroLabel"] == f"Evolución del precio de cierre de {first} en 2024"
    assert got["heroCaption"].startswith(f"{first} · ")
    assert f'data-ticker="{first}" aria-pressed="true"' in got["chips"]
    assert "IAM" not in got["table"]


@pytest.mark.js
def test_stock_page_without_iam_and_no_param(run_js):
    got = stock(run_js, "", without_iam())
    first = next(c["ticker"] for c in load("companies.json") if c["ticker"] != "IAM")
    assert got["errors"] == [] and got["notice"] == ""  # no load-error or "not found" notice
    assert got["select"] == first and got["datasets"][0]["label"] is not None


def test_no_fixed_brand_colour_outside_common():
    for name in PAGE_SCRIPTS:
        text = source(name)
        assert "#00c896" not in text and "0,200,150" not in text, name
        assert not re.search(r"\[\s*'IAM'\s*\]|data\['IAM'\]|\(\s*companies\s*,\s*'IAM'\s*\)", text), name


# ── Bug 8: zero and missing returns are neutral ──

@pytest.mark.js
def test_market_table_zero_and_missing_returns_are_neutral(run_js):
    body = ("list => list.map(c => c.ticker === 'ATW' ? Object.assign(c, {price_return_pct: 0})"
            " : c.ticker === 'BCP' ? Object.assign(c, {price_return_pct: null}) : c)")
    got = home(run_js, patch_api("getCompanies", body))
    assert '<td class="roi-neutral">+0,00%</td>' in got["table"]
    assert '<td class="roi-neutral">—</td>' in got["table"]


@pytest.mark.js
@pytest.mark.parametrize("value,cls", [(12.5, "roi-positive"), (-3.2, "roi-negative"),
                                       (0, "roi-neutral"), (None, "roi-neutral")])
def test_stock_roi_kpi_colour(run_js, value, cls):
    # Phase 6.2: the colour comes from the shared sign class (CSS tokens), not an inline style.
    got = stock(run_js, patch=patch_api("getMetrics", f"m => Object.assign(m, {{price_return_pct: {json.dumps(value)}}})"))
    assert got["roiClass"] == f"kpi-value {cls}" and got["text"]["kpiROI"] == es_pct(value)
