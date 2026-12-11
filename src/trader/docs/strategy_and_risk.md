# Strategy And Risk

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

If the replay produced a signal and no trade, start by looking for a proposal. A strategy can describe what it observed without asking for an order. An order can also reach risk and be rejected. Those outcomes leave different evidence and neither changes the account by itself.

A strategy author implements `Strategy.evaluate(context)`. The context contains the market window and account visible at the decision time. `StrategyOutput` carries the proposed orders and observations. The object can retain strategy-specific state across calls within a run. The wrapper constructs it, injects its configuration and optional research provenance, and supplies a fresh instance when a new trial needs one. Maintained indicators and signals are ordinary Python components that can be composed inside this boundary. See the [public signatures](https://trader.readthedocs.io/en/latest/packages/trader/api/#strategy-and-prediction).

## Component responsibilities

The handoff in `StrategyHost._evaluate` is the same for in-process backtests and paper services. Once the host has built the bounded context, it runs this code.

<!-- verified: source-excerpt ../strategies/host.py -->
```python
        context = self._with_provider_inputs(context)
        result = validate_strategy_output(
            self._strategy.evaluate(context), context,
            evaluation_scope=self._evaluation_scope,
        )
        self._persist_strategy_plan(event_store, run_id, cycle_id)
```

The provider inputs arrive before evaluation. The host validates the complete result against the context and scope before recording any retained rebalance plan, input evidence, signals and observations. A projected target can therefore have a plan even when it generates no executable orders. Returned orders continue to risk, which can admit, resize or reject them before any broker effect. To distinguish these cases, inspect the plan and signals for the cycle and then its risk records. The managed-execution and research-agent adapters consume this boundary. Scientific quality, training-data provenance and live promotion require separate decisions.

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
the core engine. The [library backtest wrapper](../../../examples/run_library_backtest.py) selects maintained `trader_standard`
strategies from YAML. For custom indicators, signals or strategies, construct the objects in an explicit Python
wrapper so their source and construction logic are reviewable.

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

`StrategyHost` materializes the appropriate bounded context during replay and passes it to `Strategy.evaluate`; a
strategy never receives a replay reader. `StrategyContext.read` is bound to the current information cutoff and rejects
future, out-of-scope, or oversized requests. `Bar.ts` is the source label; `Bar.timing` retains interval start,
interval end and availability. The latest completed close can precede the decision clock when information is sparse.
Do not infer a new observation from a carried valuation mark.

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
universe decision with `TargetContext`: immutable account state and bounded completed-bar windows. The host derives
outstanding account symbols, persists one `rebalance_plans` record, and emits net intents through normal risk and
broker stages. Securities with an outstanding account order retain their new target but emit no duplicate until that
order resolves. The producer has no event-store or replay-reader authority; duplicate decisions are rejected by the
host persistence boundary and require explicit recovery.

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
limits and the selected target-risk rule enter strategy metadata. The default rule rejects a breached book.

The maintained caller can select `TargetRiskPolicy.CAP_PER_NAME`. The rule reduces each breached in-scope position to
the signed quantity at the mandate's per-name weight limit, using the same NAV and observed prices. Core repeats the
entire mandate check on the revised book, including unchanged holdings outside the strategy's scope. A missing or stale
model, a changed holding, or a blocked target prevents adjustment. If the revised book still breaches any limit, the
whole decision is a veto. Neither checking nor adjusting a target releases a working order.

Take 60 shares at $10 and $9,400 cash. The $10,000 NAV and a 10% per-name limit admit at most 100 shares.
A request for 200 yields zero orders under the default rule. The explicit cap records the original name breach,
rechecks 100 shares and permits a purchase of 40. Add an 8% gross limit and the same attempted adjustment now
fails the recheck. The order count is zero and the attempted 100-share target remains visible.

Reopen the saved JSON with `RebalancePlan.from_dict`. Its `targets` and `contributions` retain the requested book
and its sources. `target_risk` records the rule, revision, original violations, changed quantities and disposition.
`permitted_targets` reconstructs the holdings that passed from that evidence. A veto or unavailable allocation
has no permitted book. A producer returning `None` records unavailable before netting. An explicit empty
contribution sequence requests zero holdings for every security in scope and follows the normal checks.
Earlier plan records preserve their original assessment and immediate-order arithmetic. Their rule revision is unknown.

Recorded-open complete baskets check leg membership and execution-price feasibility using these same permitted
holdings. A price gap or fee that breaks a hard limit rejects the basket at execution. The host continues to own
per-order admission, reservations and fills. The [maintained caller example](../../trader_standard/docs/usage.md#supplied-mandate-checks)
and `tests/trader/portfolio/test_target_risk_decisions.py` exercise this path.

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

## Proposed contract for working an approved target

A researcher comparing two execution methods should be able to keep the desired holdings and the risk decision fixed and explain the first order on which the methods disagree. This section specifies that handoff and a hand-replayable reference method for a future implementation. The [functional requirements](https://app.notion.com/p/432e5fade83181398943eb4c1569e742) cover strategy identity (2.3a), stage attribution (3.1), execution (3.2) and composition (3.3).

### Where the existing caller changes

Today the maintained strategy calls its producer, nets the contributions and optionally applies the aggregate mandate and selected target-risk rule. Its final two lines hand the host both an inspectable book and ready-made order intents.

<!-- verified: source-excerpt ../../trader_standard/strategies/target_rebalance.py -->
```python
        self._last_plan = plan
        return StrategyOutput(orders=plan.orders())
```

[`RebalancePlan.orders`](../portfolio/targets/models.py) emits the full nonzero delta from actual holdings to each permitted target. [`StrategyHost`](../strategies/host.py) supplies pending **symbols** before evaluation, validates the output, consumes the retained plan and forwards orders to the normal admission path. An outstanding symbol suffices to defer the current calculation. It cannot tell a selected method how many shares are still working.

For a composed target strategy, replace that order-producing return with the netted desired book and its provenance. One target-risk policy decides the permitted book. The core execution host invokes one selected planner, which alone proposes child instructions for this path. The host passes those instructions into [gathered admission](#gathered-strategy-admission-in-actual-replay). Bind the existing full-delta calculation as the immediate method, retaining its conservative pending-symbol deferral. Reject a composition that also emits direct orders for the same decision. A separately selected whole-strategy implementation can continue to use its declared order-producing contract.

### Evidence at each handoff

Every input has a stable source identity and revision. The host captures a consistent account version and known-event sequence at the decision cutoff in UTC. Only facts available by that cutoff and sequence may influence the result. A fill with an earlier exchange time first affects a decision after the host learns of it.

| Value | Producer and consumer | Contents and meaning |
| --- | --- | --- |
| Desired and permitted books | Allocator supplies a desired book to target risk. Target risk supplies a disposition to the host. | Deployment, originating decision ID, superseded target revision, declared security IDs, absolute signed shares, cutoff, signal and allocator pins, original book and risk-policy revision. Approval names the exact permitted book and new target revision. An explicit resizing policy records original and adjusted quantities, reason and a successful whole-book recheck. Default hard-limit breach vetoes the whole book. |
| Account and eligible market event | Host supplies a detached view to the planner. | Account ID/version, actual signed holdings, cash and currency, available funds after reservations, security mapping, event ID, type, effective and available times and processing sequence. Expose required completed prices, currency/FX, lot and venue capabilities with units and as-of evidence. A future fill price cannot size a child. |
| Working commitments and confirmed executions | Host account owner projects its lifecycle ledger for the planner. | Per active instruction, include account/security, target and method revisions, client and broker IDs when known, side, admitted shares, cumulative confirmed shares, still-exposed shares, status and last reconciled sequence. Each confirmed fill carries its identity, quantity in shares, price/currency, fees, effective time, known sequence and cumulative quantity. Holdings already include confirmed fills. |
| Method progress | Host retains and recovers progress for the immutable planner revision. The planner reads it. | Deployment/account, security, target revision, method pin and parameters, last processed event, consumed release tick, child ordinal, instruction ID, active or terminal disposition and terminal sequence. Progress refers to the account owner's working instruction. Only that owner can reserve, book fills, cancel or release it. |
| Planner result | Planner returns a value to the host. | Return a proposal, deliberate wait, at-target result or unavailable result, with reason, event/decision ID, method and target revisions, snapshot version, signed residual and input references. A proposal also carries instruction ID, security, side, positive quantity in shares, order type and applicable venue/time restrictions. The host records final risk, admitted quantity, reservation, broker identity and outcome against this ID. |

An unavailable allocation has no complete desired book. Stop the attempt before netting. An explicit all-cash book sets every in-scope share target to zero and can pass target risk. With 200 held and nothing working, its signed residual is −200 and the reference method can propose a sale of 25 on its first tick. A risk veto retains the proposed book and the violation, with no permitted target. For an unavailable or vetoed replacement, suspend new children and have the host reconcile any existing commitment under the applicable risk controls. Neither disposition authorises liquidation. A separately confirmed fill still changes the account.

The host validates the input contract, revision pins, history coverage and venue capabilities before dispatch. Missing required observations, stale snapshots or unresolved account authority yield an explicit blocker. It validates a proposal again against the current target/account version, final per-order risk, control, instrument rules and capital before reserving and submitting. A resize reserves only admitted shares. A rejection records zero admitted shares. Changes to hard limits can also require the host to cancel outstanding instructions. The planner and research components receive no broker or storage handles.

### Reference method and release rule

Use one security, one deployment, market orders in whole shares, a maximum of 25 shares per child, and at most one live child for this security. This fixture requires a known tradable market tick and reconciled account, with no volume lookback. Let **T** be permitted shares, **H** confirmed holdings and **W** signed remaining working shares across the account (buy positive, sell negative). The **uncovered residual R = T − H − W** is recomputed from the snapshot. For example, with 200 held, a target of 100 and 40 already working to sell, R is −60. The one-child method waits. An instruction still at risk of execution counts once even if cancellation has been requested. Zero residual with a working child means wait. At target requires H = T and no outstanding commitment.

For the first child, the first eligible market tick after approval may propose the smaller of 25 and the absolute residual, on its indicated side. After a child, only the first **new** eligible market tick after reconciled terminal acknowledgement can release the next child. Require both a later host sequence and a market observation later than the terminal event, excluding stale or replayed ticks. Fill, cancel, restart and approval events can update the view but cannot release a child. Record one decision per trigger and admit each instruction ID at most once, including concurrent delivery. Record intent and progress durably before an external effect. Recover uncertain submissions by the same client identity and reconcile with broker authority before admitting another child.

For the tables, `A1` and `A2` denote the exact instruction keys (deployment, account, security, target revision A, planner revision 1, ordinal 1 or 2). `B1` changes the target revision to B and starts ordinal 1. The initiating tick ID is retained with each key. Every row shows the snapshot **after the named event and before any new proposal is admitted**. A dash means no new instruction identity. Admission and fills are supplied host events in this example.

| Trigger or host fact | T | H | W | R | New instruction / identity |
| --- | ---: | ---: | ---: | ---: | --- |
| Target A approved | 100 | 200 | 0 | −100 | None / — |
| Tick 1 | 100 | 200 | 0 | −100 | Sell 25 market / A1 |
| Host admits A1 for 25 | 100 | 200 | −25 | −75 | None / — |
| Fill F1 confirms 10 sold on A1 | 100 | 190 | −15 | −75 | None / — |
| Tick 2 while A1 works | 100 | 190 | −15 | −75 | Wait / — |
| Duplicate F1, cumulative still 10 | 100 | 190 | −15 | −75 | None / — |
| Restart, host reconciles A1 at cumulative 10 | 100 | 190 | −15 | −75 | Wait / — |
| F2 confirms final 15 on A1, terminal cumulative 25 | 100 | 175 | 0 | −75 | None / — |
| Replayed tick 2 | 100 | 175 | 0 | −75 | None / — |
| Tick 3, first eligible tick after F2 | 100 | 175 | 0 | −75 | Sell 25 market / A2 |
| Host admits A2 for 25, then receives duplicate tick 3 | 100 | 175 | −25 | −50 | None / — |

The partial fill moves ten shares from working to confirmed, so the uncovered sale remains 75. A planner that starts A2 on F1 first disagrees on the F1 row. One that checks only ticks but ignores the live child first disagrees on tick 2. One that waits for terminal status but submits immediately first disagrees on F2. A restart at the proposal/submission boundary recovers A1's existing disposition by key. It cannot allocate A2 while A1's outcome is unknown.

### Replacement during a working sale

Branch from the F1 row. An independently approved replacement B targets 200 shares. For this fixture target risk permits the replacement with the old sale outstanding. The host retires A for new proposals and requests cancellation of A1 once. It keeps A1's reservation and fill lineage until authoritative terminal evidence includes the final cumulative fill. This rule also applies when the new target reverses direction.

| Trigger or host fact | T | H | W | R | New instruction / identity |
| --- | ---: | ---: | ---: | ---: | --- |
| B approved, host requests cancellation of A1 | 200 | 190 | −15 | +25 | Wait / — |
| Tick while cancellation is unconfirmed | 200 | 190 | −15 | +25 | Wait / — |
| Delayed fill F3 confirms five more sold on A1 | 200 | 185 | −10 | +25 | None / — |
| Cancel confirmed at cumulative 15 on A1 | 200 | 185 | 0 | +15 | None / — |
| Duplicate F3 at cumulative 15 | 200 | 185 | 0 | +15 | None / — |
| First eligible tick after confirmed cancellation | 200 | 185 | 0 | +15 | Buy 15 market / B1 |
| Host admits B1 for 15 | 200 | 185 | +15 | 0 | Wait / — |
| B1 terminal, 15 bought | 200 | 200 | 0 | 0 | None / — |
| Next eligible tick | 200 | 200 | 0 | 0 | At target / — |

If cancellation reports a cumulative fill ahead of the local ledger, reconcile the missing execution and holdings before releasing the remainder. Duplicate reports have zero effect. Conflicting final totals or unknown broker status keep new instructions blocked. Without a terminal disposition a timeout, shutdown or process restart preserves the outstanding commitment.

### Binding the method to a research recipe

Today [`create_strategy_specification`](../../trader_research/experiments/specifications/strategy.py) binds one passed strategy implementation, source hash, parameters, sizing and an `execution_assumptions` mapping. Its validator and loader check that implementation's evidence. [`create_backtest_specification`](../../trader_research/experiments/specifications/backtest.py) binds the passed specification to data, account, optional risk-stack validation and simulation assumptions. A method name inside an assumptions mapping supplies no independently validated planner revision.

At cutover, strategy creation, validation and loading must agree on an immutable recipe with the eligibility rule, signal/composite, allocator, target-risk and execution method revisions, their settings and the defining schedule. Resolve each adopted component to its source and independent validation before admitting the combination. Pin the full recipe on each run. A change from clip revision 1 to revision 2 creates a strategy variant even when the first instructions coincide. Applying revision 1 to a second eligible period keeps the recipe identity and creates a new run specification with the actual assets, dates, data revision, warmup, account, applied risk, fill model, fees and limits. Existing whole-strategy runs retain their recorded implementation and source attribution.

[Target reconciliation](https://app.notion.com/p/409e5fade83181408b0bdc1622f1758e) can use the two traces as acceptance cases. The [implementation sequence, steps 18–22](https://app.notion.com/p/433e5fade83181ab9c0dd05941066467) calls for a target-risk producer, immediate and stateful planners, independent method admission and a matched replay. For that comparison freeze the same target sequence, initial account, risk, market events, costs and fill model. The first tick permits an immediate sale of 100 versus a clipped sale of 25. Record proposed and admitted instructions, actual fills, costs, completion time and residual on each path. A missing required input makes that method's comparison unavailable. The [research composition work](https://app.notion.com/p/418e5fade831817d965ff03cdcd2795a) consumes the same pins. Durable storage format and broker-specific reconciliation evidence are implementation decisions still needed before this design can support recovery in a running host.

## Closed custom strategy evaluations

Admitted custom strategies implement `trader.strategies.Strategy.evaluate(context)` and return a `StrategyOutput`
containing candidate order intents, optional `SignalObservation` evidence, typed prediction observations and bounded
diagnostics. The same bounded contract is usable by a backtest, paper or live host; the host, rather than the strategy,
owns risk, broker calls and persistence.

`StrategyContext` holds the information cutoff as `as_of_ts`, the declared symbols and `evaluation_scope`, timeframe,
immutable account snapshot and bounded completed-bar windows. It contains no EventStore, broker, mutable portfolio or
full-history reader. Host materialization checks returned bar availability as well as requests. Supplied
`TrainingLabel` values must have matured by this clock; future labels are rejected before dispatch. This does not prove
that an author supplied honest label timestamps.

Research admission wraps every canonical `Strategy` in a host-owned adapter. Custom strategies and maintained
strategies therefore receive the same bounded context and return the same `StrategyOutput`; the host alone persists
signals, prediction evidence and target plans before risk and broker stages. The core `Strategy` interface remains
available to trusted applications and live adapters, while source admission and isolated execution add the separate
resource and import controls required for researcher-authored Python.

Each admitted custom strategy is freshly constructed per run/trial. Its instance state persists between that run's
cycles; cross-run reuse is rejected. Restart means reconstruct and replay. Automatic object deserialization and implicit
state restore are unsupported. Materialized windows support backward queries only within the retained lookback;
request enough history explicitly. Models needing additional training labels must receive them through host
materialization, not query a database from the callback.

These are in-process capability contracts. OS isolation, resource enforcement and protection from malicious Python
introspection remain separate requirements; this API must not be described as a sandbox.

`StrategyOutput` is the sole custom callback return shape: `orders`, `signals`, `observations` and `diagnostics`. Use the existing
`PredictionObservation` with `ObservationProvenance` for scalar or descriptive outputs. Provenance records an explicit
subject, decision/availability clocks, input references and optional fit reference. Custom expected-return observations
require the fit reference; all custom observations require units. Known meanings distinguish score, ordinal rank,
expected return, probability and target weight; unknown descriptive semantics remain possible without orders.
`SignalObservation` adds a finite signal value, optional symbol and target quantity, causal provenance, and nested
`IndicatorObservation` values. The host assigns each signal a deterministic `signal_event_id`, persists `signal_events`
and `indicator_events`, and attaches that ID to matching candidate orders. Duplicate signal identities, scope mismatches,
future evidence and invented order references fail before any evidence write. Diagnostics are named finite scalars with
units and optional observation-name links. Limits are 256 signals/observations, 128 diagnostics, 1,024 order intents and
100,000 serialized bytes per result. These are contract limits, not CPU/memory supervision. The host revalidates the
result before any write and persists producer evidence in `prediction_events` even without trades. Reference declarations
do not themselves prove calibration or resolve arbitrary external IDs.
Generic model outputs may omit explicit provenance; their batch retains model/feature identities and decision time,
while unreported availability stays unknown. Maintained mappers preserve the complete raw observation and batch
identities in mapped metadata, and reject semantic, horizon or unit drift even when called directly.

Research can execute these closed callbacks under its explicit `linux_bwrap` profile. Core value contracts themselves
remain independent of OS enforcement; the research host owns workers, JSON transport and cleanup. Trusted local Strategy
composition remains useful and is not relabelled as isolated execution.


Managed research worker failures propagate through the existing cycle and replay exception path. Core records a failed
cycle/run and preserves earlier accepted events; research owns the bounded worker receipt, cancellation and resource
budgets. Core does not turn partial fills into a completed research result or automatically retry the callback.

## Account snapshot and risk admission contract

The implemented replay contract uses an immutable strategy snapshot, a complete gathered proposal, ordered per-order risk evaluation,
and one host-owned account reservation ledger. It preserves custom Python strategy/risk authoring and makes available
capital and outstanding commitments explicit. History and admission remain separate capabilities. Notion owns delivery status.

### Characterization and delivered corrections

The former streaming boundary could submit an early yielded order before later required strategy work completed,
passed mutable account references to trusted callbacks, and silently selected the first of several manager outputs.
Those behaviors are removed. The cycle now gathers one complete decision against detached actual account state,
validates every manager outcome, and admits final commitments in proposal order before submitting any order.

`MaxOrdersPerRunRiskManager` now consumes the host's final run admission count. `OpenBuyOrderLimitRiskManager`
counts host commitments instead of retaining a private symbol set that survived downstream rejection. Gross and
symbol limits see earlier fully approved pending quantities without relabelling them as filled holdings.

The original decision-table examples remain historical characterization. Production checks in
`tests/trader/cycle/test_gathered_admission.py` label the accepted changed outcomes: competing funded buys,
quantity reductions, rejection release, whole-basket rejection and stale account/control refusal. Affordable unchanged
cases retain their separate economic oracle. These corrections are not a performance-equivalence claim.

### Ordered manager and account contract

Gathered host admission keeps ordinary per-order manager composition while reserving only final approvals. A manager
need not understand an entire strategy basket, and an early manager's tentative approval cannot consume capacity
when a later manager rejects it. The original alternative designs are historical rationale in Git/Notion; the runtime
contract below is current.

Strategy output order is intentional priority, retained in evidence. The host never sorts it by symbol, price or worker
completion. Each order passes through managers in configured composition order. A manager returns exactly one approved
or rejected outcome for each input ID; it may reduce positive quantity, but cannot add orders, duplicate IDs, change
symbol/side/identity, increase quantity or reorder inputs. Invalid output fails the decision before submission. This
is the implemented validation contract for trusted-host and managed risk adapters. Later managers see earlier
quantity reductions. A final host feasibility check protects constraints against any transformation; no silent resize
or partial automatic allocation is performed at admission.

Managers see the detached actual account plus earlier **fully approved** commitments and all pre-existing active
orders. Reservations do not masquerade as fills or change actual cash/holdings. Temporary per-order projections are
discarded on any later rejection. Manager code is deterministic for these inputs and must not mutate host state;
cross-order financial memory belongs in the host ledger. Strategy state may remain stateful within its trial.

The account policy is explicit and retained in run provenance. The examples below select a funded long-only cash
policy: buy notional at a declared conservative price bound plus fees is reserved, and unfilled sells reserve held
quantity but contribute no spendable proceeds. Unknown required prices/cost bounds prevent admission. Reprice and
revalidate at actual simulated execution; a bound is not a guarantee of an external market fill price. Existing
financed/short experiments must retain their declared credit, collateral and borrow constraints, not inherit an
implicit zero-cash floor. Unconstrained simulations must be labelled explicitly; none qualifies paper admission.
Changing account policy is a changed experiment identity, not an optimization of the old experiment.

| Funded decision example (no fees unless stated) | Implemented outcome |
| --- | --- |
| Two independent 700 buys, cash 1,000 | First reserves 700, second rejects; 300 remains available. Reversing the input reverses priority. |
| Cash 300, pending sell expected to raise 700 | A 700 buy rejects until a confirmed sale fill supplies the cash. |
| Reserved buy 700 fills 200 | Cash becomes 800, remaining reserve 500, available cash remains 300. |
| Remaining 500 receives cancellation acknowledgement | Release 500; available cash becomes 800. A cancellation request alone releases nothing. |
| Manager reduces 700 to 300 | Reserve 300 after the full manager chain; a following 700 buy can pass. |
| Later manager rejects the first order | Reserve nothing for it; following orders use the full remaining capacity. |
| Dependent basket has a missing, resized, rejected or unaffordable leg | Reject the complete basket, release all tentative reservations, submit none. |
| Buy 999 plus fee 1 against cash 1,000 | Admit exactly at the boundary; buy 1,000 plus fee 1 rejects. |
| Fill changes account version while strategy computes | Discard stale proposal before admission; do not silently rerun a stateful callback. |
| Halt or stale control authority before submission | Submit no new order; retain already-submitted commitments for reconciliation. |

The funded arithmetic examples are executable in `tests/trader/cycle/test_risk_admission_proposal.py`. Its tiny
test-only model is an illustrative specification, not production admission or proof of a complete short/margin model.
Production integration is verified separately by `test_gathered_admission.py`, `tests/trader/portfolio/test_reservations.py` and
`test_admission_postgres.py`; test-only arithmetic is not a substitute for those runtime contracts.

### History declarations and immutable views

The host history owner is keyed by account and execution session. Each backtest/trial starts with its own empty
order state and explicit initial account; it cannot inherit another trial's orders. Paper uses an explicit broker
environment/account identity, retaining unresolved commitments across service sessions. Active account obligations
cannot be filtered away merely because another strategy created them. Strategy filters apply only to requested
terminal research history. A database without explicit account identity requires a deliberate scoped startup mapping;
it must never infer one by loading every row or matching symbols alone.

Each manager declares terminal history requirements before execution: last N completed order summaries, an elapsed
decision-clock horizon, or both (the union), plus optional terminal-history strategy scope. The default requirement is
zero terminal history, with active orders still supplied. Terminal summaries describe one order's final outcome and
cumulative fills; they are not an unbounded log of lifecycle transitions. All initial declarations enter provenance.
No implicit lifetime history or SQL fallback is permitted.

The host config supplies finite terminal count capacity, maximum supported time horizon and active-order capacity.
Reject declarations exceeding configured capability at startup. Evict terminal summaries only when no manager needs
them. If a required time window fills terminal capacity, fail explicitly before the next decision instead of dropping
required history. Count requests with fewer than N orders since known run inception return those available and explicit
coverage; unavailable pre-inception history is an error when requested. Retain a bounded coverage watermark, not an
ever-growing set of evicted IDs. Orderly sequence/high-water marks reject stale replay instead of resurrecting evicted
orders. Conflicting duplicate identities require reconciliation; exact duplicates are idempotent.

Active records include created/reserved, validated, submitted, accepted, partially filled and uncertain/error orders.
They are never evicted to meet terminal limits. Reject new admission on active-capacity exhaustion, retain existing
obligations and reconcile. An unexpectedly adopted broker order that exceeds capacity blocks trading rather than being
silently dropped. Fill evidence updates cumulative quantity/cash exactly once; uncertainty and cancel requests cannot
release reserves. Confirmed rejection, cancellation, expiry or full fill releases the remaining commitment.

Views are recursively immutable and detached, ordered chronologically by domain event time and stable host sequence.
Use the host decision clock and known-at sequence, never `datetime.now()` inside risk. Audit microsecond offsets used
to order persistence rows are not future economic events; preserve separate effective time and processing sequence.
Select the latest eligible state **as of** the decision, not the globally latest row then discard it. Future records
must neither leak nor hide a valid earlier state. A history owner cannot serve backwards decisions after eviction;
restart/replay reconstructs a fresh owner. Managed workers receive only their requested bounded terminal view plus
necessary active account facts, with no database/broker authority or mutable host objects.

Backtests initialize from explicit run inputs with no implicit resume. Paper loads bounded required terminal history
and all unresolved account orders once, reconciles with broker authority, and refuses startup on missing coverage or
unresolved ownership. Lifecycle events then update memory independently of whether optional evidence logging is enabled.
The later asynchronous writer work must define durability separately; an in-memory update is not a committed record.

### Acceptance and qualification boundary

PO acceptance covers ordered reservations, strict manager cardinality/reductions, account/run/as-of scoping,
reservation release, real run-level counting, stale-version rejection and fail-closed authority reads. These outcomes
are intentionally different where the baseline is ambiguous or unsafe; they must have labelled new expected results.
Do not regenerate existing parity fixtures or call changed trades unchanged. Supported financing, borrowing and existing
complete-basket semantics remain explicit policies; their valid results still require exact regression checks.

This contract enables E1–E3 to repeat trials without history from other runs affecting risk; E4–E7 gain explicit shared
account commitments and complete-basket intent; E8 retains state within a trial while rejecting stale account-dependent
actions. It does not implement the research strategies or prove their scientific acceptance criteria.


## Bounded risk history values

`trader.risk.history` owns `HistoryLimits`, `HistoryRequirement`, `OrderHistoryUpdate`, `RiskHistory` and
`RiskHistoryView`. The host supplies explicit account/run identity, inception, monotonically ordered domain updates
and the union of manager requirements. `RiskManager.history_requirements()` defaults to zero terminal history;
`RiskPipeline` preserves all child declarations, including different strategy filters. Count and time requirements
combine by union. Active/uncertain orders are independent of terminal eviction. Insufficient startup coverage,
capacity exhaustion, conflicting duplicates and backward clocks raise `RiskHistoryError`; they never return empty
history on failure. A retained latest event is idempotent; replay of an evicted old sequence is refused.

The view is detached and immutable, with decision time, inception, version and chronological order summaries.
`RiskContext` now also freezes nested order facts and copies position/price mappings. Its optional `history` field
carries a typed view; `for_history(...)` selects only declared terminal requirements while retaining all active
obligations. A declared requirement without a supplied view fails. Restart reconstructs a fresh owner; arbitrary
historical queries after eviction are deliberately unsupported. `BacktestRunner` owns one history per trial and
updates it from actual lifecycle facts before dependent checks. This does not implement cash reservations.

Managed Python risk factories declare requirements once at worker initialization. The host validates these plain
values, selects the manager's bounded terminal subset before transport, and the worker reconstructs immutable core
values. No SQL connection or history owner crosses the worker boundary. Changes to Trader source still require
recapturing the Python environment and readmitting existing source bundles.

Backtest lifecycle updates use the host replay clock, not order audit offsets. Submissions, cumulative partial fills,
terminal fills, rejections and cancellations update the owner outside optional order/fill logging filters. Disabling
evidence cannot change risk knowledge. The replay observer retains only the latest fill identity per retained order;
it is not a broker replay/deduplication service. Failed synchronous transactions restore the prior history snapshot.

## Pure account reservation transitions

`trader.portfolio.reservations` implements the accepted host accounting primitive. `ReservationBook` is a detached,
immutable account/session value; `admit`, `apply` and `revalue` return new state. It performs no SQL, broker calls,
callbacks, logging or implicit clock reads. The coordinator must serialize ownership and publish the returned state
only after its corresponding evidence has been admitted. Keeping the previous value supplies rollback without a
second mutable account ledger. `cycle.admission.AccountAdmissionState` owns it throughout `BacktestRunner` replay and
recovered Alpaca service execution. Confirmed paper observations advance the working book under the owner lock;
periodic recovery supplies a replacement baseline. Paper durability and refresh policy remain separately qualified.

`ReservationOrder` carries the stable host ordinal, order identity, symbol/side, original requested quantity, final
approved quantity (or `None` for rejection), conservative price bound including slippage, and total fee budget.
Ordinals must increase in the strategy's declared priority order. Rejected attempts consume their ordinals too;
retrying must not assign an old order a new ordinal. This prevents evicted identities reappearing through stale replay
without retaining every order ever seen. Duplicate retained IDs and unordered ordinals fail before any transition.
The coordinator, not this primitive, validates manager identity/cardinality and gathers final outputs.

Admission reserves only final approved quantities. Independent proposals return ordered `(order_id, reason)` outcomes;
`None` means accepted. Invalid authority raises `ReservationError`; ordinary infeasibility returns a reason such as
`insufficient_cash`, `gross_limit`, `borrow_unavailable:A` or `active_capacity`. No silent resizing occurs.
For dependent proposals, pass the full original ordered `basket_order_ids`: missing, resized, rejected, reordered or
unaffordable legs reject the entire local reservation. This provides no external fill atomicity and does not replace
the existing recorded-open complete-basket final-account execution policy.

`ReservationPolicy` declares one of `funded`, finite `credit` with `credit_limit`, or explicitly `unconstrained`
research cash. An optional absolute `max_gross_notional` limits the worst independently filled position interval per
symbol; pending buys and sells cannot net away one another's exposure. Unknown held/admitted marks block admission.
Unconstrained cash alone does not waive borrowing, marks or gross requirements. A separate `allow_unborrowed_shorts=True` flag is permitted only with unconstrained research and no conditional borrow policy; it explicitly labels unborrowed-short simulation and does not qualify paper use.
The current conditional `ShortBorrowPolicy` can be supplied with funded cash; mixed generic credit/short margin is
refused rather than invented. Financing accrual remains owned by `portfolio.financing`. The runner retains the chosen policy and cost bounds in `runs.config_snapshot.account_admission`; the reservation policy also enters the comparison-scope fingerprint.

Cash reserve is remaining buy quantity times its price bound plus all remaining uncharged fee budgets. Partial fills
do not assume proportional fee allocation. Pending sales reserve shares and contribute no cash. Without declared
borrowing, total pending sales cannot exceed actual held quantity. With conditional borrowing, actual and pending
short quantities share the supplied availability limit; actual marked liability plus incremental pending short
liability at conservative bounds reserve cash collateral. Pending covers do not release collateral. Supplied borrow
coverage and maximum mark age apply. Only confirmed sale fills add cash; they do not turn short collateral into free
buying power. See [account arithmetic](broker_and_portfolio.md#reservation-account-arithmetic).

`ReservationUpdate` supplies account/run scope, increasing host observation sequence, stable event identity, domain
time, status and cumulative filled quantity/notional/fees. `apply` changes the actual portfolio only by the unseen
cumulative difference, using the existing portfolio cost-basis transition. Fill execution prices update that symbol's
mark; the conservative common mark-age clock advances only on a complete `revalue`. An observed price/fee overrun is
retained, and any resulting deficit blocks further admission. Malformed or overfilled observations require explicit
recovery; they are never silently clipped. Revaluation changes no balance and invalidates prior account versions.

`error` and `cancel_requested` remain active with full remaining commitments. Only confirmed rejection, cancellation,
expiry or full fill releases the remainder. Exact retained latest observations are no-ops even if their expected
version is old. Conflicting or stale observations fail without changing state. Authoritative `reconciled=True` updates
may repair a retained terminal record with late cumulative fills/fees, without reopening it or charging old fills twice.
Unknown/evicted records require authoritative external recovery; this primitive cannot infer their missing deltas.
There is no broker snapshot adoption or restart/resume API here.

Active and terminal capacities are explicit. Active/uncertain commitments are never evicted; a full active book rejects
new admission. Terminal records retain only the latest bounded observations for duplicate checks, not a second manager
history service. `RiskHistory` continues to own manager history and coverage. Memory depends on current positions,
marks and configured retained orders, not lifetime database rows. Capacity assessment groups active orders once by
symbol; it performs no historical database reads.

Production known-answer and sequence checks are `tests/trader/portfolio/test_reservations.py` and
`tests/trader/portfolio/test_reservation_capacity.py`. They implement the accepted funded examples, conditional
borrowing, permutations of interleaved cumulative fills, bounded eviction and stale authority refusal. These deliberately
corrected admissions are separate from unchanged-economic-result/performance claims. E1–E3 gain the foundation for
repeatable funded trials; E4–E7 gain shared commitments and complete local basket admission; E8 gains versioned state
that refuses stale strategy output. These transitions are exercised by the gathered replay path described next; scientific experiment and release qualification remain separate.

`ReservationBook.refresh_account(portfolio, prices, as_of=..., marked_at=..., expected_version=...)`
returns a detached account with one version advance and the same immutable commitments. It validates all
changed account inputs and clock/version authority; callers cannot change policy, identities or lifecycle
watermarks through it. Public construction/replacement still performs full validation.


The host refresh example is executed by
`tests/cross_package/documentation/test_package_documentation.py::test_doctest_examples_execute`.

<!-- verified: doctest -->
```pycon
>>> from datetime import UTC, datetime
>>> from trader.portfolio import PortfolioState
>>> from trader.portfolio.reservations import ReservationBook
>>> now = datetime(2026, 1, 5, tzinfo=UTC)
>>> book = ReservationBook("account", "run", PortfolioState({}, 1000), {"A": 100}, now, now)
>>> refreshed = book.refresh_account(PortfolioState({}, 950), {"A": 101}, as_of=now, marked_at=now, expected_version=0)
>>> (book.portfolio.cash_balance, refreshed.portfolio.cash_balance, refreshed.version)
(1000, 950, 1)
>>> refreshed.terminal is book.terminal
True
```


## Gathered strategy admission in actual replay

A **strategy decision** is the complete output of one callback at its declared information cutoff. For `per_symbol`,
that is one symbol callback; for `universe_snapshot`, it is one callback over the aligned configured universe.
Internal indicator/signal concurrency may finish in any order, but the returned proposal order is priority.
The host consumes the entire async iterator before creating order evidence or invoking risk. A required computation
failure cannot execute its yielded prefix. A subsequent decision waits for this decision's submission stage.

Strategy code receives an immutable, detached `PortfolioState`. Mutating a host account during computation does not
change that snapshot: admission compares captured account version and actual cash/holdings, then rechecks control
version/freshness. Stale proposals are explicitly rejected without rerunning a stateful strategy. The host rechecks
control immediately before every broker call, including after submitted-intent persistence. This is local sequencing, not a
claim of atomic external execution or race-free broker reconciliation.

Each proposal passes through the flattened `RiskManager.components()` leaves in configured order. Each leaf returns
exactly one approved or rejected outcome per input identity. Only positive quantity reductions are permitted; changing
any other field (including added limit/stop prices, venue/session identity, clocks and nested evidence) is rejected. Duplicate/missing/expanded
outputs fail the complete decision before any submission or risk-decision publication. Nested core pipelines and
research recording wrappers expose individual implementation identity, type and position in `risk_compositions` and
`risk_decisions`. Custom composites must expose their leaf components to receive individual attribution.

Managers receive actual holdings, all active obligations, and earlier **fully** approved commitments. The new typed
`RiskContext.account: RiskAccountSnapshot` carries actual cash, reserved cash, available cash, gross commitment,
collateral, account version, policy and blockers. `admitted_count` counts final host admissions across the run.
Both values cross the managed Python JSON boundary without giving workers an owner, database or broker reference.
A manager's tentative approval consumes no capital if a later manager rejects it.

`BacktestRunner(reservation_policy=ReservationPolicy(...))` selects independent funded, finite-credit or conditional
short admission. The host reserves the final quantities using known price/slippage and fee bounds. Independent pending
sell proceeds never fund a buy. At recorded-open execution, actual price/cost feasibility is checked again before
publishing fills. A complete basket rejects every local leg if any required output is rejected/resized/unaffordable;
the existing exact-open whole-account mandate still governs complete-book execution.

Omitting `reservation_policy` deliberately retains the existing unconstrained research convention, including explicitly
labelled unborrowed-short permission. Existing financed-cash, conditional short and complete-book execution checks
remain active at their own boundaries; no finite credit ceiling or independent funded floor is invented for them.
Choose a funded policy explicitly for the E1 cash-constrained journey. A policy change changes the comparison-scope
fingerprint, even when a small example happens to produce identical trades.

The lifecycle observer updates reservations and bounded history outside optional order/fill logging filters. Created
strategy intents are retained evidence; they become active account obligations only after validation. Partial fills
consume cumulative confirmed quantity/notional/fees, uncertain/error states retain the remainder, and confirmed
cancellation/rejection/full fill releases it. The reservation portfolio is a feasibility mirror: it does not apply fills
a second time to the execution portfolio. Account actions/accruals are adopted at explicit replay boundaries. Marks
retain their original availability clock; refreshing one symbol does not make another symbol's stale mark fresh.

Order `decision_evidence.admission` links shared proposal identity, stable proposal ordinal/count and reservation ordinal, captured/admitted account versions, control
version, capital/short convention, reserved quantity, price bound and fee bound. Manager evidence and existing logs
remain; `risk.basket_rejected` explains complete local refusal before submission. A rejected evidence group restores
tentative reservation/history state. An asynchronous writer failure still invalidates the replay under the existing
completion contract; admitted state is not a durability receipt.

Paper services may inject their recovered bounded history into the same cycle; the cycle performs no per-order SQL
history fallback. Full paper reservation lifecycle, reflected broker-account deltas, durable intent and recovery
qualification remain separate work. The replay implementation does not qualify a paper account merely by constructing
a reservation book.
