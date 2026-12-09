"""Phase 5.1: Flask configuration (CORS, debug mode, port).

Flask is the local development API; production is the static site. CORS is limited to /api/*
and to CASABOURSE_CORS_ORIGINS (default: the local static server on port 8000). The debugger
is off unless FLASK_DEBUG is set, and the server only listens on 127.0.0.1.

Subprocess tests import or run backend/app.py with a given environment; no server is started
(Flask.run is replaced by a stub) and no bytecode is written.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

from conftest import BACKEND

DEFAULTS = ["http://localhost:8000", "http://127.0.0.1:8000"]
EVIL = "http://evil.example"
ACAO = "Access-Control-Allow-Origin"


def run_python(code: str, **env_vars: str) -> str:
    env = {k: v for k, v in os.environ.items()
           if k not in ("CASABOURSE_CORS_ORIGINS", "FLASK_DEBUG", "PORT", "CASABOURSE_DB")}
    env.update(env_vars, PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env,
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.strip().splitlines()[-1]


# ── CORS on the real app (default origins) ─────────────────────────────────

@pytest.mark.parametrize("origin", DEFAULTS)
@pytest.mark.parametrize("path", ["/api/v1/meta", "/api/v1/metrics/IAM", "/api/stocks"])
def test_default_origins_are_allowed(client, origin, path):
    r = client.get(path, headers={"Origin": origin})
    assert r.status_code == 200
    assert r.headers.get(ACAO) == origin
    assert "Origin" in r.headers.get("Vary", "")
    assert "Access-Control-Allow-Credentials" not in r.headers


@pytest.mark.parametrize("origin", [EVIL, "http://localhost:5500", "https://localhost:8000",
                                    "http://localhost:8000.evil.example"])
@pytest.mark.parametrize("path", ["/api/v1/meta", "/api/stocks", "/api/analysis/IAM"])
def test_other_origins_get_no_cors_header(client, origin, path):
    r = client.get(path, headers={"Origin": origin})
    assert r.status_code == 200                 # CORS is enforced by the browser, not here
    assert ACAO not in r.headers


def test_no_cors_outside_api(client):
    r = client.get("/index.html", headers={"Origin": DEFAULTS[0]})
    assert ACAO not in r.headers


def test_no_cors_header_without_origin(client):
    assert ACAO not in client.get("/api/v1/meta").headers


def test_api_errors_keep_cors_for_allowed_origin(client):
    r = client.get("/api/v1/metrics/XXX", headers={"Origin": DEFAULTS[0]})
    assert r.status_code == 404 and r.get_json()["error"]["code"] == "TICKER_NOT_FOUND"
    assert r.headers.get(ACAO) == DEFAULTS[0]


def test_responses_are_unchanged_by_cors(client):
    with_origin = client.get("/api/v1/companies", headers={"Origin": DEFAULTS[0]})
    without = client.get("/api/v1/companies")
    assert with_origin.get_json() == without.get_json()


def test_preflight(client):
    ok = client.options("/api/v1/meta", headers={"Origin": DEFAULTS[1],
                                                 "Access-Control-Request-Method": "GET"})
    assert ok.status_code == 200 and ok.headers.get(ACAO) == DEFAULTS[1]
    assert "GET" in ok.headers.get("Access-Control-Allow-Methods", "")
    bad = client.options("/api/v1/meta", headers={"Origin": EVIL, "Access-Control-Request-Method": "GET"})
    assert ACAO not in bad.headers


# ── cors_origins() / normalize_origin() ────────────────────────────────────

@pytest.mark.parametrize("value", [None, "", "  ", " , ,"])
def test_cors_origins_default(flask_app, value):
    env = {} if value is None else {"CASABOURSE_CORS_ORIGINS": value}
    assert flask_app.cors_origins(env) == DEFAULTS


def test_cors_origins_are_parsed_and_normalized(flask_app):
    env = {"CASABOURSE_CORS_ORIGINS": " https://a.example , http://b.test:3000/ ,HTTP://B.TEST:3000,"
                                      "https://c.example:443, http://10.0.0.5:8080"}
    assert flask_app.cors_origins(env) == ["https://a.example", "http://b.test:3000",
                                           "https://c.example", "http://10.0.0.5:8080"]


@pytest.mark.parametrize("bad", [
    "*", "http://*", "https://*.example.com", "null",                       # wildcards / opaque
    "http://user@example.com", "http://user:pass@example.com",               # credentials
    "http://example.com/app", "http://example.com//", "http://example.com/a/",  # paths
    "http://example.com?x=1", "http://example.com/?", "http://example.com#top",  # query / fragment
    "ftp://example.com", "file:///etc/passwd", "javascript:alert(1)", "ws://example.com",  # schemes
    "localhost:8000", "example.com", "//example.com", "http:/example.com", "http://",  # no scheme / host
    "http://exa mple.com", "http://-x.com", "http://x-.com", "http://x..com", "http://ex_ample.com",
    "http://999.0.0.1", "http://[::1]:8000",                                  # malformed hosts
    "http://example.com:", "http://example.com:0", "http://example.com:65536",
    "http://example.com:80a", "http://example.com:-1",                         # malformed ports
])
def test_invalid_origins_are_rejected(flask_app, bad):
    with pytest.raises(ValueError, match="invalid CORS origin"):
        flask_app.normalize_origin(bad)
    with pytest.raises(ValueError):
        flask_app.cors_origins({"CASABOURSE_CORS_ORIGINS": f"http://localhost:8000,{bad}"})


def test_env_variable_is_applied_at_import():
    code = """
import json, app
c = app.app.test_client()
h = lambda o: c.get('/api/v1/meta', headers={'Origin': o}).headers.get('Access-Control-Allow-Origin')
print(json.dumps([h('https://a.example'), h('http://localhost:8000')]))
"""
    out = json.loads(run_python(code, CASABOURSE_CORS_ORIGINS="https://a.example"))
    assert out == ["https://a.example", None]


def test_invalid_env_variable_stops_startup():
    env = {k: v for k, v in os.environ.items() if k != "CASABOURSE_DB"}
    env.update(CASABOURSE_CORS_ORIGINS="*", PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run([sys.executable, "-c", "import app"], cwd=BACKEND, env=env,
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode != 0 and "wildcards are not allowed" in proc.stderr


# ── run_options() and the real entry point ─────────────────────────────────

def test_run_options_default(flask_app):
    assert flask_app.run_options({}) == {"host": "127.0.0.1", "port": 5000, "debug": False}


@pytest.mark.parametrize("value,expected", [("1", True), ("true", True), ("ON", True), (" yes ", True),
                                            ("0", False), ("false", False), ("", False), ("debug", False)])
def test_run_options_debug(flask_app, value, expected):
    assert flask_app.run_options({"FLASK_DEBUG": value})["debug"] is expected


def test_run_options_port(flask_app):
    assert flask_app.run_options({"PORT": "8080"})["port"] == 8080
    assert flask_app.run_options({"PORT": ""})["port"] == 5000


@pytest.mark.parametrize("port", ["abc", "0", "70000", "-1", "80.5"])
def test_run_options_invalid_port(flask_app, port):
    with pytest.raises(ValueError, match="invalid PORT"):
        flask_app.run_options({"PORT": port})


ENTRY_POINT = """
import json, runpy, flask
flask.Flask.run = lambda self, **kw: print(json.dumps(kw))
runpy.run_path('app.py', run_name='__main__')
"""


def test_entry_point_defaults_to_no_debug_on_localhost():
    assert json.loads(run_python(ENTRY_POINT)) == {"host": "127.0.0.1", "port": 5000, "debug": False}


def test_entry_point_debug_and_port_from_environment():
    got = json.loads(run_python(ENTRY_POINT, FLASK_DEBUG="1", PORT="5050"))
    assert got == {"host": "127.0.0.1", "port": 5050, "debug": True}
