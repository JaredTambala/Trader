# Maintained Implementation Architecture

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

A target producer can ask for 100 shares, yet the run can retain a complete record of that request without placing an order. To explain this, follow the value through three owners. The maintained strategy calculates a plan from its bounded inputs. The core host validates the complete output and records its evidence. Risk and the account then decide what can reach the broker.

The maintained package depends on core's public contracts. User wrappers, examples and research services choose which implementations to compose. Core can execute any compatible strategy without importing `trader_standard`.

```text
trader contracts <- trader_standard implementations
```

## Layers

- Indicators transform ordered `Bar` windows into scalar or structured observations.
- Signals interpret bars and indicators as normalized decision values; they do not submit orders.
- Pure signal helpers obtain bounded bar windows and evaluate signals for configured symbols; they return scalar
  evaluations and indicator observations without persistence authority.
- Strategies combine signal state with portfolio state and emit candidate order mappings.
- Risk managers inspect an explicit `RiskContext`. The host records an approval, transformation or rejection before eligible orders proceed.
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

The core host first materialises the available bar window. `RuntimePredictionBinding.build_strategy_inputs` calls the configured feature provider on that closed `StrategyContext`, checks the feature batch against the same symbols and decision instant, invokes the predictor and validates the prediction batch before a mapper sees it. With `BarFeatureProvider`, the maintained provider reads the declared lookback using `context.read(RecentBarRequest(...))`. Neither a full-history reader nor an event-store callback is available to custom provider code; migrate an older provider to `build(context=...)`.

The context refuses a wider window, a different symbol scope and observations beyond the decision cutoff. A 10:00-start minute can first contribute its completed close at 10:01. Stored reads subtract the fixed interval duration from the cutoff; replay reads use their already bounded window. Source labels keep the original interval start. Calendar-dependent bars need explicit timing. Study-level session eligibility, training labels and arbitrary access outside this managed input path require their own evidence. See the [core timing example](../../trader/docs/usage.md#completed-information-reads).

The retained PostgreSQL case in `tests/cross_package/workflows/test_model_backtest_integration.py` removes the mutable input bars before replay and still records prediction, signal, order and trade evidence. This synthetic fixture qualifies the input and evidence path. It supplies no scientific performance claim or complete E1–E8 model qualification.

## Supplied target strategy

A `TargetRebalanceStrategy` receives one synchronised universe snapshot. The application’s producer sees actual holdings and bounded completed-bar windows. Core netting turns its absolute targets into deltas. The host supplies pending-account information so earlier orders can block a repeated delta. The producer itself receives no store or broker.

If you supply a mandate, the exposure provider contributes point-in-time inputs at the decision cutoff. Core checks the whole account and, if an explicit position cap changes holdings, checks the revised book again. The adapter retains the requested holdings, policy decision and final assessment in the same plan identity. What happens to the plan when every proposed leg fails?

<!-- verified: source-excerpt ../strategies/target_rebalance.py -->
```python
        self._last_plan = plan
        return StrategyOutput(orders=plan.orders())
```

The marked plan stays on the adapter. A rejected mandate can yield zero orders. A caller invoking `evaluate` directly has produced a value in memory. In the running engine, `StrategyHost` validates the output, consumes the plan once through `consume_rebalance_plan`, and writes the plan evidence for the run and cycle. If a candidate order exists, it advances through core risk and then broker admission. Committed plan evidence can therefore explain an empty order stream. The [core host contract](../../trader/docs/strategy_and_risk.md#component-responsibilities) and [storage keys](../../trader/docs/schema.md#retained-rebalance-plans) identify the two boundaries.

`strategies.baselines` owns maintained cash/passive target behavior only. The passive producer carries one in-run
initial-offer flag and otherwise consumes actual holdings; it owns no persistence or comparison orchestration.
Core `backtest.comparisons` owns paired account execution, with factories injected by the caller.

### From predictions to a strategy decision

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
