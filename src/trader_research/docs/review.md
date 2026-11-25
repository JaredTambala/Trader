# Independent Review

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

The Review context owns skeptical evaluation and adversarial evidence. It consumes immutable run, comparison,
robustness, and optimisation references and produces a separate verdict. It does not rewrite specialist artifacts or
selectively omit negative findings.

Evaluation checks evidence completeness, scope comparability, assumptions, data roles, multiplicity, uncertainty,
economic relevance, and unresolved warnings. Adversarial review tests declared variants and stress conditions rather
than changing the hypothesis after seeing protected outcomes.

A coordinator may use the verdict for routing or synthesis, but cannot override it. A promising result may justify the
next prospective stage; it is never itself paper-trading authorization.

## Review workflow

Review starts from exact canonical references rather than a prose summary:

```text
passed run + comparison + optimisation evidence
                  |
                  +-> Evaluation: completeness, comparability, uncertainty
                  +-> Adversarial: declared attacks, variants, stress cases
                                      |
                         separate review artifacts and findings
```

Evaluation asks whether the evidence supports the declared claim. It checks dataset and period roles, assumptions,
multiplicity, uncertainty, economic relevance, and unresolved warnings. Adversarial review asks how the result behaves
when declared assumptions or selected variants are stressed. Neither context edits the run, chooses a parameter, or
silently turns a missing artifact into a neutral finding.

Read the verdict together with its scope, sample size, attack plan, and blockers. “Passed review” means that the stated
review contract completed; it remains distinct from live deployment approval and from broker authority.


## Cross-context evidence join

`EvidenceJoinRef` and `EvidenceJoinResult` define the research-owned seam for a governed experiment. An adapter first
reads each exact canonical record and supplies its pinned hash, immutable revision, bounded lineage projection, status,
limitations, and review fields. `qualify_evidence_join` then checks the proposal, approval, Data scope, strategy
version, run, Evaluation, Robustness, and terminal decision roles against one experiment identity. Missing, stale,
incompatible, partial, and negative producer states remain explicit; a URI or a positive report cannot repair a
mismatched join.

The verifier is pure and does not load a latest record, persist payloads, or grant approval. Its JSON projection can be
retained and reopened by a fresh process, which qualifies lineage reconstruction separately from worker durability,
model behavior, independent producer maturity, and paper-trading admission.

## Decisions when scientific review is unavailable

Governance accepts `BlockedEvidenceBasis` as a distinct human decision basis. It is not a scientific-review report.
The canonical `WorkflowOutcome` must be blocked, have no review verdict refs, and identify the exact source run. The
decision retains its complete structured blockers and hashes, qualified protocol Data and quality references, and every
admitted strategy/risk implementation. Hash drift, unrelated canonical inputs, altered blocker details and agent writes
fail closed. `scientific_review_status` remains `not_assessed`; reject/refine/continue never grant scientific confidence,
deployment readiness or paper admission. Refine and continue retain the blocker basis and require a bounded successor.

## Bounded single-backtest review contracts

The following specifications define the first independently implementable Evaluation and robustness checks. They are
contract decisions with executable arithmetic examples, not registered services or delivered evidence producers.
Single-backtest workflow preflights must continue to report `independent_review_producer_unavailable` until the actual
producer, canonical persistence and MCP authority tests are delivered. Existing optimisation review services retain
their own contracts. These specifications do not accept the broader model-backed Evaluation or Robustness/WFO designs.

### Shared evidence and authority boundary

Research Review owns the semantics. A future producer receives exact `ArtifactReportRef` values, not caller-supplied
metrics: approved protocol and its proposal, completed canonical backtest run, validated specification, qualified Data
manifest/quality report, and admitted strategy/risk versions. Every reference pins its artifact type, canonical URI,
payload hash and available immutable revision. The producer rereads the records and checks their canonical IDs,
owner, producer, requester, actor, run/specification association, Data content identity, implementations and approval.
When the experiment is session-linked, that exact association is preserved; a sessionless run gains no inferred link.
The protocol's approved assumptions and robustness requirements are the plan authority, not free-text instructions
embedded in an artifact, a coordinator summary, or a later tool argument.

The first profiles accept only a declared `baseline` or `robustness` Data role whose evidence access is authorized by
the approved protocol. `selection` and `holdout` inputs, sealed evidence, undeclared data reuse, and claims of untouched
confirmation are outside these profiles. A capability cannot reinterpret a protected role to make a request fit.
Source metrics and fills are untrusted data until canonical lineage and the authorized evidence scope are validated.

Both reports use the existing `evaluation_report` or `robustness_report` artifact family under the Review domain.
`producer_tool` identifies the actual registered producer, `requested_by` retains the workflow/session requester,
and `actor` retains the authenticated invoking role. Evaluation and Adversarial role authority remains distinct;
the Coordinator may request or consume a report but cannot fabricate one or overwrite dissent. Proposed tool names
are not permission to call a tool: registration and the owning role allowlist must be implemented and tested first.

The minimum report payload contract is:

| Field | Required meaning |
| --- | --- |
| `review_profile` | Exact versioned profile below; unknown versions are rejected. |
| `input_refs` | All consumed exact canonical references, including protocol approval and source run. |
| `plan_pin` | Protocol hash and the exact approved assumption/requirement identifier and configuration hash. |
| `claim_scope` | Only the named observed criterion or fixed-path sensitivity; never general strategy quality. |
| `evidence_class` | `prospective`, `staged_prospective`, or `exploratory`, derived from access evidence. |
| `findings` | Named check, source fields, units, observed value, approved threshold and `met`/`not_met`/`not_assessed`. |
| `status` | `completed` when the named check could be evaluated; `blocked` when prerequisites are insufficient. |
| `blockers` | Structured codes and exact missing/incompatible prerequisites, including any unsupported required check. |
| `limitations` | Required bounded inference, data-role, sampling and method exclusions, including negative findings. |
| `statistical_status` | `not_assessed`; neither profile estimates confidence, multiplicity or significance. |

`completed` means computation completed, including a negative `not_met` finding. It is not a positive scientific
verdict. A missing check has `not_assessed`, never `met` or `not_met`. If additional required protocol checks are absent,
the overall report stays `blocked` while retaining any valid completed findings. A consumer must inspect the findings,
blockers and claim scope rather than convert transport success or report presence into review approval. Current join
and Console consumers must be verified against these distinctions as part of producer delivery.

An unknown profile, malformed plan, unauthorized request, mismatched canonical identity or non-finite numeric field
returns an actionable failure without saving a valid report. A resolvable approved plan with missing required evidence
may produce a blocked report containing expected pins and explicit missing evidence; it must not pretend the absent
record was read. Exact retries resolve the same content-addressed payload. All input hashes, plan configuration,
provenance, findings and limitations contribute to report identity; changed inputs or findings cannot overwrite it.
The canonical loader must reconstruct and validate that identity after a fresh process.

### Evaluation: declared observed-return floor

The minimum Evaluation profile is `single_backtest_observed_return_v1`. Its sole question is whether the canonical
run's observed `summary.total_return` meets an explicitly approved floor. Returns and the threshold
are dimensionless fractions: `0.02` means two percent. The exact comparison is `observed >= minimum_total_return`;
equality meets the criterion and no hidden rounding tolerance applies. The threshold has no default and is not inferred
from prose, a market benchmark, a positive result, or the producer's judgment.

An explicitly approved exploratory comparison is allowed, but a floor chosen after seeing this result must be labelled
`exploratory` and cannot satisfy a prospective requirement. The evidence-access classification rules below apply to
both profiles. An approval record alone establishes authority, not the historical visibility of performance evidence;
neither an approval timestamp nor an absent access log proves that the threshold was chosen prospectively.

The protocol must carry one approved material assumption whose value explicitly names `review_profile` and finite
`minimum_total_return`; the report pins that assumption and its approval. This uses the existing immutable protocol
and approval envelope. Producer implementation must validate this closed configuration, rejecting unknown keys,
booleans, missing values and non-finite numbers before computation. The canonical `summary.total_return` is the source
metric; no optimisation selection score, reconstructed headline or substitute return field is accepted.

The producer also requires completed, blocker-free execution and the run's exact validated input chain. If an approved
question requires statistical confidence, population generalization, a benchmark comparison, multiple-testing
correction or an independent robustness conclusion, this profile cannot answer it: record
`unsupported_required_review_check` and retain the report's blocked status. Even a met floor supplies only an observed
criterion finding. It cannot clear missing robustness evidence or establish profitability or paper-trading admission.

Golden cases below are executable design oracles for the scalar comparison after canonical validation. They do not
mock a producer or count as persistence/authority qualification. The package documentation doctest check executes them:
`tests/cross_package/documentation/test_package_documentation.py::test_doctest_examples_execute`.

<!-- verified: doctest -->
```pycon
>>> from decimal import Decimal
>>> def observed_return_finding(observed, floor):
...     if observed is None:
...         return "not_assessed"
...     value, limit = Decimal(observed), Decimal(floor)
...     if not value.is_finite() or not limit.is_finite():
...         raise ValueError("review metric and threshold must be finite")
...     return "met" if value >= limit else "not_met"
>>> observed_return_finding("0.03", "0.02")
'met'
>>> observed_return_finding("-0.01", "0.02")
'not_met'
>>> observed_return_finding("0.02", "0.02")
'met'
>>> observed_return_finding(None, "0.02")
'not_assessed'
>>> observed_return_finding("NaN", "0.02")
Traceback (most recent call last):
...
ValueError: review metric and threshold must be finite
```

The absent-metric case must retain `review_metric_unavailable`; it is blocked even though the arithmetic oracle returns
`not_assessed`. A finite negative result is a completed adverse finding, not unavailable evidence. A hash mismatch,
cross-run metric, changed floor after approval or protected Data role must fail before this calculation. The producer
task owns those contract, MCP and actual Postgres recovery tests; this spike does not mark them passed.

### Robustness: fixed-path incremental fee stress

The minimum Adversarial profile is `single_backtest_fixed_path_fees_v1`. It asks one bounded question: would the observed
return on the same retained trade path meet a declared floor if the fees paid during the measured interval were
multiplied by an approved factor? It is an accounting sensitivity, not a new execution simulation. It holds trades,
positions, prices, slippage and capital decisions fixed and makes no claim about changed fills, liquidity, strategy
feedback, funding, capacity, drawdown, WFO performance or other attacks.

One immutable `RobustnessRequirement` uses `attack_type="fixed_path_fee_sensitivity"`. Its closed `configuration`
contains `review_profile`, finite `fee_multiplier > 1`, and finite `minimum_stressed_return`, all explicitly approved
through the parent protocol's material-assumption authority. Neither multiplier nor floor has an implicit default.
The producer does not author or approve this requirement. Configuration outside the accepted envelope, or a changed
threshold after observing results, requires a newly approved successor identity. This narrow deterministic contract
does not settle the pending Robustness/WFO agent's broader plan, tool or authority decisions.

Let `R` be the canonical total return, `E` the strictly positive equity at the exact start of that return interval,
`F` the strictly positive total fees for fills in that same interval, and `m` the approved multiplier. The check is
`stressed_return = R - (m - 1) * F / E`, compared inclusively with the approved floor. The producer must resolve the
canonical equity interval and fee-bearing fill ledger, validate its currency and timestamp boundaries, reconcile the
fee sum with the retained run, and verify the source return convention before applying this formula. Initial cash
must not silently substitute for start equity, and fees before the first measured equity snapshot must not be counted
twice. Cash flows, incompatible return conventions, unavailable ledger/interval/currency evidence, negative fee rebates
or zero total fees make this profile unsupported or uninformative and therefore blocked. Summary-only arithmetic
without that evidence is not a genuine report.

Evidence classification follows retained access receipts, not a caller-selected label or wall-clock timestamp alone:

- `prospective`: exact configuration was approved before any result-bearing evidence for this scope was exposed;
- `staged_prospective`: declared development evidence was visible, but the exact judged scope remained protected until
  authorized execution and access;
- `exploratory`: results for the judged scope were already available when the configuration was selected. This must be
  disclosed and cannot satisfy a requirement for prospective confirmation.

Missing access evidence prevents a prospective claim and is a blocker until its classification is established. The
first producer may support an explicitly approved exploratory check; it must not silently downgrade a prospective
requirement to exploratory. Classification never grants access to the unsupported `holdout` or `selection` roles.

The following arithmetic oracles assume the interval, ledger, authority and access checks have already succeeded.
They are verified by the same package documentation doctest check, not by a fake scientific producer.

<!-- verified: doctest -->
```pycon
>>> from decimal import Decimal
>>> def fixed_path_fee_finding(return_value, equity, fees, multiplier, floor):
...     if any(value is None for value in (return_value, equity, fees)):
...         return (None, "not_assessed")
...     r, e, f, m, limit = map(Decimal, (return_value, equity, fees, multiplier, floor))
...     if not all(value.is_finite() for value in (r, e, f, m, limit)):
...         raise ValueError("fee stress inputs must be finite")
...     if e <= 0 or f <= 0 or m <= 1:
...         return (None, "not_assessed")
...     stressed = r - (m - 1) * f / e
...     return (stressed, "met" if stressed >= limit else "not_met")
>>> fixed_path_fee_finding("0.03", "10000", "50", "2", "0.02")
(Decimal('0.025'), 'met')
>>> fixed_path_fee_finding("0.03", "10000", "150", "2", "0.02")
(Decimal('0.015'), 'not_met')
>>> fixed_path_fee_finding("0.03", "10000", "100", "2", "0.02")
(Decimal('0.02'), 'met')
>>> fixed_path_fee_finding("0.03", "10000", None, "2", "0.02")
(None, 'not_assessed')
>>> fixed_path_fee_finding("0.03", "10000", "0", "2", "0.02")
(None, 'not_assessed')
>>> fixed_path_fee_finding("0.03", "10000", "NaN", "2", "0.02")
Traceback (most recent call last):
...
ValueError: fee stress inputs must be finite
```

Missing fees retain `fee_interval_evidence_unavailable`; zero fees retain `fee_stress_uninformative`. Invalid plan
configuration is rejected before the oracle; its defensive `not_assessed` return is not permission to persist a valid
plan. A known adverse stress retains the measured value and `not_met`. If this check succeeds but another required
attack is missing, preserve both the completed finding and `unsupported_required_review_check`; the report remains
blocked. The first producer implements only this check. New attack engines, statistical estimators, fold planners and
model-backed critique need separate atomic work before implementation.

## Next bounded inference claim and evidence standard

The next statistical procedure is a **paired stationary-bootstrap lower confidence bound for mean net daily excess
return**, under a prospectively fixed single-candidate protocol. This is a design decision for subsequent work, not an
implemented producer, an accepted Evaluation Agent architecture, or evidence that any current strategy works. The
Evaluation Agent architecture remains separately governed by its standard architecture record; the existing
[Robustness & Walk-Forward design](../../../plans/agent_designs/robustness_walk_forward.md) retains plan and attack
ownership. A manual exploratory run cannot acquire a confirmatory label by being passed to this future procedure.

### Existing capability audit

| Existing surface | What it establishes | What remains missing for this claim |
| --- | --- | --- |
| Observed-return floor and fixed-path fee profiles above | A declared observation or arithmetic sensitivity on one retained path | A sampling distribution, dependence-aware uncertainty and a protected prospective test |
| `generate_parameter_optimization_report` | Exact selected specification, sealed holdout association and required risk telemetry | A statistical rejection rule; its `passed` status is a lineage verdict, not significance |
| Parameter optimization plan and complete trial ledger | Selection/holdout separation, selected child lineage and disclosed search | Selection-adjusted inference, leakage-free repeated holdout use and uncertainty |
| `run_multiple_testing_report` | Benjamini–Hochberg adjustment of supplied, family-aligned p-values under an approved method contract | Valid upstream p-values, their assumptions, and a complete search family; adjustment cannot repair invalid inputs |
| Evidence join and Console decision basis | Exact producer/run/approval lineage and explicit `not_assessed` blockers | A genuine statistical producer and its authorized evidence-access record |

### Claim, assumptions and decisions

The unit is a predeclared UTC daily observation for one continuously traded crypto portfolio and a separately pinned
benchmark backtest over exactly the same dates, currency and cost convention. Define `d[t]` as the candidate's net
simple return less the benchmark's net simple return. The estimand is the mean of this difference under the declared
stationary data-generating regime. The one-sided null is `mean(d) <= delta`, where `delta` is an approved economically
meaningful daily excess-return threshold. The threshold, benchmark, implementation parameters, dates, alpha, seed,
resample count, expected block length, minimum sample size and sensitivity block lengths must be fixed before protected
outcomes are accessed. There are no inferential defaults chosen after looking at returns.

The procedure assumes weak dependence, stationarity and sufficient finite moments for the mean; it does not establish
those assumptions from a profitable curve. Resample paired daily differences in geometrically distributed contiguous
blocks, preserving their joint timing. Retain the exact algorithm version and random generator. For each replicate,
calculate the mean minus the observed mean; the basic one-sided lower bound is the observed mean minus the
`1-alpha` quantile of those centered replicates. Reject the null only when that bound exceeds `delta`, all predeclared
sensitivity checks satisfy their acceptance rule, and the evidence contract is eligible. Otherwise report `not_rejected`
or `not_assessed` with reasons; neither means the strategy has been proved ineffective. This method choice follows
[Politis and Romano, The Stationary Bootstrap (1994)](https://www.tandfonline.com/doi/abs/10.1080/01621459.1994.10476870),
whose stationary, weak-dependence setting is an assumption to review, not a universal model of markets.

The first profile permits exactly one prospectively registered candidate/benchmark hypothesis with disclosed prior
research. Optimized winners, repeated testing on the same holdout, an incomplete search ledger, or multiple candidate
claims are unsupported and must block this profile. Benjamini–Hochberg availability alone does not authorize a wider
family. Prior selection or exploratory result access requires a new protected stage and a separately reviewed selection
policy; do not relabel the old observations. Only the protocol-authorized protected-data reader may release the pinned
outcomes, recording the access before computing the report.

### Required evidence and qualification

A canonical paired-return input must pin both runs, specifications, Data snapshots, equity interval boundaries,
transaction costs, currency, daily calendar, external cash flows, sampling rules and source digests. Missing days,
unexplained cash flows, zero/non-finite equity, changed data, incompatible calendars, unreconciled fees or ambiguous
return conventions block calculation. No interpolation or silent dropping of observations is allowed. The first profile
excludes equities with trading-calendar complications, leverage-changing cash flows, Sharpe-ratio claims, tail-risk
claims, regime extrapolation, capacity, live profitability and general robustness/WFO conclusions.

Qualification must cover exact arithmetic and seeded reproducibility, correlated synthetic processes with predeclared
coverage tolerances, short/degenerate series, invalid protected access, selection contamination, hash drift and negative
findings. Simulation validates the implementation against its stated assumptions; it cannot validate those assumptions
for a market dataset. Keep separate atomic delivery for the paired-return evidence producer, inference producer,
role-scoped MCP adapter, and Console projection. Only a completed genuine producer may replace `not_assessed` for this
named claim. No implementation or agent-architecture acceptance is implied by this specification.
