"""EXPECTED FUTURE behaviour (approved decisions + audit fixes), kept apart from current behaviour.

Every test here is a strict xfail: it must fail today. When a later phase makes one
pass, pytest reports XPASS(strict) as a failure, so the marker has to be removed
deliberately in that phase's change. Field names follow the DRAFT contract in
docs/API_CONTRACT.md §2 and may be adjusted when that draft is approved in Phase 1.
"""
from __future__ import annotations

import json
import re

import pytest

from conftest import CSV_PATH, ROOT

STATIC_V1 = ROOT / "data" / "api" / "v1"
PAGES = ["index.html", "stock.html", "compare.html", "watchlist.html"]


def future(phase: str, why: str):
    return pytest.mark.xfail(strict=True, reason=f"{phase}: {why}")


pytestmark = pytest.mark.contract_future


# ── Approved decision 1: static JSON snapshots + Flask share one contract ──

@future("Phase 1/5", "static v1 snapshots not generated yet (audit P0-3)")
def test_static_snapshots_exist():
    for name in ("meta.json", "companies.json"):
        assert (STATIC_V1 / name).is_file(), name


@future("Phase 1", "Flask /api/v1 not implemented yet")
def test_flask_and_static_serve_identical_companies(client):
    r = client.get("/api/v1/companies")
    assert r.status_code == 200
    assert r.get_json() == json.loads((STATIC_V1 / "companies.json").read_text(encoding="utf-8"))


@future("Phase 1", "errors under /api/v1 must be JSON with a code (currently HTML 404)")
def test_v1_unknown_ticker_error_is_json(client):
    r = client.get("/api/v1/prices/XXX")
    assert r.status_code == 404
    assert r.is_json, f"expected JSON error body, got {r.mimetype}"
    assert r.get_json()["error"]["code"] == "TICKER_NOT_FOUND"


@future("Phase 1", "homepage still calls a localhost API (audit P0-1/P0-3)")
def test_frontend_has_no_localhost_urls():
    offenders = [p.name for p in (ROOT / "js").glob("*.js")
                 if re.search(r"127\.0\.0\.1|localhost", p.read_text(encoding="utf-8"))]
    assert offenders == []


# ── Approved decision 2: synthetic data clearly labelled everywhere ─────────

@future("Phase 1", "only index.html mentions simulated data (audit P0-6)")
def test_every_page_labels_data_as_simulated():
    missing = [p for p in PAGES if "simulad" not in (ROOT / p).read_text(encoding="utf-8").lower()]
    assert missing == []


@future("Phase 1", "pages/README still claim real-time data or an open market (audit P0-6)")
def test_no_real_time_or_live_market_claims():
    pattern = re.compile(r"tiempo real|mercado abierto|real[- ]time", re.IGNORECASE)
    offenders = [p for p in PAGES + ["README.md"] if pattern.search((ROOT / p).read_text(encoding="utf-8"))]
    assert offenders == []


# ── Approved decision 3: no prediction feature ──────────────────────────────

@future("Phase 1", "API still serves prediction_next")
def test_api_serves_no_prediction_fields(client):
    for path in ("/api/analysis/IAM", "/api/v1/metrics/IAM"):
        r = client.get(path)
        if r.status_code == 200:
            assert not any("predict" in k for k in r.get_json()), path


@future("Phase 1", "README still advertises predictions")
def test_readme_makes_no_prediction_claims():
    assert not re.search(r"predic", (ROOT / "README.md").read_text(encoding="utf-8"), re.IGNORECASE)


# ── Audit fixes: financial correctness and data validity ────────────────────

@future("Phase 3", "volatility must be annualized std of daily log returns (audit P0-4)")
def test_volatility_is_annualized_log_return_std(client):
    r = client.get("/api/v1/metrics/ATW")
    assert r.status_code == 200
    assert r.get_json()["volatility_annualized_pct"] == pytest.approx(20.74, abs=0.01)


@future("Phase 2", "synthetic CSV has 481 OHLC errors (audit P0-5)")
def test_csv_has_no_validation_errors():
    from validate_data import load_csv, validate_rows
    header, rows = load_csv(CSV_PATH)
    assert not validate_rows(header, rows).has_errors
