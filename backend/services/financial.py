"""Financial calculations (Phase 3). Pure functions: no Flask, no database, no pandas.

Every figure served by the API (legacy and v1) and written by the static export comes
from here. Definitions, assumptions and limitations: docs/METHODOLOGY.md.

Conventions
-----------
* Input is a daily close series in date order. ``None`` or NaN marks a missing close.
* A zero, negative or infinite close is invalid input and raises ``FinancialInputError``.
* Returns are decimals here (0.05 = 5 %); the API layer converts to percent.
* A daily return exists only between two consecutive valid closes: no return is ever
  computed across a missing day, and nothing uses data after the day it describes.
* Functions that cannot produce a meaningful value return ``None`` together with a
  machine-readable reason (see ``Unavailable``).
"""
from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from typing import Optional, Sequence

TRADING_DAYS_PER_YEAR = 252
MIN_RETURNS_FOR_VOLATILITY = 20
MIN_RETURNS_FOR_ANNUALIZED_RETURN = TRADING_DAYS_PER_YEAR  # no annualizing under one year
SMA_WINDOWS = (20, 50, 200)
TREND_SHORT_WINDOW = 50
TREND_LONG_WINDOW = 200

Number = Optional[float]


class FinancialInputError(ValueError):
    """Prices that no calculation can accept (zero, negative or infinite)."""


class Unavailable:
    """Reason codes returned alongside a ``None`` value."""
    INSUFFICIENT_OBSERVATIONS = "insufficient_observations"
    PERIOD_UNDER_ONE_YEAR = "period_under_one_year"
    INSUFFICIENT_DATA = "insufficient_data"
    DATA_GAPS = "data_gaps"                        # missing sessions inside the period
    CALENDAR_NOT_COVERED = "calendar_not_covered"  # completeness cannot be verified


# ── Input handling ──────────────────────────────────────────────────────────

def clean(closes: Sequence[Number]) -> list[Number]:
    """Validate a close series. Missing values (None/NaN) become None; bad prices raise."""
    out: list[Number] = []
    for i, p in enumerate(closes):
        if p is None or (isinstance(p, float) and math.isnan(p)):
            out.append(None)
            continue
        p = float(p)
        if math.isinf(p) or p <= 0:
            raise FinancialInputError(f"Invalid close at position {i}: {p!r} (prices must be > 0)")
        out.append(p)
    return out


def _valid(values: Sequence[Number]) -> list[float]:
    return [v for v in values if v is not None]


def _first_last(closes: Sequence[Number]) -> Optional[tuple[int, int]]:
    idx = [i for i, p in enumerate(closes) if p is not None]
    return (idx[0], idx[-1]) if len(idx) >= 2 else None


# ── Returns ─────────────────────────────────────────────────────────────────

def simple_returns(closes: Sequence[Number]) -> list[Number]:
    """r_t = P_t / P_{t-1} - 1, aligned with ``closes`` (index 0 and gaps are None)."""
    c = clean(closes)
    return [None] + [c[t] / c[t - 1] - 1 if c[t] is not None and c[t - 1] is not None else None
                     for t in range(1, len(c))]


def log_returns(closes: Sequence[Number]) -> list[Number]:
    """l_t = ln(P_t / P_{t-1}), aligned with ``closes`` (index 0 and gaps are None)."""
    c = clean(closes)
    return [None] + [math.log(c[t] / c[t - 1]) if c[t] is not None and c[t - 1] is not None else None
                     for t in range(1, len(c))]


def cumulative_price_return(closes: Sequence[Number]) -> Number:
    """(P_last - P_first) / P_first over the first and last valid closes.

    A PRICE return: dividends are not available, so this is never a total return.
    The expression matches the Phase 0/1 code exactly, so served values are unchanged.
    """
    c = clean(closes)
    fl = _first_last(c)
    if fl is None:
        return None
    first, last = c[fl[0]], c[fl[1]]
    return (last - first) / first


def cumulative_price_return_series(closes: Sequence[Number]) -> list[Number]:
    """R_t = (P_t - P_first) / P_first for every t, from the first valid close of the series.

    The cumulative price return of each date, measured from a common starting point, so
    series with different price levels can be compared (the compare page). It is the same
    expression as ``cumulative_price_return``: the last valid value equals that figure.
    None before the first valid close and wherever the close is missing (no value is
    carried across a gap).
    """
    c = clean(closes)
    first = next((p for p in c if p is not None), None)
    return [None if first is None or p is None else (p - first) / first for p in c]


def period_daily_returns(closes: Sequence[Number]) -> int:
    """Positions between the first and last valid close of the series (0 if fewer than 2).

    Equals the elapsed trading sessions only when the series has one entry per session;
    see ``elapsed_intervals`` and ``interior_gaps``.
    """
    fl = _first_last(clean(closes))
    return 0 if fl is None else fl[1] - fl[0]


def valid_daily_returns(closes: Sequence[Number]) -> int:
    """Count of daily returns actually computable (both closes present)."""
    return len(_valid(simple_returns(closes)))


def interior_gaps(closes: Sequence[Number]) -> int:
    """Missing closes (None/NaN) strictly between the first and last valid close."""
    c = clean(closes)
    fl = _first_last(c)
    return 0 if fl is None else sum(v is None for v in c[fl[0]:fl[1] + 1])


def elapsed_intervals(closes: Sequence[Number], absent_sessions: int = 0) -> int:
    """Session-to-session intervals elapsed from the first to the last valid close.

    k sessions span k - 1 intervals (246 sessions in 2024 -> 245 intervals). This is the
    number of daily returns a complete period would have.

    ``absent_sessions``: exchange sessions inside that span that have no entry at all in
    the series (found with the exchange calendar by the caller). Missing closes that do
    have an entry (None) are already counted by their position.
    """
    return period_daily_returns(closes) + absent_sessions


def period_years(closes: Sequence[Number], absent_sessions: int = 0) -> Number:
    n = elapsed_intervals(closes, absent_sessions)
    return n / TRADING_DAYS_PER_YEAR if n else None


def annualized_return(closes: Sequence[Number], absent_sessions: Optional[int] = 0
                      ) -> tuple[Number, Optional[str]]:
    """(1 + R)^(252 / n) - 1 with n = elapsed intervals, only for a complete period of n >= 252.

    Not annualized (None + reason), checked in this order:
    * fewer than 2 valid closes                      -> insufficient_observations
    * completeness unknown (``absent_sessions`` None) -> calendar_not_covered
    * any missing session inside the period          -> data_gaps
    * n < 252 (periods under one year)               -> period_under_one_year
    """
    n = elapsed_intervals(closes, absent_sessions or 0)
    if n == 0:
        return None, Unavailable.INSUFFICIENT_OBSERVATIONS
    if absent_sessions is None:
        return None, Unavailable.CALENDAR_NOT_COVERED
    if absent_sessions or interior_gaps(closes):
        return None, Unavailable.DATA_GAPS
    if n < MIN_RETURNS_FOR_ANNUALIZED_RETURN:
        return None, Unavailable.PERIOD_UNDER_ONE_YEAR
    total = cumulative_price_return(closes)
    return (1 + total) ** (TRADING_DAYS_PER_YEAR / n) - 1, None


# ── Volatility ──────────────────────────────────────────────────────────────

def annualized_volatility(closes: Sequence[Number]) -> tuple[Number, Optional[str]]:
    """Sample standard deviation (ddof=1) of daily log returns x sqrt(252).

    Needs at least MIN_RETURNS_FOR_VOLATILITY valid daily log returns.
    """
    rets = _valid(log_returns(closes))
    if len(rets) < MIN_RETURNS_FOR_VOLATILITY:
        return None, Unavailable.INSUFFICIENT_OBSERVATIONS
    return statistics.stdev(rets) * math.sqrt(TRADING_DAYS_PER_YEAR), None


# ── Moving averages and trend ───────────────────────────────────────────────

def sma(closes: Sequence[Number], window: int) -> list[Number]:
    """Simple moving average of the ``window`` closes ending at t (t included, nothing after).

    None until ``window`` closes are available, and for any window that contains a gap.
    """
    if window < 1:
        raise ValueError("window must be >= 1")
    c = clean(closes)
    out: list[Number] = []
    for t in range(len(c)):
        if t < window - 1:
            out.append(None)
            continue
        win = c[t - window + 1:t + 1]
        out.append(None if any(v is None for v in win) else math.fsum(win) / window)
    return out


TREND_RULE = ("Alcista: cierre > SMA50 > SMA200. Bajista: cierre < SMA50 < SMA200. "
              "Mixta: cualquier otra combinación. Describe el estado actual; no es una previsión.")


def trend(closes: Sequence[Number]) -> dict:
    """Current trend state from the last close and its SMA 50 / SMA 200 (no forecast)."""
    c = clean(closes)
    last = c[-1] if c else None
    s50 = sma(c, TREND_SHORT_WINDOW)[-1] if c else None
    s200 = sma(c, TREND_LONG_WINDOW)[-1] if c else None
    if last is None or s50 is None or s200 is None:
        state = Unavailable.INSUFFICIENT_DATA
    elif last > s50 > s200:
        state = "alcista"
    elif last < s50 < s200:
        state = "bajista"
    else:
        state = "mixta"
    return {"state": state, "close": last, "sma_50": s50, "sma_200": s200, "rule": TREND_RULE}


# ── Risk / return ───────────────────────────────────────────────────────────

def drawdowns(closes: Sequence[Number]) -> list[Number]:
    """D_t = P_t / max(P_0..P_t) - 1 (running peak of valid closes); None where P_t is missing."""
    peak, out = None, []
    for p in clean(closes):
        if p is None:
            out.append(None)
            continue
        peak = p if peak is None else max(peak, p)
        out.append(p / peak - 1)
    return out


def max_drawdown(dates: Sequence[str], closes: Sequence[Number]) -> dict:
    """Largest peak-to-trough fall of the close, with its peak and trough dates."""
    c = clean(closes)
    if len(_valid(c)) < 2:
        return {"max_drawdown": None, "peak_date": None, "trough_date": None,
                "current_drawdown": None, "reason": Unavailable.INSUFFICIENT_OBSERVATIONS}
    dd = drawdowns(c)
    trough = min((i for i, v in enumerate(dd) if v is not None), key=lambda i: (dd[i], i))
    peak_value = max(p for p in c[:trough + 1] if p is not None)
    peak = next(i for i in range(trough + 1) if c[i] == peak_value)
    current = next(v for v in reversed(dd) if v is not None)
    return {"max_drawdown": dd[trough], "peak_date": dates[peak] if dd[trough] < 0 else None,
            "trough_date": dates[trough] if dd[trough] < 0 else None,
            "current_drawdown": current, "reason": None}


def best_worst_day(dates: Sequence[str], closes: Sequence[Number]) -> dict:
    r = simple_returns(closes)
    idx = [i for i, v in enumerate(r) if v is not None]
    if not idx:
        return {"best": None, "best_date": None, "worst": None, "worst_date": None,
                "reason": Unavailable.INSUFFICIENT_OBSERVATIONS}
    best = max(idx, key=lambda i: (r[i], -i))
    worst = min(idx, key=lambda i: (r[i], i))
    return {"best": r[best], "best_date": dates[best], "worst": r[worst],
            "worst_date": dates[worst], "reason": None}


def positive_days_share(closes: Sequence[Number]) -> Number:
    """Share of valid daily returns that are strictly positive."""
    rets = _valid(simple_returns(closes))
    return sum(1 for v in rets if v > 0) / len(rets) if rets else None


def median(values: Sequence[float]) -> Number:
    """Middle value; with an even count, the mean of the two middle values."""
    vals = [v for v in values if v is not None]
    return statistics.median(vals) if vals else None
