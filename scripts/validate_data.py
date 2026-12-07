#!/usr/bin/env python3
"""Read-only OHLCV data validator for Casablanca Stock Analyzer.

Checks the price CSV (and optionally the SQLite database) for structural,
OHLC-consistency and calendar problems. It NEVER writes to any input:
the CSV is opened read-only and SQLite is opened with ``mode=ro``.

Usage:
    python scripts/validate_data.py                       # default CSV
    python scripts/validate_data.py --db backend/casabourse.db
    python scripts/validate_data.py --json                # machine-readable

Exit codes: 0 = no errors (warnings allowed), 1 = errors found, 2 = cannot read input.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sqlite3
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CSV = ROOT / "data" / "stocks.csv"

REQUIRED_COLUMNS = (
    "fecha", "ticker", "nombre_empresa", "sector",
    "apertura", "maximo", "minimo", "cierre", "volumen",
)
PRICE_COLUMNS = ("apertura", "maximo", "minimo", "cierre")

# Fixed-date Moroccan public holidays (month, day). Islamic holidays move every
# year and are NOT covered here; a full exchange calendar is a Phase 2 item.
FIXED_HOLIDAYS = {
    (1, 1): "New Year's Day",
    (1, 11): "Independence Manifesto Day",
    (1, 14): "Amazigh New Year",  # official since 2024
    (5, 1): "Labour Day",
    (7, 30): "Throne Day",
    (8, 14): "Oued Ed-Dahab Day",
    (8, 20): "Revolution of the King and the People",
    (8, 21): "Youth Day",
    (11, 6): "Green March",
    (11, 18): "Independence Day",
}

EXTREME_MOVE_THRESHOLD = 0.10  # |daily close-to-close return| above this is flagged

ERROR = "error"
WARNING = "warning"


@dataclass
class Issue:
    check: str
    severity: str
    message: str
    ticker: str | None = None
    fecha: str | None = None


@dataclass
class Report:
    source: str
    row_count: int = 0
    tickers: list[str] = field(default_factory=list)
    date_range: tuple[str, str] | None = None
    issues: list[Issue] = field(default_factory=list)

    def add(self, check, severity, message, ticker=None, fecha=None):
        self.issues.append(Issue(check, severity, message, ticker, fecha))

    def counts(self) -> dict[str, int]:
        return dict(Counter(i.check for i in self.issues))

    @property
    def error_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == ERROR)

    @property
    def warning_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == WARNING)

    @property
    def has_errors(self) -> bool:
        return self.error_count > 0


# ── Loading ───────────────────────────────────────────────────────────────

def load_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    """Return (header, rows) from a CSV, opened read-only."""
    with open(path, "r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
        return list(reader.fieldnames or []), rows


def _to_float(value):
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _to_int(value):
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return int(f) if math.isfinite(f) and f == int(f) else None


def _to_date(value):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


# ── Validation ────────────────────────────────────────────────────────────

def validate_rows(header: list[str], rows: list[dict[str, str]], source: str = "<rows>") -> Report:
    """Validate parsed OHLCV rows. Pure function: does not touch the filesystem."""
    report = Report(source=source, row_count=len(rows))

    missing = [c for c in REQUIRED_COLUMNS if c not in header]
    if missing:
        report.add("missing_columns", ERROR, f"Missing required columns: {', '.join(missing)}")
        return report

    by_ticker: dict[str, list[tuple[date, dict]]] = defaultdict(list)
    seen: Counter = Counter()
    meta: dict[str, set] = defaultdict(set)

    for idx, row in enumerate(rows, start=2):  # line 1 is the header
        ticker = (row.get("ticker") or "").strip()
        fecha = (row.get("fecha") or "").strip()
        where = f"line {idx}"

        empty = [c for c in REQUIRED_COLUMNS if not (row.get(c) or "").strip()]
        if empty:
            report.add("empty_field", ERROR, f"{where}: empty {', '.join(empty)}", ticker, fecha)
            continue

        d = _to_date(fecha)
        if d is None:
            report.add("invalid_date", ERROR, f"{where}: unparseable date {fecha!r}", ticker, fecha)
            continue

        prices = {c: _to_float(row[c]) for c in PRICE_COLUMNS}
        bad = [c for c, v in prices.items() if v is None]
        if bad:
            report.add("invalid_number", ERROR, f"{where}: non-numeric {', '.join(bad)}", ticker, fecha)
            continue
        volume = _to_int(row["volumen"])
        if volume is None:
            report.add("invalid_number", ERROR, f"{where}: non-integer volumen {row['volumen']!r}", ticker, fecha)
            continue

        seen[(ticker, fecha)] += 1
        if seen[(ticker, fecha)] == 2:
            report.add("duplicate_row", ERROR, f"Duplicate (ticker, fecha) = ({ticker}, {fecha})", ticker, fecha)

        o, h, l, c = prices["apertura"], prices["maximo"], prices["minimo"], prices["cierre"]
        if min(o, h, l, c) <= 0:
            report.add("non_positive_price", ERROR, f"{where}: price <= 0", ticker, fecha)
        if volume < 0:
            report.add("negative_volume", ERROR, f"{where}: volumen < 0", ticker, fecha)
        if h < l:
            report.add("high_below_low", ERROR, f"{where}: maximo {h} < minimo {l}", ticker, fecha)
        if h < max(o, c):
            report.add("high_below_open_close", ERROR,
                       f"{where}: maximo {h} < max(apertura {o}, cierre {c})", ticker, fecha)
        if l > min(o, c):
            report.add("low_above_open_close", ERROR,
                       f"{where}: minimo {l} > min(apertura {o}, cierre {c})", ticker, fecha)

        if d.weekday() >= 5:
            report.add("weekend_date", WARNING, f"{where}: {fecha} is a weekend", ticker, fecha)
        holiday = FIXED_HOLIDAYS.get((d.month, d.day))
        if holiday:
            report.add("fixed_public_holiday", WARNING,
                       f"{where}: {fecha} is a Moroccan public holiday ({holiday})", ticker, fecha)

        meta[ticker].add((row["nombre_empresa"], row["sector"]))
        by_ticker[ticker].append((d, {"cierre": c}))

    for ticker, m in meta.items():
        if len(m) > 1:
            report.add("inconsistent_company_metadata", ERROR,
                       f"{ticker}: {len(m)} different (nombre_empresa, sector) pairs", ticker)

    date_sets = {}
    for ticker, series in by_ticker.items():
        dates = [d for d, _ in series]
        if dates != sorted(dates):
            report.add("unsorted_dates", WARNING, f"{ticker}: rows are not in date order", ticker)
        date_sets[ticker] = set(dates)
        ordered = sorted(series, key=lambda x: x[0])
        for (d0, r0), (d1, r1) in zip(ordered, ordered[1:]):
            move = r1["cierre"] / r0["cierre"] - 1
            if abs(move) > EXTREME_MOVE_THRESHOLD:
                report.add("extreme_daily_move", WARNING,
                           f"{ticker}: {move:+.1%} close-to-close on {d1.isoformat()}",
                           ticker, d1.isoformat())

    if date_sets:
        union = set().union(*date_sets.values())
        for ticker, ds in date_sets.items():
            if ds != union:
                report.add("misaligned_dates", WARNING,
                           f"{ticker}: missing {len(union - ds)} dates present for other tickers", ticker)
        all_dates = sorted(union)
        report.date_range = (all_dates[0].isoformat(), all_dates[-1].isoformat())
    report.tickers = sorted(by_ticker)
    return report


def validate_db(db_path: Path, csv_rows: list[dict[str, str]] | None, report: Report) -> None:
    """Read-only checks on the SQLite DB, appended to ``report``."""
    uri = f"file:{db_path.resolve()}?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    try:
        cur = con.cursor()
        tables = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for t in ("companies", "prices"):
            if t not in tables:
                report.add("db_missing_table", ERROR, f"DB has no table {t!r}")
        if "prices" not in tables:
            return

        dups = cur.execute(
            "SELECT ticker, fecha, COUNT(*) FROM prices GROUP BY ticker, fecha HAVING COUNT(*) > 1"
        ).fetchall()
        for ticker, fecha, n in dups:
            report.add("db_duplicate_row", ERROR, f"DB: ({ticker}, {fecha}) appears {n} times", ticker, fecha)

        if csv_rows is not None:
            db_rows = {
                (t, f): (o, c, h, l, v)
                for t, f, o, c, h, l, v in cur.execute(
                    "SELECT ticker, fecha, apertura, cierre, maximo, minimo, volumen FROM prices")
            }
            csv_keys = set()
            for r in csv_rows:
                key = (r["ticker"], r["fecha"])
                csv_keys.add(key)
                if key not in db_rows:
                    report.add("db_missing_row", ERROR, f"DB lacks CSV row {key}", *key)
                    continue
                expected = (_to_float(r["apertura"]), _to_float(r["cierre"]),
                            _to_float(r["maximo"]), _to_float(r["minimo"]), _to_int(r["volumen"]))
                if tuple(db_rows[key]) != expected:
                    report.add("db_value_mismatch", ERROR, f"DB values differ from CSV for {key}", *key)
            for key in db_rows.keys() - csv_keys:
                report.add("db_extra_row", WARNING, f"DB has row not in CSV: {key}", *key)
    finally:
        con.close()


# ── CLI ──────────────────────────────────────────────────────────────────

def format_report(report: Report, max_examples: int = 3) -> str:
    lines = [
        f"Source      : {report.source}",
        f"Rows        : {report.row_count}",
        f"Tickers     : {', '.join(report.tickers) or '-'}",
        f"Date range  : {' → '.join(report.date_range) if report.date_range else '-'}",
        f"Errors      : {report.error_count}",
        f"Warnings    : {report.warning_count}",
    ]
    grouped: dict[str, list[Issue]] = defaultdict(list)
    for issue in report.issues:
        grouped[issue.check].append(issue)
    for check, items in sorted(grouped.items(), key=lambda kv: (kv[1][0].severity != ERROR, kv[0])):
        lines.append(f"\n[{items[0].severity.upper()}] {check}: {len(items)}")
        for issue in items[:max_examples]:
            lines.append(f"    - {issue.message}")
        if len(items) > max_examples:
            lines.append(f"    … {len(items) - max_examples} more")
    lines.append("\nRESULT: " + ("FAIL" if report.has_errors else "PASS"))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only OHLCV data validator.")
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV, help="CSV to validate")
    parser.add_argument("--db", type=Path, help="Optional SQLite DB to cross-check (opened read-only)")
    parser.add_argument("--json", action="store_true", help="Print JSON instead of text")
    args = parser.parse_args(argv)

    try:
        header, rows = load_csv(args.csv)
    except OSError as exc:
        print(f"Cannot read CSV: {exc}", file=sys.stderr)
        return 2
    report = validate_rows(header, rows, source=str(args.csv))

    if args.db:
        if not args.db.exists():
            print(f"DB not found: {args.db}", file=sys.stderr)
            return 2
        validate_db(args.db, rows, report)

    if args.json:
        print(json.dumps({
            "source": report.source,
            "row_count": report.row_count,
            "tickers": report.tickers,
            "date_range": report.date_range,
            "error_count": report.error_count,
            "warning_count": report.warning_count,
            "counts": report.counts(),
            "issues": [asdict(i) for i in report.issues],
        }, ensure_ascii=False, indent=2))
    else:
        print(format_report(report))
    return 1 if report.has_errors else 0


if __name__ == "__main__":
    sys.exit(main())
