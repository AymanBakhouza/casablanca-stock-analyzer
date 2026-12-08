"""Tests for scripts/validate_data.py (unit) and the recorded data-quality baseline."""
from __future__ import annotations

import sqlite3

import pytest

from conftest import CSV_PATH, DB_PATH, ROOT, TICKERS, sha256
from validate_data import REQUIRED_COLUMNS, main, validate_db, validate_rows

HEADER = list(REQUIRED_COLUMNS)


def row(fecha="2024-01-02", ticker="AAA", o=10.0, h=11.0, l=9.0, c=10.5, v=100, **kw):
    r = {"fecha": fecha, "ticker": ticker, "nombre_empresa": "Acme", "sector": "Test",
         "apertura": str(o), "maximo": str(h), "minimo": str(l), "cierre": str(c), "volumen": str(v)}
    r.update(kw)
    return r


def checks(rows, header=HEADER):
    return validate_rows(header, rows).counts()


# ── Unit tests: each check fires on bad data and stays silent on good data ──

def test_clean_rows_pass():
    report = validate_rows(HEADER, [row("2024-01-02"), row("2024-01-03", c=10.2)])
    assert report.issues == []
    assert not report.has_errors
    assert report.date_range == ("2024-01-02", "2024-01-03")


def test_missing_columns():
    assert checks([row()], header=HEADER[:-1]) == {"missing_columns": 1}


@pytest.mark.parametrize("bad, expected", [
    ({"h": 9.5}, "high_below_open_close"),          # high below close (10.5)
    ({"l": 10.2}, "low_above_open_close"),          # low above open (10.0)
    ({"h": 8.0, "l": 9.0, "o": 8.5, "c": 8.5}, "high_below_low"),
    ({"o": 0.0, "l": 0.0}, "non_positive_price"),
    ({"v": -5}, "negative_volume"),
])
def test_ohlcv_errors(bad, expected):
    counts = checks([row(**bad)])
    assert counts.get(expected) == 1, counts


def test_invalid_values():
    assert checks([row(c="abc")]) == {"invalid_number": 1}
    assert checks([row(v="12.5")]) == {"invalid_number": 1}
    assert checks([row(fecha="2024-13-01")]) == {"invalid_date": 1}
    assert checks([row(sector="")]) == {"empty_field": 1}
    assert checks([row(c="nan")]) == {"invalid_number": 1}


def test_duplicates_and_metadata():
    assert checks([row(), row()]) == {"duplicate_row": 1}
    counts = checks([row("2024-01-02"), row("2024-01-03", sector="Other")])
    assert counts == {"inconsistent_company_metadata": 1}


def test_calendar_warnings():
    counts = checks([row("2024-01-06"), row("2024-05-01")])  # Saturday, Labour Day
    assert counts == {"weekend_date": 1, "fixed_public_holiday": 1}
    report = validate_rows(HEADER, [row("2024-01-06")])
    assert not report.has_errors  # calendar findings are warnings only


def test_series_warnings():
    counts = checks([row("2024-01-03"), row("2024-01-02")])
    assert counts == {"unsorted_dates": 1}
    counts = checks([row("2024-01-02", c=10.0), row("2024-01-03", c=12.0, h=12.5)])
    assert counts == {"extreme_daily_move": 1}
    counts = checks([row("2024-01-02"), row("2024-01-03"), row("2024-01-02", ticker="BBB")])
    assert counts == {"misaligned_dates": 1}


def test_validate_db_is_read_only_and_detects_mismatch(tmp_path):
    db = tmp_path / "t.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE companies (ticker TEXT)")
    con.execute("CREATE TABLE prices (ticker, fecha, apertura, cierre, maximo, minimo, volumen)")
    con.executemany("INSERT INTO prices VALUES (?,?,?,?,?,?,?)", [
        ("AAA", "2024-01-02", 10.0, 10.5, 11.0, 9.0, 100),
        ("AAA", "2024-01-02", 10.0, 10.5, 11.0, 9.0, 100),   # duplicate
        ("AAA", "2024-01-03", 10.0, 99.9, 11.0, 9.0, 100),   # value mismatch
    ])
    con.commit()
    con.close()
    before = sha256(db)
    rows = [row("2024-01-02"), row("2024-01-03"), row("2024-01-04")]
    report = validate_rows(HEADER, rows)
    validate_db(db, rows, report)
    assert report.counts() == {"db_duplicate_row": 1, "db_value_mismatch": 1, "db_missing_row": 1}
    assert sha256(db) == before


# ── Baseline: current data quality ────────────────────────────────────────
# Phase 0 recorded 1834 rows with 481 OHLC errors and 63 holiday rows (audit P0-5, P1-9).
# Phase 2 regenerated the CSV with the fixed generator and the exchange calendar.

def test_baseline_csv_shape(csv_rows):
    report = validate_rows(list(csv_rows[0].keys()), csv_rows)
    assert report.row_count == 1722  # 7 tickers × 246 trading days
    assert report.tickers == TICKERS
    assert report.date_range == ("2024-01-02", "2024-12-31")


def test_baseline_csv_known_issues(csv_rows):
    report = validate_rows(list(csv_rows[0].keys()), csv_rows)
    assert report.counts() == {}  # Phase 2: no OHLC errors, no rows on exchange holidays


def test_baseline_db_matches_csv(csv_rows):
    report = validate_rows(list(csv_rows[0].keys()), csv_rows)
    n_before = len(report.issues)
    validate_db(DB_PATH, csv_rows, report)
    assert len(report.issues) == n_before  # no duplicates, no missing/extra/mismatched rows


def test_cli_exit_codes(capsys, tmp_path):
    assert main(["--csv", str(CSV_PATH), "--db", str(DB_PATH)]) == 0  # Phase 2: data is clean
    assert "RESULT: PASS" in capsys.readouterr().out
    bad = tmp_path / "bad.csv"
    bad.write_text(",".join(HEADER) + "\n2024-01-02,AAA,Acme,Test,10,9,9,10.5,100\n")
    assert main(["--csv", str(bad)]) == 1
    assert main(["--csv", str(tmp_path / "missing.csv")]) == 2
    clean = tmp_path / "clean.csv"
    clean.write_text(",".join(HEADER) + "\n2024-01-02,AAA,Acme,Test,10,11,9,10.5,100\n")
    assert main(["--csv", str(clean), "--json"]) == 0


def test_protected_file_hashes_match_baseline():
    """Guards against accidental regeneration. Update only in an approved data phase.

    Phase 2: the CSV is reproducible (seed 42, --generated-on 2026-12-08). The DB file holds
    migration/ingestion timestamps, so its bytes are not pinned; its content is checked
    against the CSV in test_baseline_db_matches_csv and tests/test_phase2_database.py.
    """
    assert sha256(CSV_PATH) == "037495d2658dd3b6740e571b63c1eb6c6a849b3cce4b7a1813c33860875350f9"
    assert DB_PATH.exists()
    assert (ROOT / "fetch_data.py").exists()
