# Task-led journeys

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

This is the cross-package starting point for a researcher or Product Owner who has a concrete task. It answers four
questions before sending the reader into a package tutorial: **what question am I answering, what should I receive,
where is state retained, and what would stop or invalidate the work?** Package pages remain the authority for request
schemas and APIs; these journeys explain the hand-offs between them.

E1–E8 are demonstration profiles, and E9 is the reusable validation process around them. These labels describe
research examples and validation work. A completed engineering run proves
that declared inputs, code, execution assumptions, and evidence were accepted and replayed. It does not prove alpha,
calibration, realistic venue fills, historical cohort coverage, or paper/live readiness.

## Choose a journey

| Task | Starting question | Expected result | Continue with |
| --- | --- | --- | --- |
| Author a strategy | What is the smallest deterministic strategy I can express over a bounded context? | A plain function or `Strategy` class returns validated candidate orders without database, broker, or persistence authority. | [Strategy authoring](#1-author-a-plain-or-class-based-strategy), [maintained strategy workflow](_packages/trader_standard/strategy_authoring.md) |
| Admit managed Python | Does this source revision behave as declared under the managed worker policy? | An immutable implementation revision and validation report, or a retained failed revision with blockers. | [Managed Python and MCP](workflows/managed_research_operations.md#1-author-and-admit-custom-python) |
| Run a backtest | What did this exact strategy/risk/data specification do over the declared historical window? | A terminal run receipt plus persisted signals, orders, fills, positions, metrics, assumptions, and provenance. | [Backtest journey](#3-run-a-backtest), [backtesting reference](_packages/trader/backtesting.md) |
| Inspect and challenge evidence | Which result is reproducible, and what assumptions could change it? | Reopened artifacts, matched comparisons, control/robustness findings, and an explicit review decision or blocker. | [Evidence journey](#4-inspect-evidence-and-challenge-the-result), [research review](_packages/trader_research/review.md) |
| Recover or reopen | Did a worker, process, or broker response finish, and can I safely continue? | The same immutable identity is reopened; an unknown effect remains `ambiguous` or `reconciliation_required` until reconciled. | [Recovery journey](#5-recover-or-reopen-a-run), [operations runbook](_packages/trader/operations.md) |
| Run paper/live | Is the scoped broker account known and stable enough to admit another cycle? | A complete account/order/history/mark baseline, then host-owned strategy execution; failures fail closed. | [Paper/live journey](#6-move-the-source-to-paper-or-live), [runtime atlas](_packages/trader/behavior_atlas.md) |
| Reproduce E1–E8 | What must the researcher provide for the demonstration, and what does Trader retain? | An example-specific protocol and evidence chain with the unsupported scientific claim stated next to it. | [E1–E8 examples](_packages/trader_research/demonstration_journeys.md) |
| Validate a research protocol (E9) | Can one declared strategy and research question produce a controlled baseline, WFO, robustness, holdout, and review campaign? | A parent protocol, linked child runs, trial lineage, protected holdout, and review artifacts, with any unavailable validation mode explicit. | [E9 protocol-driven validation](_packages/trader_research/demonstration_journeys.md#e9-protocol-driven-validation) |

## The shared path

Every journey follows one hand-off sequence. The researcher supplies the question, data scope, strategy/risk code, and
scientific interpretation. Trader owns bounded contexts, validation, execution ordering, persistence, and explicit
failure states. MCP, Console, and agents can request these services but do not bypass them.

```text
question + falsifier
  -> data scope and quality evidence
  -> strategy/risk source revision
  -> admission and immutable implementation refs
  -> strategy/risk/backtest specification
  -> backtest, paper, or live host
  -> event and artifact evidence
  -> inspection, controls, robustness, and human decision
```

The same strategy contract crosses hosts. `StrategyHost` materializes a cutoff-bound context, validates the returned
output, and keeps persistence and broker authority outside user code:

[Strategy host](https://github.com/JaredTambala/Trader/blob/main/src/trader/strategies/host.py)

<!-- verified: source-excerpt ../src/trader/strategies/host.py -->
```python
context = materialize_strategy_context(
    decision_ts=decision_ts,
    symbols=symbols,
    asset_class=self._asset_class,
    timeframe=self._timeframe,
    lookback=self.required_lookback,
    reader=reader or StoredRecentBarReader(event_store),
    account=PortfolioState(portfolio.positions, portfolio.cash_balance),
)
context = self._with_provider_inputs(context)
result = validate_strategy_output(
    self._strategy.evaluate(context), context,
    evaluation_scope=self._evaluation_scope,
)
```

In a backtest, the reader is an in-memory historical window and the broker is deterministic. In paper or live, the
reader and broker are supplied by the runtime and broker responses become authoritative fill evidence. The strategy
source and `evaluate` contract stay the same; host timing, account recovery, and execution assumptions change. An
invalid scope, future read, duplicate evidence, unbounded output, or raised exception fails before risk admission.

## 1. Author a plain or class-based strategy

**Starting question:** can the idea be expressed as a deterministic function of the bounded information available at
one decision time? **Expected result:** a `StrategyOutput` containing candidate orders (possibly empty), with no SQL,
broker call, mutable portfolio access, or hidden future data.

1. Define the question, symbols, timeframe, decision clock, warmup, initial account, and falsifier. Keep future labels
   in offline research artifacts.
2. Implement a plain producer or a `Strategy.evaluate(context)` method. Use `StrategyContext` windows, immutable
   account facts, and declared provider inputs only. For maintained implementations, follow the
   [strategy authoring workflow](_packages/trader_standard/strategy_authoring.md#maintained-strategies-use-the-same-portable-contract).
3. Return orders through the core output contract. `StrategyHost` validates scope and order shape, derives signal
   identities, and records strategy evidence before risk sees the proposal.
4. Exercise representative cases, including no signal, existing position, missing required input, and an invalid
   output. Construct a fresh instance for a new run; instance state is run-scoped.

The output is a candidate proposal, not an order submission. A host may reject it at risk admission, a broker may
reject or leave it uncertain, and a no-trade result still has useful evidence. The [runtime walkthrough](_packages/trader/runtime_hot_path_and_reconciliation.md#one-replay-decision-in-code-order)
shows the ordered transition and [strategy reference](_packages/trader_standard/strategy_authoring.md) shows the
maintained wrapper.

## 2. Validate and admit managed Python, then cross MCP or Console

**Starting question:** does an untrusted source revision produce the declared behavior twice in bounded fresh workers?
**Expected result:** an immutable implementation version and validation artifact that can be referenced by a
specification, or a retained failed revision whose behavior cases and blockers explain the next fix.

Submit the source bundle, factory name, implementation kind, environment requirements, and one to sixteen named
behavior cases. The managed validator normalizes the cases, runs each in fresh workers, enforces output bounds, and
retains actual versus expected orders. Fixes are new revisions linked to the failed attempt; admission never silently
overwrites evidence and never places an order.

When the request crosses MCP, discover the tool and validate the returned envelope's command, owner, side-effect class,
warnings, errors, and artifact references. A research tool cannot claim broker mutation or raw SQL authority. Console
and agents submit the admitted request to a durable job; the worker derives a deterministic run identity, renews its
lease, and returns a terminal receipt. See the complete [managed research, MCP, Console, and recovery journey](workflows/managed_research_operations.md).

If a response is lost, reconcile the operation or artifact identity before retrying. A failed case, unavailable worker,
expired lease, or forbidden tool call is a visible blocker; an empty successful result must not hide it.

## 3. Run a backtest

**Starting question:** what did this exact strategy/risk/data specification do over the declared historical window?
**Expected result:** a completed or explicitly failed run with enough event and artifact evidence to reproduce the
answer in a fresh process.

1. Retain the dataset manifest and quality report, including security identity, session timing, adjustment policy,
   availability clock, and exclusions. A present-day cohort is not historical membership evidence.
2. Pin strategy and risk validation references, initial cash/positions, costs, slippage, latency, timing, and any
   supplied forecast sequence in immutable specifications.
3. Load bars once, schedule only information available at each decision time, gather the complete strategy output,
   admit risk in order, and apply deterministic broker/portfolio transitions. A later bar cannot be requested from a
   cutoff-bound reader.
4. Wait for the completion barrier and evidence drain before accepting the result. Inspect the run receipt, assumptions,
   warnings, signals, orders, fills, positions, equity, metrics, and provenance. Use the [backtesting execution flow](_packages/trader/backtesting.md#execution-flow)
   and [result fields](_packages/trader/backtesting.md#output-summary-fields) for the exact contract.

Risk rejection and no-trade are valid terminal evidence. A failed cycle is retained in `run_events`; a broker or
artifact-writer uncertainty is `ambiguous` or `reconciliation_required`, not permission to replay blindly. Backtests
use internal fills and declared assumptions, so the result is simulation evidence rather than a venue guarantee.

## 4. Inspect evidence and challenge the result

**Starting question:** which claim is supported by the retained evidence, and which assumption or control could falsify
it? **Expected result:** a reviewable evidence graph and a human decision (`reject`, `refine`, or `continue`) tied to
the exact run and artifacts.

Reopen the immutable run and inspect data quality, implementation admission, strategy/risk specifications, execution
assumptions, event counts, fills, positions, equity, metrics, and completion metadata. Compare policies only when they
share the declared scope, chronology, costs, timing, initial state, and forecast identity. Challenge execution delay,
costs, parameters, concentration, estimation, cohort selection, or data coverage as appropriate. Keep multiple-testing
and holdout boundaries explicit.

Evaluation asks whether the evidence answers the stated question. Adversarial review asks what could weaken it. Missing
review is `not_assessed` or a blocker, never an implicit pass. A successful persisted artifact proves reproducibility;
it does not prove a profitable or calibrated strategy. Use [research review](_packages/trader_research/review.md),
[experiments](_packages/trader_research/experiments.md), and the [research tutorial](_packages/trader_research/tutorial.md#inspect-e1s-research-target-before-fitting-a-model) for artifact and control details.

## 5. Recover or reopen a run

**Starting question:** did the producer finish, and what durable state can be trusted after a restart or lost response?
**Expected result:** the same job/run/artifact identity is inspected and either reopened, retried under a new attempt
after reconciliation, or left blocked with a named unresolved effect.

Research recovery re-reads the durable job, request digest, attempt, lease, produced artifact refs, and terminal receipt.
Console workers use the deterministic identity derived from `job_id` and request digest; an expired lease becomes
`reconciliation_required` until the operator establishes whether evidence was published. Reopening a completed result
does not execute the strategy again.

Paper recovery is a separate boundary. `recover_paper_account` repeatedly reads the scoped broker account, positions,
open orders, fills, marks, and local risk history, then persists a complete baseline before strategy dispatch. Unknown
orders, moving snapshots, scope mismatches, missing marks, or incomplete history block readiness. Read the
[paper recovery contract](https://github.com/JaredTambala/Trader/blob/main/src/trader/runtime/account_recovery/core.py) and [operations recovery decision tree](_packages/trader/operations.md#recovery-decision-tree).

Never convert a missing acknowledgment into success, apply cumulative fills twice, or create a clean-start run to hide
an unknown broker outcome. Reconcile broker truth and event history first; then create a new attempt with the original
identity lineage.

## 6. Move the source to paper or live

**Starting question:** is the target account, order scope, and local history stable enough for one more host cycle?
**Expected result:** a ready recovery baseline followed by host-owned strategy/risk/broker transitions, or a fail-closed
operator state that names the missing evidence.

The source movement is deliberately narrow:

```text
validated strategy/risk revision
  -> backtest specification and retained simulation evidence
  -> operator-selected paper scope + broker recovery baseline
  -> paper host cycles and reconciliation evidence
  -> separately configured live scope + live broker controls
```

Backtest success does not grant paper or live authority. Paper and live hosts use the same `Strategy.evaluate` contract,
but they require account recovery, current marks, broker order identity, reconciliation, and operator controls. The
runtime records created/validated/rejected orders, broker responses, fills, and portfolio snapshots in causal order.
An uncertain broker response stops further dispatch until reconciliation; a research MCP tool cannot clear a halt,
reconcile an account, or submit a live order. Follow [execution behavior](_packages/trader/behavior_atlas.md#scenario-1-one-live-or-paper-cycle),
[operations](_packages/trader/operations.md), and [agent authority](_packages/trader_agents/roles_and_authority.md).

## 7. Reproduce E1–E8 and validate them through E9

**Starting question:** what part of this demonstration is a Trader capability, and what scientific work must the
researcher still implement? **Expected result:** a named question, protocol, source/data lineage, retained run and
review evidence, plus a limitation that prevents overclaiming.

Start with the [E1–E8 demonstration journeys and E9 validation profile](_packages/trader_research/demonstration_journeys.md). Each profile
identifies its question, expected engineering result, Trader-supplied contracts, researcher-owned estimator or policy,
evidence to inspect, and current limit. E1 session labels, E2 continuation, E3 descriptive shocks, E4 pairs, E5
factor residuals, E6 allocation, E7 cross-sectional momentum, and E8 signal decay deliberately share the same
author–admit–specify–execute–review path while differing in data and model ownership. E9 supplies the protocol that
declares and links the validation campaign around a supplied example.

Treat a demonstration as complete only when its declared inputs and evidence are retained and its review state is
explicit. The profile matrix is a reproducibility map, not a claim that any of the eight scientific programmes is
qualified. [Product State](product_state.md) records the current availability boundary.

## Reference map and checks

- [Concepts](concepts.md) explains the terms assumed by these journeys.
- [Research workflows](workflows/research.md) describes deterministic MCP composition and resumable specialist tasks.
- [Managed research, MCP, Console, and recovery](workflows/managed_research_operations.md) follows source admission,
  leases, artifacts, and paper recovery in one flow.
- [Execution behavior atlas](_packages/trader/behavior_atlas.md) shows the cycle, evidence barrier, and recovery
  failure paths with source excerpts.

For this cross-package documentation tranche, run the focused documentation suite from `AGENTS.md`; source excerpts
must continue to match their linked production files and the strict package/link checks must pass.
