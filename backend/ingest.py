"""CSV -> SQLite ingestion: validate first, then UPSERT everything in one transaction.

Guarantees
----------
* The CSV is validated with scripts/validate_data.py before the database is opened for
  writing. Any validation ERROR aborts the run and the database is not touched.
* All writes (companies, prices, optional prune, the ingestion_runs audit row) happen in a
  single ``BEGIN IMMEDIATE`` transaction. Any exception rolls everything back, so a failed
  run never leaves partial data.
* Prices are keyed on UNIQUE(ticker, fecha) and written with
  ``INSERT ... ON CONFLICT(ticker, fecha) DO UPDATE``: re-ingesting the same file is a
  no-op and never creates duplicates.
* Rows that exist in the database but not in the CSV are kept, unless ``prune=True``
  is passed explicitly (destructive; the number of deleted rows is reported).
"""
from __future__ import annotations

import hashlib
import sys
from dataclasses import dataclass, field
from pathlib import Path

from database import connect, require_current_schema, utc_now
from paths import CSV_PATH, ROOT

sys.path.insert(0, str(ROOT / "scripts"))
from validate_data import Report, load_csv, validate_rows  # noqa: E402


class IngestionError(RuntimeError):
    def __init__(self, message: str, report: Report | None = None):
        super().__init__(message)
        self.report = report


@dataclass
class IngestResult:
    rows_in_source: int
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    pruned: int = 0
    companies_upserted: int = 0
    warnings: dict[str, int] = field(default_factory=dict)


def _display_path(path: Path) -> str:
    """Path stored in the audit table: relative to the project, never an absolute home path."""
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return path.name


def parse_source(csv_path: Path) -> tuple[list[tuple], dict[str, tuple[str, str]], Report]:
    """Validate the CSV and convert it to DB records. Raises IngestionError on any error."""
    try:
        header, rows = load_csv(csv_path)
    except (OSError, UnicodeDecodeError) as exc:
        raise IngestionError(f"Cannot read {csv_path.name}: {exc}") from exc
    report = validate_rows(header, rows, source=csv_path.name)
    if report.has_errors:
        counts = {k: v for k, v in report.counts().items()
                  if any(i.check == k and i.severity == "error" for i in report.issues)}
        raise IngestionError(f"{csv_path.name} failed validation ({report.error_count} errors: "
                             f"{counts}); database not modified.", report)

    records, companies = [], {}
    for r in rows:
        ticker = r["ticker"].strip()
        companies[ticker] = (r["nombre_empresa"].strip(), r["sector"].strip())
        records.append((
            ticker, r["fecha"].strip(),
            float(r["apertura"]), float(r["cierre"]), float(r["maximo"]), float(r["minimo"]),
            int(float(r["volumen"])),
            (r.get("fecha_carga") or "").strip() or None,
        ))
    return records, companies, report


_UPSERT_COMPANY = """
    INSERT INTO companies (ticker, nombre, sector) VALUES (?, ?, ?)
    ON CONFLICT (ticker) DO UPDATE SET nombre = excluded.nombre, sector = excluded.sector
"""
_UPSERT_PRICE = """
    INSERT INTO prices (ticker, fecha, apertura, cierre, maximo, minimo, volumen, fecha_carga)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT (ticker, fecha) DO UPDATE SET
        apertura = excluded.apertura, cierre = excluded.cierre,
        maximo = excluded.maximo, minimo = excluded.minimo,
        volumen = excluded.volumen, fecha_carga = excluded.fecha_carga
"""


def _record_run(conn, result: IngestResult, started: str, csv_path: Path, digest: str) -> None:
    conn.execute(
        "INSERT INTO ingestion_runs (started_at, finished_at, source_file, source_sha256, "
        "rows_in_source, inserted, updated, unchanged, pruned) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (started, utc_now(), _display_path(csv_path), digest, result.rows_in_source,
         result.inserted, result.updated, result.unchanged, result.pruned))


def ingest_csv(db_path: Path | str, csv_path: Path | str = CSV_PATH, *, prune: bool = False) -> IngestResult:
    csv_path = Path(csv_path)
    started = utc_now()
    records, companies, report = parse_source(csv_path)
    digest = hashlib.sha256(csv_path.read_bytes()).hexdigest()

    result = IngestResult(rows_in_source=len(records),
                          warnings={k: v for k, v in report.counts().items()})
    conn = connect(db_path)
    try:
        require_current_schema(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            existing = {(t, f): rest for t, f, *rest in conn.execute(
                "SELECT ticker, fecha, apertura, cierre, maximo, minimo, volumen, fecha_carga FROM prices")}
            changed = []
            for rec in records:
                old = existing.get(rec[:2])
                if old is None:
                    result.inserted += 1
                    changed.append(rec)
                elif tuple(old) != rec[2:]:
                    result.updated += 1
                    changed.append(rec)
                else:
                    result.unchanged += 1

            conn.executemany(_UPSERT_COMPANY, [(t, n, s) for t, (n, s) in sorted(companies.items())])
            result.companies_upserted = len(companies)
            conn.executemany(_UPSERT_PRICE, changed)

            if prune:
                source_keys = {rec[:2] for rec in records}
                stale = [k for k in existing if k not in source_keys]
                conn.executemany("DELETE FROM prices WHERE ticker = ? AND fecha = ?", stale)
                result.pruned = len(stale)
                placeholders = ",".join("?" * len(companies))
                conn.execute(f"DELETE FROM companies WHERE ticker NOT IN ({placeholders}) "
                             "AND ticker NOT IN (SELECT DISTINCT ticker FROM prices)", list(companies))

            stored = conn.execute("SELECT COUNT(*) FROM prices").fetchone()[0]
            expected_min = len(records)
            if stored < expected_min or (prune and stored != expected_min):
                raise IngestionError(f"Post-check failed: {stored} rows stored, {expected_min} in source")

            _record_run(conn, result, started, csv_path, digest)
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
    finally:
        conn.close()
    return result
