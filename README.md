# ETF Suitability Screening Tool

**Python · SQL · SQLite · Quantitative Financial Analytics · Streamlit**

**[Live Demo — Streamlit Application](https://etf-screening-tool.streamlit.app)**

How can historical ETF risk measures be translated into practical rules for evaluating client portfolios?

I developed this project to analyze the risk–return characteristics of 10 A-share ETFs, classify their risk levels, and identify potential mismatches between investment products and client risk profiles. The system combines historical data processing, quantitative financial calculations, rule-based screening, portfolio analysis, and historical backtesting. A Streamlit application lets users transfer weight between two ETFs and see which alerts appear, resolve, or persist.

| Project scope | Results |
| --- | ---: |
| ETFs / historical price records | 10 / 8,360 |
| Observed trading dates | 2023-01-03 to 2026-06-18 |
| Financial metrics | 7 |
| Mock clients / model portfolios | 3 / 3 |
| Excel worksheets / distinct financial figures | 6 / 5 |
| Original automated test suite | 414 / 414 passed |
| Curated repository test selection | 403 / 403 passed |
| Independently verified allocation-transfer scenarios | 2,790 / 2,790 |

## Motivation

During my internship at Orient Securities, I gained exposure to fund evaluation, financial product risk, and the relationship between investment products and client risk tolerance. My Information Systems coursework gave me the technical foundation to explore these questions through programming and relational data analysis.

I wanted to build a tool that goes beyond reporting historical returns. A product may have attractive historical performance but exceed a client's risk tolerance, while a portfolio of individually eligible products may still be highly concentrated in risky assets. This project examines both problems using explicit, testable rules. I set the thresholds for this personal project.

## System architecture

```mermaid
flowchart TD
    A["AKShare / Eastmoney<br/>historical prices"] --> B["Python acquisition<br/>and cleaning"]
    B --> C[("SQLite<br/>ETF metadata and prices")]
    C --> D["SQL validation and<br/>historical price retrieval"]
    E["ETF universe and<br/>mock-client holdings"] --> F
    D --> F[Python financial metrics]
    F --> G["Risk classification and<br/>suitability screening"]
    F --> H["Portfolio analytics and<br/>historical backtesting"]
    G --> I[Six-sheet Excel report]
    H --> I
    I --> J[Financial visualizations]
    H --> J
    I --> K[Streamlit allocation scenario]
    G -. Shared rules .-> K
```

The analytical environment uses Python 3.11, pandas, NumPy, SQLite, SQLAlchemy, AKShare, PyYAML, Jupyter, openpyxl, and Matplotlib. Streamlit has a separate, smaller runtime environment. The application reads the registered analytical workbook and uses the shared screening rules. Four figures use the workbook and original holdings input. The model NAV chart uses the daily series calculated in the backtest.

## Data engineering

I selected AKShare for historical ETF data collection and defined the analysis window, price adjustment, and benchmark. The configured collection period is January 1, 2023 through June 18, 2026. The first trading observation was January 3, 2023, and the first daily return was January 4. Daily historical prices are retrieved through AKShare's `fund_etf_hist_em` interface, backed by Eastmoney, using backward-adjusted prices (`hfq`). Returns use changes between adjusted closes. The analysis relies on the provider’s adjustment factors.

ETF codes are preserved as strings, dates are normalized to ISO format, and market fields are converted to numeric types. Rows without usable dates or closes are removed. Duplicate keys, incomplete observations, and invalid OHLC values are checked explicitly rather than silently repaired.

| SQLite table | Contents | Natural key |
| --- | --- | --- |
| `etf_info` | ETF code, name, category, role | `etf_code` |
| `etf_price` | Date, ETF identity, OHLC, volume, amount, source, adjustment | `(etf_code, date)` |

Natural-key uniqueness and data completeness are validated in SQL and Python rather than enforced by database-level constraints.

I wrote SQL queries to check historical coverage, duplicate observations, price validity, daily returns, and benchmark alignment. For example, the following window expression retrieves the previous close independently for each ETF:

```sql
LAG(close) OVER (
    PARTITION BY etf_code
    ORDER BY date
) AS prev_close
```

A subsequent CTE calculates daily simple returns. An inner join aligns each non-benchmark ETF's return dates with the CSI 300 ETF (`510300`). The accepted dataset contains 836 price observations and 835 daily returns per ETF, with no duplicate ETF-date groups and complete benchmark-aligned return histories.

See [data acquisition](scripts/data_fetcher.py) and the [SQL and data validation notebook](notebooks/01_data_collection.ipynb).

## Quantitative methodology

I established the conventions for the seven financial metrics and worked through their calculations in Python, using manual notebook examples to check the results. The analysis uses daily simple returns, 252 trading days per year, a fixed annual risk-free rate of 2%, and the CSI 300 ETF (`510300`) as its benchmark.

| Metric | Calculation / interpretation |
| --- | --- |
| Cumulative return | Final price divided by initial price, minus one |
| Annualized return | Geometric annual growth using the number of observed trading intervals |
| Annualized volatility | Sample standard deviation of daily returns multiplied by the square root of 252 |
| Maximum drawdown | Worst percentage decline from a running historical peak, reported as a nonpositive value |
| Sharpe ratio | Geometric annualized return minus 2%, divided by annualized volatility |
| Beta | Sample covariance with benchmark returns divided by benchmark return variance |
| Annualized excess return | Difference between the annualized returns of the asset and the benchmark, in percentage points |

The analytical notebook requires a complete, positive, finite 836 × 10 price matrix and an aligned 835 × 10 return matrix. Beta returns `NaN` for a constant benchmark. Sharpe returns `NaN` when volatility is zero.

See [metric implementation](scripts/metrics.py), [financial formulas](docs/methodology/metric_formulas.md), and [manual metric checks](notebooks/manual_metric_check.ipynb).

![Annualized risk-return profile](output/charts/risk_return_scatter.png)

The historical risk–return profile places the ten ETFs on the same annualized scale. For example, the CSI 300 ETF returned 8.43% annualized at 14.77% volatility, while the communications ETF `515050` returned 63.78% at 36.82% volatility over this sample.

## Risk classification and client suitability

I designed the risk classification framework around two measures: annualized volatility and absolute maximum drawdown. Each measure receives a component rating from R1 to R5. The higher rating determines the final product rating.

| Rating | Annualized volatility | Drawdown magnitude | Observed ETFs |
| --- | --- | --- | ---: |
| R1 | 0% to &lt;5% | 0% to &lt;5% | 0 |
| R2 | 5% to &lt;10% | 5% to &lt;10% | 0 |
| R3 | 10% to &lt;20% | 10% to &lt;20% | 3 |
| R4 | 20% to 30%, inclusive | 20% to 35%, inclusive | 1 |
| R5 | >30% | >35% to 100% | 6 |

For example, healthcare ETF `512010` had 23.42% annualized volatility and a maximum drawdown of −42.51%. Its volatility rating was R4, but its drawdown raised the final rating to R5. The workbook records which measure determines each final rating.

The mock-client framework defines five risk tolerance levels: C1 (Conservative), C2 (Steady), C3 (Balanced), C4 (Growth), and C5 (Aggressive). Under the product-mismatch rule, a client at level Ck can hold products rated R1 through Rk.

The screening engine applies three independent rules:

| Rule | Alert condition |
| --- | --- |
| Product–client risk mismatch | An active holding's product rating exceeds the client's risk ceiling |
| Single-ETF concentration | An individual holding exceeds 40% of the portfolio |
| High-risk exposure | Combined R4 and R5 holdings exceed 30% of the portfolio |

Exactly 40% or 30%, respectively, does not trigger a concentration alert. The engine validates weight totals and input domains, accounts for floating-point boundary effects, and allows multiple rules to trigger simultaneously. Portfolio-level exposure alerts are counted once per client, even when shown across multiple workbook rows.

### Core Python Implementation

I implemented seven screening functions and a helper for floating-point comparisons in the [Python suitability module](scripts/suitability.py). Later review tightened numeric input validation and boundary handling.

| Function | Role in the screening process |
| --- | --- |
| [`_snap_to_boundary`](scripts/suitability.py#L17) | Snap a value within an absolute tolerance of `1e-12` to the exact cutoff before comparing it. |
| [`classify_volatility`](scripts/suitability.py#L35) | Map annualized volatility to an integer risk level from 1 to 5. |
| [`classify_drawdown`](scripts/suitability.py#L80) | Validate the drawdown and classify the magnitude of the peak-to-trough loss. |
| [`classify_etf_risk`](scripts/suitability.py#L129) | Take the higher component rating as the ETF’s final risk level. |
| [`parse_client_risk_level`](scripts/suitability.py#L148) | Validate a client label such as `C4` and return its integer product-risk ceiling. |
| [`check_risk_mismatch`](scripts/suitability.py#L178) | Compare the product rating with the client ceiling and flag an excess. |
| [`check_single_concentration`](scripts/suitability.py#L209) | Validate one holding’s weight and flag an allocation above 40%. |
| [`check_high_risk_concentration`](scripts/suitability.py#L241) | Check the complete portfolio and flag combined R4/R5 weight above 30%. |

The [decision block in `classify_volatility()`](scripts/suitability.py#L63-L77) shows how the rating boundaries work in code. Exactly 20% enters R4, exactly 30% stays in R4, and a value above the upper cutoff after the tolerance check enters R5. The final ETF calculation compares this rating with the drawdown rating.

```python
    volatility = _snap_to_boundary(
        volatility,
        [0.05, 0.10, 0.20, 0.30]
    )

    if volatility < 0.05:
        return 1
    elif volatility < 0.10:
        return 2
    elif volatility < 0.20:
        return 3
    elif volatility <= 0.30:
        return 4
    else:
        return 5
```

See the [risk and portfolio methodology](docs/methodology/stage3b_design_decisions.md) for the boundary conventions.

## Client portfolio analysis

Portfolio daily returns are calculated as the weighted sum of constituent daily returns. NAV starts at 1.0 and compounds these returns over time. A separate weighted product-risk score summarizes the mix of ETF ratings without assigning a new R-class to the portfolio.

| Mock client | Risk profile | R4/R5 exposure | Mismatch alerts | Single-ETF alerts | High-risk exposure alerts | Total alerts |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Client A | C2 | 25% | 3 | 0 | 0 | 3 |
| Client B | C4 | 100% | 2 | 1 | 1 | 4 |
| Client C | C5 | 100% | 0 | 0 | 1 | 1 |

![Holding risk ratings versus client ceilings](output/charts/client_holdings_vs_ceiling.png)

Client C illustrates why product eligibility alone is insufficient. All its ETFs meet the C5 product-risk ceiling, but the entire portfolio is invested in high-risk products. Client A has the opposite pattern: its aggregate high-risk exposure is below the threshold, yet all three active holdings exceed its individual risk ceiling.

## Historical portfolio backtesting

Three predefined allocations are compared with the CSI 300 ETF over the same historical trading dates. Each model starts with NAV of 1.0 and maintains constant daily weights, implying daily rebalancing. The calculation excludes transaction costs, taxes, cash holdings, financing, and execution constraints.

| Model | Allocation by ETF code |
| --- | --- |
| Conservative | 510880: 50%; 510300: 30%; 512800: 20% |
| Balanced | 510300: 40%; 510500: 30%; 512010: 30% |
| Aggressive | 588000: 30%; 512480: 30%; 515050: 20%; 159915: 20% |

| Model | Cumulative return | Annualized return | Volatility | Max drawdown | Sharpe | Beta |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Conservative | 28.31% | 7.81% | 10.89% | −11.20% | 0.534 | 0.592 |
| Balanced | 14.05% | 4.05% | 17.83% | −28.19% | 0.115 | 1.128 |
| Aggressive | 175.15% | 35.72% | 31.95% | −40.28% | 1.055 | 1.663 |

![Historical model portfolio NAV](output/charts/portfolio_nav_curve.png)

The Aggressive model had both the highest historical return and the deepest drawdown. Balanced returned less than Conservative despite higher volatility. These results show how different allocations behaved in this particular sample; they do not establish that any model is optimal or likely to outperform in the future.

See [portfolio implementation](scripts/portfolio.py) and [backtest methodology](docs/methodology/stage5_model_portfolios.md).

## Analytical outputs

The [Excel report](output/excel/ETF_Suitability_Output.xlsx) organizes the results into six worksheets:

| Worksheet | Contents |
| --- | --- |
| ETF Pool | Product identities, categories, and roles |
| Risk Metrics | Seven metrics for ten ETFs and three client portfolios |
| Risk Classification | Component ratings, final ratings, and rating drivers |
| Client Suitability | Five client risk profiles and eligible product levels |
| Suitability Flags | Holding-level and portfolio-level alerts, reasons, and exposure |
| Portfolio Backtest | Historical metrics for the three model allocations |

Additional figures: [Maximum drawdown](output/charts/max_drawdown_bar.png) and [ETF risk rating distribution](output/charts/risk_level_distribution.png). The [analysis notebook](notebooks/02_analysis_and_output.ipynb) connects the financial calculations, portfolio analysis, and report generation.

## Interactive Streamlit application

The interactive application is deployed on Streamlit Community Cloud.

The application lets a user select a mock client and transfer weight from an existing ETF holding to another ETF in the universe. Each scenario starts from the original portfolio. Transfers use integer basis points internally, preserve exactly 100% total weight, and cannot exceed the source holding.

The application calls the same suitability evaluator used in the historical analysis. Alerts are compared by their logical identities and grouped into **Newly Triggered**, **Resolved**, and **Unchanged**, with explanations based on the relevant weights, ratings, and thresholds.

For example, Client B (C4) can transfer 20 percentage points from communications ETF `515050` (R5) to `588000` (R5). The total number of alerts stays at four, but the mismatch for `515050` is resolved and a new mismatch appears for `588000`. Comparing alert counts alone would miss this change.

The application checks the analytical snapshot's integrity and client identities before enabling screening. Reset restores the baseline, and invalid snapshots stop screening without exposing internal file paths. The what-if analysis evaluates rule-based alerts; it does not recalculate historical portfolio performance after each transfer.

See [Streamlit entrypoint](web/app.py) and [scenario engine](scripts/scenario.py).

![Interactive ETF suitability screening application](docs/images/streamlit_demo.png)

*Interactive allocation scenario: transferring 20 percentage points between two ETFs for Client B.*

[View the complete application walkthrough (PDF)](docs/streamlit_demo.pdf)

## Validation and testing

| Validation | Accepted result |
| --- | --- |
| Core analytical regression suite | 348/348 passed |
| Application and scenario suite | 66/66 passed |
| Independent allocation-transfer verification | 2,790/2,790 matched across 90 client-specific directions |
| Independent model backtest reconstruction | Maximum absolute metric difference: 6.44 × 10⁻¹⁵ |
| Runtime | Clean non-Conda Python 3.11.18 environment verified |
| Browser checks | Desktop and narrow-screen layouts verified |

The 414 distinct automated test cases passed without failures or skips. The allocation-transfer verification is separate from the pytest count. It covers every allocation reachable through the slider’s one-percentage-point steps. Independent checks also cover boundary conditions, baseline alerts, and consistency of protected financial outputs.

The project was originally developed and validated in a private repository, where its complete development history and internal validation records are preserved. This public repository is a curated release of the original project, with a separate Git history. See the [test suites](tests/), [development summary](docs/development_summary.md), and [technical validation record](docs/final_acceptance.md).

## Running the project

The original Eastmoney price database and historical CSVs acquired through AKShare are omitted from this distribution. Readers with appropriate data access can use the acquisition workflow in a separate working copy to prepare a local database. Fresh observations may differ from the accepted snapshot. See [data sources and reproducibility](docs/data_sources.md).

### Run the interactive application

From the repository root, using Python 3.11 on macOS or Linux:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r web/requirements.txt
python -m streamlit run web/app.py
```

The application requires the registered workbook, project configuration, and supporting modules. It does not require the historical SQLite database, live market-data access, or an API key.

### Reproduce the historical analysis

```bash
conda env create -f environment.yml
conda activate etf-env
python scripts/check_environment.py
jupyter lab notebooks/02_analysis_and_output.ipynb
```

Select the `etf-env` kernel and run the notebook using the accepted SQLite database, input workbooks, and configuration. The notebook writes candidate outputs under `output/stage5_candidate/` and refuses occupied destinations. It does not automatically replace or register the published workbook.

To regenerate the four workbook-based figures, keep the registered workbook, original client holdings, and project configuration in place and run

```bash
python scripts/generate_charts.py
```

For fresh historical data collection, run `python scripts/data_fetcher.py` only in a separate working copy. This operation can replace the stored SQLite tables, and a partial collection may not satisfy the full analytical input contract. Running every cell of the collection notebook also invokes data acquisition.

### Run the tests

```bash
# Core analytics: etf-env
python -m pip install -r requirements-dev.txt
python -m pytest -ra -p no:cacheprovider \
  tests/test_metrics.py tests/test_portfolio.py tests/test_suitability.py \
  tests/test_visualization.py \
  tests/test_stage5_integration.py::test_active_workbook_matches_registered_snapshot \
  --deselect=tests/test_metrics.py::test_stored_benchmark_self_comparison

# Application tests: Python 3.11 with web requirements installed
python -m pip install -r requirements-dev.txt
python -m pytest -ra -p no:cacheprovider tests/test_scenario.py tests/test_app.py
```

These commands passed 337 analytical tests and all 66 application and scenario tests using the distributed files. The original 414-case run also covered 11 cases that require the historical database, including an archive comparison that requires the original numerical references.

## Limitations and data sources

- The selected ten A-share ETFs are not representative of every fund or asset class. Risk ratings and screening thresholds are project-defined analytical rules, not regulatory suitability determinations.
- The analysis is retrospective. Fixed allocations, implicit daily rebalancing, and omitted trading costs limit the interpretation of backtest results.
- The risk-free rate is fixed at 2%. Historical metrics depend on the sample period and the data provider's adjustment methodology.
- Reproduction against stored prices is distinct from obtaining identical fresh data from a third-party service. Re-serialized workbooks may also differ at the byte level.
- Market data was obtained through AKShare from Eastmoney. Software licensing does not establish permission to redistribute historical prices or derived financial artifacts.

This is a personal analytical project for educational and portfolio purposes, not investment advice or a production compliance system.

## Development Note

I designed and developed this project drawing on my Information Systems training and my securities and wealth management experience at Orient Securities. I selected the ETF universe, mock-client portfolios, and historical data source, established the data processing and quantitative methodology, and wrote SQL queries for historical data validation and benchmark alignment. I implemented the original Python functions for ETF risk classification and suitability screening, worked through the seven financial metrics in Python, and checked the calculations against manual notebook examples. I also defined the model portfolio allocations and backtesting assumptions.

I used AI-assisted development tools for implementation, debugging, testing, and code review, particularly for the Streamlit interface and supporting engineering components.
