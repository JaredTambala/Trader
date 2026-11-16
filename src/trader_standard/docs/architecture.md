# Maintained Implementation Architecture

`trader_standard` is a leaf implementation package over `trader`. Its dependency direction is deliberate:

```text
trader contracts <- trader_standard implementations
```

Core never imports this package. User wrappers, examples, and higher-level research services decide whether to compose
these implementations.

## Layers

- Indicators transform ordered `Bar` windows into scalar or structured observations.
- Signals interpret bars and indicators as normalized decision values; they do not submit orders.
- Pure signal helpers obtain bounded bar windows and evaluate signals for configured symbols; they return scalar
  evaluations and indicator observations without persistence authority.
- Strategies combine signal state with portfolio state and emit candidate order mappings.
- Risk managers accept or reject candidate orders using an explicit `RiskContext`.
- Prediction helpers build point-in-time features and map typed predictions into strategy-specific decisions.

## Replay context materialization

During replay, `StrategyHost` supplies each maintained strategy with an immutable
`StrategyContext` backed by its loaded bars. The host owns the typed
`RecentBarReader`, stored queries, row decoding, and completed-interval timing;
standard code only sees the resulting windows and account snapshot. This boundary
preserves as-of and warmup semantics while making replay query counts independent
of decision count.

The policy-driven strategy separates three decisions: entry when flat, ordinary exit when long, and protective exit.
`StrategySnapshot` is the immutable handoff to these policies. Stateful trailing stops own only their per-symbol
high-water marks and reset when the position is flat.

## Effects and state

### Pure cross-sectional components

`predictions.cross_sectional` owns return/rank and weighted-score arithmetic over core `SessionCloseInput` and
`ScoreSnapshot`. It first checks the required complete session window, then calculates under an owned decimal
context, and finally returns complete scores with raw/ranked inspection stages. A composite checks all child
universes, clocks and horizons before multiplying anything. Failure retains the attempted child digests without
publishing partial values. No expression interpreter or inferred transformation converts scores into return forecasts.

`strategies.allocation.CappedAllocationPolicy` consumes a complete score snapshot. Selection uses positive scores
and stable instrument IDs; equal or proportional pre-cap weights are computed once. The implementation then makes
the retained-cash policy explicit:

<!-- verified: source-excerpt ../strategies/allocation.py -->
```python
                capped = min(pre_cap, self.cap)
                weights[key] = canonical_score_decimal(capped, rounding=ROUND_DOWN)
                reduction = pre_cap - capped
```

After calculating every declared instrument it assigns the exact residual to cash. A contradictory full-investment
requirement returns an infeasible result with no targets. Core validates conservation and complete explanation shape;
the maintained package owns the sizing rule. The result describes desired equity fractions, with no orders, holdings,
pending reservations, cost estimate or hidden risk model. Execution composition remains an explicit later boundary.

These functions retain no mutable state or external resources. Retry reconstructs the same typed input and explicit
parameters; there is no rollback, checkpoint or shutdown behavior inside the calculation. The shared
`ObservationProvenance` values retain portable source identities without importing Research. The
[tutorial](tutorial.md#compose-momentum-and-reversal-before-allocation) and focused tests in
`tests/trader_standard/predictions/test_cross_sectional_scores.py` and
`tests/trader_standard/strategies/test_capped_allocation.py` exercise the arithmetic and failure contract.

### Stateful runtime implementations

Most indicator, signal, and policy calculations are deterministic. Bar fetching is host-owned. Signal and policy
calculations return values and typed observations; `StrategyHost` records signal and indicator events after validating
the complete `StrategyOutput`. The caller owns long-lived strategy instances; stateful policies therefore survive
between cycles within the same run.

## Extension boundary

Add a maintained implementation here when it is generally useful, has stable semantics, and can be supported by the
project. Bespoke research code belongs in an explicit candidate/workspace flow and must be admitted before execution.
New implementations must declare metadata and parameters, test mathematical behavior, test runtime composition, and
update the [catalogue](catalogue.md) plus [tutorial](tutorial.md) when they affect the normal learning path.

## Verification ownership

Package tests live under `tests/trader_standard/` by extension family: prediction mappers, risk managers, and
strategies. A test remains owned here when core contracts are used to prove the behavior or composability of a
maintained implementation. Tests whose subject is the core runtime, prediction protocol, or portfolio behavior live
under `tests/trader/` even when a standard implementation is a convenient collaborator.

## Prediction features during retained replay

`FeatureProvider.build(context=...)` receives a closed `StrategyContext`. The host binding materializes the declared
lookback from the retained replay reader or stored completed-bar adapter. Custom feature code receives no event store
or full-history reader. `context.read(RecentBarRequest(...))` rejects future, out-of-scope and oversized requests.
The returned feature clock must equal the requested decision instant. Programme-specific session eligibility remains
the study's responsibility; custom providers must migrate to the context signature.

The executable workflow check is `tests/cross_package/workflows/test_model_backtest_integration.py`: its retained
PostgreSQL variant deletes mutable input bars before running the qualified specification and still verifies prediction,
signal, order and trade evidence. The fixture is synthetic and does not establish a profitable or qualified E1–E8 model.

Maintained bar-derived features and signals now consume completed intervals. During replay the supplied reader is
bound to the decision cutoff; SQL-backed reads subtract the fixed interval duration from that cutoff. Source bar
labels remain intact. The [core timing example](../../trader/docs/usage.md#completed-information-reads) demonstrates
why a 10:00-start minute cannot contribute its close until 10:01. Calendar-dependent bars require explicit timing;
training labels and arbitrary custom data access remain outside this runtime guarantee.

## Supplied target strategy

`TargetRebalanceStrategy` implements the portable `Strategy.evaluate` contract. It supplies an application-owned
producer with immutable actual holdings and bounded completed-bar windows, calls core target netting, and returns
aggregate candidate orders. `StrategyHost` derives pending-account symbols, persists the completed
`rebalance_plans` record, and then hands the validated order intents to risk and the broker. Pending account orders
block repeated target deltas for their security without exposing the event store to the producer.


When a mandate is supplied, the target adapter calls its application-owned exposure provider at the same decision
cutoff, delegates all constraint arithmetic to core, includes the assessment in plan identity and persists it before
emitting orders. No exposure arithmetic or model estimation is duplicated in the maintained adapter.


`strategies.baselines` owns maintained cash/passive target behavior only. The passive producer carries one in-run
initial-offer flag and otherwise consumes actual holdings; it owns no persistence or comparison orchestration.
Core `backtest.comparisons` owns paired account execution, with factories injected by the caller.

Prediction mappers preserve raw observation provenance, uncertainty, batch model/feature identity and mapper identity
in mapped metadata. They check output meaning, horizon and units against their admitted configuration. Core owns
semantic value validation; research owns custom producer invocation and event persistence. Scores and ordinal ranks
are not silently promoted into forecasts or target weights.

## One signal evaluation and its evidence

Core owns `SignalEvaluation(value, observations)` and the `Signal.evaluate` interface. A maintained signal calculates
its component series once for the supplied latest-first finite window, derives its scalar and builds typed
observations from those same values. `bar_signals.compute_signal_evaluations` gathers the evaluations and has no
event-store dependency. `StrategyHost` converts those values into bounded `SignalObservation` evidence and owns all
signal/indicator persistence after output validation. A failed evaluation is logged and skipped; failed optional
evidence logs a warning while retaining the valid scalar.

There is no old `Signal.compute`/`indicator_values` path, compatibility alias, cross-cycle cache or implicit shared
indicator deduplication. Reusing one indicator in two distinct signals still means two evaluations. EMA seeding,
warmup errors, thresholds, NaNs and metadata retain their finite-window behaviour. Full universe research remains
available through `Strategy`; this scalar helper contract does not constrain custom strategy algorithms.
