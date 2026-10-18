# Strategy And Risk

The strategy and risk component turns market context into candidate orders and then decides which candidate orders are
allowed to reach the broker.

## Component responsibilities

- Keep strategy authoring as normal Python code.
- Keep indicator and signal authoring as normal Python code.
- Reuse strategy and risk objects across cycles.
- Compose indicators into signals, and signals into strategies.
- Generate candidate order intents from market data and portfolio context.
- Apply risk checks before any broker side effect.
- Persist accepted and rejected decision records.
- Keep strategy-specific configuration outside the core loader.
- Expose strategy metadata for research provenance when available.

## Backtest operation

Backtest wrappers construct strategy and risk objects directly:

<!-- verified: integration:postgres tests/trader_standard/strategies/test_strategy_library.py tests/trader_standard/risk/test_risk_manager.py -->
```bash
uv run python examples/run_injected_backtest.py
uv run python examples/run_library_backtest.py
```

The maintained `trader_standard` package provides reusable indicators, signals, strategies, and risk managers. The
library wrappers show how to construct those objects from passive YAML values.
Standard strategies expose `StrategyInfo` metadata where practical. Custom strategies remain compatible without it;
the provenance helper falls back to `strategy.strategy_id`, class name, and provided parameter snapshots.

Indicator and signal ownership follows the same rule as strategy ownership: users can define their own Python classes
and inject composed strategy objects through a wrapper. The runtime does not discover custom indicators from YAML and
does not maintain a global indicator registry.

Backtest flow:

1. The wrapper builds indicators, signals, strategy, and risk manager.
2. `BacktestRunner` reuses those objects for every timestamp.
3. `run_cycle` supplies the in-memory market context.
4. Strategy evaluates its signals and emits candidate orders.
5. Risk filters candidate orders.
6. Rejected orders are persisted with rejection reasons.
7. Approved orders go to the deterministic internal broker.

This path keeps backtest and live strategy semantics close because both use `run_cycle`. A backtest can therefore show
which signals were generated, which risk checks rejected orders, and which approved orders would have reached the
execution layer under the configured assumptions.

## Live operation

Live wrappers construct strategy and risk objects before starting `TraderService`:

<!-- verified: integration:postgres tests/trader_standard/strategies/test_strategy_library.py tests/trader_standard/risk/test_risk_manager.py -->
```bash
uv run python examples/run_injected_trader_service.py
uv run python examples/run_library_trader_service.py
```

Live flow:

1. `TraderService` keeps the injected strategy and risk objects for the service lifetime.
2. Every cycle receives broker-backed or locally loaded portfolio context.
3. Strategy evaluates its indicators/signals and emits candidate orders from fresh market context.
4. `RiskPipeline` evaluates orders with `RiskContext`.
5. Rejected orders are recorded locally and never reach the broker.
6. Approved orders are submitted through the broker component.

Risk context includes current positions, open orders, prices, run/cycle identity, decision timestamp, and halt state.
Rejected live orders are local facts: they are written to `order_events` and never submitted to the broker. This makes
the risk layer reviewable without requiring broker-side evidence for orders that were intentionally blocked.

## Configurability

Strategy metadata and passive parameters live in YAML:

<!-- verified: config -->
```yaml
strategy:
  id: trend_following
  timeframe: 1Min
  trend_following:
    target_qty_when_long: 1.0
    ema_fast_period: 12
    ema_slow_period: 26
```

Standard-library indicators and signals are also configured indirectly by the wrapper. In the maintained
`trend_following` example, YAML values such as `ema_fast_period` and `ema_slow_period` are passive inputs to
`examples/strategy_library_support.py`, which constructs `EmaIndicator`, `MacdIndicator`, signal objects, and then a
`LongFlatSignalStrategy`.

Custom scalar indicators should implement `trader.indicators.Indicator`:

<!-- verified: doctest -->
```pycon
>>> from dataclasses import dataclass
>>> from datetime import UTC, datetime, timedelta
>>> from typing import Sequence
>>> from trader import Bar, Indicator
>>> @dataclass(frozen=True)
... class CloseRangeIndicator(Indicator):
...     period: int
...     @property
...     def name(self) -> str:
...         return "close_range"
...     @property
...     def window(self) -> int:
...         return self.period
...     def compute_series(self, bars: Sequence[Bar]) -> Sequence[float]:
...         values: list[float] = []
...         for index in range(0, len(bars) - self.period + 1):
...             window = bars[index : index + self.period]
...             closes = [bar.close for bar in window]
...             values.append(max(closes) - min(closes))
...         return values
...
>>> indicator = CloseRangeIndicator(period=2)
>>> (indicator.name, indicator.window)
('close_range', 2)
>>> now = datetime(2026, 1, 1, tzinfo=UTC)
>>> bars = tuple(
...     Bar(ts=now - timedelta(minutes=index), open=value, high=value, low=value, close=value, volume=1.0, vwap=None, trade_count=None)
...     for index, value in enumerate((12.0, 10.0, 11.0))
... )
>>> indicator.compute_series(bars)
[2.0, 1.0]
```

Richer indicators can also follow the same local pattern with `window` and `compute_series(...)` returning structured
values, as the standard MACD and Bollinger Band helpers do. `Indicator.compute(...)` returns an
`IndicatorObservation`, which carries a scalar `value` when possible plus a structured JSON payload for richer outputs.
That is the bridge for research code such as a PyTorch classifier: the model output can be recorded as its own
observable indicator fact, with model version, probabilities, features hash, or retraining metadata in the payload.

An indicator becomes actionable when a signal or strategy uses it. For the generic policy-driven strategy, wrap the
indicator in a `trader.signals.Signal` and pass that signal into `LongFlatSignalStrategy`. The signal's
`evaluate(...)` method computes its scalar and typed observations together. The strategy helper persists those
observations to `indicator_events` when indicator persistence is enabled; it never recomputes the indicators. `indicator_events.value` stores the scalar path; `indicator_events.payload` stores structured
observations for audit, diagnostics, and future retraining workflows.

Risk parameters can also live in YAML:

<!-- verified: config -->
```yaml
risk:
  max_orders_per_run: 10
  max_gross_usd: 250000
  max_pos_usd_per_symbol: 100000
  max_open_buy_orders_per_symbol: 1
  halted: false
```

The core runtime does not instantiate strategy, signal, or indicator classes from YAML. Wrapper code interprets these
sections and constructs objects. This keeps research code ownership explicit and avoids dynamic loading complexity in
the core engine. The research CLI intentionally supports only the maintained `trader_standard` path from YAML. Custom
indicator, signal, or strategy research should use an explicit wrapper so the source and construction logic stay
reviewable Python code.

Persistence flags:

<!-- verified: config -->
```yaml
logging:
  persist:
    signals: true
    indicators: true
    orders: true
```

Even when signal or indicator persistence is disabled, order lifecycle and run/cycle records remain the core audit
surface for decisions that reached the order layer.

Strategy and risk objects are reused instead of rebuilt every cycle. Multiple risk managers can be composed through
`RiskPipeline`, and user-authored strategies can live outside the package. This is enough for local strategy research
and paper trading, but it is still an in-process execution model.

## Current limits

- Strategy execution is in-process.
- Indicator and signal execution is in-process and synchronous inside the strategy cycle.
- No distributed strategy evaluation.
- No centralized strategy parameter registry beyond local experiment metadata.
- No automatic promotion workflow from backtest to paper trading yet.
- Strategy-, signal-, and indicator-specific parameter schemas are still limited.
- No YAML/code loader exists for arbitrary custom indicators or signals.
- The runtime does not yet enforce data-quality gates before every strategy decision.
- The engine can make strategy decisions explainable, but it cannot make a weak strategy predictive.

## Completed-information inputs

During replay, implement the appropriate `generate_orders_with_recent_bar_reader` or
`generate_orders_for_symbol_with_recent_bar_reader` extension and pass the supplied reader through to feature
providers. The reader is bound to the current decision cutoff and rejects future requests. `Bar.ts` is the source
label; `Bar.timing` retains interval start, interval end and availability. The latest completed close can precede the
decision clock when information is sparse. Do not infer a new observation from a carried valuation mark.

For E1–E8 this prevents a strategy, forecast feature or risk input from consuming the close of an unfinished interval.
It does not validate an arbitrary strategy's SQL queries, model training data or future-label construction. Those need
their own research-method validation. The executable timing example is in [usage](usage.md#completed-information-reads).

## Shared-account target composition

`trader.portfolio.targets.net_rebalance_targets` accepts a complete book of absolute signed share targets, an explicit
security-ID to symbol mapping and actual current holdings. Sum contributions per security first, then subtract held
quantity once. The result emits at most one candidate market order per security. Missing contributions mean a zero
target inside the declared scope; positions outside that scope are untouched. Duplicate contributor/security pairs,
unknown securities, ambiguous mappings and nonfinite quantities fail. Quantities/deltas below 1e-12 use the same
zero tolerance as core portfolio transitions. This is numerical tolerance, not venue lot-size rounding.

For opposing contributors, aggregate net exposure is attributed proportionally to contributions on the surviving side.
A +10/-4 target records desired exposures +10/-4, surviving contributions +6/0 and signed internal offsets +4/-4.
This is target attribution; risk transformations, actual fills and realised signal P&L remain separate evidence.
The declared `proportional_surviving_side_v1` policy and all zero/blocked contributions are retained.

The maintained `trader_standard.strategies.TargetRebalanceStrategy` calls a supplied producer once per synchronized
universe decision with `TargetContext`: actual immutable account state and the bounded replay reader. It persists one
`rebalance_plans` record before emitting net intents through normal risk and broker stages. Securities with an
outstanding account order retain their new target but emit no duplicate until that order resolves. The strategy
requires synchronous target and order logging; signal logging controls target-plan retention. A duplicate decision
requires explicit recovery rather than silently re-emitting orders.

This supports overlapping pairs, combined forecasts and allocator targets for E4–E8. It does not implement a signal or optimizer. The optional supplied mandate below checks aggregate target
constraints; all-or-none basket execution remains separate. A risk rejection can leave an unachieved target; compare
its plan with ordinary risk/fill evidence. Select the explicit complete-basket policy described below when whole-book execution is required.

## Validate the aggregate mandate

`portfolio.targets.PortfolioMandate` declares gross, signed net, absolute per-name, signed sector and beta-weighted
NAV limits, plus an optional signed cash floor. `ExposureInputs` supplies positive marks, sectors, betas, source
identity, observation/availability timestamps and a nonnegative cost reserve. The mandate sets maximum input age.
All held and targeted securities need supplied model coverage and a declared sector, including positions outside
the target scope. No beta estimation, optimizer or default limit selection is hidden in this API.

`assess_rebalance_mandate` evaluates the already-netted complete target. NAV equals signed current cash plus marked
current holdings minus the cost reserve. Projected cash subtracts target trade notionals and the same reserve.
Gross is the sum of absolute position weights; net and sector exposures are signed sums; beta is the signed
weight/beta dot product. Limits are inclusive with 1e-12 numerical tolerance. Nonpositive NAV, absent/stale/future
inputs, changed holdings and pending target legs explicitly reject the whole book. No sequential resizing occurs.

Supply both `mandate` and `exposure_provider` to `TargetRebalanceStrategy`. The provider receives the same completed-
information `TargetContext` as the target producer. Each retained `rebalance_plans.plan` includes `mandate_assessment`
with the complete limits, source/model/marks, measures and violation codes. Assessment content enters the plan ID;
limits enter strategy metadata. Rejected assessments emit no orders; proposals are retained unchanged for inspection.

This checks intended portfolio feasibility for E4–E8. It is a decision-price assessment, not proof of feasibility at
future execution prices. Cost reserves are supplied estimates, not actual fee calculations. Downstream per-order risk
can still reject or transform legs, and fills can be incomplete. The optional complete-basket policy below adds execution-time admission; independent-leg execution does not. Core tests are `tests/trader/portfolio/test_portfolio_mandate.py`; the PostgreSQL
fresh-process check is in `tests/trader/portfolio/test_target_netting_postgres.py`.

For a supplied mandate, select the [complete research basket policy](backtesting.md#complete-research-rebalance-baskets)
when partial or resized risk outcomes would invalidate the tested portfolio. It checks unchanged leg membership and
reassesses at actual recorded opens and costs. The independent-leg policy still requires interpreting downstream
risk/fill differences; target feasibility alone does not prove execution feasibility.

### Typed signal evidence

`Signal.evaluate(bars)` returns one `SignalEvaluation(value, observations)`; its observation tuple contains only
`IndicatorObservation` objects computed from the same series as the scalar. Maintained signals declare display pane,
scale group, unit and series kind in each observation's payload; names are identifiers, not chart-type heuristics.
SMA stretch is a dimensionless ratio on a secondary pane, while its accompanying SMA remains a price series.
The event writer rejects tuple observations before any write. Custom observations without display metadata are
retained with explicit unknown display semantics. Existing persisted payloads remain readable; no historical
indicator rows are rewritten. Numeric signal calculations and event/series identities are unchanged.

## Closed custom research decisions

Admitted custom strategies implement `trader.strategies.DecisionStrategy.decide(context)` and return `DecisionResult` containing order intents, typed observations and bounded diagnostics.
`DecisionContext` holds the actual decision clock, declared symbols/timeframe, immutable account snapshot and bounded
completed-bar windows. It contains no EventStore, broker, mutable portfolio or full-history reader. Host materialization
checks returned bar availability as well as requests. Supplied `TrainingLabel` values must have matured by this clock;
future labels are rejected before dispatch. This does not prove that an author supplied honest label timestamps.

Research admission wraps this contract in a host-owned adapter and rejects custom raw `Strategy` callbacks. Exact
maintained host strategies remain usable. `TargetRebalanceStrategy` with arbitrary callbacks remains a trusted local
Python composition, not an admitted custom-code factory result; it needs a separately qualified portfolio bridge.
The core `Strategy` interface remains available to trusted applications and live adapters.

Each admitted custom strategy is freshly constructed per run/trial. Its instance state persists between that run's
cycles; cross-run reuse is rejected. Restart means reconstruct and replay. Automatic object deserialization and implicit
state restore are unsupported. Materialized windows support backward queries only within the retained lookback;
request enough history explicitly. Models needing additional training labels must receive them through host
materialization, not query a database from the callback.

These are in-process capability contracts. OS isolation, resource enforcement and protection from malicious Python
introspection remain separate requirements; this API must not be described as a sandbox.

`DecisionResult` is the sole custom callback return shape: `orders`, `observations` and `diagnostics`. Use the existing
`PredictionObservation` with `ObservationProvenance` for scalar or descriptive outputs. Provenance records an explicit
subject, decision/availability clocks, input references and optional fit reference. Custom expected-return observations
require the fit reference; all custom observations require units. Known meanings distinguish score, ordinal rank,
expected return, probability and target weight; unknown descriptive semantics remain possible without orders.
Diagnostics are named finite scalars with units and optional observation-name links. Limits are 256 observations,
128 diagnostics, 1,024 order intents and 100,000 serialized bytes per result. These are contract limits, not CPU/memory
supervision. The host revalidates the result before any write and persists producer evidence in `prediction_events`
even without trades. Reference declarations do not themselves prove calibration or resolve arbitrary external IDs.
Generic model outputs may omit explicit provenance; their batch retains model/feature identities and decision time,
while unreported availability stays unknown. Maintained mappers preserve the complete raw observation and batch
identities in mapped metadata, and reject semantic, horizon or unit drift even when called directly.

Research can execute these closed callbacks under its explicit `linux_bwrap` profile. Core value contracts themselves
remain independent of OS enforcement; the research host owns workers, JSON transport and cleanup. Trusted local Strategy
composition remains useful and is not relabelled as isolated execution.


Managed research worker failures propagate through the existing cycle and replay exception path. Core records a failed
cycle/run and preserves earlier accepted events; research owns the bounded worker receipt, cancellation and resource
budgets. Core does not turn partial fills into a completed research result or automatically retry the callback.
