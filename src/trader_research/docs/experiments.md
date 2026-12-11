# Experiments

The Experiments context owns the implementation catalogue, validation, immutable strategy/risk/backtest specifications,
canonical backtest execution, comparison, parameter optimisation, and optional tracking projection.

Execution consumes exact passed implementation and specification versions plus explicit dataset evidence. Runtime code
does not infer missing scientific choices. Backtest results preserve scope, assumptions, warnings, trades, performance,
and provenance. Comparisons reject or disclose incompatible scopes rather than silently ranking unlike runs.

## Review projection boundary

Evaluation, multiple-testing, and Adversarial/robustness artifacts remain owned by their producer contexts. The Console
consumes a typed `research_review_evidence` projection keyed by exact run identity; it receives artifact identity,
producer, digest, claim scope, protected-data roles, limitations, blockers, and status. Missing or incompatible
references are first-class review outcomes. Optimisation reports can explain search and selection, but their projection
always records `independent_confirmation: false`; a Console review cannot upgrade exploratory output into independent
confirmation. Multiple-testing output that is not persisted as a run-linked artifact remains unavailable.

`OptimizationEngine` is the provider-neutral suggestion boundary, `OptimizationTrialExecutor` runs one exact trial,
and `ExperimentTrackingSink` receives a non-authoritative projection. The built-in grid/random engines, optional Optuna
adapter, and MLflow sink all implement these inward-owned ports; experiment logic never queries the tracking sink to
decide canonical state.

Optuna qualification uses a dedicated non-`public` schema and writer role. Its sampler state is provider state, not the
canonical trial ledger; every suggestion and terminal trial remains recorded by Trader.

## From implementation to evidence

Component search keeps the implementation and validation references alongside the definition pins.
Read the exact implementation to inspect its runtime requirements. This keeps repeated Python environment
manifests out of discovery. If the response reports `omitted_for_size`, narrow the search to find other
versions. Search alone cannot authorize reuse.

The Console authoring boundary consumes this evidence without taking ownership of admission. A draft carries the exact
implementation version ID, implementation kind, source hash, passed validation-report ID, strategy or risk
specification ID, and the reuse/adaptation/authorship decision. Console preflight compares the nested report IDs and
hashes, rejects blocked reports, and may call a deployment-supplied resolver to re-read the research artifact store.
The immutable Console definition stores the complete projection, so a later review can reconstruct which admitted
source and validation evidence were selected. Import paths and serialized callables never cross this boundary.

A falsifiable `HypothesisBrief` is the upstream intent boundary. It is persisted as an immutable, revisioned
`hypothesis_card` by the governance context before downstream Data and Strategy work begins. The brief carries the
question, mechanism, falsifier, intended universe/timeframe, typed data requirements, strategy intent, risk intent,
assumptions, expected evidence, and an explicit decision rule for each outcome. Consumers receive a digest-pinned
reference and must re-read the canonical brief; they must not copy or silently replace its scope, implementation
intent, or decision.

An experiment is reproducible because each stage names its inputs instead of filling in scientific choices implicitly:

1. Resolve one exact implementation version and passed validation report.
2. Create strategy, risk-stack, and backtest specifications with dataset, model, cost, period, and execution
   assumptions pinned, including the explicit shared-account admission policy.
3. Validate the specifications and persist their identities before execution.
4. Run the declared specification and persist the canonical run, trades, metrics, warnings, and provenance.
5. Compare only compatible scopes, or return explicit differences and unknowns.
6. Treat optimisation and tracking projections as evidence about the declared search, then send the run to independent
   Evaluation and Adversarial review.

For a qualified Data manifest, step 3 also seals `replay_data_identity`. Step 4 re-reads the exact scope before invoking
`BacktestRunner`; the run receipt records the qualified digest, observed digest, row counts, source semantics, and
validation time. Any bar-content, source-policy, partial-reload, or post-inspection mutation fails closed with a
machine-readable `replay_data_identity_*` error. The existing backtest scope fingerprint remains a comparison identity;
it does not replace this Data-owned qualification contract.

Funded and finite-credit account selection now travels through canonical specifications, validation, execution and
fresh-process reopen. See [policy inputs](usage.md#retained-account-admission-policy) and the
[executable account journey](tutorial.md#choose-and-observe-account-admission-policy). Changes to capacity assumptions
produce new specification identity; optimisation children inherit the sealed parent policy. This admission allowance
is distinct from financing accrual and scientific acceptance.

The context owns execution mechanics, not the scientific conclusion. A successful backtest proves that the declared
simulation completed; it does not prove live profitability or authorize paper trading.

## Approved experiment-to-job handoff

The registered MCP tool `research_create_experiment_protocol_proposal` accepts an `ExperimentDesignRequest`. Research records an immutable proposal (`ExperimentProtocolProposal`) with the proposed protocol, design digest, requester, proposer and requested approvals. The PostgreSQL projection `research_experiment_protocol_proposals` exposes those identities for lookup. An agent can submit a design and request a decision. It cannot approve the proposal on the researcher's behalf.

`apply_experiment_protocol_approvals` requires exactly one terminal decision for every requested approval. The approver must match the requested person, and the decision must preserve the subject, assumption and requester. A rejection produces a blocked protocol. A missing, mismatched or duplicate decision fails validation. Even an approved protocol requires a separate job handoff before any experiment runs. See the [proposal and approval service](../governance/orchestration/proposals.py) and [PostgreSQL projection](../infrastructure/postgres/projections/experiments.py).

`submit_approved_experiment_job` is the deterministic boundary between an
operator-approved `ExperimentProtocol` and durable execution. Its inputs are
typed, digest-pinned `ArtifactReportRef` values for the canonical
`ExperimentProtocolProposal` and approved `ExperimentProtocol`; callers do not
send a copied protocol payload. The service re-reads both records, checks that
every approval decision matches the requested approver and proposed design, and
revalidates every implementation and Data reference before admission. It then
persists one source-free `experiment_job_request` containing the exact
proposal, protocol, implementation, and Data evidence references before
admitting one `ResearchJob` through the durable lifecycle service.

The handoff accepts the workflow executor or Quant Research Supervisor actor. The explicit human path additionally
requires a candidate reference owned by that same human and bound to the approved design; it retains the real human
actor instead of impersonating a research agent. Existing supported MCP submissions keep their original authority
contract. Human execution requires matching trusted code/environment pins at both admission and the worker. Exact repeats return the same request and job; changed proposal,
approval, scope, code, environment, or actor identity fails closed. A repeat
with changed execution pins cannot create another attempt for the same proposal;
an already-terminal job is returned for reconciliation or review. This boundary
grants no worker, broker, evaluation, robustness, or paper-trading authority.
The worker slice consumes the request and re-reads the pinned Data manifest to
validate replay identity before invoking the canonical backtest.

The integrated UJ-08 qualification adds the Console-side
`ApprovedExperimentBacktestExecutor` at the worker boundary. It resolves the
source-free request, rereads proposal and approval records, revalidates every
Data and implementation reference, and checks the returned `backtest_run`
receipt before retaining success. Evaluation and Robustness records remain
independent producer-owned artifacts; their absence, negative result, or
identity mismatch remains visible to `EvidenceJoinResult`. The public Postgres
campaign reconstructs its full chain from canonical storage in a fresh process.
Single-backtest independent review producers are currently unavailable: separate
branch preflights retain typed blockers in the canonical terminal outcome rather
than writing simulated review artifacts. Model-backed handoff and scientific
review remain separate feature limits.

The [bounded single-backtest review contracts](review.md#bounded-single-backtest-review-contracts) specify a first
observed-return criterion and fixed-path fee sensitivity, with explicit evidence prerequisites and arithmetic oracles.
They do not register independent producers or clear the current workflow blockers. A successful deterministic run
cannot substitute for those reports, and a completed adverse finding must remain distinct from missing evidence.

The worker producer uses the same canonical specification and execution services
as other research backtests. It records real strategy/risk/backtest artifacts,
seals the approved request reference and digest in specification runtime limits,
and calls `run_backtest_specification` with an admitted `run_id` and
`progress_callback`. The service always checks retained-run provenance, including
explicit run identities, before returning an idempotent receipt. Errors after
runner execution begins are classified as ambiguous; failures to retain a run
receipt likewise require worker reconciliation. Unsupported or conflicting
approved cost semantics fail during compilation before the runner starts.

## Optimisation and projection boundaries

`OptimizationEngine` suggests candidates, `OptimizationTrialExecutor` runs one exact candidate, and the canonical trial
ledger records every suggestion, result, failure, and selected candidate. Optuna and MLflow are optional provider
adapters. Tracking projections help operators inspect runs but are non-authoritative and are never queried to decide
whether canonical work passed.

## Verification ownership

Package-owned contracts live under `tests/trader_research/experiments/`. Implementation catalogue and maintained
template suites verify bounded discovery, trust tiers, exact source disclosure, comparison evidence, family filters,
and real maintained entrypoints. Optimisation is separated into canonical workflow/selection, source and dependency
isolation, and Optuna provider-profile contracts. The provider-profile suite validates configuration without opening a
database connection; the separately marked Postgres projection suite verifies typed plan, run, trial, and authority
rows against the guarded local database. Prediction-binding contracts remain here because they protect canonical
strategy specifications, deployment and mapper pins, and dependency revalidation; ML deployment records are
collaborators owned by the ML context. These tests do not treat tracking projections or optimisation selection as
independent evaluation.

## Deterministic hypothesis-to-candidate handoff

`create_strategy_candidate_handoff` is the research-owned handoff from a resolved
`HypothesisBriefHandoff` to one reviewable strategy/risk candidate. It re-reads
the canonical accepted brief and required digest-pinned Data manifest/quality references, requires a catalogue comparison whose decision authority is
Strategy Engineering, and requires independent passed validation reports for the
strategy implementation, strategy specification, and ordered risk stack. The
persisted `strategy_candidate_handoff` contains references and decisions only:
it carries no source code, execution authority, broker permission, or model
acceptance claim. `resolve_strategy_candidate_handoff` revalidates every edge and
fails closed when a report is missing, blocked, stale, or points to an
incompatible specification. This deterministic boundary is qualified by
`tests/cross_package/workflows/test_candidate_handoff.py`; the controlled
third-party-model qualification remains distinct from the manual Console workflow. The Console adapter retains a
human-reviewed comparison identity, exact admitted versions and one saved Data scope before invoking this creator.
Data references are required in every candidate creation and resolution; there is no fallback for old unpinned input.

## Session-associated experiment execution

An experiment may explicitly associate with an existing canonical `research_session`. Pass `session_ref` to
`create_experiment_protocol_proposal` (or its MCP tool), with both `metadata.payload_sha256` for the full canonical
payload and `metadata.session_digest` for immutable session content. The service re-reads the record and verifies
its producer, authority, payload hash and session digest. For this path, `requested_by` is the session ID and every
requested protocol approver and actual approval decision actor must be the session operator. Registration and terminal
outcome rereads both check this authority; an approved protocol cannot carry another actor's decision. This association
is evidence; it does not grant execution rights.

The reference participates in protocol/proposal identity before approval. Approval preserves it; job admission and
the worker re-read it. `ExperimentJobRequest.session_ref` retains the exact association, and `ResearchJob.request_ref`
and `request_digest` bind that request. The canonical run retains it under
`bundle.provenance.backtest_specification.runtime_limits.session_ref`, beside its exact experiment-job request pins.
`WorkflowOutcome.session_ref` must match the approved protocol and every produced backtest; outcome recording checks
the run's exact approved request and publishes session ID/digest metadata for existing read projections. Removing or
swapping any link fails closed. A null reference remains explicitly sessionless even if a session exists nearby.

`tests/cross_package/qualification/test_postgres_experiment_session_lineage.py` verifies public MCP proposal, approval
registration, job admission, actual BacktestRunner execution, outcome recording and fresh-process canonical recovery
for both linked and sessionless execution. It uses the explicit disposable `UJ08_PG_*` profile; `UJ08_REQUIRED=1`
fails rather than skips missing configuration. This does not publish a graph or qualify model/scientific review.

## Human-authored prospective experiment

`experiments.human_proposals.create_human_experiment_protocol_proposal` derives an exploratory single-backtest design
from the human-owned accepted brief, exact candidate, Data and explicit execution assumptions. It preserves the human
actor, pins canonical objective/input identities, and reuses governance validation and immutable proposal persistence.
It never approves or executes the design. The agent-owned proposal entry point keeps its existing authority. The
first manual path supports one single-symbol Data requirement, unfiltered replay and exact reuse; filtered-source replay, selection,
optimization and protected holdout need separately supported contracts. Console presents the proposal for an explicit
human decision before its canonical job admission.

`publish_manual_experiment_outcome` retains a one-step canonical workflow and an explicit blocked scientific outcome
for a genuinely produced manual run. It pins the request, proposal, approval, candidate, Data and run; independent
Evaluation and Adversarial reports remain missing. Idempotent publication never rewrites prior human intent or approval.
This supplies the canonical basis for a human reject/refine decision without manufacturing scientific acceptance.
The human experiment count (`max_runs=1`) and replay bar budget (`runtime_limits.max_bars`) are distinct; the worker
compiler preserves both instead of interpreting one experiment as one replay cycle.

Backtest-specification validation rejects unsupported fill-model labels (including the former `next_bar`) and nonzero
`latency_ms`: timestamps alone do not establish later-price execution. The core `RecordedOpenPolicy` is an explicit
Python extension; these research specification adapters do not yet transport it. Historical artifact reads are
unchanged, and an unsupported saved specification needs a new explicit revision before execution.

## Match forecasting targets to execution

Use Data's executable label series for a supplied decision/entry/exit policy. Its raw entry and exit follow the same
selector as replay, and its gross holding outcome applies the same split/dividend share arithmetic. Freeze the policy
before scoring, retain excluded windows and gate training by each label's `available_at`. An optimistic zero-delay
label is a different policy from a full-minute or intervening-hour label. Multi-period requests must declare each
exit; the service does not choose the best horizon. Statistical event-study responses remain descriptive evidence.
Net costs, financing, portfolio mandates and actual order outcomes belong to the funded backtest, not this label.

## Replay supplied forecasts across policies

`SuppliedForecastSequence` retains actual supplied scalar forecasts under a core `ModelIdentity`, exact recorded-open
policy, `simple_return` units and either expected gross or expected residual return semantics. Each `SuppliedForecast`
pins its `ExecutableLabelRequest`, symbol/security, observation cutoff, availability, value and input/risk identities.
Cutoff must precede availability, and availability must be no later than the decision. Duplicate security/date/horizon
entries, inconsistent mappings or mixed input cuts reject before retention. Classification is explicitly
`engineering_fixture` or `supplied_unvalidated_forecast`; retention cannot validate an estimator.

`retain_forecast_sequence` persists a content-addressed Experiments artifact. `load_forecast_sequence` revalidates all
values and identity. Its `read(ForecastReplayRequest)` returns fresh core `PredictionBatch`/`PredictionObservation`
values at an exact decision, requiring the complete requested security/horizon set, execution/return semantics and
input/risk identities to match. Missing decisions do not carry forward; revised forecasts receive a different sequence
ID. Consumer mutation of one batch cannot change another consumer's input. Supplied windows are targets, not realised
future returns. The source asserts provenance; this service does not inspect an estimator's hidden training process.

E5→E6 and E8 comparisons can now replay the same forecast stream through different supplied target policies; E1/E7
can reuse it for forecast studies, and E4 only for calibrated return forecasts. E2/E3 do not need invented forecasts.
A target producer can read its exact decision batch and return contributions to `TargetRebalanceStrategy`; account
netting/risk/execution remain in that normal runtime. No new agent, model trainer or alternate execution engine exists.

## Reproducible custom Python modules

Use `PythonSourceBundle` and `capture_python_environment` from `trader_research.experiments.implementations` for
researcher-written strategies and risk managers. Register through the existing kind-specific service with
`runtime_requirements={"python_bundle": bundle.to_dict()}` and `source_code` equal to the declared entry module.
The existing `factory_name`, parameter schema and specification parameters remain authoritative; the bundle also pins
named random seeds. Strategies receive a `seeds` factory argument when declared. No catalogue entry or platform edit
is needed for each idea. Supply scientific packages in the execution environment before capture; Trader never installs
dependencies during a run. This qualified profile uses NumPy, pandas and SciPy and records all installed versions.

Validation checks every module and exercises the normal kind-specific fixture. Execution verifies the same environment
and code identity before importing any bundle source. Modified helper source or dependency locks produce new identities;
a missing/changed installed environment fails explicitly. Reopen canonical implementation and validation references,
not a mutable source directory. Helper module state is fresh for each constructed run/trial. Fresh-process source and
numerical execution checks live in `tests/trader_research/experiments/test_python_bundles.py`.

Admission fixtures are engineering checks, not E1 scientific acceptance. Follow the [custom Python tutorial](tutorial.md#author-a-custom-python-strategy)
for the user-code boundary and Linux managed-isolation profile; resource-failure qualification is covered by `test_managed_supervision_linux.py`; the complete E1 study is not yet qualified.

## Custom producer observations and diagnostics

Custom `evaluate(context)` returns `StrategyOutput`, including independent `PredictionObservation` values with
`ObservationProvenance` and finite `StrategyDiagnostic` scalars. Bare order sequences are rejected. The host checks
result bounds, semantic value/unit validity, exact decision clock, availability and expected-return fit identity before
writing any evidence. The existing `prediction_events` table retains the admitted implementation reference, complete
observation payload and diagnostics whether or not orders are generated. Custom rows have no fictitious model or
deployment ID. Scientific fit validity and arbitrary reference resolution remain the producer/study's responsibility.

This enables E1 forecast/fit inspection, E2 explicit scores/ranks, E3 descriptive no-trade observations, E4 named pair
subjects without claiming pair lifecycle, and E5–E8 preservation of calibrated-input declarations for later allocators.
It does not implement those estimators, calibration checks or the portfolio/multi-horizon contracts. Follow the
[executable authoring tutorial](tutorial.md#retain-a-forecast-even-when-the-decision-is-not-to-trade).


## Managed Python execution profile

`runtime_requirements.execution_profile="linux_bwrap"` selects the real Linux namespace worker for custom strategies
and risk managers. Source import, factories and callbacks all execute there; only detached JSON inputs/results cross
the boundary. Existing research validation and canonical backtest services route by the pinned profile. Missing runtime
support fails closed. `trusted_local` is the recorded registration default and retains ordinary process authority.
Changing the profile changes canonical identity; old profile-less records require readmission, without compatibility
translation. Host prediction bindings and maintained raw Strategy adapters remain trusted-local only.

Actual OS integration tests in `tests/trader_research/experiments/test_managed_python_linux.py` verify host secrets and
files, future-data files, inherited descriptors, runtime writes, database/external network access and worker lifetime.
The adversarial fixture intentionally bypasses AST admission. Numerical bundles run inside the same boundary with
NumPy/pandas/SciPy and environment verification. This enables the E1–E8 researcher-code authority boundary, while
managed workers enforce pinned budgets and retain terminal failures; experiment science and full Console acceptance remain separate.

### Researcher-owned behavior oracles

Use `submit_python_revision` with `BehaviorCase` inputs when admitting a real idea, instead of relying only on
registration's generic smoke fixture. The [tutorial](tutorial.md#check-an-editable-revision-against-your-own-inputs)
shows the editable Python path. Entry-rule and risk-cap revisions can be compared against exact expected orders,
with failed evidence retained. For E1 this enables the author/check/fix step before historical experimentation;
E2–E8 can use the same mechanism for their own strategy/risk code. It does not supply missing data, models,
scientific hypotheses, multi-cycle behavior coverage or robustness acceptance for any experiment.

### Integrated Python authoring qualification

The runnable [Python research journey](../../../examples/python_research_journey.py) uses editor-visible strategy
and risk modules, a deliberate failed expectation, immutable corrected revisions and four canonical managed trials.
It retains controlled bars in PostgreSQL, selects an explicit full-minute delayed recorded open, charges fees and
slippage, compares entry/risk edits, repeats a stateful strategy with fresh state and reopens exact run digests.
`tests/cross_package/workflows/test_python_research_journey_postgres.py` independently checks fill and account
arithmetic. These are execution and reproducibility oracles, not provider-data qualification or scientific E1.

## Pure component implementation checks

An accepted momentum/reversal rule or capped allocation method can now enter the existing Python revision lifecycle.
The implementation kind selects a pure core protocol, while the exact Methodology definition selects configuration
and independently generated expected outputs. A trusted application composes the evidence resolver and human decision
service; Experiments does not import Methodology or read another context's tables.

The component branch reserves the authorized attempt before registration:

<!-- verified: source-excerpt ../experiments/implementations/component_authoring.py -->
```python
        reservation = outcome.reservation
        if outcome.replayed:
            return _replayed_outcome(reservation, artifact_store, authority)
        deadline = time.monotonic() + reservation.timeout_seconds
        binding["reservation_id"] = reservation.reservation_id
```

The exact retry returns retained implementation/report evidence. A new attempt pins source, environment, configuration,
definition, formal report, cases and validator identity. Its deadline covers all workers in the campaign. The checker
compares complete typed values twice, including failure statuses, raw/ranked score stages, constituent digests,
eligibility and selection explanations, capped weights and residual cash. It also sends required invalid inputs into
the actual worker parser and retains the resulting failure receipts. Decimal outputs remain canonical strings.

This detects the deliberate composite result 0.8 where the independent answer is 0.2, and an uncapped 50/50 book where
40/40 plus 20% cash is required. Both failed versions remain inspectable when corrected source is admitted against
the same unchanged case set. These are mathematical and execution checks, not evidence of predictive power or profit.
`tests/trader_research/experiments/test_component_authoring.py` exercises the real worker and separate synthetic human
adoption. `test_postgres_component_authoring.py` reopens a real completed campaign in a fresh interpreter and adopts
its exact durable results without relaunch. Both require actual Linux isolation; the latter also requires the guarded
disposable development database.

## Frozen prospective studies

The public Python interface now supports `StudyDesign` through `trader_research.governance` and `freeze_study_protocol` through `trader_research.experiments`.
It extends research beyond the Console's existing single exploratory proposal form. A study declares one primary
variant and at most two named structural alternatives, their source equations and estimator identities, exact admitted
strategy/risk specification validations, chronological development/validation/final dates, explicit proposed split
fractions and rationale, null, main statistic, decision rule, horizon, execution delay, base costs, starting cash,
fixed components and amendment policy. There are no implicit 60/20/20 or cost defaults. Proposed fractions are editable
choices; explicit dates govern execution, and actual observation proportions require a data audit.

Freezing rereads admitted code evidence and seals the strategy/risk specification and validation hashes. Their existing
lineage pins immutable Python source bundles and environments. Data need not exist yet. The attributed human owner
receives a content-addressed `study_protocol`; amendments retain a parent and reason and leave the old record intact.
A freeze records a research declaration, not an operator approval or a job submission.

Set `assumptions.study` on a canonical backtest to the frozen `protocol_id`, named `variant`, and `partition`.
Creation, validation and execution reread the protocol and code lineage. They reject undeclared variants, changed code,
universe/timeframe, costs, delay, starting portfolio, missing retained/replay-qualified inputs, or a replay range outside
the selected partition. The ordinary execution path resolves the retained snapshot and checks its actual replay digest.
The binding and immutable input identities remain in the canonical run's specification provenance.

A development or validation run remains evidence for research, not confirmation. `final_evaluation` is rejected until
the dedicated single-use final-evaluation receipt gate is implemented. The comparison budget limits declared named
variants; study-wide attempt counting, outcome-driven amendment accounting and single-use final scoring remain later
ledger/evaluation capabilities. Textual equations, estimator descriptions, horizons and fixed-component declarations
are retained research choices; this gate does not prove that arbitrary Python faithfully implements the scientific
claim. Independent behavior checks, label/forecast producers and later evaluation must establish that connection.
Exploratory runs without a study binding remain available and cannot acquire a frozen-study claim by implication.


## Runtime research narrative

The public `submit_python_revision`, `run_backtest_specification` and `get_backtest_results` services emit the common
backend envelope on stderr. `research.admission.started/completed/rejected` identifies revision checks; rejection is a
validation outcome, not a failed replay. `research.revision_registered` identifies the immutable source revision and
behavior-case count. No source, behavior payload or raw exception text is logged.

`research.phase_started/completed/failed` separates specification resolution, retained snapshot validation, runtime
construction, replay and result persistence, with elapsed wall seconds. `research.inputs_resolved` names the exact
specification, strategy implementation and retained snapshot where applicable. `research.run_reused` means matching
canonical evidence was returned without replay; `research.run_persisted` appears only after the artifact store accepts
the result. `research.execution.completed` means the public result is successful. A completed core backtest followed
by `research.execution.failed` can therefore mean result persistence failed: inspect canonical errors and retained
runtime evidence before retrying. A blocked saved artifact remains blocked.

The operation ID is preserved into core replay, with run IDs on replay, persistence and terminal result events.
Core progress is bounded to one update per five seconds plus the final update, and includes elapsed seconds, the last
historical decision timestamp and no-trade counts. This is progress at execution boundaries, not a heartbeat during a
blocked strategy callback. Managed workers additionally emit bounded waiting events as described below. `research.reopen.completed` reads retained
results without executing user code. `research.artifact_available` supplies canonical public evidence URIs.

Use the public `research_logging(logger)` context manager to inject one `trader_logging.RuntimeLogger` for a campaign;
nested services and core replay share it without global handler or level changes. Without an injected sink, each service
resolves `TRADER_LOG_LEVEL` and `TRADER_LOG_FORMAT` at call time. Operational logs never replace canonical artifacts.
The actual CLI and persistence/reuse contracts are verified by
`tests/cross_package/workflows/test_python_research_journey_postgres.py`.


## Managed worker runtime narrative

Custom Python workers emit host-owned `worker.launching`, `worker.budgets`, `worker.ready` and `worker.exited`
events through the same application sink as research execution. Budgets show the actual pinned request, lifetime,
memory, CPU and output limits. `worker.ready` follows an accepted initialization reply; `worker.exited` follows
namespace reaping, including explicit close. Managed workers require a readable Linux process
filesystem and permission to use [pidfd_send_signal](https://man7.org/linux/man-pages/man2/pidfd_send_signal.2.html).
On native 64-bit x86 and ARM, Trader can make the same Linux call when Python omits the wrapper.
A nonzero monitor exit code can also follow an ordinary close. Use the host `reason_code` to
distinguish an explicit close, a cancellation and a failure.

At DEBUG, `worker.call_started` and `worker.call_completed` expose the operation and one-based request index.
Fast per-bar calls do not flood INFO. For a call lasting at least five seconds, INFO `worker.awaiting_reply` occurs at
most once every five seconds, with elapsed call time and sampled `process_running=true`. This proves only that the
host is waiting and the process has not exited at that check. It cannot distinguish useful computation from a loop,
or certify strategy progress. It does not extend any deadline. A call can time out before its first waiting event. Call/wait elapsed time starts at that request; terminal
elapsed time spans the host attempt, including preparation before the existing worker-lifetime timer starts.

`worker.cancel_requested` records a host termination request. Exactly one `worker.cancelled` or `worker.failed`
records the terminal outcome, with a safe reason code and reaped exit code. Codes distinguish `request_timeout`,
`wall_time_exceeded`, `memory_limit`, `input_limit`, `output_limit`, `protocol_error`, `user_exception` and `worker_lost`.
Unknown abrupt exits remain `worker_lost`; they are not labelled OOM or CPU exhaustion without evidence.
Launch failures report `isolation_unavailable` or `launch_failed`, with no fallback to host execution.

Every event carries a unique attempt ID and the parent operation ID. Calls refresh available run/cycle correlation;
watchdog and cancellation threads use the saved attempt context even when those threads have no logging context.
No researcher source, request/reply payload, raw stdout/stderr or exception message is streamed to this sink. Existing
bounded failure receipts remain canonical evidence; admitted numeric strategy diagnostics still use the host decision
adapter. Worker protocol stdout, Bubblewrap mounts, namespace policy and all execution limits are unchanged.

`tests/trader_research/experiments/test_worker_diagnostics_linux.py` verifies real success, malformed replies,
exceptions, crash, memory/output budgets, timeout/waiting, cancellation and idle watchdog correlation.

## Account policy qualification

The account-policy journey qualifies real admitted Python strategy/risk code through public specification creation,
validation, execution and fresh-process reopen with PostgreSQL. Independent arithmetic checks funded cash150 → one
fill at103 plus fee1 → cash46; finite credit60 → two fills → cash−58; finite credit57 → actual-price/fee rejection of
the second fill. Repeating the same funded specification uses fresh strategy state and reproduces its result.
The retained [receipt](../../../artifacts/qualification/research_account_policy/receipt.json) and
[verification report](../../../artifacts/qualification/research_account_policy/verification.json) distinguish proposal
admission from delayed-fill rejection and record policy, result identity and scope fingerprint. The test removes its
isolated schema only after fresh-process verification; the standalone example retains its schema for inspection.

<!-- verified: integration:postgres tests/cross_package/workflows/test_account_policy_journey_postgres.py -->
```bash
uv run --no-sync pytest tests/cross_package/workflows/test_account_policy_journey_postgres.py -q -o addopts='' --tb=short
```

<!-- verified: integration:repository tests/trader_research/experiments/test_account_policy_specification.py tests/trader_mcp/tools/experiments/test_account_policy_adapter.py -->
```bash
uv run --no-sync pytest tests/trader_research/experiments/test_account_policy_specification.py tests/trader_research/experiments/test_recorded_open_specification.py tests/trader_research/experiments/test_parameter_optimization_workflow.py tests/trader_research/experiments/test_optimization_isolation.py tests/trader_research/experiments/test_backtest_completion.py tests/trader_research/experiments/test_research_runtime_diagnostics.py tests/trader_mcp/tools/experiments tests/cross_package/workflows/test_model_backtest_integration.py -m 'not postgres' -q -o addopts='' --tb=short
```

Recorded results: the four-trial real-worker/PostgreSQL journey passed; 61 application/adapter/regression checks passed
(one unrelated PostgreSQL case deselected); 128 required documentation and package-boundary checks passed. Touched
Python passed Ruff. This is functional and evidence qualification, not a performance campaign or scientific E1 result.


Release evidence for these execution contracts is described in [integrated research release qualification](../../trader/docs/testing.md#integrated-research-release-qualification). E1–E8 independent known answers remain distinct from actual admitted Python journey checks and synthetic performance workloads. Approved additions to admission, risk identity and durability evidence are authenticated explicitly; changed financial outcomes must never be labelled parity. [Indicative integrated results](../../trader/docs/testing.md#indicative-integrated-development-evidence) now establish faster completed order-heavy and admitted-Python workloads with exact compared economics. Full release qualification is deferred; this does not complete scientific E1–E8 acceptance.


## Exact maintained implementation admission

The public `experiments.implementations` facade exposes `MAINTAINED_PROFILES`, `maintained_implementation` and
`verify_maintained_implementation`. This finite boundary supplies Bollinger re-entry and the maintained maximum-orders
and per-symbol-position controls as ordinary canonical registration inputs. It does not admit source merely because
its import is maintained. The Console's explicit human command invokes the existing registration and kind-specific
validation services and retains their actual report; custom researcher admission continues through its own source
and environment contracts.

`maintained_implementation(kind, profile_id)` builds the adapter source, factory, maintained catalogue parameter schema
and version. Its metadata includes a deterministic SHA-256 manifest of all installed `trader_standard` and `trader`
Python sources. These declarations all enter the content-addressed version ID. Hashing the complete packages is
conservative: an unrelated core Python change also requires deliberate readmission, while documentation-only changes
do not. The manifest prevents a stable imported factory name from concealing changed implementation dependencies.
No caller supplies an import path or arbitrary factory at this boundary.

Canonical admission reads call `verify_maintained_implementation`, as do strategy/risk runtime construction. A registered
maintained version must match the entire current definition; altered source, schema, version, manifest or omitted
metadata blocks reuse. Actual blocked validation reports remain blocked evidence and cannot create executable lineage.
The default strategy fixture proves construction and deterministic no-data host output (zero orders), and the risk
fixture records its real decision count. These are engineering admission checks, not strategy efficacy, experiment
approval or scientific confirmation. Parameters selected for a later specification still pass normal schema and
specification validation.

The Console owns its HTTP authentication, idempotency receipt and transactional SQL adaptation. Research remains the
semantic owner of implementation version identity and validation, so candidate, specification and other canonical
passed-admission consumers enforce the same installed-source drift rule. The focused actual-admission/source-drift
checks are `tests/trader_console_api/services/test_implementation_lineage.py`; the guarded command/persistence checks
are `tests/trader_console_api/repositories/test_implementation_admissions_postgres.py`.

### Exact component reuse in the implementation catalogue

Pure-component comparison accepts `ImplementationComparisonRequest(component_pins=...)` instead of a copied build
contract. The requested definition, formal report and independent case set are resolved in the caller's trusted owner
and scope. The catalogue joins the actual immutable implementation/check evidence and compares all three exact pins.
A passed check without adoption is `human_review`; it can be presented without another source execution. Current human
adoption of the same checked version makes it `direct_reuse`. A semantic or case mismatch is `adapt_or_author`, never
an inferred equation match. Withdrawing adoption or advancing the working meaning removes direct-reuse eligibility;
old evidence remains available for audit. This comparison does not assess investment performance.
