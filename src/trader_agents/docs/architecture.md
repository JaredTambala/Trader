# Multi-Agent Architecture

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

To understand an agent session, begin with the operator’s question. If it concerns a strategy’s inputs, the Supervisor can delegate to Data. If it concerns the meaning of a new signal, it can ask Methods. In each case the model chooses work. The application has to show why this session can fund that work and what evidence came back before it can move on.

First identify the programme, session and scope. Then follow a specialist’s return through the join. The component-authoring sections show what changes when the return raises a human question or an implementation crosses a process boundary.

## What constitutes an agent

An agent here is not a deterministic workflow wearing an agent name. Each admitted identity has a versioned model
program, exact model profile, bounded public context, strict output schemas, a dynamically narrowed MCP catalogue,
authority rules, budgets, durable state, evidence-return contract, and termination conditions. The model chooses among
permitted actions; code constrains and records those choices.

The system deliberately does not persist or depend on hidden chain-of-thought. Its durable reasoning surface is the
public agenda, tool purposes, evidence summaries and references, issues, specialist returns, coordinator decisions, and
resource usage.

## Idea-first session authority

A public conversation and a bounded research session remain separate. A session explicitly declares
`component_authoring` or `strategy_research`; the canonical Governance contract owns their input invariants and includes
purpose in immutable identity. Component sessions carry no strategy specification/reference, so Methods can investigate
an original idea without fabricating an implementation or Data prerequisite. The Coordinator's public authority
projection includes purpose. Component Engineering requires that purpose together with its exact accepted-meaning
request; strategy extraction requires the strategy purpose. The conversational Coordinator route composes these
capabilities while preserving the same authority, budget and checkpoint boundaries.

## Supervisor runtime

Component conversations and strategy-research briefs enter the same Supervisor model factory. Its explicit
middleware list combines Deep Agents' `SubAgentMiddleware` and Trader's request and tool accounting. Building
that list per invocation gives the caller an exact specialist menu. The SDK convenience factory additionally
installs file operations, planning and summarisation by default. The installed Supervisor only exposes reviewed
operations for the active purpose. It has no general-purpose child, shell or automatic model-driven summarisation.
The versioned role instructions, selected declarations and structured response are sized before a model call.

In a component conversation the model can issue the SDK's `task` tool. Trader checks the assignment and saves its
grant before the selected specialist runs. In a strategy brief the model first proposes a set of Data and
Engineering assignments. The scheduler records eligible assignments and their grants. It supplies the SDK tool
with an assignment identifier. The compiled specialist resolves that identifier in the admitted set and receives
its own bounded inputs. The join verifies the typed return against its session, role, branch and evidence.
The strategy planning and review phases expose only their response schemas. An interrupt or restart still
uses the PostgreSQL checkpoint and canonical evidence receipts.

On an authorized component execution turn the Supervisor receives the Engineering assignment and the currently callable tools. Reading the selected component can retire that read while leaving delegation available. An unoffered tool stops before dispatch and the Console explains that cause.

Agent instructions explain Trader's purpose and each role's deliverable. The canonical
[research glossary](glossary.md) supplies complete definitions selected for component Engineering, Methods and
the Supervisor's component-authoring operation. Wider Supervisor strategy operations and Data retain the complete vocabulary. Selection and role/operation text live in
`model_runtime/programs.py` and enter the programme digest. Missing selected definitions fail construction.
A changed instruction requires fresh affected behavioural evidence. No separate retrieval service or copied glossary
is introduced. See [the instruction guide](model_runtime.md#reading-and-maintaining-agent-instructions).

Native execution retains one command per durable grant. A bounded native response may propose several tools;
admission validates their names and schemas, then selects only the first in returned order. Later proposals never
become effects or retained commands. The system instruction explains that they did not run and must be reconsidered
after the selected observation. Malformed or unoffered members reject the entire response before execution. The
native tools node receives a singleton, preserving existing effect accounting and recovery without a queue or races.

## Dependency direction

```text
operator / CLI
    -> AgenticResearchRuntime
       -> ResearchCoordinator LangGraph
          -> DataResearchAgent LangGraph
          -> StrategyEngineeringAgent LangGraph
          -> QuantitativeMethodsAgent LangGraph (component-authoring purpose)
       -> LangChain agent middleware -> native provider integration
       -> LangGraph ToolNode -> MCP SDK session -> trader_mcp
       -> LangGraph Postgres checkpointer
       -> redacted trace sink
       -> redacted semantic event sink -> operator stderr or qualification retention

trader_mcp -> trader_research -> trader / trader_standard / provider adapters
```

The Coordinator builds different graphs for strategy research and continuing component conversations. Each
specialist also compiles its own `StateGraph`. Custom nodes alternate model choices, checked MCP operations and
evidence review; LangGraph routes the next node and checkpoints state. The model runner itself does not execute
tools, and MCP does not choose the research plan. See the [actual execution walkthrough](mcp_integration.md#model-choice-to-real-mcp-execution).

There is no import path from an agent into `trader`, `trader_standard`, research service internals, event stores, coding
containers, or provider adapters. `trader_agents` imports only the public governance/session values it needs for the
entry contract. All capability calls cross MCP.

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
- a native LangChain chat model for the explicit admitted profile
- one initialized MCP SDK session bound to each agent identity
- the Data and Strategy specialist graphs
- the Research Coordinator graph
- a dedicated Postgres LangGraph checkpointer with per-session process ownership
- an optional redacted MLflow trace sink
- one process-scoped semantic event emitter and configurable `stderr` console sink

The composed application exposes `start`, `inspect`, `resume`, `interrupt` and `cancel` through `AgenticResearchRuntime`. An owning operator can pause at a checkpoint boundary. [Runtime usage](usage.md#public-python-lifecycle) explains which method to call when a worker or an operator already holds the session.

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

Planning and review both use LangChain structured final responses through the shared native middleware.
The durable outer node reserves the complete judgment first; the isolated inner call discovers actual MCP
capabilities but exposes no executable research tools. Review supplies only independently verified artifacts
and checks the returned decision against the joined delegations and agenda before it can be committed.
Each judgment reserves the allowed model attempts plus their MCP discovery time, including a structural correction.
Failed judgments retain measured or conservative usage, and reopening an uncertain outer reservation
cannot recover a fresh uncharged model allowance.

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

The specialists run through the native LangChain agent graph. Its `ResearchAgentState` retains pinned invocation
identity, measured and reserved budget usage, one exact pending command, and bounded role observations.
The native message channel can also retain one completed read as a matching assistant call and tool result.
The role continues to own which observations are available to the model. Middleware moves a matching observation
from the role snapshot into the native tool result when the approved arguments and saved projection permit it.
The model selects a scoped native tool or a typed conclusion. Middleware validates role, delegation, phase, scope,
side effect, approval, budget, tool schema, operation identity and lifecycle before dispatch. It projects the
observation for the next call. Conclusions must satisfy the role's evidence and terminal checks.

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

## Minimal component-authoring path

The authoring journey turns an idea into an inspected signal or allocation method. A clarification can move the
discussion forward, and a failed candidate supplies retained evidence. The Library can already show a technically
checked version awaiting a decision. An explicit human adoption makes that version eligible for reuse. The table maps the current
path to its code owners; it does not introduce another orchestrator.

| Step and owner | Model judgment | Deterministic work and exit evidence |
| --- | --- | --- |
| Human turn; `application/conversation.py:run_turn` | None at admission. | Bind authenticated intent, selected revision, existing decisions and original budget. Reject stale authority; recover the same attempt before doing new work. |
| Supervisor; `coordination/authoring.py:build_authoring_graph` | Clarify material ambiguity, select a specialist, interpret its evidence and explain the next decision. | `ensure` binds the conversation; `research` uses the native LangChain model/tool loop; `commit` publishes a validated result. Reservation nodes account for effects. |
| Quantitative Methods; `specialists/quantitative_methods.py` | Express the intended mathematical rule, ask missing questions and propose semantic revisions. | MCP saves a definition and runs formal validation/reference cases. An incomplete question cannot become an accepted definition. Full case dispositions accompany evidence references. |
| Human meaning acceptance and work authorization; Console application services | No model substitutes for either decision. | Separate commands bind the exact definition/report/cases and a bounded implementation grant. Accepting meaning does not authorize execution or adopt code. |
| Engineering; `specialists/strategy_engineering.py` | Choose reuse/adaptation/authorship, implement the accepted meaning and diagnose a failed candidate. | MCP creates the isolated workspace, reads repository contracts, writes source, runs checks and submits a package. Packaging and identity propagation are host operations. |
| Independent checks; research component services through MCP | None for the frozen numerical oracle or admission verdict. | Compare actual candidate outputs with protected reference cases, including deliberately faulty calibration candidates. Record exact package/check identities. Engineering cannot edit its acceptance oracle. |
| Repair and review | Engineering chooses a bounded implementation correction; the Supervisor explains whether the result supports the requested claim. | Each repair consumes the same grant. Numerical, semantic, infrastructure and insufficient-evidence outcomes remain distinct. A semantic change returns to human meaning acceptance. |
| Human adoption and reopen | None. | Adopt only the exact admitted version; reopen the persisted object and decisions without inference. Rejection, missing evidence, stale revisions or uncertain effects prevent adoption. |

### From a question to an accepted brief

Before Engineering writes a signal, the scoped MCP brief supplies the installed interface and
a tested factory example. Engineering verifies the source digest and carries the interface in
its model context. The approved equations control what to compute. The example shows how
the caller passes inputs and receives results. Missing or damaged interface evidence stops the build.

A verified Methods proposal can follow unsuccessful attempts. For a single pending proposal, the Supervisor sees
the attempts in order and explains their different outcomes. Trader checks the definition, formal report and
reference cases against the returned brief, attaches the verified citations and records every reviewed delegation.
The Console reply includes the meaning decision. In the same conversation, **Explain this** on the exact selected
proposal can recover a failed final review. The Supervisor reads the original terminal checkpoint and takes no
specialist or mutation tools. A newer working definition or an accepted meaning cannot enter this recovery path.

When a public Methods question is answered, the worker follows the saved reply chain and supplies the original idea,
question, answer event and revision to Methods. After a failed answer, a revision on the same selection can continue
that chain. The original attempt stays terminal. A fresh proposal starts its own discussion. An exploratory book read leaves a bookmark on the public reply. On the next proposal the Supervisor can choose from the latest reading, the selected revision and new reads. Trader binds the selected indexes to editions and starting pages before Methods runs. An empty selection keeps an independent idea free of citations. The host supplies the same selection to the Methods tool context. The tool rejects a proposed definition if its readings differ from that assignment.

Methods keeps distinct exact reads in its bounded observation window. A second passage
can contradict the first, so the native request groups reads by the source, chunk and
text hash of each returned passage. Only the running specialist sees the raw excerpts.
The checkpoint retains checked locations and field bindings. The Coordinator receives
the reviewed findings and the corresponding locations. A restarted worker must read
again if it needs the passage text.

After a verified assertion read, the Supervisor selects fields by name. Trader resolves each selection against the observed component kind and exact passage, seals the value and attribution in the Methods request, and checks the proposed value before saving it. Disagreeing readings of a field travel together as an unresolved choice with their source and passage identities.

Methods authors the rule and its field origins. Trader inserts the assignment's ordered evidence notes before
checking and sealing the definition command. Both the initial MCP write and a lost-reply replay use that sealed
content. A verified Methods rejection with no outstanding question, or a failed or blocked Engineering assignment with a recorded blocker, takes the Supervisor to final review. The
review receives the specialist's reason and can explain it without starting another assignment. If the model
returns an invalid final decision, the Console still reports the original rejection.

The smallest authoring run starts from an exact accepted definition with its formal report and reference-case
manifest, supplies one Engineering brief, writes one candidate, checks it and returns the admission result for a
human decision. It needs no market-data acquisition or historical backtest. The supervised comparison uses the same
brief and checks through the Supervisor; the direct Engineering comparison is a diagnostic of coordination cost,
not a product route around Methods or human authority.

A complete Engineering brief carries the purpose, input/output shape, units and information timing, missing/invalid
input behavior, exact definition/report/case references, implementation interface and repository source identity,
allowed MCP operations, work authority, remaining resources, required output and stop conditions. These are available
before construction; a worker should not reconstruct accepted meaning from conversational hints. Methods receives
the human idea and unresolved choices instead of an already accepted implementation requirement.

For numerical signals, the agent contract draws its review fields, operation and expected case validator from
the public Research methodology interface. Methods supplies the calculation and examples. Trader binds the
admitted inputs and saved operator decisions before MCP creates the definition and requests the formal check.
Methods also supplies two session counts. History covers the completed observations used in
the calculation. The horizon describes the intended forward use of the score. A score for the
next session has a horizon of one even when calculated at today's close. Both counts range
from 1 to 4,096. Before saving a numerical draft, an out-of-range count can return to Methods
under its existing correction budget. The correction must preserve any agreed timing or ask
the researcher. No value is filled in automatically. A proposal alone cannot serve as evidence
that a check passed.

### Preparing the first Engineering choice

Before component Engineering's first model call, Trader reads the current work record and exact accepted brief
through MCP, then searches the implementation catalogue for that component kind without narrowing filters. When the search returns a single version URI, Trader compares it with the accepted definition, formal report and reference cases before offering a build decision. If several versions are available, Engineering chooses a candidate for comparison. Only the comparison can establish direct reuse eligibility for this assignment. An empty catalogue allows new authorship immediately. `AgentLifecycle.prepare_tool` selects these known prerequisites without external work; the existing
middleware seals and reserves each command before the native tools node executes it. The same guard, MCP policy,
observation update, accounting and recovery apply as for a model-selected command. A lost read remains charged and
can be replayed from its pending command; a failed read stops instead of retrying indefinitely. Repair refreshes the
work record when its verified authority becomes stale. No new checkpoint shape or orchestration graph is added. An acknowledged `coding_check_unavailable` result
stops Engineering before another model call. The Supervisor cannot redelegate the same work under a new task ID
while that infrastructure failure remains in the current turn. A check that actually ran and found a candidate defect
still permits bounded repair under the original grant.

For a composite, the verified brief supplies the ordered references to its input signals. Engineering can choose the parent or a direct input by URI. The host binds that choice to the full immutable reference before calling MCP. MCP checks a child against the saved parent and current grant. The build and the independent check still target the accepted parent.

The first model packet therefore contains verified meaning, permission, observed evidence and an explicit
implementation assignment. Engineering can refine the search, compare candidates and choose reuse, adaptation or authorship. The Supervisor selects the Engineering work explicitly. A catalogue assignment permits reads. A construct or complete assignment requests local build operations, which still require the current human grant. The Supervisor has no second permission flag to set for Engineering.
An explicit build or repair choice opens one governed workspace for that revision. Trader selects the attempt,
build contract and revision that own it. If the model proposes the workspace creation command itself, even with
copied identifiers, the entire proposal fails before dispatch. Trader does not ask for a schema correction.
The same terminal rejection applies to a broker command from any research agent, or an attempt to call
another tool when only the final response is permitted. During construction the assignment names the open workspace and the tool for writing the candidate. A nonempty implementation receipt changes the assignment to offer the independent check. After packaging, Trader bounds the requested check duration by the transport and remaining delegated time, allowing for submission and recovery reads. The effective duration is sealed with the package before dispatch and reused during reconciliation. When independent admission
completes, Trader validates the observed implementation and report pins, then returns the checked result through
the usual current-work reread and workspace cleanup. Failed checks return to Engineering for diagnosis. A model
cannot conclude merely because a workspace or source does not yet exist. A non-ready component return needs an
observed execution failure, a definition decision with an explicit question, or a named capability absent from the
role's catalogue. Budget exhaustion and cancellation remain runtime-owned. These checks reject unsupported stopping;
they do not prove a semantic question is scientifically necessary. Within the current turn, renaming a task cannot
repeat unchanged preparation or unsupported-stopping failures. Recovery of active work remains separate.

### What survives a later read or a restart

Working context and retained evidence have different jobs. Repository excerpts and current check detail help the
model write code during an invocation. Durable records retain artifact identities, public outcomes, authority,
usage and pending effects. A resumed Methods invocation restores its last observed exact definition or brief through
the same accounted MCP prerequisite path when only the compact checkpoint observation is present. This reuses the
actual artifact pins, stops if the required meaning cannot be restored, and leaves terminal replay unchanged. An
active process reuses its complete verified observation directly. Engineering may reread necessary source through
MCP under the remaining grant. An uncertain mutation still follows exact-command recovery.

Component Engineering protects the latest exact canonical brief and work authority from eviction in both durable
observation history and the model request. Optional older observations fit around those prerequisites and the latest
actionable observation. Oversized required context stops before inference. During construction, Engineering keeps the
latest successful excerpt per repository path within the last twelve observations and a 90 KB context allowance,
across workspace and search calls. After a nonempty candidate write, older repository excerpts use source-free
projections. A fresh requested read remains complete for the next decision. Candidate source and check detail
survive unrelated reads within the current working window, including during admission. A write, workspace replacement
or destruction removes stale candidate reads, checks and package observations from the next request, including after
reopen. Engineering clears the previous check and package in its working state too. A new check or candidate read
replaces its prior detail. Function names from the current inert package
survive as public metadata. Complete source stays outside checkpoints. Submission binds trusted package and
authority identities before retaining the pending command; model choices are version, factory and timeout.

### Design review and limits of the evidence

The review disposition is deliberately narrow:

| Disposition | Actual surface | Reason and bounded action |
| --- | --- | --- |
| Keep | Native LangChain agent/tool loop, LangGraph persistence and MCP adapters | These already supply model/tool execution and recovery. No replacement framework is justified. |
| Keep | Conversation binding, specialist ownership, budgets and independent admission | These implement Trader's authority and scientific evidence boundaries rather than duplicating provider transport. |
| Simplify | `strategy_engineering.py:_retain_model_observations` | Preserve bounded repository working context across routine tool calls; avoid rediscovery caused by forgetting the previous read. |
| Simplify | MCP component brief and `coordination/authoring.py:_complete_case_projection` | Supply all case dispositions once; retain read availability until that complete projection is present. Do not infer missing outcomes from example names. |
| Remove from the execution procedure | Unbounded reruns, renamed campaign budgets and Supervisor planning of known housekeeping | Qualification controls stop repeated failures; host code supplies identities, accounting, packaging and persisted decisions. No extra agent is needed for those transitions. |
| Measure before changing | Direct Engineering versus supervised authoring | One frozen paired diagnostic tests whether coordination helps this task. Failure is retained; it does not authorize another rewrite or model search. |

This review does not claim successful model-authored admission. That claim requires actual source, independent check
results, the human decision and fresh-process reopening under the same recorded campaign. Successful component
authorship also makes no claim about profitability, predictive value or allocation quality on market data.

The primary graph implementation is `coordination/coordinator.py`; Data and Strategy own
`specialists/data_research.py` and `specialists/strategy_engineering.py`, respectively.

## Conversational Supervisor and native specialist tools

One admitted public turn starts with an immutable host-bound invocation. The outer graph retains the session, invokes
the native Supervisor, and records its final decision receipt. The Deep Agents Supervisor selects each next tool or final response.

The provider sees a structured task object and scoped MCP reads. The Supervisor selects Methods or Engineering
once in `task.role`. Each role has a closed task shape. Methods can receive semantic inputs such as the component kind and its unresolved rules. Engineering receives the selected work kind and evidence requirements, and Trader binds the accepted definition from the work grant. Trader validates that choice and the current turn, resolves permitted evidence, and saves the
typed task and resource grant. At dispatch, Trader supplies the SDK with the approved role and sealed brief. Each registered compiled subagent accepts
only the brief message. Its worker opens its own scoped MCP session and native checkpoint thread. After the SDK
returns the child's result, the Supervisor checks the delegation and independently verifies its references through MCP.
The actual return survives a failed verification, while the failure prevents another model choice or a successful reply.
A typed `AuthoringDecision` is saved before its append-only decision receipt is written.

For open component meaning, [reviewed definition guidance](model_runtime.md#reviewed-definition-guidance) adds
one local read capability to that Supervisor's admitted menu. The application owns the exact package path and
retains only the reviewed version and digest. Selected text enters the same request preparation and reservation
as the host-bound turn. Canonical component evidence still enters through scoped MCP.

The Supervisor can request immutable component contents when a current observation lacks an admitted pin. A successful
read covers a definition when its complete payload matches the exact URI and digest. A complete brief also covers the
linked formal report and carries the bounded independent-case projection. The model menu omits a read when the current
observation window covers all of its admitted pins. Failed or shortened reads cannot cover a pin, and an evicted
observation or a new pin can make its read available again. The loop guard and all authority and evidence checks
continue to apply.

On a fresh-process reopen, a pending delegation retains its original grant. The child reopens its own native graph;
the parent reserves only fresh verification work and settles the held child allowance from the actual returned usage.
An exhausted original grant ends with a public blocker rather than new model work. Human acceptance, coding authority
and adoption remain separate commands. A saved explanation instead uses a native agent with no tools and an immutable
snapshot; it has its own writer and does not acquire the active research fence.

## Original-rule semantic loop

Engineering can resume a failed check in a new delegation under the original grant. The work read identifies the latest reservation for that grant. Engineering verifies the failed attempt, definition, formal report and cases, then compares the retained implementation. The next submission names that implementation as its predecessor. The independent checker decides whether the repair passed.

If the model fails after the repair write, `check_retained` joins the closed delegation to its verified checkpoint. The checker requires a settled construction step, one source digest and a failed predecessor on the same grant. It dispatches through submission-only MCP and reconciles the new receipt after interruption. The returned report must match the saved source digest.

For a deployable signal proposal, the Coordinator selects the current core bar interface. Methods defines the rule and expected results over completed OHLCV histories. Engineering receives the actual installed core types and caller source alongside the approved calculation and window. A successor with changed inputs requires its own review and grant.

For research on a calculation with supplied numerical inputs, the Coordinator can select the named-observation interface. Methods supplies the formula variants and example inputs. The host adds the admitted contract and provenance before the existing MCP definition call. This keeps model-authored mathematics inspectable alongside the exact definition returned to the conversation.

The Methods specialist uses LangChain's `create_agent` for its model/tool loop. The model receives actual MCP tools
through `langchain-mcp-adapters` and finishes with `MethodsFinal`: either a public question or an evidence-backed
conclusion. `ResearchAgentMiddleware` applies the exact request's provenance/resource policy, saves a bounded grant
before external work, and seals the public tool command before the native `ToolNode` dispatches it. Methodology owns
normalization, immutable retention, formal validation and reference calculations; no Agent code imports those services.

`MethodsToolPolicy` narrows the shared role, phase, effect, approval and budget policy. Only delegated ingredient refs,
predecessors and actually observed semantic refs are readable. The trusted request guard belongs to application
composition and must resolve current owner/scope/revision, cancellation/writer authority, pinned validator, and any
explicit claim of accepted ingredients. A forged model boolean cannot pass that boundary. The MCP server independently
binds the actual actor/role/delegation and applies the same six-tool capability ceiling.

Model context contains the bounded request, exact refs, actual transport schemas, usage and the latest observation
for each relevant operation. Identical definitions appear once, with older duplicates represented by their retained
identity. The complete selected evidence must fit or preparation stops; a last-three rule no longer hides a current
work or acceptance receipt. It excludes the enclosing strategy specification, full conversation and outcome artifacts.
The canonical schema describes supported operation/parameter shapes and closed field-origin objects. A transient
`definition_origin_policy` projects only the request's known operator field/value/event bindings and exact proposal
reference. It explains provenance mechanics without parsing natural language into trusted rules or changing a model
choice. Free-text formalization remains a proposal, and the existing exact-origin guard still checks every write.
Full definition/case detail stays transient or in canonical services. Persisted observations retain identities and
small formal summaries. A fresh process rereads missing details through MCP rather than recovering hidden provider
messages. Native checkpoints, the session writer and authority middleware are shared with the Supervisor.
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

## Component source handoff

For price windows Methods and Engineering receive the same estimator convention.
Methods proposes the ordered closes, cutoff and score interpretation. Engineering
receives the selected expressions only after a coding grant. The research package
owns the arithmetic and independently derives the expected results. Engineering
is instructed to keep exact fractions through the final rounding step. Converting
a ratio to a finite decimal first can move a value just above a halfway point
onto the tie. Scaling the fraction, rounding once to an integer and formatting
that integer preserves the required half-even result.

For named observations the host pins the acceptable case validators at dispatch. Methods checks the returned formal report against those pins, whether the selected formula uses the hand-worked turnover suite or the general rational reference. A changed validator stops the turn. For a numerical signal, Engineering receives the selected expressions and plain observation interface from the verified brief. When a catalogue comparison permits adaptation or authorship for that numerical contract, the host records authorship and opens the workspace. Engineering writes the candidate for that exact revision. The isolated checker validates the availability of every observation and compares complete raw values, scores and missing outcomes to independently retained answers. The local editor reads the same source and can replay the case set without creating an admission result.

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

### Book discovery before definition

An Explore books turn receives its own bounded Coordinator attempt. The Coordinator delegates source work to
Methods using an investigation task. Only Methods receives the read-only evidence tools. The host copies
the turn’s exact document editions into the Methods request and restricts the attached reader to those pins.
Public exchanges from unrelated selections and bookmarks outside the selected editions are excluded from
the next exploration summary. When editions are selected the Coordinator cannot reopen the unfiltered conversation or its history through a tool. Methods can read passages in several selected books in one attempt. Only a small set of excerpts survives between
model requests in memory. Retained public replies carry verified edition and page bookmarks; the excerpts remain
untrusted input and are not stored as tool transcripts.

A follow-up starts from recent public exchanges and verified BookLinks, including a previous refusal or deferral.
The current researcher message can change what should be compared. A declined or deferred turn does not enter
the execution queue. It cancels pending work and requests cancellation of an active attempt through the existing
stop path. The researcher can later resume the discussion in the same conversation. Direct proposals and explicit
selection of an explored idea use the existing Methods handoff and approval controls.

## Conversation execution host

`ConversationAuthoringWorker` consumes the existing durable conversation ledger. It reserves one bounded attempt,
acquires the existing Postgres session writer, captures or recovers the exact public invocation, and opens an actual
initialized SDK MCP connection. `ResearchCoordinator.build_graph` selects its explicit component-authoring purpose
branch; there is no second Coordinator identity or semantic phrase router. Strategy research retains its separate
supported input contract and Data/Engineering path.

When a researcher answers a second or later Methods question, the worker follows the public reply links back to
the human turn that started that line of inquiry. The Supervisor receives the opening idea, earlier questions and
their attributed replies. Methods sees the same earlier exchanges as context and the latest answer against its exact
question revision. Starting a separate proposal in the conversation starts a fresh line of inquiry.

The model selects actual Methods or Engineering work. Each specialist receives a new transport connection whose owner,
scope, Governance role, actor, delegation and side-effect ceiling come from trusted host composition. The server and
Agent tool policy independently enforce those ceilings. The host checks current conversation ownership, cancellation,
selection and human receipts before effects and publication. A working revision may advance only through attributable
reservations from this attempt; human changes or foreign execution invalidate the handoff.

On a lost source acknowledgement, the worker reads Engineering's exact native invocation pins and compares its
sealed submission or settled submission history to the terminal working-record reservation. The native role
resumes the original command with those exact outcomes and settles independently reserved terminal checks and
workspace cleanup. An operator stop or superseding human receipt prevents resumed work. The worker can still
publish a historical source outcome after confirming the original canonical check.

Canonical evidence passes two checks: scoped host resolution of complete pins, then the existing Coordinator MCP
reread of type/owner/hash. A required negative or partial return cannot be summarized as a completed handoff. Public
replies retain the real specialist role, question identity and reviewable component refs. The Coordinator appends its
own synthesis and resolves the old attempt before a queued answer can start. Nothing in this path accepts meaning,
grants source authority or adopts a candidate on the user's behalf.

### From the work grant to a checked implementation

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

An acknowledged nonempty `implementation.py` changes the Engineering decision. It can inspect or edit the file,
request checks, or report a blocker. Repository discovery belongs before this decision. An empty write cannot open
the handoff. During component construction, `ready_to_check` records Engineering's decision to submit its chosen entry path
and factory. Trader drives each subsequent MCP command through the native tool boundary. A successful check
allows packaging, and the resulting exact package permits `research_submit_python_revision`. Trader compares the packaged file hashes, workspace and entry path with the recorded handoff before submission.
Successful independent admission supplies the specialist's typed confirmation with exact evidence references.
The Supervisor reviews that evidence. A failed check still reaches Engineering for a diagnosis and an authorised repair.
If Engineering returns a repeat-limit, revision-limit or execution-limit failure, the next Supervisor request
contains the returned blocker and the final decision tool. It cannot open a second workspace in the same turn.

### Funding the Supervisor's final review

Each authoring decision receives all eight observations in its existing bounded checkpoint window, after the same
safe projection used for persistence. Meaning acceptance, work authorization, the independent brief and current work
are four separate reads; truncating context to three prevented the Supervisor from comparing them together and
caused repeated verification. This window contains actual tool results, not model reasoning. Current-authority
guards still run before effects, and the repetition limit still stops a model that rereads without progress.

Before a new specialist delegation, the Coordinator reserves calls and tokens for its remaining review,
including the programme's permitted structural repair. Each review allowance uses the prepared final-decision request's
conservative input bound plus an enforced output limit of up to 3,072 tokens, with 8,192 bytes for added return/evidence and
1,024 bytes for a schema correction. The final-decision request includes the user turn, exact specialist returns,
independently verified delegation IDs, evidence references, authority and usage. It offers only the decision schema.
When Engineering returns ready with the checked implementation and validation report, both references have already
passed scoped identity and digest verification. Trader sets `checked_build.delegation_id` to that return. The
Supervisor receives the review even when it could afford further discovery. Every decision must cite both pins.
When a write-capable Methods assignment fails or blocks, the same verification call reads each formal report's
payload. A Methods question awaiting a human answer follows the question path instead.
Trader matches the canonical writer to the specialist attempt, excludes the delegated inputs, and joins a
report to the exact definition URI and digest. Only the attributable draft, its verified finding and citations
enter the public checkpoint. The blocked decision combines these facts with the verified specialist's stop
reason. A task rejected before dispatch records that fact separately, so its supplied definition cannot
appear as newly written work. If a single attempt saves several versions, each report remains bound to its
own definition. The conversation worker publishes the specialist and Supervisor replies from that checkpoint, including
after a restart. Other attempts' records and supplied inputs cannot become outputs of this assignment.
If final review fails, Trader records a blocked decision. When the verified Engineering return belongs to the
accepted build and the decision still carries both evidence references, its summary includes Engineering’s
finding and directs the researcher to the selected definition. The original review error stays in the decision.
Trader lists earlier verified attempts covered by that deliverable in `fulfilled_delegation_ids`. Engineering's
`complete` and `construct` assignments both request the checked implementation. They share a requirement when
the session, accepted meaning and formal inputs, scope and dependencies match. The authoring host binds
every Engineering request in that turn to its working record and current human grant and rechecks it before
publication. The earlier return keeps its failure and attribution. Catalogue and Methods work have distinct
deliverables. The Supervisor must review all returns. A different failed task still blocks
completion. On turns that still require investigation, the Supervisor can use its discovery/delegation surface when its remaining
allowance funds that request in addition to the protected review. That request ceiling is saved with the delegation and enforced on review.
A larger return stops for review rather than silently dropping evidence. The specialist receives the remaining
explicit session allowance, with the existing 24-call and 24-tool bounds. There is no additional 60,000-token cap.

This is a resource bound, not a prediction of tokens the model will use. The input bound counts serialized UTF-8
bytes and framing; measured provider usage replaces it after an acknowledged response. The profile's context
window is no longer charged once per future review regardless of input. Neither shorter prompts nor an estimated
token count can authorize expenditure beyond the original session. An insufficient remainder fails before dispatch,
and reopening an active delegation uses its original persisted reservation. Conservation and exhaustion are checked
in `tests/trader_agents/coordination/test_authoring_budget.py`.

### Explaining a saved turn

An explanation follows a distinct read-only operation on the same Coordinator programme. It takes the saved snapshot
and its own existing Postgres writer, so it neither waits for nor becomes another writer to the research session.
Its checkpoint retains only public basis, reserved usage and deliberate answer. Competing workers cannot generate a
second answer; recovery reuses a retained answer or conservatively charges an uncertain prior provider invocation.

### Checking a saved Engineering candidate

A check-only Console turn uses the existing conversation writer. The worker opens the last failed build for the selected definition, verifies the Supervisor's closed return and reads Engineering's sealed, pre-dispatch submission. It compares the candidate manifest, definition, reference cases and current human grant before opening a submission-only MCP connection. The source author and checker have distinct attempt identities.

When a numerical build exhausted its repair allowance with a recorded rejection,
an explicit request can instead identify the failed implementation and its report.
The immediately following decision must grant one fresh check for the same
accepted definition and cases. The worker compares the failed reservation, author,
package, factory and source digest with Engineering's closed submission. It submits
the original bytes as a successor in the current checking environment. The old
failure remains visible. No model call or new source write is needed.

The [dispatch function](../application/retained_check.py) changes two fields in the sealed submission.

<!-- verified: source-excerpt ../application/retained_check.py -->
```python
arguments = {**submission.arguments, "operation_key": operation, "timeout_seconds": seconds}
```

The new operation keeps the old package, version and factory. The full saved deadline must fit the current connection. A short connection
stops before reservation. If an earlier recheck failed, the operator must select
that later implementation and report and grant one more check. The worker
verifies the same original author, package and bytes. Trader links the operation to the public attempt before dispatch. Reopening a linked turn reads its receipt. If the outcome is uncertain the conversation stays fenced. A terminal result links the checked implementation and independent report to the same turn. Adoption remains a human decision.

### Delegation and continuation

Both Supervisor workflows send an admitted grant through the Deep Agents `task` dispatcher. Trader binds the specialist role and permitted effects before dispatch. The child reads one host-issued request. The Coordinator reviews the specialist’s typed public return and verifies its evidence independently through MCP.

The first request establishes an `assignment_id`. A follow-up has a distinct `request_id` and carries the selected result's request ID, digest, findings, unresolved questions and exact evidence pins. The component worker resolves the public reply against its original attempt checkpoint. A strategy session resolves the reviewed specialist result inside its owning session. A repeat of a completed operation returns its receipt. A superseded selection, wrong owner or changed evidence stops the continuation.

Methods searches the host-selected corpus through scoped MCP and reads an exact passage. Its live model receives the excerpt as untrusted context. The checkpoint retains the chunk identity, generation, binding and typed field value. After the result is verified, the Supervisor can select supported fields for the next Methods assignment. Formal validation reopens the exact source before acceptance.

### Specialist normalization boundary

Data timeframe equivalence is normalized in `contracts.inputs`, alongside timestamp equivalence. Specialists consume that boundary instead of importing core adapters. Engineering reads tool side-effect values from its registered execution contract without importing the MCP transport.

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

At the end of a session, follow the exact decision receipt to its evidence. If the worker vanished after a mutation, its checkpoint establishes intent and the owning service can establish the effect. That last distinction determines whether [recovery](checkpointing_and_recovery.md) can safely continue.
