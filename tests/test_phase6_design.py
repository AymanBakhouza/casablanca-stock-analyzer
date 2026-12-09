"""Phase 6.2: design system.

Rules checked here (decisions D1–D4, all option A):
- Every colour, font size, radius and spacing value comes from the tokens in :root (css/style.css).
- Green and red (--gain, --loss) only mean gain and loss.
- Company colours (CasaUI.TICKER_COLORS) appear only on chart lines and their legend: never in
  CSS or HTML, never on the hero chart, the company badge or any other interface element.
- Bebas Neue only for brand and titles; figures use DM Mono with tabular numbers.
- The palette keeps contrast and stays distinct from the gain/loss colours.
"""
from __future__ import annotations

import itertools
import json
import math
import re

import pytest

from conftest import ROOT

PAGES = ["index.html", "stock.html", "compare.html", "watchlist.html"]
SCRIPTS = ["main.js", "stock.js", "compare.js", "watchlist.js"]
COMMON = "js/api.js,js/common.js"
HOME = COMMON + ",js/main.js"
STOCK = COMMON + ",js/stock.js"


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def css_text(rel):
    return re.sub(r"/\*.*?\*/", "", read(rel), flags=re.S)  # comments removed


STYLE, STOCK_CSS = css_text("css/style.css"), css_text("css/stock.css")
ROOT_BLOCK = re.search(r":root\s*\{(.*?)\}", STYLE, re.S).group(1)
TOKENS = dict(re.findall(r"--([\w-]+):\s*([^;]+);", ROOT_BLOCK))
OUTSIDE_ROOT = {"css/style.css": STYLE.replace(ROOT_BLOCK, ""), "css/stock.css": STOCK_CSS}
TICKER_COLORS = dict(re.findall(r"(\w+): '(#[0-9a-f]{6})'",
                                re.search(r"TICKER_COLORS = \{(.*?)\}", read("js/common.js"), re.S).group(1)))
CHART_THEME = dict(re.findall(r"(\w+): '([^']+)'",
                              re.search(r"CHART_THEME = \{(.*?)\};", read("js/common.js"), re.S).group(1)))


def rules(css):
    """(selector, declarations) of every innermost rule, media queries included."""
    return [(s.strip(), d) for s, d in re.findall(r"([^{}]+)\{([^{}]*)\}", css)]


# ── Contrast and colour distance helpers (WCAG 2.x, CIE76) ──

def _rgb(hex_color):
    return [int(hex_color[i:i + 2], 16) for i in (1, 3, 5)]


def _lin(c):
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _lum(hex_color):
    r, g, b = (_lin(c) for c in _rgb(hex_color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    hi, lo = sorted([_lum(a), _lum(b)], reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _lab(hex_color):
    r, g, b = (_lin(c) for c in _rgb(hex_color))
    x = (r * 0.4124 + g * 0.3576 + b * 0.1805) / 0.95047
    y = r * 0.2126 + g * 0.7152 + b * 0.0722
    z = (r * 0.0193 + g * 0.1192 + b * 0.9505) / 1.08883
    f = lambda t: t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116  # noqa: E731
    return 116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))


def delta_e(a, b):
    return math.dist(_lab(a), _lab(b))


# ── 1. Tokens ──

def test_tokens_are_defined():
    required = (
        ["bg", "bg-2", "bg-3", "border", "border-strong", "text", "text-muted", "text-dim",
         "gain", "gain-bg", "loss", "loss-bg", "neutral", "neutral-bg",
         "warning", "warning-bg", "warning-border", "danger", "danger-bg", "danger-border", "focus",
         "font-display", "font-body", "font-mono", "shadow-pop", "dur", "ease", "container"]
        + [f"fs-{s}" for s in ("xs", "sm", "base", "md", "lg", "xl", "2xl", "display")]
        + [f"space-{n}" for n in range(1, 9)]
        + ["radius-xs", "radius-sm", "radius", "radius-pill"])
    missing = [name for name in required if name not in TOKENS]
    assert not missing, missing
    # Old hue-named colours are gone: colours are named by meaning.
    for old in ("green", "red", "blue", "amber", "purple", "font-head"):
        assert f"--{old}" not in STYLE + STOCK_CSS, old


@pytest.mark.parametrize("rel", list(OUTSIDE_ROOT))
def test_no_raw_colours_outside_root(rel):
    raw = re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(|\b(?:white|black)\b(?!-)", OUTSIDE_ROOT[rel])
    assert raw == [], raw


@pytest.mark.parametrize("rel", list(OUTSIDE_ROOT))
def test_sizes_and_spacing_use_tokens(rel):
    allowed = re.compile(r"var\(--[\w-]+\)|0|auto|-1px|1px|2px|50%|!important")
    bad = []
    for prop, value in re.findall(r"(font-size|border-radius|padding(?:-[a-z]+)?|margin(?:-[a-z]+)?|"
                                  r"gap|row-gap|column-gap)\s*:\s*([^;]+);", OUTSIDE_ROOT[rel]):
        bad += [f"{prop}: {value}" for part in value.split() if not allowed.fullmatch(part)]
    assert bad == [], bad


# ── 2. Colour meaning ──

def test_gain_and_loss_only_mean_gain_and_loss():
    allowed = {".roi-positive", ".roi-negative", ".variation-positive", ".variation-negative",
               ".price-change.roi-positive", ".price-change.roi-negative",
               ".trend-alcista", ".trend-bajista"}
    for css in (STYLE, STOCK_CSS):
        for selector, body in rules(css):
            if re.search(r"var\(--(?:gain|loss)", body):
                assert set(s.strip() for s in selector.split(",")) <= allowed, selector


def test_company_colours_never_in_css_or_html():
    text = (STYLE + STOCK_CSS + "".join(read(p) for p in PAGES)).lower()
    for ticker, colour in TICKER_COLORS.items():
        assert colour not in text, (ticker, colour)


def test_company_colours_only_on_chart_lines():
    """colorFor() is called only where a chart line (and its legend) is drawn."""
    allowed = {"main.js": {"renderMainChart", "renderReturnBars"}, "stock.js": {"renderChart"},  # 6.5: bars
               "compare.js": {"renderChart", "renderBars"}, "watchlist.js": set()}  # 6.4: bars
    for name in SCRIPTS:
        src = read(f"js/{name}")
        for m in re.finditer(r"colorFor\(", src):
            fn = re.findall(r"function (\w+)\(", src[:m.start()])[-1]
            assert fn in allowed[name], (name, fn)
    stock = read("js/stock.js")
    assert "companyBadge').style" not in stock and "TICKER_COLORS" not in stock


def test_no_inline_styles():
    for page in PAGES:
        assert 'style="' not in read(page), page
    for name in SCRIPTS:
        src = read(f"js/{name}")
        assert 'style="' not in src, name
        # The only style set from JS is the chart legend colour (stock page).
        for line in re.findall(r".*\.style\..*", src):
            assert "legend" in line, (name, line)


# ── 3. Typography ──

def test_figures_that_take_a_sign_class_set_no_colour():
    """stock.css loads after style.css: a colour on these rules would hide roi-*/trend-* colours."""
    for css in (STYLE, STOCK_CSS):
        for selector, body in rules(css):
            names = {s.strip() for s in selector.split(",")}
            if names & {".kpi-value", ".card-value", ".watchlist-return"}:
                assert not re.search(r"(?<![-\w])color\s*:", body), selector
    # .card-sub keeps its dim default; the sign classes come later in the same file and win.
    assert STYLE.index(".card-sub {") < STYLE.index(".roi-positive {")


def test_display_font_only_for_brand_and_titles():
    allowed = {".brand-name", ".hero-title", ".section-title", ".page-title", ".company-name"}
    for css in (STYLE, STOCK_CSS):
        for selector, body in rules(css):
            if "var(--font-display)" in body:
                assert set(s.strip() for s in selector.split(",")) <= allowed, selector


def test_figures_use_mono_with_tabular_numbers():
    assert re.search(r"body \{[^}]*font-variant-numeric: tabular-nums", STYLE)
    found = {}
    for css in (STYLE, STOCK_CSS):
        for selector, body in rules(css):
            for s in selector.split(","):
                found.setdefault(s.strip(), "")
                found[s.strip()] += body
    for sel in (".card-value", ".kpi-value", ".price-value", ".num", ".watchlist-price",
                ".roi-positive", ".roi-negative", ".roi-neutral",
                ".variation-positive", ".variation-negative", ".variation-neutral"):
        assert "var(--font-mono)" in found.get(sel, ""), sel


@pytest.mark.parametrize("page", PAGES)
def test_pages_share_fonts_and_have_no_emoji_icons(page):
    html = read(page)
    assert "DM+Sans:wght@400;500;600&" in html and "300;" not in html
    assert "card-icon" not in html
    assert not re.search(r"[\U0001F300-\U0001FAFF]", html)


@pytest.mark.parametrize("page", ["compare.html", "watchlist.html"])
def test_page_titles_share_one_style(page):
    assert re.search(r'<h1 class="page-title">', read(page))


def test_compare_table_scrolls_inside_a_labelled_region():
    html = read("compare.html")
    wrap = html.index('<div class="table-wrap" role="region" aria-label="Tabla comparativa" tabindex="0">')
    assert wrap < html.index('<table class="compare-table">')


def test_still_two_stylesheets_for_pages():
    # Pages publishes exactly 29 files (Phase 5): no new CSS file.
    assert sorted(p.name for p in (ROOT / "css").glob("*.css")) == ["stock.css", "style.css"]


# ── 4. Palette (D1, D2) ──

def test_company_palette_contrast_and_distinctness():
    bg = TOKENS["bg"].strip()
    for ticker, colour in TICKER_COLORS.items():
        assert contrast(colour, bg) >= 3, (ticker, round(contrast(colour, bg), 2))  # WCAG non-text
        for meaning in ("gain", "loss"):
            assert delta_e(colour, TOKENS[meaning].strip()) >= 30, (ticker, meaning)
    for (a, ca), (b, cb) in itertools.combinations(TICKER_COLORS.items(), 2):
        assert delta_e(ca, cb) >= 20, (a, b, round(delta_e(ca, cb), 1))


def test_interface_colours_are_not_company_colours():
    """D1: the warning (simulated data, favourites) and focus colours are never a company colour."""
    for token in ("warning", "focus", "text", "text-muted", "gain", "loss"):
        for ticker, colour in TICKER_COLORS.items():
            assert delta_e(TOKENS[token].strip(), colour) >= 20, (token, ticker)


def test_neutral_chart_colours_are_not_company_colours():
    for key in ("sma", "heroLine"):
        assert CHART_THEME[key] not in TICKER_COLORS.values(), key
        assert delta_e(CHART_THEME[key], TOKENS["gain"].strip()) >= 30, key
    assert CHART_THEME["sma"] != CHART_THEME["heroLine"]


def test_text_tokens_meet_wcag_aa_on_every_surface():
    for fg in ("text", "text-muted", "text-dim", "neutral", "warning", "gain", "loss", "danger"):
        for bg in ("bg", "bg-2", "bg-3"):
            ratio = contrast(TOKENS[fg].strip(), TOKENS[bg].strip())
            assert ratio >= 4.5, (fg, bg, round(ratio, 2))


# ── 5. Pages (Node harness) ──

HOME_STATE = """({
  median: __elements.medianReturn.className, best: __elements.bestReturn.className,
  caption: __elements.heroChartCaption.textContent, table: __elements.stocksTableBody.innerHTML,
  tooltip: __charts.filter(c => c.config.type === 'line' && c.config.data.datasets[0].label)[0]
    .config.options.plugins.tooltip.bodyColor ?? null,
  errors: __errors,
})"""


def patch_api(method, body):
    return (f"(() => {{ const orig = CasaAPI.{method}; "
            f"CasaAPI.{method} = (...a) => orig(...a).then(r => ({body})(r)); }})(), ")


@pytest.mark.js
@pytest.mark.parametrize("median,cls", [(0.9, "roi-positive"), (-2.5, "roi-negative"), (0, "roi-neutral")])
def test_summary_cards_colour_by_sign(run_js, median, cls):
    got = run_js(HOME, patch_api("getSummary", f"s => Object.assign(s, {{median_price_return_pct: {median}}})")
                 + f"init().then(() => {HOME_STATE})")
    assert got["errors"] == []
    assert got["median"] == f"card-value {cls}"
    assert got["best"] == "card-pair-value roi-positive"   # CIH +28,03 %


@pytest.mark.js
def test_market_page_is_neutral(run_js):
    got = run_js(HOME, f"init().then(() => {HOME_STATE})")
    meta = json.loads(read("data/api/v1/meta.json"))
    assert got["caption"].startswith("IAM · Maroc Telecom · ")
    assert got["caption"].endswith("02/01/2024 – 31/12/2024") and meta["date_range"]["end"] == "2024-12-31"
    assert got["tooltip"] is None                    # tooltip text is not coloured by company
    assert 'style="' not in got["table"]
    # Phase 6.5: first and last close plus volatility are neutral; drawdowns are losses; no "#" column.
    assert got["table"].count('<td class="num">') == 21 and got["table"].count('<td class="num roi-negative">') == 7
    assert "cell-dim" not in got["table"]


STOCK_STATE = """({
  table: __elements.dailyTableBody.innerHTML,
  roi: __elements.kpiROI.className, dd: __elements.kpiDrawdown.className,
  badgeStyle: __elements.companyBadge.style, errors: __errors,
})"""


@pytest.mark.js
def test_stock_page_is_neutral_outside_the_chart(run_js):
    got = run_js(STOCK, f"(window.location.search = '?ticker=ATW', init()).then(() => {STOCK_STATE})")
    assert got["errors"] == [] and got["badgeStyle"] == {}
    assert got["roi"] == "kpi-value roi-negative" and got["dd"] == "kpi-value roi-negative"
    first_row = got["table"].split("</tr>")[0]
    assert "var(--" not in first_row and 'style="' not in first_row
    assert '<td class="num">461,35</td>' in first_row and '<td class="num">456,65</td>' in first_row


@pytest.mark.js
def test_stock_empty_state_clears_sign_classes(run_js):
    snippet = (f"(window.location.search = '?ticker=ATW', init())"
               f".then(() => {{ renderEmptyState('x'); return {STOCK_STATE}; }})")
    got = run_js(STOCK, snippet)
    assert got["roi"] == "kpi-value" and got["dd"] == "kpi-value"
