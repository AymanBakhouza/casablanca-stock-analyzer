"""EXPECTED FUTURE behaviour (approved decisions + audit fixes), kept apart from current behaviour.

Every test here is a strict xfail: it must fail today. When a later phase makes one
pass, pytest reports XPASS(strict) as a failure, so the marker has to be removed
deliberately in that phase's change.

Phase 1 history: the 7 Phase 1 items (static snapshots, Flask v1, JSON errors, no localhost
URLs, simulated-data notices, no real-time claims, no prediction claims in the README) now pass
and live as regular tests in tests/test_phase1_api_v1.py and tests/test_phase1_frontend.py.

Phase 2 history: "synthetic CSV has no validation errors" now passes and lives in
tests/test_phase2_ohlc_calendar.py.
"""
from __future__ import annotations

import pytest


def future(phase: str, why: str):
    return pytest.mark.xfail(strict=True, reason=f"{phase}: {why}")


pytestmark = pytest.mark.contract_future


@future("Later phase", "legacy /api/analysis keeps prediction_next until legacy endpoints are retired "
                       "(approved decision: preserve legacy endpoints for now)")
def test_legacy_api_serves_no_prediction_fields(client):
    assert not any("predict" in k for k in client.get("/api/analysis/IAM").get_json())


@future("Phase 3", "volatility must be annualized std of daily log returns (audit P0-4)")
def test_volatility_is_annualized_log_return_std(client):
    r = client.get("/api/v1/metrics/ATW")
    assert r.status_code == 200
    assert r.get_json()["volatility_annualized_pct"] == pytest.approx(20.75, abs=0.01)  # Phase 2 regenerated data
