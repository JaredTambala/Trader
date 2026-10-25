# Research methods and examples

**Reader question:** what research question does an example address, and what does its evidence establish?

Research is a deterministic evidence workflow around the core execution contracts. The platform supplies bounded data
identity, timing and labels, strategy/risk admission, replay, account and execution semantics, persistence, and review
artifact schemas. The researcher supplies the hypothesis, estimator or model, universe, parameters, null, robustness
budget, and interpretation. A passing engineering check is evidence that a declared operation ran; it is not a claim of
alpha, calibration, realistic costs, or deployment readiness.

## The evidence path

--8<-- "diagrams/flow_research_evidence.mmd"

The diagram is sourced from `trader_research.experiments.implementations`, authoring services, governance orchestration,
and review contexts. Inputs cross one owner at a time:

1. A revisioned hypothesis and data manifest establish the question, falsifier, scope, timing, and expected evidence.
2. Data services persist source identity, session/calendar coverage, quality findings, action treatment, and bounded load
   evidence. The researcher chooses the cohort and labels; point-in-time membership is not inferred.
3. Methodology validates a typed computational contract against declared fixtures. Knowledge citations support the
   method card, but provenance does not admit code.
4. Strategy and risk implementations are isolated, versioned, and admitted independently. A failed revision remains a
   failed revision; editing creates a successor.
5. Experiments freeze strategy/risk/data/prediction identities, costs, execution policy, account policy, and holdout or
   comparison scope, then call core's canonical Strategy → StrategyHost → risk → broker → portfolio path.
6. Core completion and committed evidence are checked before Experiments publishes its own canonical run artifact.
7. Comparisons, Evaluation, and Adversarial reports consume immutable evidence and record limitations. A human decision
   can reject, refine, or continue; it cannot authorize paper/live trading by itself.

See [research capability architecture](_packages/trader_research/architecture.md), [data boundaries](_packages/trader_research/data.md),
[methodology](_packages/trader_research/methodology.md), [experiments](_packages/trader_research/experiments.md), and
[review](_packages/trader_research/review.md) for the owning contracts.

## Method, trial, comparison, and robustness boundaries

A method contract states parameter types and bounds, input/output meaning, warm-up behavior, invariants, and fixtures.
Its validation report answers “did this implementation satisfy the declared contract?” A trial or backtest specification
adds an exact implementation revision, data and timing identity, account/risk policy, costs, and a run identity. A
comparison declares matched scope, null, chronology, statistic, and selection budget; the same forecast identity can be
replayed through different allocation policies. Robustness varies assumptions that could change the claim—delay, costs,
parameters, concentration, estimation, or coverage—and retains each result. Evaluation and Adversarial review ask whether
the evidence supports the stated question and what could weaken it. None of these records rewrites the source run.

A lost response is reconciled by stable operation or artifact identity. Read-only status may be retried within its
bounded deadline; an ambiguous mutation returns `reconciliation_required`. Workers own leases and retries, but an expired
lease is not a permission to replay a potentially committed run. Canonical records are append-only and digest-pinned.

## Reproducibility checklist

For a reviewable run, retain and reopen:

- source revision and environment identity, including representative behavior cases;
- dataset manifest, quality report, calendar/session and action evidence, and information cutoff;
- strategy, risk, prediction/forecast, execution, reservation, financing, and study specifications;
- run ID, completion receipt, committed prefix, orders, fills, positions, equity, metrics, and rejection evidence;
- matched comparison, robustness, Evaluation, Adversarial, and human-decision references.

Reopen in a fresh process. If completion or a required artifact is absent, treat the outcome as incomplete and inspect
before creating a new run identity. The retained receipt demonstrates reproducibility of the declared execution; it does
not establish a scientific conclusion.

## E1–E8 examples and E9 validation boundary

E1–E8 are linked demonstrations of platform capability. E9 documents the reusable validation process that turns a
supplied research idea into a controlled campaign around those examples. Each profile states the research question,
what Trader supplies, what the researcher must implement, evidence to inspect, and the current qualification limit:

- [E1 — equity session momentum](_packages/trader_research/demonstration_journeys.md#e1e9-research-examples-and-e9-validation) uses
  session/action-aware labels and delayed execution; its synthetic example proves label construction only.
- [E2 — single-asset continuation](_packages/trader_research/demonstration_journeys.md#e1e9-research-examples-and-e9-validation)
  exercises completed-bar timing and matched risk/account evidence; no programme-compliant conclusion is qualified.
- [E3 — conditional shock response](_packages/trader_research/demonstration_journeys.md#e1e9-research-examples-and-e9-validation)
  is descriptive event-window evidence unless a separate trading policy is authored.
- [E4 — portfolio of pairs](_packages/trader_research/demonstration_journeys.md#e1e9-research-examples-and-e9-validation) tests
  shared-account, overlapping-leg, borrow, and cost semantics; pair formation remains research work.
- [E5 — factor-residual statistical arbitrage](_packages/trader_research/demonstration_journeys.md#e1e9-research-examples-and-e9-validation)
  composes point-in-time data, supplied forecast replay, constrained execution, and independent review; estimator and
  scientific robustness are still open.
- [E6 — portfolio allocation and estimation](_packages/trader_research/demonstration_journeys.md#e1e9-research-examples-and-e9-validation)
  compares allocators under one frozen forecast identity; fitted covariance and acceptance remain open.
- [E7 — cross-sectional momentum](_packages/trader_research/demonstration_journeys.md#e1e9-research-examples-and-e9-validation)
  exercises synchronized universe/ranking scheduling; present-selected cohorts do not support market-wide claims.
- [E8 — dynamic allocation with signal decay](_packages/trader_research/demonstration_journeys.md#e1e9-research-examples-and-e9-validation)
  is gated on completed E5/E6 forecast and decay evidence; the dynamic model is later research work.
- [E9 — protocol-driven validation](_packages/trader_research/demonstration_journeys.md#e9--protocol-driven-validation)
  compiles a declared strategy, data scope, fold policy, robustness budget, and holdout into linked validation runs;
  baseline, optimisation, sealed holdout, and optimisation-specific audit exist today, while general WFO and broad
  robustness execution remain open.

Read the full [E1–E8 and E9 validation map](_packages/trader_research/demonstration_journeys.md) before interpreting a
result. A completed demonstration can claim that named inputs, code, policies, and evidence were accepted and replayed.
It cannot claim that the strategy has alpha, that a model is calibrated, that costs or borrow are realistic, or that a
backtest authorizes paper/live deployment.

## Research operations

Research jobs are durable operational records, not scientific evidence. Submit, status, cancel, and reconcile are
bounded lifecycle commands; workers own leases, scheduling, and resource limits. Core completion and research artifact
publication are separate barriers. Use the [research operations runbook](workflows/research_operations.md) for commands,
structured logs, cancellation, restart, and `reconciliation_required` handling.
