# Technical validation record

## A. Original accepted project results

The original private project was accepted at commit `4ad0685f6ce2c29abfc99cb9f68dda364b5c4a8d`. Its analytical inputs included ten ETFs, 8,360 stored historical observations, three simulated client portfolios and three predefined model portfolios. The following measurements describe that project with its original database and historical reference files.

| Verification | Recorded result |
|---|---:|
| Analytical regression tests (V1) | 348 passed |
| Scenario and application tests (V2) | 66 passed |
| Distinct pytest cases | 414 passed, zero failures or skips |
| Independent allocation oracle | 2,790 matched, zero mismatches |
| Client-specific transfer directions | 90 |
| Independent backtest reconstruction | Maximum absolute metric difference 6.44 × 10⁻¹⁵ |

The analytical suite checked seven measures against worked examples, benchmark identities and previously established numerical results. Portfolio tests checked the opening NAV, date indexes, weight totals and all constituent returns used on each trading day. A separate reconstruction used stored closes to calculate scalar weighted returns, compound NAV and recompute the model metrics. Comparing the complete path catches errors that might cancel by the final day. The largest observed metric difference was within the historical absolute tolerance of `1e-12`.

The five original worksheet XML parts and the style definitions formed a compatibility reference for adding the Portfolio Backtest sheet. The historical acceptance verified the six-sheet export and the NAV figure, and recorded the bytes of the released workbook and charts. The original four figures are available in PNG and SVG. The fifth is the historical model and benchmark NAV chart, delivered as a PNG. Regenerating a workbook can change its ZIP metadata even if each financial cell agrees. The runtime authenticates the complete workbook before interpreting its contents.

The independent scenario evaluator checked 2,700 nonzero transfers and a zero transfer in each of 90 directions. Its comparisons included holdings, exposure, financial flags and alert identities. Those cases are separate from the 414 pytest cases. Border tests checked exact and neighboring concentration values, including split high-risk weights. Browser tests covered desktop and narrow layouts. Controlled failures included missing, altered and older workbook snapshots and a configuration with an incompatible analysis period. The original clean runtime used non-Conda CPython 3.11.18.

## B. Independent validation of the curated distribution

Validation ran from a separate directory containing the distributed files. The original price database, full daily reference tables and private numerical reports were absent. Tests used the genuine older fixture and the exact six-sheet snapshot. All seven test modules were retained in their original form. Collection of the complete V1 suite found 348 cases. The commands in the [README](../README.md#run-the-tests) exercised the following independently runnable selections.

| Selection | Executed | Passed | Failed | Skipped |
|---|---:|---:|---:|---:|
| V1 analytics and workbook registration | 337 | 337 | 0 | 0 |
| V2 scenario and Streamlit application | 66 | 66 | 0 | 0 |
| Total distinct cases run here | 403 | 403 | 0 | 0 |

The V1 command collected 338 cases and explicitly deselected the stored-benchmark self-comparison, which reads the historical database. Ten other cases belong to the Stage 5 notebook replay and were outside that selection. They cover archived series, the aggressive model’s equality with client C003, independent model reconstruction, benchmark date mismatches, workbook compatibility, chart data and export, repeated serialization, candidate destination protection, and two invalid-export cases. Each needs the replay fixture, which reads the historical database. The archived-results test also reads the original Stage 3B metric and daily portfolio comparisons. The active workbook registration test from the same module ran successfully. The V1 session emitted one dependency deprecation warning.

Both test environments used Python 3.11.15, pytest 9.2.0, pandas 3.0.3, NumPy 2.4.6, openpyxl 3.1.5 and PyYAML 6.0.3. The V1 chart tests used Matplotlib 3.11.0 and temporary export destinations. V2 ran all 56 scenario cases and all ten application cases with Streamlit 1.67.0. The independent historical oracle was not rerun. Its recorded count appears only in section A.

The application also started from the release root on loopback using CPython 3.11.18 and the five pinned web dependencies. In Chrome, client B began with four alerts. Moving all 20 percentage points from the communications ETF to the benchmark cleared one mismatch. Redirecting the same transfer to the other R5 ETF created one mismatch, resolved one and left three unchanged. Reset restored the original selectors and zero transfer. The muted plum header, summary surface and 390-pixel layout matched the accepted presentation. The browser requested no external HTTP resources during this check. The application tests also checked the other two client baselines and controlled failure messages.

SHA-256 comparison verified the registered workbook (`5cb3ef113b65e9dce8b66e6bb95ce59b834e3900f80bd0b29d062284a65d83ae`), its historical fixture (`fb5527052e902e3941ede15985ba2e3e010e990f9f5f3290676bf5a33f41905c`) and all nine financial chart files against the accepted originals. The source modules, seven test modules, environment specifications, runtime theme and financial configuration also matched. All notebook code and Markdown cells retained their source, order and IDs. Selected saved outputs containing historical prices, daily paths or local machine information were removed. Historical whole-notebook hashes therefore apply only to the private originals.

These results establish coverage for the distributed inputs. Independent recomputation of the original price-based results requires access to the accepted observations and references. The software license and the permissions applicable to financial material are described separately in [data sources and reproducibility](data_sources.md).
