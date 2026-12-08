#!/usr/bin/env python3
"""Database management: schema status, migrations and CSV ingestion.

    python scripts/db.py status              # schema version, pending migrations, row counts
    python scripts/db.py migrate             # apply pending migrations (backs up the DB first)
    python scripts/db.py ingest              # validate data/stocks.csv, then UPSERT it (one transaction)
    python scripts/db.py ingest --prune      # ...and DELETE DB rows that are not in the CSV
    python scripts/db.py init                # migrate + ingest (creates the DB if missing)

--db defaults to $CASABOURSE_DB or backend/casabourse.db. See docs/DATA_PIPELINE.md.
Exit codes: 0 ok, 1 validation/migration/ingestion failure (nothing written).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from database import (LATEST_VERSION, MigrationError, SchemaError, connect_readonly,  # noqa: E402
                      current_version, migrate)
from ingest import IngestionError, ingest_csv  # noqa: E402
from paths import CSV_PATH, db_path  # noqa: E402


def _rel(p: Path) -> str:
    try:
        return str(Path(p).resolve().relative_to(ROOT))
    except ValueError:
        return str(p)


def cmd_status(db: Path) -> int:
    if not db.is_file():
        print(f"{_rel(db)}: does not exist (run: python scripts/db.py init)")
        return 0
    conn = connect_readonly(db)
    try:
        v = current_version(conn)
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' "
                                             "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        print(f"Database : {_rel(db)}")
        print(f"Schema   : v{v} (latest v{LATEST_VERSION}){'' if v == LATEST_VERSION else '  -> run migrate'}")
        for t in tables:
            print(f"  {t:<18} {conn.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]} rows")
    finally:
        conn.close()
    return 0


def cmd_migrate(db: Path, backup: bool) -> int:
    summary = migrate(db, backup=backup)
    if not summary["applied"]:
        print(f"Schema already at v{summary['to_version']}; nothing to do.")
    else:
        print(f"Migrated v{summary['from_version']} -> v{summary['to_version']} "
              f"(applied {summary['applied']})")
    if summary["backup"]:
        print(f"Backup   : {_rel(summary['backup'])}")
    return 0


def cmd_ingest(db: Path, csv_path: Path, prune: bool) -> int:
    r = ingest_csv(db, csv_path, prune=prune)
    print(f"Ingested {_rel(csv_path)} -> {_rel(db)} in one transaction")
    print(f"  rows in source {r.rows_in_source}: inserted {r.inserted}, updated {r.updated}, "
          f"unchanged {r.unchanged}, pruned {r.pruned}")
    if r.warnings:
        print(f"  validation warnings: {r.warnings}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", type=Path, default=None)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    m = sub.add_parser("migrate")
    m.add_argument("--no-backup", action="store_true")
    for name in ("ingest", "init"):
        p = sub.add_parser(name)
        p.add_argument("--csv", type=Path, default=CSV_PATH)
        p.add_argument("--prune", action="store_true",
                       help="DESTRUCTIVE: delete DB price rows that are not in the CSV")
        if name == "init":
            p.add_argument("--no-backup", action="store_true")
    args = parser.parse_args(argv)
    db = (args.db or db_path()).resolve()

    try:
        if args.command == "status":
            return cmd_status(db)
        if args.command == "migrate":
            return cmd_migrate(db, backup=not args.no_backup)
        if args.command == "ingest":
            return cmd_ingest(db, args.csv, args.prune)
        if args.command == "init":
            cmd_migrate(db, backup=not args.no_backup)
            return cmd_ingest(db, args.csv, args.prune)
    except (IngestionError, MigrationError, SchemaError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
