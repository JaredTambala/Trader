# Artifacts And Persistence

Canonical research artifacts are immutable, typed records. Each contains an artifact type and ID, domain owner,
producer tool, requester/actor attribution where required, status, metadata, normalized payload, source hash, schema
version, and timestamps supplied by the concrete store.

`foundation.artifacts` owns the generic record/reference/store contract. `governance.artifacts` maps business artifact
types to their exclusive domain owner. Concrete Postgres persistence lives in `infrastructure.postgres`.

Research knowledge persistence uses a separate, context-specific `KnowledgeStore` port. Its Postgres schema and
adapter live under `infrastructure.postgres.knowledge` and are exposed to composition as
`trader_research.infrastructure.postgres.PostgresKnowledgeStore`. This store owns knowledge sources, evidence units,
embedding indexes and vectors, ingestion reports, and method-card revisions. None of those tables or adapters belongs
to the core `trader` event store.

## Explicit PostgreSQL storage setup

A human reviewing a run in Console needs both canonical Research artifacts and the query projections that expose
retained decisions. The Research owner installs these together through
[`PostgresResearchArtifactStore`](../infrastructure/postgres/artifact_store.py), using an explicitly selected database
connection and `ensure_schema=True`, and closes the store afterward. Normal read compositions use
`ensure_schema=False`; Console startup and request handling do not own Research installation.

The constructor's schema branch is small, but consequential:

<!-- verified: source-excerpt ../infrastructure/postgres/artifact_store.py -->
```python
        if ensure_schema:
            self.ensure_schema()
```

`ensure_schema()` executes the declared `RESEARCH_ARTIFACT_SCHEMA_STATEMENTS` in order. These include canonical
`research_artifacts`, `research_next_decisions` and the other context projections. The installation therefore provisions
the Research store as a whole, rather than extracting one table's DDL into a Console migration. It creates missing
relations without generating evidence rows. Existing supported relations retain their identity, ownership, grants and
records; repeat installation is supported. Before operating on an existing database, retain the relation identities,
owners and grants and exact canonical/projection row counts and hashes, then compare those after installation and
reinstallation. Use the intended database identity explicitly rather than a historical test or demonstration database.

The store uses autocommit for these statements, so a later schema failure can leave earlier statements installed.
An incompatible legacy canonical schema fails closed with `ResearchArtifactStoreError`. Retain the error, inspect
which relations were installed, and resolve the named owner/schema incompatibility before retrying. Do not drop an
existing artifact table to make a production installation succeed. This setup operation grants no research, execution
or deployment approval, and does not manufacture missing canonical evidence from core runtime rows.

For Console's next-decision surface, check the exact column mapping in
`trader_console_api.repositories.next_research_decisions_schema`, then authenticate and read the run's decision basis
and bounded decision history. Repeat those checks after reinstalling. A readable empty history is valid; a run with
no canonical Research artifact must retain its unavailable basis and disabled decision command. The guarded
`tests/trader_console_api/repositories/test_postgres_blocked_decisions.py` separately proves immutable decision
persistence and fresh-process reopen using disposable evidence, without writing a human decision into real data.

## Record anatomy and lifecycle

An artifact record answers four questions before another context consumes it:

| Field group | Purpose |
| --- | --- |
| type, ID, schema version | identifies the contract and exact revision |
| domain owner, producer tool, requester, actor | records authority and provenance separately |
| status, timestamps, operation identity | describes lifecycle and recovery state |
| normalized payload, source hash, scope, lineage | makes the evidence reproducible and comparable |

The normal lifecycle is `prepare -> validate -> persist -> read and revalidate`. The application service owns the
deterministic preparation and validation rules; the concrete store owns durable persistence and transaction behavior.
Consumers do not treat a successful write response as a substitute for re-reading the accepted canonical record.

## Trust model

An `ArtifactReference` is a pointer, not evidence by itself. At a trust transition, load the canonical record through
the configured store, require its expected type and accepted status, and compare its digest/scope to the requested
work. Never make an execution decision from an LLM-authored restatement of an artifact.

## Idempotency and revision

Content-derived IDs make equivalent deterministic artifacts converge. Operations with external or filesystem side
effects also use stable operation records. A changed material input creates a new identity or successor record. Accepted
records are not edited to make a later run appear prospective. A later admission for the same candidate must carry
`supersedes_admission_id` pointing to an existing admission for that candidate; unlinked material changes are rejected
at the persistence boundary.

## Projection

MLflow and filesystem exports are non-authoritative projections unless a contract explicitly says otherwise. The
canonical Postgres artifact remains the source of workflow truth, while projections support observation, comparison,
and interoperability.

## Durable research jobs

The accepted `ResearchJob` contract has a separate operational projection under
`research_jobs`; it is not stored as a `research_artifacts` payload. The
`PostgresResearchJobStore` adapter persists request and execution identities,
attempt and lease fields, status, bounded artifact references, warnings, and
blockers. `research_job_transitions` records each admitted snapshot so a fresh
connection can inspect the lifecycle without relying on a worker process.

Admission is idempotent by `idempotency_key`. An exact repeat returns the
existing job, while a changed request digest or other immutable identity fails
closed. Non-terminal updates append a transition and terminal records cannot be
overwritten. `ResearchJobLifecycleService` now provides the deterministic
submit, status, cancel, and reconcile command boundary over this store. It
preserves request identity, actor, attempt, child refs, warnings, and blockers;
it does not schedule workers, create retry attempts, migrate producers, or
expose an MCP transport.

The retained TRD-321C qualification campaign in
`tests/cross_package/qualification/test_postgres_research_job_recovery.py`
replays the complete public state matrix (`queued`, `running`, `partial`,
`succeeded`, `failed`, `cancelled`, `ambiguous`, and
`reconciliation_required`) with duplicate admission, cancellation, partial
child refs, expired leases, and provider or Postgres loss represented by
explicit blockers. Its JSON report records the fixture, contract, checkout,
command, assertions, and blocker states. The in-memory campaign runs offline;
the fresh-process Postgres assertion is guarded by the controlled verification
environment. This is deterministic lifecycle evidence only and makes no
model-backed or scientific acceptance claim.

## Replay identity evidence

`dataset_manifest.replay_data_identity` is the Data-owned proof attached to a qualified scope. It uses the
`sha256:bar-content-v1` algorithm and records a canonical content digest, row count, source semantics, and inspection
timestamp. A backtest specification snapshots this payload. A successful `backtest_run` adds an execution receipt with
the qualified and observed digests, observed row count/source semantics, and validation timestamp. Consumers must treat
missing or mismatching identity evidence as a refusal to execute; a query-scope `dataset_id` or a copied manifest hash
alone does not prove the bars that the runner replayed.

## Human paper-candidate admission

`paper_candidate_admission` is the governance record between research evidence and paper-runtime startup. It is
owned by the Orchestration domain, but only a human principal may create, approve, reject, or revoke it. The record
pins the candidate reference, exact strategy/risk/data versions, evidence references and payload digests, risk limits,
broker/account scope, monitoring policy, unresolved limitations, decision, approver, decision time, and expiry. A changed evidence payload or
source hash blocks revalidation; approved records also block after expiry or revocation. Revocation creates an
append-only successor and does not mutate the original record. Any later material admission change follows the same
successor rule. Agents and MCP identities have no admission authority,
and this contract performs no broker or runtime mutation.

## Human next-decision revisions

`research_next_decision` is the human-owned review boundary after a backtest. A revision records exactly one
`reject`, `refine`, or `continue` outcome, rationale, operator, decision time, source `backtest_run`, Data artifact,
implementation references, assumptions, review artifacts, and explicit limitations. `refine` and `continue` must carry
a `BoundedNextExperiment` with its own Data and implementation references, evaluation window, run limit, and success
criteria; `reject` cannot carry a successor. The constructor resolves every reference through the canonical store,
checks pinned source or payload hashes, rejects missing or incompatible review evidence, and permits only a human or
operator principal to write.

Decision identity is content-derived. The first revision is `1`; later revisions append a contiguous revision and point
to the immediately preceding artifact through `supersedes_artifact_id`. Existing revisions remain immutable and exact
replays return the original record. The Postgres projection `research_next_decisions` exposes query fields for the
Console while the full payload in `research_artifacts` remains authoritative. The record is a research decision only:
it does not approve deployment, paper trading, profitability, or broker mutation.

A decision can alternatively contain `blocked_evidence` with an exact `outcome_ref`, complete structured `blockers`,
optional explicitly linked `session_ref`, and `scientific_review_status: not_assessed`. In this case `review_refs` is
empty and `session_review` is absent. Every cited input and nested protocol reference must pin `payload_sha256`;
the resolver verifies canonical content, source run Data/strategy/risk lineage, and full blocker equality. The complete
basis contributes to the immutable decision digest and survives exact replay and fresh-process recovery. Canonical
protocol hashes retain source assumptions, while decision assumptions and rationale record the human interpretation.

## Equity capture references

A qualified dataset manifest may carry `equity_snapshot_id` and `equity_snapshot_source`. Its dataset identity binds the capture and qualified subset scope, while `replay_data_identity` still verifies the qualified replay subset. The corresponding quality artifact is bound to that dataset ID. Actual observations reside in core equity snapshot tables, not in the research artifact JSON. Capture retention precedes artifact writes; a failed later artifact write can leave an unreferenced capture, never a successful manifest pointing at an uncommitted capture. These two repositories are not one transaction.

## Session observation grid artifact

`session_observation_grid` belongs to Data. Its content-derived ID pins actual minute-derived observations, the source capture ID, a full bounded calendar, interval alignment and availability. The payload retains grid/content identities and complete/missing/partial interval counts. It uses the existing PostgreSQL research artifact store; no new operational projection or schema is required. Fresh-process reads verify the content-derived ID. Captured partial bins are not automatically eligible research samples.

## Equity return series artifact

`equity_return_series` is Data-owned. It stores actual raw/statistical observations, source capture/grid IDs, full grid/action evidence, the action knowledge mode and reinvestment convention. Its content-derived ID is recomputed on read. It uses the existing research artifact table without a new schema or projection. Captured status denotes producer output, not scientific approval or an account equity curve.

## Equity eligibility report variant

The Data-owned `data_quality_report` variant `equity_observation_eligibility` retains an `assessment` with raw candidate identity, source/calendar/policy, actual defects and separate session/decision findings. Its report ID hashes the complete assessment and is recomputed on read. It uses existing artifact persistence without a new projection. A captured report may show unsuitable data; status is not an eligibility approval.

## Executable outcomes and supplied forecasts

The ownership registry identifies `executable_label_series` as Data and `supplied_forecast_sequence` as Experiments.
Labels retain actual gross outcomes and maturity; forecast sequences retain supplied expected values and availability.
Neither artifact grants agent permissions. Both use the existing research artifact store and content-derived IDs;
loaders revalidate complete payload identity. A revised value/policy creates a new ID, never a mutable alias. Forecast
replay reconstructs fresh core prediction batches so one policy cannot mutate another's retained inputs. Isolated
PostgreSQL/restart checks are `tests/trader_research/data/test_executable_labels_postgres.py` and
`tests/trader_research/experiments/test_supplied_forecasts_postgres.py`.

## Worker lifecycle ownership

Console's two backtest worker adapters use one `worker._run_backtest_once` execution and terminal-write sequence.
Research retains its own approval/lineage checks, job table, unique lease-token fencing, append-only transitions and
partial artifact references. Saved definitions retain their scoped store and bounded retry of unreserved work.
Both reject expired or superseded writes; neither automatically reruns an expired reserved producer. Core resolved
invocation constructs the runner, while Research still owns canonical backtest receipts and retained-run lookup.
Stop old worker processes before deploying changed internal repository signatures; no mixed-version shim is supported.

`study_protocol` retains a frozen prospective design, attributed human owner, admitted strategy/risk specification
and validation hashes, and optional parent/reason amendment lineage. Its content-derived ID covers all these values.
Reopening checks the identity and current canonical admission evidence; changes fail closed. Canonical backtests retain
`assumptions.study` and exact input snapshots in their existing specification provenance. This is a declaration and
run-admission contract, not a completed study ledger or independent scientific review.

## Backtest completion and separate artifact publication

A passed canonical `backtest_run.bundle.result.completion` retains the core run receipt. The execution service verifies
it against successful runtime status, initial stream binding and the required committed prefix before saving the
artifact. Matching-run reuse repeats that check and never invokes the strategy. Missing/drifted completion fails
closed. An empty run remains blocked and has no durable-success receipt.

Core evidence and research artifacts have separate owners and commits. A failed or interrupted artifact save can
leave complete core evidence with no canonical research result. A retry may return the existing immutable artifact
if the save actually committed; otherwise the existing core run prevents automatic replay under that ID. Inspection
and an explicit new run identity remain available. No distributed transaction or publication-resume mechanism is
claimed. `get_backtest_results` returns retained canonical evidence; the tutorial's fresh-process reopen additionally
checks that receipt against runtime PostgreSQL. Verification is in
`tests/cross_package/workflows/test_python_research_journey_postgres.py`, including real isolated Python, synchronous
and buffered evidence, idempotent reuse, publication failure and fresh-process reopening.

## Insert-only component evidence

`component_definition`, `component_formal_report` and `component_reference_cases` belong to Knowledge/Methodology.
Definitions carry requester/scope and immutable predecessor/child pins; reports and cases bind the exact definition
content. A pin uses the existing `ArtifactReference` with a canonical URI and full `payload_sha256`. The service
recomputes the definition identity and payload digest when reading. Wrong owner/scope, changed content or wrong
artifact kind fail before a reference can influence another record.

The service supplies a normalized `ResearchArtifactRecord` to `save_immutable_artifact`. Postgres inserts the row
with `immutable=TRUE`; concurrent identical attempts converge on the unique type/ID key. A loser reads and compares
the retained payload, status, owner, producer and attribution. Identical retries return the original timestamps;
conflicting retries fail without overwriting anything. The existing mutable `save_artifact` also refuses an
immutable row; a database trigger rejects direct updates/deletes through other repository writers. Console readers
select the canonical record columns explicitly, so the storage-only guard flag is not an extra record field.
A transaction includes the winning row and any registered projection. Connection failure after a
commit can therefore be resolved by retrying the exact content, rather than manufacturing a new version.

The explicit artifact installer adds `immutable BOOLEAN NOT NULL DEFAULT FALSE` to an existing relation. Existing
mutable lifecycle behavior keeps its ownership; new component evidence is insert-only from its first write. This
is one active schema, not a compatibility reader. Repeat installation is idempotent. Normal API startup should use
`ensure_schema=False`; deployment owns installation. The guarded Postgres tests in
`tests/trader_research/methodology/test_postgres_components.py` cover concurrent insertion, fresh-process reopening,
predecessor/report retention and rejection through the mutable writer. In-memory checks do not prove durability.

## Continuing conversation storage

A conversation is operational public state, separate from both immutable research artifacts and private runtime
checkpoints. `PostgresConversationStore` receives a caller-owned connection and performs no DDL during construction.
Deployment explicitly calls `ensure_schema()` or applies `CONVERSATION_SCHEMA_STATEMENTS`. There are three tables:
`research_conversations` holds immutable ownership and the current revision/dispatch/attempt projection;
`research_conversation_turns` holds ordered immutable public turns; `research_conversation_receipts` holds immutable
operation acknowledgements. A receipt names its exact turn. Updating status does not rewrite earlier public text.

One conversation row lock covers revision checks, context revalidation, ledger append, receipt insertion and projection
update. An insert failure rolls back the entire mutation. Two writers cannot both reserve the same investigation.
An identical request returns the original receipt before checking its now-old expected revision; changed content under
the same key conflicts. History uses a stable sequence cursor with an SQL limit of at most 100 through the service.
Ownership is checked independently of that page, without loading the complete history for authorization.

Each attempt captures the original turn and exact context. Linking a real session or job retains its identity, and a
terminal outcome cannot be overwritten. A newly constructed store reads committed state; it never launches or resumes
work. If a process died after reserving an attempt, the next process must inspect the corresponding runtime/job receipts.
Until that outcome is known, `ambiguous` retains the writer fence. Only a reconciled outcome releases it. Pending commands
whose selected version changed become explicitly `stale` and require a new deliberate command.

Human identity and scope come from trusted application composition. The public command does not accept an actor, raw
provider messages or arbitrary metadata. Canonical references identify the artifact through their URI and retain only
the payload hash in metadata; they do not duplicate the artifact ID or a version alias there.
Text has a 12,000-character bound, with hidden reasoning blocks and recognizable credential values redacted before
storage and receipt hashing. This is defense in depth: the runtime must supply a deliberate public summary, never an
unrestricted transcript. Specialist questions retain their actual role/delegation and asked-against revision; answers
bind that exact question and selected version. The deterministic tests are
`tests/trader_research/governance/test_conversations.py`; real restart, concurrent writer and rollback contracts are
`tests/trader_research/governance/test_postgres_conversations.py` and require the guarded Postgres fixture.

## Component decision receipts and authoring recovery

The Supervisor's separate `agent_decision_receipt` records one accepted research decision. On a lost
acknowledgement, its unchanged session, branch, sequence, receipt ID and complete payload reopen the canonical
receipt through the existing MCP operation. This also works for an acknowledged terminal cancellation whose
response was lost. A different receipt at the same sequence is a conflict. A new transition still requires an
open branch and the next exact sequence.

`PostgresComponentDecisionStore` uses a caller-owned connection and explicit `ensure_schema()` installation. Constructing
or reopening it performs no DDL and dispatches no work. `research_component_working` retains immutable owner/scope/root
identity and the revisioned current selection. `research_component_decision_receipts` is the append-only human ledger;
`research_component_authoring_attempts` retains reserved exact meaning, source-request identity, timeout and actual
outcome. Meaning remains in the existing immutable component artifacts, and technical reports remain Experiments-owned.

One root row lock covers the ownership check, exact retry lookup, revision check, receipt or attempt insertion and
projection update. The transaction commits before an acknowledgement returns. Receipts have a database update/delete
guard, including their insertion transaction ID. The storage-only `recorded_txid` on receipts and attempts supports
snapshot-consistent enumeration without putting SQL identities in user-facing references. Attempt status is a current
operational fact; its insertion transaction is not a history of later status changes. Immutable technical reports and
human receipts are the history used by the Library.

A reservation consumes one attempt even if source validation fails. It pins the human grant and the accepted
meaning/formal/case refs before any worker can start. The aggregate timeout must also fit the existing worker limits.
A second request with the same operation key returns the original reservation and `replayed=True`, including after a
process restart. It does not refund budget or launch another worker. A new request fails while a reserved or ambiguous
attempt remains unresolved. Revocation prevents new reservations without claiming to cancel an already running worker.

| Observed interruption | Retained state | Recovery |
| --- | --- | --- |
| Decision committed, response lost | Immutable receipt and advanced revision | Retry the identical command; receive the original receipt. |
| Reservation committed, worker effect unknown | Reserved attempt and consumed budget | Inspect actual runtime/evidence; never launch from a replay. |
| Implementation saved, report acknowledgement missing | Ambiguous attempt with the exact known implementation ref | Rejoin its scoped source/request identity and resolve the actual report when available. |
| Failed independent checks | Failed attempt and immutable blocked report | Keep the failure; a separately reserved source successor uses the same accepted oracle. |
| Manual edit while an old attempt runs | New selection, old attempt still pinned to old meaning | Retain the old result; it cannot be adopted into the new meaning. |
| Completed attempt, user has not adopted | Completed exact report, no adoption receipt | Present for human review; completion never acts as acceptance. |

Completion requires canonical independently passed evidence. An ambiguous attempt cannot be marked failed without
canonical evidence simply to free the dispatch fence. Completed and failed outcomes are immutable; a contradictory
later report conflicts. The tests in `tests/trader_research/governance/test_component_decisions.py` prove the authority
rules, and `test_postgres_component_decisions.py` proves concurrent retries, CAS conflicts, direct ledger-mutation
rejection, lost acknowledgements and fresh-process recovery against the guarded disposable database.

### Shared application transactions and Library snapshots

`PostgresResearchArtifactStore.from_connection` borrows a mapping-row connection supplied by trusted application
composition. It opens no connection, changes no autocommit setting and installs no schema. Canonical immutable writes
still use their normal validation, row guard and projection registry, but their nested transactions remain inside
the caller's transaction. The application can therefore commit a new meaning and its human decision together before
returning an acknowledgement. Failure rolls both back; closing the artifact adapter leaves the pool connection open.

<!-- verified: source-excerpt ../infrastructure/postgres/artifact_store.py -->
```python
        instance = cls.__new__(cls)
        instance._connection = connection
        instance._owns_connection = False
        instance._projection_registry = projection_registry or default_projection_registry()
        return instance
```

Connection ownership remains explicit: normal constructor instances own their connection, while the borrowed form
leaves checkout, commit, rollback, deadlines and close to its caller. The guarded test
`tests/trader_research/methodology/test_postgres_components.py::test_borrowed_artifact_store_preserves_outer_transaction_and_connection`
checks visibility before commit, outer rollback and subsequent reuse after adapter close.

The artifact table also records insertion `recorded_txid`, guarded against later mutation for immutable rows. Console
Library cursors retain a PostgreSQL visibility snapshot and select only insertion transactions visible at page one.
This excludes both future inserts and previously active writers that commit later. Immutable receipt facts obey the
same rule. SQL membership is storage metadata, not a component identity or extra user-facing evidence object. Mutable
attempt status cannot be reconstructed from insertion IDs and is never used as historical Library page state.
