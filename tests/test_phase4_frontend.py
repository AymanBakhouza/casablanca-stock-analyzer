"""Phase 4: frontend architecture, compare page, watchlist, UX and deployment checks.

Behaviour runs the real page scripts in Node (tests/js/harness.mjs) against the static API
v1 files. Static checks read the HTML/CSS/JS sources. Nothing here calculates a financial
figure: expected values come from the served JSON or from the Phase 4 contract tests.
"""
from __future__ import annotations

import json
import re

import pytest

from conftest import ROOT, TICKERS, es_mad

V1 = ROOT / "data" / "api" / "v1"
PAGES = ["index.html", "stock.html", "compare.html", "watchlist.html"]
SCRIPTS = ["js/common.js", "js/main.js", "js/stock.js", "js/compare.js", "js/watchlist.js"]
COMPARE = "js/api.js,js/common.js,js/compare.js"
HOME = "js/api.js,js/common.js,js/main.js"
STOCK = "js/api.js,js/common.js,js/stock.js"
WATCHLIST = "js/api.js,js/common.js,js/watchlist.js"

CHART_JS = ('<script src="https://cdn.jsdelivr.net/npm/chart.js@4.6.3/dist/chart.umd.min.js" '
            'integrity="sha384-15+MaZPOQzB6LgzespevqKOM2SRE6r5627BhWsFOtm0OQQS0adbw35Gsmt3mxPVE" '
            'crossorigin="anonymous"></script>')


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def companies():
    return json.loads((V1 / "companies.json").read_text(encoding="utf-8"))


def metrics(ticker):
    return json.loads((V1 / "metrics" / f"{ticker}.json").read_text(encoding="utf-8"))


# ── Compare page (decision D1) ──────────────────────────────────────────────

COMPARE_STATE = """({charts: __charts.filter(c => !c.destroyed && c.config.type === 'line').map(c => ({
    labels: c.config.data.labels.length,
    datasets: c.config.data.datasets.map(d => ({label: d.label, first: d.data[0], last: d.data[d.data.length - 1], n: d.data.length})),
  })),
  body: __elements.compareBody.innerHTML, head: __elements.compareHead.innerHTML,
  notice: __elements.pageNotice.textContent, noticeHidden: __elements.pageNotice.hidden,
  chips: __elements.companyChips.innerHTML, selected: selected.slice(),
  hint: __elements.selectionHint.textContent,
  aria: __elements.compareChart.attributes['aria-label'] ?? null,
  pressed: [__elements.viewReturn.attributes['aria-pressed'], __elements.viewPrice.attributes['aria-pressed']],
  errors: __errors, fetched: __fetched})"""
# Phase 6.4 (D1): the two selects became chips for 2 to 4 companies. These tests keep what the
# Phase 4 versions guarded (default pair, views, formats, alignment, no self-comparison, late
# responses, loading and error states), written against the new selection.


@pytest.mark.js
def test_compare_default_view_is_cumulative_return_from_api(run_js):
    got = run_js(COMPARE, f"init().then(() => {COMPARE_STATE})")
    assert got["errors"] == []
    assert sorted(got["selected"]) == ["ATW", "IAM"]   # default pair, shown in list order
    [chart] = got["charts"]
    for ds in chart["datasets"]:
        series = metrics(ds["label"])["series"]["cumulative_price_return_pct"]
        assert ds["first"] == series[0] == 0.0     # common starting point
        assert ds["last"] == series[-1]            # straight from the API, not recomputed
        assert ds["n"] == 246
    assert got["pressed"] == ["true", "false"]
    assert "Rentabilidad acumulada" in got["aria"]
    assert got["fetched"][:1] == ["data/api/v1/companies.json"]
    assert "data/api/v1/metrics/IAM.json" in got["fetched"] and "data/api/v1/metrics/ATW.json" in got["fetched"]


@pytest.mark.js
def test_compare_price_view_shows_closes(run_js):
    got = run_js(COMPARE, f"init().then(() => setView('price')).then(() => {COMPARE_STATE})")
    [chart] = got["charts"]
    closes = {c["ticker"]: c for c in companies()}
    for ds in chart["datasets"]:
        assert (ds["first"], ds["last"]) == (closes[ds["label"]]["first_close"], closes[ds["label"]]["last_close"])
    assert got["pressed"] == ["false", "true"]
    assert "MAD" in got["aria"]


@pytest.mark.js
def test_compare_view_toggle_buttons(run_js):
    snippet = (f"init().then(() => __dispatch('viewPrice', 'click')).then(() => __dispatch('viewReturn', 'click'))"
               f".then(() => {COMPARE_STATE})")
    got = run_js(COMPARE, snippet)
    assert got["pressed"] == ["true", "false"]
    assert got["charts"][0]["datasets"][0]["first"] == 0.0


@pytest.mark.js
def test_compare_formats_returns_consistently(run_js):
    got = run_js(COMPARE, f"init().then(() => setSelection(['IAM', 'MNG'])).then(() => {COMPARE_STATE})")
    assert '<td class="roi-positive">+16,20%</td>' in got["body"]
    assert '<td class="roi-negative">-5,40%</td>' in got["body"]
    assert re.findall(r'<th scope="col"[^>]*>(\w+)</th>', got["head"])[1:3] == ["IAM", "MNG"]  # after "Métrica"


def test_compare_zero_return_is_neutral():
    js = read("js/common.js")
    assert "value === 0) return `${prefix}-neutral`" in js
    assert ".roi-neutral" in read("css/style.css")


@pytest.mark.js
def test_compare_aligns_series_by_date_not_position(run_js):
    snippet = """alignByDate([
      {dates: ['2024-01-02', '2024-01-03', '2024-01-05'], values: [1, 2, 4]},
      {dates: ['2024-01-02', '2024-01-04', '2024-01-05'], values: [10, 30, 40]},
    ])"""
    got = run_js(COMPARE, snippet)
    assert got["labels"] == ["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"]
    assert got["data"] == [[1, 2, None, 4], [10, None, 30, 40]]


@pytest.mark.js
def test_compare_cannot_compare_a_company_with_itself(run_js):
    # A company is one chip: it cannot be chosen twice; duplicates in a selection are dropped.
    got = run_js(COMPARE, f"init().then(() => setSelection(['ATW', 'ATW', 'IAM'])).then(() => {COMPARE_STATE})")
    assert got["selected"] == ["ATW", "IAM"]
    assert got["chips"].count('data-ticker="ATW"') == 1
    assert [d["label"] for d in got["charts"][0]["datasets"]] == ["ATW", "IAM"]
    # Below the minimum (2) nothing is fetched and the page says why.
    refused = run_js(COMPARE, "init().then(() => { __fetched.length = 0; return setSelection(['ATW']); })"
                              f".then(() => {COMPARE_STATE})")
    assert refused["notice"] == "Selecciona al menos 2 empresas." and refused["fetched"] == []


@pytest.mark.js
def test_compare_late_response_does_not_overwrite_newer_selection(run_js):
    """The first request (LBV) answers after the second (MNG): MNG must stay on screen."""
    snippet = """init().then(() => {
      let release;
      const gate = new Promise(r => { release = r; });
      const original = CasaAPI.getMetrics;
      CasaAPI.getMetrics = t => t === 'LBV' ? gate.then(() => original(t)) : original(t);
      const slow = setSelection(['IAM', 'LBV']);
      return setSelection(['IAM', 'MNG']).then(() => { release(); return slow; });
    }).then(() => """ + COMPARE_STATE + ")"
    got = run_js(COMPARE, snippet)
    assert "MNG" in got["head"] and "LBV" not in got["head"]
    assert [d["label"] for d in got["charts"][0]["datasets"]] == ["IAM", "MNG"]
    assert "4880,84" not in got["body"]  # LBV's first close never rendered


@pytest.mark.js
def test_compare_shows_loading_state(run_js):
    got = run_js(COMPARE, "init().then(() => { setSelection(['CIH', 'MNG']);"
                          " return __elements.compareBody.innerHTML; })")
    assert "Cargando datos" in got


@pytest.mark.js
@pytest.mark.parametrize("failure", ["new CasaAPI.ApiError('HTTP_404', 'Datos no encontrados.', 404)",
                                     "new TypeError('Failed to fetch')"])
def test_compare_error_after_selection(run_js, failure):
    snippet = (f"init().then(() => {{ CasaAPI.getPrices = () => Promise.reject({failure});"
               f" return setSelection(['CIH', 'MNG']); }}).then(() => {COMPARE_STATE})")
    got = run_js(COMPARE, snippet)
    assert got["charts"] == [] and "No se pudieron cargar los datos" in got["body"]


# ── Watchlist (decision D2, option A) ──────────────────────────────────────

WATCH_STATE = """({favs: __elements.favouritesGrid.innerHTML, all: __elements.watchlistGrid.innerHTML,
  count: __elements.favouritesCount.textContent,
  notice: __elements.pageNotice.textContent, noticeHidden: __elements.pageNotice.hidden,
  stored: __storage.data['casabourse.watchlist.v1'] ?? null, status: __elements.watchlistStatus.textContent,
  focused: document.activeElement, errors: __errors, fetched: __fetched})"""


def watch(run_js, before="", after="", fetch_override=None):
    snippet = f"(() => {{ {before} }})(), init().then(() => {{ {after} }}).then(() => {WATCH_STATE})"
    return run_js(WATCHLIST, snippet, fetch_override=fetch_override)


def fav_tickers(html):
    return re.findall(r'data-ticker="([A-Z]+)" aria-pressed="true"', html)


@pytest.mark.js
def test_watchlist_cards_come_from_the_api(run_js):
    got = watch(run_js)
    assert got["errors"] == [] and got["fetched"] == ["data/api/v1/companies.json"]
    for c in companies():
        assert f'<h3>{c["ticker"]}</h3>' in got["all"]
        assert c["name"] in got["all"] and c["sector"] in got["all"]
        assert es_mad(c["last_close"]) in got["all"]
        assert f'href="stock.html?ticker={c["ticker"]}"' in got["all"]
    assert got["all"].count("<article") == 7
    assert "Aún no tienes favoritas" in got["favs"] and got["count"] == "(0)"
    assert got["noticeHidden"] is True


@pytest.mark.js
def test_watchlist_add_and_remove_favourites_persist(run_js):
    got = watch(run_js, after="toggleFavourite('MNG'); toggleFavourite('ATW');")
    assert fav_tickers(got["favs"]) == ["ATW", "MNG"]          # API order, not click order
    assert json.loads(got["stored"]) == ["ATW", "MNG"]
    assert got["count"] == "(2)"
    assert 'aria-label="Quitar MNG de favoritas"' in got["all"]
    removed = watch(run_js, after="toggleFavourite('MNG'); toggleFavourite('ATW'); toggleFavourite('MNG');")
    assert json.loads(removed["stored"]) == ["ATW"]


@pytest.mark.js
def test_watchlist_restores_saved_favourites(run_js):
    got = watch(run_js, before="__storage.data['casabourse.watchlist.v1'] = JSON.stringify(['TQM', 'IAM'])")
    assert sorted(fav_tickers(got["favs"])) == ["IAM", "TQM"] and got["count"] == "(2)"


@pytest.mark.js
def test_watchlist_click_on_star_toggles(run_js):
    got = watch(run_js, after="return __dispatch('watchlistGrid', 'click', "
                              "{target: {closest: () => ({dataset: {ticker: 'CIH'}})}})")
    assert fav_tickers(got["favs"]) == ["CIH"]


@pytest.mark.js
@pytest.mark.parametrize("stored", ["not json", "{\"a\": 1}", "[\"XXX\", 42, \"IAM\", \"IAM\"]"])
def test_watchlist_ignores_corrupt_or_unknown_data(run_js, stored):
    got = watch(run_js, before=f"__storage.data['casabourse.watchlist.v1'] = {json.dumps(stored)}")
    assert got["errors"] == [] and got["all"].count("<article") == 7
    assert fav_tickers(got["favs"]) == (["IAM"] if "IAM" in stored else [])


@pytest.mark.js
@pytest.mark.parametrize("failure,notice", [("access", "No se pueden leer las favoritas guardadas"),
                                            ("get", "No se pueden leer las favoritas guardadas"),
                                            ("set", "No se pueden guardar las favoritas")])
def test_watchlist_survives_storage_failures(run_js, failure, notice):
    got = watch(run_js, before=f"__storage.fail = '{failure}'", after="toggleFavourite('BCP');")
    assert got["errors"] == []
    assert got["all"].count("<article") == 7
    assert fav_tickers(got["favs"]) == ["BCP"]                 # kept in memory
    assert got["noticeHidden"] is False and notice in got["notice"]


@pytest.mark.js
def test_watchlist_read_failure_never_overwrites_saved_data(run_js):
    """Reading fails but writing would work: the page stays memory-only and writes nothing."""
    saved = json.dumps(["IAM", "TQM"])
    got = watch(run_js, before=f"__storage.data['casabourse.watchlist.v1'] = {json.dumps(saved)};"
                               " __storage.fail = 'get'",
                after="__storage.fail = null; toggleFavourite('BCP'); toggleFavourite('ATW');")
    assert got["stored"] == saved                               # untouched
    assert fav_tickers(got["favs"]) == ["ATW", "BCP"]           # still usable in memory
    assert "No se pueden leer las favoritas guardadas" in got["notice"] and got["noticeHidden"] is False


@pytest.mark.js
def test_watchlist_write_failure_switches_to_memory_only(run_js):
    got = watch(run_js, after="__storage.fail = 'set'; toggleFavourite('BCP');"
                              " __storage.fail = null; toggleFavourite('ATW');")
    assert got["stored"] is None                                # no write after the failure
    assert fav_tickers(got["favs"]) == ["ATW", "BCP"]
    assert "No se pueden guardar las favoritas" in got["notice"]


# ── Watchlist accessibility: focus and announcements (review fix C) ────────

def _click(grid, ticker):
    return (f"return __dispatch('{grid}', 'click', "
            f"{{target: {{closest: () => ({{dataset: {{ticker: '{ticker}'}}}})}}}})")


@pytest.mark.js
def test_watchlist_focus_returns_to_same_star_after_adding(run_js):
    got = watch(run_js, after=_click("watchlistGrid", "IAM"))
    assert got["focused"] == {"parent": "watchlistGrid", "selector": '.fav-toggle[data-ticker="IAM"]'}
    assert got["status"] == "IAM añadida a favoritas"


@pytest.mark.js
def test_watchlist_focus_after_removing_from_favourites_grid(run_js):
    """The favourite card disappears, so focus moves to the same company's star in the full list."""
    got = watch(run_js, before="__storage.data['casabourse.watchlist.v1'] = JSON.stringify(['IAM', 'LBV'])",
                after=_click("favouritesGrid", "IAM"))
    assert fav_tickers(got["favs"]) == ["LBV"]
    assert got["focused"] == {"parent": "watchlistGrid", "selector": '.fav-toggle[data-ticker="IAM"]'}
    assert got["status"] == "IAM eliminada de favoritas"


@pytest.mark.js
def test_watchlist_focus_stays_in_favourites_grid_when_card_remains(run_js):
    got = watch(run_js, before="__storage.data['casabourse.watchlist.v1'] = JSON.stringify(['IAM'])",
                after="toggleFavourite('IAM', 'favouritesGrid'); toggleFavourite('IAM', 'favouritesGrid');")
    # removed then re-added from the same grid: the card exists again in Favoritas
    assert got["focused"] == {"parent": "favouritesGrid", "selector": '.fav-toggle[data-ticker="IAM"]'}
    assert got["status"] == "IAM añadida a favoritas"


def test_watchlist_status_region_and_no_live_grid():
    html = read("watchlist.html")
    assert '<p class="visually-hidden" id="watchlistStatus" role="status"></p>' in html
    assert "aria-live" not in html


@pytest.mark.js
@pytest.mark.parametrize("failure", ["status:404", "network-error"])
def test_watchlist_api_error_state(run_js, failure):
    got = watch(run_js, fetch_override=failure)
    assert "No se pudieron cargar los datos" in got["favs"] and got["all"] == ""
    assert len(got["errors"]) == 1


@pytest.mark.js
def test_watchlist_escapes_api_text(run_js, tmp_path):
    evil = [{"ticker": "IAM", "name": "<img src=x onerror=alert(1)>", "sector": "<b>x</b>",
             "first_close": 1.0, "last_close": 2.0, "price_return_pct": 100.0}]
    path = tmp_path / "companies.json"
    path.write_text(json.dumps(evil), encoding="utf-8")
    got = watch(run_js, fetch_override=path)
    assert "<img" not in got["all"] and "&lt;img src=x" in got["all"] and "&lt;b&gt;" in got["all"]


# ── Home: complete error state (step 9) ────────────────────────────────────

@pytest.mark.js
@pytest.mark.parametrize("failure", ["status:404", "network-error"])
def test_home_error_state_is_complete(run_js, failure):
    snippet = """init().then(() => ({notice: __elements.pageNotice.textContent, hidden: __elements.pageNotice.hidden,
      cards: ['medianReturn', 'bestStock', 'worstStock', 'medianVolatility', 'medianDrawdown']
        .map(id => __elements[id].textContent),
      chips: __elements.chartChips.innerHTML, charts: __charts.filter(c => !c.destroyed).length,
      table: __elements.stocksTableBody.innerHTML}))"""
    got = run_js(HOME, snippet, fetch_override=failure)
    assert got["hidden"] is False and "No se pudieron cargar los datos" in got["notice"]
    assert got["cards"] == ["—"] * 5 and got["chips"] == "" and got["charts"] == 0
    assert "error-row" in got["table"]


@pytest.mark.js
def test_home_chips_come_from_the_api(run_js):
    got = run_js(HOME, "init().then(() => __elements.chartChips.innerHTML)")
    tickers = re.findall(r'data-ticker="([A-Z]+)"', got)
    assert tickers == [c["ticker"] for c in companies()]
    assert 'data-ticker="IAM" aria-pressed="true"' in got
    assert got.count('aria-pressed="true"') == 1


def test_page_titles_are_consistent():
    titles = {p: re.search(r"<title>(.*?)</title>", read(p)).group(1) for p in PAGES}
    assert titles == {"index.html": "Mercado — CasaBourse", "stock.html": "Análisis — CasaBourse",
                      "compare.html": "Comparar — CasaBourse", "watchlist.html": "Watchlist — CasaBourse"}


@pytest.mark.parametrize("page", PAGES)
def test_every_page_has_footer_main_and_fonts(page):
    html = read(page)
    assert '<main id="main"' in html and "</main>" in html
    assert '<footer class="footer">' in html
    assert "family=DM+Mono" in html


# ── Deployment: Chart.js pinned with SRI (step 10) ─────────────────────────

@pytest.mark.parametrize("page", ["index.html", "stock.html", "compare.html"])
def test_chart_js_is_pinned_with_sri(page):
    html = read(page)
    assert CHART_JS in html
    assert html.count("cdn.jsdelivr.net") == 1          # no other, unpinned copy


def test_watchlist_does_not_load_chart_js():
    assert "chart.js" not in read("watchlist.html")


# ── Architecture: one shared module, no duplicates, no formulas (step 1) ───

@pytest.mark.parametrize("script", SCRIPTS)
def test_no_financial_formulas_in_any_script(script):
    src = read(script)
    for forbidden in ("function movingAverage", "function volatility", "Math.log", "Math.sqrt",
                      "data/stocks.csv", ".cierre - ", "/ first", "/ c[0]", "/ base"):
        assert forbidden not in src, f"{script} contains {forbidden!r}"


def test_shared_helpers_are_defined_once():
    for name in ("TICKER_COLORS = {", "function fmtPct", "function fmtMAD", "SECTORS = {"):
        owners = [s for s in SCRIPTS if name in read(s)]
        assert owners == (["js/common.js"] if name != "SECTORS = {" else []), (name, owners)


@pytest.mark.parametrize("page", PAGES)
def test_no_hardcoded_company_lists_in_html(page):
    html = read(page)
    assert not re.search(r"<option[^>]*>\s*(IAM|ATW|BCP|CIH|LBV|MNG|TQM)\b", html)
    assert 'data-ticker="' not in html


@pytest.mark.parametrize("script", ["js/main.js", "js/stock.js", "js/compare.js", "js/watchlist.js"])
def test_no_hardcoded_ticker_arrays_in_page_scripts(script):
    assert not re.search(r"\[\s*'IAM',\s*'ATW',\s*'BCP'", read(script))


@pytest.mark.parametrize("page,script", [("index.html", "js/main.js"), ("stock.html", "js/stock.js"),
                                         ("compare.html", "js/compare.js"), ("watchlist.html", "js/watchlist.js")])
def test_pages_load_api_then_common_then_page_script(page, script):
    html = read(page)
    assert html.index('src="js/api.js"') < html.index('src="js/common.js"') < html.index(f'src="{script}"')


def test_unused_and_duplicated_css_removed():
    css = read("css/style.css")
    for rule in (".market-status {", ".btn-nav {"):
        assert rule not in css
    for selector in (".compare-section {", ".compare-controls {", ".compare-controls select {",
                     ".compare-table {", ".container {"):
        assert len(re.findall(r"^" + re.escape(selector), css, re.M)) <= 1, selector


# ── Responsive layout and accessibility (steps 3–4) ────────────────────────

def _lum(hex_color):
    rgb = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    rgb = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def _contrast(a, b):
    hi, lo = sorted([_lum(a), _lum(b)], reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_text_colours_meet_wcag_aa():
    css = read("css/style.css")
    var = dict(re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{6})", css))
    for fg in ("text", "text-muted", "text-dim"):
        for bg in ("bg", "bg-2", "bg-3"):
            assert _contrast(var[fg], var[bg]) >= 4.5, (fg, bg, round(_contrast(var[fg], var[bg]), 2))
    common = read("js/common.js")
    assert f"tick: '{var['text-dim']}'" in common and f"tickStrong: '{var['text-muted']}'" in common


def test_responsive_rules_exist():
    css = read("css/style.css")
    assert "@media (max-width: 900px)" in css and "@media (max-width: 600px)" in css
    assert re.search(r"\.table-wrap \{[^}]*overflow-x: auto", css)
    assert re.search(r"\.nav-links \{[^}]*flex-wrap: wrap", css)     # D3: wrap, no hamburger
    assert "hamburger" not in css.lower() and "menu-toggle" not in css


def test_focus_and_reduced_motion():
    css = read("css/style.css") + read("css/stock.css")
    assert ":focus-visible" in css and "prefers-reduced-motion" in css
    assert "outline: none" not in css


@pytest.mark.parametrize("page", PAGES)
def test_every_select_has_a_label(page):
    html = read(page)
    for select_id in re.findall(r'<select id="([^"]+)"', html):
        assert f'<label for="{select_id}"' in html, select_id


@pytest.mark.parametrize("page", ["index.html", "stock.html", "compare.html"])
def test_charts_have_accessible_names(page):
    for canvas in re.findall(r"<canvas[^>]*>", read(page)):
        assert 'role="img"' in canvas and "aria-label=" in canvas, canvas


@pytest.mark.parametrize("page", ["index.html", "stock.html"])
def test_scrollable_tables_are_keyboard_reachable(page):
    assert re.search(r'<div class="table-wrap" role="region" aria-label="[^"]+" tabindex="0">', read(page))


def test_chips_and_view_buttons_expose_pressed_state():
    assert 'aria-pressed="${on}"' in read("js/common.js")
    html = read("compare.html")
    assert 'id="viewReturn" data-view="return" aria-pressed="true"' in html
    assert 'id="viewPrice" data-view="price" aria-pressed="false"' in html


# ── Docs (step 11) ─────────────────────────────────────────────────────────

def test_docs_are_up_to_date():
    pipeline = read("docs/DATA_PIPELINE.md")
    assert "still fetch `data/stocks.csv`" not in pipeline
    for rel in ("README.md", "README.es.md"):                     # Phase 6.7: both languages
        readme = read(rel)
        assert "CASABOURSE_API" in readme and "4.6.3" in readme and "localStorage" in readme, rel
        assert "common.js" in readme, rel


def test_compare_layout_on_small_screens():
    # Phase 6.4: chips wrap instead of two stacked selects; the bar charts go to one column at
    # 900 px; the table scrolls inside its region with the metric column fixed.
    css = read("css/style.css")
    assert re.search(r"\.compare-chips \{[^}]*flex-wrap: wrap", css)
    start = css.index("@media (max-width: 900px) {\n  .compare-bars")
    assert ".compare-bars { grid-template-columns: minmax(0, 1fr); }" in css[start:css.index("\n}\n", start)]
    assert re.search(r"\.compare-table tbody tr:not\(\.group-row\) th \{[^}]*position: sticky", css)
    assert ".compare-controls" not in css and "<select" not in read("compare.html")
