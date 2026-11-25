# Core platform (`trader`)

Suppose yesterday's closing prices would have put a stock at the top of your ranking. Could a portfolio have traded on that ranking, and what would it have earned? To answer, you need the time at which the closing price became available, the position the strategy requested, the price and quantity of any fill, and the cash and holdings that survived the trade. The core package supplies the market-data, decision, execution and accounting contracts that connect those facts. The researcher chooses which rule to test and what comparison would count as evidence for it.

## Core concepts

### The information available for a decision

A price bar has a time label and a time at which its interval is complete. Under the completed-bar clock, a one-minute bar labelled 12:00 at the start of its interval is available at 12:01. Its close cannot be an input to a decision at 12:00. A latest-first window puts the most recent available observation first. An indicator needing five observations may still be warming up after the run has started.

`StrategyContext` carries the information cutoff (`as_of_ts`), eligible symbols, asset class, timeframe, historical windows, and the account visible to the decision. A per-symbol strategy can make decisions for several stocks against the same account. A universe strategy can evaluate its supplied cross-section together. A training label has its own availability time. Knowing the end of the replay gives the researcher access to outcomes that the strategy could not yet observe.

### Proposal, fill and return

`Strategy.evaluate(context)` returns a `StrategyOutput`. Its four fields can represent a price-derived signal, a model observation or diagnostic even when no order is proposed. The host validates the complete output before handing proposals to risk. An admitted order can still fail to fill. It is the fill quantity and price, together with the account's charges, that establish exposure and its cost. A target of ten shares earns exposure through the shares actually held.

This distinction matters when two versions of a rule both finish with no trades. One may have produced zero proposals. The other may have proposed a purchase that risk refused. Inspect the evidence coverage for the run before interpreting missing order rows. With order recording disabled, an empty order table cannot distinguish those histories. Where records were retained, use the run and cycle identities to read the signal, proposal or risk decision and execution together.

## Architecture

The caller composes a strategy and a risk manager. `BacktestRunner` supplies the historical clock, loads the requested bars or an injected retained data snapshot, seeds the account and constructs an internal broker under the chosen assumptions. At each eligible timestamp the host builds a bounded context. The strategy has one method for returning its decision.

<!-- verified: source-excerpt ../../strategies/decision.py -->
```python
def evaluate(self, context: StrategyContext) -> "StrategyOutput":
    """Return candidate intents and bounded producer evidence."""
```

That return transfers a decision to the host. The strategy has the information for this decision and no broker handle in its context. The cycle coordinates risk evaluation and submission. The broker supplies execution outcomes, the portfolio accounts for fills and the event store retains the configured evidence. For a paper session `TraderService` uses the same strategy boundary with different market-data and broker adapters. An outstanding order at an external broker is an obligation to investigate even if a local service has stopped.

A replay has two useful endings. The in-memory result contains the computed account, trades and performance summary. A later process needs evidence that the run was durably completed. For a retained SQL run, `load_backtest_completion(store, run_id)` rereads its successful lifecycle and checks the required committed evidence prefix. A queue accepting a write is insufficient for that check. A failed completion read calls for investigation of that run's stored evidence before using it as a completed comparison.

## Functions

| Question | Public entry point | What to inspect |
| --- | --- | --- |
| What settings am I comparing? | `load_yaml_config` and `build_config` | Load the mapping and obtain normalized settings. Compose the actual strategy and risk instances separately. Keep their parameters alongside symbols, dates and data assumptions. |
| What could the strategy observe? | `StrategyContext.read` and `StrategyContext.require_available` | Read within the materialised scope and cutoff. Check the maturity of a supplied outcome before using it. |
| What did the rule propose? | `Strategy.evaluate` and `StrategyOutput` | Inspect proposed orders, signal evidence, typed observations and diagnostics before reasoning about risk or fills. |
| Which constraints were applied? | `RiskPipeline.evaluate` | Follow proposals through the configured managers. Check rejections and transformations against the evidence retained for that run. |
| What happened to the account? | `BacktestRunner.run` | Obtain the `BacktestResult`. Examine the equity path, actual trades and holdings in the context of transaction costs, initial capital and fill assumptions. |
| Can another researcher reopen the result? | `export_backtest_result_json`, `export_backtest_equity_curve_csv`, `export_backtest_trades_csv` and `load_backtest_completion` | Match the export to the exact run. A header-only trades CSV can be a valid outcome. The completion read answers the separate question of durable evidence. |

For a sensitivity check, keep the input window, account seed and strategy parameters fixed while changing the fill or cost assumption you want to investigate. If the apparent advantage disappears, the two recorded account paths tell you which assumption the result depends on. The core supplies the mechanics and evidence for that comparison. Deciding whether the evidence warrants using the rule belongs to the wider research workflow.

The [generated API reference](api.md) gives the calling contracts for the data, strategy, risk, broker, account and replay interfaces.
