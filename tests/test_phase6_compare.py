"""Phase 6.4: Compare page dashboard (decisions D1–D6 = A).

- D1: 2 to 4 companies chosen with chips, mirrored in ?tickers=.
- D2: three bar charts (return, volatility, max drawdown).
- D3: linear price view kept; return view by default.
- D4: neutral median column from summary.json.
- D5: factual summary of the selection. Ties name every tied company; drawdowns are compared
  by DEPTH (more negative = deeper), as on the stock page (Phase 6.3).
- D6: Spanish dates on the chart (DD/MM axis, DD/MM/AAAA tooltip title).
Company colours are unchanged; lines are also told apart by shape (legend and tooltip).
Every figure comes from the API: no backend, data or contract change.
"""
from __future__ import annotations

import html as html_lib
import json
import re

import pytest

from conftest import ROOT, es_mad, es_pct
from test_phase6_design import TICKER_COLORS, read

V1 = ROOT / "data" / "api" / "v1"
COMPARE = "js/api.js,js/common.js,js/compare.js"
BANNED = ("compr", "vend", "recomend", "aconsej", "previs", "predic", "pronóstic", "subirá",
          "bajará", "oportunidad", "invert", "deberí", "mejor opción", "ganador")

STATE = """({
  selected: selected.slice(), chips: __elements.companyChips.innerHTML,
  hint: __elements.selectionHint.textContent,
  notice: __elements.pageNotice.textContent, noticeHidden: __elements.pageNotice.hidden,
  head: __elements.compareHead.innerHTML, body: __elements.compareBody.innerHTML,
  summary: __elements.summaryList.innerHTML,
  legend: [0, 1, 2, 3].map(i => ({label: __elements['legendLabel' + i].textContent,
    colour: __elements['legendDot' + i].style.background ?? null, hidden: __elements['legendItem' + i].hidden})),
  line: (__charts.filter(c => !c.destroyed && c.config.type === 'line')[0] || null) && (c => ({
    labels: c.config.data.labels,
    datasets: c.config.data.datasets.map(d => ({label: d.label, colour: d.borderColor, style: d.pointStyle,
                                                 data: d.data, tension: d.tension})),
    title: c.config.options.plugins.tooltip.callbacks.title([{dataIndex: 0}]),
    tip: c.config.options.plugins.tooltip.callbacks.label({parsed: {y: 12.5}, dataset: c.config.data.datasets[0]}),
    pointStyle: c.config.options.plugins.tooltip.usePointStyle,
    legendShown: c.config.options.plugins.legend.display,
  }))(__charts.filter(c => !c.destroyed && c.config.type === 'line')[0]),
  bars: __charts.filter(c => !c.destroyed && c.config.type === 'bar').map(c => ({
    labels: c.config.data.labels, data: c.config.data.datasets[0].data,
    colours: c.config.data.datasets[0].backgroundColor, axis: c.config.options.indexAxis,
    tick: c.config.options.scales.x.ticks.callback(-12.5)})),
  barLabels: ['barReturn', 'barVolatility', 'barDrawdown'].map(id => __elements[id].getAttribute('aria-label')),
  aria: __elements.compareChart.getAttribute('aria-label'),
  active: document.activeElement,
  fetched: __fetched, errors: __errors,
})"""


def patch_api(method, body):
    return (f"(() => {{ const orig = CasaAPI.{method}; "
            f"CasaAPI.{method} = (...a) => orig(...a).then(r => ({body})(r)); }})(), ")


def page(run_js, search="", patch="", then=""):
    return run_js(COMPARE, f"{patch}(window.location.search = {search!r}, init())"
                           f".then(async () => {{ {then} return {STATE}; }})")


def load(rel):
    return json.loads((V1 / rel).read_text(encoding="utf-8"))


def metrics(t):
    return load(f"metrics/{t}.json")


def names():
    return {c["ticker"]: c["name"] for c in load("companies.json")}


def es_date(iso):
    y, m, d = iso.split("-")
    return f"{d}/{m}/{y}"


def items(html):
    return re.findall(r"<li>(.*?)</li>", html)


def row_cells(body, label):
    row = re.search(r'<tr><th scope="row">' + re.escape(label) + r"</th>(.*?)</tr>", body).group(1)
    return re.findall(r"<td([^>]*)>(.*?)</td>", row)


def plain(html):
    return html_lib.unescape(re.sub(r'<span class="cell-sub">(.*?)</span>', r" | \1", html))


# ── Python mirror of the summary rules (independent: depth with abs()) ──

def expected_summary(tickers):
    ms = {t: metrics(t) for t in tickers}
    out = []
    specs = [("price_return_pct", "la misma rentabilidad de precio", lambda v: es_pct(v),
              "Mayor rentabilidad de precio", "Menor rentabilidad de precio", lambda v: v),
             ("volatility_annualized_pct", "la misma volatilidad anualizada", lambda v: es_pct(v, signed=False),
              "Mayor volatilidad anualizada", "Menor volatilidad anualizada", lambda v: v),
             ("max_drawdown_pct", "la misma profundidad de máximo drawdown", lambda v: es_pct(v, signed=False),
              "Caída máxima más profunda", "Caída máxima menos profunda", abs)]
    for field, same, fmt, top_intro, bottom_intro, key in specs:
        values = {t: ms[t][field] for t in tickers}
        hi, lo = max(map(key, values.values())), min(map(key, values.values()))
        top = [t for t in tickers if key(values[t]) == hi]
        bottom = [t for t in tickers if key(values[t]) == lo]
        if len(top) == len(tickers):
            out.append(f"Las {len(tickers)} empresas seleccionadas tienen {same} ({fmt(values[top[0]])}).")
            continue
        for intro, group in ((top_intro, top), (bottom_intro, bottom)):
            names_ = ", ".join(group[:-1]) + " y " + group[-1] if len(group) > 1 else group[0]
            sep = ", empatadas: " if len(group) > 1 else ": "
            out.append(f"{intro}{sep}{names_} ({fmt(values[group[0]])}).")
    return out


# ── 1. Selection (D1) ──

@pytest.mark.js
def test_default_selection_and_single_company_list_fetch(run_js):
    got = page(run_js)
    assert got["errors"] == [] and got["notice"] == ""
    assert got["selected"] == ["ATW", "IAM"]
    assert got["fetched"][:2] == ["data/api/v1/companies.json", "data/api/v1/summary.json"]
    assert got["fetched"].count("data/api/v1/companies.json") == 1
    assert got["hint"] == "2 de 4 empresas seleccionadas (mínimo 2)."
    assert len(re.findall(r'data-ticker="', got["chips"])) == 7
    assert 'data-ticker="IAM" aria-pressed="true"' in got["chips"]
    assert 'data-ticker="CIH" aria-pressed="false" title=' in got["chips"]       # none disabled at 2


@pytest.mark.js
@pytest.mark.parametrize("search,expected,notice", [
    ("?tickers=TQM,cih, mng", ["CIH", "MNG", "TQM"], ""),
    ("?tickers=ATW,BCP,CIH,IAM,LBV", ["ATW", "BCP", "CIH", "IAM"],
     "Se muestran las 4 primeras: el máximo es 4."),
    ("?tickers=ATW,ZZZ,IAM", ["ATW", "IAM"], "Empresas no encontradas: «ZZZ»."),
    ("?tickers=ATW,ATW", ["ATW", "IAM"],
     "Se necesitan al menos 2 empresas: se muestra la comparación por defecto."),
    ("?tickers=", ["ATW", "IAM"],
     "Se necesitan al menos 2 empresas: se muestra la comparación por defecto."),
])
def test_selection_from_url(run_js, search, expected, notice):
    got = page(run_js, search)
    assert got["selected"] == expected and got["notice"] == notice and got["errors"] == []


@pytest.mark.js
def test_limits_two_to_four(run_js):
    full = page(run_js, "?tickers=ATW,BCP,CIH,IAM", then="await toggleCompany('MNG');")
    assert full["selected"] == ["ATW", "BCP", "CIH", "IAM"]
    assert full["hint"] == "4 de 4 empresas seleccionadas (mínimo 2). Máximo 4 empresas."
    for t in ("LBV", "MNG", "TQM"):
        assert f'data-ticker="{t}" aria-pressed="false" disabled' in full["chips"]
    low = page(run_js, then="await toggleCompany('IAM');")
    assert low["selected"] == ["ATW", "IAM"]
    assert low["hint"].endswith("Se necesitan al menos 2 empresas.")


@pytest.mark.js
def test_toggle_by_click_keeps_focus_and_fetches_each_company_once(run_js):
    click = ("await __dispatch('companyChips', 'click', {target: {closest: () => "
             "({dataset: {ticker: 'MNG'}, disabled: false})}});")
    got = page(run_js, then=click + " await toggleCompany('MNG'); await toggleCompany('MNG');")
    assert got["selected"] == ["ATW", "IAM", "MNG"]
    assert got["active"] == {"parent": "companyChips", "selector": '[data-ticker="MNG"]'}
    assert got["fetched"].count("data/api/v1/metrics/MNG.json") == 1        # cached per company
    assert got["errors"] == []


# ── 2. Table (every value from the API; D4 median column) ──

@pytest.mark.js
def test_table_values_for_four_companies(run_js):
    tickers = ["ATW", "BCP", "IAM", "LBV"]
    got = page(run_js, "?tickers=" + ",".join(tickers))
    s, ms = load("summary.json"), [metrics(t) for t in tickers]
    heads = re.findall(r'<th scope="col"[^>]*>([^<]+)</th>', got["head"])
    assert heads == ["Métrica"] + tickers + ["Mediana (7 empresas)"]

    def texts(label):
        return [plain(text) for _, text in row_cells(got["body"], label)]

    def classes(label):
        return [attrs for attrs, _ in row_cells(got["body"], label)]

    assert texts("Rentabilidad (precio) 2024") == [es_pct(m["price_return_pct"]) for m in ms] \
        + [es_pct(s["median_price_return_pct"])]
    assert classes("Rentabilidad (precio) 2024")[:4] == \
        [f' class="{"roi-positive" if m["price_return_pct"] > 0 else "roi-negative"}"' for m in ms]
    assert texts("Rentabilidad anualizada")[:4] == ["— | No se anualiza (periodo < 1 año)"] * 4
    for label, field in (("Precio inicial", "first_close"), ("Precio final", "last_close"),
                         ("Cierre más alto", "highest_close"), ("Cierre más bajo", "lowest_close")):
        assert texts(label) == [es_mad(m[field]) for m in ms] + ["—"]
    assert texts("Volatilidad anualizada") == [es_pct(m["volatility_annualized_pct"], signed=False) for m in ms] \
        + [es_pct(s["median_volatility_annualized_pct"], signed=False)]
    assert texts("Máx. drawdown") == [
        f"{es_pct(m['max_drawdown_pct'], signed=False)} | {es_date(m['max_drawdown_peak_date'])} → "
        f"{es_date(m['max_drawdown_trough_date'])}" for m in ms] + [es_pct(s["median_max_drawdown_pct"], signed=False)]
    assert texts("Drawdown actual")[:4] == [es_pct(m["current_drawdown_pct"], signed=False) for m in ms]
    assert texts("Mejor día")[:4] == [f"{es_pct(m['best_day_return_pct'])} | {es_date(m['best_day_date'])}" for m in ms]
    assert texts("Peor día")[:4] == [f"{es_pct(m['worst_day_return_pct'])} | {es_date(m['worst_day_date'])}" for m in ms]
    assert texts("Sesiones al alza")[:4] == [f"{es_pct(m['positive_days_pct'], signed=False)} | de 245" for m in ms]
    labels = {"alcista": "Alcista", "bajista": "Bajista", "mixta": "Mixta"}
    assert texts("Tendencia (SMA 50/200)")[:4] == [f"{labels[m['trend_state']['state']]} | Estado actual" for m in ms]
    # The median column is context: always neutral.
    assert all(attrs == ' class="median-col"' for attrs in
               [classes(label)[-1] for label in ("Rentabilidad (precio) 2024", "Volatilidad anualizada")])
    assert got["body"].count('<tr class="group-row">') == 4


@pytest.mark.js
def test_page_works_without_the_summary(run_js):
    got = page(run_js, patch="(() => { CasaAPI.getSummary = () => Promise.reject(new Error('down')); })(), ")
    assert got["errors"] == [] and got["notice"] == ""
    assert "median-col" not in got["head"] + got["body"]
    assert len(items(got["summary"])) == 6        # the selection summary needs no median


@pytest.mark.js
def test_company_names_are_escaped(run_js):
    patch = patch_api("getCompanies", "list => list.map(c => c.ticker === 'IAM' ? Object.assign(c, {name: '<b>x</b>'}) : c)")
    got = page(run_js, patch=patch)
    assert "<b>" not in got["chips"] + got["head"] and "&lt;b&gt;" in got["chips"]
    assert got["legend"][1]["label"] == "IAM · <b>x</b>"          # textContent: never parsed as HTML


# ── 3. Charts (D2, D3, D6) and legend ──

@pytest.mark.js
def test_line_chart_legend_shapes_and_spanish_dates(run_js):
    tickers = ["BCP", "CIH", "IAM", "TQM"]                      # BCP and TQM: closest colours
    got = page(run_js, "?tickers=" + ",".join(tickers))
    line = got["line"]
    assert [d["label"] for d in line["datasets"]] == tickers
    assert [d["colour"] for d in line["datasets"]] == [TICKER_COLORS[t] for t in tickers]   # palette kept
    assert [d["style"] for d in line["datasets"]] == ["circle", "rect", "triangle", "rectRot"]
    assert {d["tension"] for d in line["datasets"]} == {0}
    for d in line["datasets"]:
        assert d["data"] == metrics(d["label"])["series"]["cumulative_price_return_pct"]
    assert line["labels"][:2] == ["02/01", "03/01"] and line["labels"][-1] == "31/12"
    assert line["title"] == "02/01/2024"
    assert line["tip"] == f"  BCP · {names()['BCP']}: +12,50%" and line["pointStyle"] is True
    assert line["legendShown"] is False                         # HTML legend instead
    assert [x["label"] for x in got["legend"]] == [f"{t} · {names()[t]}" for t in tickers]
    assert [x["colour"] for x in got["legend"]] == [TICKER_COLORS[t] for t in tickers]
    assert [x["hidden"] for x in got["legend"]] == [False] * 4
    assert got["aria"] == ("Rentabilidad acumulada de precio de BCP, CIH, IAM y TQM en 2024, "
                           "desde el primer cierre (%)")
    html = read("compare.html")
    for i, shape in enumerate(["circle", "rect", "triangle", "diamond"]):
        assert f'compare-legend-marker--{shape}" id="legendDot{i}"' in html


@pytest.mark.js
def test_legend_hides_unused_items_and_price_view(run_js):
    got = page(run_js, then="setView('price');")
    assert [x["hidden"] for x in got["legend"]] == [False, False, True, True]
    closes = {r["ticker"]: r for r in load("companies.json")}
    for d in got["line"]["datasets"]:
        assert (d["data"][0], d["data"][-1]) == (closes[d["label"]]["first_close"], closes[d["label"]]["last_close"])
    assert got["aria"] == "Precio de cierre diario de ATW y IAM en 2024 (MAD)"


@pytest.mark.js
def test_bar_charts(run_js):
    tickers = ["ATW", "CIH", "LBV"]
    got = page(run_js, "?tickers=" + ",".join(tickers))
    assert len(got["bars"]) == 3
    for bar, field in zip(got["bars"], ("price_return_pct", "volatility_annualized_pct", "max_drawdown_pct")):
        assert bar["labels"] == tickers and bar["axis"] == "y"
        assert bar["data"] == [metrics(t)[field] for t in tickers]
        assert bar["colours"] == [TICKER_COLORS[t] for t in tickers]
        assert bar["tick"] == "-13%"                              # Spanish format, no decimals
    m = {t: metrics(t) for t in tickers}
    assert got["barLabels"][2] == "Máximo drawdown 2024: " + ", ".join(
        f"{t} {es_pct(m[t]['max_drawdown_pct'], signed=False)}" for t in tickers)


# ── 4. Summary (D5): ties and drawdown depth ──

@pytest.mark.js
@pytest.mark.parametrize("tickers", [["ATW", "IAM"], ["BCP", "CIH", "MNG"], ["ATW", "BCP", "LBV", "TQM"]])
def test_summary_matches_the_rules(run_js, tickers):
    got = page(run_js, "?tickers=" + ",".join(tickers))
    assert items(got["summary"]) == expected_summary(tickers)
    for sentence in items(got["summary"]):
        assert not any(word in sentence.lower() for word in BANNED), sentence


@pytest.mark.js
def test_summary_names_every_tied_company(run_js):
    # ATW, IAM and MNG share the lowest return and the deepest drawdown; CIH leads both others.
    body = ("m => ['ATW', 'IAM', 'MNG'].includes(m.ticker)"
            " ? Object.assign(m, {price_return_pct: 5, max_drawdown_pct: -20}) : m")
    got = page(run_js, "?tickers=ATW,CIH,IAM,MNG", patch_api("getMetrics", body))
    summary = items(got["summary"])
    assert summary[:2] == ["Mayor rentabilidad de precio: CIH (+28,03%).",
                           "Menor rentabilidad de precio, empatadas: ATW, IAM y MNG (+5,00%)."]
    assert summary[4:] == ["Caída máxima más profunda, empatadas: ATW, IAM y MNG (-20,00%).",
                           "Caída máxima menos profunda: CIH (-11,72%)."]
    same = page(run_js, "?tickers=ATW,IAM", patch_api(
        "getMetrics", "m => Object.assign(m, {volatility_annualized_pct: 18})"))
    assert "Las 2 empresas seleccionadas tienen la misma volatilidad anualizada (18,00%)." in items(same["summary"])


@pytest.mark.js
def test_summary_compares_drawdown_depth_not_signed_order(run_js):
    body = ("m => m.ticker === 'ATW' ? Object.assign(m, {max_drawdown_pct: -5})"
            " : m.ticker === 'IAM' ? Object.assign(m, {max_drawdown_pct: -30}) : m")
    got = page(run_js, "?tickers=ATW,IAM", patch_api("getMetrics", body))
    summary = items(got["summary"])
    # -30 is the smaller number but the DEEPER fall; -5 is the shallower one.
    assert "Caída máxima más profunda: IAM (-30,00%)." in summary
    assert "Caída máxima menos profunda: ATW (-5,00%)." in summary


# ── 5. Page text, states and the frontend boundary ──

def test_page_labels_simulated_data_and_no_recommendation():
    html = read("compare.html")
    assert "Datos simulados de 2024 · solo precio, sin dividendos · no constituye una recomendación de inversión." in html
    assert "no son previsiones ni recomendaciones de inversión" in html
    assert "(datos simulados)" in html and "<select" not in html
    assert 'id="companyChips" role="group" aria-label="Empresas a comparar (de 2 a 4)"' in html
    assert 'id="selectionHint" aria-live="polite"' in html


@pytest.mark.js
def test_load_error_resets_the_page(run_js):
    got = page(run_js, then="CasaAPI.getMetrics = () => Promise.reject(new TypeError('Failed to fetch'));"
                            " await setSelection(['CIH', 'MNG']);")
    assert got["line"] is None and got["bars"] == []
    assert "No se pudieron cargar los datos" in got["body"]
    assert items(got["summary"]) == ["Datos no disponibles."]
    assert all(x["hidden"] for x in got["legend"])


def test_compare_script_computes_no_figures():
    src = read("js/compare.js")
    for forbidden in ("Math.", ".toFixed(", "reduce(", "/ first", "Math.sqrt"):
        assert forbidden not in src, forbidden
    assert "const deeper = (a, b) => a < b;" in src          # depth rule, as on the stock page
