# Stage 3B design decisions

Stage 3B uses historical ETF data to describe risk and screen mock holdings against project-defined suitability rules. Investment advice and trading signals are outside its scope. [Development summary](../development_summary.md)

## Fixed V1 inputs and outputs

| Parameter | Approved value |
|---|---|
| Analysis window | 20230101–20260618. The first observation is 2023-01-03 and the last is 2026-06-18. |
| Price history | SQLite holds 8,360 historical rows of `hfq` adjusted prices. Expect 836 dated prices and 835 daily simple returns per ETF. |
| ETF universe | 510300, 510500, 159915, 588000, 510880, 512800, 512480, 515050, 512010, 159928. Keep codes as strings. |
| Benchmark and annualization | ETF 510300, annual risk-free rate 0.02, 252 trading days per year. |
| Mock clients | C001 / C2, C002 / C4, C003 / C5. Establish original and active holding counts from validated inputs in 3B.1. |
| Seven measures per ETF and portfolio | Cumulative return, annualized return, annualized volatility, maximum drawdown, Sharpe Ratio, Beta and annualized excess return. Sortino, VaR and Tracking Error are outside V1. |

## Approved decisions

| Decision | Status | Rule and acceptance condition |
|---|---|---|
| 08 · Original and active holdings | Approved | Validate **all original rows** for valid client and ETF identifiers, corresponding client levels, finite weights in [0,1], unique (client_id, ticker) keys and complete per-client weight totals. An invalid zero-weight row fails validation, including a duplicate of an active row. After every original row passes, select only positive weights for active analysis. |
| 09 · Weighted risk score | Approved | The analysis Notebook computes Σ(weight × integer ETF rating) across each complete active client portfolio. The score describes its mix of product ratings. It carries no portfolio R rating and leaves each product mismatch flag independent. |
| 10 · Risk Driver | Approved | Compare the integer volatility and drawdown component ratings. Record `Volatility` when the volatility rating is higher, `Drawdown` when the drawdown rating is higher, and `Both` on a tie. Different raw percentages can have the same rating. |
| 11 · Aggregate high-risk exposure | Approved | Display `math.fsum()` of R4 and R5 weights from the validated active holdings. Submit the **entire active client portfolio**, including R1–R3 records, to `check_high_risk_concentration()` as the sole authority for the warning flag. This supersedes the historical individual R4/R5 holding >30% rule. For example, 16% R4 plus 15% R5 yields a 31% client exposure even though each holding is below 30%. |
| 12 · Portfolio returns and NAV | Approved | Apply the same validated weights each day. Daily portfolio return is Σ(weight × ETF daily return), implying daily rebalancing. Set NAV to 1.0 on the actual first observation, 2023-01-03. Compound the 835 subsequent returns to obtain 836 NAV levels. Rebase benchmark NAV to 1.0 on the same first date and use identical dates. The model adds no artificial date, transaction costs, taxes, slippage or execution constraints. |
| 13 · Fail fast | Approved | Raise explicit exceptions for invalid, missing or non-finite required inputs or outputs. Identify the affected entity, field and failed condition. Critical checks must run even when Python assertions are disabled. Silent dropping, filling, normalization, fallback values and skipped rows are prohibited. A zero-volatility Sharpe or constant-benchmark Beta is mathematically undefined. Stop and report that condition separately from a software defect. |
| 14 · ETF identity in classification | Approved | Include `etf_name` alongside `etf_code` on Risk Classification. Use the validated ETF identity for the join and preserve one row per code. |

## Rating and concentration rules

| Product level | Annualized volatility | Absolute maximum drawdown |
|---|---|---|
| R1 | [0, 0.05) | [0, 0.05) |
| R2 | [0.05, 0.10) | [0.05, 0.10) |
| R3 | [0.10, 0.20) | [0.10, 0.20) |
| R4 | [0.20, 0.30] | [0.20, 0.35] |
| R5 | (0.30, ∞) | (0.35, 1] |

Keep maximum drawdown signed in the report and pass it directly to the classifier, which validates the signed range before taking its magnitude. The final ETF rating is the higher component rating. C1 allows R1, C2 allows R1–R2, and so on through C5 allowing R1–R5. A product mismatches only when its integer rating exceeds the client's integer limit.

The single-ETF warning uses a strict 40% threshold. The aggregate R4/R5 warning uses a strict 30% threshold. Equality passes both checks. Validate domains before snapping at business thresholds. The suitability functions compare at absolute tolerance `1e-12` and relative tolerance zero. Sum complete client weights with `math.fsum` and compare the total to 1.0 at the same tolerances. Reject an invalid total without normalization. Preserve full precision for metrics and rules. Six-decimal rounding belongs to the two Stage 2 SQL anomaly comparisons only. [Verified interface contract](stage3b_interface_contract.md)

## Earlier approved decisions

The risk-rating boundaries, concentration rules, SQL review thresholds, invalid-input checks and floating-point comparisons are implemented separately so each can be tested at its own boundary. [Workbook contract](stage3b_excel_contract.md) · [Validation record](../final_acceptance.md)

## Stage 3B.1–3B.6 implementation clarifications

**Annualization and dates.** V1 uses the owner-approved fixed convention of 252 trading days per year. The locked YAML has no annualization field. The analysis notebook uses 252 consistently with `TRADING_DAYS_PER_YEAR` in `scripts/metrics.py`. It reads `analysis_start_date` and `analysis_end_date` for the analysis window. The separate `full_start_date` and `full_end_date` fields specify the full historical collection period. Both configured ranges currently run from 2023-01-01 through 2026-06-18, with the first price observation on 2023-01-03. [Configuration](../../config/project_config.yaml) · [Metric implementation](../../scripts/metrics.py)

**Reporting and Decision 13.** Keep product risk levels and client limits as integers for screening. In the final Suitability Flags view, `etf_risk_level` and `max_allowed_risk` use R1–R5 strings. When all three flags are false, the exact comment is `No screening flags triggered under the project-defined rules.` Cell 28 checks this literal against `build_risk_comment(no_flag_case)` with an explicit conditional and raises `ValueError` on mismatch. The check passed with the corrected helper and raised the expected exception with the previously defective helper, including with Python optimization enabled. [Validation record](../final_acceptance.md)

**V1 acceptance fixtures.** The expected results for named mock clients and the specific 40% C001/510880 holding describe the fixed V1 sample. V2 simulations must derive outcomes from their own validated holdings and weights. A changed sample can produce different flags under the same approved rules. [Validation record](../final_acceptance.md)

## 2026-11-26 · Client Suitability reporting strings

The historical range notation for eligible ratings was replaced by the explicit display strings specified below.

The owner selected explicit lists for the exported `allowed_product_risks` text on 2026-11-26. List every eligible rating in ascending order, separated by a comma and one space. For example, C3 displays `R1, R2, R3`. The Chinese client type names and C1–C5 limits retain their approved values. This clarification applies solely to the reporting string. Eligibility and screening continue to use the same integer comparison, numerical thresholds and calculations. [Authoritative five-row table](stage3b_excel_contract.md#client-suitability)
