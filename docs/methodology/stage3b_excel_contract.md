# Stage 3B Excel output contract

The historical five-sheet workbook is preserved in the [regression fixture](../../tests/fixtures/accepted_stage3b_workbook.xlsx). The following tables specify its sheet order, headers and data rows. Each primary key must be present and unique. The current six-sheet workbook adds the [Portfolio Backtest extension](#published-stage-5-extension).

## ETF Pool

**10 rows · Primary key `etf_code`.** One row for every ETF in the approved universe. Keep the six-character code as text and use it to join the ETF name, category and role.

`etf_code, etf_name, category, role`

## Risk Metrics

**13 rows · Primary key `entity_type` + `entity_id`.** Ten ETF rows and three client portfolio rows. Use the exact type labels `ETF` and `Portfolio`. Use the ETF code or client ID to identify the entity within its type. Each row contains the seven finite metrics. Portfolio ratings and weighted risk scores are outside this sheet.

`entity_type, entity_id, entity_name, cumulative_return, annualized_return, annualized_volatility, max_drawdown, sharpe_ratio, beta, annualized_excess_return`

## Risk Classification

**10 rows · Primary key `etf_code`.** Carry the ETF name, annualized volatility and signed maximum drawdown from the validated entity data. Display the two component ratings and their maximum as R1–R5 strings. Compare the component **integer ratings** to assign `Volatility`, `Drawdown` or `Both` (tie).

`etf_code, etf_name, annualized_volatility, max_drawdown, volatility_rating, drawdown_rating, final_risk_rating, risk_driver`

## Client Suitability

**5 static rule rows · Primary key `client_risk_level`.** Include every level C1–C5 independently of the three mock clients and their holdings.

`client_risk_level, client_type, max_allowed_risk, allowed_product_risks`

| client_risk_level | client_type | max_allowed_risk | allowed_product_risks |
|---|---|---|---|
| C1 | 保守型 | R1 | R1 |
| C2 | 稳健型 | R2 | R1, R2 |
| C3 | 平衡型 | R3 | R1, R2, R3 |
| C4 | 成长型 | R4 | R1, R2, R3, R4 |
| C5 | 进取型 | R5 | R1, R2, R3, R4, R5 |

Store each `allowed_product_risks` entry as a single text cell. Separate successive labels with an ASCII comma and one space.

## Suitability Flags

**N rows · Primary key `client_id` + `ticker`.** N is the observed number of positive-weight holdings after all original holdings pass validation. Reconcile N to the validated input. Export exactly 17 fields in this order.

`client_id, client_name, client_risk_level, max_allowed_risk, ticker, etf_name, holding_weight, etf_risk_level, risk_mismatch_flag, risk_match_reason, single_etf_concentration_flag, single_etf_concentration_reason, high_risk_exposure, high_risk_exposure_flag, high_risk_exposure_reason, portfolio_weighted_risk_score, risk_comment`

| Fields | Scope | Meaning and reason text |
|---|---|---|
| `risk_mismatch_flag`, `risk_match_reason` | Holding | Compare the ETF rating with the client limit. Explain whether it exceeds or falls within that limit, giving both levels. |
| `single_etf_concentration_flag`, `single_etf_concentration_reason` | Holding | Give the holding weight and explain whether the single-ETF check triggered at the strict 40% threshold. |
| `high_risk_exposure`, `high_risk_exposure_flag`, `high_risk_exposure_reason` | Client | Show actual combined R4/R5 weight. Use the Boolean returned by the complete-portfolio check. Explain whether combined exposure triggered at the strict 30% threshold. |
| `portfolio_weighted_risk_score` | Client | Show the descriptive sum of weight × integer ETF rating for this client's active holdings. |
| `risk_comment` | Holding with client context | Describe triggered conditions independently, including concurrent ones. When all three flags are false use the exact sentence “No screening flags triggered under the project-defined rules.” Keep comments descriptive and free of investment recommendations. |

Populate each flag's reason for both outcomes even if another flag triggers. The exposure, exposure flag, exposure reason and weighted score repeat on each active holding for that client. Verify agreement within each client, then deduplicate by `client_id` for client-level counts. Summing repeated rows would multiply each client's result by its number of holdings.

## Types, precision and acceptance

| Data | Stored value | Excel display |
|---|---|---|
| Identifiers, labels, reported ratings, names and explanations | Text, including codes and R1–R5 ratings. Keep C1–C5 client labels. | Preserve strings and leading zeros. |
| Returns, volatility, signed drawdown, excess return, weights and exposure | float64 decimal fractions | Percent with two decimals. A 0.01 excess-return spread represents one percentage point. |
| Sharpe Ratio, Beta, weighted score | float64 numbers | Four decimals. The six-decimal 510300 self-check is a separate acceptance diagnostic. |
| Mismatch and concentration flags | Native Boolean values | Excel logical TRUE or FALSE cells. |

All required fields are nonmissing. Keep underlying numeric precision and derive decisions from the module outputs before display formatting. A genuinely above-threshold value can display as 30.00% or 40.00%. Keep the numeric cell format at `0.00%` and preserve the accepted explanation verbatim, including its six-decimal percentage text and boundary wording.

### Stage 3B.7 workbook acceptance

Reopen the saved workbook with openpyxl and inspect its cells directly. A pandas readback alone cannot establish the stored Excel types or display formats.

| Inspect | Acceptance condition |
|---|---|
| Workbook and headers | Exactly the five sheets in contract order. Compare the first row of each sheet to its exact ordered headers. Check data-row counts, unique primary keys, required values and the absence of extra columns, including a DataFrame index. |
| Identifiers, labels and text | Excel text cells have `data_type == "s"`. Check the five Client Suitability rows against the exact literals above. Compare every comment and supporting reason with the accepted reporting frame, including the C003 exposure reason and risk comment. |
| Screening flags | Each of the three flag columns contains Excel logical cells with `data_type == "b"`. Verify five mismatched holdings, one single-ETF concentration warning and two **distinct clients** with a high-risk exposure warning in the accepted V1 sample. |
| Financial values, weights, exposure and score | Require `data_type == "n"`. Compare stored values to the accepted full-precision frames with absolute tolerance `1e-12` and relative tolerance zero. Verify that negative maximum drawdowns retain their sign. |
| Number formats | Inspect `cell.number_format` directly. Require `0.00%` for percentage cells and `0.0000` for Sharpe Ratio, Beta and portfolio weighted risk score. |

## Migration from earlier output descriptions

| Earlier field or rule | Frozen workbook contract |
|---|---|
| `flag`, `reason` | Rename to `risk_mismatch_flag` and `risk_match_reason`. These fields describe product/client risk matching only. |
| `concentration_flag`, `concentration_reason` | Split into `single_etf_concentration_flag` with `single_etf_concentration_reason`, and `high_risk_exposure_flag` with `high_risk_exposure_reason`. |
| Individual R4/R5 holding above 30% | Replace with aggregate R4/R5 exposure above 30% per client. The distinct single-ETF check remains above 40% for every risk level. |
| Existing suitability fields | Preserve `etf_risk_level`, `max_allowed_risk`, `risk_comment` and `portfolio_weighted_risk_score`. |
| Explicit additions | Client Suitability gains `client_type` and `allowed_product_risks`. Risk Classification includes `risk_driver` and `etf_name`. Suitability Flags includes numeric `high_risk_exposure` alongside its flag and reason. |

The approved business thresholds and source interfaces govern the values written to these sheets. [Design decisions](stage3b_design_decisions.md) · [Interface contract](stage3b_interface_contract.md)

## Published Stage 5 extension

The accepted Stage 3B workbook is preserved at `tests/fixtures/accepted_stage3b_workbook.xlsx`. The published Stage 5 workbook preserves those five sheets in order and adds **Portfolio Backtest** as sheet six. It contains three rows keyed by text `model_portfolio`, in Conservative, Balanced, Aggressive order, followed by the seven Risk Metrics numeric columns in their existing order. The original Risk Metrics sheet retains 13 rows. Use the existing native types, signed drawdowns, Arial 11, filters, frozen header, percentage and four-decimal formats. The sixth sheet contains summary metrics only. The allocation source, effective period and chart provenance are specified in the [Stage 5 methodology](stage5_model_portfolios.md).
