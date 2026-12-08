"""Casablanca Stock Exchange trading calendar (data/calendar/casablanca_exchange_holidays.json).

Trading days are Monday-Friday minus the holidays in the calendar file:
* fixed-date public holidays, valid for every year (``since`` limits the first year);
* movable (lunar) holidays, listed per year. A year with no ``movable`` entry is
  "not covered": only fixed holidays are known for it, and ``is_covered`` says so.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

from paths import CALENDAR_PATH


@dataclass(frozen=True)
class Calendar:
    fixed: dict[tuple[int, int], tuple[str, int | None]]
    movable: dict[date, str]
    covered_years: frozenset[int]

    def fixed_holiday(self, d: date) -> str | None:
        entry = self.fixed.get((d.month, d.day))
        if entry is None:
            return None
        name, since = entry
        return name if since is None or d.year >= since else None

    def movable_holiday(self, d: date) -> str | None:
        return self.movable.get(d)

    def holiday(self, d: date) -> str | None:
        return self.fixed_holiday(d) or self.movable_holiday(d)

    def is_covered(self, year: int) -> bool:
        return year in self.covered_years

    def is_trading_day(self, d: date) -> bool:
        return d.weekday() < 5 and self.holiday(d) is None

    def trading_days(self, start: date, end: date) -> list[date]:
        """Every trading day in [start, end]. Refuses years whose lunar holidays are unknown."""
        missing = [y for y in range(start.year, end.year + 1) if not self.is_covered(y)]
        if missing:
            raise ValueError(f"Holiday calendar does not cover year(s) {missing}; "
                             f"add them to {CALENDAR_PATH.name} first.")
        days, d = [], start
        while d <= end:
            if self.is_trading_day(d):
                days.append(d)
            d += timedelta(days=1)
        return days


def load_calendar(path: Path = CALENDAR_PATH) -> Calendar:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    fixed = {(e["month"], e["day"]): (e["name"], e.get("since")) for e in raw["fixed"]}
    movable: dict[date, str] = {}
    for year, block in raw.get("movable", {}).items():
        for e in block["dates"]:
            d = date.fromisoformat(e["date"])
            if d.year != int(year):
                raise ValueError(f"{e['date']} is listed under year {year}")
            movable[d] = e["name"]
    return Calendar(fixed, movable, frozenset(int(y) for y in raw.get("movable", {})))


@lru_cache(maxsize=1)
def default_calendar() -> Calendar:
    return load_calendar()
