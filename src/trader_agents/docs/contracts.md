# Agent Contracts And State

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

When a researcher reopens a session, the public turn, the saved execution state and the evidence it cites answer
different questions. A turn records the decision that was presented. A checkpoint records which operation the
runtime can continue. A canonical artifact or decision receipt identifies what its owner actually recorded. Start
from the immutable session to establish which of those records can belong to this run.

All model-produced control values subclass a frozen strict Pydantic base with unknown fields forbidden. Primary values
include `CoordinatorAgenda`, role-specific final contracts, `SpecialistReturn` and `CoordinatorDecision`.
Trader normalizes native tool calls to `ToolRequest` at the policy boundary. The application also defines
operator interrupts/responses/cancellations, canonical evidence references, and terminal results.

## Explicit session purpose

The canonical Governance `ResearchSession` uses schema `2` and requires `purpose` with no default or inference.
`component_authoring` permits idea-first Methods work and later exact component Engineering without a placeholder
strategy or market-data prerequisite; it rejects either strategy implementation input, including empty placeholders.
`strategy_research` keeps its exact-one implementation-input rule. Purpose participates in the session digest and
therefore all checkpoint, delegation and return identity checks. Strategy build-contract extraction and the Engineering
entry guard reject cross-purpose use. Old purpose-free session payloads require a new session; there is no compatibility
reader or silent checkpoint migration.

The canonical declaration has no default that could reinterpret an old payload:

<!-- verified: source-excerpt ../../trader_research/governance/agentic/domain.py -->
```python
    session_id: str
    purpose: Literal["component_authoring", "strategy_research"]
    objective: str
```

The parser validates that purpose before accepting an implementation shape. Both the durable artifact and its recovered
operational checkpoint consequently bind the same declared research capability.

## Public context

Models see bounded JSON projections: approved session facts, their role instruction, current phase, remaining budgets,
selected tool descriptions/schemas, normalized observations, and required evidence. They do not see credentials, raw
database rows, another specialist's private history, arbitrary repository contents, or hidden runtime objects.

`StrategyResearchAgenda` is the strategy provider projection of canonical `CoordinatorAgenda`: identical fields,
Data/Engineering tasks only. `AuthoringDelegationChoice` instead carries a component task projection admitting
Methods/Engineering. The outer object takes only `task`. Its `role` selects a closed branch. Only the Methods branch declares `question`, `component_kind`, `source_fields`, `evidence_notes` and `unresolved_fields`. For a new proposal with available book locations, the Methods branch requires `book_indexes`. Select starting locations for the books used, or an empty list for an independent idea. On a successor, omitting the list preserves the exact bookmarks on the selected predecessor. Explicit indexes replace the selection and an explicit empty list removes the reading. A predecessor without a bookmark stays unsourced when the list is omitted. Trader supplies the corresponding `book_links` to Methods. After an exact assertion read the Supervisor selects field names, for example `parameters`. Trader binds the observed value and source reference. When two passages disagree it records both alternatives and keeps the field unresolved. Saved human answers travel separately in the Methods request with their original event identities. Trader supplies the hard join and empty scope list for both branches. Legal role/work-kind alternatives, runtime checks and public `allowed_responsibilities` all
derive from `contracts/responsibilities.py`. Each schema alternative preserves the complete task fields and rejects
unknown fields; unsupported role/work pairs cannot be advertised as executable options. No purpose discriminator is
added to persisted tasks: their authority comes from the actual immutable session and operation. Strategy admission
also checks canonical tasks independently of provider validation, and rejects an incompatible purpose before inference.

Model selection is equally explicit. A session's `model_profile_id` must match every role in the selected programme
registry. `first_slice_programs(model_profile_id=...)` is the shared composition boundary; mismatches fail at session
entry rather than changing a specialist implicitly. A profile's closed Ollama settings participate in its full
content digest, including explicit GPU layers and residency or their unspecified state. A selectable evaluation
identity is not evidence that its behavior is qualified.

## Validation layers

1. JSON response parsing occurs at the provider boundary.
2. Pydantic validates shape, types, sizes, enums, and cross-field invariants.
3. Role policy validates authority, scope, phase, side effect, dependencies, budgets, and lifecycle state.
4. MCP schema validation checks the real transport description.
5. Canonical evidence validation re-reads identity, owner, status, hash, and scope.

An unavailable tool selection or malformed argument shape may use the same single correction allowance. An unavailable choice dispatches nothing. Trader presents the current menu and charges the next choice to the invocation. Semantic policy failures
do not trigger a model rewrite or hidden corrective loop; they become explicit public failures or coordinator-visible
issues.

Component Engineering's model command for `coding_create_workspace` excludes `attempt_id` and `build_contract_id`.
Trader binds them to the trusted delegation and canonical definition before the unchanged MCP policy/transport
checks. Any model-supplied value, including a matching copied identity, is rejected as `runtime_owned_workspace_custody`.
This purpose-specific model projection does not change direct MCP callers or the separate strategy-research command.

### Apply validation to a data window

`DataScopeItem.start` and `end` are inclusive approved observation boundaries, not a promise of usable outputs at
the first timestamp. `warmup_bars` is required history before downstream use; it does not authorize extending the
window. For hourly observations beginning on 1 January with 24 warmup bars, Data inspects from 1 January, while the
downstream component waits for its required history. A request that instead requires a usable output at the first
timestamp may need an earlier approved observation window. Data must return that unmet requirement through the
Coordinator, not silently subtract a day or claim the earlier coverage exists. The existing exact-scope policy
remains authoritative; equivalent timezone-aware representations of the same instant are accepted.

## Stored state

### Execution budget and recovery

`SpecialistDelegation.reserved_tokens` is a positive allocation from the admitted parent session, not an independent
60,000-token ceiling. Component authoring reserves one complete Coordinator review at the selected profile's context
limit, including permitted structural repairs, before allocating the remaining tokens. The ordinary strategy scheduler
retains its own existing per-task allocation policy. Neither the schema nor a recovered reservation grants authority
beyond the parent session: saved reservations remain exact, and execution/settlement enforce their actual ceilings.

`BudgetUsage` is the accumulated charge against one immutable attempt, not necessarily a provider billing statement.
Known calls retain measured input/output tokens and elapsed external-work milliseconds. A call whose completion is
unknown retains its pre-dispatch allowance; its reserved token exposure is represented in `input_tokens`. Public
provider receipts remain the source for measured usage. Do not report a retained uncertainty allowance as observed
model consumption or refund it because a replacement process sees no acknowledgement.

`ExecutionReservation` binds one operation ID to `base_usage` and its complete allowance. Checkpoint budget schema 1
requires explicit reservation, retry and failure fields. A pending reservation must equal the already charged
`base_usage + allowance`; malformed or old state is rejected. The reserve transition is durably saved before the
execute transition. Only the invocation that issued the reservation may settle its measured result. A fresh graph
retires an uncertain reservation without releasing its charge, then checks remaining authority before reserving again.

Time means accumulated model and MCP execution, including identity lookup and tool discovery. Idle time and human
waiting do not consume it. One invocation's identity lookup, generation and structural repair share a deadline.
Delegations partition remaining model/tool calls, tokens, exact milliseconds, mutations and revisions; parallel work
is summed. The whole-second `AgentBudget` representation may round up, but the exact delegation milliseconds still
bound execution. A joined terminal return replaces its own parent reservation once with measured or conservatively
retained usage. Restart and handoff never create a new attempt allowance.

An exhausted recovery raises `execution_budget_exhausted` before another effect. Completing the original attempt
requires allowance granted before execution; a new human-authorized attempt is a separate identity, not a budget edit
to an existing checkpoint. Permission to reserve again also does not imply permission to replay an uncertain effect:
source execution and canonical writes retain their independent reconciliation contracts. See
[recovery](checkpointing_and_recovery.md#accumulated-execution-allowance) for the walkthrough and checks.

### Evidence and lineage

Checkpoints store validated public values, stable identities, accepted observations, branch/delegation lineage,
lifecycle summaries, pending interrupts, terminal results, and cumulative usage. They exclude raw prompts, raw model
responses, hidden reasoning, credentials, and complete unbounded tool payloads.

At a specialist join, the coordinator checks the retained run/session, task-owned branch, role, delegation, and
attempt before accepting a return. The accepted return digest is keyed by delegation: identical redelivery is
idempotent, while changed content is a conflict. Checkpoint validation reconstructs those links and recomputes each
digest after recovery. An artifact URI alone does not establish an exact revision: the full canonical reference,
including its required full `payload_sha256`, must agree across the specialist observation, return, coordinator reread,
decision citation, and retained checkpoint. Two references with one URI and different revision identities are rejected.
The MCP boundary derives artifact identity from the canonical URI and domain ownership from the Research registry.
Descriptive metadata cannot override either. Every `ResearchArtifactRecord.reference()` computes its full content
hash; minimal component pins and richer record references therefore normalize to the same exact agent reference.
Source-code and input hashes remain in their owning payloads and cannot substitute for this pin. The former optional
source-only agent-reference contract is removed: old retained checkpoints require a fresh canonical read and a new
execution under the current contract, not a fallback reader or silent hash translation.
Dispatch admission also checks the current task attempt, model profile, and tool catalogue. Retained returns preserve
negative and partial outcomes as terminal evidence, while the scheduler derives downstream eligibility only from each
task's latest ready return. A lost branch response can be reconstructed from its validated specialist terminal checkpoint
and admitted once into the coordinator's public join state; an older attempt or changed revision cannot replace it.

## Public observability events

`AgentObservabilityEvent` is the single public event contract for the console, tests, and later MLflow or approved
durable milestone adapters. Its schema version, semantic name, fixed level, state-authority classification, aware UTC timestamp,
process-local sequence, correlation identities, bounded fields, and optional classified public error are validated
together. Rejection and failure events require an `AgentEventError` with a stable code, category, public message, and
retryability flag. That message is purpose-written public text; instrumentation must not copy an arbitrary exception
string into it.

INFO is the coherent operator narrative. DEBUG adds diagnostic detail but does not expose a larger security boundary.
WARNING and ERROR identify explicit rejection or failure. Schema-specific projectors choose what is visible at each
detail level before the event reaches a sink; renderer or sink selection is not allowed to weaken redaction.

Event authority has three values:

- `diagnostic` describes execution activity only;
- `recovery_state` describes a validated checkpoint transition;
- `canonical_record` describes an already accepted product record, such as a committed coordinator decision.

The observability event itself remains diagnostic regardless of this label. Canonical artifact and decision stores
remain authoritative.

## Retained public trajectories

`RetainedTrajectorySink` is the qualification retention boundary over the event and checkpoint projections. It accepts
validated `AgentObservabilityEvent` values, rejects duplicate process-local stream positions, and stores only the
detached `agent_public_state` checkpoint projection with its digest, process identity, and transition sequence. A
`RetainedTrajectory` can be queried by session and branch without treating diagnostic events as canonical research
records. `verify_retained_trajectory` checks the pinned program/model/catalogue identities, concurrent branch
attribution, redaction, fresh-process recovery markers, checkpoint coverage, and terminal decision receipt lineage.
Supplying `storage_path` writes the same bounded JSON document through an atomic replacement; a new process can
construct a sink with that path and recover the retained trajectory. Sink outages and replayed events fail closed. This
local file retention is a repeatable qualification fixture, not approved durable product event persistence, and does
not replace canonical research artifacts or decision receipts.

## Session evidence graph

`SessionEvidenceGraph` is the small UJ-09 review projection over retained public
session evidence and canonical artifact identities. `EvidenceNode` records the
exact artifact type, ID, immutable revision, URI, claim scope, limitations, and
one of the explicit `available`, `partial`, `negative`, `missing`,
`incompatible`, `stale`, or `redacted` states. `EvidenceEdge` joins those exact revisions without
embedding artifact payloads. `verify_session_evidence_graph` returns a stable
Console-safe result: missing or incompatible evidence is `blocked`, partial or
negative evidence is `partial`, and only complete available evidence is
`complete`. `EvidenceGraphStore` is an atomic JSON qualification fixture for
fresh-process reopen; it is not canonical research persistence.

`resolve_session_review_evidence` accepts named graph node revisions and an
injected exact type/ID reader. The reader supplies `ResolvedReviewArtifact`, a
bounded public projection from the record actually read. Resolution compares
artifact revision, URI, owner, source hash when pinned, session, branch, run,
scope, and strategy version. An absent graph node or canonical record is
`missing`; a different revision at the same ID is `stale`; context drift is
`incompatible`; a redacted or negative producer finding retains that distinct
status. Reader outages propagate rather than becoming false absences. The
`SessionReviewResolution` projection carries limitations, uncertainty, comparison exclusions,
statistical and robustness assessment status, and blockers. Its verdict reports
evidence availability only; it does not approve deployment or assert profit.

The human decision artifact can carry a typed `SessionReviewLink`: exact session
identity, session digest, retained graph digest, and named review-node revisions.
The link is part of the immutable decision digest. A session-scoped command must
pin every cited canonical payload or source hash; the decision writer re-reads
the review's session and revision before recording it. The retained-graph
qualification checks the graph digest and named revisions before command
construction and again from a fresh process after persistence. The Console
command path does not itself load the local qualification graph file; product
graph storage and its human review presentation remain later UJ-09 work.

## Continuing public authoring turns

`AuthoringInvocation` contains facts assembled from the actual public turn, retained question, exact component context
and current human receipts. It is persisted in the existing Coordinator checkpoint before any effect. A later worker
recovers those original facts instead of replacing them with today's selection or working revision. Plain user text
remains text; it is not parsed into invented operator-specified mathematical fields.

The Supervisor selects a native `task` command with the structured `AuthoringDelegationChoice` arguments and a single specialist selection in `task.role` or a bounded MCP evidence read. Its native graph
returns a typed `AuthoringDecision` after the scoped join and verification. Use `ask_operator` to present a
formally validated proposal for human meaning acceptance. Use `conclude` when all required specialist work is ready.
The separate explanation graph uses
`SnapshotExplanation` for an exact retained snapshot revision and has no research tools.

<!-- verified: source-excerpt ../contracts/authoring.py -->
```python
    snapshot_revision: int = Field(strict=True, ge=0)
    text: str = Field(min_length=1, max_length=1500)
```

The outer Coordinator validates and checkpoints the admitted public decision before recording the canonical decision
receipt. `CoordinatorDecision.CONCLUDE` requires actual canonical evidence. Explanation publication reuses a saved answer
for the same snapshot after acknowledgement loss, and its own budget and writer keep it independent of research recovery.

Methods receives its exact semantic request and attributed human answers. Engineering receives the accepted
`ComponentPins`, current grant and bounded repair limit. Missing actual Data qualification produces a named prerequisite;
no data scope or successful Data return is manufactured. Every required specialist return is retained and independently
verified before it can support a decision. A corrupt pin remains a failed operational return but is never cited in a
canonical decision receipt. A valid unaccepted proposal remains a human review, not a failed mathematical check.

Observed source field choices are enumerated in the current task schema. Methods supplies semantic values and proposed field origins. Trader fills source attribution from the sealed assignment and still checks every assigned value before publication.


Delegated Methods component search uses the owner's configured approved corpus. Its model-facing search tool accepts a topic query and result limit; source identifiers come from returned hits for exact reads, not from session identifiers supplied as search filters. The MCP service remains the authority for corpus access.

Methods final replies use an object schema supported by native function calling; runtime validation requires exactly one question or conclusion. Engineering's phase tool exposes only the valid next phase, including return to construction for an authorised correction.

Methods exposes host_attributed_fields in its origin policy. The definition schema and instructions require origins only for the other material fields; Trader attaches the verified source origins itself. This avoids requiring the model to supply a source origin that its tool schema forbids.

### Exploration and researcher decisions

The public API accepts `explore` or `propose` at revision zero. `explore` can start a bounded read-only
source discussion. The Coordinator can read the conversation and delegate one kind of task, a
read-only investigation by Methods. Only Methods receives the source tools. The Coordinator's next request can include
up to six prior public exploration or disposition turns as `prior_exploration` and their existing verified
book locations. The model reads these as prior context; the current authenticated intent controls the tools.
Stored public replies use their existing `book_links`. Separate `defer` and `decline` turns retain the user's
words and cancel outstanding dispatches without starting a new attempt. A subsequent `propose` deliberately
starts or revises definition work using the ordinary Methods path.

## Methods request, native tools, and conclusion

`MethodsRequest` is an attributed, bounded semantic input. Its content-derived `request_id` covers the exact delegation,
working revision, component-attached rules, evidence notes and gaps, interface/validator pins, question answers, authority and budgets.
It carries no executable implementation or outcome ledger. `MethodsQuestionAnswer` binds the original question/field,
asked-against revision, public human answer event and successor request revision. The host resolves those facts;
validated JSON alone does not prove a human answer.

`MethodsFinal.question` accepts `MethodsQuestionContent`, containing the model's question ID, field, wording, reason
and proposed options. The provider and runtime schemas reject request ID, delegation ID and asked-against revision
inside that payload. Trader constructs `MethodsQuestion` with those values after validating the admitted request.
The native tool schema requires exactly one non-null result: `question` or `conclusion`. A question's dot-separated
`field_path` starts at a documented semantic root, such as `parameters` in `parameters.lookback_sessions`. Public
questions and human answers retain their exact conversation and delegation bindings.
`MethodsFinal.conclusion` uses status `partial` for a validated proposal awaiting human meaning acceptance.
Status `ready` requires the actual current human acceptance receipt for the exact verified definition,
formal report and independent reference cases cited in the conclusion.

The authority portion names facts that composition must verify again; it is never accepted from model arguments:

<!-- verified: source-excerpt ../contracts/methods.py -->
```python
    requested_by: str = Field(min_length=1, max_length=200)
    scope_id: str = Field(min_length=1, max_length=200)
    conversation_id: str = Field(min_length=1, max_length=200)
    working_id: str | None = Field(default=None, min_length=1, max_length=200)
    definition_work_authorized: bool
    meaning_receipt_id: str | None = Field(default=None, min_length=1, max_length=200)
```

LangChain binds the role's scope-approved MCP tools and a structured `MethodsFinal`. The model calls `research_define_component`
to propose original meaning using the actual MCP schema, then can choose independent validation and an implementation-brief
read. The final contains one question or one specialist conclusion. When the program grants a schema correction, a
structurally invalid choice can use a new budgeted model call with bounded feedback about the validation error. If that
choice still fails, or the role violates authority, the attempt stops with a bounded public failure. The host binds
each approved command to the exact request and delegation.

Questions and awaiting-acceptance proposals use `SpecialistReturn` and existing `PublicIssue`, with explicit codes and
exact references. A ready claim must cite actual observed definition/report/case evidence and current human meaning
acceptance. Missing or fabricated evidence blocks the return. Shared `CanonicalEvidenceRef.payload_sha256` pins the
whole retained payload; labels and bare IDs cannot substitute for content.

## Component Engineering invocation

`ComponentEngineeringRequest` is the discriminated component entry to the existing Engineering graph. Its
`entry_kind="component"`, session, branch, conversation and working identities bind the invocation. `pins` is the
canonical Governance `ComponentPins`; `expected_revision` and `authorization_receipt_id` identify the actual working
revision and human work grant. `max_repairs` is a strict integer from zero to two, further reduced after reading the
remaining grant. Unknown fields and boolean revisions are rejected. Name, kind, semantic parameters and expected
answers are deliberately resolved from the canonical MCP brief rather than copied into the request.

Engineering selects a native tool or a typed `SpecialistConclusion`. The host binds the verified conclusion into
`SpecialistReturn`. A `ready` component return must cite the exact observed
full-payload implementation and validation-report references. A checked but unadopted candidate is reviewable; direct
reuse additionally requires current human adoption of those exact meaning and check pins. Neither status grants
adoption. The invocation digest is retained in the specialist checkpoint; changing any request field when reopening
that checkpoint is rejected rather than silently starting a different operation.

The source makes the separation between meaning pins and bounded execution explicit:

<!-- verified: source-excerpt ../contracts/component_engineering.py -->
```python
    pins: ComponentPins
    expected_revision: int = Field(strict=True, ge=0)
    authorization_receipt_id: str = Field(min_length=1, max_length=200)
    max_repairs: int = Field(strict=True, ge=0, le=2)
```

These fields carry accepted identities and ceilings. The MCP read supplies the actual semantic definition, and the
source checker resolves its independent cases. Consequently, changing a weight or allocation cap requires a new
canonical meaning and acceptance process rather than an extra argument to the Engineering graph.

### Rejected component repair handoff

The accounted research_get_component_attempt read returns the exact attempt plus its
hash-verified, bounded implementation validation report. This applies equally after a normal
submission and a lost acknowledgement. Failed cases include actual outputs and blockers
within the report budget; omissions are explicit. Engineering retains the latest attempt
report as required context alongside accepted meaning and current authority. It does not
substitute implementation metadata for failure evidence. A source-only repair remains an
explicit model choice of change_phase, with unchanged pins, cleanup and repair allowance.
A requested implementation source read is retained only in bounded transient context across
diagnostic reads; a candidate mutation clears it, and reopening requires a fresh source read.

The owned attempt read verifies its implementation reference and includes the source hash, component kind, and accepted definition, formal report and case-set pins. Engineering checks those fields against the sealed package and grant before recording either verdict. Submission reserves three tool operations including cleanup, or four when recovery first checks for an existing operation.

When reviewing a rejected repair, follow the predecessor to its exact failed source, then check that the
successor kept the accepted meaning and independent case pins. A recorded failed attempt remains part of the
evidence even if a later revision passes. The [recovery
guide](checkpointing_and_recovery.md#component-source-submission-recovery) describes how to resolve an uncertain
submission before starting a successor.

### Specialist assignment message

The common `assignment` object is present in both Methods and Data Research model requests. It contains `assignment_id`, `request_id`, `role`, `researcher_instruction`, `specialist_question`, `required_input_refs`, and `previous_result`. The first request carries a null previous result. A continuation includes the hash of the accepted public return and its exact evidence references. The host checks session, branch, request, attempt and role on the returned `SpecialistReturn`. Methods also receives its mathematical interface, predecessor, failed check when applicable, and component authority. Data receives its approved symbol and time scope and permitted effects.
