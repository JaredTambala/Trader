# Standard implementations (`trader_standard`)

A research question often depends on one specific definition. Did the short moving average *cross* the long one on this bar, or was it simply higher? The distinction changes when a rule can enter a position. This package supplies maintained implementations of the core interfaces so that a researcher can hold a signal definition fixed while changing the policy, risk limit or account assumptions around it.

## Core concepts

### From a measurement to a position

Consider a stock whose four most recent closes, from newest to oldest, are 12, 10, 10 and 11. The last two prices average 11 and the last three average 32/3. One observation earlier those averages were 10 and 31/3. The shorter average moved from below the longer average to above it. `SmaCrossoverSignal` returns a positive observation on this crossing. A signal-based entry policy can use that value when it sees a flat account.

The indicator supplied a measurement. The signal assigned a meaning to the change in measurements. The policy used the signal and a snapshot of the position to decide whether to seek exposure. The strategy still needs a target quantity and the actual holding before it can propose an order. Risk and broker execution determine how that proposal affects the account.

A maintained factory fixes several of these choices together. For example, `build_trend_following_strategy` composes EMA and MACD crossovers with entry and exit policies. Either positive signal can trigger entry. Running that factory after inspecting an SMA example measures the factory's actual rule. Record the chosen factory, parameters and lookback when interpreting a result.

### Absolute targets and shared holdings

For a cross-sectional idea the useful output may be a score for every stock, followed by a desired allocation. `ranked_session_return` produces scores from completed session inputs. `weighted_score_sum` combines compatible inputs. `CappedAllocationPolicy` selects eligible positive scores, caps allocations and leaves the residual in cash. A score and a portfolio weight answer different questions. Converting a weight into shares requires prices and an explicit sizing decision.

Two ideas can also request shares in the same stock. A target of six shares in an account already holding four calls for a two-share change. Counting all six as newly acquired exposure would misstate both turnover and costs. `TargetRebalanceStrategy` accepts contributions expressed as absolute share targets and nets them against the actual positions. Pending symbols and the supplied mandate can prevent a new order.

## Architecture

During replay the core host materialises the completed historical windows and account state. Maintained signal code receives those windows. A `LongFlatSignalStrategy` evaluates its configured signals, constructs a `StrategySnapshot` and applies its entry, exit and optional stop policies. A trailing stop can retain a per-symbol high-water mark within the strategy instance. Construct a fresh strategy for an independent trial so this state begins with that trial's account.

The target-book path uses the same host contract. Its adapter builds the input to the target producer from the decision time, visible holdings and price windows supplied by core.

<!-- verified: source-excerpt ../../strategies/target_rebalance.py -->
```python
account = context.account or PortfolioState({}, 0.0)
target_context = TargetContext(context.as_of_ts, account, context.windows)
contributions = self._producer(target_context)
```

A producer can return `None` when a target cannot be formed. The adapter records that result and emits no orders. An available empty collection instead requests zero holdings across the declared securities. For an available book the adapter nets contributions and checks pending symbols. By default any mandate breach vetoes the book. An explicit position-cap policy can reduce a requested holding, then rechecks the complete book against the mandate. Only the permitted holdings can generate orders. The host can take the completed plan for persistence. The account will reflect only what later passed risk and filled. Reading plan, admission and fills in that order lets a researcher distinguish a sizing decision from an execution outcome.

The maintained catalogue provides a second way to construct a strategy or risk manager. A profile identifies a supported implementation and version with declared parameters. The catalogue normalises parameters and validates the profile's supported inputs before constructing the object. The running strategy receives bounded values from core regardless of how the caller built it.

## Functions

| Task | Public entry point | Result or boundary |
| --- | --- | --- |
| Test the meaning of a signal | `SmaIndicator`, `SmaCrossoverSignal.evaluate` | Evaluate a completed bar window. Inspect the scalar and indicator observations from that evaluation and supply sufficient history for the crossing. |
| Construct a maintained rule | `build_trend_following_strategy`, `build_mean_reversion_strategy`, `build_pairs_mean_reversion_strategy` | Each factory returns a configured strategy that can be injected into core. Record the parameters and keep the account and risk settings explicit. |
| Select an implementation by profile | `maintained_catalogue`, `Catalogue.normalize_parameters`, `Catalogue.build_strategy`, `Catalogue.build_risk_manager` | Resolve the profile and version, supply its declared parameters and inspect validation failures before execution. |
| Turn scores into desired allocations | `ranked_session_return`, `weighted_score_sum`, `CappedAllocationPolicy.allocate` | Inspect the complete score inputs, selected instruments, capped weights and residual cash. Incompatible score histories or infeasible requirements can prevent a usable allocation. |
| Take a target book into a replay | `TargetRebalanceStrategy.evaluate` | Net share targets against the account. Reopen the retained plan, risk evidence and fills to explain the difference between desired and realised exposure. |
| Test an admission constraint | `MaxGrossExposureRiskManager`, `MaxPositionUsdPerSymbolRiskManager` | Compose the chosen limit through core risk. A rejected proposal is evidence about that policy and account, even when the strategy's signal is unchanged. |

The [generated API reference](api.md) covers the maintained components and their callable interfaces.
