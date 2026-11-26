# Data sources and reproducibility

## Historical observations

The project uses AKShare’s `fund_etf_hist_em` interface to access Eastmoney’s daily historical ETF quotations. The configuration requests backward-adjusted prices (`hfq`) for ten A-share ETFs from January 1, 2023 through June 18, 2026. The first observed trading date was January 3, 2023; the last was June 18, 2026. Each fund had 836 observations. The first daily simple return is dated January 4 because it requires two consecutive closes. Provider adjustment factors are part of the historical measurement. [AKShare fund interface documentation](https://akshare.akfamily.xyz/data/fund/fund_public.html) · [Project configuration](../config/project_config.yaml)

The owner selected the ETF universe and constructed three fictional client portfolios. Their identifiers, risk profiles and holdings are simulated. Historical analyses use the CSI 300 ETF (`510300`) as the benchmark, 252 trading days per year and a fixed 2% annual risk-free rate. The model portfolios assume fixed daily weights and exclude transaction costs and taxes. [Model assumptions](methodology/stage5_model_portfolios.md)

## Preparing local inputs

The original SQLite price database, per-fund quotation CSVs and full daily portfolio reference tables are omitted from this distribution. The interactive application uses the registered six-sheet analytical workbook and can operate without a local price history.

Readers whose access terms permit the intended use can prepare a local database in a separate working copy. Create the analytical environment from `environment.yml`, activate `etf-env`, review the universe and dates, and run `python scripts/data_fetcher.py` from the repository root. The script writes cleaned CSVs to `data/raw/` and replaces the SQLite tables at `data/db/etf_prices.db`. Check coverage, uniqueness, validity and benchmark date alignment with the collection notebook’s SQL section. Executing its earlier acquisition cells also requests data. [Acquisition implementation](../scripts/data_fetcher.py) · [SQL notebook](../notebooks/01_data_collection.ipynb)

A fresh download can differ in coverage, adjustments or individual observations. Matching dates and dimensions does not prove that prices, metrics, flags or workbook bytes match the accepted snapshot. Exact historical regression additionally requires the original daily and numerical references. The available test coverage is recorded in [final acceptance](final_acceptance.md).

## Terms of use

This is a non-commercial educational and technical portfolio project. The MIT license applies to original project software. Third-party quotation data remains subject to the applicable provider and exchange terms. Attribution identifies the source; it does not confer rights to copy, redistribute or publicly display quotations or derived material. Reuse of a workbook, a financial figure or a hosted presentation requires a basis appropriate to that use. [Eastmoney service agreement, section VI](https://about.eastmoney.com/home/protocol) · [Eastmoney legal statement, sections VIII and X](https://about.eastmoney.com/home/disclaimer)
