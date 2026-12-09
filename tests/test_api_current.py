"""CURRENT API behaviour of backend/app.py, recorded as-is (characterization tests).

These tests document what the API does today, including known defects, so later
phases can change behaviour deliberately rather than accidentally. They are NOT the
target contract — see docs/API_CONTRACT.md and tests/test_api_contract_future.py.

Snapshots live in tests/snapshots/api_current/. To re-record after an approved
behaviour change:  UPDATE_SNAPSHOTS=1 pytest tests/test_api_current.py
"""
from __future__ import annotations

import json
import os

import pytest

from conftest import SNAPSHOT_DIR, TICKERS

UPDATE = os.environ.get("UPDATE_SNAPSHOTS") == "1"


def assert_snapshot(name: str, payload):
    path = SNAPSHOT_DIR / f"{name}.json"
    if UPDATE:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
    assert path.exists(), f"Missing snapshot {path.name}; run with UPDATE_SNAPSHOTS=1"
    assert payload == json.loads(path.read_text(encoding="utf-8"))


# ── /api/stocks ─────────────────────────────────────────────────────────────

def test_stocks_snapshot(client):
    r = client.get("/api/stocks")
    assert r.status_code == 200
    assert r.mimetype == "application/json"
    assert_snapshot("stocks", r.get_json())


def test_stocks_is_one_summary_row_per_company_not_daily_history(client):
    """Audit P0-2: main.js expects daily rows; this endpoint returns aggregates."""
    data = client.get("/api/stocks").get_json()
    assert [d["ticker"] for d in data] == TICKERS
    assert set(data[0]) == {"ticker", "nombre_empresa", "sector",
                            "precio_inicial", "precio_final", "roi"}
    assert "fecha" not in data[0] and "cierre" not in data[0]


def test_stocks_body_is_single_line_json(client):
    """Audit P0-1: main.js splits on '\\n' and treats line 1 as a CSV header."""
    body = client.get("/api/stocks").get_data(as_text=True)
    assert body.strip().count("\n") == 0
    assert body.lstrip().startswith("[")


# ── /api/stock/<ticker> ─────────────────────────────────────────────────────

@pytest.mark.parametrize("ticker", TICKERS)
def test_stock_history_shape(client, ticker):
    r = client.get(f"/api/stock/{ticker}")
    assert r.status_code == 200
    rows = r.get_json()
    assert len(rows) == 246  # Phase 2: 2024 trading days per the exchange calendar
    assert set(rows[0]) == {"fecha", "ticker", "nombre_empresa", "sector", "cierre", "apertura",
                            "maximo", "minimo", "volumen", "fecha_carga"}
    assert [x["fecha"] for x in rows] == sorted(x["fecha"] for x in rows)
    assert rows[0]["fecha"] == "2024-01-02" and rows[-1]["fecha"] == "2024-12-31"


def test_stock_history_endpoints_snapshot(client):
    summary = {}
    for t in TICKERS:
        rows = client.get(f"/api/stock/{t}").get_json()
        summary[t] = {"count": len(rows), "first": rows[0], "last": rows[-1]}
    assert_snapshot("stock_history_summary", summary)


def test_stock_ticker_is_case_insensitive(client):
    assert client.get("/api/stock/iam").get_json() == client.get("/api/stock/IAM").get_json()


@pytest.mark.parametrize("path", ["/api/stock/XXX", "/api/analysis/XXX", "/api/stock/IAM%3Cscript%3E"])
def test_unknown_ticker_404(client, path):
    r = client.get(path)
    assert r.status_code == 404
    assert r.get_json() == {"error": "Ticker not found"}


# ── /api/analysis/<ticker> ──────────────────────────────────────────────────

def test_analysis_snapshot(client):
    assert_snapshot("analysis", {t: client.get(f"/api/analysis/{t}").get_json() for t in TICKERS})


def test_analysis_keys_include_prediction(client):
    """Prediction is still served today; removal is approved for a later phase."""
    assert set(client.get("/api/analysis/IAM").get_json()) == {
        "ticker", "moving_avg_20d", "volatility_pct", "roi_2024", "prediction_next", "trend"}


def test_analysis_trend_contradicts_negative_return(client):
    """Audit P1-3: full-year regression slope says 'alcista' while the year return is negative.

    Phase 0 data showed it on IAM; the Phase 2 regenerated data shows it on MNG.
    """
    a = client.get("/api/analysis/MNG").get_json()
    assert a["roi_2024"] < 0 and a["trend"] == "alcista"


# ── Cross-cutting behaviour ─────────────────────────────────────────────────

def test_cors_rejects_unknown_origin(client):
    """Audit P1-5. Phase 5 (approved): CORS used to accept every origin; it is now limited to
    /api/* and to CASABOURSE_CORS_ORIGINS (default: the local static server).
    Details in tests/test_phase5_config.py."""
    r = client.get("/api/stocks", headers={"Origin": "http://evil.example"})
    assert r.status_code == 200
    assert "Access-Control-Allow-Origin" not in r.headers


def test_unknown_route_is_html_404(client):
    r = client.get("/api/does-not-exist")
    assert r.status_code == 404
    assert r.mimetype == "text/html"


def test_debug_not_hardcoded_in_entrypoint():
    """Audit P1-5. Phase 5 (approved): app.run(debug=True) was hard-coded; the entry point now
    takes its options from run_options() (debugger off unless FLASK_DEBUG is set).
    Static check; the server is not started. Behaviour: tests/test_phase5_config.py."""
    from conftest import BACKEND
    src = (BACKEND / "app.py").read_text(encoding="utf-8")
    assert "debug=True" not in src
    assert "app.run(**run_options())" in src
