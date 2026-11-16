# Multi-Agent Architecture

## What constitutes an agent

An agent here is not a deterministic workflow wearing an agent name. Each admitted identity has a versioned model
program, exact model profile, bounded public context, strict output schemas, a dynamically narrowed MCP catalogue,
authority rules, budgets, durable state, evidence-return contract, and termination conditions. The model chooses among
permitted actions; code constrains and records those choices.

The system deliberately does not persist or depend on hidden chain-of-thought. Its durable reasoning surface is the
public agenda, tool purposes, evidence summaries and references, issues, specialist returns, coordinator decisions, and
resource usage.

The primary graph implementation is `coordination/coordinator.py`; Data and Strategy own
`specialists/data_research.py` and `specialists/strategy_engineering.py`, respectively.

## Responsibility map

| Source area | Responsibility | May depend on |
| --- | --- | --- |
| `contracts/` | Stable public state, decision, evidence, and normalized input shapes. | Research foundation/governance value objects. |
| `model_runtime/` | Provider calls, admitted profiles/programs, strict schema parsing, and bounded repair. | Agent contracts, MCP policy budgets, and observability ports. |
| `mcp/` | Tool discovery, role/phase authorization, trusted argument binding, execution, and envelope normalization. | Agent contracts, public MCP catalogue/protocol contracts, and governance values. |
| `coordination/` | Agenda interpretation, scheduling, specialist dispatch, evidence review, and accepted transitions. | The other Agent responsibility packages through their explicit contracts. |
| `specialists/` | Isolated Data Research and Strategy Engineering model/tool loops. | Contracts, model runtime, MCP runtime, checkpointing, and observability. |
| `checkpointing/` | Bounded operational state and PostgreSQL checkpoint composition. | Agent contracts and LangGraph checkpoint interfaces. |
| `observability/` | Semantic event schema, safe projections, ordered emission, retained public trajectory verification, console rendering, and trace sinks. | Agent contracts, stable research hashing and the dependency-free shared logger. |
| `application/` | Environment composition, lifecycle API, subprocess ownership, and CLI. | Every lower Agent responsibility package. |

This direction keeps composition at the outside and contracts at the inside. There are no flat compatibility modules,
and no source directory is named after a delivery checkpoint.

## Package composition

`runtime_from_environment` is the production composition root. It resolves and verifies:

- the immutable `ResearchSession` created through the MCP governance surface
- the admitted `ModelProfileRegistry` and `AgentProgramRegistry`
- the exact code-owned `ToolCatalogue`, checked against live MCP discovery
- a provider-neutral `LlmClient` and `StructuredModelRunner`
- one `RoleScopedMcpRuntime` per agent identity
- the Data and Strategy specialist graphs
- the Research Coordinator graph
- a dedicated Postgres LangGraph checkpointer with per-session process ownership
- an optional redacted MLflow trace sink
- one process-scoped semantic event emitter and configurable `stderr` console sink

These objects are injected into `AgenticResearchRuntime`, which exposes only start, resume, inspect, and cancel lifecycle
operations.

The composition root resolves one explicitly selected model profile before creating its programme registry with
`first_slice_programs(model_profile_id=...)`. Supervisor and specialist bindings therefore agree with the immutable
session; entry validation rejects mixed bindings before graph work. The Console host uses that same factory from its
required host policy and checks any injected registry. Closed local GPU/residency settings travel from the selected
profile through the structured request, not through a test transport override. Existing defaults remain unchanged,
and registering an evaluation candidate is separate from qualifying or promoting it.

External-work accounting belongs to `checkpointing.budget` and the existing graph writer. Reserve and execute are
separate durable transitions. Models, MCP and specialist dispatch operate inside the reserved allowance; completed
work settles it, while a lost completion remains conservatively charged. Parallel durations are summed and human
waiting is excluded. A fresh graph checks the remaining original grant before another effect. The
[budget contract](contracts.md#execution-budget-and-recovery) defines the exact retained fields and failure behavior.

Hosted inference follows the same composition. The `openai` adapter receives a credential from the trusted host and
closed reasoning settings from the profile, then returns only public JSON and provider identity/usage. It neither
owns MCP execution nor persists provider conversations. The Console host accepts explicit local or hosted profiles;
changing provider does not alter human approval, specialist ownership or recovery rules. See
[model runtime](model_runtime.md#direct-openai) for the request and failure boundary.

## Dependency direction

```text
operator / CLI
    -> AgenticResearchRuntime
       -> ResearchCoordinator LangGraph
          -> DataResearchAgent LangGraph
          -> StrategyEngineeringAgent LangGraph
       -> StructuredModelRunner -> LLM provider
       -> RoleScopedMcpRuntime -> stdio MCP client -> trader_mcp
       -> LangGraph Postgres checkpointer
       -> redacted trace sink
       -> redacted semantic event sink -> operator stderr or qualification retention

trader_mcp -> trader_research -> trader / trader_standard / provider adapters
```

There is no import path from an agent into `trader`, `trader_standard`, research service internals, event stores, coding
containers, or provider adapters. `trader_agents` imports only the public governance/session values it needs for the
entry contract. All capability calls cross MCP.

## Coordinator graph

The Research Coordinator is the only user-facing model. It delegates bounded tasks to specialists and reviews every
selected return before another shared-state transition.

The coordinator graph uses `AgentCheckpointState` and the following nodes:

```text
START
  -> ensure_session
  -> interpret_brief
       -> await_operator -> interpret_brief
       -> dispatch_ready_specialists
  -> review_evidence
  -> commit_decision
       -> dispatch_ready_specialists / await_operator / END
```

`ensure_session` verifies immutable session identity and obtains the canonical session. `interpret_brief` asks the
coordinator model for a strict purpose-scoped `StrategyResearchAgenda`, then deterministic policy validates scope, dependency graph, role
ownership, joins, and available budgets. `dispatch_ready_specialists` computes the ready set and may run independent
tasks concurrently. `review_evidence` receives all joined specialist returns, re-reads their exact canonical references,
and asks the coordinator model for a `CoordinatorDecision`. `commit_decision` checkpoints the validated decision before
recording its append-only canonical receipt, then applies only that accepted transition.

The provider projection retains the fields of canonical `CoordinatorAgenda`, but permits only the roles actually
implemented by the strategy graph. `contracts/responsibilities.py` supplies legal role/work pairs for both this
projection and admission, together with the public `allowed_responsibilities` context. Component turns use the same
definition to expose only Methods and Engineering. Persisted generic tasks can represent either purpose; execution
still validates the bound purpose. The isolated strategy interpreter rejects a component session before model access.

One Supervisor programme contains shared identity/trust rules and named operation instructions. Strategy agenda,
strategy review, component turn and snapshot explanation each resolve their own instruction through
`AgentProgram.instruction_for`; all texts enter the programme digest. A missing operation fails instead of choosing a
default. This keeps Methods clarification instructions out of strategy interpretation without adding a second agent.
The guards reject unavailable capabilities, not semantic opinions; identifying a human choice remains model work.

The runtime enforces process ownership before every mutating lifecycle operation. A non-expiring advisory lock
and all checkpoint writes share one dedicated PostgreSQL backend for that invocation; its loss fences later writes
and MCP dispatch, without reconnecting the obsolete writer. Independent sessions retain separate connections. See
[checkpointing and recovery](checkpointing_and_recovery.md#cross-process-writer-ownership) for busy/lost outcomes
and the boundary for already dispatched remote effects.

The Coordinator remains the single writer of shared graph state: agenda, branch, and terminal state. Specialists write only their isolated
thread state and domain-owned artifacts through MCP.

Supervisor review rereads `dataset_manifest` and `data_quality_report` with bounded payloads (64,000 bytes each).
Exact identity, owner and the recomputed payload digest must match before content reaches the model. Missing,
oversized or mismatched content fails closed. These transient inputs do not become checkpoint fields; recovery
rereads canonical evidence when review resumes. Other artifact types retain metadata-only reads, keeping
source-bearing artifacts out of this Data review path. Verified content and verified identity are distinct; neither
grants authority or replaces specialist judgment.

The same public session, typed observation scope and authority facts accompany planning and review. Review must
compare the evidence with the original input/initial-warmup rules, not infer them from a specialist summary. Raw Data
artifacts measure observations; the session defines downstream use. Initial history can be consumed inside the
approved window when the declared use waits for it. A requirement for earlier history remains unmet and needs
separately approved scope; review cannot invent such approval or silently change the declared use.

## Specialist graphs

Each current specialist is a compact loop over `SpecialistCheckpointState`:

```text
START -> model_tool_step -> model_tool_step ... -> END
```

At each step, the model emits either a typed tool proposal or a typed conclusion. Deterministic code validates the
proposal against role, delegation, phase, exact scope, side effect, approval, budget, tool schema, operation identity,
and lifecycle prerequisites. The normalized observation becomes the next bounded public context. Conclusions are
accepted only when required evidence and terminal invariants are satisfied.

Data snapshot attribution belongs to this runtime boundary. Tool discovery removes requester/actor fields from
the model-facing schema; execution rejects model-supplied attribution and binds the current session/Data role.
Policy validates the bound call before MCP receives it. This preserves exact ownership without granting retention,
loading or scope authority, and the original generic MCP transport contract remains explicit for non-agent callers.

The Data loop discovers/inspects a multi-asset scope, optionally performs admitted backfill, revalidates, and returns
dataset/quality/loading evidence. The Strategy loop searches and compares existing implementations before reuse,
adaptation, or isolated authoring; it packages, validates, and registers exact candidate versions and always destroys
the workspace.

## Parallelism and joins

The scheduler computes tasks whose declared dependencies are satisfied. Disjoint read or mutation scopes can execute
concurrently after a single coordinator transition. Mutation keys serialize work that could affect the same resource.
A hard join waits for all required specialist results before evidence review. A soft join may return control when a
useful completed result exists while retaining unfinished delegation identity for recovery; it never forgets an
in-flight mutation.

Completion and dependency eligibility are separate. Every admitted terminal return is retained, but only a task's
current ready return unlocks its dependants. If a partial, blocked, conditional, or failed return leaves no runnable
task, the coordinator reviews the retained outcomes and must revise, ask for authority, or stop; it cannot conclude
from a ready sibling or an older ready attempt.

The single-writer join admits a return only for its recorded session, task-owned branch, role, delegation, and attempt.
The operational checkpoint retains each accepted return and its content digest; recovery recomputes the digest and
reconstructs the same ownership links. Evidence merging and coordinator review preserve the full canonical reference,
including the required whole-payload SHA-256, so one URI cannot silently stand for two artifact revisions. The MCP
boundary derives identity from the canonical URI and owner from the authoritative Research registry, then preserves
the same content pin across specialist and Coordinator reads. Source-code hashes remain separate implementation facts.

Coordinator decisions, approval interrupts, canonical decision receipt mutation, and evidence-dependent stages remain
serialized. Concurrency is an execution optimization, not permission to weaken artifact ownership or review every
selected return.

## Trust transitions

1. Operator input becomes an immutable canonical session with explicit scope, approvals, and budgets.
2. Model JSON is untrusted until strict Pydantic validation and deterministic semantic policy pass.
3. Tool arguments are rebound with trusted scope/operation identities where required.
4. Live MCP discovery is compared with the code-owned catalogue before exposure or execution.
5. MCP envelopes are normalized into bounded `ToolObservation`; raw output and credentials are excluded.
6. Specialist references are re-read from the canonical store by the coordinator.
7. A coordinator decision is checkpointed and recorded canonically before its transition is considered accepted.

## Observability contract

`AgentObservabilityEvent` is the versioned, sink-neutral description of public runtime activity. Event names are a
closed semantic vocabulary, and each name fixes its minimum visibility and authority classification. An adapter cannot
turn a DEBUG event into INFO or label diagnostic activity as a canonical product record. The authority value describes
the state projected by the event—diagnostic activity, recoverable checkpoint state, or an already accepted canonical
record. The event itself is never product truth.

The UJ-09 evidence-review qualifier consumes an injected reader of canonical
research records. It compares the record's public identity and revision with
the retained graph before projecting limitations and assessment status. The
agent runtime does not open research storage directly; a product-facing
composition must provide an authorized reader through the documented boundary.

Every event carries session, branch, role, agent-program, model-profile, tool-catalogue, and process identities. Delegation
and attempt identities occur as a pair; model and MCP stages require a call identity; checkpoint, phase, and committed
decision events require the accepted transition sequence. Event sequence is strictly increasing within one process.
Fresh processes may start their own sequence, so cross-process lineage uses stable correlation identities and canonical
transition sequence instead of inventing a global log order.

The vocabulary deliberately separates these trust stages:

1. a provider response was received;
2. its declared output schema was accepted or rejected;
3. the typed action passed or failed domain admission;
4. a tool proposal passed or failed deterministic policy authorization;
5. the authorized tool execution started and completed or failed;
6. a terminal coordinator outcome was accepted.

This distinction prevents a model response, a schema-valid action, and an authorized side effect from appearing to be
the same fact in logs or traces.

Event fields do not come from generic object dumps. Named projectors expose bounded public summaries for agendas,
specialist turns and returns, MCP proposals and observations, policy outcomes, budgets, checkpoints, coordinator
decisions, and terminal results. Arbitrary tool arguments and observations contribute only allowlisted scalar facts,
identities, counts, and deterministic digests. Recursive validation rejects non-JSON values, oversized values, and
unsafe fields including raw prompts or completions, hidden reasoning, credentials, source text, retrieved chunks, and
raw MCP payloads. Sinks revalidate and detach events at their boundary, and the legacy trace API now uses the same
recursive field validator.

The production composition shares one emitter across the runtime, Coordinator, specialists, structured-model runners,
and role-scoped MCP runtimes. This gives every event a monotonically increasing process-local sequence. The console
sink projects typed events into the common `trader_logging` envelope on `stderr`. INFO retains warnings/errors;
explicit higher thresholds use standard severity filtering. Scalar facts, identity and sequence remain visible;
prose and nested detail remain in the existing typed recording/trajectory and trace sinks. No-op and recording sinks remain available for isolated embedding and contract tests. Legacy
MLflow spans continue alongside the semantic stream until approved durable product event persistence is implemented.
`RetainedTrajectorySink(storage_path=...)` provides atomic local JSON retention for qualification fixtures and does not
change that product persistence boundary.

## Console session boundary

The Console's agent workspace consumes the existing `research_agent_sessions` and
`research_agent_decision_receipts` producer projections through its own typed, redacted read model. It does not read
LangGraph checkpoint blobs, provider messages, trace payloads, or agent internals. The projection exposes only session
identity, the bounded objective and scope summary, budget counters, specialist progress, public transitions, terminal
decisions, and exact canonical evidence references. Runtime checkpoints and semantic events remain operational
observability; canonical research receipts remain the evidence authority.

Human lifecycle actions cross the boundary as durable `inspect`, `interrupt`, `resume`, or `cancel` command intents in
Console-owned storage. The Console verifies the human principal and immutable session owner before recording an intent,
and the runtime remains responsible for validating pending interrupts, ownership, lifecycle state, and checkpoint
recovery before applying it. No agent or MCP principal can use the Console route as an authority escalation, and no
compatibility reader or legacy command path is retained.

The three child MCP processes also log their own bounded lifecycle events to inherited `stderr`. Each line carries the
specialist role and a distinct MCP process identity, while MCP protocol JSON-RPC remains isolated on child `stdout`.

## Failure and termination

Provider errors, schema exhaustion, unauthorized calls, scope drift, missing evidence, ambiguous mutation state, budget
exhaustion, repeated low-information transitions, checkpoint identity mismatch, and contaminated evaluation stop or
interrupt the system explicitly. A model cannot convert these failures into success by explanation.

Terminal outcomes include a grounded conclusion, explicit blocked/failed/cancelled result, or a bounded operator
interrupt. A fresh process can resume from public checkpoint state without replaying an accepted mutation.

PostgreSQL checkpoints contain bounded operational state only. Canonical research artifacts and append-only decision
receipts remain in the separate research store.

Research governance can explicitly link an approved experiment to a canonical session before execution. The public
proposal tool receives the exact session ref and its payload/session digests; session ID supplies workflow requester
identity and its operator owns material approvals. Research producers propagate and revalidate that link through job,
run and outcome. This does not alter agent session state, model/tool authority or checkpoint ownership, and it does not
create a product graph. See [Research experiment lineage](../../trader_research/docs/experiments.md#session-associated-experiment-execution).

## Component source handoff

Component authoring extends the existing Strategy Engineering loop and the existing Coding Workspace/managed worker
path. It adds no parallel executor and never translates a pure signal or allocator into an order-producing strategy.
The trusted invocation carries canonical `ComponentPins`; MCP owns the accepted brief projection, source-package
custody and current human authority checks. Agent code calls those tools rather than importing Methodology services.

Engineering checks model proposals against one component capability set both when exposing tools and before dispatch.
Meaning writes, human decisions and strategy/risk admission are absent from this capability. The model chooses source
and repairs, while runtime code binds source submission to the exact name, kind, pins, predecessor, working revision
and stable operation key. The pending inert-package command is checkpointed before any source-check dispatch.

The next graph step first asks MCP for that operation. Only an explicit scoped `authoring_attempt_not_found` permits
its first dispatch; a retained terminal result is reused, while reserved or ambiguous effects stop for reconciliation.
The runtime rereads the actual implementation and verifies package source hash and meaning pins before accepting a
terminal reservation. Observed exact implementation/report pins flow through the ordinary specialist-return and
Coordinator evidence review boundaries. Manual working-state changes invalidate the final ready handoff.

## Original-rule semantic loop

The Methods graph separates model selection from MCP dispatch. Its `choose` node validates one `MethodsTurn`, applies
the exact request's provenance/resource policy, reserves bounded call usage and checkpoints the public pending
semantic command. Only the following `dispatch` node may call the actual role-scoped MCP runtime. Methodology owns
normalization, immutable retention, formal validation and reference calculations; no Agent code imports those services.

`MethodsToolPolicy` narrows the shared role, phase, effect, approval and budget policy. Only delegated ingredient refs,
predecessors and actually observed semantic refs are readable. The trusted request guard belongs to application
composition and must resolve current owner/scope/revision, cancellation/writer authority, pinned validator, and any
explicit claim of accepted ingredients. A forged model boolean cannot pass that boundary. The MCP server independently
binds the actual actor/role/delegation and applies the same six-tool capability ceiling.

Model context contains the bounded request, exact refs, six actual transport schemas, usage and the newest observations
that fit its byte budget. It excludes the enclosing strategy specification, full conversation and outcome artifacts.
The canonical schema describes supported operation/parameter shapes and closed field-origin objects. A transient
`definition_origin_policy` projects only the request's known operator field/value/event bindings and exact proposal
reference. It explains provenance mechanics without parsing natural language into trusted rules or changing a model
choice. Free-text formalization remains a proposal, and the existing exact-origin guard still checks every write.
Full definition/case detail stays transient or in canonical services. Persisted observations retain identities and
small formal summaries. A fresh process rereads missing details through MCP rather than recovering hidden provider
messages. The generic checkpoint, writer and structured invocation infrastructure remain shared with other specialists.
The observation envelope names its data field `summary`, but `summary.definition` contains the complete canonical
meaning. Only `definition_summary` is the reduced checkpoint projection. Methods-v3 distinguishes those fields
explicitly: inspect complete content, reread an absent payload, then validate complete meaning under existing
permission. Equivalent reads remain subject to the unchanged loop guard.

Question attribution is runtime-owned. Methods-v4 returns question content; the `choose` node first checks the
outer turn's request/delegation/revision and then binds those verified values into the public `MethodsQuestion`.
The model cannot supply a second, conflicting copy of that attribution inside its question. The resulting question
still carries the same exact public metadata for persistence, publication and later human answers.

Methods requires the explicit component-authoring session purpose. The graph is composable with a real provider;
scripted-client tests prove contracts only. The existing local profile has not passed the required behavior gates,
and ordinary stdio composition cannot supply trusted conversation authority by itself. Coordinator/host composition
must provide that authority before a real conversation can dispatch Methods work.

## Idea-first session authority

A public conversation and a bounded research session remain separate. A session explicitly declares
`component_authoring` or `strategy_research`; the canonical Governance contract owns their input invariants and includes
purpose in immutable identity. Component sessions carry no strategy specification/reference, so Methods can investigate
an original idea without fabricating an implementation or Data prerequisite. The Coordinator's public authority
projection includes purpose. Component Engineering requires that purpose together with its exact accepted-meaning
request; strategy extraction requires the strategy purpose. The conversational Coordinator route composes these
capabilities while preserving the same authority, budget and checkpoint boundaries.


## Conversation execution host

`ConversationAuthoringWorker` consumes the existing durable conversation ledger. It reserves one bounded attempt,
acquires the existing Postgres session writer, captures or recovers the exact public invocation, and opens an actual
initialized SDK MCP connection. `ResearchCoordinator.build_graph` selects its explicit component-authoring purpose
branch; there is no second Coordinator identity or semantic phrase router. Strategy research retains its separate
supported input contract and Data/Engineering path.

The model selects actual Methods or Engineering work. Each specialist receives a new transport connection whose owner,
scope, Governance role, actor, delegation and side-effect ceiling come from trusted host composition. The server and
Agent tool policy independently enforce those ceilings. The host checks current conversation ownership, cancellation,
selection and human receipts before effects and publication. A working revision may advance only through attributable
reservations from this attempt; human changes or foreign execution invalidate the handoff.

Canonical evidence passes two checks: scoped host resolution of complete pins, then the existing Coordinator MCP
reread of type/owner/hash. A required negative or partial return cannot be summarized as a completed handoff. Public
replies retain the real specialist role, question identity and reviewable component refs. The Coordinator appends its
own synthesis and resolves the old attempt before a queued answer can start. Nothing in this path accepts meaning,
grants source authority or adopts a candidate on the user's behalf.

Once Engineering has read a component's exact brief, its model-facing catalogue schema requires
`implementation_kinds` to contain only that canonical kind. This is a projection of the existing policy guard,
not a change to the general MCP catalogue or an automatic rewrite of a model call. Query text, capabilities and
unadmitted-result selection can change within that kind. The general strategy-research catalogue is unaffected.

For component workspace creation, Trader binds `attempt_id` and `build_contract_id` from the verified delegation and
component request before policy and transport validation. Those fields are absent from the model-facing command;
supplying even copied values fails before dispatch. The general strategy command and direct MCP transport retain
their own explicit contracts. Engineering's instructions identify the pure factory/evaluate/allocate interfaces and
the permitted maintained-API reference, so it need not search repository internals to discover custody identities.
These interface facts neither supply candidate source nor choose an implementation. Existing runtime guards still
recheck current human authority before effects; verified lifecycle facts need no repeated receipt reconstruction.

Engineering-v10 also explains that `available_tools` describes the current phase. The submission tool is withheld
during construction; a passed isolated check and successful inert packaging move the graph to admission, where
`research_submit_python_revision` becomes available. Absence before that transition is not a deployment failure.
Visibility and authorization remain phase-bound; instructions do not grant early submission.

Each authoring decision receives all eight observations in its existing bounded checkpoint window, after the same
safe projection used for persistence. Meaning acceptance, work authorization, the independent brief and current work
are four separate reads; truncating context to three prevented the Supervisor from comparing them together and
caused repeated verification. This window contains actual tool results, not model reasoning. Current-authority
guards still run before effects, and the repetition limit still stops a model that rereads without progress.

Before a new specialist delegation, the Coordinator reserves enough tokens and calls for one full review, including
its permitted structural repair at the selected profile's context ceiling. The specialist receives the remaining
explicit session allowance, with the existing 24-call and 24-tool bounds. There is no additional 60,000-token cap.
For example, a 300,000-token session that has used 42,000 tokens reserves 65,536 tokens for two 32,768-token review
calls and can delegate 192,464 tokens. This arithmetic grants no new parent authority. An insufficient remainder
fails before dispatch, and reopening an active delegation uses its original persisted reservation. The conservation
and exhaustion contracts are checked in `tests/trader_agents/coordination/test_authoring_budget.py`.

An explanation follows a distinct read-only operation on the same Coordinator programme. It takes the saved snapshot
and its own existing Postgres writer, so it neither waits for nor becomes another writer to the research session.
Its checkpoint retains only public basis, reserved usage and deliberate answer. Competing workers cannot generate a
second answer; recovery reuses a retained answer or conservatively charges an uncertain prior provider invocation.
