"""Phase 2: synthetic generator OHLC integrity, Open/Close linkage and the exchange calendar."""
from __future__ import annotations

import json
from datetime import date, timedelta

import pytest

from conftest import CSV_PATH, ROOT, TICKERS
from validate_data import load_csv, validate_rows

import fetch_data  # project root is on sys.path (conftest.py)
from market_calendar import default_calendar, load_calendar
from paths import CALENDAR_PATH


# Bourse de Casablanca notice AV-2024-035 (8 April 2024) + fixed public holidays.
WEEKDAY_HOLIDAYS_2024 = [
    "2024-01-01", "2024-01-11", "2024-04-10", "2024-04-11", "2024-04-12", "2024-05-01",
    "2024-06-17", "2024-06-18", "2024-07-30", "2024-08-14", "2024-08-20", "2024-08-21",
    "2024-09-16", "2024-09-17", "2024-11-06", "2024-11-18",
]


def by_ticker(rows):
    out: dict[str, list] = {}
    for r in rows:
        out.setdefault(r["ticker"], []).append(r)
    return out


def assert_ohlc_valid(rows):
    for r in rows:
        o, h, l, c = (float(r[k]) for k in ("apertura", "maximo", "minimo", "cierre"))
        where = (r["ticker"], r["fecha"])
        assert h >= o and h >= c, where
        assert l <= o and l <= c, where
        assert h >= l, where
        assert l > 0 and int(float(r["volumen"])) >= 0, where


def assert_open_is_previous_close(rows):
    for ticker, series in by_ticker(rows).items():
        series = sorted(series, key=lambda r: r["fecha"])
        assert float(series[0]["apertura"]) == fetch_data.EMPRESAS[ticker]["precio_base"]
        for prev, cur in zip(series, series[1:]):
            assert float(cur["apertura"]) == float(prev["cierre"]), (ticker, cur["fecha"])


# ── Generator ───────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def generated():
    return [{k: str(v) for k, v in r.items()} for r in fetch_data.generate(generated_on="2026-01-01")]


def test_generator_ohlc_invariants(generated):
    assert_ohlc_valid(generated)


@pytest.mark.parametrize("seed", [0, 1, 7, 123, 2024])
def test_generator_ohlc_invariants_hold_for_any_seed(seed):
    rows = [{k: str(v) for k, v in r.items()} for r in fetch_data.generate(seed=seed, generated_on="2026-01-01")]
    assert_ohlc_valid(rows)
    assert_open_is_previous_close(rows)


def test_generator_open_equals_previous_trading_day_close(generated):
    assert_open_is_previous_close(generated)


def test_generator_output_passes_validator(generated):
    report = validate_rows(fetch_data.COLUMNS, generated)
    assert report.issues == []


def test_generator_is_deterministic():
    assert fetch_data.generate(seed=42, generated_on="2026-01-01") == \
        fetch_data.generate(seed=42, generated_on="2026-01-01")
    assert fetch_data.generate(seed=42, generated_on="2026-01-01") != \
        fetch_data.generate(seed=43, generated_on="2026-01-01")


def test_generator_uses_only_trading_days(generated):
    cal = default_calendar()
    dates = {date.fromisoformat(r["fecha"]) for r in generated}
    assert all(cal.is_trading_day(d) for d in dates)
    assert dates == set(cal.trading_days(date(2024, 1, 1), date(2024, 12, 31)))
    for ticker, series in by_ticker(generated).items():
        assert len(series) == len(dates), ticker


def test_generator_writes_atomically(tmp_path):
    out = tmp_path / "x.csv"
    assert fetch_data.main(["--out", str(out), "--generated-on", "2026-01-01"]) == 0
    header, rows = load_csv(out)
    assert header == fetch_data.COLUMNS and len(rows) == 7 * 246
    assert not list(tmp_path.glob("*.tmp"))


# ── Committed CSV (the ingestion input) ──────────────────────────────────────

def test_committed_csv_has_no_validation_errors_or_warnings(csv_rows):
    """Was a strict xfail in Phase 0 (audit P0-5: 481 OHLC errors)."""
    report = validate_rows(list(csv_rows[0].keys()), csv_rows)
    assert report.issues == [], report.counts()


def test_committed_csv_ohlc_and_linkage(csv_rows):
    assert_ohlc_valid(csv_rows)
    assert_open_is_previous_close(csv_rows)


def test_committed_csv_is_reproducible_from_generator(csv_rows):
    generated_on = csv_rows[0]["fecha_carga"]
    expected = [{k: str(v) for k, v in r.items()} for r in fetch_data.generate(generated_on=generated_on)]
    assert csv_rows == expected


def test_committed_csv_shape(csv_rows):
    assert sorted({r["ticker"] for r in csv_rows}) == TICKERS
    assert len(csv_rows) == 7 * 246
    assert min(r["fecha"] for r in csv_rows) == "2024-01-02"  # 2024-01-01 is a holiday
    assert max(r["fecha"] for r in csv_rows) == "2024-12-31"


# ── Calendar ────────────────────────────────────────────────────────────────

def test_calendar_2024():
    cal = default_calendar()
    days = cal.trading_days(date(2024, 1, 1), date(2024, 12, 31))
    assert len(days) == 246  # 262 weekdays - 9 fixed - 7 movable holidays on weekdays
    weekdays = {date(2024, 1, 1) + timedelta(days=i) for i in range(366)}
    weekdays = {d for d in weekdays if d.weekday() < 5}
    assert len(weekdays) == 262
    removed = sorted(d.isoformat() for d in weekdays - set(days))
    assert removed == WEEKDAY_HOLIDAYS_2024
    assert all(d.weekday() < 5 for d in days)


def test_calendar_2024_islamic_new_year_was_a_sunday():
    """AV-2024-035: 7 July, movable by one day. 1 Muharram 1446 was Sunday 7 July 2024."""
    cal = default_calendar()
    assert cal.movable_holiday(date(2024, 7, 7)) == "Islamic New Year 1446 (Sunday)"
    assert date(2024, 7, 7).weekday() == 6
    assert cal.is_trading_day(date(2024, 7, 8))  # Monday 8 July 2024 was a session


def test_calendar_2024_eid_al_fitr_three_days():
    cal = default_calendar()
    assert [cal.is_trading_day(date(2024, 4, d)) for d in (9, 10, 11, 12, 15)] == \
        [True, False, False, False, True]


def test_calendar_refuses_uncovered_years():
    with pytest.raises(ValueError, match="does not cover"):
        default_calendar().trading_days(date(2025, 1, 1), date(2025, 1, 31))


def test_calendar_amazigh_new_year_only_since_2024():
    cal = default_calendar()
    assert cal.fixed_holiday(date(2023, 1, 14)) is None
    assert cal.fixed_holiday(date(2024, 1, 14)) == "Amazigh New Year"


def test_calendar_file_is_documented_and_consistent(tmp_path):
    raw = json.loads(CALENDAR_PATH.read_text(encoding="utf-8"))
    y2024 = raw["movable"]["2024"]
    assert y2024["status"] == "verified"
    assert y2024["source"] == {"publisher": "Bourse de Casablanca", "notice": "AV-2024-035",
                               "published_on": "2024-04-08"}
    assert "DATA_PIPELINE" in raw["description"]
    bad = dict(raw, movable={"2024": {"status": "x", "dates": [{"date": "2025-01-01", "name": "x"}]}})
    (tmp_path / "c.json").write_text(json.dumps(bad))
    with pytest.raises(ValueError):
        load_calendar(tmp_path / "c.json")


def test_validator_flags_movable_exchange_holiday():
    row = {"fecha": "2024-04-10", "ticker": "AAA", "nombre_empresa": "Acme", "sector": "Test",
           "apertura": "10", "maximo": "11", "minimo": "9", "cierre": "10.5", "volumen": "100"}
    assert validate_rows(list(row), [row]).counts() == {"exchange_holiday": 1}


def test_calendar_documented():
    doc = (ROOT / "docs" / "DATA_PIPELINE.md").read_text(encoding="utf-8")
    assert "casablanca_exchange_holidays.json" in doc
    assert "AV-2024-035" in doc and "8 April 2024" in doc
