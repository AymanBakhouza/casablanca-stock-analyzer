"""Phase 1: frontend behaviour — data loading, error states, navigation, honest labelling.

Static checks read the HTML/JS/README. Behaviour checks run the real frontend scripts in
Node through tests/js/harness.mjs (DOM stubs, no browser), skipped if Node is missing.
"""
from __future__ import annotations

import re
from html.parser import HTMLParser

import pytest

from conftest import ROOT, TICKERS, es_pct

PAGES = ["index.html", "stock.html", "compare.html", "watchlist.html"]
NAV_TARGETS = ["index.html", "stock.html", "compare.html", "watchlist.html"]


class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs, self.ids, self.in_nav, self.nav_hrefs, self.classes = [], set(), False, [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.add(a["id"])
        if a.get("class"):
            self.classes.extend(a["class"].split())
        if tag == "ul" and "nav-links" in (a.get("class") or ""):
            self.in_nav = True
        if tag == "a" and "href" in a:
            self.hrefs.append(a["href"])
            if self.in_nav:
                self.nav_hrefs.append(a["href"])

    def handle_endtag(self, tag):
        if tag == "ul":
            self.in_nav = False


def parse(page: str) -> LinkParser:
    p = LinkParser()
    p.feed((ROOT / page).read_text(encoding="utf-8"))
    return p


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


# ── Synthetic-data notice and honest claims (approved decision 2, audit P0-6) ──

@pytest.mark.parametrize("page", PAGES)
def test_every_page_shows_synthetic_data_notice(page):
    html = read(page)
    p = parse(page)
    assert "data-notice" in p.classes and "data-badge" in p.classes
    notice = re.search(r'<div class="data-notice"[^>]*>(.*?)</div>', html, re.S).group(1)
    assert "Datos simulados" in notice and "no son cotizaciones reales" in notice


@pytest.mark.parametrize("name", PAGES + ["README.md", "README.es.md"])
def test_no_real_time_or_open_market_claims(name):
    assert not re.search(r"tiempo real|mercado abierto|real[- ]time", read(name), re.IGNORECASE)


@pytest.mark.parametrize("name", PAGES + ["README.md", "README.es.md"])
def test_no_prediction_claims(name):
    """Approved decision 3: no prediction feature in the UI or README."""
    assert not re.search(r"predic", read(name), re.IGNORECASE)


def test_frontend_has_no_localhost_urls():
    offenders = [p.name for p in (ROOT / "js").glob("*.js")
                 if re.search(r"127\.0\.0\.1|localhost", p.read_text(encoding="utf-8"))]
    assert offenders == []


# ── Navigation (audit P1-7) ─────────────────────────────────────────────────

@pytest.mark.parametrize("page", PAGES)
def test_navigation_is_complete_and_consistent(page):
    assert parse(page).nav_hrefs == NAV_TARGETS


@pytest.mark.parametrize("page", PAGES)
def test_no_broken_links(page):
    p = parse(page)
    for href in p.hrefs:
        assert href != "#", f"{page}: dead link href='#'"
        if href.startswith(("http://", "https://")):
            continue
        if href.startswith("#"):
            assert href[1:] in p.ids, f"{page}: missing anchor {href}"
            continue
        target = href.split("?")[0].split("#")[0]
        assert (ROOT / target).is_file(), f"{page}: missing file {target}"


def test_scripts_are_loaded_in_order():
    html = read("index.html")
    assert html.index('src="js/api.js"') < html.index('src="js/main.js"')


# ── Homepage behaviour (audit P0-1, P0-2, P0-3) ─────────────────────────────

HOME = "js/api.js,js/common.js,js/main.js"
HOME_SNIPPET = """init().then(() => ({
  charts: __charts.filter(c => !c.destroyed).map(c => ({type: c.config.type,
                              label: c.config.data.datasets[0].label ?? null,
                              points: c.config.data.datasets[0].data.length})),
  table: __elements.stocksTableBody?.innerHTML ?? null,
  best: __elements.bestStock?.textContent ?? null,
  bestReturn: __elements.bestReturn?.textContent ?? null,
  worst: __elements.worstStock?.textContent ?? null,
  worstReturn: __elements.worstReturn?.textContent ?? null,
  median: __elements.medianReturn?.textContent ?? null,
  errors: __errors,
  fetched: __fetched,
}))"""


@pytest.mark.js
def test_homepage_loads_static_v1_and_renders(run_js, closes):
    got = run_js(HOME, HOME_SNIPPET)
    assert got["errors"] == []
    # Phase 6.1: meta.json gives the data period shown on the page (never today's date).
    # Phase 6.5 (D4): the metrics of every company, and prices only for the chart's company.
    assert got["fetched"] == (["data/api/v1/meta.json", "data/api/v1/companies.json", "data/api/v1/summary.json"]
                              + [f"data/api/v1/metrics/{t}.json" for t in TICKERS]
                              + ["data/api/v1/prices/IAM.json"])
    assert got["charts"] == [{"type": "bar", "label": "Rentabilidad (precio) 2024", "points": 7},  # 6.5: all returns
                             {"type": "line", "label": None, "points": 246},                       # hero
                             {"type": "line", "label": "IAM", "points": 246}]                      # main
    assert got["table"].count("<tr>") == 7
    for t in TICKERS:
        c = closes[t]
        roi = (c[-1] - c[0]) / c[0] * 100
        assert f'href="stock.html?ticker={t}"' in got["table"]
        assert es_pct(round(roi, 2)) in got["table"]
    returns = {t: (closes[t][-1] - closes[t][0]) / closes[t][0] * 100 for t in TICKERS}
    best, worst = max(returns, key=returns.get), min(returns, key=returns.get)
    # Phase 6.5 (D1): best and worst, with the table's two decimals ("Registros totales" removed).
    assert got["best"] == best and got["bestReturn"] == es_pct(round(returns[best], 2))
    assert got["worst"] == worst and got["worstReturn"] == es_pct(round(returns[worst], 2))
    # Phase 3 (decision D): "Precio promedio" replaced by the median price return.
    median = sorted(returns.values())[len(returns) // 2]  # 7 companies: the 4th value
    assert got["median"] == es_pct(round(median, 2))


@pytest.mark.js
@pytest.mark.parametrize("failure", ["status:404", "status:500", "network-error"])
def test_homepage_shows_error_when_data_unavailable(run_js, failure):
    got = run_js(HOME, HOME_SNIPPET, fetch_override=failure)
    assert got["charts"] == []
    assert "error-row" in got["table"] and "No se pudieron cargar los datos" in got["table"]
    assert len(got["errors"]) == 1 and "Error cargando datos" in got["errors"][0]


@pytest.mark.js
def test_api_client_reports_error_codes(run_js):
    snippet = """CasaAPI.getPrices('XXX').then(() => 'no error', e => ({name: e.name, code: e.code, status: e.status}))"""
    assert run_js("js/api.js", snippet) == {"name": "ApiError", "code": "HTTP_404", "status": 404}
    assert run_js("js/api.js", snippet, fetch_override="network-error")["code"] == "NETWORK_ERROR"


# ── Stock page: ticker handling and load errors (audit P1-6) ────────────────

STOCK = "js/api.js,js/common.js,js/stock.js"  # Phase 3: the stock page loads the API v1 contract
STOCK_SNIPPET = """(window.location.search = %r, init()).then(() => ({
  notice: __elements.pageNotice?.textContent ?? '',
  noticeHtml: __elements.pageNotice?.innerHTML ?? '',
  hidden: __elements.pageNotice?.hidden ?? true,
  select: __elements.tickerSelect.value,
  name: __elements.companyName.textContent,
  badge: __elements.companyBadge.textContent,
  table: __elements.dailyTableBody.innerHTML,
  charts: __charts.length,
}))"""


@pytest.mark.js
@pytest.mark.parametrize("query, ticker, name", [
    ("", "IAM", "Maroc Telecom"),
    ("?ticker=ATW", "ATW", "Attijariwafa Bank"),
    ("?ticker=iam", "IAM", "Maroc Telecom"),
    ("?ticker=%20bcp%20", "BCP", "Banque Centrale Populaire"),
])
def test_stock_page_valid_tickers(run_js, query, ticker, name):
    got = run_js(STOCK, STOCK_SNIPPET % query)
    assert got["select"] == ticker and got["badge"] == ticker and got["name"] == name
    assert got["notice"] == "" and got["charts"] == 1


@pytest.mark.js
def test_stock_page_unknown_ticker(run_js):
    got = run_js(STOCK, STOCK_SNIPPET % "?ticker=FOO")
    assert got["hidden"] is False
    assert "Empresa no encontrada" in got["notice"] and "FOO" in got["notice"]
    assert got["select"] == "" and got["name"] == "—" and got["badge"] == "—"
    assert got["charts"] == 0 and "Selecciona una empresa" in got["table"]


@pytest.mark.js
def test_stock_page_ticker_is_never_rendered_as_html(run_js):
    got = run_js(STOCK, STOCK_SNIPPET % "?ticker=<img src=x onerror=alert(1)>")
    assert "<img" in got["notice"]          # shown literally via textContent
    assert got["noticeHtml"] == ""          # never assigned as HTML
    assert "<img" not in got["table"]


@pytest.mark.js
def test_stock_page_load_error(run_js):
    got = run_js(STOCK, STOCK_SNIPPET % "", fetch_override="status:404")
    assert got["hidden"] is False and "No se pudieron cargar los datos" in got["notice"]
    assert got["charts"] == 0 and "Datos no disponibles" in got["table"]


# ── Compare page: load errors (audit P1-6) ──────────────────────────────────

COMPARE = "js/api.js,js/common.js,js/compare.js"  # Phase 3: the compare page loads the API v1 contract


@pytest.mark.js
def test_compare_page_renders(run_js):
    # Phase 6.4: companies are chosen with chips (2 to 4); one line chart for the comparison.
    snippet = "init().then(() => ({charts: __charts.filter(c => !c.destroyed && c.config.type === 'line')" \
              ".length, body: __elements.compareBody.innerHTML}))"
    got = run_js(COMPARE, snippet)
    assert got["charts"] == 1 and "Rentabilidad (precio) 2024" in got["body"]


@pytest.mark.js
@pytest.mark.parametrize("failure", ["status:404", "network-error"])
def test_compare_page_load_error(run_js, failure):
    # Phase 4: the selects are filled from the API, so the first request that can fail is the
    # company list loaded by init() (the page's entry point).
    snippet = "init().then(() => ({charts: __charts.length, body: __elements.compareBody.innerHTML, errors: __errors.length}))"
    got = run_js(COMPARE, snippet, fetch_override=failure)
    assert got["charts"] == 0 and got["errors"] == 1
    assert "No se pudieron cargar los datos" in got["body"]
