"""Phase 6.5: Market page dashboard (decisions D1–D5 = A).

- D1: cards = median return · best and worst return (every tied company) · median volatility ·
  median max drawdown, all served by the API (summary.json, companies.json).
- D2: bar chart of the 2024 price return of every company, highest first, company colours.
- D3: table with volatility and max drawdown (metrics/<T>.json), sortable headers with aria-sort,
  a sticky company column, caption and header scopes; drawdowns sort by DEPTH.
- D4: metrics up front, prices only for the chart's company (cached); a failed price file
  leaves the cards and the table intact.
- D5: Spanish dates on the price chart (DD/MM axis, DD/MM/AAAA tooltip title).
Market chips are 44 px touch targets without changing the shared .chip style.
"""
from __future__ import annotations

import json
import re

import pytest

from conftest import ROOT, es_mad, es_pct
from test_phase6_design import STYLE, TICKER_COLORS, read, rules

V1 = ROOT / "data" / "api" / "v1"
HOME = "js/api.js,js/common.js,js/main.js"

STATE = """({
  cards: Object.fromEntries(['medianReturn', 'bestStock', 'bestReturn', 'worstStock', 'worstReturn',
    'medianVolatility', 'medianDrawdown', 'companyCount', 'dataPeriod']
    .map(id => [id, {text: __elements[id].textContent, cls: __elements[id].className}])),
  table: __elements.stocksTableBody.innerHTML,
  chips: __elements.chartChips.innerHTML,
  sort: Object.fromEntries(['name', 'sector', 'first', 'last', 'return', 'volatility', 'drawdown']
    .map(k => [k, __elements['sort-' + k].getAttribute('aria-sort')])),
  sortStatus: __elements.sortStatus.textContent,
  chartStatus: {text: __elements.chartStatus.textContent, hidden: __elements.chartStatus.hidden},
  heroCaption: __elements.heroChartCaption.textContent,
  bars: __charts.filter(c => !c.destroyed && c.config.type === 'bar').map(c => ({
    labels: c.config.data.labels, data: c.config.data.datasets[0].data,
    colours: c.config.data.datasets[0].backgroundColor, axis: c.config.options.indexAxis,
    tick: c.config.options.scales.x.ticks.callback(-12.5),
    tip: c.config.options.plugins.tooltip.callbacks.label({dataIndex: 0, parsed: {x: 28.03}})}))[0] || null,
  barsLabel: __elements.returnBars.getAttribute('aria-label'),
  main: (c => c && ({label: c.config.data.datasets[0].label, labels: c.config.data.labels,
    n: c.config.data.datasets[0].data.length, colour: c.config.data.datasets[0].borderColor,
    title: c.config.options.plugins.tooltip.callbacks.title([{dataIndex: 59}]),
    tip: c.config.options.plugins.tooltip.callbacks.label({parsed: {y: 457.1}})}))(
    __charts.filter(c => !c.destroyed && c.config.type === 'line' && c.config.data.datasets[0].label)[0]) ?? null,
  active: document.activeElement,
  notice: __elements.pageNotice.textContent,
  fetched: __fetched, errors: __errors,
})"""


def patch_api(method, body):
    return (f"(() => {{ const orig = CasaAPI.{method}; "
            f"CasaAPI.{method} = (...a) => orig(...a).then(r => ({body})(r)); }})(), ")


def page(run_js, patch="", then=""):
    return run_js(HOME, f"{patch}init().then(async () => {{ {then} return {STATE}; }})")


def load(rel):
    return json.loads((V1 / rel).read_text(encoding="utf-8"))


COMPANIES = load("companies.json")
SUMMARY = load("summary.json")
METRICS = {c["ticker"]: load(f"metrics/{c['ticker']}.json") for c in COMPANIES}


def rows(table):
    """[(ticker, [(class, text), …])] in table order."""
    out = []
    for tr in re.findall(r"<tr>(.*?)</tr>", table, re.S):
        ticker = re.search(r'<span class="ticker-badge">([^<]+)</span>', tr).group(1)
        cells = re.findall(r'<td(?: class="([^"]*)")?(?: title="[^"]*")?>(.*?)</td>', tr, re.S)
        out.append((ticker, cells))
    return out


def order(table):
    return [t for t, _ in rows(table)]


def click_sort(key):
    return (f"await __dispatch('stocksHead', 'click', {{target: {{closest: () => "
            f"({{dataset: {{sort: '{key}'}}}})}}}});")


# ── 1. Cards (D1) ──

@pytest.mark.js
def test_cards_come_from_summary_and_companies(run_js):
    got = page(run_js)
    c = got["cards"]
    assert got["errors"] == [] and got["notice"] == ""
    assert c["medianReturn"] == {"text": es_pct(SUMMARY["median_price_return_pct"]), "cls": "card-value roi-positive"}
    best = max(COMPANIES, key=lambda x: x["price_return_pct"])
    worst = min(COMPANIES, key=lambda x: x["price_return_pct"])
    assert best["ticker"] == SUMMARY["best_performer"]["ticker"]          # same answer as the summary
    assert c["bestStock"]["text"] == best["ticker"]
    assert c["bestReturn"] == {"text": es_pct(best["price_return_pct"]), "cls": "card-pair-value roi-positive"}
    assert c["worstStock"]["text"] == worst["ticker"]
    assert c["worstReturn"] == {"text": es_pct(worst["price_return_pct"]), "cls": "card-pair-value roi-negative"}
    assert c["medianVolatility"]["text"] == es_pct(SUMMARY["median_volatility_annualized_pct"], signed=False) == "19,25%"
    assert c["medianDrawdown"] == {"text": es_pct(SUMMARY["median_max_drawdown_pct"], signed=False),
                                   "cls": "card-value roi-negative"}
    assert c["companyCount"]["text"] == "7 empresas"
    assert c["dataPeriod"]["text"] == "Periodo de datos simulados: 02/01/2024 – 31/12/2024"


@pytest.mark.js
def test_best_and_worst_name_every_tied_company(run_js):
    body = ("list => list.map(c => ['ATW', 'IAM', 'MNG'].includes(c.ticker) ? Object.assign(c, {price_return_pct: 30})"
            " : ['BCP', 'LBV'].includes(c.ticker) ? Object.assign(c, {price_return_pct: -40}) : c)")
    got = page(run_js, patch_api("getCompanies", body))
    c = got["cards"]
    assert c["bestStock"]["text"] == "ATW, IAM y MNG (empate)" and c["bestReturn"]["text"] == "+30,00%"
    assert c["worstStock"]["text"] == "BCP y LBV (empate)" and c["worstReturn"]["text"] == "-40,00%"


@pytest.mark.js
def test_cards_with_missing_and_zero_values(run_js):
    body = "list => list.map(c => Object.assign(c, {price_return_pct: c.ticker === 'ATW' ? 0 : null}))"
    summ = "s => Object.assign(s, {median_max_drawdown_pct: 0, median_volatility_annualized_pct: null})"
    got = page(run_js, patch_api("getCompanies", body) + patch_api("getSummary", summ))
    c = got["cards"]
    assert c["bestStock"]["text"] == c["worstStock"]["text"] == "ATW"          # missing values are skipped
    assert c["bestReturn"] == {"text": "+0,00%", "cls": "card-pair-value roi-neutral"}
    assert c["medianDrawdown"] == {"text": "0,00%", "cls": "card-value"}
    assert c["medianVolatility"]["text"] == "—"


# ── 2. Return bars (D2) ──

@pytest.mark.js
def test_return_bars_are_sorted_with_company_colours(run_js):
    got = page(run_js)
    ranked = sorted(COMPANIES, key=lambda x: -x["price_return_pct"])
    bars = got["bars"]
    assert bars["labels"] == [x["ticker"] for x in ranked] and bars["axis"] == "y"
    assert bars["data"] == [x["price_return_pct"] for x in ranked]
    assert bars["colours"] == [TICKER_COLORS[x["ticker"]] for x in ranked]     # palette unchanged
    assert bars["tick"] == "-13%"
    assert bars["tip"] == f"  {ranked[0]['ticker']} · {ranked[0]['name']}: +28,03%"
    assert got["barsLabel"] == "Rentabilidad de precio 2024, de mayor a menor: " + ", ".join(
        f"{x['ticker']} {es_pct(x['price_return_pct'])}" for x in ranked)


@pytest.mark.js
def test_return_bars_ties_keep_list_order_and_missing_go_last(run_js):
    body = ("list => list.map(c => c.ticker === 'ATW' ? Object.assign(c, {price_return_pct: null})"
            " : ['MNG', 'BCP'].includes(c.ticker) ? Object.assign(c, {price_return_pct: 50}) : c)")
    got = page(run_js, patch_api("getCompanies", body))
    assert got["bars"]["labels"][:2] == ["BCP", "MNG"] and got["bars"]["labels"][-1] == "ATW"
    assert got["bars"]["data"][-1] is None


# ── 3. Table (D3) ──

@pytest.mark.js
def test_table_shows_risk_columns_from_metrics(run_js):
    got = page(run_js)
    assert order(got["table"]) == [c["ticker"] for c in COMPANIES]           # list order until sorted
    for (ticker, cells), c in zip(rows(got["table"]), COMPANIES):
        m = METRICS[ticker]
        texts = [text for _, text in cells]
        assert texts[1:4] == [es_mad(c["first_close"]), es_mad(c["last_close"]), es_pct(c["price_return_pct"])]
        assert texts[4] == es_pct(m["volatility_annualized_pct"], signed=False)
        assert texts[5] == es_pct(m["max_drawdown_pct"], signed=False)
        assert cells[4][0] == "num" and cells[5][0] == "num roi-negative"
    assert got["table"].count('<th scope="row">') == 7
    assert 'aria-label="Ver análisis de Attijariwafa Bank"' in got["table"]
    assert set(got["sort"].values()) == {"none"}


@pytest.mark.js
@pytest.mark.parametrize("key,field,source", [
    ("return", "price_return_pct", "c"), ("first", "first_close", "c"), ("last", "last_close", "c"),
    ("volatility", "volatility_annualized_pct", "m")])
def test_numeric_sorting_both_directions(run_js, key, field, source):
    value = (lambda t: METRICS[t][field]) if source == "m" else (lambda t: next(c[field] for c in COMPANIES if c["ticker"] == t))
    tickers = [c["ticker"] for c in COMPANIES]
    once = page(run_js, then=click_sort(key))
    assert order(once["table"]) == sorted(tickers, key=value, reverse=True)
    assert once["sort"][key] == "descending" and list(once["sort"].values()).count("none") == 6
    twice = page(run_js, then=click_sort(key) + click_sort(key))
    assert order(twice["table"]) == sorted(tickers, key=value)
    assert twice["sort"][key] == "ascending" and twice["sortStatus"].endswith("de menor a mayor.")


@pytest.mark.js
def test_drawdown_sorts_by_depth(run_js):
    # Patched so that signed order and depth disagree in an obvious way.
    body = ("m => Object.assign(m, {max_drawdown_pct: {ATW: -5, BCP: -30, CIH: -12, IAM: 0, LBV: -30,"
            " MNG: -1, TQM: -20}[m.ticker]})")
    got = page(run_js, patch_api("getMetrics", body), click_sort("drawdown"))
    assert order(got["table"]) == ["BCP", "LBV", "TQM", "CIH", "ATW", "MNG", "IAM"]   # deepest first; ties in list order
    assert got["sort"]["drawdown"] == "descending"
    assert got["sortStatus"] == ("Ordenado por Máx. drawdown: de la caída más profunda a la menos profunda.")
    back = page(run_js, patch_api("getMetrics", body), click_sort("drawdown") + click_sort("drawdown"))
    assert order(back["table"]) == ["IAM", "MNG", "ATW", "CIH", "TQM", "BCP", "LBV"]
    assert back["sortStatus"].endswith("de la caída menos profunda a la más profunda.")
    real = page(run_js, then=click_sort("drawdown"))
    tickers = [c["ticker"] for c in COMPANIES]
    assert order(real["table"]) == sorted(tickers, key=lambda t: abs(METRICS[t]["max_drawdown_pct"]), reverse=True)


@pytest.mark.js
def test_text_sorting_and_missing_values_last(run_js):
    name = page(run_js, then=click_sort("name"))
    assert order(name["table"]) == [c["ticker"] for c in sorted(COMPANIES, key=lambda c: c["name"].lower())]
    assert name["sort"]["name"] == "ascending" and name["sortStatus"].endswith("de la A a la Z.")
    body = "m => m.ticker === 'CIH' ? Object.assign(m, {volatility_annualized_pct: null}) : m"
    for clicks in (1, 2):
        got = page(run_js, patch_api("getMetrics", body), click_sort("volatility") * clicks)
        assert order(got["table"])[-1] == "CIH"


@pytest.mark.js
def test_failed_metrics_only_empty_their_cells(run_js):
    patch = ("(() => { const orig = CasaAPI.getMetrics; CasaAPI.getMetrics = t => t === 'MNG' "
             "? Promise.reject(new TypeError('Failed to fetch')) : orig(t); })(), ")
    got = page(run_js, patch)
    mng = dict(rows(got["table"]))["MNG"]
    assert [text for _, text in mng][4:6] == ["—", "—"]
    assert 'title="Datos no disponibles"' in got["table"]
    assert got["cards"]["medianVolatility"]["text"] == "19,25%" and got["notice"] == ""
    assert len(got["errors"]) == 1 and "métricas de MNG" in got["errors"][0]


# ── 4. Price chart: loading, failures, dates, chips (D4, D5) ──

@pytest.mark.js
def test_prices_load_per_company_and_are_cached(run_js):
    click = "await __dispatch('chartChips', 'click', {target: {closest: () => ({dataset: {ticker: 'MNG'}})}});"
    got = page(run_js, then=click + " await selectChip('IAM'); await selectChip('MNG');")
    prices = [u for u in got["fetched"] if "/prices/" in u]
    assert prices == ["data/api/v1/prices/IAM.json", "data/api/v1/prices/MNG.json"]
    assert got["main"]["label"] == "MNG" and got["main"]["colour"] == TICKER_COLORS["MNG"]
    assert 'data-ticker="MNG" aria-pressed="true"' in got["chips"]


@pytest.mark.js
def test_chip_click_keeps_keyboard_focus(run_js):
    click = "await __dispatch('chartChips', 'click', {target: {closest: () => ({dataset: {ticker: 'CIH'}})}});"
    got = page(run_js, then=click)
    assert got["active"] == {"parent": "chartChips", "selector": '[data-ticker="CIH"]'}


@pytest.mark.js
def test_late_price_response_is_ignored(run_js):
    then = "const slow = selectChip('LBV'); await selectChip('ATW'); await slow;"
    got = page(run_js, then=then)
    assert got["main"]["label"] == "ATW" and 'data-ticker="ATW" aria-pressed="true"' in got["chips"]


@pytest.mark.js
def test_failed_price_file_keeps_cards_and_table(run_js):
    patch = ("(() => { const orig = CasaAPI.getPrices; CasaAPI.getPrices = t => t === 'IAM' "
             "? Promise.reject(new TypeError('Failed to fetch')) : orig(t); })(), ")
    got = page(run_js, patch)
    assert got["main"] is None and got["chartStatus"]["hidden"] is False
    assert got["chartStatus"]["text"] == "No se pudo cargar el precio de IAM. El resto de la página sigue disponible."
    assert got["heroCaption"] == "Gráfico no disponible"
    assert got["notice"] == "" and len(rows(got["table"])) == 7
    assert got["cards"]["medianReturn"]["text"] == "+0,90%" and got["bars"] is not None
    # Another company still works, and the message goes away.
    other = page(run_js, patch, "await selectChip('ATW');")
    assert other["main"]["label"] == "ATW" and other["chartStatus"]["hidden"] is True


@pytest.mark.js
def test_price_chart_uses_spanish_dates(run_js):
    got = page(run_js)
    main = got["main"]
    dates = load("prices/IAM.json")["rows"]
    assert main["n"] == len(dates)
    assert main["labels"][:2] == ["02/01", "03/01"] and main["labels"][-1] == "31/12"
    d = dates[59]["date"].split("-")
    assert main["title"] == f"{d[2]}/{d[1]}/{d[0]}"
    assert main["tip"] == "  457,10 MAD"


@pytest.mark.js
@pytest.mark.parametrize("failure", ["status:404", "network-error"])
def test_core_failure_shows_the_full_error_state(run_js, failure):
    got = run_js(HOME, f"init().then(() => {STATE})", fetch_override=failure)
    assert "No se pudieron cargar los datos" in got["notice"] and "error-row" in got["table"]
    assert got["bars"] is None and got["main"] is None and got["chips"] == ""
    assert len(got["errors"]) == 1


# ── 5. Markup, styles and the frontend boundary ──

def test_table_markup_is_accessible():
    html = read("index.html")
    assert '<caption class="visually-hidden">' in html
    assert html.count('<th scope="col"') == 8
    assert len(re.findall(r'class="sort-btn" data-sort="(\w+)"', html)) == 7
    assert 'aria-sort="none"' in html and 'id="sortStatus" aria-live="polite"' in html
    assert 'id="totalRows"' not in html and ">#<" not in html
    assert 'id="chartStatus" role="status" hidden' in html


def test_market_chips_are_44px_without_changing_shared_chips():
    found = {sel.strip(): body for sel, body in rules(STYLE)}
    assert "min-height: 44px" in found[".market-chips .chip"] and "min-width: 44px" in found[".market-chips .chip"]
    assert "min-height: 32px" in found[".chip"]
    assert 'class="chart-controls market-chips" id="chartChips"' in read("index.html")
    for page_ in ("stock.html", "compare.html", "watchlist.html"):
        assert "market-chips" not in read(page_)


def test_mobile_hero_is_shorter():
    block = STYLE[STYLE.rindex("@media (max-width: 600px)"):]
    assert ".hero-chart-preview { display: none; }" in block
    assert ".hero-title { font-size: var(--fs-2xl);" in block
    sticky = [b for s, b in rules(STYLE) if ".stocks-table tbody th" in {x.strip() for x in s.split(",")}
              and "position: sticky" in b]
    assert sticky, "the company column must stay visible when the table scrolls"


def test_market_script_computes_no_figures():
    src = read("js/main.js")
    for forbidden in ("Math.log", "Math.sqrt", "Math.abs", ".toFixed(", "/ first", "reduce("):
        assert forbidden not in src, forbidden
    # The only Math.* left is the count-up animation of the median card.
    assert set(re.findall(r"Math\.\w+", src)) == {"Math.min", "Math.pow"}
    assert "const deeper = (a, b) => a < b;" in src
