# Maintained Strategy Tutorial

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

Start with the last four hourly closes of AAPL. In latest-first order they are 12, 10, 10 and 11. The two-bar average at the latest close is 11. The three-bar average is 32/3. One step earlier the short average was 10 and the long average was 31/3. The short average has just crossed above the long one. Can an entry policy use that calculation to propose a change in exposure?

## Carry a crossover into the decision

<!-- verified: doctest -->
```pycon
>>> from datetime import UTC, datetime, timedelta
>>> from trader import Bar
>>> from trader_standard import SmaIndicator, SmaCrossoverSignal, SignalThresholdEntryPolicy, StrategySnapshot
>>> close_time = datetime(2026, 1, 2, 16, tzinfo=UTC)
>>> closes = (12.0, 10.0, 10.0, 11.0)
>>> bars = tuple(Bar(close_time - timedelta(hours=index + 1), price, price, price, price,
...                  1.0, None, None) for index, price in enumerate(closes))
>>> signal = SmaCrossoverSignal(short=SmaIndicator(period=2), long=SmaIndicator(period=3))
>>> observed = signal.evaluate(bars)
>>> snapshot = StrategySnapshot("AAPL", close_time, closes[0], 0.0, None, {signal.name: observed.value})
>>> entry = SignalThresholdEntryPolicy(signal_names=(signal.name,))
>>> observed.value, entry.should_enter(snapshot)
(1.0, True)
```

The bar labels are interval starts. The newest hour closed at the decision time. The snapshot pairs the actual returned value with a flat position and the latest close. The policy consumes that same value and asks to enter. There is no order until a strategy combines this decision with a target quantity and current holdings. Risk then decides whether an emitted order may proceed. The [offline notebook](strategy_composition_tutorial.ipynb) follows the same calculation and compares it with a factory that selects different signals.

## 1. Inspect a strategy policy decision

Policies consume a `StrategySnapshot`, not adapters or database rows. This makes their decision surface easy to test.

<!-- verified: doctest -->
```pycon
>>> from datetime import UTC, datetime
>>> from trader_standard import FixedStopLossPolicy, StrategySnapshot
>>> policy = FixedStopLossPolicy(stop_loss_pct=0.10)
>>> stable = StrategySnapshot(
...     symbol="AAPL", decision_ts=datetime(2026, 1, 1, tzinfo=UTC),
...     last_price=95.0, position_qty=1.0, avg_price=100.0, signals={},
... )
>>> policy.should_exit(stable)
False
>>> breached = StrategySnapshot(
...     symbol="AAPL", decision_ts=datetime(2026, 1, 2, tzinfo=UTC),
...     last_price=89.0, position_qty=1.0, avg_price=100.0, signals={},
... )
>>> policy.should_exit(breached)
True
```

## 2. Compose a maintained strategy

A builder packages a different choice of signals with entry, exit and optional stop policies in a `LongFlatSignalStrategy`. The trend-following factory below selects EMA and MACD crossovers. It receives no SMA object from the preceding example.

<!-- verified: doctest -->
```pycon
>>> from trader_standard import build_trend_following_strategy
>>> strategy = build_trend_following_strategy(
...     symbols=("AAPL", "MSFT"),
...     asset_class="stocks",
...     timeframe="1Hour",
...     ema_fast_period=10,
...     ema_slow_period=30,
...     target_qty_when_long=2.0,
... )
>>> strategy.strategy_id
'trend_following'
>>> strategy.strategy_info.parameters["symbols"]
['AAPL', 'MSFT']
```

The builder only constructs a run-scoped `Strategy` instance. It does not open a database or submit anything. At each
eligible timestamp, `StrategyHost` materializes a bounded immutable `StrategyContext`, calls
`strategy.evaluate(context)`, validates the complete `StrategyOutput`, records its signal and indicator evidence, and
then passes candidate orders to risk and the selected broker host.

The maintained strategy therefore has the same authoring boundary as a researcher strategy:

<!-- verified: doctest -->
```pycon
>>> from datetime import UTC, datetime
>>> from trader.portfolio import PortfolioState
>>> from trader.signals import Bar
>>> from trader.strategies import StrategyContext, StrategyOutput
>>> from trader_standard import ToggleUnitStrategy
>>> strategy = ToggleUnitStrategy(symbols=("AAPL",), order_qty=1.0)
>>> context = StrategyContext(
...     datetime(2026, 1, 2, tzinfo=UTC), ("AAPL",), "stocks", "1Hour",
...     PortfolioState({}, 1_000.0),
...     {"AAPL": (Bar(datetime(2026, 1, 2, tzinfo=UTC), 10, 10, 10, 10, 1, None, None),)},
...     1,
... )
>>> result = strategy.evaluate(context)
>>> isinstance(result, StrategyOutput)
True
>>> result.orders[0]["symbol"]
'AAPL'
>>> strategy.evaluation_scope
'per_symbol'
```

The strategy sees only the closed bars, symbols, account snapshot and declared inputs in that context. It never receives
the event store, broker, mutable portfolio or replay reader. `StrategyHost` owns those collaborators and the lifecycle
identifiers used to persist the resulting cycle. This toggle example is `per_symbol`: the host evaluates one symbol at a
time. A maintained `TargetRebalanceStrategy` declares `universe_snapshot` and receives the complete synchronized
universe, so its producer can calculate a multi-asset target book in one evaluation. Both are the same `Strategy`
contract and return the same `StrategyOutput` shape.

## 3. Add risk independently

Strategy stop policies create exit intent. Runtime risk managers authorize candidate orders. Keep both layers even when
they appear to enforce related limits: they answer different questions and generate different evidence.

<!-- verified: doctest -->
```pycon
>>> from trader import RiskPipeline
>>> from trader_standard import MaxOrdersPerRunRiskManager, MaxPositionUsdPerSymbolRiskManager
>>> risk = RiskPipeline([
...     MaxOrdersPerRunRiskManager(limit=20),
...     MaxPositionUsdPerSymbolRiskManager(limit_usd=5_000.0),
... ])
>>> len(risk.managers)
2
```

## 4. Execute through core

To run the checked-in sample, follow [Run and inspect a local Python replay](../../trader/docs/tutorial.md).
Its wrapper builds a fresh trend-following strategy and no-op risk manager from `configs/reproducible_backtest.yaml`.
The objects composed above stay in this Python session. The wrapper injects its own objects into `BacktestRunner` and exports the result. `BacktestRunner` selects
the evaluation scope, loads completed bars into the host, and shares the resulting account with risk and the
deterministic backtest broker. The strategy package does not own persistence or execution.

## 5. Extend safely

Use a maintained implementation when its semantics match the idea. For a new idea, start with a pure function over
`StrategyContext` and wrap it with `strategy_from_function`, or implement `Strategy.evaluate` directly when the idea
needs state, metadata, or a reusable class. Test the pure calculation first, then test host composition and retained
evidence. Do not add event-store or broker calls to a strategy to make one experiment fit: those concerns belong to the
host and remain visible in the run evidence.

The [strategy authoring workflow](strategy_authoring.md) provides a larger Postgres example. Its research steps are
executed through the current MCP evidence boundary, not by loading arbitrary YAML code.

## 6. Inspect results and failure behavior

Inspect the core `BacktestResult`, warnings, trade ledger, assumptions, and benchmark rather than treating a strategy
object or headline return as success. Insufficient lookback, missing bars, non-finite calculations, rejected risk, and
invalid metadata are explicit failures or no-action outcomes; do not replace them with a convenient signal.

Continue with the [catalogue](catalogue.md) for available components and the [architecture](architecture.md) for the
package boundary.

## 7. Reproduce the SPY Bollinger backtest

The offline crossover showed how one scalar reaches an entry decision. This run lets you inspect the other part of a maintained signal's return value, its indicator observations. You need the specified SPY stock bars and enough earlier completed bars for the indicator window in your configured development database. The twelve DEMO fixture bars come from a different symbol and session.

The checked-in [`configs/spy_bollinger_backtest.yaml`](../../../configs/spy_bollinger_backtest.yaml) fixes the
scope to SPY equity `1Min` bars from `2023-01-03T14:30:00Z` through `2023-01-03T20:59:00Z`, uses a 20-period,
2-standard-deviation Bollinger Band signal, and enables indicator/signal/order/fill/position evidence. Run it through
the canonical runner and export the result artifacts with:

<!-- verified: integration:trader_standard tests/trader_standard/strategies/test_spy_bollinger_backtest_config.py -->
```bash
uv run python examples/run_reproducible_backtest.py \
  configs/spy_bollinger_backtest.yaml \
  --output-dir artifacts/spy_bollinger_backtest
```

The strategy emits middle, upper, and lower price overlays plus a separate bandwidth volatility series. The runner
persists the typed indicator observations alongside the Bollinger signal events; it does not recompute chart values from
the exported OHLCV result. The example spans one regular SPY session.

The complete replay uses the bars already loaded by `BacktestRunner` through its typed recent-bar reader. This keeps
the strategy's as-of and warmup behavior identical to the database path while removing per-decision historical-bar
SQL. The runner logs the number of replay reader requests and returned bars for performance qualification. The
reproducible wrapper persists the completed aggregate result as one metrics snapshot so the Console can assemble
summary metrics from the same run evidence.

The inspectable endpoint is this run's signal and associated indicator evidence: three price-band overlays and a separately scaled bandwidth observation. The maintained Bollinger signal supplies them all. If your next question is how a custom forecast obtains its input window, continue with [prediction features during retained replay](architecture.md#prediction-features-during-retained-replay). The scope, cutoff, provider migration and retained-input integration test are documented there.

## Prediction features during retained replay

Use the [feature provider contract and replay qualification](usage.md#prediction-features-during-retained-replay) when you are introducing a model. A bar-derived Bollinger signal does not need a prediction provider.

## Combine overlapping ideas in one account

Supply `TargetContribution` values through `TargetRebalanceStrategy`, imported from `trader_standard.strategies`.
Each call supplies the complete absolute target book for the declared security scope; an omitted security becomes
flat. Give the producer a versioned identity and declare its completed-bar lookback. Pass the maintained adapter to
`BacktestRunner` with a universe covering that scope and, for economic research, an explicit recorded-open policy.

The actual public-runner example is `tests/trader/portfolio/test_target_netting.py`: two supplied pairs sharing A
produce A6/B-5/C3, three fills and three $1 fees, even when contribution order reverses. A longer execution delay
retains pending-blocked targets without submitting duplicate exposure. Its PostgreSQL companion verifies reopening
the account and attribution. Inspect `rebalance_plans`, risk decisions and fills separately: a desired target is not
a guarantee of execution, a successful pair model or a complete-basket risk policy.


For E4–E8 portfolio construction, add the [supplied mandate check](usage.md#supplied-mandate-checks) after target
composition. To follow an adjustment, select the per-name cap in the usage example, then compare the requested and permitted shares before inspecting the order. Inspect rejected plans before changing a model or allocation rule. A retained gross/net/name/sector/beta
violation explains why a proposed book could not be requested; it is not evidence of an optimizer failure or fill.

## Start with charged cash and passive controls

Use `cash_targets` to request no security exposure. Use a fresh `PassiveTargets` instance for declared long weights,
then wrap it in `TargetRebalanceStrategy` with the same mandate/exposure provider as the strategy. Compare through the
core matched-account workflow, not a frictionless price curve. Inspect failed entry offers and actual share holdings;
a split should change held shares without a synthetic rebalance. Numerical examples and checks are in the
[usage reference](usage.md#cash-and-passive-target-producers).


The core [E1–E8 profile matrix](../../trader/docs/backtesting.md#qualified-e1e8-public-extension-profiles) demonstrates
supplied pair legs, forecast-to-target policies, scheduled ranks and stateful first-action plans through the maintained
target adapter. It preserves actual holdings between declared decisions, including action-adjusted share quantities.
The experiment author supplies the model, schedule and numerical acceptance; no model is hidden in the adapter.

## Compose momentum and reversal before allocation

This offline example isolates the reusable authoring calculation. It declares 64 synthetic daily session closes,
not a qualified exchange calendar or a historical sample. Sixty-three return intervals need 64 levels; five need six.
All cells include a completed-close availability instant. The source reference records that these are fixture inputs.

<!-- verified: doctest -->
```pycon
>>> from datetime import datetime, timedelta, timezone
>>> from decimal import Decimal
>>> from trader.predictions import ObservationProvenance, SessionClose, SessionCloseInput
>>> from trader.portfolio import AllocationInput
>>> from trader_standard.predictions import ranked_session_return, weighted_score_sum
>>> from trader_standard.strategies import CappedAllocationPolicy
>>> last = datetime(2026, 1, 2, 21, tzinfo=timezone.utc)
>>> grid = tuple(SessionClose((last - timedelta(days=63-i)).date(), last - timedelta(days=63-i)) for i in range(64))
>>> clock = last + timedelta(minutes=1)
>>> provenance = ObservationProvenance(("XLE", "XLP", "XLU"), clock, clock, ("fixture:synthetic-closes",))
>>> levels = {key: [Decimal(100)] * 64 for key in provenance.subject}
>>> levels["XLE"][-1] = Decimal(120)
>>> levels["XLP"][-6:] = [Decimal(90)] * 6
>>> levels["XLU"][-6], levels["XLU"][-1] = Decimal(125), Decimal(110)
>>> inputs = SessionCloseInput(provenance, last.date(), grid, 21, levels,
...     {key: tuple(item.close_at for item in grid) for key in provenance.subject})
>>> momentum = ranked_session_return(inputs, lookback_sessions=63)
>>> reversal = ranked_session_return(inputs, lookback_sessions=5, negate=True)
>>> momentum.to_dict()["raw_values"]
{'return': {'XLE': '0.200000000000', 'XLP': '-0.100000000000', 'XLU': '0.100000000000'}}
>>> reversal.to_dict()["scores"]
{'XLE': '-1.000000000000', 'XLP': '0.000000000000', 'XLU': '1.000000000000'}
>>> combined = weighted_score_sum((momentum, reversal), weights=(Decimal(".6"), Decimal(".4")))
>>> combined.to_dict()["scores"]
{'XLE': '0.200000000000', 'XLP': '-0.600000000000', 'XLU': '0.400000000000'}
>>> sorted(combined.raw_values)
['0:return', '1:return']
>>> combined.constituent_digests == (momentum.digest, reversal.digest)
True
>>> equal = CappedAllocationPolicy().allocate(AllocationInput(combined))
>>> (equal.to_dict()["weights"], equal.to_dict()["cash"])
({'XLE': '0.400000000000', 'XLP': '0.000000000000', 'XLU': '0.400000000000'}, '0.200000000000')
```

Momentum ranks the 63-session returns; reversal ranks the negative five-session returns. The models disagree about XLE. Its combined score is 0.6 × 1 + 0.4 × (−1) = 0.2. XLU scores 0.4 and XLP scores −0.6. Their signs and ranks express preferences, not forecasts. Why did XLE receive a weight of 0.4 when its score was only 0.2?

Only XLE and XLU have positive scores. Equal sizing first assigns half the account to each. The 40% per-asset cap reduces each 0.5 allocation to 0.4. XLP gets zero. The policy retains the remaining 0.2 in cash because it does not redistribute the excess. Those are desired weights; the allocator has neither read holdings nor requested quantities.

For proportional sizing the two positive scores have the ratio 1:2. Before running the next example, predict which asset will hit the cap. This independently executable block supplies the same three score values explicitly; the first calculation above retains their original contributor digests.

<!-- verified: doctest -->
```pycon
>>> from datetime import date, datetime, timezone
>>> from decimal import Decimal
>>> from trader.predictions import ObservationProvenance, ScoreSnapshot
>>> from trader.portfolio import AllocationInput
>>> from trader_standard.strategies import CappedAllocationPolicy
>>> clock = datetime(2026, 1, 2, 21, 1, tzinfo=timezone.utc)
>>> provenance = ObservationProvenance(("XLE", "XLP", "XLU"), clock, clock, ("fixture:allocation-comparison",))
>>> combined = ScoreSnapshot(provenance, date(2026, 1, 2), 21, "available",
...     {"XLE": Decimal(".2"), "XLP": Decimal("-.6"), "XLU": Decimal(".4")})
>>> proportional = CappedAllocationPolicy(sizing="proportional").allocate(AllocationInput(combined))
>>> (proportional.to_dict()["weights"], proportional.to_dict()["cash"])
({'XLE': '0.333333333333', 'XLP': '0.000000000000', 'XLU': '0.400000000000'}, '0.266666666667')
>>> [(item.security_id, item.reason) for item in proportional.decisions]
[('XLE', 'selected'), ('XLP', 'not_positive'), ('XLU', 'capped')]
>>> impossible = CappedAllocationPolicy().allocate(AllocationInput(combined, require_full_investment=True))
>>> (impossible.status, impossible.reasons, impossible.cash, dict(impossible.weights))
('infeasible', ('full_investment_infeasible',), None, {})
```

XLE keeps its uncapped one-third share. XLU's two-thirds share falls to 0.4 and the remaining 0.266666666667 stays in cash. Requiring full investment makes the equal-weight case infeasible under the same cap. The result carries that reason and supplies no replacement weights.

Inspect `raw_values`, `ranked_values`, child digests and the allocator's per-asset decisions during review. A missing
required child makes the composite unavailable even when that child's coefficient is zero; it does not renormalize
the remaining weights. A valid zero score remains available. The [usage reference](usage.md#session-scores-and-capped-allocation)
lists failure states and parameter bounds. This example runs in
`tests/cross_package/documentation/test_package_documentation.py`; mathematical and failure cases run in
`tests/trader_standard/predictions/test_cross_sectional_scores.py` and
`tests/trader_standard/strategies/test_capped_allocation.py`.

This offline tutorial shows how maintained pieces fit together before introducing Postgres-backed bar access.

## Evaluate a signal once

A signal's scalar and its indicator observations are one result. A strategy uses `.value`; the event writer uses
`.observations`. For example, this custom Python signal computes its change once and returns evidence from that value:

<!-- verified: doctest -->
```pycon
>>> from datetime import datetime, timedelta, timezone
>>> from trader.signals import Bar, Signal, SignalEvaluation
>>> from trader.indicators import IndicatorObservation
>>> class CloseChange(Signal):
...     name = "close_change"
...     window = 2
...     def evaluate(self, bars):
...         if len(bars) < self.window:
...             raise ValueError("CloseChange requires two completed bars")
...         change = bars[0].close - bars[1].close
...         observation = IndicatorObservation("close_change", bars[0].ts, change,
...             payload={"display": {"pane": "secondary", "scale_group": "change",
...                                  "unit": "price", "series_kind": "line"}})
...         return SignalEvaluation(float(change > 0), (observation,))
>>> ts = datetime(2026, 1, 5, tzinfo=timezone.utc)
>>> bars = (Bar(ts, 12, 12, 12, 12, 1, None, None),
...         Bar(ts - timedelta(minutes=1), 10, 10, 10, 10, 1, None, None))
>>> evaluation = CloseChange().evaluate(bars)
>>> evaluation.value, evaluation.observations[0].scalar_value
(1.0, 2.0)
>>> from trader_standard.bar_signals import compute_signal_evaluations
>>> compute_signal_evaluations(signals=(CloseChange(),), bars=bars)["close_change"].value
1.0
```

Pass the signal to a maintained strategy as before. The pure helper evaluates it once and returns both the scalar and
typed observations. `StrategyHost` turns those observations into signal/indicator events after validating the complete
strategy output. Implement `evaluate`; the previous scalar `compute` and separate `indicator_values` methods are
removed. `Indicator.compute` remains available for independently evaluating an indicator. An exception from
`evaluate` means that signal is unavailable.
Full custom universe strategies can use `Strategy` directly and need not compose scalar signals.
