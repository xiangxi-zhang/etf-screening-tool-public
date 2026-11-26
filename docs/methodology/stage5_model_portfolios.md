# Historical model portfolios

The published Stage 5 backtest applies three predefined allocations to the stored history of ten A-share ETFs. Each row below gives the complete portfolio. The names identify allocation scenarios and carry no C1–C5 client classification or guarantee of a realized risk or return ranking.

| Model | Constituent weights |
|---|---|
| Conservative | 510880 50%, 510300 30%, 512800 20% |
| Balanced | 510300 40%, 510500 30%, 512010 30% |
| Aggressive | 588000 30%, 512480 30%, 515050 20%, 159915 20% |

The Aggressive model portfolio and simulated client C003 hold the same ETFs at the same weights. The shared portfolio function calculates each independently from its own allocation. Given identical historical data and assumptions, their daily returns, NAV and seven financial metrics are expected to match. The regression tests compare the two results.

## Calculation

The target period is 2023-01-01 through 2026-06-18. The first observed price is dated 2023-01-03. Adjacent HFQ-adjusted closes from SQLite give 835 daily simple returns from 2023-01-04 through 2026-06-18. The notebook validates complete, positive, aligned price histories. Missing or invalid required observations, mismatched dates, duplicate constituents, unknown tickers and invalid weights cause rejection. The calculation does not fill gaps or rescale weights.

The executable allocations live in [the shared portfolio module](../../scripts/portfolio.py), a limited extraction of the validated Stage 3B arithmetic. Each day’s return is the sum of constituent returns times their fixed weights. This implies daily rebalancing. In a buy-and-hold portfolio the weights would drift as relative prices change. The simulation assumes zero transaction costs and taxes and models no cash, financing, slippage, order fills or execution constraints. Adjusted closes are historical analytical levels and cannot establish executable prices.

Each model has an explicit opening NAV of 1.0 on the first price date. Each later NAV equals the preceding NAV times one plus that day’s return. All 836 levels include the first day’s gain or loss exactly once. The running drawdown peak includes NAV at time zero. Benchmark ETF 510300 uses its adjusted close divided by its opening close on precisely the same dates.

The [seven Stage 3A functions](../../scripts/metrics.py) calculate cumulative return, geometric annualized return, annualized sample volatility, signed maximum drawdown, Sharpe ratio, Beta and annualized excess return. Annualization uses 252 trading days. Sharpe uses geometric annualized return less the 2% annual risk-free rate, divided by annualized volatility. Beta compares paired daily returns. Annualized excess return compares the two annualized level-series returns.

## Reporting and provenance

The sixth workbook sheet stores the three models’ seven metrics. The NAV figure takes the validated four-column in-memory NAV frame directly from the same notebook computation. The daily levels are omitted from Excel. This Stage 5 figure therefore has its own source-series and artifact checks. The four Stage 4 figures continue to use their registered workbook snapshot.

By default the notebook creates both files in `output/stage5_candidate/` and refuses occupied destinations. For an isolated replay, set `ETF_STAGE5_OUTPUT_DIR` to a fresh directory below the system temporary directory. The owner-approved workbook and revised chart were copied byte-for-byte to `output/excel/ETF_Suitability_Output.xlsx` and `output/charts/portfolio_nav_curve.png`. The Stage 4 generator recognizes both the historical five-sheet fixture and the published six-sheet snapshot for the configured period. Publication hashes and regression evidence are in the [final acceptance report](../final_acceptance.md).

## Interpretation

The model allocations were selected after the historical window began and applied retrospectively. Simulated client holdings carry the same post-hoc selection limitation. These hypothetical results describe a simple fixed-weight historical backtest. They establish neither the performance of an ex-ante trading strategy nor evidence of optimization. Historical performance does not guarantee future results. The figures and metrics are provided for historical analysis and do not constitute investment advice.
