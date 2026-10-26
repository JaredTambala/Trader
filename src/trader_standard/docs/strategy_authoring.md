# Strategy Authoring Workflow

This tutorial runs a small repeatable research loop without the UI or a live broker. It uses the checked-in synthetic
`DEMO` data, a maintained `trader_standard` strategy, Postgres audit tables, and local JSON/CSV artifacts.

## Mental Model

The engine is split into operational components:

- Market data writes bars into Postgres.
- Indicator code computes derived values from bar windows.
- Indicator observations can be audited independently, including structured model outputs.
- Signal code returns a scalar and typed observations from one `evaluate` call.
- Strategy code reads market context, evaluates signals, and emits candidate orders.
- Risk code approves or rejects those orders.
- The backtest broker simulates deterministic fills with configured cost assumptions.
- The portfolio applies fills to cash and positions.
- The event store persists runs, cycles, orders, fills, positions, metrics, experiments, and provenance.
- Result exports turn the run into files that can be compared or inspected by tools.

## 1. Start Postgres

<!-- verified: integration:postgres tests/cross_package/workflows/test_sample_data.py tests/trader/backtest/test_backtest.py -->
```bash
docker compose -f docker-compose.postgres.yml up -d
```

Postgres is the runtime source of truth. DuckDB support remains for tests and local support utilities only.

## 2. Load Sample Data

<!-- verified: integration:postgres tests/cross_package/workflows/test_sample_data.py tests/trader/backtest/test_backtest.py -->
```bash
uv run python examples/load_sample_market_data.py
```

The loader reads `examples/data/demo_stock_1min.csv` and writes idempotent `DEMO` stock bars with:

```text
symbol,asset_class,timeframe,ts,open,high,low,close,volume,trade_count,vwap,source
```

Running the loader multiple times should not duplicate bars because market-data tables are unique on
`(symbol, timeframe, ts, source)`.

## 3. Run One Canonical Research Backtest

Register and validate the strategy implementation, create and validate its immutable strategy and backtest
specifications, then call the backtest MCP tool. The run is stored in Postgres as canonical `backtest_run` evidence.
See [Research Workflows](../../../docs/workflows/research.md) for the exact implementation-to-evidence graph.

## 4. Compare Results

Use the MCP comparison and optimization result tools over explicit `research://postgres/...` refs. Comparisons preserve
scope and assumption warnings; parameter searches preserve every trial and selected-specification lineage.

## 5. Try A Tiny Custom Wrapper

Custom indicators, signals, and strategies stay in explicit Python wrappers. That keeps code ownership clear and avoids
a general dynamic code loader.

<!-- verified: doctest -->
```pycon
>>> from datetime import UTC, datetime, timedelta
>>> from typing import Sequence
>>> from trader import Bar, Indicator
>>> class OneBarMomentumIndicator(Indicator):
...     @property
...     def name(self) -> str:
...         return "one_bar_momentum"
...     @property
...     def window(self) -> int:
...         return 2
...     def compute_series(self, bars: Sequence[Bar]) -> Sequence[float]:
...         return [bars[0].close - bars[1].close]
...
>>> now = datetime(2026, 1, 1, tzinfo=UTC)
>>> bars = (
...     Bar(ts=now, open=12.0, high=12.0, low=12.0, close=12.0, volume=1.0, vwap=None, trade_count=None),
...     Bar(ts=now - timedelta(minutes=1), open=10.0, high=10.0, low=10.0, close=10.0, volume=1.0, vwap=None, trade_count=None),
... )
>>> OneBarMomentumIndicator().compute_series(bars)
[2.0]
```

Use this pattern for a pure custom indicator, then compose it behind a signal and strategy that implement the core
contracts. Inject the completed strategy into `BacktestRunner` as shown in the core tutorial.
The current research CLI does not instantiate arbitrary custom indicators from YAML; Python wrappers are the supported
extension path. When indicator persistence is enabled, scalar indicator observations are written to
`indicator_events.value` and structured observations are written to `indicator_events.payload`.

## Modeling Limits

- Backtests use bar data, not tick data or exchange order books.
- Slippage and fees are deterministic assumptions, not venue microstructure simulation.
- The benchmark is frictionless in this phase.
- Research runs do not call Alpaca and do not prove live fill quality.
- Data quality checks report gaps and coverage, but they do not yet enforce a hard gate before every experiment.

### Typed signal evidence

`Signal.evaluate(bars)` returns one `SignalEvaluation(value, observations)`; its observation tuple contains only
`IndicatorObservation` objects computed from the same series as the scalar. Maintained signals declare display pane,
scale group, unit and series kind in each observation's payload; names are identifiers, not chart-type heuristics.
SMA stretch is a dimensionless ratio on a secondary pane, while its accompanying SMA remains a price series.
The event writer rejects tuple observations before any write. Custom observations without display metadata are
retained with explicit unknown display semantics. Existing persisted payloads remain readable; no historical
indicator rows are rewritten. Numeric signal calculations and event/series identities are unchanged.

## Researcher-written modules through admission

Trusted local wrappers remain useful. For canonical custom-code admission, implement core `Strategy.evaluate`
with closed `StrategyContext` inputs, rather than a raw-store `Strategy` subclass. The
[research tutorial](../../trader_research/docs/tutorial.md#author-a-custom-python-strategy) demonstrates the public
Python registration/validation path and immutable helper-module bundles. No LLM or catalogue entry is required.
Maintained strategies are ordinary implementations of the same portable contract; their availability does not grant
custom code storage authority.

## Researcher-owned multi-file strategies and risk rules

Custom research code does not need to become a maintained `trader_standard` catalogue entry. Use the
[public Python authoring and retained backtest journey](../../trader_research/docs/tutorial.md#run-your-python-revisions-through-a-real-retained-backtest)
for source bundles, representative failures, corrected revisions, managed execution, explicit delayed fills and
fresh-process evidence. That example calls the same canonical research services directly from Python; its controlled
prices qualify mechanics and accounting rather than the scientific usefulness of a strategy.

For a complete custom `Signal.evaluate` example, follow [evaluate a signal once](tutorial.md#evaluate-a-signal-once).
Return `SignalEvaluation(value, observations)` and reuse the computed series for both fields. The retired two-method
signal interface has no compatibility fallback. This does not change arbitrary Python `Strategy` authoring.


## Host execution boundary for authored strategies

The [runtime walkthrough](../../trader/docs/runtime_hot_path_and_reconciliation.md#one-replay-decision-in-code-order)
shows when your callback runs and when its outputs become account commitments. The host gathers the complete selected
strategy iterator before admission; a raised gather failure cannot submit its yielded prefix. Maintained optional
scalar-signal helpers deliberately catch/log failed evaluations, so authors must make required-input failure explicit
when a partial signal set would invalidate their idea. There is no automatic strategy-private state rollback or retry.
Strategy instance state persists across decisions; per-symbol partitioning is your choice, not a host-created instance
per asset. Across research trials, construct fresh implementations. Independent custom computations may be async,
but risk and broker/account mutation remain host-owned and ordered. No shared indicator cache or host compute pool
is installed by the performance refactor.

## Maintained strategies use the same portable contract

The smoke-test catalogue is not a second execution model. A maintained strategy
is a normal `Strategy` implementation; the host adds the account snapshot and
keeps persistence and broker authority outside the class:

<!-- verified: doctest -->
```pycon
>>> from trader.strategies import Strategy, StrategyContext, StrategyOutput
>>> class ToggleUnitStrategy(Strategy):
...     strategy_id = "toggle"
...
...     def evaluate(self, context: StrategyContext) -> StrategyOutput:
...         positions = context.account.positions if context.account else {}
...         orders = []
...         for symbol in context.symbols:
...             position = positions.get(symbol)
...             if position is None or position.qty <= 0:
...                 orders.append({"symbol": symbol, "side": "buy", "qty": 1.0, "order_type": "market"})
...             else:
...                 orders.append({"symbol": symbol, "side": "sell", "qty": position.qty, "order_type": "market"})
...         return StrategyOutput(orders=tuple(orders))
>>> ToggleUnitStrategy().strategy_id
'toggle'
```

`evaluate` receives only the bounded `StrategyContext` for one decision. The
`StrategyHost` validates the returned `StrategyOutput`, persists evidence, and
then hands candidate orders to risk and the selected broker. The same instance
can therefore be run by a backtest, paper, or live host without changing the
strategy source.

## Universe target composition

Universe strategies use the same method and receive all configured symbols in one synchronized context. A target
producer can stay close to the research idea while the maintained adapter handles account deltas:

<!-- verified: doctest -->
```pycon
>>> from trader.portfolio.targets import TargetContribution
>>> from trader_standard.strategies import TargetContext, TargetRebalanceStrategy
>>> def pair_targets(context: TargetContext):
...     """Keep the research idea as a plain function over closed inputs."""
...     del context
...     return (
...         TargetContribution("pair", "left", 1.0, "idea:left"),
...         TargetContribution("pair", "right", -1.0, "idea:right"),
...     )
>>> strategy = TargetRebalanceStrategy(
...     provider_id="pair-targets:v1",
...     securities={"left": "AAA", "right": "BBB"},
...     producer=pair_targets,
...     required_lookback=1,
... )
>>> strategy.evaluation_scope
'universe_snapshot'
```

`TargetRebalanceStrategy` is the maintained implementation of this pattern. Its producer receives
`TargetContext.windows` and immutable `account` values only. `StrategyHost` supplies pending-order state, persists
the resulting `rebalance_plans` evidence, and then invokes risk and the selected broker. No producer can write SQL,
submit an order, or read bars beyond the bounded context.

## Select an admitted repository strategy in Console

Custom strategy code can remain researcher-owned Python. The
[Console registration tutorial](../../trader_console_api/docs/tutorial.md#register-a-repository-python-strategy-for-console)
registers the existing editable tutorial strategy/helper through public representative admission. Its `qty` parameter
configures a fresh instance; source/helper/environment and managed resource limits stay pinned by canonical identity.

Use **Registered Python strategy** in named-experiment authoring to select exact version/admission and scalar
parameters. Preflight initializes the real isolated factory to read scope/lookback, closes it, and checks Data/warmup
and budgets. The existing worker creates a fresh managed instance for replay; output validation, risk and accounting
retain authority. Source edits require new registration; saved definitions preserve original pins. This path requires
admitted `linux_bwrap`; trusted-local wrappers cannot be relabelled into isolated browser selection.
