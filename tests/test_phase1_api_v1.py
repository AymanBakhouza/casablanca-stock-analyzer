"""Phase 1: API contract v1 (docs/API_CONTRACT.md §1), in Flask and as static snapshots.

Covers: payload shape and values, case-insensitive tickers, JSON errors under /api/v1,
the absence of prediction fields, Flask == static for every document, and a read-only,
deterministic static export. Legacy endpoints are covered by tests/test_api_current.py.
"""
from __future__ import annotations

import json

import pytest

from conftest import CSV_PATH, ROOT, TICKERS, sha256

STATIC_V1 = ROOT / "data" / "api" / "v1"
DOCUMENTS = (["meta", "companies", "summary"] + [f"prices/{t}" for t in TICKERS]
             + [f"metrics/{t}" for t in TICKERS])  # summary + metrics: Phase 3 (schema 1.1)


def static_doc(path: str):
    return json.loads((STATIC_V1 / f"{path}.json").read_text(encoding="utf-8"))


def all_keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from all_keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from all_keys(v)


# ── meta ────────────────────────────────────────────────────────────────────

def test_meta(client):
    r = client.get("/api/v1/meta")
    assert r.status_code == 200 and r.is_json
    m = r.get_json()
    assert m == {
        "schema_version": "1.3",
        "data_source": {"type": "synthetic", "label": "Datos simulados",
                        "description": m["data_source"]["description"]},
        "data_generated_on": "2026-12-08",
        "currency": "MAD",
        "tickers": TICKERS,
        "date_range": {"start": "2024-01-02", "end": "2024-12-31"},
    }
    assert "no son cotizaciones reales" in m["data_source"]["description"].lower()


# ── companies ───────────────────────────────────────────────────────────────

def test_companies_shape_and_order(client):
    data = client.get("/api/v1/companies").get_json()
    assert [c["ticker"] for c in data] == TICKERS
    for c in data:
        assert set(c) == {"ticker", "name", "sector", "first_date", "last_date",
                          "first_close", "last_close", "price_return_pct"}
        assert (c["first_date"], c["last_date"]) == ("2024-01-02", "2024-12-31")


def test_companies_match_legacy_and_hand_calculation(client, closes):
    """Same methodology and values as legacy /api/stocks (no methodology change)."""
    legacy = {s["ticker"]: s for s in client.get("/api/stocks").get_json()}
    for c in client.get("/api/v1/companies").get_json():
        t, old, series = c["ticker"], legacy[c["ticker"]], closes[c["ticker"]]
        assert c["name"] == old["nombre_empresa"] and c["sector"] == old["sector"]
        assert c["first_close"] == old["precio_inicial"] == series[0]
        assert c["last_close"] == old["precio_final"] == series[-1]
        assert c["price_return_pct"] == old["roi"] == round((series[-1] - series[0]) / series[0] * 100, 2), t


# ── prices ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("ticker", TICKERS)
def test_prices_match_csv(client, csv_rows, ticker):
    doc = client.get(f"/api/v1/prices/{ticker}").get_json()
    assert doc["ticker"] == ticker and doc["currency"] == "MAD"
    expected = [
        {"date": r["fecha"], "open": float(r["apertura"]), "high": float(r["maximo"]),
         "low": float(r["minimo"]), "close": float(r["cierre"]), "volume": int(r["volumen"])}
        for r in csv_rows if r["ticker"] == ticker
    ]
    assert doc["rows"] == expected
    assert [r["date"] for r in doc["rows"]] == sorted(r["date"] for r in doc["rows"])
    assert len(doc["rows"]) == 246


def test_prices_ticker_case_insensitive(client):
    lower, upper = client.get("/api/v1/prices/iam"), client.get("/api/v1/prices/IAM")
    assert lower.status_code == 200
    assert lower.get_json() == upper.get_json()


# ── errors ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("path, status, code", [
    ("/api/v1/prices/XXX", 404, "TICKER_NOT_FOUND"),
    ("/api/v1/prices/%3Cscript%3E", 404, "TICKER_NOT_FOUND"),
    ("/api/v1/prices/IAMXXXXXXXXXXXXX", 404, "TICKER_NOT_FOUND"),
    ("/api/v1/nope", 404, "NOT_FOUND"),
    ("/api/v1", 404, "NOT_FOUND"),
])
def test_v1_errors_are_json(client, path, status, code):
    r = client.get(path)
    assert r.status_code == status
    assert r.is_json, r.mimetype
    body = r.get_json()
    assert set(body) == {"error"} and set(body["error"]) == {"code", "message"}
    assert body["error"]["code"] == code
    assert "<" not in body["error"]["message"]  # requested value is never echoed


def test_v1_wrong_method_is_json(client):
    r = client.post("/api/v1/companies")
    assert r.status_code == 405 and r.is_json
    assert r.get_json()["error"]["code"] == "METHOD_NOT_ALLOWED"


def test_non_v1_errors_unchanged(client):
    """Legacy behaviour preserved: HTML 404 outside /api/v1, legacy JSON error format."""
    assert client.get("/api/nope").mimetype == "text/html"
    assert client.get("/api/stock/XXX").get_json() == {"error": "Ticker not found"}


# ── approved decision 3: no prediction in v1 ────────────────────────────────

@pytest.mark.parametrize("path", DOCUMENTS)
def test_v1_has_no_prediction_fields(client, path):
    doc = client.get(f"/api/v1/{path}").get_json()
    keys = set(all_keys(doc))
    assert not any("predict" in k or "forecast" in k for k in keys)
    assert "trend" not in keys  # the legacy name is never used in v1
    if not path.startswith("metrics/"):
        assert "trend_state" not in keys
        return
    # Phase 3 (approved): metrics carries a CURRENT-STATE trend from documented SMA rules,
    # named trend_state, never the legacy slope extrapolation. Only this exact shape is allowed.
    trend = doc["trend_state"]
    assert set(trend) == {"state", "rule", "close", "sma_50", "sma_200"}
    assert trend["state"] in {"alcista", "bajista", "mixta", "insufficient_data"}
    assert "no es una previsión" in trend["rule"]


# ── approved decision 1: static snapshots identical to Flask ────────────────

@pytest.mark.parametrize("path", DOCUMENTS)
def test_static_snapshot_equals_flask(client, path):
    assert static_doc(path) == client.get(f"/api/v1/{path}").get_json()


def test_static_snapshots_are_up_to_date():
    from export_static_api import build, stale_files
    assert stale_files(build(), STATIC_V1) == []


def test_static_export_is_deterministic_and_read_only(tmp_path):
    from export_static_api import main
    before = sha256(CSV_PATH)
    assert main(["--out", str(tmp_path / "a")]) == 0
    assert main(["--out", str(tmp_path / "b")]) == 0
    files_a = sorted(p.relative_to(tmp_path / "a") for p in (tmp_path / "a").rglob("*.json"))
    files_b = sorted(p.relative_to(tmp_path / "b") for p in (tmp_path / "b").rglob("*.json"))
    assert files_a == files_b and len(files_a) == len(DOCUMENTS)
    for rel in files_a:
        assert (tmp_path / "a" / rel).read_bytes() == (tmp_path / "b" / rel).read_bytes()
    assert main(["--out", str(tmp_path / "a"), "--check"]) == 0
    (tmp_path / "a" / "meta.json").write_text("{}")
    assert main(["--out", str(tmp_path / "a"), "--check"]) == 1
    assert sha256(CSV_PATH) == before
