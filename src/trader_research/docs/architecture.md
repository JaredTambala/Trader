# Research Capability Architecture

## Purpose and product boundary

The package provides deterministic, inspectable research operations beneath both human-written workflows and
model-backed agents. It turns normalized requests into plain application results and immutable canonical artifacts. A
service validates one bounded operation, calls injected ports, and returns an `ApplicationResult`; it does not decide
which research action should happen next.

Data quality composes core coverage calculations with research-owned OHLCV and duplicate-row checks. Both consume
the same exact fetched rows, including a caller-owned repeatable read. Canonical Data snapshots retain these facts;
agents interpret their adequacy for an approved scope and do not generate or overwrite the measurements. See
[Data integrity](data.md#qualified-replay-identity).

The package may read bounded Trader core evidence and run explicitly enabled backtests or provider operations. It has no
live-trading authority. It cannot clear a halt, mutate a broker, bypass strategy admission, or turn a research result
into an order. The trading runtime does not call MCP and does not depend on research services to execute its hot path.

The package boundary is:

```text
core market/event evidence
          |
          v
  request normalization -> context service -> canonical artifact
          |                                      |
          +---------- ApplicationResult --------+
                                                 v
                                  MCP adapters and model agents
```

Human-authored notebooks compose the reusable [data readers](data.md#read-retained-data-in-python)
in `infrastructure.postgres` and `infrastructure.market_data` with core snapshot/calendar values.
Infrastructure owns PostgreSQL connection policy and local JSON reads. Notebook code owns the scientific
transformation, training chronology and estimator selection. scikit-learn and SciPy are optional notebook dependencies;
no model library is imported by these readers or added to the trading runtime. Reads create no research artifacts.

Each research notebook owns its scientific calculations and settings. Shock-response analysis writes local
observations and summaries. Portfolio notebooks additionally compose a portable `Strategy` with core
`BacktestRunner`, which owns admission, delayed fills, financing and account state. Each comparison account writes
to a separate PostgreSQL evidence schema. Local exports identify the source snapshot and account evidence;
they do not assert completion of a governed study. No notebook requires another experiment to run first.

MCP adds transport, tool metadata, side-effect policy, and environment gates. It does not replace the deterministic
service or reinterpret its result.

Knowledge ingestion compares the source manifest digest with the bytes passed to extraction. Re-registering an edited
file gives it a distinct edition and keeps the earlier passages available for exact reads.

Knowledge candidate selectors and local evidence expansion have one owner in
`knowledge.candidate_evidence`; discovery, assembly and methodology context consume that boundary. Service-specific
source authority and role selection stay outside it. See [Knowledge](knowledge.md#shared-candidate-evidence-boundary).

Validated backtest services pass resolved strategy/risk and data/policy objects to
`trader.backtest.invocation.execute_resolved_backtest`. Core owns invocation; Research owns admission, pinned lineage,
retained-run lookup and artifact publication. Console workers share lifecycle mechanics while preserving these owners.

The research specification boundary normalizes `reservation_policy` into a complete retained core policy mapping.
A single canonical identity selector serves creation, validation and passed-spec loading; removing or editing policy
cannot reuse old validation. Omission is resolved only at the new-request boundary, preserving and labelling the
existing unconstrained research convention. Execution reconstructs `ReservationPolicy` and supplies it to
`ResolvedBacktest`; financial capacity and lifecycle arithmetic remain entirely in core. Optimisation children copy
the policy from their sealed parent. MCP only forwards the mapping and its structured validation failures. Conditional
short financing is explicitly unsupported here, since research does not yet retain its required financing/terminal
inputs. This does not remove the underlying core capability.

## System principles

### Evidence before interpretation

Every durable claim has an owning context, stable identity, source or input lineage, and a status. A headline metric is
not a conclusion. Evaluation and Adversarial review consume canonical experiment evidence and retain their own findings
instead of rewriting the experiment.

### Explicit authority

Artifact domain ownership is separate from the tool that produced an artifact, the workflow that requested it, and the
actor that invoked it. Persisted records distinguish `domain_owner`, `producer_tool`, `requested_by`, and `actor`.
Governance validates those dimensions before a write; one field never silently grants another authority.

The human next-decision artifact optionally carries a typed session-review
link for UJ-09. Its session identity, retained graph digest, and exact review
node revisions are part of the immutable artifact identity. A writer resolves
the cited canonical review records and checks their session, revision, and
pinned hash before recording; the graph itself remains a separate, public
agent-session projection. Research does not import the agent runtime to
perform that check.

### Deterministic core, effectful shell

Domain normalization, identity, validation, comparison, and decision helpers stay deterministic. Postgres, filesystem,
Docker, provider network calls, clocks, and tracking sinks are injected effects. Provider SDK payloads are normalized at
the adapter boundary before application logic sees them.

### Append-only evidence

Existing canonical evidence is not edited in place. A revision creates a successor or a new branch, and a content
conflict is an integrity error. This lets a recovered caller distinguish an unstarted operation, a prepared operation,
and an accepted terminal result without blindly repeating a mutation. Data recovery and Governance both use the shared
`foundation.artifacts` contract to recognise older load receipts inferred from coverage. Each reports the unresolved
operation while preserving the stored receipt. The core market-data query adapter translates connection loss into
an unavailable inventory result for research callers.

### Continuing public conversations

`governance.agentic.ConversationService` owns public human intent and its durable investigation context. A
`PublicConversation` may start with an idea alone. Its bounded `ResearchSession` declares an explicit purpose:
`component_authoring` needs no strategy input or market-data prerequisite, while `strategy_research` retains exactly
one implementation specification or reference. The conversation links several bounded attempts, each with its original selected
artifact, writer, real session/job identities and observed outcome. `trader_agents` still owns model reasoning and
execution orchestration. The conversation service neither selects research actions nor launches them.

Trusted application composition supplies the human requester, scope and a context resolver which checks canonical
artifact ownership, URI and full payload hash. A `TurnCommand` contains an explicit intent, operation key, expected
revision and exact refs. Under one store transaction, the service first checks ownership and an existing receipt, then
checks the revision and references. It appends a public turn and its receipt together. Mutating commands queue while an
attempt owns the writer. Explanation captures a bounded named snapshot; a later explanation reply retains that basis
even if execution has since advanced. No whole provider message or tool payload enters this contract.

The runtime reserves an attempt before external work and links actual execution identities as they become known.
Reservation is an idempotent fence, not permission to replay an existing reservation after restart. Recovery reads the
linked execution receipts. An ambiguous outcome keeps the fence until the runtime reconciles a real terminal outcome.
Queued work keeps its original context and is revalidated before reservation. A stop cancels pending dispatches and
requests active cancellation; a racing success stays a success and never adopts a component. The
[persistence contract](artifacts_and_persistence.md#continuing-conversation-storage) describes the atomic ledger.

### References are capabilities only after validation

`research://postgres/{artifact_type}/{artifact_id}` identifies a durable record; it is not permission to trust an
arbitrary caller payload. Consumers re-read the exact canonical record and validate its type, owner, status, scope,
lineage, and content identity before using it.

## Context map

```text
foundation <- governance
     ^            ^
     |            |
     +-- data ----+
     +-- knowledge/methodology
     +-- coding
     +-- experiments
     +-- review
     +-- ml

outer composition -> infrastructure/provider adapters
trader_mcp -> public context facades
trader_agents -> trader_mcp (never directly to context internals)
```

`foundation` cannot depend on a business context. Contexts exchange stable artifact references and bounded handoff
values, not another context's internal database rows. `infrastructure` implements ports defined inward.

### Context responsibilities

Each context has one job and a public facade. The facade is the supported import boundary; implementation modules and
concrete adapters remain behind it.

| Context | Owns | Typical question |
| --- | --- | --- |
| `foundation` | identities, results, artifact references, and persistence ports | What stable value crosses this boundary? |
| `governance` | ownership, authority, handoffs, sessions, approvals, protocol values, and revisioned research briefs | Who may create or consume this artifact? |
| `data` | symbol discovery, inventory, quality, bounded loading, and dataset evidence | Is the requested market data complete and fit? |
| `knowledge` | registered sources, chunks, retrieval, claim spans, citations, and method-card state | Which source-backed claims support this method? |
| `methodology` | method contracts, implementation validation, diagnostics, kernels, and packages | Does a supplied method satisfy its contract? |
| `coding` | isolated candidate workspaces, bounded checks, and inert packages | Can a candidate be inspected and admitted safely? |
| `experiments` | implementation admission, specifications, backtests, optimisation, and projections | What exactly was run, under which assumptions? |
| `review` | independent evaluation and adversarial evidence | What could invalidate or weaken the result? |
| `ml` | deployment manifests, adapter registries, and provider-neutral runtime resolution | Can this exact model identity be resolved? |
| `infrastructure` | Postgres and optional provider implementations | How does an outer effect implement the inner port? |

The package's public ownership maps are implemented in
`src/trader_research/governance/ownership.py` and `src/trader_research/governance/artifacts.py`.
Provider SDK payloads are normalized before reaching application logic, never inside the domain model.

## Application boundary

Public context functions return `ApplicationResult`: `ok`, operation, data, artifact references, warnings, structured
errors, and schema version. They must not add MCP metadata. The MCP adapter supplies tool ownership and side-effect
classification without changing the domain result.

Canonical writes use `ResearchArtifactStore` and a domain owner fixed by artifact type. IDs and content hashes are
stable over normalized payloads. A reference of the form `research://postgres/{artifact_type}/{artifact_id}` identifies
the durable record; it is not permission to trust an arbitrary caller-provided payload. Consumers re-read and validate
the exact canonical record.

## Application boundary and evidence flow

The usual supplied-implementation workflow is:

```text
falsifiable hypothesis brief (revisioned, canonical)
   -> Data and Strategy downstream handoffs
bounded request
   -> data inventory and quality evidence
   -> exact implementation and validation
   -> strategy/risk/backtest specifications
   -> canonical backtest run
   -> comparison or optimisation evidence
   -> independent Evaluation and Adversarial reports
```

Knowledge-backed authoring adds source registration, ingestion, retrieval, claim-span selection, field extraction,
candidate validation, and a draft method card before implementation work. The method card is evidence about a method,
not permission to ship code.

At each edge, the caller should be able to answer four questions:

1. What exact input scope and revision did this operation use?
2. Which context owns the resulting artifact?
3. Which assumptions, warnings, or blockers were recorded?
4. Which stable references must be re-read before the next mutation or conclusion?

## Durable execution boundary

Backtest, optimisation, walk-forward, and training are costly deterministic operations and share one durable job
contract. `trader_research.governance.orchestration.operations.ResearchJob` owns the bounded public lifecycle; the
operation-specific context owns its canonical child artifacts. Synchronous calls are limited to bounded preflight,
validation, compilation, status, cancellation, and reconciliation reads. Workers own leases, scheduling, retries,
joins, persistence, and resource limits. A lost response is represented as `ambiguous` or
`reconciliation_required`, never replayed blindly. Job state is operational and never substitutes for canonical research
evidence; consumers re-read exact artifact refs before interpretation. See
[Durable Research Operation Model](../../../plans/agent_designs/long_running_operation_model.md).

The first persistence slice is delivered by `PostgresResearchJobStore` in
`infrastructure.postgres`. It owns the typed `research_jobs` row and the
append-only `research_job_transitions` history, including idempotency identity,
attempt, lease, and bounded outcome references. The store can be reopened from
an independent connection and refuses immutable-identity conflicts and terminal
rewrites. `ResearchJobLifecycleService` is the deterministic application
boundary over the store: submit, status, cancel, and reconcile commands return
typed `ApplicationResult` projections and preserve actor, attempt, child refs,
warnings, and blockers. Worker execution, retry-attempt persistence, producer
migration, and MCP submission remain separate boundaries. The Console-owned
`ResearchJobWorker` now supplies the first lease-capable execution seam: it
claims only queued backtests, renews the lease through `PostgresResearchJobStore`,
and delegates canonical `BacktestRunner` construction to an injected adapter.
Expired leases are reconciled as terminal `reconciliation_required` states
instead of being replayed, preserving child-artifact identity after worker loss.

TRD-321C retains the corresponding recovery qualification under
`tests/cross_package/qualification/test_postgres_research_job_recovery.py`.
The deterministic fixture proves command and blocker semantics for every public
state, while the guarded Postgres case reloads a leased job in a fresh Python
process before reconciling a terminal result. The qualification deliberately
does not stand in for worker scheduling, model-backed, or scientific evidence.

## State and authority

Agents own bounded decisions. Domain contexts own canonical artifacts. A persisted record separates `domain_owner`,
`producer_tool`, `requested_by`, and `actor`; none of those fields silently grants another kind of authority.
A deterministic execution service is not an agent and owns no research claim.

The canonical proposal remains immutable while material assumptions are decided through explicit approvals on an
`ExperimentProtocol`. A `HypothesisBrief` is the preceding, revisioned intent contract: it records the question,
mechanism, falsifier, intended scope, typed data requirements, strategy intent, risk intent, expected evidence,
assumptions, and outcome-to-decision rules.
`persist_hypothesis_brief` writes one immutable `hypothesis_card` revision through the artifact store, rejects scope
contradictions and unauthorized actors, and returns a digest-pinned handoff reference for Data, Strategy Engineering,
and Evaluation. `resolve_hypothesis_brief_handoff` is the downstream read boundary: it re-reads the canonical
revision, verifies the payload digest and decision-rule projection, and accepts only the registered target roles. A
later revision must name the immediately preceding persisted revision; exact retries are idempotent.
Robustness findings feed Evaluation rather than being overwritten by the coordinator.
Backtest execution, optimisation scheduling, and risk evaluation do not become agents merely because the coordinator
invokes them. Deterministic services own those mechanics; Strategy Engineering is a bounded specialist because it must
reason about catalogue comparison, reuse, adaptation, and source authoring.

The UJ-08 Experiment Design boundary is qualified by
`tests/cross_package/qualification/test_uj08_experiment_design_approval.py`. A proposal must carry a complete
objective, falsifiable evaluation and robustness plan, bounded costs and runtime budget, explicit data and strategy
versions, and named stop conditions. Strict parsing and protocol construction reject missing, contradictory, or
underspecified choices; proposal creation accepts only the registered Experiment Design actor. Every material
assumption receives an attributable operator decision whose digest remains bound to the immutable proposal. Workflow
registration accepts only an approved protocol, so proposed or superseded designs cannot create durable jobs. The
retained verifier writes immutable evidence revisions with fixture, contract, command, checkout commit, and explicit
assertions. This qualifies the deterministic governance seam; it does not claim model-backed design judgment or
experiment execution acceptance. The research-owned `EvidenceJoinRef`/`EvidenceJoinResult` contract and
`qualify_evidence_join` verifier now qualify the next deterministic seam in
`tests/cross_package/qualification/test_uj08_evidence_join.py`: proposal, approval, Data scope, strategy version,
run, independent review, terminal decision, and retained public trajectory evidence are joined by exact identity and
revision. The verifier preserves missing, stale, incompatible, partial, and negative producer states and reopens its
redacted output in a fresh process. It does not claim that the independent producers, durable workers, model campaign,
or Console journey are complete.

Paper operation has a separate human-owned admission boundary. `paper_candidate_admission` records exact candidate,
strategy, risk, data, and evidence identities plus limits, broker scope, monitoring, expiry, and revocation. Its
validator re-reads canonical evidence before reporting eligibility; no research agent, MCP adapter, or admission
projection can create broker state or approve on behalf of a human.

Artifact domain ownership is distinct from the tool that produced the artifact, the workflow that requested it, and
the actor that invoked it. Governance validates those dimensions before persistence. Existing canonical evidence is
append-only: revision creates a successor or new branch rather than rewriting an accepted record.

The package can run deterministic backtests and bounded provider operations when explicitly enabled by composition.
It has no live-trading authority. It cannot use a research result to bypass strategy admission, approvals, protected
evidence roles, or operational controls in `trader`.

### State and source of truth

There are three related but different kinds of state:

| State | Owner | Meaning |
| --- | --- | --- |
| `ApplicationResult` | the invoking service | one bounded operation outcome; useful for the current call only |
| canonical research artifact | owning research context and its store | durable evidence, identity, status, lineage, and payload |
| tracking projection or agent checkpoint | its outer adapter/runtime | operational convenience; never authoritative research evidence |

The `knowledge` context owns its `KnowledgeStore` port and domain values. Concrete SQL is an outward concern under
`infrastructure.postgres.knowledge`, whose schema, row normalization, low-level repository, and
`PostgresKnowledgeStore` adapter implement that port. The same inward dependency rule applies to the canonical
research artifact store.

When a mutation response is lost, the caller reads by stable operation or artifact identity and reconciles the canonical
record. A read-only operation may be retried within its deadline. An ambiguous provider or persistence mutation is not
blindly repeated; it returns a reconciliation-required error when the terminal state cannot be established.
Data loading replays the result recorded for the matching request and operation. If the journal contains only a
preparation or an older receipt inferred from coverage, the service reports the ambiguity and reads current
availability separately. The retained records remain available for audit.

## Deterministic core and effectful shell

Domain normalization, identity, validation, comparison, and decision helpers stay deterministic. Postgres, filesystem,
Docker, provider network calls, clocks, and tracking sinks are injected effects. A mutating operation records enough
identity and status to distinguish an unstarted call, a prepared call, and an accepted terminal result, so a recovered
caller never blindly repeats a potentially successful mutation.

## Extension process

Add capability to the owning context, expose it through that context's `__init__.py`, define artifact authority when it
creates evidence, and test deterministic behavior before adapters. If agents need the capability, add a separately
reviewed MCP contract and role policy; do not import the new service from agent code.

Update the package usage guide, the relevant MCP catalogue and contract pages, and the cross-package workflow when the
public path changes. Keep the deterministic service and its focused tests independent of adapters. Context facades are
the supported import boundary; removed monolithic modules have no aliases or dual-write path.

The public ownership maps are implemented in `src/trader_research/governance/ownership.py` and
`src/trader_research/governance/artifacts.py`.

## Verification ownership

Tests mirror the package's bounded contexts under `tests/trader_research/`. Foundation tests protect transport-neutral
results, generic artifact records and stores, and projection-registry dispatch. Governance tests protect the closed
artifact-authority vocabulary, bounded specialist handoffs, agent-session decisions, orchestration plans, strict
experiment-protocol proposals and approvals, canonical-input drift checks, and typed Postgres projections. The
Postgres projection modules include offline schema assertions, but their marked adapter tests run only against the
guarded verification database; a filename does not make every test inside it an external integration.

The context that owns the asserted contract determines placement. A foundation identity helper or the generic
Postgres artifact store can be a real collaborator without taking ownership away from a governance contract.

Knowledge tests likewise remain under `tests/trader_research/knowledge/` across domain, local application, embedding,
filesystem-store, and Postgres-adapter levels. That ownership includes method-card lifecycle, open-world methodology
candidate discovery, target-bound evidence packets, field extraction and validation, and claim-span isolation because
those contracts are implemented by the Knowledge context. Computational method contracts, supplied implementation
validation, diagnostics, kernels, and packaging remain under `tests/trader_research/methodology/`. The concrete schema
and row helpers live in infrastructure, but their tests protect the knowledge context's persistence contract. Execution
requirements remain markers and collaborator descriptions rather than directory axes.

Coding tests live under `tests/trader_research/coding/`. Their workspace lifecycle-and-isolation contract uses the
real filesystem service, an injected check runner, and a fake Docker-compatible executable to prove command
construction and host-enforced limits without launching a real container. Implementation catalogue search,
comparison, and maintained templates remain Experiments contracts even when Strategy Engineering consumes them.

Experiments tests live under `tests/trader_research/experiments/`. Catalogue and template modules protect
implementation discovery separately from admission. Parameter optimisation is split into canonical workflow and
selection, objective/strategy isolation policy, and the optional Optuna provider profile so deterministic behavior,
security failures, and provider configuration do not obscure one another. A typed Postgres projection module combines
offline schema assertions with one explicitly marked guarded adapter test. Prediction-bound strategy specifications
also live here: research ML supplies a deployment read port and maintained mappers supply semantics, but Experiments
owns the strategy specification, its dependency pins, and revalidation.

Research ML tests live under `tests/trader_research/ml/`. Deterministic deployment creation, immutable dependency
validation, and adapter parity form one offline lifecycle contract. Schema registration and typed deployment
projections form a separate module with one marked guarded Postgres case. Their shared provider-neutral adapter and
canonical upstream builders remain package-owned fixtures beside those tests.

### Blocked terminal evidence at the human boundary

`governance.blocked_decisions` owns the typed `BlockedEvidenceBasis` and pure canonical-chain validation. Console
preloads records in its command transaction and calls the same validator as the research service. The basis is mutually
exclusive with substantive review refs and `SessionReviewLink`; genuine review evidence remains a separate supported
domain case. Optional session refs require an explicit canonical outcome metadata link and a valid immutable session
digest. A blocked outcome with no retained graph has no invented graph digest; the genuine session-review case retains
its existing graph identity contract. No research-to-agent dependency is introduced.

Canonical experiment session association is owned by Research governance. Optional digest-pinned `session_ref` enters
at proposal creation before approval; the workflow requester must identify that session and its approver must be the
session operator. The approved protocol, source-free job request, canonical run specification provenance and terminal
outcome preserve the same reference. Admission, worker execution and outcome recording reread canonical identities.
The Console worker adapter transports the approved pins; it cannot select a replacement session. Artifact metadata
projects session ID/digest for existing readers. No agent runtime, checkpoint or graph-persistence dependency is added.

## Qualified retained equity execution

Data services bind qualified evidence to core-owned equity captures. Experiments accepts an explicit snapshot repository, reloads the pinned capture and validates provenance/content before runner construction. Core remains independent of research. This library composition is optional; requesting a retained dataset without the repository fails rather than using mutable ingestion.

## Session-grid producer

Data loads retained core inputs and calls core's pure session-grid construction. It owns the resulting `session_observation_grid` research artifact and digest-checked reread. This adds no agent identity, SQL authority, broker operation or MCP registration. Models and execution consumers remain responsible for eligibility and horizon rules.

## Action-aware return producer

Research Data composes retained core snapshots, calendar grids and explicit action evidence into a persisted `equity_return_series`. Core owns the arithmetic; Data owns artifact identity/revalidation. Actual account mutations remain outside this producer. A successful retrospective series cannot be promoted to point-in-time evidence by changing its label: the knowledge mode is part of the content identity and validation.

## Observation-quality producer

Data composes the core candidate assessment with canonical artifact persistence. Bad rows remain evidence in the report rather than being silently removed to create a clean-looking snapshot. The library service neither fetches data nor changes execution authority. Its quality variant is distinct from the existing inventory/quality admission payload.

## Executable label producer

The Data facade exposes `ExecutableLabelRequest` and build/create/load executable-label services. The dependency-neutral `foundation.executable_windows`
owns the shared request value; `data.labels.derivation` composes core recorded-open selection and pure account action transformations,
and `data.labels.service` owns source loading and immutable research-artifact retention. Core remains independent of research.
The artifact retains full calendar/action policies, source identity, computed outcomes and exclusion/maturity clocks;
reload verifies its content hash. No schema change, new MCP registration, agent identity or Console command is needed.

## Supplied forecast replay

`experiments.forecasts.models` owns immutable supplied observations, complete decision requests and deterministic
replay into existing core prediction contracts. `experiments.forecasts.service` owns retention/reload through the
foundation artifact port. Application-owned target producers consume batches through the existing Strategy seam;
core and `trader_standard` do not import research. This is bounded supplied-input retention, not model deployment or
training governance. No core schema or MCP/agent registration changes are introduced.

The shared executable-window value belongs to Foundation, so Experiments forecast replay does not import Data services.


The E1–E8 extension campaign composes these Data/Experiments services with core retained replay and maintained target
strategies. It verifies real PostgreSQL/fresh-process evidence without adding Research dependencies to core or routing
human library consumers through agents. Generic data/model service availability and fitted scientific qualification
remain distinct dimensions.

## Custom Python input and source boundary

Core owns `StrategyContext`, `Strategy`, `StrategyOutput`, `StrategyDiagnostic` and prediction `ObservationProvenance`. Research's `FunctionStrategyAdapter` owns the small authoring adapter that invokes a plain closed-input function against one
run, materializes immutable account/history values and returns candidate intents to the ordinary core risk/execution
path. Custom raw-store Strategy subclasses are rejected at admission. Exact maintained host adapters are a separate
trusted implementation path. Features use the same closed context; core never imports research.

The plain-function route is deliberately a staged boundary. A researcher can first test a pure function against an
in-memory `StrategyContext`, then wrap that function with `strategy_from_function` and pass the resulting
strategy through the ordinary admitted backtest path. The adapter adds identity, scope and lookback declarations and
rechecks the closed input/output types; it does not expose an event store, broker, mutable portfolio or persistence
writer. This keeps the code expressing the hypothesis stable while the platform takes responsibility for causal data,
risk, execution and retained evidence. See the [worked multi-asset example](tutorial.md#start-with-a-plain-idea-function).

The portable contract is deliberately small:

<!-- verified: doctest -->
```pycon
>>> from trader.strategies import Strategy, StrategyContext, StrategyOutput
>>> class MeanReversion(Strategy):
...     strategy_id = "mean-reversion-v1"
...     evaluation_scope = "universe_snapshot"
...     required_lookback = 20
...     def evaluate(self, context: StrategyContext) -> StrategyOutput:
...         closes = {symbol: context.windows[symbol][-1].close for symbol in context.symbols}
...         centre = sum(closes.values()) / len(closes)
...         orders = tuple(
...             {"symbol": symbol, "side": "buy", "qty": 1, "order_type": "market"}
...             for symbol, close in closes.items() if close < centre
...         )
...         return StrategyOutput(orders=orders)
>>> MeanReversion.evaluation_scope
'universe_snapshot'
```

`StrategyHost` materializes the bounded windows and account snapshot, calls `evaluate`, validates the complete
`StrategyOutput`, and only then hands candidate orders to risk and the selected broker host. The same source can
therefore be selected by a backtest, paper or live host. A strategy never receives an event store, SQL connection,
broker or mutable portfolio; it can retain its own state only for the lifetime of one run-scoped instance. Persisted
cycles continue to use `decision_ts`, while `StrategyContext.as_of_ts` names the information cutoff visible to the
researcher.

Optional reusable research calculations use `trader.strategies.StrategyInputProvider`, not the prediction runtime's
`FeatureProvider` and not a new universal scalar `Signal` abstraction. The host calls each provider after bounded
context materialization and combines its declared lookback with the strategy's. A provider returns immutable
`StrategyInputs`: each value carries provider/name identity, decision and availability clocks, scope, provenance and a
bounded JSON payload. A payload may be a scalar, a per-symbol mapping, or one universe-level ranking/allocation/matrix.
The adapter rejects mismatched provider identity, scope or clock before calling user strategy code. `StrategyContext`
transports these values through the existing managed JSON codec; only their value representation crosses the worker
boundary, never the provider object or a host collaborator. These values are decision inputs, not automatically
persisted evidence; a strategy that needs a durable research record must emit a typed observation or diagnostic in its
`StrategyOutput`. Existing strategies omit providers and therefore retain their previous behavior. The [provider
tutorial](tutorial.md#add-reusable-inputs-only-when-the-idea-needs-them) shows when to introduce this seam.

`implementations.PythonSourceBundle` extends canonical `runtime_requirements.python_bundle` with plain sibling Python
modules, an explicit entry module, environment lock and named seeds. The ordinary source field must equal the entry
module. All modules enter the canonical implementation identity and static admission checks; the loader uses a fresh
private import cache per instantiation. No helper modules are installed or left in `sys.modules`. Validation and
execution both verify the exact environment. Registration itself only retains code; it does not execute it.

The lock records all installed distributions, Python/platform identity and a digest of installed Trader Python source,
including editable checkouts. Consequently even a Trader code change requires deliberate readmission. This bounded
profile supports NumPy, pandas and SciPy with absolute sibling-module imports; nested packages and runtime dependency
installation are unsupported. Seeds are passed to strategy factories explicitly; authors must use local seeded random
generators. Pinning a seed is not a claim that arbitrary user code is deterministic.

Execution profile is part of canonical runtime requirements. `trusted_local` is the explicitly recorded default for
trusted library use; `linux_bwrap` routes custom Strategy and RiskManager source, import and factory execution
into a persistent Linux namespace worker. Old identities without the canonical profile must be registered/readmitted;
there is no old-record fallback. Host prediction binding objects, arbitrary Strategy adapters and objective code are
not supported by this managed profile. They remain explicitly trusted-local capabilities. Research-agent retained packages still authorize one source
file; MCP rejects attaching extra bundle modules through that package selector. Human direct registration may submit
a bundle. Default catalogue projections omit all source modules; explicit source retrieval includes the full bundle.

For a closed numerical repair, `CodingWorkspaceService.package_closed_write` compares the cleanup record, investigation binding, definition, author and source digest with the requested write. It runs compilation on a private copy and retains an inert package. Cleanup leaves the original editor file and the latest workspace selection unchanged. Independent admission still consumes a check on the original grant.

Custom callback outputs cross back through `StrategyOutput` revalidation. The host adapter retains observations and
finite diagnostics in existing `prediction_events`, with run/cycle and implementation identity; user code receives no
writer. Diagnostic-only records have null observation fields. No database migration, new universal Signal abstraction,
or execution DAG is introduced. Core owns observation meaning/provenance checks; maintained mappers preserve raw
producer evidence and validate consumers. Research owns custom invocation and persistence, including no-trade results.


`implementations.isolation` owns the process boundary: `process` stages only Trader Python source and launches
Bubblewrap; `codec` transports closed account/bar/risk values as bounded JSON; `window_transport` sends causal bar deltas; `worker` loads the exact implementation
inside the namespace; `adapters` revalidate responses through the existing host strategy/risk interfaces. User source
never runs on the host for the managed profile. The host alone materializes historical inputs and records evidence.

Mounts include vetted interpreter/dependency installations and their linked libraries, all read-only, plus a filtered
Python source snapshot. No repository root, home, .env, Git configuration, database socket or full dataset is mounted.
Private PID/user/network/IPC/UTS namespaces, dropped capabilities, cleared environment, closed inherited descriptors
and a new session constrain authority. `/tmp` is private writable scratch; it is not a writable host mount. Runtime
installations are trusted dependencies and must not contain credentials or research datasets. AST checks remain
admission checks and are deliberately bypassed by adversarial OS qualification tests.

Before sending the implementation, the host reads Bubblewrap's worker ID through a private
launch pipe. It verifies that the process belongs to the monitor and is PID 1 in its namespace,
then retains a Linux process descriptor. If the identity or permission check fails, the launch
stops. Cancellation, timeout and close signal that descriptor once. Linux terminates the
namespace, including children that started their own sessions. Bubblewrap stays alive to reap
the worker, and Trader waits for Bubblewrap before reporting that the worker exited.

The worker preserves state within one run and is closed explicitly after admission and canonical backtest execution,
including failure/cached-result paths. Direct library consumers call `close_runtime_instance` in `finally`. Finalization
is a secondary cleanup guard. `resource_bounds` pins normalized managed budgets into implementation identity:
30 seconds per request, 300 seconds total worker lifetime, 2 GiB virtual address space per process, 300 CPU seconds
per process, 8,000,000 bytes per reply and 65,536 cumulative diagnostic-output bytes. The 8 MB input frame and
200,000-bar lookback bounds remain. Registration validates all overrides; profile-less or budget-less old managed
identities must be registered/readmitted. There is no reinterpretation of an old retained identity.

Before importing Trader or researcher code, the trusted bootstrap installs hard Linux RLIMIT_AS/RLIMIT_CPU limits
and disables core dumps. Descendants inherit those hard limits. Address-space limits include scientific dependencies
and are not aggregate process-tree RSS quotas; arbitrary multiprocessing is not a supported researcher API. A host
lifetime watchdog operates during idle periods as well as callbacks. The worker is PID 1 of its private namespace;
cancellation, timeout, failure and explicit close kill/reap that namespace, including children that create new sessions.
No cgroup-wide memory quota or multi-tenant workload isolation is claimed.

`ManagedExecutionError` carries a `WorkerFailure`: unique worker attempt ID, request index, operation, terminal code,
status, bounded message/diagnostics and exit code. Explicit cancellation is `cancelled`; budget failures, user exceptions,
protocol errors and worker loss are `failed`. Unknown exits stay `worker_lost`, not an invented OOM diagnosis. The host
retains at most 2 KiB of diagnostics and 1,024 message characters. Raw successful callback output is never diagnostics.
The existing core cycle/run failure path persists the serialized receipt in error_message. Failure after earlier cycles
preserves their accepted events; it produces no completed research result or fabricated summary.

There is no automatic retry or restored Python object state. Further calls to a terminal worker return the same failure
identity. An explicit retry constructs a fresh worker attempt. Canonical backtest retrieval checks its retained result
before strategy/risk factory construction. If run events exist without a complete result, the service refuses that run
identity and requires inspection plus an explicit new run_id. Durable job admission continues to own single-writer
execution; the direct library API is not a concurrent job-claim service. A failed research envelope can remain ambiguous
about partial replay effects even when the retained core run is truthfully failed.

Direct callers may invoke `cancel_runtime_instance` from another thread; it never calls arbitrary trusted user hooks.
This is a library cancellation primitive, not a new Console command. Missing Bubblewrap, denied namespaces, import or
protocol failure never causes a local fallback or duplicate execution.

### Representative authoring admission

The implementations package owns `submit_python_revision`: it normalizes bounded `BehaviorCase` values,
registers the multi-module bundle without importing it, then invokes canonical validation with representative
cases. `linux_bwrap` is mandatory on this path; factories and callbacks execute only in managed workers.
Each case receives fresh workers twice and produces exact order-oracle and determinism evidence. Admission
and execution share the strategy output validator, including symbol scope and observation decision clocks. Static
blockers prevent execution; runtime failures retain bounded blockers and available results. Both passed and
blocked reports are immutable research artifacts. Parent revision metadata expresses edit lineage without
replacing earlier artifacts. Console consumes these same canonical reports through its existing lineage resolver;
it does not evaluate source or manufacture a passing report. No new transport or agent authority is introduced.

### Managed component admission

For a signal, the definition selects the caller by operation and input and output kinds.
The manifest's validator must select the same caller. Registration records that contract
in the immutable entry point. Loading refuses an inconsistent entry point before executing
source. A historical EMA bearing the session label remains readable in Library.

The managed proxy sends each case to a fresh worker. The worker checks the factory result
and call signature. For a bar rule, it verifies concrete inheritance from `Signal`, checks the approved window and calls `compute_signal_evaluations` with latest-first bars. It transports the resulting scalar and indicator observations back to the host. Named-input and session calculations retain their own callers. The fixture records whether calls and invalid-input rejections succeeded, separately
from agreement with the expected values. Both count toward a passing report.

Signal, composite and allocation authoring extends the same implementation registry, revision service and Linux
worker. It does not construct a strategy context, orders or a second execution host. `ComponentDecisionService`
supplies the required evidence port: its outer `CanonicalComponentEvidence` adapter resolves Methodology meaning
and independent cases, while Experiments imports only Foundation and Governance. The returned definition is the
canonical object through a structural read port, not another configuration schema.

Before source registration, the authoring branch resolves the exact accepted definition/formal/case pins and
reserves a bounded attempt. Its request digest binds all source modules, environment, seeds, limits, owner/scope,
meaning/oracle pins and any failed predecessor. The reservation then participates in immutable implementation
identity. This ordering avoids a circular identity while ensuring a changed source submission cannot reuse authority
for another attempt. Static admission runs before any source executes; factories receive only the definition's
configuration and callbacks receive the complete pure core input values.

The checker runs every normal case twice in fresh workers, comparing all values, clocks, constituent identities,
statuses, reason codes, weights and cash. Required malformed inputs travel unnormalized to the worker boundary;
success requires two actual classified rejection receipts. A single host monotonic deadline spans initialization,
every worker and all cases. Worker replies retain the existing frame, diagnostic, CPU and address-space limits.
The worker cannot acquire data, submit orders or change the independent answer key.

Implementation and report records use the existing immutable artifact writer with explicit owner/scope and complete
payload digests. A failed attempt retains its source and blocked report; repair creates a new version with the same
oracle. If registration is known but result publication is uncertain, the reservation retains the exact implementation
pin as ambiguous. Reopening never relaunches that reservation or replenishes its budget. Completion requires actual
canonical report evidence; human adoption is a later decision. Catalogue reads preserve this distinction and never
present a technical pass as adoption or scientific validation.

### Canonical execution policy and retained receipts

Backtest specifications validate an explicit recorded-open policy and require retained timed equity input when
selected. The research execution adapter passes that policy through `ResolvedBacktest`; core continues to own
pending orders, exact reference selection, costs and account updates. Managed risk JSON replies normalize their
order clocks at the host boundary before reaching either broker path. A newly executed backtest returns the
artifact store's normalized payload, matching later canonical reads rather than exposing pre-persistence NaNs.

## Session momentum label composition

`data.labels.session_momentum` owns the pure E1 composition of core minute session grids and action-aware statistical
returns with the existing executable-label producer. It retains `x`, `z`, and paper `y` as distinct timed variables,
plus the independently eligible delayed raw-open outcome. The service adapter in `data.labels.service` loads the
retained source and stores one content-addressed Data-owned artifact. Reload verifies all values, clocks and exclusions.
No persistence migration, agent identity, MCP registration, or maintained strategy implementation is introduced. Model
fitting and strategy execution consume this evidence through their own existing boundaries; they must enforce each
variable's availability and must not substitute the association target for executable account performance.

## Prospective study declarations and execution binding

`governance.studies` owns strict study choices and binding values. `experiments.studies` owns immutable human-attributed
amendments, content-verified protocol resolution and execution admission. `study_protocol` is Experiments-owned. Freezing resolves the existing passed strategy/risk specification
lineage, including admitted Python/environment identity, without requiring acquired data. This composes existing
admission rather than creating another implementation catalogue or agent identity.

The canonical backtest specification's `assumptions.study` selects the protocol, variant and date partition. Its
creation, validation and passed-specification loader call the same study binding validator. Core execution remains
unaware of study declarations; the existing research runner resolves and verifies qualified retained inputs and keeps
the study binding in result provenance. No database migration or alternate execution engine is introduced. This public
Python path coexists with the existing Console exploratory proposal/approval/job workflow; it does not grant that
workflow new UI capabilities or bypass its human approval requirements. MCP has no new freeze tool or agent authority.

The managed Python source copy and environment content identity use the same explicit source inventory: Trader
package Python files plus the distribution-level `trader_logging.py` module. This includes the core's diagnostic
import without mounting the checkout, credentials or data. Changes to that module invalidate the declared runtime
identity just like changes to package source. The host adapter projects admitted numeric diagnostics into a scoped
backtest logger; this does not grant researcher code a new logging or execution authority.


Research lifecycle diagnostics are owned by `experiments.diagnostics`, an imperative-shell adapter over the shared
stdlib-only logger. The public `research_logging` context binds the application sink and operation ID using ContextVar;
service decorators preserve application results and terminal status, while phase scopes describe actual effects.
Resolved invocation accepts an explicit sink and core preserves the parent operation ID. Research admission,
execution and reopen services emit only bounded host projections. Artifact-save success is published after the store
returns; logs are not an additional persistence authority. Importing services installs no handlers or environment
configuration. Core still has no research dependency. Worker lifecycle diagnostics are described below.


The managed process owns a host-only `isolation.diagnostics.WorkerDiagnostics` adapter. It captures the application
sink and parent correlation at construction, refreshes call correlation and retains a detached snapshot for watchdog
and cancellation threads. It never sends logging context into the worker protocol or reads payloads for log rendering.
The existing selector loop emits an INFO waiting observation at most once per five seconds; no extra heartbeat thread,
retry, deadline extension or execution budget is introduced. Per-call events are DEBUG, lifecycle and terminal events
are unsampled. `worker.exited` follows namespace cleanup; a terminal cause is published once from the retained host
failure classification. Cancellation sends the termination signal before diagnostic delivery, so logging cannot postpone that signal.
Raw diagnostic capture and canonical failure receipts retain their existing separate contract.

Data readiness uses the core market-data diagnostic scope with research-owned result projections in
`data.diagnostics`. Nested provider, inventory and quality operations retain operation correlation. Application
result failures are observed as failures even when a service returns normally; retained snapshot, session-grid and
eligibility summaries are emitted after storage returns successfully. This leaves policy, evidence identities,
mutation journals and deterministic calculations unchanged.


Managed risk initialization now returns validated terminal-history requirements through the worker descriptor.
`ManagedRiskManager` stores those declarations without running custom Python on the host. Before each request it
selects the declared subset of `RiskContext.history`; the codec reconstructs immutable core history values, including
coverage, decision clock and host sequence. A missing required view is an error, not empty history. The host history
owner never crosses JSON. Core `RiskPipeline` and research `RecordingRiskPipeline` union child requirements and trim
views per manager. The codec now also transports typed `RiskAccountSnapshot` and final `admitted_count` values.
The recording pipeline exposes leaf adapters through `components()`: durable core decisions retain each implementation
identity while research retains its existing telemetry. These contracts do not grant paper recovery or broker authority.
Runtime source changes require environment recapture and readmission, as for every managed Python contract change.

### Causal managed Python window transport

`isolation.window_transport` is the managed strategy protocol. The host adapter encodes only bars already selected
by `materialize_strategy_context`; the isolated worker reconstructs a closed `StrategyContext` before calling user
code. One encoder and decoder belong to one worker attempt. The first decision is a complete reset. Each later
decision carries an exact consecutive sequence, predecessor, ordered bar identities and changed bar values. Scope
or lookback change sends a complete reset within that sequence. The decoder rejects a missing, replayed or skipped
sequence even when the message claims to be a reset. There is one managed `evaluate` reader; full-window requests are
not accepted by the isolated worker.

Both ends retain only the previous host-selected bounded window. Changed values upsert explicit revisions; the
transmitted order deterministically evicts removed bars. Validation completes before the decoder commits new state
or calls researcher code. Worker loss, fresh trials and source/environment readmission create a new worker and reset
the cache; they never restore arbitrary researcher object state. Missing, stale, oversized and future inputs fail
rather than silently fill a cache gap. Account values and mature training labels are sent freshly on every request;
bounded manager-selected risk history remains a full snapshot.
There is no shared memory, new mount, store/reader capability, whole future dataset or user-managed host cache.

#### Measuring custom Python transport before changing it

The preceding qualification harness remains retained under `tests/trader_research/experiments/transport_profile/`.
Its decision gate required transport to occupy at least 15% of representative complete-run time and the prototype
to predict at least 10% complete-run improvement. Timing includes actual admission, execution, canonical result
publication, store close and fresh-process committed readback. Cold worker startup is separately reported; it is
not mislabeled as steady IPC. Copy/framing, worker decode/context construction, user compute, bytes, CPU and RSS
remain inspectable. Nested timing details overlap and cannot be summed as independent percentages. See the
[verification protocol](../../trader/docs/testing.md#managed-python-transport-profile) for retained results and limits.

The retained profile justifies proceeding with bounded bar deltas for the measured eight-symbol/256-bar,
1,000-decision universe journey: transport occupied 81.34% of complete-run time, with 65.49% predicted and 66.29%
median paired observed improvement. All paired economics and ordered evidence hashes matched exactly. The
one-symbol/32-bar author/admit/run/reopen journey did not meet the gate (12.59% transport, 8.40% predicted,
8.68% observed); its six cold worker starts dominate this short run. At that prototype checkpoint, reused admission and longer E1 runs were
unqualified, so that result was not a general rejection of optimizing E1. The large-window cost is predominantly
host bar detachment and JSON encoding; retain full bounded risk-history snapshots. The integrated runtime must
preserve public researcher contracts and authority. These profile measurements were for the frozen prototype,
not a production speed claim; complete evidence and limits are in the linked verification protocol. The
implemented delta is measured separately by the integration comparison below.

The earlier isolated implementation comparison from source `ff060ec` used actual admitted Linux workers,
guarded PostgreSQL publication, writer close and fresh-process evidence readback. One eight-symbol/256-bar,
100-decision pair took 68.79s with full windows and 49.55s with production deltas (27.98% shorter). A one-symbol/32-bar,
1,000-decision E1 engineering pair took 49.87s and 46.33s (7.10% shorter). Economics and ordered evidence matched
exactly after normalizing only risk manager/composition IDs derived from the changed Trader source digest; the
comparator checks their references and all other fields. Two 100-decision E1 pairs were noisy and showed 6.91% and
3.53% regressions; their two-pair median exceeds the 5% regression guardrail by 0.26 percentage points. These
samples do not establish the original five-pair, 1,000-decision universe median gate or full release qualification.
Raw reports, comparator results and local log hashes are retained in `artifacts/qualification/python_transport/production/`.
These are historical samples, including the failed short-E1 guardrail. The subsequent
[integration comparison](../../trader/docs/testing.md#managed-window-transport-integration) owns the resolved verdict and
separates startup/admission variability from steady replay cost; the failed samples are not deleted or relabelled.

### Runtime completion before research publication

Backtest execution consumes the core `BacktestCompletion` contract. Core owns the run-to-stream binding and committed
prefix; Experiments verifies it before publishing or reusing a passed canonical run. It retains the receipt inside
the serialized result. The research store confirms its own artifact write separately. This dependency remains inward
and adds no research callback to the hot path. Publication interruption leaves explicit incomplete outer work and
cannot trigger automatic strategy replay. See [persistence](artifacts_and_persistence.md#backtest-completion-and-separate-artifact-publication).


## Integrated execution and publication boundary

Research constructs/admit-checks exact strategy and risk revisions, builds `ResolvedBacktest` with the retained
account policy, and calls core execution. The [core walkthrough](../../trader/docs/runtime_hot_path_and_reconciliation.md#hot-path-overview)
owns the cycle and persistence semantics. `experiments/backtests/execution.py` validates successful core completion
before the separate canonical artifact save and revalidates completion on reuse/reopen. Strategy/risk workers close
through application lifecycle cleanup; a core result alone does not certify a saved research artifact.

The integrated managed adapter uses `window_transport.WindowEncoder`: one full reset then ordered bar changes,
with strict reconstruction by `WindowDecoder`. It receives a complete `StrategyOutput`; account/label/risk facts stay
fresh detached snapshots. This bounded protocol state belongs to one worker attempt and cannot survive a trial reset.
No worker receives a database/broker handle. The transport changes neither causal input selection, ordinary custom
Python strategy authoring nor core authority. See [current integration evidence](../../trader/docs/testing.md#managed-window-transport-integration).

## Caller-owned stored-data qualification transactions

A human application command may supply exact already-fetched `BarRecord` values to the public Data services rather
than sharing its asynchronous database connection with synchronous domain code. Data rejects scope drift and computes
canonical inventory, content identity and quality using the same core rules. Frozen source/calendar assessment and
optional explicit research eligibility remain Data-owned; the outer application owns authentication, resource/time
bounds and its receipt. The Console stages these genuine records and atomically writes canonical artifacts and
projections with its saved scope/receipt. No provider load, broker dependency or automatic approval enters this path.
See [the Data contract](data.md#qualify-an-already-fetched-exact-selection) for the full source-to-result sequence.


Maintained implementation admission is also Research-owned. The `implementations.maintained` boundary builds only
server-allowlisted catalogue definitions and pins the full installed core/maintained Python source manifest into the
canonical implementation version. Console translates an explicit authenticated command into existing registration
and validation calls and atomically persists their real artifacts with its own receipt. Canonical passed-admission
readers and runtime constructors reject installed-source drift before execution; they do not silently regenerate a
report. Custom Python revisions retain their separate canonical source/bundle admission path. See
[exact maintained admission](experiments.md#exact-maintained-implementation-admission) for inputs, limits and failures.

## Reusable component definition boundary

Methodology owns `ComponentDefinition` and `ComponentServices`: one canonical meaning, exact child/configuration
pins and independently derived formal evidence. Its reference oracle is deterministic and independent of maintained
or generated implementations. Core owns pure score/allocation values; maintained code lives in `trader_standard`.
The definition service does not import an agent, transport, worker or broker and cannot create human acceptance.
The implementation-brief response is a projection, not a parallel semantic model.

For signals, Foundation maps the declared operation and the input and output types to
the installed signal protocol. Methodology gives Engineering the protocol source and prepares independent cases.
Experiments checks the same caller and case identities before running the candidate. The numerical contract retains
its public name under `methodology.signal_interfaces`. Agents obtain the numerical review and validator identities
through the public `trader_research.methodology` facade.

A formal report pins the installed validator source. A change to that source, including the shared caller contract,
can make a retained report ineligible for new work. The earlier report and decisions remain historical evidence.
Revalidate the definition and review the new report before authorizing a new attempt. Never replace a digest on an
earlier report.

A proposal is normalized before effects. The service resolves scoped predecessors/children, derives its identity
and writes through `ResearchArtifactStore.save_immutable_artifact`. Validation resolves the retained definition
again, checks formal obligations, persists synthetic cases and then retains the exact report. A failed report is
also immutable and inspectable. Interrupted validation may leave a case manifest without a report; retrying the
same definition creates the same manifest/report identities and safely rejoins them. There is no mutable current
version pointer in this layer. Human working revisions, decisions and conversation dispatch belong to Governance.

An actor-only conflict has a narrow meaning at the immutable store boundary. Both stores compare the full
content, requester, scope metadata, producer tool and status first. When the only difference is the actor,
Methodology can read the original case manifest or formal report after recomputing it. A definition write
still rejects a change in authorship. Concurrent validators retain the winning producer and timestamps.

The generic artifact adapter now distinguishes mutable lifecycle records from insert-only evidence. The explicit
Postgres installer adds the `immutable` column to the existing base relation; both write paths enforce it. There is
one current reader and writer contract, with no fallback shape or dual-write representation. API/MCP adapters must
use these services with trusted principal/scope and must not make direct SQL writes. Library projections and
component authoring adapters consume these exact immutable references.

### Document selection on public research questions

The conversation ledger hashes the submitted command before resolving optional exploration defaults.
Under the admission lock it binds an omitted document selection to the most recent human exploration
in that conversation. An explicit empty list restores ordinary discovery. Each accepted turn captures
its effective selection. Replaying an operation therefore recovers its original receipt even when later
questions selected other books. The host validates the selected source IDs and file digests on admission
and again before dispatch. Component approvals stay independent of document selection.

## Human component decisions and checked adoption

Governance owns the operational `ComponentWorkingState`, not a second copy of component meaning. The root ID is the
initial definition ID. Its current exact definition and revision answer what the researcher is editing; immutable
human receipts answer what was accepted, authorized, adopted or rejected. Selecting a successor clears applicability
of old acceptance and grants while preserving every earlier receipt and running attempt's original pins.

`ComponentDecisionService` receives a required `ComponentEvidenceResolver` and the existing trusted human-principal
predicate. The concrete `infrastructure.component_evidence.CanonicalComponentEvidence` composes Methodology's scoped
meaning/formal-case reads with Experiments' source/environment and independent-report validation. This is the one new
outer `infrastructure -> methodology` dependency. Governance still imports only Foundation; Experiments never imports
Methodology. `ComponentBrief` is a transient read projection over the existing canonical definition, cases and pins,
not an independently editable semantic object. The architecture test retains these directed, acyclic boundaries.

An owning authenticated human first accepts a formally checked exact meaning. A separate decision authorizes a finite
attempt count and aggregate deadline. The worker consumes one reservation before executing; an existing reservation is
returned as a replay and cannot authorize another launch. Completion rechecks the actual source, environment, reserved
request, exact definition/formal/case chain, validator identity and two whole outputs for every independent case.
Required invalid-input cases must contain the two actual worker rejection receipts. Only a later explicit human
adoption binds a successfully completed exact implementation/report to the current accepted meaning.

The service's retry ordering is deliberate:

<!-- verified: source-excerpt ../governance/orchestration/component_decision_services.py -->
```python
self._owner(state)
if self._receipt_replay(state, command.operation_key, digest):
    return state
_revision(state, command.expected_revision)
```

A response lost after commit returns the original receipt even if the working revision has since advanced. A changed
request under that key conflicts. A genuinely new request must match the current revision. No decision here establishes
scientific support, profitability, qualified market data, historical-run approval or authority to trade.
