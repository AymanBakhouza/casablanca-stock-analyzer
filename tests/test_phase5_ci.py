"""Phase 5.2: CI workflow, dependency constraints and the require-Node switch.

The Pages jobs added in Phase 5.3 are tested in tests/test_phase5_pages.py; here they only
count for the action pins and the workflow-wide permission rules.

The workflow can only run on GitHub, so these tests check its text (no YAML library is a
project dependency): pinned actions, least-privilege permissions, versions and every check
the approved plan requires. The require-Node switch is tested for real in a subprocess.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys

import pytest

from conftest import ROOT

CI = ROOT / ".github" / "workflows" / "ci.yml"
PINNED_ACTIONS = {
    "actions/checkout": ("3d3c42e5aac5ba805825da76410c181273ba90b1", "v7.0.1"),
    "actions/setup-python": ("6d4fd22b20465ccc0f7354476588e8df7c9ca0e0", "v7.1.0"),
    "actions/setup-node": ("8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce", "v7.2.0"),
    "actions/upload-pages-artifact": ("fc324d3547104276b827a68afc52ff2a11cc49c9", "v5.0.0"),
    "actions/deploy-pages": ("368f82528645a54fb793d4d04e342629a3f51346", "v5.0.1"),
}
PIN = re.compile(r"^[A-Za-z0-9_.-]+==[A-Za-z0-9_.+-]+$")


@pytest.fixture(scope="module")
def ci():
    return CI.read_text(encoding="utf-8")


def jobs(ci):
    """Job id -> its text, split at the two-space-indented keys under `jobs:`."""
    body = ci[ci.index("\njobs:\n") + len("\njobs:\n"):]
    parts = re.split(r"^  ([\w-]+):\n", body, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def pins(path):
    out = {}
    for line in (ROOT / path).read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line and not line.startswith("-"):
            name, version = line.split("==")
            out[name.lower()] = version
    return out


# ── Workflow: supply chain and permissions ─────────────────────────────────

def test_actions_are_pinned_to_exact_commits(ci):
    uses = re.findall(r"^\s*(?:-\s+)?uses:\s*(\S+)(.*)$", ci, re.M)
    assert {ref.split("@")[0] for ref, _ in uses} == set(PINNED_ACTIONS)
    for ref, comment in uses:
        action, sha = ref.split("@")
        assert action in PINNED_ACTIONS, action
        assert re.fullmatch(r"[0-9a-f]{40}", sha), ref
        assert (sha, comment.strip()) == (PINNED_ACTIONS[action][0], f"# {PINNED_ACTIONS[action][1]}")


def test_least_privilege(ci):
    assert re.search(r"^permissions:\n  contents: read\n\n", ci, re.M)   # workflow-wide default
    assert ci.count("permissions:") == 2                    # the default + the deploy job
    by_job = jobs(ci)
    assert "permissions:" not in by_job["test"] and "permissions:" not in by_job["build-site"]
    assert "write" not in by_job["test"] and "write" not in by_job["build-site"]
    assert ci.count("write") == 2                           # both inside the deploy job
    assert "pull_request_target" not in ci and "secrets." not in ci
    assert "persist-credentials: false" in ci


def test_triggers(ci):
    on = ci[ci.index("\non:\n"):ci.index("\npermissions:")]
    assert re.findall(r"^  (\w+):", on, re.M) == ["push", "pull_request", "workflow_dispatch"]


# ── Workflow: environment and checks ───────────────────────────────────────

def test_versions_and_environment(ci):
    assert 'python-version: "3.11"' in ci and 'node-version: "24"' in ci
    assert "package-manager-cache: false" in ci
    assert "runs-on: ubuntu-24.04" in ci and "timeout-minutes:" in ci
    for var in ('PYTHONDONTWRITEBYTECODE: "1"', 'CASABOURSE_REQUIRE_NODE: "1"'):
        assert var in ci


def test_every_required_check_runs_in_order(ci):
    steps = [
        "python -m pip install -r requirements-dev.txt -c constraints.txt",
        "python -m pip check",
        "python -m pytest -p no:cacheprovider",
        "python scripts/export_static_api.py --check\n",
        "python scripts/validate_data.py --db backend/casabourse.db",
        "python fetch_data.py --out \"$RUNNER_TEMP/stocks.csv\" --generated-on \"$GEN\"",
        "cmp \"$RUNNER_TEMP/stocks.csv\" data/stocks.csv",
        "python scripts/db.py --db \"$RUNNER_TEMP/rebuilt.db\" init --csv \"$RUNNER_TEMP/stocks.csv\" --no-backup",
        "python scripts/export_static_api.py --check --db \"$RUNNER_TEMP/rebuilt.db\"",
        "git status --porcelain --ignored --untracked-files=all",
    ]
    positions = [ci.index(s) for s in steps]
    assert positions == sorted(positions)


def test_rebuild_reads_generation_date_from_meta(ci):
    assert "['data_generated_on']" in ci and "data/api/v1/meta.json" in ci
    assert not re.search(r"--generated-on \d", ci)          # never hard-coded


def test_no_writes_inside_the_repository(ci):
    """Rebuild artefacts go to $RUNNER_TEMP; the real database is never migrated or ingested."""
    for line in ci.splitlines():
        if "scripts/db.py" in line:
            assert '--db "$RUNNER_TEMP/' in line and "--no-backup" in line
        if "fetch_data.py" in line:
            assert '--out "$RUNNER_TEMP/' in line


# ── constraints.txt ────────────────────────────────────────────────────────

def test_constraints_are_exact_pins():
    lines = [l for l in (ROOT / "constraints.txt").read_text(encoding="utf-8").splitlines()
             if l.strip() and not l.startswith("#")]
    assert lines and all(PIN.match(l) for l in lines), [l for l in lines if not PIN.match(l)]
    assert not any(l.split("==")[0].lower() in ("pip", "setuptools", "wheel") for l in lines)


@pytest.mark.parametrize("requirements", ["requirements.txt", "requirements-dev.txt"])
def test_constraints_agree_with_requirements(requirements):
    constraints = pins("constraints.txt")
    for name, version in pins(requirements).items():
        assert constraints.get(name) == version, (name, version, constraints.get(name))


def test_constraints_document_how_to_update():
    header = (ROOT / "constraints.txt").read_text(encoding="utf-8").split("\n\n")[0]
    for text in ("python -m pip install -r requirements-dev.txt -c constraints.txt",
                 "Python 3.11", "pip freeze", "To update it"):
        assert text in header


# ── CASABOURSE_REQUIRE_NODE ────────────────────────────────────────────────

JS_TEST = "tests/test_phase1_frontend.py::test_homepage_loads_static_v1_and_renders"


def run_without_node(require: str | None) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in ("CASABOURSE_REQUIRE_NODE", "PATH")}
    env.update(PATH="", PYTHONDONTWRITEBYTECODE="1")       # node cannot be found
    if require is not None:
        env["CASABOURSE_REQUIRE_NODE"] = require
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", JS_TEST],
                          cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)


def test_js_tests_fail_without_node_when_required():
    proc = run_without_node("1")
    assert proc.returncode != 0
    assert "node is required (CASABOURSE_REQUIRE_NODE=1)" in proc.stdout
    assert "skipped" not in proc.stdout.splitlines()[-1]


@pytest.mark.parametrize("require", [None, "0"])
def test_js_tests_skip_without_node_locally(require):
    proc = run_without_node(require)
    assert proc.returncode == 0
    assert "1 skipped" in proc.stdout.splitlines()[-1]
