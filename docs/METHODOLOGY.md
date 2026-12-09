# Financial methodology (Phase 3)

Every figure the application shows is computed in one place:
**`backend/services/financial.py`**. Both the Flask API (`/api/v1/metrics`, `/api/v1/summary`,
`/api/v1/companies` and the legacy `/api/analysis`) and the static export use it. The frontend
only formats and displays the results; it contains no financial formulas.

> **Data caveat.** Prices are **synthetic** (see `docs/DATA_PIPELINE.md`). The metrics are
> computed correctly, but they describe simulated series, not the Casablanca Stock Exchange.
> Nothing here is investment advice or a forecast.

## Conventions

| Item | Rule |
|---|---|
| Price used | Daily **close** (`cierre`). Period high/low use the `high`/`low` columns |
| Return units | Decimals inside the service (0.05 = 5 %). The API serves percent (`*_pct`) |
| Rounding | Presentation only, at the API edge. `price_return_pct` keeps its existing 2 decimals; new percent and price fields use 4 decimals. All calculations use full precision |
| Invalid prices | A zero, negative or infinite close raises `FinancialInputError` (the Phase 2 database CHECK already prevents them) |
| Missing prices | `None`/NaN closes, and exchange sessions with no row at all, are missing. See [Missing data](#missing-data) |
| Unavailable values | `null` in the API, with a reason in `unavailable`: `insufficient_observations`, `period_under_one_year`, `data_gaps`, `calendar_not_covered` or `insufficient_data` |

## Returns

| Metric | Formula | Notes |
|---|---|---|
| Daily simple return | rₜ = Pₜ / Pₜ₋₁ − 1 | Shown as "Variación" in the stock table and as the hero's daily change |
| Daily log return | ℓₜ = ln(Pₜ / Pₜ₋₁) | Used for volatility |
| **Cumulative price return** (headline) | R = (P_last − P_first) / P_first | First and last **valid** close of the period. Missing closes in between don't affect it; missing closes at the start or end shorten the period to the valid closes |
| Cumulative price return series (`series.cumulative_price_return_pct`, Phase 4) | Rₜ = (Pₜ − P_first) / P_first for every date | The same figure measured at each date from a common starting point (the first valid close), so the compare page can show companies with different price levels on one % scale. Starts at 0, `null` where the close is missing, and the last value equals R. Not a new metric, and still a price return |
| Period length | n = `elapsed_intervals`: session-to-session intervals from the first to the last valid close, **including missing sessions** (k sessions span k − 1 intervals); `period_years` = n / 252 | Not the count of valid returns (`daily_returns`), which a gap would reduce. Current data: 246 sessions, n = 245, `period_years` = 0.9722 |
| Annualized return | (1 + R)^(252 / n) − 1, **only for a complete period with n ≥ 252** | Otherwise `null`, with the first matching reason: `data_gaps` (a session is missing inside the period), `calendar_not_covered` (completeness can't be checked), `period_under_one_year`. Periods under one year are not annualized, because scaling a partial year up exaggerates it. With the 2024 data (245 returns) it is `null` for every company. The stock page then shows the reason instead of a figure («Periodo inferior a un año: no se anualiza») and the compare page shows a short reason in the table («No se anualiza (periodo < 1 año)») |

**Price return vs total return.** No dividend data is available, so every return here is a
**price return**. It is never labelled total return, total shareholder return (TSR),
«rentabilidad total» or ROI. The UI says «Rentabilidad (precio)». A total return would add
reinvested dividends and would generally be higher for dividend-paying stocks.

## Volatility

σ_annual = s(ℓ) × √252, where s is the **sample** standard deviation (**ddof = 1**) of the
daily log returns of the period.

- **Annualization assumption:** daily log returns are treated as independent and identically
  distributed, so variance scales with time, and a year has **252** trading days. That's the
  usual market convention. The Casablanca Stock Exchange actually had 246 sessions in 2024
  (`data/calendar/casablanca_exchange_holidays.json`); using 246 would lower every
  volatility by a factor of √(246/252) ≈ 0.988.
- **Minimum observations:** at least **20** daily log returns (about one trading month).
  Below that the value is `null` (`insufficient_observations`).
- **Why log returns:** they add up over time, and their standard deviation is the usual
  volatility measure.
- **Legacy `/api/analysis` `volatility_pct`** now serves this same value rounded to 2 decimals.
  Until Phase 3 it served std(price levels) / mean × 100, which isn't a volatility: it
  understated risk by more than 1.5× and ranked stocks wrongly (audit P0-4).

## Moving averages

SMAₖ(t) = (Pₜ + Pₜ₋₁ + … + Pₜ₋ₖ₊₁) / k for k = 20, 50 and 200.

- **No look-ahead:** the window ends at day t, inclusive, so adding later days never changes
  SMAₖ(t).
- **Insufficient history:** `null` for the first k − 1 days, and for any window that contains
  a missing close. With 246 trading days, **SMA 200** exists for the last 47 days only.
- The stock chart draws the backend's SMA 20 series (`metrics.series.sma_20`).

## Missing data

A session counts as missing when the exchange calendar
(`data/calendar/casablanca_exchange_holidays.json`) lists it as a trading day between the first
and last row and it has no row, or when its close is missing. `contract.metrics` places the
closes on the full session calendar first, so a missing session becomes an explicit gap.
`metrics.missing_sessions` reports how many there are.

| Rule | Effect of a gap |
|---|---|
| Daily returns | **No return across a gap.** The day after a missing session has no return, so P(t)/P(t−2) is never treated as one day. `daily_returns` counts only valid returns |
| SMA | **No window across a gap**: every SMAₖ window containing the missing session is `null` |
| Volatility, best/worst day, positive days | Use only the valid returns; volatility still needs ≥ 20 of them |
| Max drawdown | Computed on the valid closes; the running peak carries across the gap |
| Cumulative price return | Unaffected: it only uses the first and last valid close |
| Annualized return | **Not annualized** (`data_gaps`). With a gap, the valid returns cover less time than the period, and the price return still covers the whole period, so either count of days would misstate it |
| Calendar not covered | If the holiday calendar doesn't list the year's lunar holidays, completeness can't be verified: `missing_sessions` is `null` and the annualized return is `null` (`calendar_not_covered`). Other metrics are still computed on the rows present |

The per-day `series` are reported only for the rows that exist, so they stay aligned with
`prices/<TICKER>`. The real 2024 data has no gaps: Phase 2 validates it against the
calendar, and `missing_sessions` is 0 for every company. The legacy `/api/analysis` applies
the same alignment.

## Trend (current state only)

Rules on the last close and its SMA 50 and **SMA 200**:

| State | Rule |
|---|---|
| Alcista | close > SMA 50 > SMA 200 |
| Bajista | close < SMA 50 < SMA 200 |
| Mixta | any other ordering (including ties) |
| Datos insuficientes (`insufficient_data`) | SMA 200 or SMA 50 unavailable (fewer than 200 closes) |

This describes where the price stands relative to its averages today. **It is not a
prediction.** The deprecated legacy field `/api/analysis` `trend` (sign of a straight-line fit)
and `prediction_next` are unrelated, unchanged, and not shown in the UI.

## Risk / return

| Metric | Definition |
|---|---|
| Max drawdown | min over t of (Pₜ / max(P₀…Pₜ) − 1): the largest fall from a running peak of the close, with its peak and trough dates. 0 when prices never fall. Peak and trough dates are the first occurrences |
| Current drawdown | The same ratio on the last day |
| Best / worst day | Largest and smallest daily simple return, with dates (the first date on ties) |
| Positive days | Share of daily simple returns strictly greater than 0 |
| Period high / low | Highest `high` and lowest `low` of the period, with dates |
| Highest / lowest close | Also served, because they differ from the intraday high/low |

**Sharpe ratio: not provided.** It needs a risk-free rate for MAD (for example Moroccan
Treasury bill yields for 2024) and a choice of how to compound it. That data isn't in the
project, and a Sharpe ratio with a 0 % rate (return ÷ volatility) would overstate
risk-adjusted performance and could mislead. It can be added once a sourced risk-free series
exists.

**Limitations:**
- These are historical, price-only statistics of one synthetic year.
- Volatility assumes i.i.d. returns.
- Drawdown depends on the period chosen.
- None of these metrics accounts for dividends, fees, liquidity or currency.

## Cross-company summary (`/api/v1/summary`)

| Field | Definition |
|---|---|
| `median_price_return_pct` | **Median** («mediana») of the companies' cumulative price returns: the middle value once sorted; with an even count, the mean of the two middle values. With the 2024 data it equals +0.90 % (LBV, 4th of 7) |
| `best_performer` | The company with the highest cumulative price return |
| `median_volatility_annualized_pct` | Median of the companies' annualized volatility (schema 1.3). With the 2024 data it equals 19.25 % (BCP, 4th of 7) |
| `median_max_drawdown_pct` | Median of the companies' max drawdown (schema 1.3). Drawdowns are negative, so the stock page compares **depths** \|D\|: a drawdown is deeper than the median when \|D\| > \|median\|. With the 2024 data it equals −13.76 % (MNG, 4th of 7) |

**Where the medians are used.** Each of these pages reads them from `summary.json` (or Flask
`/api/v1/summary`); the frontend never recomputes them.

| Page | Use |
|---|---|
| Market (`index.html`, Phase 6.5) | Three cards: «Rentabilidad mediana», «Volatilidad mediana» and «Máx. drawdown mediano» |
| Stock (`stock.html`, Phase 6.3) | Volatility and max drawdown placed relative to the median (below) |
| Compare (`compare.html`, Phase 6.4) | A neutral «Mediana (7 empresas)» column in the metrics table, for price return, annualized volatility and max drawdown |

The Market card «Mejor y peor rentabilidad» does not use `best_performer`: it lists every
company tied for the highest and the lowest `price_return_pct`, from `companies.json`.

**Stock page comparison (Phase 6.3).** The stock page places one company's volatility and max
drawdown relative to these medians («por encima / por debajo de la mediana», «más profunda /
menos profunda que la mediana»). It is a position among the 7 simulated companies only: it is
not a risk rating, a forecast or a recommendation.

The median replaced the old «Precio promedio» card, the mean of every close of every
company. That figure mixed price levels of very different stocks (about 128 MAD vs about 4,800 MAD)
and had no financial meaning.

## Worked examples (from `tests/test_phase3_financial.py`)

Closes 100, 110, 99, 99, 108.9:

- simple returns +10 %, −10 %, 0 %, +10 %
- log returns 0.0953102, −0.1053605, 0, 0.0953102
- cumulative price return (108.9 − 100) / 100 = **+8.9 %**
- running peak 100, 110, 110, 110, 110; drawdowns 0, 0, −10 %, −10 %, −1 %; **max drawdown −10 %** (peak day 2, trough day 3)
- positive days 2 of 4 = 50 %
- volatility: `null` (4 returns < 20)

Closes alternating 100, 101, … (21 closes, 20 returns): log returns ±a with a = ln 1.01, mean 0,
sample variance 20a²/19, so σ_annual = a·√(20/19)·√252 = **16.206 %**.

Closes 100·1.001ᵗ: over n ≥ 252 returns the annualized return is 1.001²⁵² − 1 = **28.64 %**.
With 251 returns it is `null` (`period_under_one_year`).
