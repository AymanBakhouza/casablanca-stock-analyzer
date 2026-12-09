"""Phase 6.3: stock page analysis (decisions D1–D4 = A).

- D1: summary schema 1.3 adds the medians of volatility and max drawdown (backend). The stock
  page places a company relative to them; drawdowns are negative, so their DEPTH is compared.
- D2: no drawdown series or chart.
- D3: SMA 20 on by default; SMA 50 and SMA 200 available as toggles (price view only).
- D4: best and worst day markers in the gain and loss colours.

The page computes no financial figure: every number comes from the API (metrics + summary).
"""
from __future__ import annotations

import json
import re
import statistics

import pytest

from conftest import ROOT, TICKERS, es_mad, es_num, es_pct
from test_phase6_design import CHART_THEME, TICKER_COLORS, TOKENS, contrast, delta_e, read

V1 = ROOT / "data" / "api" / "v1"
STOCK = "js/api.js,js/common.js,js/stock.js"

NEW_KPIS = ["kpiCurrentDrawdown", "kpiBestDay", "kpiWorstDay", "kpiPositiveDays",
            "kpiSma20", "kpiSma50", "kpiSma200"]
NEW_SUBS = ["kpiHighestClose", "kpiLowestClose", "kpiVolCompare", "kpiDrawdownCompare",
            "kpiCurrentDrawdownNote", "kpiBestDayDate", "kpiWorstDayDate", "kpiPositiveDaysCount"]
BANNED = ("compr", "vend", "recomend", "aconsej", "previs", "predic", "pronóstic", "subirá",
          "bajará", "objetivo", "oportunidad", "invert", "deberí")

STATE = """({
  text: Object.fromEntries(%s.map(id => [id, __elements[id].textContent])),
  cls: Object.fromEntries(%s.map(id => [id, __elements[id].className])),
  titles: {vol: __elements.kpiVolCompare.title, dd: __elements.kpiDrawdownCompare.title},
  obs: __elements.observationList.innerHTML,
  hint: __elements.chartHint.textContent,
  label: __elements.stockChart.getAttribute('aria-label'),
  legendLabel: __elements.legendPriceLabel.textContent,
  legend: Object.fromEntries(['legendBest', 'legendWorst', 'legendSma', 'legendSma50', 'legendSma200']
    .map(id => [id, __elements[id].style.background ?? null])),
  legendHidden: Object.fromEntries([20, 50, 200].map(k => [k, __elements['legendItemSma' + k].hidden])),
  buttons: Object.fromEntries(['viewPrice', 'viewReturn', 'toggleSma20', 'toggleSma50', 'toggleSma200']
    .map(id => [id, {pressed: __elements[id].getAttribute('aria-pressed'), disabled: __elements[id].disabled,
                     active: __elements[id].classList.contains('active')}])),
  live: __charts.filter(c => !c.destroyed).length,
  datasets: (__charts.filter(c => !c.destroyed)[0]?.config.data.datasets ?? []).map(d => ({
    label: d.label, color: d.borderColor, hidden: d.hidden ?? false, dash: d.borderDash ?? null,
    showLine: d.showLine ?? true, data: d.data})),
  fetched: __fetched, errors: __errors,
  notice: __elements.pageNotice.textContent, noticeHidden: __elements.pageNotice.hidden,
})""" % (json.dumps(["kpiAnnualized", "kpiVol", "kpiDrawdown"] + NEW_KPIS + NEW_SUBS),
         json.dumps(NEW_KPIS))


def patch_api(method, body):
    return (f"(() => {{ const orig = CasaAPI.{method}; "
            f"CasaAPI.{method} = (...a) => orig(...a).then(r => ({body})(r)); }})(), ")


def page(run_js, ticker="IAM", patch="", actions=""):
    return run_js(STOCK, f"{patch}(window.location.search = '?ticker={ticker}', init())"
                         f".then(async () => {{ {actions} return {STATE}; }})")


def click(*ids):
    return " ".join(f"await __dispatch('{i}', 'click');" for i in ids)


def load(rel):
    return json.loads((V1 / rel).read_text(encoding="utf-8"))


def metrics(ticker):
    return load(f"metrics/{ticker}.json")


def es_date(iso):
    y, m, d = iso.split("-")
    return f"{d}/{m}/{y}"


def observations(html):
    return [re.sub(r"<[^>]+>", "", li) for li in re.findall(r"<li>(.*?)</li>", html)]


# ── Python mirror of the page's wording rules (D1: depth, not the signed number) ──

def vol_position(v, med):
    return ("está por encima de", "Por encima de") if v > med else \
           ("está por debajo de", "Por debajo de") if v < med else ("coincide con", "Igual a")


def dd_position(d, med):
    if abs(d) > abs(med):
        return "más profunda que"
    return "menos profunda que" if abs(d) < abs(med) else "tan profunda como"


def expected_observations(m, s):
    out = [f"Entre el {es_date(m['start_date'])} y el {es_date(m['end_date'])}, el cierre pasó de "
           f"{es_mad(m['first_close'])} a {es_mad(m['last_close'])}: una rentabilidad de precio de "
           f"{es_pct(m['price_return_pct'])} (sin dividendos).",
           f"El cierre más alto del periodo fue {es_mad(m['highest_close'])} y el más bajo, "
           f"{es_mad(m['lowest_close'])}."]
    parts = []
    for k in (20, 50, 200):
        sma = m[f"sma_{k}"]
        if sma is None:
            continue
        where = ("por encima de" if m["last_close"] > sma else
                 "por debajo de" if m["last_close"] < sma else "igual a")
        parts.append(f"{where} la SMA {k} ({es_mad(sma)})")
    if parts:
        joined = ", ".join(parts[:-1]) + " y " + parts[-1] if len(parts) > 1 else parts[0]
        out.append(f"El último cierre ({es_mad(m['last_close'])}) está {joined}.")
    state = m["trend_state"]["state"]
    if state != "insufficient_data":
        out.append("Estado actual de la tendencia según las medias de 50 y 200 sesiones: "
                   f"{state}.")
    cur = m["current_drawdown_pct"]
    out.append("El periodo terminó en su cierre más alto: sin drawdown al final." if cur == 0 else
               f"Al final del periodo, el drawdown era de {es_pct(cur, signed=False)} "
               "respecto al cierre más alto alcanzado hasta entonces.")
    tail = ", y el periodo terminó en ese mínimo." if m["max_drawdown_trough_date"] == m["end_date"] else "."
    out.append(f"El drawdown máximo fue de {es_pct(m['max_drawdown_pct'], signed=False)}, del "
               f"{es_date(m['max_drawdown_peak_date'])} al {es_date(m['max_drawdown_trough_date'])}{tail}")
    out.append(f"El {es_pct(m['positive_days_pct'], signed=False)} de las {es_num(m['daily_returns'], 0)} "
               "sesiones con variación diaria cerraron al alza.")
    out.append(f"Mejor día: {es_pct(m['best_day_return_pct'])} ({es_date(m['best_day_date'])}); "
               f"peor día: {es_pct(m['worst_day_return_pct'])} ({es_date(m['worst_day_date'])}).")
    n = s["company_count"]
    vmed, dmed = s["median_volatility_annualized_pct"], s["median_max_drawdown_pct"]
    out.append(f"La volatilidad anualizada ({es_pct(m['volatility_annualized_pct'], signed=False)}) "
               f"{vol_position(m['volatility_annualized_pct'], vmed)[0]} la mediana de las {n} empresas "
               f"simuladas ({es_pct(vmed, signed=False)}).")
    out.append(f"Su drawdown máximo ({es_pct(m['max_drawdown_pct'], signed=False)}) es una caída "
               f"{dd_position(m['max_drawdown_pct'], dmed)} la mediana de las {n} empresas simuladas "
               f"({es_pct(dmed, signed=False)}).")
    return out


# ── 1. Contract (schema 1.3, D1) ──

def test_summary_medians_are_the_medians_of_the_metrics(client):
    served = {t: client.get(f"/api/v1/metrics/{t}").get_json() for t in TICKERS}
    s = client.get("/api/v1/summary").get_json()
    assert s["median_volatility_annualized_pct"] == pytest.approx(
        statistics.median(m["volatility_annualized_pct"] for m in served.values()), abs=1e-4)
    assert s["median_max_drawdown_pct"] == pytest.approx(
        statistics.median(m["max_drawdown_pct"] for m in served.values()), abs=1e-4)
    # Additive: the Phase 3 fields are unchanged.
    assert {"company_count", "median_price_return_pct", "best_performer", "definition"} <= set(s)
    assert s == load("summary.json")


def test_static_summary_and_schema_version():
    s = load("summary.json")
    assert s["median_volatility_annualized_pct"] == 19.2516    # BCP, 4th of 7
    assert s["median_max_drawdown_pct"] == -13.7569            # MNG, 4th of 7
    assert load("meta.json")["schema_version"] == "1.3"


def test_medians_are_documented():
    contract = read("docs/API_CONTRACT.md")
    method = read("docs/METHODOLOGY.md")
    for field in ("median_volatility_annualized_pct", "median_max_drawdown_pct"):
        assert field in contract and field in method
    assert "**1.3** (Phase 6.3)" in contract and "v1.3" in contract
    assert "deeper" in contract and "depths" in method


# ── 2. Figures (every value straight from the API) ──

@pytest.mark.js
@pytest.mark.parametrize("ticker", TICKERS)
def test_new_figures_match_the_api(run_js, ticker):
    m, s = metrics(ticker), load("summary.json")
    got = page(run_js, ticker)
    t, cls = got["text"], got["cls"]
    assert got["errors"] == [] and got["notice"] == ""
    assert got["fetched"] == ["data/api/v1/companies.json", "data/api/v1/summary.json",
                              f"data/api/v1/prices/{ticker}.json", f"data/api/v1/metrics/{ticker}.json"]
    assert t["kpiAnnualized"] == "Periodo inferior a un año: no se anualiza"
    assert t["kpiHighestClose"] == "Cierre más alto: " + es_mad(m["highest_close"])
    assert t["kpiLowestClose"] == "Cierre más bajo: " + es_mad(m["lowest_close"])
    assert t["kpiCurrentDrawdown"] == es_pct(m["current_drawdown_pct"], signed=False)
    assert t["kpiBestDay"] == es_pct(m["best_day_return_pct"])
    assert t["kpiBestDayDate"] == es_date(m["best_day_date"])
    assert t["kpiWorstDay"] == es_pct(m["worst_day_return_pct"])
    assert t["kpiWorstDayDate"] == es_date(m["worst_day_date"])
    assert t["kpiPositiveDays"] == es_pct(m["positive_days_pct"], signed=False)
    assert t["kpiPositiveDaysCount"] == f"de {m['daily_returns']} sesiones con variación diaria"
    for k in (20, 50, 200):
        assert t[f"kpiSma{k}"] == es_mad(m[f"sma_{k}"])
    # Sign classes: green and red only for gains and losses; 0 is neutral.
    assert cls["kpiBestDay"] == "kpi-value roi-positive" and cls["kpiWorstDay"] == "kpi-value roi-negative"
    assert cls["kpiCurrentDrawdown"] == ("kpi-value" if m["current_drawdown_pct"] == 0
                                         else "kpi-value roi-negative")
    assert all("roi-" not in cls[f"kpiSma{k}"] for k in (20, 50, 200))   # prices: never a sign colour
    assert t["kpiCurrentDrawdownNote"] == ("El periodo terminó en su cierre más alto"
                                           if m["current_drawdown_pct"] == 0
                                           else "Respecto al cierre más alto, al 31/12/2024")
    # D1 comparison: volatility by value, drawdown by depth.
    vmed, dmed = s["median_volatility_annualized_pct"], s["median_max_drawdown_pct"]
    assert t["kpiVolCompare"] == f"{vol_position(m['volatility_annualized_pct'], vmed)[1]} la mediana " \
                                 f"({es_pct(vmed, signed=False)})"
    assert t["kpiDrawdownCompare"] == f"Caída {dd_position(m['max_drawdown_pct'], dmed)} la mediana " \
                                      f"({es_pct(dmed, signed=False)})"
    assert got["titles"] == {"vol": "Mediana de las 7 empresas (datos simulados)",
                             "dd": "Mediana de las 7 empresas (datos simulados)"}


@pytest.mark.js
@pytest.mark.parametrize("dd,median,expected", [
    (-20.0, -13.7569, "más profunda que"),     # deeper although the raw number is SMALLER
    (-10.0, -13.7569, "menos profunda que"),   # shallower although the raw number is LARGER
    (-13.7569, -13.7569, "tan profunda como"),
    (0.0, -13.7569, "menos profunda que"),
])
def test_drawdown_is_compared_by_depth(run_js, dd, median, expected):
    patch = (patch_api("getMetrics", f"m => Object.assign(m, {{max_drawdown_pct: {dd}}})")
             + patch_api("getSummary", f"s => Object.assign(s, {{median_max_drawdown_pct: {median}}})"))
    got = page(run_js, "ATW", patch)
    assert got["text"]["kpiDrawdownCompare"] == f"Caída {expected} la mediana ({es_pct(median, signed=False)})"
    assert any(f"es una caída {expected} la mediana" in o for o in observations(got["obs"]))


@pytest.mark.js
@pytest.mark.parametrize("vol,expected", [(25.0, "Por encima de"), (10.0, "Por debajo de"),
                                          (19.2516, "Igual a")])
def test_volatility_position(run_js, vol, expected):
    got = page(run_js, "ATW", patch_api("getMetrics", f"m => Object.assign(m, {{volatility_annualized_pct: {vol}}})"))
    assert got["text"]["kpiVolCompare"] == f"{expected} la mediana (19,25%)"


@pytest.mark.js
def test_page_works_without_the_summary(run_js):
    patch = "(() => { CasaAPI.getSummary = () => Promise.reject(new Error('down')); })(), "
    got = page(run_js, "ATW", patch)
    assert got["errors"] == [] and got["notice"] == ""
    assert got["text"]["kpiVolCompare"] == "" and got["text"]["kpiDrawdownCompare"] == ""
    assert got["text"]["kpiBestDay"] == es_pct(metrics("ATW")["best_day_return_pct"])
    assert not any("mediana" in o for o in observations(got["obs"]))


@pytest.mark.js
def test_unavailable_values_show_dash_and_reason(run_js):
    body = ("m => Object.assign(m, {volatility_annualized_pct: null, sma_200: null, current_drawdown_pct: null,"
            " best_day_return_pct: null, best_day_date: null, unavailable: Object.assign(m.unavailable,"
            " {volatility_annualized_pct: 'insufficient_observations', sma_200: 'insufficient_observations'})})")
    got = page(run_js, "ATW", patch_api("getMetrics", body))
    t = got["text"]
    assert got["errors"] == []
    assert t["kpiVol"] == "—" and t["kpiVolCompare"] == "" and t["kpiSma200"] == "—"
    assert t["kpiCurrentDrawdown"] == "—" and t["kpiCurrentDrawdownNote"] == ""
    assert t["kpiBestDay"] == "—" and t["kpiBestDayDate"] == "" and got["cls"]["kpiBestDay"] == "kpi-value roi-neutral"
    obs = observations(got["obs"])
    assert not any("SMA 200" in o for o in obs) and not any("volatilidad" in o for o in obs)
    assert not any("Mejor día" in o for o in obs) and not any("Al final del periodo" in o for o in obs)


# ── 3. Chart: views, SMA toggles (D3) and markers (D4) ──

@pytest.mark.js
def test_default_chart(run_js):
    m = metrics("ATW")
    got = page(run_js, "ATW")
    ds = got["datasets"]
    assert [d["label"] for d in ds] == ["Precio cierre", "Media móvil 20d", "Media móvil 50d",
                                        "Media móvil 200d", "Mejor día", "Peor día"]
    assert [d["hidden"] for d in ds[1:4]] == [False, True, True]               # D3: only SMA 20
    for d, k in zip(ds[1:4], (20, 50, 200)):
        assert d["data"] == m["series"][f"sma_{k}"] and d["dash"]                 # backend series, dashed
    assert got["legendHidden"] == {"20": False, "50": True, "200": True}
    assert got["buttons"]["toggleSma20"] == {"pressed": "true", "disabled": False, "active": True}
    assert got["buttons"]["toggleSma50"]["pressed"] == "false"
    assert got["buttons"]["viewPrice"]["pressed"] == "true" and got["buttons"]["viewReturn"]["pressed"] == "false"
    assert got["hint"] == ("Precio de cierre en MAD. Puntos: mejor y peor día del periodo. "
                           "La SMA 200 existe desde el 24/10/2024: necesita 200 cierres.")
    assert es_date(m["series"]["dates"][m["series"]["sma_200"].index(next(v for v in m["series"]["sma_200"] if v))]) == "24/10/2024"
    assert got["label"] == "Precio de cierre diario de ATW en 2024 y sus medias móviles de 20 días (MAD)"


@pytest.mark.js
def test_sma_toggles(run_js):
    got = page(run_js, "ATW", actions=click("toggleSma50", "toggleSma200", "toggleSma20"))
    assert got["live"] == 1
    assert [d["hidden"] for d in got["datasets"][1:4]] == [True, False, False]
    assert got["legendHidden"] == {"20": True, "50": False, "200": False}
    assert [got["buttons"][f"toggleSma{k}"]["pressed"] for k in (20, 50, 200)] == ["false", "true", "true"]
    assert got["label"].endswith("medias móviles de 50, 200 días (MAD)")


@pytest.mark.js
def test_return_view(run_js):
    m = metrics("ATW")
    got = page(run_js, "ATW", actions=click("toggleSma50", "viewReturn", "toggleSma200"))
    ds = got["datasets"]
    assert [d["label"] for d in ds] == ["Rentabilidad acumulada", "Mejor día", "Peor día"]
    assert ds[0]["data"] == m["series"]["cumulative_price_return_pct"]
    assert all(got["buttons"][f"toggleSma{k}"]["disabled"] for k in (20, 50, 200))
    assert got["legendHidden"] == {"20": True, "50": True, "200": True} and got["legendLabel"] == "Rentabilidad acumulada"
    assert got["buttons"]["viewReturn"] == {"pressed": "true", "disabled": False, "active": True}
    assert "Las medias móviles solo se muestran en la vista de precio." in got["hint"]
    # The SMA click in the return view changed nothing; back to price keeps the earlier choice.
    back = page(run_js, "ATW", actions=click("toggleSma50", "viewReturn", "toggleSma200", "viewPrice"))
    assert [d["hidden"] for d in back["datasets"][1:4]] == [False, False, True]


@pytest.mark.js
@pytest.mark.parametrize("ticker", ["ATW", "TQM"])
def test_best_and_worst_markers(run_js, ticker):
    m = metrics(ticker)
    prices = load(f"prices/{ticker}.json")["rows"]
    for actions, series in (("", [r["close"] for r in prices]),
                            (click("viewReturn"), m["series"]["cumulative_price_return_pct"])):
        got = page(run_js, ticker, actions=actions)
        best, worst = got["datasets"][-2:]
        for marker, date, colour in ((best, m["best_day_date"], CHART_THEME["gain"]),
                                     (worst, m["worst_day_date"], CHART_THEME["loss"])):
            i = [r["date"] for r in prices].index(date)
            assert [j for j, v in enumerate(marker["data"]) if v is not None] == [i]
            assert marker["data"][i] == series[i] and marker["showLine"] is False
            assert marker["color"] == colour
        assert got["legend"]["legendBest"] == CHART_THEME["gain"]
        assert got["legend"]["legendWorst"] == CHART_THEME["loss"]


@pytest.mark.js
def test_sma_200_unavailable(run_js):
    body = "m => { m.series.sma_200 = m.series.sma_200.map(() => null); m.sma_200 = null; return m; }"
    got = page(run_js, "ATW", patch_api("getMetrics", body))
    assert got["buttons"]["toggleSma200"]["disabled"] is True
    assert got["hint"].endswith("La SMA 200 no está disponible: hay menos de 200 cierres.")
    assert got["text"]["kpiSma200"] == "—"


# ── 4. Observations ──

@pytest.mark.js
@pytest.mark.parametrize("ticker", TICKERS)
def test_observations_use_only_api_values(run_js, ticker):
    got = page(run_js, ticker)
    obs = observations(got["obs"])
    assert obs == expected_observations(metrics(ticker), load("summary.json"))
    for sentence in obs:
        low = sentence.lower()
        assert not any(word in low for word in BANNED), sentence


@pytest.mark.js
def test_observation_edge_cases(run_js):
    end = metrics("ATW")["end_date"]
    got = page(run_js, "ATW", patch_api("getMetrics",
        f"m => Object.assign(m, {{current_drawdown_pct: 0, max_drawdown_trough_date: '{end}'}})"))
    obs = observations(got["obs"])
    assert "El periodo terminó en su cierre más alto: sin drawdown al final." in obs
    assert any(o.endswith(", y el periodo terminó en ese mínimo.") for o in obs)
    flat = page(run_js, "ATW", patch_api("getMetrics", "m => Object.assign(m, {max_drawdown_pct: 0})"))
    assert "El cierre no bajó en ningún momento de un máximo anterior." in observations(flat["obs"])
    insufficient = page(run_js, "ATW", patch_api("getMetrics",
        "m => Object.assign(m, {trend_state: Object.assign(m.trend_state, {state: 'insufficient_data'})})"))
    assert not any("Estado actual" in o for o in observations(insufficient["obs"]))


def test_observations_carry_the_fixed_note():
    html = read("stock.html")
    assert ("Observaciones generadas automáticamente a partir de los datos simulados de 2024. "
            "Describen el pasado; no son previsiones ni recomendaciones de inversión.") in html
    assert '<details class="definitions">' in html and "√252" in html
    assert "no es una previsión" in html.lower() or "no una previsión" in html.lower()


# ── 5. Empty state, design rules and the frontend boundary ──

@pytest.mark.js
def test_empty_state_resets_the_analysis(run_js):
    got = run_js(STOCK, f"(window.location.search = '?ticker=ZZZ', init()).then(() => {STATE})")
    assert got["noticeHidden"] is False
    assert all(got["text"][k] == "—" for k in NEW_KPIS)
    assert all(got["text"][k] == "" for k in NEW_SUBS)
    assert all(c == "kpi-value" for c in got["cls"].values())
    assert observations(got["obs"]) == ["Selecciona una empresa."]
    assert all(b["disabled"] for k, b in got["buttons"].items() if k.startswith("toggleSma"))
    assert got["hint"] == "" and got["live"] == 0


def test_new_chart_colours_are_neutral_and_distinct():
    bg = TOKENS["bg"].strip()
    greys = {k: CHART_THEME[k] for k in ("sma", "sma50", "sma200")}
    assert len(set(greys.values())) == 3
    for key, colour in greys.items():
        assert colour not in TICKER_COLORS.values()
        assert contrast(colour, bg) >= 3, key
        for company in TICKER_COLORS.values():
            assert delta_e(colour, company) >= 20, (key, company)
        for meaning in ("gain", "loss"):
            assert delta_e(colour, TOKENS[meaning].strip()) >= 30, (key, meaning)
    for a, b in (("sma", "sma50"), ("sma", "sma200"), ("sma50", "sma200")):
        assert delta_e(greys[a], greys[b]) >= 10, (a, b)
    # Markers carry the gain/loss meaning: the same colours as the CSS tokens.
    assert CHART_THEME["gain"] == TOKENS["gain"].strip() and CHART_THEME["loss"] == TOKENS["loss"].strip()


def test_stock_script_computes_no_figures():
    src = read("js/stock.js")
    for forbidden in ("Math.abs", "Math.log", "Math.sqrt", "Math.pow", ".toFixed(", "reduce("):
        assert forbidden not in src, forbidden
    # The depth rule is written as a comparison of the two served values.
    assert "d < med ? 'más profunda que'" in src
