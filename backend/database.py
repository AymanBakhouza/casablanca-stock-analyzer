"""SQLite access, schema versioning and migrations.

Versioning
----------
* ``schema_migrations(version, name, applied_at)`` records every applied migration;
  ``PRAGMA user_version`` mirrors the latest version for quick inspection.
* A database created by the pre-Phase-2 ``app.py`` has the v1 tables but no
  ``schema_migrations``; it is detected as version 1 ("legacy, unversioned").
* Each migration runs inside ONE transaction (``BEGIN IMMEDIATE`` ... ``COMMIT``): it is
  applied completely or not at all. A file database is backed up before migrating.

Migrations
----------
1  legacy_baseline        the original tables, exactly as app.py created them
2  integrity_constraints  rebuilds companies/prices with NOT NULL + CHECK constraints,
                          UNIQUE(ticker, fecha), FK prices.ticker -> companies.ticker,
                          an index on prices(fecha), a fecha_carga column and the
                          ingestion_runs audit table. Every existing row is copied
                          with its id; the migration aborts if any row would be lost
                          or changed (e.g. duplicate (ticker, fecha) rows).
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from paths import BACKUP_DIR


class SchemaError(RuntimeError):
    """The database is missing or not at the schema version the code expects."""


class MigrationError(RuntimeError):
    """A migration could not be applied; the database was left unchanged."""


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


# ── Connections ─────────────────────────────────────────────────────────────

def connect(path: Path | str) -> sqlite3.Connection:
    """Read-write connection in autocommit mode: transactions are always explicit."""
    conn = sqlite3.connect(str(path), isolation_level=None)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def connect_readonly(path: Path | str) -> sqlite3.Connection:
    """Read-only connection; fails if the file does not exist (never creates it)."""
    p = Path(path).resolve()
    if not p.is_file():
        raise SchemaError(f"Database not found: {p.name}. Create it with: python scripts/db.py init")
    return sqlite3.connect(p.as_uri() + "?mode=ro", uri=True)


# ── Migrations ──────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    apply: Callable[[sqlite3.Connection], None]
    rebuilds_tables: bool = False  # needs foreign_keys OFF (set outside the transaction)


def _m1_legacy_baseline(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS companies (
            id     INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker TEXT UNIQUE,
            nombre TEXT,
            sector TEXT
        )""")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS prices (
            id       INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker   TEXT,
            fecha    TEXT,
            apertura REAL,
            cierre   REAL,
            maximo   REAL,
            minimo   REAL,
            volumen  INTEGER
        )""")


_PRICE_COLS = "id, ticker, fecha, apertura, cierre, maximo, minimo, volumen"


def _m2_preflight(conn: sqlite3.Connection) -> None:
    """Refuse to migrate data the new constraints would reject; nothing is dropped silently."""
    problems = []
    dup = conn.execute("SELECT COUNT(*) FROM (SELECT 1 FROM prices GROUP BY ticker, fecha "
                       "HAVING COUNT(*) > 1)").fetchone()[0]
    if dup:
        problems.append(f"{dup} duplicated (ticker, fecha) keys in prices")
    orphans = conn.execute("SELECT COUNT(*) FROM prices WHERE ticker NOT IN "
                           "(SELECT ticker FROM companies WHERE ticker IS NOT NULL)").fetchone()[0]
    if orphans:
        problems.append(f"{orphans} prices rows whose ticker is not in companies")
    nulls = conn.execute("SELECT COUNT(*) FROM prices WHERE ticker IS NULL OR fecha IS NULL OR "
                         "apertura IS NULL OR cierre IS NULL OR maximo IS NULL OR minimo IS NULL "
                         "OR volumen IS NULL").fetchone()[0]
    if nulls:
        problems.append(f"{nulls} prices rows with NULL values")
    company_nulls = conn.execute("SELECT COUNT(*) FROM companies WHERE ticker IS NULL OR "
                                 "nombre IS NULL OR sector IS NULL").fetchone()[0]
    if company_nulls:
        problems.append(f"{company_nulls} companies rows with NULL values")
    if problems:
        raise MigrationError("Migration 2 aborted, existing data needs a decision first: "
                             + "; ".join(problems))


def _m2_integrity_constraints(conn: sqlite3.Connection) -> None:
    _m2_preflight(conn)
    companies_before = conn.execute("SELECT id, ticker, nombre, sector FROM companies ORDER BY id").fetchall()
    prices_before = conn.execute(f"SELECT {_PRICE_COLS} FROM prices ORDER BY id").fetchall()

    conn.execute("""
        CREATE TABLE companies_v2 (
            id     INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker TEXT NOT NULL UNIQUE
                   CHECK (length(ticker) BETWEEN 1 AND 10 AND ticker NOT GLOB '*[^A-Z0-9]*'),
            nombre TEXT NOT NULL CHECK (length(nombre) > 0),
            sector TEXT NOT NULL CHECK (length(sector) > 0)
        )""")
    conn.execute("INSERT INTO companies_v2 (id, ticker, nombre, sector) "
                 "SELECT id, ticker, nombre, sector FROM companies ORDER BY id")
    conn.execute("DROP TABLE companies")
    conn.execute("ALTER TABLE companies_v2 RENAME TO companies")

    conn.execute("""
        CREATE TABLE prices_v2 (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker      TEXT NOT NULL
                        REFERENCES companies (ticker) ON UPDATE CASCADE ON DELETE RESTRICT,
            fecha       TEXT NOT NULL CHECK (date(fecha) IS fecha),
            apertura    REAL NOT NULL CHECK (apertura > 0),
            cierre      REAL NOT NULL CHECK (cierre > 0),
            maximo      REAL NOT NULL CHECK (maximo > 0),
            minimo      REAL NOT NULL CHECK (minimo > 0),
            volumen     INTEGER NOT NULL CHECK (volumen >= 0),
            fecha_carga TEXT CHECK (fecha_carga IS NULL OR date(fecha_carga) IS fecha_carga),
            CHECK (maximo >= minimo),
            UNIQUE (ticker, fecha)
        )""")
    conn.execute(f"INSERT INTO prices_v2 ({_PRICE_COLS}) SELECT {_PRICE_COLS} FROM prices ORDER BY id")
    conn.execute("DROP TABLE prices")
    conn.execute("ALTER TABLE prices_v2 RENAME TO prices")
    conn.execute("CREATE INDEX idx_prices_fecha ON prices (fecha)")

    conn.execute("""
        CREATE TABLE ingestion_runs (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            started_at     TEXT NOT NULL,
            finished_at    TEXT NOT NULL,
            source_file    TEXT NOT NULL,
            source_sha256  TEXT NOT NULL,
            rows_in_source INTEGER NOT NULL,
            inserted       INTEGER NOT NULL,
            updated        INTEGER NOT NULL,
            unchanged      INTEGER NOT NULL,
            pruned         INTEGER NOT NULL
        )""")

    # Post-conditions: every row survived unchanged and every reference resolves.
    if conn.execute("SELECT id, ticker, nombre, sector FROM companies ORDER BY id").fetchall() != companies_before:
        raise MigrationError("Migration 2 aborted: companies rows changed during the copy")
    if conn.execute(f"SELECT {_PRICE_COLS} FROM prices ORDER BY id").fetchall() != prices_before:
        raise MigrationError("Migration 2 aborted: prices rows changed during the copy")
    if conn.execute("PRAGMA foreign_key_check").fetchall():
        raise MigrationError("Migration 2 aborted: foreign key violations after the copy")


MIGRATIONS: tuple[Migration, ...] = (
    Migration(1, "legacy_baseline", _m1_legacy_baseline),
    Migration(2, "integrity_constraints", _m2_integrity_constraints, rebuilds_tables=True),
)
LATEST_VERSION = MIGRATIONS[-1].version


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                        (name,)).fetchone() is not None


def current_version(conn: sqlite3.Connection) -> int:
    if _table_exists(conn, "schema_migrations"):
        return conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()[0]
    if _table_exists(conn, "prices") or _table_exists(conn, "companies"):
        return 1  # created by the pre-Phase-2 app.py, never versioned
    return 0


def pending(conn: sqlite3.Connection) -> list[Migration]:
    v = current_version(conn)
    return [m for m in MIGRATIONS if m.version > v]


def require_current_schema(conn: sqlite3.Connection) -> None:
    v = current_version(conn)
    if v != LATEST_VERSION:
        raise SchemaError(f"Database schema is v{v}, the application needs v{LATEST_VERSION}. "
                          "Run: python scripts/db.py migrate")


def backup_database(path: Path, backup_dir: Path = BACKUP_DIR, label: str = "backup") -> Path:
    """Consistent copy via the SQLite backup API (safe even if the DB is open elsewhere)."""
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = backup_dir / f"{Path(path).stem}.{label}.{stamp}.db"
    src = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    dst = sqlite3.connect(str(target))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return target


def _apply_one(conn: sqlite3.Connection, m: Migration, adopt_legacy: bool) -> None:
    if m.rebuilds_tables:
        conn.execute("PRAGMA foreign_keys = OFF")  # no-op inside a transaction, so set it first
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            if not _table_exists(conn, "schema_migrations"):
                conn.execute("""
                    CREATE TABLE schema_migrations (
                        version    INTEGER PRIMARY KEY,
                        name       TEXT NOT NULL,
                        applied_at TEXT NOT NULL
                    )""")
                if adopt_legacy:
                    conn.execute("INSERT INTO schema_migrations VALUES (1, ?, ?)",
                                 ("legacy_baseline (adopted existing database)", utc_now()))
            m.apply(conn)
            conn.execute("INSERT INTO schema_migrations VALUES (?, ?, ?)", (m.version, m.name, utc_now()))
            conn.execute(f"PRAGMA user_version = {int(m.version)}")
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def migrate(path: Path | str, *, backup: bool = True, backup_dir: Path = BACKUP_DIR,
            target: int = LATEST_VERSION) -> dict:
    """Apply pending migrations up to ``target``. Returns a summary dict."""
    path = Path(path)
    existed = path.is_file() and path.stat().st_size > 0
    conn = connect(path)
    try:
        start = current_version(conn)
        todo = [m for m in pending(conn) if m.version <= target]
        backup_file = None
        if todo and existed and backup:
            backup_file = backup_database(path, backup_dir, label=f"pre-migration-v{start}")
        adopt_legacy = start == 1 and not _table_exists(conn, "schema_migrations")
        for m in todo:
            _apply_one(conn, m, adopt_legacy=adopt_legacy and m is todo[0])
        return {"from_version": start, "to_version": current_version(conn),
                "applied": [m.version for m in todo], "backup": backup_file}
    finally:
        conn.close()
