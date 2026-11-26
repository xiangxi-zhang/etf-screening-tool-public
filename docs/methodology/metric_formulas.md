# Stage 3 Metric Formulas

This document defines the locked V1 core metrics for the ETF screening tool. Stage 3 is framed as a quantitative risk-return analytics workflow using historical ETF prices from SQLite. Its purpose is to document repeatable historical return analytics, volatility-based risk assessment, downside risk measurement, and benchmark-relative risk analysis.

The V1 metrics use daily close prices from `data/db/etf_prices.db`, with benchmark-relative risk analysis measured against ETF `510300`. Daily return is calculated as:

```text
daily_return_t = close_t / close_(t-1) - 1
```

Unless otherwise stated, annualization uses 252 trading days.

## Locked V1 Core Metrics

| Metric | Role in Stage 3 |
|---|---|
| Cumulative return | Historical return analytics over the selected period |
| Annualized return | Time-normalized return comparison |
| Annualized volatility | Volatility-based risk assessment |
| Maximum drawdown | Downside risk measure |
| Sharpe Ratio | Risk-return analytics adjusted for a fixed risk-free rate |
| Beta vs 510300 | Benchmark-relative risk analysis |
| Excess return vs 510300 | Benchmark-relative return comparison |

## Cumulative Return

### Formula

```text
cumulative_return = close_end / close_start - 1
```

Equivalent NAV form:

```text
cumulative_nav_t = product(1 + daily_return_i), from i = 1 to t
cumulative_return = cumulative_nav_end - 1
```

### Plain-English Meaning

Cumulative return measures the total percentage gain or loss over the full analysis period.

### Why It Is Useful

It is a basic historical return analytics metric that shows the total realized movement of an ETF over the selected window. It helps compare how much value different ETFs gained or lost before adjusting for time length or volatility.

### Data Input Needed

* ETF code.
* Date.
* Adjusted close price.
* Start and end date of the analysis window.

### Common Distortion or Limitation

Cumulative return is sensitive to the chosen start and end dates. A period that begins near a market bottom or ends near a market top can make the ETF look stronger than it would across a broader cycle.

### Manual Sanity Check

1. Sort the ETF price rows by date.
2. Take the first close price and last close price.
3. Divide last close by first close, then subtract 1.
4. Confirm the result matches the final cumulative NAV minus 1.

## Annualized Return

### Formula

```text
annualized_return = (1 + cumulative_return) ^ (252 / number_of_daily_return_observations) - 1
```

### Plain-English Meaning

Annualized return converts the total period return into an estimated yearly growth rate, assuming the observed return path is scaled to a 252-trading-day year.

### Why It Is Useful

It supports risk-return analytics by making ETFs with different observation lengths easier to compare on a common annual basis.

### Data Input Needed

* Cumulative return.
* Number of valid daily return observations.
* Annualization convention of 252 trading days.

### Common Distortion or Limitation

Annualized return can overstate or understate expected performance when the sample period is short or unusually volatile. It should be interpreted as a historical return analytics summary, not a future return forecast.

### Manual Sanity Check

1. Count the number of non-null daily returns.
2. Calculate cumulative return.
3. Apply the annualization exponent `252 / count`.
4. Check that a longer sample period produces a smaller annualization adjustment than a short sample period.

## Annualized Volatility

### Formula

```text
daily_volatility = standard_deviation(daily_return)
annualized_volatility = daily_volatility * sqrt(252)
```

### Plain-English Meaning

Annualized volatility measures how much the ETF's daily returns fluctuate, scaled to an annual level.

### Why It Is Useful

It is a volatility-based risk assessment metric. Higher volatility means the ETF's returns moved more widely around their average, which indicates greater historical return uncertainty.

### Data Input Needed

* Daily return series.
* Annualization convention of 252 trading days.

### Common Distortion or Limitation

Volatility treats upside and downside movement symmetrically. A sharp positive rally increases volatility even though it is not a loss event. This means volatility is a broad quantitative risk measure, not a pure downside risk measure.

### Manual Sanity Check

1. Calculate daily returns from close prices.
2. Calculate the standard deviation of those daily returns.
3. Multiply by `sqrt(252)`.
4. Confirm that a constant-price series has volatility near zero.

## Maximum Drawdown

### Formula

```text
cumulative_nav_t = product(1 + daily_return_i), from i = 1 to t
rolling_peak_t = max(cumulative_nav_i), from i = 1 to t
drawdown_t = cumulative_nav_t / rolling_peak_t - 1
maximum_drawdown = min(drawdown_t)
```

### Plain-English Meaning

Maximum drawdown measures the largest peak-to-trough loss during the analysis period.

### Why It Is Useful

It is a downside risk measure that focuses on historical loss depth. It helps identify ETFs that may have similar returns but very different worst-loss experiences.

### Data Input Needed

* Daily return series.
* Cumulative NAV series derived from daily returns.
* Rolling historical peak of cumulative NAV.

### Common Distortion or Limitation

Maximum drawdown captures the worst historical loss depth but not how long the ETF stayed below its prior peak. Two ETFs can have the same maximum drawdown but very different recovery patterns.

### Manual Sanity Check

1. Convert daily returns into cumulative NAV.
2. For each date, record the highest NAV seen so far.
3. Divide current NAV by the rolling peak and subtract 1.
4. Confirm the maximum drawdown is the most negative drawdown value.

## Sharpe Ratio

### Formula

```text
annual_excess_return = annualized_return - annual_risk_free_rate
sharpe_ratio = annual_excess_return / annualized_volatility
```

The annual risk-free rate is fixed at 2% for consistency across ETFs.

### Plain-English Meaning

Sharpe Ratio measures how much annualized excess return the ETF generated per unit of annualized volatility.

### Why It Is Useful

It is a risk-return analytics metric that combines historical return analytics and volatility-based risk assessment. It helps compare whether higher return came with proportionally higher return variability.

### Data Input Needed

* Annualized return.
* Annualized volatility.
* Fixed annual risk-free rate of 2%.

### Common Distortion or Limitation

Sharpe Ratio depends heavily on the volatility assumption and can look unstable when annualized volatility is very low. It also penalizes upside and downside volatility equally.

### Manual Sanity Check

1. Calculate annualized return.
2. Subtract `0.02`.
3. Divide by annualized volatility.
4. Confirm that an ETF with annualized return below 2% has a negative Sharpe Ratio if volatility is positive.

## Beta vs 510300

### Formula

```text
beta_vs_510300 = covariance(etf_daily_return, benchmark_daily_return) / variance(benchmark_daily_return)
```

Daily returns must be aligned by date before calculating covariance and variance.

### Plain-English Meaning

Beta versus 510300 measures how sensitive an ETF's daily returns were to movements in the benchmark ETF.

### Why It Is Useful

It supports benchmark-relative risk analysis. A beta above 1 means the ETF historically moved more than the benchmark on aligned daily returns, while a beta below 1 means it moved less than the benchmark.

### Data Input Needed

* ETF daily return series.
* Benchmark `510300` daily return series.
* Shared date index after alignment.

### Common Distortion or Limitation

Beta can be distorted if the ETF and benchmark are not aligned on the same trading dates. It also summarizes average co-movement and may not capture behavior during specific stress periods.

### Manual Sanity Check

1. Calculate daily returns for the ETF and for `510300`.
2. Join both return series by date.
3. Calculate covariance between ETF and benchmark returns.
4. Divide by the variance of benchmark returns.
5. Confirm that `510300` compared with itself has beta close to 1.

## Excess Return vs 510300

### Final Output Convention

The final Risk Metrics sheet should report `annualized_excess_return_vs_510300`, calculated as ETF annualized return minus benchmark annualized return.

If cumulative excess return is shown in the manual validation notebook, label it explicitly as `sample_cumulative_excess_return_vs_510300` so it is not confused with the final output metric.

### Formula

```text
sample_cumulative_excess_return_vs_510300 = etf_cumulative_return - benchmark_cumulative_return
```

Annualized comparison form:

```text
annualized_excess_return_vs_510300 = etf_annualized_return - benchmark_annualized_return
```

V1 should label clearly which form is being reported. The final Risk Metrics sheet uses the annualized form.

### Plain-English Meaning

Excess return versus 510300 measures how much the ETF outperformed or underperformed the benchmark over the same period.

### Why It Is Useful

It is a benchmark-relative risk-return analytics metric. It separates absolute ETF performance from relative performance versus the project benchmark.

### Data Input Needed

* ETF return over the analysis window.
* Benchmark `510300` return over the same aligned window.
* Shared start and end dates, or aligned daily return observations for annualized comparison.

### Common Distortion or Limitation

Excess return can look misleading if the ETF and benchmark use different date ranges. It also does not explain whether outperformance came from higher market exposure, sector concentration, or idiosyncratic movement.

### Manual Sanity Check

1. Calculate ETF cumulative return.
2. Calculate benchmark cumulative return over the same dates.
3. Subtract benchmark return from ETF return.
4. Confirm that `510300` versus itself has excess return equal to 0.

## V1 Scope Boundary

The V1 core metric set is limited to the 7 metrics above. Sortino, VaR, and Tracking Error are not V1 core metrics and should not be added to Stage 3 unless the project scope is explicitly changed.

## 2026-11-25 screening and reporting conventions

Use full-precision returns for the seven metrics. Stage 2 rounds returns to six decimal places solely for its two SQL anomaly comparisons. Stage 3A compares validated real risk and exposure scalars at native Python float precision. A float32 input contributes its represented value. Threshold snapping uses absolute tolerance `1e-12` and zero relative tolerance. Complete portfolio weights must sum to one within that same absolute tolerance. Beta is undefined when the aligned benchmark observations are all identical. A genuinely varying benchmark with a small nonzero sample variance retains the usual covariance-to-variance calculation. [Numerical validation](../final_acceptance.md)

For Stage 3B Suitability Flags, compute `portfolio_weighted_risk_score` as the sum of weight × numeric product rating across one complete client portfolio. For example, 20% R4 + 15% R5 + 45% R2 + 20% R1 gives 2.65. This is a descriptive average of project-defined ordinal ratings. Portfolio volatility, drawdown, final classification and individual mismatch flags retain their separate meanings. The score has no statistical risk-estimation or official regulatory interpretation.
