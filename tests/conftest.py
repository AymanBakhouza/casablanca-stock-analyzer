"""Shared fixtures for the Phase 0 baseline test suite.

Ground rules enforced here:
* Protected data files (CSV + SQLite DB) must be byte-identical before and after
  the test session; the session fails otherwise.
* backend/app.py reads SQLite read-only (Phase 2) and resolves paths from its own
  location, so it is imported from any working directory and never writes. Tests that
  need to write use temporary databases (see tests/test_phase2_*.py).
"""
from __future__ import annotations

import hashlib
import importlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
CSV_PATH = ROOT / "data" / "stocks.csv"
DB_PATH = BACKEND / "casabourse.db"
SNAPSHOT_DIR = Path(__file__).resolve().parent / "snapshots" / "api_current"
HARNESS = Path(__file__).resolve().parent / "js" / "harness.mjs"

TICKERS = ["ATW", "BCP", "CIH", "IAM", "LBV", "MNG", "TQM"]

sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(ROOT))  # fetch_data.py (generator)
os.environ.pop("CASABOURSE_DB", None)  # tests of the real app always use backend/casabourse.db


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope="session", autouse=True)
def protected_files_unchanged():
    """Fail the session if any test modifies the CSV or the DB."""
    before = {p: sha256(p) for p in (CSV_PATH, DB_PATH)}
    yield
    after = {p: sha256(p) for p in (CSV_PATH, DB_PATH)}
    changed = [str(p.relative_to(ROOT)) for p in before if before[p] != after[p]]
    assert not changed, f"Protected files were modified during tests: {changed}"


@pytest.fixture(scope="session")
def csv_rows():
    from validate_data import load_csv
    _, rows = load_csv(CSV_PATH)
    return rows


@pytest.fixture(scope="session")
def closes(csv_rows):
    """Close prices per ticker, in file order (which is date order)."""
    out: dict[str, list[float]] = {}
    for r in csv_rows:
        out.setdefault(r["ticker"], []).append(float(r["cierre"]))
    return out


@pytest.fixture(scope="session")
def flask_app():
    if not DB_PATH.exists():
        pytest.fail("backend/casabourse.db is missing; run: python scripts/db.py init")
    return importlib.import_module("app")


@pytest.fixture()
def client(flask_app):
    return flask_app.app.test_client()


@pytest.fixture(scope="session")
def run_js():
    """Run a snippet against an existing frontend script via tests/js/harness.mjs."""
    node = shutil.which("node")
    if node is None:
        # CI sets CASABOURSE_REQUIRE_NODE=1 so the frontend tests can never be skipped silently.
        if os.environ.get("CASABOURSE_REQUIRE_NODE") == "1":
            pytest.fail("node is required (CASABOURSE_REQUIRE_NODE=1) but is not installed")
        pytest.skip("node is not installed")

    def _run(script: str, snippet: str, fetch_override: Path | None = None):
        cmd = [node, str(HARNESS), script, snippet]
        if fetch_override is not None:
            cmd.append(str(fetch_override))
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=60)
        assert proc.returncode == 0, proc.stderr
        return json.loads(proc.stdout)

    return _run
