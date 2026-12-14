# Research Capability Usage Reference

## Read data from a research notebook

Use `inspect_stored_bars(dsn, query)` and `load_equity_snapshot(dsn, snapshot_id)` from
`trader_research.infrastructure.postgres` for read-only database access. Use `load_exchange_calendar(path)`
from `trader_research.infrastructure.market_data` for retained calendar JSON. The
[data reader reference](data.md#read-retained-data-in-python) explains inputs, returned core types and failures;
the [session-return notebook](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/session_return_research.ipynb) provides an executable caller using scikit-learn.
Install the `notebooks` dependency group for its scientific and plotting libraries.

The research notebooks are independent callers of these APIs:

| Question | Notebook | Additional execution requirements |
| --- | --- | --- |
| Do large intraday moves continue or reverse? | [Shock responses](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/shock_response_research.ipynb) | Retained SPY/QQQ minute history; read-only data access. |
| Do factor residuals predict correction? | [Factor residuals](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/factor_residual_research.ipynb) | Explicit equity/factor snapshot; database schema creation for conditional-short account evidence. |
| How does covariance estimation change allocation? | [Sector allocation](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/allocation_research.ipynb) | Explicit sector-ETF snapshot; database schema creation for four funded account comparisons. |

The [tutorial](tutorial.md) explains their settings and limitations. Source notebooks contain no saved results;
executed copies and exports belong under each notebook's configured artifact directory. PNG figures are embedded
explicitly, so saved notebooks retain charts under a noninteractive plotting backend.

## Supply exact stored records to Data qualification

The public `get_data_inventory(event_store, request, records=...)` and
`data_summarize_quality(event_store, request, records=...)` facades can consume a caller-owned repeatable read.
`create_data_research_snapshot` passes those same records to both services and retains genuine canonical artifacts.
Use `event_store=None` only when exact records are supplied. The caller must enforce row/resource bounds and commit
all required artifacts atomically; cross-scope records fail before retention. See the
[stored-selection contract](data.md#qualify-an-already-fetched-exact-selection) for frozen source/calendar handling,
optional explicit equity eligibility, incomplete-source outcomes and verification ownership.

Read `data_quality_report.integrity_valid` and per-symbol `integrity` counts alongside coverage. A complete timestamp
grid with duplicate rows, invalid OHLCV, negative volume or inconsistent prices is incomplete. The manifest's
`fields` alone is not validation evidence. The [Data reference](data.md#qualified-replay-identity) defines these counts.

## Import by bounded context

`trader_research` intentionally has no broad root re-export. Import from a public context facade:

<!-- verified: doctest -->
```pycon
>>> from trader_research.data import DATA_GET_INVENTORY
>>> from trader_research.foundation import stable_research_id
>>> from trader_research.governance import DATASET_MANIFEST
>>> DATA_GET_INVENTORY
'data_get_inventory'
>>> DATASET_MANIFEST
'dataset_manifest'
>>> stable_research_id("scope", {"symbols": ["AAPL", "MSFT"]}).startswith("scope_")
True
```

Choose the facade that owns the question. This keeps dependencies visible and makes the resulting artifact authority
unambiguous:

| Question | Start here | Durable evidence commonly returned |
| --- | --- | --- |
| Is a symbol or dataset available? | `trader_research.data` | dataset manifest, quality report, load evidence |
| What source-backed method claims exist? | `trader_research.knowledge` | source, evidence-unit, claim-span, or method-card refs |
| Does an implementation satisfy its contract? | `trader_research.methodology` or `experiments` | validation report and implementation version |
| What did a declared strategy/risk/backtest run do? | `trader_research.experiments` | immutable specifications and backtest run |
| What weakens the result? | `trader_research.review` | Evaluation or Adversarial report |
| Can a model identity be resolved for runtime use? | `trader_research.ml` | deployment manifest and validation report |

The root package intentionally has no broad re-export. Importing from a context facade makes it clear which context
owns the operation and which package must change when its contract changes.

## Reopen a registered edition

The knowledge ingestion service checks the edition digest before it extracts new passages. The extractor accepts the
same digest for a direct check. This example shows what happens when a registered local source has changed.

<!-- verified: doctest -->
```pycon
>>> from hashlib import sha256
>>> from pathlib import Path
>>> from tempfile import TemporaryDirectory
>>> from trader_research.knowledge.extractors import extract_text
>>> with TemporaryDirectory() as directory:
...     path = Path(directory) / "method.txt"
...     original = b"Use completed sessions."
...     _ = path.write_bytes(original)
...     digest = sha256(original).hexdigest()
...     print(extract_text(path, expected_file_hash=digest).sections[0].text)
...     _ = path.write_bytes(b"Use a different window.")
...     try:
...         extract_text(path, expected_file_hash=digest)
...     except ValueError as error:
...         print(error)
Use completed sessions.
Source bytes differ from the registered edition. Register the changed file as a new source.
```

See the [knowledge ingestion reference](knowledge.md#ingestion-and-retrieval) for cached passages and PDF page fidelity.

## Common service shape

Application operations validate a typed request or normalized mapping, call injected ports, persist canonical evidence
when required, and return `ApplicationResult`. Check `ok` before consuming data. Treat warnings as part of the evidence,
not console decoration. On failure, inspect structured error codes and any bounded partial artifacts before deciding
whether a retry is safe.

The normal call sequence is:

1. Build a typed request or normalized mapping at the boundary.
2. Pass explicit stores, provider ports, policies, and clocks where the service requires them.
3. Inspect `ok`, `warnings`, and `errors` before following an artifact reference.
4. Re-read and validate canonical references before using them as input to a mutation or conclusion.

## Human next decision after agent review

For a human next decision after an agent-session review, pass a
`SessionReviewLink` with the exact session digest, retained graph digest, and
named review revisions into `build_next_research_decision`. Cite the same
review records as `review_refs`, with every cited artifact pinned by `payload_sha256` or `source_hash`.
`create_next_research_decision` checks human authority, canonical session and
revision metadata, hashes, and append-only lineage before writing. Reopen an
exact revision with `get_next_research_decision`; the graph link is retained
inside its immutable digest. A run-only human decision can still omit the
session link. The linked graph must be verified by its trusted composition;
research does not read the local agent qualification file.

## Human next decision against blocked evidence

Pass `blocked_evidence=BlockedEvidenceBasis(...)` and `review_refs=()` to
`build_next_research_decision` when the exact canonical workflow outcome is blocked and has no scientific review refs.
The basis fields are `outcome_ref`, complete structured `blockers`, optional explicitly linked `session_ref`, and
`scientific_review_status="not_assessed"`. All run, Data, implementation, terminal and nested protocol refs require
canonical `payload_sha256`. Obtain these by resolving persisted records; never invent a hash or substitute a latest
artifact. Use the same human-only `create_next_research_decision` and exact `get_next_research_decision` services.
Refine and continue require `BoundedNextExperiment` and retain the unresolved basis; neither starts an experiment.
The evaluation window is prospective and may request future data. Recording it does not admit execution or load data;
a separate execution admission must establish coverage and authority.

The following serialization example is verified by the package documentation doctest check. Canonical resolution and
negative cases are exercised in `tests/trader_research/governance/test_blocked_next_decisions.py`.

<!-- verified: doctest -->
```pycon
>>> from trader_research.governance import BlockedEvidenceBasis, ResearchIssue
>>> from trader_research.governance.handoffs import ArtifactReportRef
>>> from trader_research.foundation import json_payload_hash
>>> terminal_payload = {"status": "blocked", "blockers": ["review unavailable"]}
>>> outcome_ref = ArtifactReportRef("outcome-1", "workflow_outcome", "Orchestration", "research://postgres/workflow_outcome/outcome-1", metadata={"payload_sha256": json_payload_hash(terminal_payload)})
>>> basis = BlockedEvidenceBasis(outcome_ref, (ResearchIssue("review_unavailable", "Review unavailable"),))
>>> BlockedEvidenceBasis.from_dict(basis.to_dict()) == basis
True
>>> basis.scientific_review_status
'not_assessed'
```

## Paper-candidate admission

The governance facade provides a human-owned paper gate. Supply a complete
`PaperCandidateAdmission` payload with exact candidate/evidence references, strategy/risk/data versions, risk limits,
broker scope, monitoring policy, unresolved limitations, and a decision. Pass a configured
`ResearchArtifactStore` to `create_paper_candidate_admission`; the service resolves and pins every evidence digest
before persisting `research://postgres/paper_candidate_admission/...`. Use `validate_paper_candidate_admission` before
paper startup to re-read those references. Rejection, expiry, revocation, missing evidence, changed versions, and
agent/MCP principals fail closed. Admission identities are immutable; a later admission for the same candidate must
name its predecessor with `supersedes_admission_id`, so material changes remain auditable. The service records
governance evidence only; it does not construct a broker or submit an order.

Context services return transport-neutral results. MCP ownership, side-effect classification, schema metadata, and
JSON-RPC conversion are added only by `trader_mcp`.

### Persisting a hypothesis brief

`trader_research.governance.HypothesisBrief` is the intent boundary before Data or Strategy work. It requires a
question, mechanism, falsifier, intended universe/timeframe, typed data requirements, strategy intent, risk intent,
expected evidence, assumptions, and outcome-to-decision rules. `persist_hypothesis_brief` stores one immutable
`hypothesis_card` revision through the injected artifact store
and returns a digest-pinned `HypothesisBriefHandoff` for Data, Strategy Engineering, and Evaluation. Retrying the same
brief ID and revision is idempotent; changing that payload or skipping the immediately preceding revision fails closed.
Before constructing a downstream request, the recipient calls `resolve_hypothesis_brief_handoff` with its registered
role. Resolution re-reads the canonical artifact, checks the payload digest and decision-rule projection, and rejects
unknown recipients or stale references. The service does not expose a Console or MCP mutation and does not grant
approval or execution authority.

## Persistence choices

`InMemoryResearchArtifactStore` is appropriate for deterministic unit tests. `PostgresResearchArtifactStore` in the
infrastructure layer is the canonical runtime adapter. `UnavailableResearchArtifactStore` makes an absent dependency
explicit and prevents accidental fallback to memory in a production workflow.

Knowledge services accept the `KnowledgeStore` port from `trader_research.knowledge`. Runtime composition uses the
concrete adapter from the outer infrastructure package:

<!-- verified: doctest -->
```pycon
>>> from trader_research.infrastructure.postgres import PostgresKnowledgeStore
>>> PostgresKnowledgeStore.__name__
'PostgresKnowledgeStore'
```

Constructing this adapter opens a Postgres connection and may initialize the knowledge schema and pgvector extension;
the executable example therefore verifies the import boundary without constructing it. Inject the adapter into
knowledge services or the MCP composition root and close it with the owning process. Do not import it from
`trader_research.knowledge` or `trader`.

Research persistence is explicit. An unavailable store is a visible dependency failure; it is never silently replaced
with an in-memory store. This matters for reproducibility: an in-memory result can support a unit test, while a durable
artifact is required for a cross-process workflow or later review.

### Qualifying durable research jobs

Run the retained deterministic recovery campaign with:

<!-- verified: integration:qualification tests/cross_package/qualification/test_postgres_research_job_recovery.py -->
```bash
uv run pytest tests/cross_package/qualification/test_postgres_research_job_recovery.py -q
```

The campaign always exercises the typed command contract in memory and writes a
credential-free JSON report naming its fixture, contract, checkout, command,
assertions, and blocker states. When the guarded `PG_TEST_*` verification
environment is configured, the Postgres case also reloads a leased projection
from a fresh Python process and verifies terminal reconciliation. Without that
environment the Postgres case is skipped; the offline evidence does not claim
durability, model-backed behavior, or scientific validity.

## Provider choices

Provider adapters are optional and injected. Alpaca symbol discovery/data loading, embedding providers, Optuna, and
MLflow projections are not activated merely by importing the package. Environment policy and the MCP composition root
must both admit their side effects.

## Error and retry rules

- Validation errors require a changed request, not repetition.
- Read-only operations may be retried within their deadline.
- A provider-backed mutation with ambiguous terminal state must be reconciled by its stable operation identity.
- A canonical record with the same identity and different content is an integrity error.
- Missing protected evidence or authority blocks the workflow; it is never converted to a warning-only success.
- If a mutating response is lost, reconcile by stable operation or artifact identity before retrying.
- A provider or Postgres failure that leaves terminal state unknown returns a reconciliation-required outcome.

`create_experiment_protocol_proposal(..., session_ref=...)` accepts an optional canonical session reference. Its
`metadata` must contain both `payload_sha256` and `session_digest`; requester and approver must match the session ID
and operator respectively. The reference is approved as part of the immutable protocol design. The following
serialization example is verified by `tests/cross_package/documentation/test_package_documentation.py`:

<!-- verified: doctest -->
```pycon
>>> from trader_research.governance import ArtifactReportRef
>>> session_ref = ArtifactReportRef("session-example", "research_session", "Orchestration",
...     "research://postgres/research_session/session-example",
...     metadata={"payload_sha256": "a" * 64, "session_digest": "b" * 64})
>>> session_ref.to_dict()["metadata"]["session_digest"] == "b" * 64
True
```

These example digests illustrate shape only; actual calls must use canonical session evidence. The public-producer
PostgreSQL qualification in [Experiments](experiments.md#session-associated-experiment-execution) verifies resolution.

## Human candidate and experiment adapter

The Experiments facade exposes `create_strategy_candidate_handoff`, `create_human_experiment_protocol_proposal`,
`submit_approved_experiment_job` and `publish_manual_experiment_outcome`. Candidate creation requires the accepted brief,
independent specification/admission checks, retained comparison and pinned manifest/quality references. The human
proposal accepts explicit assumptions, preserves human attribution and derives the question and parameters from the
canonical candidate. Approval remains a separate governance action.

<!-- verified: doctest -->
```pycon
>>> from trader_research.experiments import HumanProtocolAssumptions
>>> assumptions = HumanProtocolAssumptions(10000, "USD", 1, 2, 1000, 7, 1, "exploratory_single_backtest")
>>> (assumptions.max_runs, assumptions.max_bars, assumptions.claim_scope)
(1, 1000, 'exploratory_single_backtest')
```

These values are explicit example assumptions, not inferred economic defaults. The canonical service requires exact
owner-bound candidate/Data refs and rejects unsupported claims, source-filtered replay and multi-symbol human baselines.
Actual persisted creation, approval and execution examples are exercised in
`tests/trader_console_api/repositories/test_protocol_proposals_postgres.py` and
`tests/cross_package/workflows/test_candidate_execution_worker.py`. See [Experiments](experiments.md) for lineage and
[the Console tutorial](../../trader_console_api/docs/tutorial.md) for the human workflow.

## Retained equity datasets

Import `bind_retained_equity_snapshot` from `trader_research.data` to bind a qualified manifest to a supplied capture. The normal evidence service also accepts `retained_snapshot` and `snapshot_store`, and the backtest execution service accepts `snapshot_store`. Use these together when constructing library-based studies. The repository's schema must be explicitly installed; neither service performs hidden schema migration. A pinned manifest requires retention on every execution. See [Data](data.md#bind-qualified-evidence-to-retained-equity-inputs) for provenance and quality boundaries.

## Session observation services

Import `create_session_observation_grid` and `load_session_observation_grid` from `trader_research.data`. Creation requires `snapshot_id`, `snapshot_store`, a complete `calendar`, and `artifact_store`; `interval_minutes` is 1 or 60. It returns the captured grid payload and canonical artifact reference. Reload by `grid_id` using the artifact store to verify identity. Actual PostgreSQL persistence/restart is exercised by `tests/trader_research/data/test_session_grids_postgres.py`.

## Action-aware series services

Import `create_equity_return_series` and `load_equity_return_series` from `trader_research.data`. Creation takes a retained `snapshot_id`/`snapshot_store`, `calendar`, explicit `actions`, `artifact_store`, optional minute/hour interval and knowledge mode. The default knowledge mode requires known-at evidence; retrospective use must be explicit. Creation returns actual series data and a canonical reference. Reload with `series_id` to verify identity. The PostgreSQL restart example/check is `tests/trader_research/data/test_equity_returns_postgres.py`.

## Candidate equity quality services

Import `create_equity_observation_quality` and `load_equity_observation_quality` from `trader_research.data`. Creation takes `rows`, `source`, `calendar`, `policy` and `artifact_store`, returning a captured report and canonical reference. The calendar's covered sessions define the assessment range. Reload by `report_id` to verify exact findings. The executable PostgreSQL/restart check is `tests/trader_research/data/test_equity_quality_postgres.py`; it also proves that changing an eligibility flag is rejected on reread.

## Executable label services

Import `ExecutableLabelRequest`, `build_executable_label_series`, `create_executable_label_series` and
`load_executable_label_series` from `trader_research.data`. Build takes a raw `snapshot`, `calendar`, complete `actions`,
`requests`, `execution_policy` and explicit `normal_sessions_only`. Create instead accepts `snapshot_id`/`snapshot_store`
and `artifact_store`, returning `series` and `artifact_reference`. Load accepts the resulting `series_id` and store.
The following window calculation is checked by the package documentation doctest; the actual label/replay producer
example is verified by `uv run pytest tests/trader_research/data/test_executable_labels.py -q`.

<!-- verified: doctest -->
```pycon
>>> from datetime import datetime
>>> from zoneinfo import ZoneInfo
>>> from trader.backtest import RecordedOpenPolicy
>>> from trader_research.data import ExecutableLabelRequest
>>> ny = ZoneInfo("America/New_York")
>>> request = ExecutableLabelRequest("E1-SPY-2023-03-13", "stable-spy", datetime(2023, 3, 13, 15, 30, tzinfo=ny), datetime(2023, 3, 13, 15, 59, tzinfo=ny))
>>> entry = RecordedOpenPolicy("full_minute_delay").target_at(request.decision_at)
>>> entry.astimezone(ny).strftime("%H:%M")
'15:31'
>>> (request.exit_at - entry).total_seconds() / 60
28.0
```

## Supplied forecast services

Import `SuppliedForecast`, `SuppliedForecastSequence`, `ForecastReplayRequest`, `retain_forecast_sequence` and
`load_forecast_sequence` from `trader_research.experiments`. Supply an immutable core `ModelIdentity` for the estimator
revision and an explicit `RecordedOpenPolicy`; each forecast binds one `ExecutableLabelRequest` to its known scalar
return. Retain with `sequence`/`artifact_store`, reload by `sequence_id`, then call `sequence.read(request)` for each exact
complete decision cut. Its result is a core `PredictionBatch`; no MLflow dependency or model fitting is required.
Executable examples are checked by `uv run pytest tests/trader_research/experiments/test_supplied_forecasts.py -q`.
The persistence/restart example is the adjacent `test_supplied_forecasts_postgres.py` and requires isolated PostgreSQL.


The integrated executable-label, statistical-return and supplied-forecast examples are exercised through real runtime
and PostgreSQL in `tests/cross_package/qualification/test_equity_programme_extension_points.py`. The core
[profile matrix](../../trader/docs/backtesting.md#qualified-e1e8-public-extension-profiles) maps every example to E1–E8,
its public service and its explicit data/scientific limits. No Research service silently upgrades captured evidence to
programme scientific acceptance.

## Custom Python authoring

`trader_research.experiments.implementations` exports `PythonSourceBundle` and `capture_python_environment` alongside
ordinary registration, validation and instantiation services. Bundle sources use plain sibling module identifiers;
`entry_module` selects the module containing the existing declared factory. Supply the bundle under
`runtime_requirements.python_bundle`, not as an untracked workspace dependency. See the
[tutorial](tutorial.md#author-a-custom-python-strategy) and [execution reference](experiments.md#reproducible-custom-python-modules).
Custom strategies implement `trader.strategies.Strategy` and return `StrategyOutput`; host storage and execution remain behind the adapter. For the lowest-friction authoring path, keep the idea as a plain function and wrap it with `strategy_from_function` from `trader_research.experiments.implementations`. The [tutorial](tutorial.md#start-with-a-plain-idea-function) shows a multi-asset in-memory decision before it enters a backtest.

Reusable calculations can be supplied to a custom decision through an optional `StrategyInputProvider`. Its
`build(context=...)` method sees the same closed, causal `StrategyContext` and returns immutable `StrategyInputs`.
Values carry provider/name identity, decision and availability clocks, and provenance. They may contain one scalar, a
per-symbol mapping, or a bounded universe-level JSON structure such as ranks or allocations. The adapter validates
provider scope, lookback and decision clock before exposing `context.inputs`; it never passes an event store, broker or
mutable portfolio to the provider or strategy. This seam is intentionally separate from the prediction-oriented
`FeatureProvider` and does not require every research idea to use `Signal`.

Set `runtime_requirements.execution_profile` to `linux_bwrap` for isolated custom strategies/risk managers; the
canonical default is `trusted_local`, which has ordinary process authority. Managed source cannot be loaded through the
raw host loader. Use ordinary registration, validation and instantiation; profile identity is rechecked at each step.
Direct instances must be released with `close_runtime_instance(instance)` in `finally`; canonical services close them
automatically. See [worker architecture](architecture.md#custom-python-input-and-source-boundary) for platform, mount
and deadline limits. Profile changes require a new implementation and admission, not a runtime override.


Managed `resource_bounds` accepts integer `request_timeout_seconds` (1–300), `wall_time_seconds` (1–3600),
`memory_bytes` (256 MiB–16 GiB), `cpu_seconds` (1–3600), `max_output_bytes` (1,024–8,000,000) and
`max_diagnostic_bytes` (1,024–1,048,576). Defaults and enforcement semantics are in the
[worker architecture](architecture.md#custom-python-input-and-source-boundary). Changing a budget requires registration
and admission of a new implementation. Memory is a hard per-process address-space limit, not aggregate RSS.
`cancel_runtime_instance(instance)` interrupts managed work and preserves a terminal failure receipt; always close in
`finally`. Inspect the run/cycle error receipt and previously accepted events after failure. Do not retry an incomplete
backtest under its old run_id; explicit replay uses a new run identity and fresh worker state.

## Representative Python revision submission

Import `BehaviorCase` and `submit_python_revision` from `trader_research.experiments.implementations`.
Required inputs are `name`, `version`, `implementation_kind` (`strategy` or `risk_manager`), `bundle`,
`factory_name`, `behavior_cases` and `artifact_store`. Optional inputs are `parameter_schema`,
`fixture_parameters`, `resource_bounds` and `previous_implementation_ref`. The parent must have the same name
and kind, and may be a failed revision. There is no catalogue or LLM requirement.

Supply 1–16 uniquely named cases (names up to 128 characters), each with at most 1 MB of finite JSON input.
Each case compares exact ordered candidate/approved orders and repeats in a fresh managed worker, comparing the
complete result for determinism. Retained output is bounded to 1 MB per attempt. Existing managed execution
budgets apply per worker. Inputs, expectations, results and blockers participate in canonical validation identity;
the implementation identity pins the entire source bundle and environment. `source_hash` alone identifies the
entry module; helper changes are bound by the bundle and implementation IDs.

The `ApplicationResult` contains both implementation and validation artifacts, including blocked admission.
Only passed canonical validation references can be used for execution. Cases are independent initial decisions,
not a multi-step simulation; coverage and scientific validity depend on the researcher's chosen cases.
See the [editable revision tutorial](tutorial.md#check-an-editable-revision-against-your-own-inputs).

### Pure signal, composite and allocation revisions

The same `submit_python_revision` service, also exported by `trader_research.experiments`, accepts
`implementation_kind="signal"`, `"composite"` or `"allocation"`. For a signal, read
`signal_interface` in the checked brief. It includes the installed protocol source, its digest and an
executable factory example. The approved operation and both input and output kinds select the caller.

- For a new `bar_signal_v1`, the input is a latest-first sequence of completed `Bar` objects. The factory receives the approved `window` and returns a concrete `trader.signals.Signal`. Its `evaluate` method returns `SignalEvaluation`. For example, a two-bar close-change rule returns +2 when the newest close is 12 and the preceding close is 10. The scoped brief supplies the installed core types and `trader_standard.bar_signals.compute_signal_evaluations`. The checker exercises the factory on reviewed OHLCV fixtures through that caller.
- In the saved Daily EMA distance calculation, `NamedObservationSignal.evaluate` receives named values after the worker checks
  their availability at the cutoff. It returns a raw value, score and status. The caller supplies the prior
  EMA. Seeding that history and carrying it forward into a strategy requires a separate adapter.
- For sector momentum and reversal, `SessionSignal.evaluate(SessionCloseInput)` returns a complete
  `ScoreSnapshot`. A composite combines an ordered tuple of these snapshots. An allocation policy
  consumes `AllocationInput` and returns `AllocationResult`.

Read `fixture.runtime_contract` and `fixture.caller_check` alongside the case results. A callable that
returns the right shape can still compute the wrong value. A scalar bar strategy has a separate caller
that requires a `trader.signals.Signal` subclass.

In addition to the named source bundle and factory, pass `definition_ref`, `formal_report_ref`, `working_id`,
`expected_revision`, `operation_key`, `authorization_receipt_id`, `timeout_seconds`, and the trusted
`component_authority` service. Application composition injects that service with authenticated owner/scope,
the canonical evidence resolver and principal predicate. Model/user payloads cannot construct their own authority.
The service resolves configuration and independent cases from the exact retained meaning. Callers cannot substitute
`behavior_cases`, `fixture_parameters` or `parameter_schema` on this path.

`timeout_seconds` is the aggregate source-check deadline authorized by the human receipt. Every per-worker request
and wall limit in `resource_bounds` must fit within it. A fresh reservation consumes one attempt before execution;
an exact `operation_key` retry returns the original result without another worker. Pending or ambiguous reservations
require evidence-based reconciliation. A repair supplies the failed exact `previous_implementation_ref` and a new
operation/revision while preserving the same meaning and case set. Changing meaning requires a separately accepted
definition and authorization.

The result carries exact digest-only `implementation_version` and `implementation_validation_report` references.
Passed reports record every required normal and invalid-input case, twice in fresh workers. Failed output, import,
timeout or isolation checks remain inspectable. `load_passed_implementation(..., component_authority=...)` rejoins
the actual scoped reservation and complete independent evidence. Catalogue search/read/compare also require that
authority to expose pure-component source; a passed check alone never sets `direct_reuse_eligible=True`.
Follow the [managed component tutorial](tutorial.md#check-authored-allocation-code-against-the-accepted-rule).

### Canonical recorded-open execution

`create_backtest_specification(..., assumptions=...)` accepts `recorded_open_policy` with exactly `convention`
and `delay_intervals`. Supported conventions are `full_minute_delay`, `intervening_hour_delay` (positive integer
interval counts), and `optimistic_next_open` (explicit zero). Delayed execution requires an immutable timed equity
snapshot in the Data manifest. Unknown fields, missing values and invalid conventions fail admission. The default
without this field remains the submitted completed-close reference, not a future executable open.

Fees and slippage still apply to the chosen raw open. The specification pins the policy and the canonical service
passes it to the core pending-order runner. Missing exact opens and zero activity follow core rejection rules;
no later available price is substituted. A completed run returns its normalized persisted payload, so initial
and reopened evidence have identical digests even when unavailable metrics become JSON null.

## Session momentum labels

Import `build_session_momentum_labels`, `create_session_momentum_labels` and `load_session_momentum_labels` from
`trader_research.data`. Build takes `snapshot`, `calendar` and complete `actions`. Create instead takes
`snapshot_id`, `snapshot_store`, `calendar`, `actions` and `artifact_store`; it returns `series` (the captured payload)
and `artifact_reference`. Load takes that payload's `series_id` and `artifact_store`, and rejects changed content.
The [data reference](data.md#session-momentum-association-versus-executable-outcome) defines the three statistical
variables and distinct executable outcome. Timing and exclusion checks are in
`tests/trader_research/data/test_session_momentum.py`; actual persisted output and fresh-process reload are checked by
`tests/trader_research/data/test_session_momentum_postgres.py`.

## Prospective study protocol API

Import `StudyDesign`, `StudyVariant`, `StudyPeriod` and `StudyBinding` from `trader_research.governance`, and
`freeze_study_protocol` and `load_study_protocol` from `trader_research.experiments`. `StudyDesign.model_validate` rejects unknown/missing choices, overlapping date
partitions, invalid fractions and comparison counts. Its explicit `proposed_split_fractions` may be `(0.6, 0.2, 0.2)`
or another justified positive triple summing to one; this does not infer optimality or actual session counts.

`freeze_study_protocol(design=..., owner=..., artifact_store=...)` returns `study_protocol` and `artifact_reference`.
The owner must be a trusted human principal supplied by the calling composition. To amend, additionally supply
`parent_protocol_id` and `amendment_reason`; ownership must match. `load_study_protocol(protocol_id=..., artifact_store=...)`
rereads the immutable choices and admitted implementation pins. Supply the resulting ID, declared variant name and
partition in `assumptions.study` to `create_backtest_specification`. Costs, recorded-open policy and cash must match
the protocol exactly. Canonical execution resolves the actual qualified retained data. Final evaluation remains gated.

The complete runnable controlled example is `examples/frozen_study.py`; its actual producer/fill/restart checks are
`tests/trader_research/experiments/test_study_protocols_postgres.py`. Direct choices and amendment checks are in
`tests/trader_research/experiments/test_study_protocols.py`.


For live execution diagnostics, use `research_logging(logger)` from the public `experiments` facade to bind a common
`RuntimeLogger` across admission, execution and reopen calls. The default uses common environment settings on stderr.
The [runtime narrative](experiments.md#runtime-research-narrative) describes events and the
[tutorial](tutorial.md) documents human/JSON CLI settings and expected admission rejection.


Managed Python workers inherit that sink and emit the [worker runtime narrative](experiments.md#managed-worker-runtime-narrative).
INFO covers lifecycle, bounded waiting and terminal causes; DEBUG adds individual initialize/decide/risk calls.
No new setting, subprocess stdout consumer or logging backend is required.

### Custom risk admission facts

Custom Python risk managers receive `RiskContext.account`, an immutable `RiskAccountSnapshot`, and
`RiskContext.admitted_count`, the host's final admission count in this session. Positions are actual holdings;
`open_orders` includes prior fully approved commitments. Use these facts instead of private symbol-reservation
sets or assumed per-call run counts. A manager returns exactly one approved or rejected outcome per input and may
only reduce positive quantity or add a rejection reason; every other order field and identity must remain unchanged.
The host checks this after managed-worker return. Research wrapper evidence retains individual implementation IDs.

The account `authority` distinguishes `reserved_account` replay commitments from `scoped_history` paper facts.
The latter does not claim complete broker-reflection or funded-reservation coverage. The actual isolated-worker
contract check is `tests/trader_research/experiments/test_managed_risk_history_linux.py`.

### Retained account admission policy

`create_backtest_specification(..., reservation_policy=...)` accepts a core `ReservationPolicy` or a mapping with
required `capital` (`funded`, `credit`, `unconstrained`) and optional `credit_limit`, `max_gross_notional`,
`allow_unborrowed_shorts` and `short_borrow=None`. The MCP create tool accepts the same mapping. This is a top-level
argument; putting it inside `assumptions` fails explicitly. Unknown fields and malformed modes/limits fail admission.

Funded admits only covered cash commitments. Credit permits a finite extra cash allowance; it does **not** model
interest accrual or broker borrowing terms. Pending sells do not fund buys. Fees and actual delayed execution prices
still pass the core capacity checks. Cash-only unconstrained selection does not permit shorts; explicitly select
`allow_unborrowed_shorts=True` only with unconstrained research when that assumption is intended. Initial short
holdings fail admission without that authority. Conditional `short_borrow` is unsupported by this specification
boundary until retained financing and terminal inputs are exposed; core conditional-short capabilities remain available.

Omitting the argument when creating a **new** specification materializes the prior convention: unconstrained cash,
zero credit limit, no gross ceiling, no conditional borrowing, and explicit unborrowed shorts. Every saved specification
contains the complete selected policy. Policy edits change the canonical specification ID and require validation;
missing or altered policy in a retained artifact fails validation/execution rather than falling back to a default.
Create and validate a new specification for historical artifacts without this field; no fallback reader is provided.
Optimization child specifications inherit the exact selected policy. The result's `review_scope.reservation_policy`
and scope fingerprint, run configuration and embedded specification provenance all retain it.

Follow the [funded versus credit tutorial](tutorial.md#choose-and-observe-account-admission-policy) to execute real
managed strategy/risk code and reopen the chosen policy in a fresh process. Core-only composition remains illustrated
by `examples/funded_admission.py`.

## Console selection of admitted Python strategies

Ordinary named Console runs reuse passed managed Python versions through existing source-free implementation
discovery. The [Console registration tutorial](../../trader_console_api/docs/tutorial.md#register-a-repository-python-strategy-for-console)
uses the editable repository example and the public representative admission path. Console pins version/report/source
and scalar parameters, initializes the real managed factory to inspect scope/lookback, and uses the same host/core
runner for execution. Browser source/import authority, trusted-local fallback and prediction-binding composition
are excluded from this ordinary path. Governed Research specifications and independent scientific evidence retain
their separate authority. Register a new exact version after source/helper/environment changes.

## Define and formally review a reusable component

Import `ComponentDefinition`, `ComponentServices` and `component_formal_blockers` from
`trader_research.methodology`. Compose `ComponentServices(store, requested_by=..., scope_id=..., actor=...)` with
trusted application identity and a canonical artifact store. The requester/scope are not accepted in proposal JSON.

| Operation | Input | Retained result or failure |
| --- | --- | --- |
| `define(payload)` | Original kind/name/purpose and optional completed meaning, origins, child/predecessor pins | Exact proposed definition; malformed, inaccessible or cyclic pins fail before writing. |
| `get(reference)` | Exact canonical definition reference and digest | Owned immutable definition; scope/content mismatch fails. |
| `validate(reference)` | Retained exact definition | Immutable passed/blocked formal report; successful structure yields independent synthetic full-output cases. |
| `get_brief(definition_ref, formal_report_ref)` | Matching exact passed report | Definition, formal report, cases and `operation_meaning` explaining calculation/ties/missingness/rounding; does not authorize code or imply human adoption. |

All operations return `ApplicationResult`. Retain the returned canonical refs rather than reconstructing them from
a display name. Changing a material rule creates a successor with a predecessor pin; it cannot update earlier
meaning. Formal failures retain actionable blockers and unresolved field names. See
[the executable tutorial](tutorial.md#retain-and-review-an-original-component-rule) and
[the formal meaning contract](methodology.md#reusable-component-meaning).

## Continue a public research conversation

Import conversation values and `ConversationService` from `trader_research.governance.agentic`. Compose the service with
an authenticated `requested_by`, trusted `scope_id`, an atomic store and a `validate_context` callback which resolves
every canonical reference and checks its owner/scope and full `payload_sha256`. No default resolver silently accepts
references. The Postgres adapter is exported from `trader_research.infrastructure.postgres`.

| Operation | Contract |
| --- | --- |
| `start(TurnCommand)` | Proposal at revision zero; returns conversation plus receipt. No selected object is necessary for an idea. |
| `submit(conversation_id, command)` | Explicit intent, operation key, expected revision, bounded public text and exact context; returns immutable receipt. |
| `read(conversation_id)` | Owned committed public state, including all linked attempts. |
| `history(conversation_id, after_sequence=0, limit=50)` | Ordered page, with a maximum of 100 turns. |
| `reserve_attempt(...)` | Runtime-only writer reservation for one pending turn; revalidates original context and refuses competing/ambiguous work. |
| `link_execution(...)` | Runtime-only association of actual session/job IDs; cannot replace an existing session. |
| `record_reply(...)` | Runtime-only deliberate public output, with actual role/delegation and attempt or explanation snapshot basis. |
| `resolve_attempt(...)` | Runtime-only observed outcome; ambiguity holds the fence, terminal resolution releases it without adoption. |

The public human intents are `explain`, `propose`, `authorize`, `execute`, `answer`, `revise` and `stop`. They record
intent and do not by themselves grant execution authority. An answer also supplies its exact `QuestionReference`.
Human transports must expose only the human command/read methods; worker operations are trusted runtime integration.
The [idea-first tutorial](tutorial.md#start-an-investigation-with-an-idea) demonstrates the service without a model.

## Accept meaning, authorize bounded authoring and adopt checked code

Compose `ComponentDecisionService` from `trader_research.governance` with a
`ComponentDecisionStore`, the canonical artifact store, trusted `requested_by`, `scope_id` and `actor`, a required
`CanonicalComponentEvidence` adapter from `trader_research.infrastructure`, and the existing
`trader.runtime.operator_control.is_human_operator_principal` predicate as `is_human`. Production uses
`PostgresComponentDecisionStore`; the in-memory adapter is for tests and learning. Actor/scope are never command fields.

| Operation | Contract |
| --- | --- |
| `create(definition_ref)` | Open the initial immutable definition once. A successor must use the existing root, not a second working record. |
| `read(working_id)` | Read the owned current selection, separate acceptance/authorization/adoption pointers and full retained receipts/attempts. |
| `decide(working_id, ComponentDecisionCommand)` | Owning human only. Supply an operation key, expected revision, action, exact definition and rationale. |
| `get_authoring_authority(working_id, authorization_receipt_id)` | Specialist read gate; revalidate the active grant and current exact accepted brief. Does not reserve work. |
| `reserve_attempt(...)` | Trusted worker integration; pin exact meaning/formal/cases and full source-request digest, consume budget, return reservation plus replay flag. |
| `get_attempt(working_id, reservation_id)` | Scoped read of the original attempt and its actual outcome. No dispatch authority. |
| `finish_attempt(...)` | Reserved executor only; retain completed, failed or ambiguous evidence. Independent checks are joined again before completion. |

The human actions are `select_version`, `accept_meaning`, `authorize_work`, `revoke_authority`, `adopt` and `reject`.
Acceptance requires an exact passed formal report. Authorization requires `AuthoringBudget(max_attempts=...,
max_wall_time_seconds=...)`. Adoption/rejection require exact implementation and technical report refs; adoption also
requires the completed attempt and current accepted meaning. No success flag or model-authored approval can substitute
for those facts. `ComponentDecisionConflict` means refresh/reconcile; `ComponentDecisionDenied` means authority or
evidence is insufficient; `ComponentDecisionNotFound` deliberately does not disclose another owner's state.

See [the executable human-decision tutorial](tutorial.md#make-an-explicit-human-authoring-decision) and
[the interruption/recovery contract](artifacts_and_persistence.md#component-decision-receipts-and-authoring-recovery).

## Purpose-specific research sessions

`ResearchSession` requires `purpose="component_authoring"` or `purpose="strategy_research"` at construction and on the
wire. Component authoring begins with an idea: both implementation inputs must be `None`, and an empty scope is valid.
Strategy research retains exactly one nonempty implementation specification or exact implementation reference. Purpose
is part of the immutable session digest; the same session ID cannot be retargeted to another purpose.

Canonical payloads now use schema version `2`. Old payloads without purpose or with version `1` are rejected; create a
new explicit session instead of translating or resuming the obsolete shape. No placeholder strategy or inferred purpose
is supplied by the service. This session authorizes only its declared bounded work: semantic acceptance, authoring
budget and adoption still use their separate canonical human receipts. Public conversations remain distinct from these
bounded attempts.
