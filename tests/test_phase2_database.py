"""Phase 2: SQLite schema, migrations, transactional UPSERT ingestion, single source of truth.

Every test that writes uses a temporary database; backend/casabourse.db is only read
(and conftest.protected_files_unchanged fails the session if it changes).
"""
from __future__ import annotations

import importlib.util
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import BACKEND, CSV_PATH, DB_PATH, ROOT, TICKERS, sha256

import database
import ingest
from database import (LATEST_VERSION, MIGRATIONS, Migration, MigrationError, SchemaError,
                      connect_readonly, current_version, migrate)
from ingest import IngestionError, ingest_csv
from validate_data import REQUIRED_COLUMNS

HEADER = list(REQUIRED_COLUMNS) + ["fecha_carga"]
LEGACY_SCHEMA = """
CREATE TABLE companies (id INTEGER PRIMARY KEY AUTOINCREMENT, ticker TEXT UNIQUE, nombre TEXT, sector TEXT);
CREATE TABLE prices (id INTEGER PRIMARY KEY AUTOINCREMENT, ticker TEXT, fecha TEXT, apertura REAL,
                     cierre REAL, maximo REAL, minimo REAL, volumen INTEGER);
"""


# ── helpers ─────────────────────────────────────────────────────────────────

def write_csv(path: Path, rows: list[dict]) -> Path:
    lines = [",".join(HEADER)] + [",".join(str(r[c]) for c in HEADER) for r in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def row(fecha, ticker="AAA", o=10.0, h=11.0, l=9.0, c=10.5, v=100, name="Acme", sector="Test"):
    return {"fecha": fecha, "ticker": ticker, "nombre_empresa": name, "sector": sector,
            "apertura": o, "maximo": h, "minimo": l, "cierre": c, "volumen": v,
            "fecha_carga": "2026-01-01"}


GOOD = [row("2024-01-02"), row("2024-01-03", o=10.5, c=10.8, h=11.0, l=10.4),
        row("2024-01-02", ticker="BBB", name="Beta"), row("2024-01-03", ticker="BBB", name="Beta")]


def dump(db: Path) -> list:
    conn = sqlite3.connect(db)
    try:
        return [conn.execute(f"SELECT * FROM {t} ORDER BY 1").fetchall()
                for t in ("companies", "prices", "ingestion_runs", "schema_migrations")]
    finally:
        conn.close()


@pytest.fixture()
def db(tmp_path) -> Path:
    path = tmp_path / "t.db"
    migrate(path, backup=False)
    return path


@pytest.fixture()
def legacy_db(tmp_path) -> Path:
    """A database exactly as the pre-Phase-2 app.py created it (unversioned v1)."""
    path = tmp_path / "legacy.db"
    conn = sqlite3.connect(path)
    conn.executescript(LEGACY_SCHEMA)
    conn.executemany("INSERT INTO companies (ticker, nombre, sector) VALUES (?, ?, ?)",
                     [("AAA", "Acme", "Test"), ("BBB", "Beta", "Test")])
    conn.executemany("INSERT INTO prices (ticker, fecha, apertura, cierre, maximo, minimo, volumen) "
                     "VALUES (?, ?, ?, ?, ?, ?, ?)",
                     [("AAA", "2024-01-01", 10, 10.5, 10.2, 9.0, 5),   # legacy OHLC error kept as-is
                      ("AAA", "2024-01-02", 10, 10.5, 11, 9, 6),
                      ("BBB", "2024-01-02", 20, 21, 22, 19, 7)])
    conn.commit()
    conn.close()
    return path


# ── Migrations ──────────────────────────────────────────────────────────────

def test_fresh_database_gets_latest_schema(db):
    conn = sqlite3.connect(db)
    assert current_version(conn) == LATEST_VERSION == 2
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
    assert [r[0] for r in conn.execute("SELECT version FROM schema_migrations ORDER BY 1")] == [1, 2]
    fks = conn.execute("PRAGMA foreign_key_list(prices)").fetchall()
    assert [(f[2], f[3], f[4]) for f in fks] == [("companies", "ticker", "ticker")]
    unique = [i for i in conn.execute("PRAGMA index_list(prices)").fetchall() if i[2] == 1]
    assert any([c[2] for c in conn.execute(f"PRAGMA index_info('{i[1]}')")] == ["ticker", "fecha"]
               for i in unique)
    assert "idx_prices_fecha" in {i[1] for i in conn.execute("PRAGMA index_list(prices)")}
    conn.close()


def test_migrate_is_idempotent(db):
    before = sha256(db)
    assert migrate(db, backup=False)["applied"] == []
    assert sha256(db) == before


def test_legacy_database_migration_preserves_every_record(legacy_db, tmp_path):
    conn = sqlite3.connect(legacy_db)
    companies = conn.execute("SELECT id, ticker, nombre, sector FROM companies ORDER BY id").fetchall()
    prices = conn.execute("SELECT id, ticker, fecha, apertura, cierre, maximo, minimo, volumen "
                          "FROM prices ORDER BY id").fetchall()
    assert current_version(conn) == 1
    conn.close()

    summary = migrate(legacy_db, backup_dir=tmp_path / "bk")
    assert summary["from_version"] == 1 and summary["to_version"] == 2 and summary["applied"] == [2]

    conn = sqlite3.connect(legacy_db)
    assert conn.execute("SELECT id, ticker, nombre, sector FROM companies ORDER BY id").fetchall() == companies
    assert conn.execute("SELECT id, ticker, fecha, apertura, cierre, maximo, minimo, volumen "
                        "FROM prices ORDER BY id").fetchall() == prices
    assert conn.execute("SELECT COUNT(*) FROM prices WHERE fecha_carga IS NULL").fetchone()[0] == 3
    names = [r[0] for r in conn.execute("SELECT name FROM schema_migrations ORDER BY version")]
    assert names == ["legacy_baseline (adopted existing database)", "integrity_constraints"]
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    conn.close()

    # The backup is a faithful copy of the pre-migration database.
    backup = summary["backup"]
    assert backup.parent == tmp_path / "bk"
    b = sqlite3.connect(backup)
    assert current_version(b) == 1
    assert b.execute("SELECT id, ticker, fecha, apertura, cierre, maximo, minimo, volumen "
                     "FROM prices ORDER BY id").fetchall() == prices
    b.close()


def test_migration_refuses_legacy_duplicates_and_leaves_db_untouched(legacy_db):
    conn = sqlite3.connect(legacy_db)
    conn.execute("INSERT INTO prices (ticker, fecha, apertura, cierre, maximo, minimo, volumen) "
                 "VALUES ('AAA', '2024-01-02', 10, 10.5, 11, 9, 6)")
    conn.commit()
    conn.close()
    before = sha256(legacy_db)
    with pytest.raises(MigrationError, match="duplicated"):
        migrate(legacy_db, backup=False)
    assert sha256(legacy_db) == before
    assert current_version(sqlite3.connect(legacy_db)) == 1


def test_failed_migration_rolls_back_completely(legacy_db, monkeypatch):
    def explode(conn):
        conn.execute("DROP TABLE prices")
        conn.execute("CREATE TABLE half_done (x)")
        raise RuntimeError("boom")

    monkeypatch.setattr(database, "MIGRATIONS",
                        MIGRATIONS[:1] + (Migration(2, "broken", explode, rebuilds_tables=True),))
    before = sha256(legacy_db)
    with pytest.raises(RuntimeError, match="boom"):
        migrate(legacy_db, backup=False)
    assert sha256(legacy_db) == before
    conn = sqlite3.connect(legacy_db)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "prices" in tables and "half_done" not in tables and "schema_migrations" not in tables


def test_schema_constraints_enforced(db):
    ingest_csv(db, write_csv(db.parent / "g.csv", GOOD))
    conn = database.connect(db)
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        conn.execute("INSERT INTO prices (ticker, fecha, apertura, cierre, maximo, minimo, volumen) "
                     "VALUES ('AAA', '2024-01-02', 1, 1, 1, 1, 1)")
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        conn.execute("INSERT INTO prices (ticker, fecha, apertura, cierre, maximo, minimo, volumen) "
                     "VALUES ('ZZZ', '2024-01-09', 1, 1, 1, 1, 1)")
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        conn.execute("INSERT INTO prices (ticker, fecha, apertura, cierre, maximo, minimo, volumen) "
                     "VALUES ('AAA', '2024-01-09', 1, 1, 1, 2, 1)")  # high < low
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        conn.execute("INSERT INTO prices (ticker, fecha, apertura, cierre, maximo, minimo, volumen) "
                     "VALUES ('AAA', '2024-02-30', 1, 1, 1, 1, 1)")  # not a real date
    conn.close()


def test_readonly_connection_never_creates_a_file(tmp_path):
    missing = tmp_path / "nope.db"
    with pytest.raises(SchemaError):
        connect_readonly(missing)
    assert not missing.exists()


# ── Ingestion ───────────────────────────────────────────────────────────────

def test_ingest_inserts_and_logs_run(db):
    r = ingest_csv(db, write_csv(db.parent / "g.csv", GOOD))
    assert (r.inserted, r.updated, r.unchanged, r.pruned) == (4, 0, 0, 0)
    conn = sqlite3.connect(db)
    assert conn.execute("SELECT COUNT(*) FROM prices").fetchone()[0] == 4
    run = conn.execute("SELECT source_file, rows_in_source, inserted FROM ingestion_runs").fetchall()
    assert run == [("g.csv", 4, 4)]  # never an absolute path


def test_duplicate_ingestion_creates_no_duplicates(db):
    src = write_csv(db.parent / "g.csv", GOOD)
    ingest_csv(db, src)
    first = dump(db)[1]
    r = ingest_csv(db, src)
    assert (r.inserted, r.updated, r.unchanged) == (0, 0, 4)
    assert dump(db)[1] == first
    conn = sqlite3.connect(db)
    assert conn.execute("SELECT COUNT(*) FROM (SELECT 1 FROM prices GROUP BY ticker, fecha "
                        "HAVING COUNT(*) > 1)").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM ingestion_runs").fetchone()[0] == 2


def test_upsert_updates_changed_rows_in_place(db):
    ingest_csv(db, write_csv(db.parent / "g.csv", GOOD))
    ids = dump(db)[1]
    changed = [dict(r) for r in GOOD]
    changed[0]["cierre"], changed[0]["maximo"] = 10.9, 11.5
    r = ingest_csv(db, write_csv(db.parent / "g2.csv", changed))
    assert (r.inserted, r.updated, r.unchanged) == (0, 1, 3)
    after = dump(db)[1]
    assert [x[0] for x in after] == [x[0] for x in ids]  # same ids: updated, not re-inserted
    assert sqlite3.connect(db).execute(
        "SELECT cierre, maximo FROM prices WHERE ticker='AAA' AND fecha='2024-01-02'").fetchone() == (10.9, 11.5)


def test_csv_with_duplicate_rows_is_rejected_before_writing(db):
    ingest_csv(db, write_csv(db.parent / "g.csv", GOOD))
    before = sha256(db)
    with pytest.raises(IngestionError, match="duplicate_row"):
        ingest_csv(db, write_csv(db.parent / "d.csv", GOOD + [GOOD[0]]))
    assert sha256(db) == before


def test_csv_with_ohlc_errors_is_rejected_before_writing(db):
    before = sha256(db)
    with pytest.raises(IngestionError, match="high_below_open_close") as exc:
        ingest_csv(db, write_csv(db.parent / "bad.csv", GOOD + [row("2024-01-04", h=10.2)]))
    assert exc.value.report.error_count == 1
    assert sha256(db) == before


def test_failure_inside_transaction_rolls_back_everything(db):
    """A DB constraint fails after earlier rows were already written: nothing persists."""
    ingest_csv(db, write_csv(db.parent / "g.csv", GOOD))
    before = dump(db)
    rows = GOOD + [row("2024-01-04", ticker="ccc", name="Gamma")]  # passes CSV checks, fails ticker CHECK
    with pytest.raises(sqlite3.IntegrityError):
        ingest_csv(db, write_csv(db.parent / "x.csv", rows))
    assert dump(db) == before


def test_failure_just_before_commit_rolls_back_everything(db, monkeypatch):
    ingest_csv(db, write_csv(db.parent / "g.csv", GOOD))
    before = dump(db)
    changed = [dict(r, cierre=10.45) for r in GOOD] + [row("2024-01-04", o=10.5, c=10.6, h=10.7, l=10.4)]

    def fail(*a, **k):
        raise RuntimeError("disk full")

    monkeypatch.setattr(ingest, "_record_run", fail)
    with pytest.raises(RuntimeError, match="disk full"):
        ingest_csv(db, write_csv(db.parent / "c.csv", changed), prune=True)
    assert dump(db) == before


def test_rows_missing_from_csv_are_kept_unless_prune(db):
    ingest_csv(db, write_csv(db.parent / "g.csv", GOOD))
    subset = write_csv(db.parent / "s.csv", GOOD[:2])
    r = ingest_csv(db, subset)
    assert r.pruned == 0 and len(dump(db)[1]) == 4 and len(dump(db)[0]) == 2
    r = ingest_csv(db, subset, prune=True)
    assert r.pruned == 2
    assert len(dump(db)[1]) == 2
    assert [c[1] for c in dump(db)[0]] == ["AAA"]  # company with no prices left is removed too


def test_ingest_requires_current_schema(legacy_db):
    before = sha256(legacy_db)
    with pytest.raises(SchemaError, match="v1"):
        ingest_csv(legacy_db, write_csv(legacy_db.parent / "g.csv", GOOD))
    assert sha256(legacy_db) == before


def test_db_cli_reports_failures_without_writing(tmp_path, capsys):
    from db import main
    path = tmp_path / "cli.db"
    assert main(["--db", str(path), "init", "--csv", str(write_csv(tmp_path / "g.csv", GOOD))]) == 0
    before = sha256(path)
    bad = write_csv(tmp_path / "b.csv", [row("2024-01-02", l=10.4)])
    assert main(["--db", str(path), "ingest", "--csv", str(bad)]) == 1
    assert "database not modified" in capsys.readouterr().err
    assert sha256(path) == before
    assert main(["--db", str(path), "status"]) == 0


# ── The real database ───────────────────────────────────────────────────────

def test_real_database_is_current_and_consistent(csv_rows):
    conn = connect_readonly(DB_PATH)
    try:
        assert current_version(conn) == LATEST_VERSION
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        n = conn.execute("SELECT COUNT(*) FROM prices").fetchone()[0]
        assert n == len(csv_rows)
        bad = conn.execute("SELECT COUNT(*) FROM prices WHERE maximo < max(apertura, cierre) "
                           "OR minimo > min(apertura, cierre) OR maximo < minimo").fetchone()[0]
        assert bad == 0
    finally:
        conn.close()


def test_real_database_matches_csv(csv_rows):
    from validate_data import validate_db, validate_rows
    report = validate_rows(list(csv_rows[0].keys()), csv_rows)
    validate_db(DB_PATH, csv_rows, report)
    assert report.issues == []


# ── Single source of truth ─────────────────────────────────────────────────

APP_PATHS = ["backend/app.py", "backend/repository.py", "backend/routes/api_v1.py",
             "backend/models/contract.py", "scripts/export_static_api.py"]


@pytest.mark.parametrize("rel", APP_PATHS)
def test_application_paths_do_not_read_csv(rel):
    src = (ROOT / rel).read_text(encoding="utf-8")
    for needle in ("read_csv", "CSV_PATH", "open(", "'../", '"../'):
        assert needle not in src, f"{rel} contains {needle!r}"


def _load_app(db: Path, monkeypatch):
    monkeypatch.setenv("CASABOURSE_DB", str(db))
    spec = importlib.util.spec_from_file_location(f"app_{abs(hash(str(db)))}", BACKEND / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.app.test_client()


def _v1_docs(client, tickers):
    docs = {"meta": client.get("/api/v1/meta").get_json(),
            "companies": client.get("/api/v1/companies").get_json(),
            "summary": client.get("/api/v1/summary").get_json()}
    for t in tickers:
        docs[f"prices/{t}"] = client.get(f"/api/v1/prices/{t}").get_json()
        docs[f"metrics/{t}"] = client.get(f"/api/v1/metrics/{t}").get_json()
    return docs


def test_api_v1_and_static_export_serve_the_same_sqlite_data(tmp_path, monkeypatch):
    from export_static_api import build
    db = tmp_path / "s.db"
    migrate(db, backup=False)
    ingest_csv(db, CSV_PATH)

    exported = {k[:-5]: json.loads(v) for k, v in build(db).items()}
    assert _v1_docs(_load_app(db, monkeypatch), TICKERS) == exported

    # Change SQLite only (the CSV is untouched): both readers must see the change.
    conn = database.connect(db)
    conn.execute("UPDATE prices SET cierre = 999.99, maximo = 1000 WHERE ticker = 'IAM' "
                 "AND fecha = (SELECT MAX(fecha) FROM prices WHERE ticker = 'IAM')")
    conn.close()
    exported2 = {k[:-5]: json.loads(v) for k, v in build(db).items()}
    served2 = _v1_docs(_load_app(db, monkeypatch), TICKERS)
    assert served2 == exported2
    assert served2["prices/IAM"]["rows"][-1]["close"] == 999.99
    assert {c["ticker"]: c for c in served2["companies"]}["IAM"]["last_close"] == 999.99
    legacy = {s["ticker"]: s for s in _load_app(db, monkeypatch).get("/api/stocks").get_json()}
    assert legacy["IAM"]["precio_final"] == 999.99


def test_app_refuses_unmigrated_database(legacy_db, monkeypatch):
    with pytest.raises(SchemaError):
        _load_app(legacy_db, monkeypatch)


def test_app_refuses_missing_database_without_creating_it(tmp_path, monkeypatch):
    missing = tmp_path / "missing.db"
    with pytest.raises(SchemaError):
        _load_app(missing, monkeypatch)
    assert not missing.exists()


# ── Paths are independent of the working directory ─────────────────────────

def test_tools_work_from_any_working_directory(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "CASABOURSE_DB"}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    for cmd in ([sys.executable, str(ROOT / "scripts" / "db.py"), "status"],
                [sys.executable, str(ROOT / "scripts" / "export_static_api.py"), "--check"],
                [sys.executable, str(ROOT / "scripts" / "validate_data.py"), "--db", str(DB_PATH)],
                [sys.executable, "-c", f"import sys; sys.path.insert(0, {str(BACKEND)!r}); "
                                       "import app; print(len(app.df))"]):
        proc = subprocess.run(cmd, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)
        assert proc.returncode == 0, (cmd, proc.stdout, proc.stderr)
    assert list(tmp_path.iterdir()) == []  # nothing written into the foreign CWD
