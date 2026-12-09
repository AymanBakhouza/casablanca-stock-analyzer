"""Phase 6.6: presentation (decisions D1–D6 = A).

- D1: CasaBourse stays the UI brand; meta descriptions name "Casablanca Stock Analyzer".
- D2: an inline neutral SVG favicon (data: URI), so the published site keeps 29 files.
- D3: page-specific description and Open Graph title/description/type/locale, without an image.
- D4: methodology documentation is not published yet (no new page, no link to it).
- D5: the stock chart uses Spanish dates: DD/MM on the axis, DD/MM/AAAA as the tooltip title,
  in both views and for the best/worst-day markers.
- D6: one footer on every page (simulated 2024 data); the brand mark links to index.html.
"""
from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from urllib.parse import unquote

import pytest

from conftest import ROOT
from test_phase6_design import STYLE, TICKER_COLORS, read

PAGES = ["index.html", "stock.html", "compare.html", "watchlist.html"]
TITLES = {"index.html": "Mercado — CasaBourse", "stock.html": "Análisis — CasaBourse",
          "compare.html": "Comparar — CasaBourse", "watchlist.html": "Watchlist — CasaBourse"}
TOPICS = {"index.html": "resumen del mercado", "stock.html": "análisis de una empresa",
          "compare.html": "compara de 2 a 4 empresas", "watchlist.html": "empresas favoritas"}
BANNED = re.compile(r"predic|previs|pronóstic|tiempo real|real[- ]time|mercado abierto|recomend|"
                    r"compra|vende|invierte", re.I)
STOCK = "js/api.js,js/common.js,js/stock.js"
V1 = ROOT / "data" / "api" / "v1"


class Head(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta, self.icons, self.in_title, self.title = {}, [], False, ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta" and ("name" in a or "property" in a):
            self.meta[a.get("name") or a.get("property")] = a.get("content")
        if tag == "link" and a.get("rel") == "icon":
            self.icons.append(a)
        self.in_title = tag == "title"

    def handle_data(self, data):
        if self.in_title:
            self.title += data

    def handle_endtag(self, tag):
        self.in_title = False


def head(page):
    h = Head()
    h.feed(read(page)[:read(page).index("</head>")])
    return h


def block(html, start, end):
    i = html.index(start)
    return html[i:html.index(end, i) + len(end)]


# ── D1, D3: titles, descriptions, Open Graph ──

@pytest.mark.parametrize("page", PAGES)
def test_page_title_description_and_open_graph(page):
    h = head(page)
    assert h.title == TITLES[page]
    desc = h.meta["description"]
    assert desc.startswith("Casablanca Stock Analyzer (CasaBourse): ")
    assert TOPICS[page] in desc
    assert "datos simulados de 2024" in desc and "no son cotizaciones reales" in desc
    assert not BANNED.search(desc), desc
    assert h.meta["og:title"] == h.title and h.meta["og:description"] == desc
    assert h.meta["og:type"] == "website" and h.meta["og:locale"] == "es_ES"
    assert not any(k.startswith(("og:image", "twitter:")) for k in h.meta)   # D3: no image


def test_descriptions_are_page_specific():
    descs = [head(p).meta["description"] for p in PAGES]
    assert len(set(descs)) == 4


def test_ui_brand_stays_casabourse():
    for page in PAGES:
        html = read(page)
        body = html[html.index("<body"):]
        assert "Casablanca Stock Analyzer" not in body, page              # D1: only in the meta tags
        assert body.count('<span class="brand-name">CASA<span class="brand-accent">BOURSE</span></span>') == 2
    assert "— CasaBourse`" in read("js/stock.js")                        # dynamic stock page title


# ── D2: favicon ──

def test_one_inline_neutral_svg_favicon():
    icons = [head(p).icons for p in PAGES]
    assert all(len(i) == 1 for i in icons)
    hrefs = {i[0]["href"] for i in icons}
    assert len(hrefs) == 1                                              # the same icon everywhere
    href = hrefs.pop()
    assert href.startswith("data:image/svg+xml,") and icons[0][0]["type"] == "image/svg+xml"
    svg = unquote(href[len("data:image/svg+xml,"):])
    assert svg.startswith("<svg xmlns='http://www.w3.org/2000/svg'") and svg.endswith("</svg>")
    colours = set(re.findall(r"#[0-9a-f]{6}", svg))
    tokens = dict(re.findall(r"--([\w-]+):\s*(#[0-9a-f]{6})", STYLE))
    assert colours == {tokens["bg"], tokens["text"], tokens["text-muted"]}  # neutral design tokens
    assert not colours & set(TICKER_COLORS.values())
    assert "<script" not in svg and "href" not in svg.replace("http://www.w3.org/2000/svg", "")


def test_no_favicon_or_methodology_file_is_published():
    import build_site  # scripts/ is on sys.path in conftest
    files = build_site.selected_files()
    assert len(files) == 29
    assert not any("favicon" in f or "method" in f.lower() for f in files)
    for page in PAGES:
        assert "METHODOLOGY" not in read(page) and "metodolog" not in read(page).lower()   # D4


# ── D6: footer and brand link ──

def test_one_footer_on_every_page():
    footers = {block(read(p), "<footer", "</footer>") for p in PAGES}
    assert len(footers) == 1
    footer = footers.pop()
    assert "Proyecto académico — DAW · ITP Granada · 2026" in footer
    assert "Datos simulados de 2024: precios iniciales aproximados y evolución generada artificialmente. " \
           "No son cotizaciones reales." in footer


def test_brand_mark_links_to_the_market_page():
    brand = ('<a class="nav-brand" href="index.html" aria-label="CasaBourse: ir a Mercado">'
             '<span class="brand-icon" aria-hidden="true">◈</span>')
    for page in PAGES:
        html = read(page)
        nav = block(html, '<nav class="navbar">', "</nav>")
        assert nav.count(brand) == 1, page
        assert '<div class="nav-brand">' not in html, page
    assert "a.nav-brand { border-radius: var(--radius-xs); }" in STYLE
    assert ".footer .nav-brand { display: inline-flex;" in STYLE


# ── D5: Spanish dates on the stock chart ──

CHART = """(c => ({
  labels: c.config.data.labels,
  title: c.config.options.plugins.tooltip.callbacks.title([{dataIndex: %(i)d}]),
  empty: c.config.options.plugins.tooltip.callbacks.title([]),
  markers: c.config.data.datasets.filter(d => d.dailyPct !== undefined).map(d => ({
    label: d.label, index: d.data.findIndex(v => v !== null),
    title: c.config.options.plugins.tooltip.callbacks.title([{dataIndex: d.data.findIndex(v => v !== null)}]),
    tip: c.config.options.plugins.tooltip.callbacks.label({dataset: d, parsed: {y: 1}})})),
  priceTip: c.config.options.plugins.tooltip.callbacks.label({dataset: c.config.data.datasets[0], parsed: {y: 457.1}}),
  filter: [c.config.options.plugins.tooltip.filter({parsed: {y: null}}),
           c.config.options.plugins.tooltip.filter({parsed: {y: 2}})],
}))(__charts.filter(c => !c.destroyed && c.config.type === 'line').slice(-1)[0])"""


def es_date(iso):
    y, m, d = iso.split("-")
    return f"{d}/{m}/{y}"


@pytest.mark.js
@pytest.mark.parametrize("ticker", ["IAM", "LBV"])
@pytest.mark.parametrize("view", ["price", "return"])
def test_stock_chart_uses_spanish_dates(run_js, ticker, view):
    rows = json.loads((V1 / f"prices/{ticker}.json").read_text())["rows"]
    m = json.loads((V1 / f"metrics/{ticker}.json").read_text())
    switch = "setView('return');" if view == "return" else ""
    got = run_js(STOCK, f"(window.location.search = '?ticker={ticker}', init())"
                        f".then(() => {{ {switch} return {CHART % {'i': 59}}; }})")
    assert got["labels"] == [es_date(r["date"])[:5] for r in rows]
    assert got["labels"][:2] == ["02/01", "03/01"] and got["labels"][-1] == "31/12"
    assert got["title"] == es_date(rows[59]["date"]) and got["empty"] == ""
    best, worst = got["markers"]
    assert best["label"] == "Mejor día" and worst["label"] == "Peor día"
    assert best["title"] == es_date(m["best_day_date"]) and worst["title"] == es_date(m["worst_day_date"])
    assert best["tip"].startswith("  Mejor día: ") and best["tip"].endswith(" en la sesión")
    assert got["filter"] == [False, True]                         # empty marker points stay hidden
    if view == "price":
        assert got["priceTip"].endswith(": 457,10 MAD")


def test_no_month_first_dates_left_in_page_scripts():
    for name in ("main.js", "stock.js", "compare.js", "watchlist.js"):
        src = read(f"js/{name}")
        assert not re.search(r"\.date\.slice\(5\)|fecha\.slice\(5\)", src), name
