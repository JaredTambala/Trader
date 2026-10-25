# Research notebooks

These independent studies use Trader to read retained market data and, where needed, execute funded backtests.
The research question, features, model and interpretation are visible in each notebook. Each notebook has its own execution; studies that consume a retained result declare that file as an input.

| Notebook | Question | Execution |
| --- | --- | --- |
| [Session returns](session_return_research.ipynb) | Does the morning return help predict the closing half-hour? | Read-only observations, rolling regression and forecast comparisons. |
| [Continuation](continuation_research.ipynb) | Does a five-session directional rule improve on passive exposure? | Separate long/cash account comparisons for SPY and QQQ. |
| [Shock responses](shock_response_research.ipynb) | Do large hourly moves continue or reverse, conditional on volume? | Read-only event study with matched controls and uncertainty estimates. |
| [Factor residuals](factor_residual_research.ipynb) | Do stock moves unexplained by market and sector exposures predict correction? | Fitted residual forecasts and three constrained long/short accounts. |
| [Sector allocation](allocation_research.ipynb) | Does covariance modelling reduce realised portfolio risk? | Four long-only sector-ETF account comparisons. |
| [Pairs portfolio](pairs_research.ipynb) | Do declared same-sector price relationships converge? | Relationship plots, frozen-fit 1/3/5-session responses, statistical-admission comparisons and individual/shared funded accounts. |
| [Cross-sectional momentum](cross_sectional_momentum_research.ipynb) | Do lagged relative winners outperform peers? | Weekly top-third portfolios, stock/sector/holding-period attribution and paired forward-return uncertainty against full-cohort baselines. |
| [Fixed-forecast allocation](fixed_forecast_allocation_research.ipynb) | How do allocation and costs change the use of identical forecasts? | Three constrained accounts consuming an explicit retained factor-result file. |
| [Predictive signal decay](signal_decay_research.ipynb) | Is predictive persistence strong enough to justify dynamic allocation? | Development-only horizon estimates and an explicit admission/no-go decision using retained factor and static-allocation results. |

## Exploratory review — 25 October 2026

This closes the first exploratory pass with a decision for each idea. **Reject** means stop advancing the tested
candidate on current evidence; it does not establish that an entire model family cannot work. **Unresolved** means
sampling or attribution prevents a defensible answer. **Worth further investigation** identifies a specific result
that merits a frozen follow-up. These are research dispositions, not claims that the original programme's full
specifications or robustness requirements have been completed.

Each notebook ends with its evidence, limitations, next action and exact retained-result identity. The reviews are
dated snapshots; rerunning a notebook requires reviewing its conclusion against the new results.

| Idea | Disposition | Evidence and action |
| --- | --- | --- |
| Session momentum | Reject current specification | Both SPY and QQQ regressions have worse forecast error than the mean baseline. Stop trading development for this specification. |
| Single-asset continuation | Reject current policy | SPY and QQQ active returns trail their passive-fraction comparisons. Retain the result; no automatic parameter search. |
| Conditional shock response | Unresolved | Small activity groups prevent informative uncertainty estimates. Extend history with event definitions fixed. |
| Pairs portfolio | Reject current shared policy | Both usable-fit shared accounts lose after costs; the original screen has no trades. Retain all candidates rather than select retrospective winners. |
| Factor-residual reversal | Unresolved | Positive residual-account returns coexist with near-zero rank information. Attribute returns and quantify forecast uncertainty before extending the model. |
| Allocation and estimation | Worth further investigation for risk reduction; forecast allocator advantage unresolved | Minimum variance reduces observed volatility from 9.76% to about 8.25%, with lower returns and more turnover. Fixed-forecast optimisation has not established an advantage over simple allocation. |
| Cross-sectional momentum | Reject primary weekly-selection claim | Primary selected stocks underperform peers on complete weekly outcomes despite positive account returns from longer-held positions. |
| Dynamic allocation | Reject extension for the current signal | Predictive-decay intervals include zero. Preliminary assessment is complete; the dynamic controller remains unimplemented. |

The strongest bounded follow-up is the sector-allocation risk comparison on additional fixed periods. Shock research
needs more observations; factor research needs an explanation of its existing profits. None of these dispositions
requires a new trading implementation now. Raw-price, retrospective-universe and assumed-borrowing limitations remain
where declared by each notebook. A completed negative exploratory result is useful evidence.

## Run a study

From the repository root, install dependencies with `uv sync --group docs --group notebooks`, then open this directory
with `uv run --group docs --group notebooks jupyter lab notebooks/research`. Select the repository Python kernel,
review the parameter cell and run cells in order. Repository-root discovery also supports starting a kernel from this
directory. Each notebook requires its declared retained dataset and calendar; missing data is reported explicitly.

For VS Code, follow [research notebook environment setup](../../docs/environment.md#research-notebooks-in-vs-code).
The kernel needs `TRADER_RESEARCH_DSN`. Account notebooks also require permission to create their evidence schemas.
Credentials belong in the ignored environment configuration, never in committed cells or outputs.

The [research tutorial](../../src/trader_research/docs/tutorial.md) explains dataset identities, calculation and account
semantics, output interpretation and the controlled execution checks for each study.

## Source and results

The pairs and cross-sectional momentum notebooks retain reviewed executed tables and charts in the repository so readers
can inspect the completed studies without rerunning them. Other notebooks normally commit source without local outputs.
Keep exported evidence and additional executions under `artifacts/`; backtests retain account evidence in their printed
PostgreSQL schemas. Review retained outputs for credentials before committing. Moving a notebook does not move or delete
its existing result artifacts.

These notebooks are repository research examples and are not distributed in the Python wheel. Package API tutorial
notebooks remain with their owning package documentation. Reusable production helpers belong in their owning Python
package; experiment-specific calculations stay here until reuse warrants extraction.

The `tests/cross_package/documentation/test_*_notebook.py` research suites execute their respective calculations
and controlled account examples. `test_research_notebook_layout.py` checks directory discovery and notebook structure.
