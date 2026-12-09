"""Phase 6.7: bilingual documentation.

README.md (English, primary) and README.es.md (Spanish) must stay equivalent, state only facts
that can be traced to their sources, and keep the project's wording rules:

* Parity: the same headings in the same order, the same code blocks (comments and diagram
  labels aside), the same tables (shape and code values), the same links and the same
  screenshots.
* Facts read from their source: companies and sectors (companies.json), the period and the
  schema version (meta.json), the number of sessions (prices), the volatility and annualization
  rules (the served methodology), the published file count (build_site.py).
* Honesty: the simulated-data notice comes first; the live demo is still the old version; no
  invented URLs or badge; no forecast, real-time or ROI wording; no licence.
* docs/METHODOLOGY.md: the annualized-return display and the use of the medians are current.
* Phase 6.8: the five screenshots in docs/images/ (real PNGs at their viewport size, at most
  400 KB, alt text in each language) replace the placeholders; the cross-references in
  docs/API_CONTRACT.md and docs/DEPLOYMENT.md name both READMEs.
"""
from __future__ import annotations

import json
import re

import pytest

import build_site
from conftest import ROOT

EN, ES = "README.md", "README.es.md"
READMES = [EN, ES]
PAGES = ["index.html", "stock.html", "compare.html", "watchlist.html"]
LIVE_DEMO = "https://aymanbakhouza.github.io/casablanca-stock-analyzer"
REPOSITORY = "https://github.com/AymanBakhouza/casablanca-stock-analyzer.git"
# Phase 6.8 screenshots: file name -> viewport size (width, height) in CSS pixels.
SCREENSHOTS = {"market-desktop.png": (1440, 900), "stock-desktop.png": (1440, 900),
               "compare-desktop.png": (1440, 900), "watchlist-desktop.png": (1440, 900),
               "market-mobile.png": (390, 844)}
MAX_SCREENSHOT_BYTES = 400 * 1024

# Headings and reviewed phrases per language.
LANG = {
    EN: {
        "switch": "English · [Español](README.es.md)",
        "real_names": "The company names are real",
        "not_quotes": "not real market quotes",
        "features": "## Features",
        "metrics": "## Metrics and methodology",
        "data": "## Data",
        "architecture": "## Architecture",
        "deploy": "## Deployment",
        "api": "## API",
        "limitations": "## Limitations",
        "schema": "schema 1.3",
        "files": "29 files",
        "local_only": "local development only",
        "terms": ["Price return", "never presented as a total return", "Annualized return",
                  "Annualized volatility", "Sample standard deviation", "log returns",
                  "Max drawdown", "depth", "deeper", "Sharpe ratio", "risk-free rate",
                  "not a forecast", "independent, identically distributed"],
        "sectors": {"Banca": "Banking", "Telecomunicaciones": "Telecommunications",
                    "Distribución": "Retail", "Minería": "Mining", "Energía": "Energy"},
    },
    ES: {
        "switch": "[English](README.md) · Español",
        "real_names": "Los nombres de las empresas son reales",
        "not_quotes": "no son cotizaciones reales",
        "features": "## Funcionalidades",
        "metrics": "## Métricas y metodología",
        "data": "## Datos",
        "architecture": "## Arquitectura",
        "deploy": "## Despliegue",
        "api": "## API",
        "limitations": "## Limitaciones",
        "schema": "esquema 1.3",
        "files": "29 ficheros",
        "local_only": "solo desarrollo local",
        "terms": ["Rentabilidad de precio", "nunca se presenta como rentabilidad total",
                  "Rentabilidad anualizada", "Volatilidad anualizada", "Desviación típica muestral",
                  "rendimientos logarítmicos", "Máximo drawdown", "profundidad", "más profundo",
                  "ratio de Sharpe", "tipo libre de riesgo", "no es una previsión",
                  "independientes e idénticamente distribuidos"],
        "sectors": None,                                  # companies.json sectors, unchanged
    },
}


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def load(rel: str):
    return json.loads(read(f"data/api/v1/{rel}"))


def flat(text: str) -> str:
    return " ".join(text.split())


def outside_code(text: str) -> str:
    """The Markdown with fenced code blocks removed (a `#` in code is not a heading)."""
    return re.sub(r"^```.*?^```", "", text, flags=re.M | re.S)


def headings(text: str) -> list[tuple[int, str]]:
    return [(len(m.group(1)), m.group(2)) for m in re.finditer(r"^(#{1,6}) (.+)$", outside_code(text), re.M)]


def section(text: str, heading: str) -> str:
    """From a heading line to the next heading of the same or a higher level."""
    level = len(heading.split(" ")[0])
    start = re.search(rf"^{re.escape(heading)}$", text, re.M).end()
    nxt = re.search(rf"^#{{1,{level}}} ", text[start:], re.M)
    return text[start:start + nxt.start()] if nxt else text[start:]


def code_blocks(text: str) -> list[tuple[str, str]]:
    return re.findall(r"^```(\w*)\n(.*?)^```", text, re.M | re.S)


def normalized(lang: str, body: str) -> str:
    """A code block without its comments, and a diagram without its (translated) labels."""
    if lang == "mermaid":
        body = re.sub(r'"[^"]*"', '""', body)
    return "\n".join(re.sub(r"\s+#.*$", "", line).rstrip() for line in body.splitlines())


def tables(text: str) -> list[list[list[str]]]:
    out = []
    for block in re.findall(r"(?:^\|.*\|\n)+", outside_code(text), re.M):
        out.append([[c.strip() for c in row.strip("|").split("|")] for row in block.strip().splitlines()])
    return out


def links(text: str) -> list[str]:
    return re.findall(r"\]\(([^)\s]+)\)", re.sub(r"<!--.*?-->", "", text, flags=re.S))


def slug(heading: str) -> str:
    """GitHub's heading anchor: lower case, punctuation removed, spaces as hyphens."""
    return re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")


def comments(text: str) -> list[str]:
    return re.findall(r"<!--(.*?)-->", text, re.S)


# ── Parity between the two languages ───────────────────────────────────────

def test_both_readmes_exist_and_link_to_each_other():
    for rel in READMES:
        head = read(rel).splitlines()[:4]
        assert head[0] == "# Casablanca Stock Analyzer", rel
        assert LANG[rel]["switch"] in head, rel


def test_same_headings_in_the_same_order():
    en, es = headings(read(EN)), headings(read(ES))
    assert [lvl for lvl, _ in en] == [lvl for lvl, _ in es]
    assert len(en) >= 25
    # code names in headings (page files) are identical
    assert [re.findall(r"`[^`]+`", h) for _, h in en] == [re.findall(r"`[^`]+`", h) for _, h in es]


def test_same_code_blocks():
    en, es = code_blocks(read(EN)), code_blocks(read(ES))
    assert [lang for lang, _ in en] == [lang for lang, _ in es]
    for (lang, a), (_, b) in zip(en, es):
        assert normalized(lang, a) == normalized(lang, b), lang
    assert [lang for lang, _ in en].count("mermaid") == 1


def test_same_tables():
    en, es = tables(read(EN)), tables(read(ES))
    assert len(en) == len(es) == 7
    for a, b in zip(en, es):
        assert [len(row) for row in a] == [len(row) for row in b]
        code = lambda t: [re.findall(r"`[^`]+`|\*\*[\d.]+\*\*", cell) for row in t for cell in row]
        assert code(a) == code(b)


def test_same_links():
    en, es = links(read(EN)), links(read(ES))
    other = lambda ls: [l for l in ls if not l.startswith("#") and l not in READMES]
    assert other(en) == other(es)
    assert len([l for l in en if l.startswith("#")]) == len([l for l in es if l.startswith("#")])
    assert "README.es.md" in en and "README.md" in es


@pytest.mark.parametrize("rel", READMES)
def test_anchor_links_point_to_a_heading(rel):
    text = read(rel)
    anchors = {slug(h) for _, h in headings(text)}
    for target in links(text):
        if target.startswith("#"):
            assert target[1:] in anchors, (rel, target)


def images(text: str) -> list[tuple[str, str]]:
    """(alt, path) of every Markdown image."""
    return re.findall(r"!\[([^\]]*)\]\(([^)\s]+)\)", text)


def test_same_screenshots_in_both_languages():
    en, es = images(read(EN)), images(read(ES))
    assert [p for _, p in en] == [p for _, p in es] == [f"docs/images/{n}" for n in SCREENSHOTS]
    for (alt_en, _), (alt_es, _) in zip(en, es):
        assert alt_en != alt_es                                  # each language has its own alt


# ── Honesty and presentation rules ─────────────────────────────────────────

@pytest.mark.parametrize("rel", READMES)
def test_simulated_data_notice_comes_first(rel):
    text, w = read(rel), LANG[rel]
    first_quote = re.search(r"(?:^>.*\n)+", text, re.M)
    assert first_quote.start() < text.index("\n## ")
    notice = flat(re.sub(r"^> ?", "", first_quote.group(0), flags=re.M))
    for phrase in ("2024", w["real_names"], w["not_quotes"], "fetch_data.py"):
        assert phrase in notice, phrase


@pytest.mark.parametrize("rel", READMES)
def test_live_demo_url_is_the_existing_one(rel):
    text = read(rel)
    assert LIVE_DEMO in text
    urls = set(re.findall(r"https?://[^\s)`'\"<>,]+", text))
    local = {u for u in urls if re.match(r"https?://(localhost|127\.0\.0\.1)(:\d+)?(/|$)", u)}
    assert urls - local <= {LIVE_DEMO, REPOSITORY}, urls - local


@pytest.mark.parametrize("rel", READMES)
def test_screenshots_have_alt_text_and_no_placeholders_remain(rel):
    text = read(rel)
    assert "<img" not in text.lower() and not [c for c in comments(text) if "SCREENSHOT" in c]
    marker = "(simulated data)" if rel == EN else "(datos simulados)"
    for alt, path in images(text):
        assert len(alt) > 20 and alt.endswith(marker), (rel, path)


def png_size(path) -> tuple[int, int]:
    """Width and height from the PNG header (no image library needed)."""
    head = path.read_bytes()[:24]
    assert head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR", path.name
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def test_screenshot_files_are_real_pngs_at_their_viewport_size():
    folder = ROOT / "docs" / "images"
    assert sorted(p.name for p in folder.iterdir()) == sorted(SCREENSHOTS)  # no stray files
    for name, size in SCREENSHOTS.items():
        path = folder / name
        assert png_size(path) == size, name
        assert path.stat().st_size <= MAX_SCREENSHOT_BYTES, name


def test_screenshots_are_not_published():
    assert not [f for f in build_site.selected_files() if f.startswith("docs/")]


def test_cross_references_name_both_readmes():
    contract = flat(read("docs/API_CONTRACT.md"))
    assert ("[`README.md`](../README.md), *Environment variables* "
            "([`README.es.md`](../README.es.md), *Variables de entorno*)") in contract
    for rel, heading in ((EN, "#### Environment variables"), (ES, "#### Variables de entorno")):
        assert re.search(rf"^{heading}$", read(rel), re.M), rel
    unpublished = flat(read("docs/DEPLOYMENT.md").split("**Not published by Pages:**")[1].split("\n\n")[0])
    for rel in READMES:
        assert f"`{rel}`" in unpublished and rel not in build_site.selected_files()


@pytest.mark.parametrize("rel", READMES)
def test_no_badge_licence_or_emoji_headings(rel):
    text = read(rel)
    assert not re.search(r"badge|shields\.io|/actions/workflows/[\w.-]+/badge", text, re.I)
    assert not re.search(r"^#+ .*(Licen[cs]e|Licencia)", text, re.M | re.I)
    emoji = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿]")
    for _, h in headings(text):
        assert not emoji.search(h), h


@pytest.mark.parametrize("rel", READMES)
def test_no_forecast_real_time_or_return_on_investment_wording(rel):
    text = read(rel)
    assert not re.search(r"predic|real[- ]time|tiempo real|mercado abierto|\bROI\b|\bTSR\b", text, re.I)


@pytest.mark.parametrize("rel", READMES)
def test_readmes_are_not_published(rel):
    assert rel not in build_site.selected_files()


# ── Content: pages, metrics, architecture ──────────────────────────────────

@pytest.mark.parametrize("rel", READMES)
def test_all_four_pages_are_described(rel):
    features = section(read(rel), LANG[rel]["features"])
    page_headings = [h for lvl, h in headings(features) if lvl == 3]
    assert [re.search(r"`(\w+\.html)`", h).group(1) for h in page_headings] == PAGES
    assert "localStorage" in features and "?tickers=" in features and "?ticker=" in features


@pytest.mark.parametrize("rel", READMES)
def test_metrics_are_explained_honestly(rel):
    w = LANG[rel]
    metrics = flat(section(read(rel), w["metrics"]))
    for term in w["terms"]:
        assert term in metrics, term
    m = load("metrics/IAM.json")["methodology"]
    sessions = len(load("prices/IAM.json")["rows"])
    assert f"√{m['trading_days_per_year']}" in metrics and "`ddof = 1`" in metrics
    assert f"n ≥ {m['min_returns_for_annualized_return']}" in metrics
    assert f"{m['min_returns_for_volatility']} " in metrics
    for n in (sessions, sessions - 1, sessions - 199):            # sessions, intervals, SMA 200 days
        assert str(n) in metrics, n
    assert "`period_under_one_year`" in metrics and "docs/METHODOLOGY.md" in metrics
    assert "«Rentabilidad (precio)»" in metrics


def test_the_stated_rules_match_the_methodology_document():
    doc = read("docs/METHODOLOGY.md")
    for fact in ("ddof = 1", "√252", "at least **20**", "n ≥ 252", "SMA 200** exists for the last 47 days",
                 "Sharpe ratio: not provided", "a drawdown is deeper than the median when", "246 sessions", "0.988"):
        assert fact in doc, fact


@pytest.mark.parametrize("rel", READMES)
def test_company_table_matches_the_api(rel):
    data = section(read(rel), LANG[rel]["data"])
    rows = [r for t in tables(data) for r in t[2:]]
    sectors = LANG[rel]["sectors"]
    expected = [[c["ticker"], c["name"], sectors[c["sector"]] if sectors else c["sector"]]
                for c in load("companies.json")]
    assert rows == expected


@pytest.mark.parametrize("rel", READMES)
def test_period_schema_and_published_files_match_their_sources(rel):
    text, w = flat(read(rel)), LANG[rel]
    meta = load("meta.json")
    dmy = lambda iso: "/".join(reversed(iso.split("-")))
    data = flat(section(read(rel), w["data"]))
    assert dmy(meta["date_range"]["start"]) in data and dmy(meta["date_range"]["end"]) in data
    assert f"{len(load('prices/IAM.json')['rows'])} " in data
    assert w["schema"].replace("1.3", meta["schema_version"]) in flat(section(read(rel), w["api"]))
    count = len(build_site.selected_files())
    assert w["files"].replace("29", str(count)) in flat(section(read(rel), w["deploy"]))
    assert f": {count} " in flat(section(read(rel), w["architecture"]))


@pytest.mark.parametrize("rel", READMES)
def test_architecture_separates_local_flask_from_the_static_site(rel):
    arch = flat(section(read(rel), LANG[rel]["architecture"]))
    assert LANG[rel]["local_only"] in arch
    for name in ("data/api/v1/", "js/api.js", "backend/app.py", "backend/services/financial.py",
                 "scripts/export_static_api.py", "scripts/build_site.py"):
        assert name in arch, name


@pytest.mark.parametrize("rel", READMES)
def test_limitations_are_listed(rel):
    lim = flat(section(read(rel), LANG[rel]["limitations"]))
    assert "jsDelivr" in lim and "252" in lim and "5.5" in lim and "2024" in lim


# ── docs/METHODOLOGY.md (D6) ───────────────────────────────────────────────

def test_methodology_describes_the_current_annualized_return_display():
    doc = read("docs/METHODOLOGY.md")
    assert "hides its sub-line" not in doc
    for reason, script in (("Periodo inferior a un año: no se anualiza", "js/stock.js"),
                           ("No se anualiza (periodo < 1 año)", "js/compare.js")):
        assert f"«{reason}»" in doc and f"'{reason}'" in read(script)


def test_methodology_documents_where_the_medians_are_used():
    doc = read("docs/METHODOLOGY.md")
    used = section(doc, "## Cross-company summary (`/api/v1/summary`)")
    for page in PAGES[:3]:
        assert f"`{page}`" in used, page
    for label in ("Rentabilidad mediana", "Volatilidad mediana", "Máx. drawdown mediano"):
        assert f"«{label}»" in used and f">{label}<" in read("index.html"), label
    assert "Mediana (${summary.company_count} empresas)" in read("js/compare.js")
    assert "«Mediana (7 empresas)»" in used and load("summary.json")["company_count"] == 7
    assert "best_performer" in used and "tied" in used
