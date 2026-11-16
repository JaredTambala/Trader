# Agent Designs

Design status: active design workbook; no implementation is authorized by this document.

Evidence review distinguishes content verification from identity verification. The Supervisor's Data path consumes
bounded digest-verified manifest/quality findings transiently; canonical references and public decisions remain the
durable state. A specialist narrative or matching coverage count cannot replace measured integrity evidence.
Review receives the original admitted session and typed scope as well, so delegation cannot erase already-settled
requirements or turn them into new approval questions.

Model instructions must distinguish complete tool payloads from recovery projections by their actual fields.
An envelope called `summary` can carry complete evidence; its name alone must not trigger repeated recovery reads.
Keep full payloads transient and retain the existing loop guard when clarifying that distinction.

Provider schemas must express conditional role requirements already enforced at admission. A semantic field
required for one specialist and forbidden for another belongs in explicit complete alternatives, not a nullable
field whose real requirement is hidden in a runtime validator. Never repair that mismatch by rewriting a model choice.

Last reviewed: 2026-11-14 (dialogic research target addendum; existing first-slice acceptance is unchanged).

This is the canonical working record for the architecture of Trader's target model-backed agents. It carries accepted
boundaries and pending decisions across review, implementation, and qualification, preventing the target from
collapsing back into a list of responsibilities. An agent is ready for charter acceptance only when every field in the
standard record has been reviewed. Acceptance here is a planning decision, not an implementation or qualification
claim.

The overall control-plane direction remains in
[Agentic Research Orchestration Redesign](agentic_orchestration_redesign.md); capability status and dependencies remain
available as migration context in [Research Capability Roadmap](research_capability_roadmap.md). Live work assignment,
priority, dependency, and delivery progress are maintained in Notion's
[Trader Development Roadmap](https://app.notion.com/p/d1453b7a4da6468babead2a5cda7ef84) and
[Trader Work Items](https://app.notion.com/p/31131085ffc54c329f25445843e9ac52). Architecture and design decisions remain
authoritative in this workbook and its owning records.

## Active implementation-slice review

The temporary [First Agentic Implementation Slice — Review Plan](agent_designs/first_agentic_slice_implementation_plan.md)
turns the selected Coordinator–Data–Strategy direction into gates, workstreams, concurrency, evaluation scenarios and a
definition of done for user review. It authorizes no implementation. After acceptance, durable architecture decisions
must be incorporated into the three owning agent records and delivery dependencies into the roadmap; the temporary
plan should then be deleted or reduced to unresolved implementation notes.

## Design review register

| Agent | Responsibility boundary | Complete architecture record | Pattern review | Current review state |
| --- | --- | --- | --- | --- |
| [Research Coordinator](agent_designs/research_coordinator.md) | accepted | accepted for first slice; dialogic extension pending concrete contracts | accepted for first slice | Charter accepted; first-slice supervisor, policy, concurrency, recovery, and specialist-handoff patterns accepted on 2026-09-01. Dialogic product requirements recorded on 2026-11-14; expanded interface and model qualification remain pending. |
| [Data Research Agent](agent_designs/data_research.md) | accepted | accepted for first slice; workbench Data lifecycle extension proposed | accepted for first slice | Multi-asset scope and bounded acquisition baseline accepted. Source-aware durable acquisition, profile qualification, correction/impact and operation-attributed recovery extension proposed on 2026-11-14. |
| [Knowledge Research Agent](agent_designs/knowledge_research.md) | accepted | pending | pending | Role-scoped MCP ingestion and session-approved source-envelope authority accepted; the remaining standard record is still under review. |
| [Quantitative Methods Agent](agent_designs/quantitative_methods.md) | accepted | reviewed for sourced and operator-defined authoring | accepted for bounded model/tool implementation; qualification pending | Complete entry, context/trust, model/tool loop, evidence, recovery, termination and concurrency record reviewed for the authorized workbench on 2026-11-15. No runtime or actual-model qualification is implied. |
| [Strategy Engineering Agent](agent_designs/strategy_engineering.md) | accepted | accepted for first slice and authorized pure-component authoring | accepted for bounded model/tool implementation; extended qualification pending | Reusable component authoring/admission, canonical meaning projection, independent cases and exact human decisions reviewed on 2026-11-15. Extended runtime delivery remains separately verified. |
| [Experiment Design Agent](agent_designs/experiment_design.md) | in review | proposed, acceptance pending | pending | Complete two-phase architecture proposal: Experiment Design may formulate a bounded hypothesis brief before candidate construction, then a protocol over an accepted brief and qualified inputs; human acceptance remains required. |
| [Robustness & Walk-Forward Agent](agent_designs/robustness_walk_forward.md) | accepted | pending | pending | Multi-agent plan design, pre-approved-envelope authority, and direct plan-pinned specialist execution are accepted; the remaining standard record is pending. |
| [Durable Research Operation Model](agent_designs/long_running_operation_model.md) | service boundary | accepted | accepted | Backtest, optimisation, WFO, and training use one durable job contract; synchronous calls are limited to bounded preflight, reads, commands, and reconciliation. |
| ML Signal Research Agent | parked | pending | pending | Intentionally deferred on 2026-08-28; it does not block the first Coordinator–Data–Strategy implementation slice. |
| Evaluation Agent | provisional responsibility only | pending | pending | Not yet reviewed through the standard record. |

Hypothesis generation remains a responsibility inside other agents unless a later evaluation justifies a separate
agent. Recommendation synthesis remains with the coordinator unless measured independence benefit justifies a new
identity. Neither is an unreviewed implied agent in this register.

Experiment execution is deliberately absent from the agent register. An approved main protocol is compiled and run by
deterministic MCP execution/job services invoked by the Research Coordinator. Approved robustness/WFO plans use a
separate plan-pinned deterministic execution surface invoked by their owning specialist. Execution has no exclusive
research judgment and therefore does not justify an LLM identity.

ML Signal Research remains a future target, not part of the active architecture gate. Its record, patterns, model
profile, MLflow tool surface, and deterministic ML lifecycle prerequisites are parked until the first non-ML agentic
slice is implemented and qualified.

## Standard agent architecture record

Every agent design must specify all of the following:

1. **Mission**: the bounded outcome the agent exists to produce.
2. **Exclusive decisions**: judgments only this agent may make and decisions expressly reserved elsewhere.
3. **Entry contract**: delegation fields, canonical inputs, approvals, and readiness conditions required to start.
4. **Context boundary**: conversation, artifacts, summaries, and previous work it may see, plus context intentionally
   withheld.
5. **Trust model**: untrusted inputs and defenses against prompt injection, misleading artifacts, and authority claims
   embedded in data.
6. **Model program**: instructions, structured output schema, model-profile requirements, version identity, and any
   permitted model selection.
7. **Capability surface**: MCP tools and resources available to the role, including state- or policy-driven narrowing.
8. **Internal control loop**: how the model plans, selects tools, observes results, revises, and decides it has enough
   evidence.
9. **Durable state**: what survives interruption, what remains ephemeral, and what must never be persisted.
10. **Evidence-return contract**: findings, canonical refs, uncertainty, blockers, unresolved questions, consumed
    budget, and advisory next actions returned to the coordinator.
11. **Termination and escalation**: completion, revision, contradiction, budget exhaustion, missing authority, and
    fail-closed conditions.
12. **Evaluation contract**: representative scenarios, forbidden behaviors, trajectory constraints, grounding,
    independence, recovery, cost, latency, and quality thresholds.
13. **Concurrency and handoff rules**: parallel work, dependency joins, mutation conflicts, cancellation, and the
    requirement that cross-agent work returns through the coordinator.

The record describes product architecture, not one framework API. Pattern and framework choices are reviewed only
after the agent boundaries are complete, so framework conveniences do not determine domain authority.

## Shared design principles

- A component is an agent only when a language model chooses among meaningful actions, observes results, and can revise
  its approach inside a bounded mission. Validators, schedulers, persistence, and deterministic executors are services.
- Architecture is named by stable responsibility, never by roadmap or implementation checkpoint codes.
- Agent reasoning owns research planning, tool choice, interpretation, and replanning. Deterministic services own data
  mutation, validation, calculations, execution, persistence, idempotency, permissions, and safety policy.
- MCP is the normal model-facing capability boundary. Agents do not bypass an available tool to call Trader internals,
  stores, raw SQL, arbitrary shell, or provider credentials.
  Runtime custody identities come from verified host context, not model guesses or repository searches. Component
  workspace creation binds its attempt and build-contract identities before policy validation; models choose the
  construction action and source, while interface documentation explains the callable contract.
  A phase-filtered tool list is not a deployment inventory. Specialist instructions must explain later-phase
  capabilities and their prerequisites without exposing them for premature execution.
- The Research Coordinator is the only default user-facing agent and the single writer of shared session/agenda state.
  Every specialist return, including failure and partial work, rejoins it before cross-agent continuation.
- Execution budgets measure accumulated model/MCP work, including supporting reads; parallel work is summed and human
  waiting is excluded. The existing graph writer saves an operation allowance before dispatch. Handoff partitions the
  remaining grant, and recovery retains uncertain charges rather than resetting time or tokens. Effect reconciliation
  remains independent of budget availability; no remaining allowance can authorize an unsafe replay.
  Component authoring reserves a complete Coordinator review, including permitted structural repair at the selected
  profile's context ceiling, then delegates the admitted remainder. It has no separate fixed token ceiling hidden
  beneath that session policy; insufficient work-and-review capacity fails before specialist dispatch.
- Conversational specialist work uses bounded, typed delegations and attributed returns, not full-chat forwarding or
  Coordinator imitation of another role. Material specialist questions return through the same human conversation;
  answers bind the exact question and version. Context policy protects outcome-blind construction and independent
  Evaluation. Required failed dependencies block advancement; late returns retain their original revision. The
  [specialist integration target](agent_designs/research_coordinator.md#specialists-in-the-continuing-conversation)
  maps the existing roles, handoffs, event-driven continuation and review gates into the workbench. Operator-defined
  Methods input and Engineering admission of reusable components have been authorized for implementation in the
  workbench milestone on 2026-11-15. Their owning records define the concrete entry and admission boundaries; runtime
  allowlists, implementation and model qualification must still be verified before claiming those capabilities.
- A continuing public research conversation may span multiple bounded attempts. Each actionable turn binds exact
  working-object revisions, human intent and current authority; a completed attempt is not reopened by pretending that
  ordinary follow-up is an interrupt resume. The model chooses and revises work from actual tool evidence. Conversation
  storage, a chat panel or phrase-triggered demonstration does not establish that behaviour. See the
  [agentic interaction requirements](../docs/product_intent.md#agentic-interaction-requirements) and the
  [Coordinator target](agent_designs/research_coordinator.md#dialogic-research-interaction-target); the concrete component-authoring worker now binds exact public turns to the existing Coordinator and genuine
  specialists. Deterministic execution/recovery checks do not satisfy the still-unmet real-model qualification gate.
- Human UI edits and conversational work use the same canonical artifact/version semantics. Permitted reads, checks and
  engineering repairs can proceed inside existing approved scope and budgets; changed semantics, protected-data use,
  missing authority or material scope expansion require the appropriate explicit decision. Public proposals and activity
  describe actual work and receipts, while hidden reasoning and provider transcripts remain outside product state.
- Reusable-component authoring separates human semantic acceptance, independent technical admission and human
  adoption. Host-authorized Methods definition work may retain a proposal and its formal cases before acceptance;
  the Coordinator must explicitly delegate those local writes. This permission grants no Engineering work or
  adoption. Reference cases are bound to accepted meaning and cannot be rewritten by the coding agent to pass a
  candidate. Pre-run adoption requires component evidence, not an invented backtest or scientific verdict. The
  [authoring contract and walkthrough](../docs/product_intent.md#authoring-contract-and-acceptance-walkthrough)
  connects the owning Methods/Engineering contracts to current source and the remaining delivery gaps.
- Canonical domain artifacts are research evidence. Agent messages, generated summaries, checkpoints, traces, and
  hidden reasoning are not substitutes for that evidence.
- A model-facing tool contract must describe the field shapes, supported operations and exact provenance references
  that its runtime requires. Free-text interpretation remains a reviewable proposal until the appropriate human
  decision; schema guidance never supplies that decision or replaces independent expected outputs.
- Replaced internal contracts use a hard cutover. One canonical meaning/configuration record supplies the
  implementation-brief projection, worker inputs, HTTP/MCP adapters and human review; none retains an independently
  editable duplicate. Update callers, fixtures and documentation together and remove superseded shapes/readers.
  Distinct supported input kinds are explicit discriminants, never compatibility fallback interpretations.
- Data acquisition outcome, capture identity, coverage, intended-use fitness and publication are separate facts.
  Corrections create linked successors and preserve original replay inputs/results. Recovery reconciles exact effect
  identities before retry; current data availability alone cannot attribute an interrupted acquisition. The
  [Data lifecycle contract](agent_designs/data_research.md#acquisition-qualification-and-correction-contract) and
  [recovery matrix](../docs/product_intent.md#data-and-recovery-readiness-review) define the proposed workbench extension.
  Deterministic owning services resolve operations; no general reconciliation agent or broker authority is introduced.
- Revisions, retries, candidate changes, and scope changes preserve immutable branch and attempt lineage. Negative
  evidence, failed trials, and dissent are never overwritten by a later favorable result.
- Context is role-scoped, bounded, and treated as untrusted data. No agent persists or exposes hidden chain of thought,
  credentials, unrestricted transcripts, or unbounded copies of tool payloads.
- Human authority remains explicit for material assumptions, scope expansion, costly/external mutation, model
  promotion, and paper-candidate handoff. Research agents never mutate live or paper broker operations.
- Data history requirements do not enlarge an approved observation window. Warmup may occupy initial observations
  before downstream outputs are eligible; uses needing earlier history require an explicitly approved scope.
- Runtime-owned attribution is not a model decision. Data snapshots bind the current session and specialist role
  in the host; model-facing tools exclude those fields and reject attempts to supply them.
- Framework and design patterns must implement accepted agent boundaries. A convenient framework abstraction cannot
  silently redefine authority, artifact ownership, context isolation, or handoff rules.

## Review workflow and shared pattern gate

Every agent must be questioned and recorded through the same template before that identity is implemented.
Responsibility rows above are working hypotheses, not accepted designs. The active review now completes the
Coordinator, Data Research, and Strategy Engineering records and their shared patterns first; parked or later-slice
agents do not block that implementation slice. Create an owning document under `plans/agent_designs/` when review
begins, and link it from the register. For each implementation slice, perform a pattern review of:

- supervisor with subagents and agents exposed as tools;
- custom workflow nodes around model/tool loops;
- repeated same-specialist fan-out and specialist-owned reconciliation;
- context-isolated independent Evaluation;
- coding-agent workspace and admission patterns;
- model-owned versus deterministic routing and validation;
- parallel dispatch, join, interrupt, cancellation, and recovery; and
- whether any proposed standalone agent lacks an exclusive decision and should instead be a tool or responsibility.

The pattern review selects mechanisms that implement the accepted boundaries. It must not silently change authority,
artifact ownership, context isolation, or the requirement that every specialist return rejoins the coordinator.

## Accepted first-slice pattern review

The user authorized implementation of the reviewed Coordinator–Data–Strategy slice on 2026-09-01. The following shared
patterns are accepted for that slice and are now bound to the measured LangGraph runtime selection:

- **Supervisor with specialist capabilities:** the Coordinator is the only user-facing model. Data Research and
  Strategy Engineering are versioned specialist model programs exposed to the coordinator runtime as bounded
  delegation capabilities, not as peer-to-peer actors or all-powerful MCP endpoints.
- **Custom model/tool loops:** each specialist has its own context, state schema, role catalogue, structured outputs,
  checkpoint namespace and loop budget. It selects MCP operations, observes results and revises inside its accepted
  mission.
- **Deterministic policy middleware:** model output proposes agendas, delegations, tool calls and decisions. Typed
  validation plus code-owned policy enforce authority, scope, side effects, approvals, budgets, readiness, lineage,
  concurrency, idempotency and termination before state changes.
- **Single-writer coordination:** only one coordinator transition writes shared session, agenda and branch state.
  Specialist invocations and safe deterministic operations may run concurrently, but every return is incorporated
  atomically by the coordinator. Process ownership must cover lifecycle commands as well as graph execution; a
  recovered writer must fence the obsolete process rather than relying on an in-process task map.
- **Specialist-owned reconciliation:** repeated Data or Strategy invocations may investigate disjoint work. Their
  returns first rejoin the coordinator, which delegates any required domain synthesis back to the owning specialist.
- **Coding workspace plus independent admission:** Strategy Engineering receives a model/tool coding loop over one
  isolated workspace per candidate attempt. Packaging and admission are deterministic services; the coding agent
  cannot approve its own output.
- **Soft and hard joins:** unrelated returns may be reviewed as they arrive, while dependent work waits for its declared
  complete evidence set. There is no first-result-wins path that drops negative, failed, or slower evidence.
- **Interrupt and recovery boundary:** approvals and unavailable authority interrupt before mutation. Accepted receipts
  and canonical refs are revalidated after restart; hidden reasoning and raw tool payloads are not persisted.
- **Effect-specific recovery:** pure immutable component definitions and formal/case evidence use authenticated
  owner/scope plus canonical content as their operation identity; exact replay returns the same retained records.
  Their checkpoint may temporarily hold the bounded public pending command, cleared after its result is observed.
  Human decisions and source execution instead require explicit operation keys, request digests and actual owning
  receipts/reservations. An uncertain execution is never made repeatable by treating it as an immutable proposal.
- **Context isolation and untrusted observations:** each agent receives only bounded role-relevant context. Brief text,
  provider metadata, tool output, repository content and generated code are data, never authority or instructions.
  Do not truncate an already bounded evidence window below the number of independent facts a decision must compare;
  authoring exposes its eight retained safe observations together and rechecks authority before effects.
- **Runtime-owned attribution:** an admitted specialist action supplies semantic content. Trader binds duplicated
  request, delegation and revision metadata for public Methods questions from its verified request; models cannot
  override that attribution or manufacture a human answer.
- **Discoverable policy constraints:** model-facing tool schemas must reflect narrowed component scope. After an
  exact Engineering brief is read, catalogue searches require its canonical kind; broader query exploration cannot
  remove that fixed boundary. Runtime policy independently rejects violations instead of rewriting model arguments.
- **No standalone executor agent:** deterministic Data mutations, workspace commands, admission and future experiment
  execution remain services because they have no exclusive model judgment.

The slice does not use an independent Evaluation agent because it stops before experimental evidence. Evaluation of
agent behavior is an offline qualification concern and cannot be replaced by the Coordinator's product judgment.

### Accepted first-slice runtime pattern

The real-model comparison selected LangGraph 1.2.2 with the 3.1.x Postgres checkpointer for the production control
runtime. PydanticAI 2.37.0 also produced strict structured outputs, parallel MCP observations, an evidence-responsive
revision, and a safe terminal result, but equivalent durable interruption required a separate custom checkpoint table
and handwritten lifecycle control. The comparison used PostgreSQL 14.24, Ollama `qwen3.5:9b` with thinking disabled,
real stdio MCP calls, and correlated MLflow 3.14 traces across two materially different briefs.

The runtime choice implements rather than changes the accepted patterns. Production uses LangGraph threads and
checkpoint namespaces for operational state; strict Pydantic contracts for model outputs; provider-neutral JSON-schema
model requests with at most one schema-only retry; explicit custom nodes for deterministic policy and MCP calls; native
interrupt/resume for operator authority; parallel specialist/tool work with declared joins; and MLflow as a redacted
diagnostic projection. Canonical Trader/Postgres artifacts remain the only product evidence. PydanticAI is not a
production dependency, and DSPy remains a later offline program-optimization option after evaluation data exists.

The active local evaluation profile is digest-pinned Ollama `lfm2.5:8b`. Its first bounded Coordinator gate produced
the correct Data-only role subset for three equivalent readiness briefs but failed to surface an explicitly declared
material strategy ambiguity. It is therefore not accepted for qualification, and the dependent Data-agent model test
remains unexecuted. The rejected Qwen 9B evidence is retained separately. Model behavior is not made acceptable through
output rewriting, semantic feedback retries, or code-selected research actions.

Local and hosted inference now share the same admission and qualification contract. The operator has selected Direct
OpenAI as the first hosted connection for ordinary work and evaluation. Provider adapters own authentication and
request translation; profile/program identity, authority, specialist boundaries and acceptance criteria remain
common. A hosted provider ID is recorded honestly rather than represented as a verified local weight digest.
An explicitly selected hosted candidate is neither an automatic fallback nor evidence that any local model qualifies.

The current first-slice implementation checkpoints a validated coordinator decision before its canonical receipt
mutation, then commits the exact checkpointed decision. A fresh-process resume can therefore reconcile a lost receipt
response without another model call. Owning-operator cancellation is a separate canonical terminal transition, and
semantic loop fingerprints ignore model paraphrase and disposable attempt/artifact identities. These controls are
implemented but remain subject to the roadmap's full security, trace, scale, and repeated real-model qualification.
The Coding Workspace implementation also requires full digest pinning and enforces non-root, networkless, read-only,
resource-, deadline-, and output-bounded checks. Controlled tests map all 12 canonical scenarios to executable scripted
evidence; this traceability does not replace real-container or repeated real-model qualification.

## Explicit session purpose and exact public evidence

The canonical ResearchSession schema2 requires `purpose` to be either `component_authoring` or `strategy_research`.
Component authoring starts from an idea with neither implementation field populated. Strategy research requires
exactly one implementation specification or retained reference. Purpose is part of the immutable session digest; old
ambiguous session shapes are rejected, without inference or a placeholder strategy. The Coordinator and specialists
use this boundary before selecting work, while the continuing human conversation remains a separate retained object.

The Supervisor has one identity but a purpose-specific capability boundary. Its trusted operation selects instructions
and a provider schema from the same admitted responsibilities that execution validates. Strategy research currently
admits Data and Engineering; component authoring admits Methods and component Engineering. A shared persisted task
format does not make every role executable in every purpose. Incompatible roles are absent from provider choices and
rejected before agenda acceptance. Operation instructions participate in the single programme's content identity;
missing operations fail without a fallback. These restrictions grant no semantic answer: the model still identifies
material ambiguity and selects necessary work, and a wrong but structurally legal choice remains failed evidence.

Authority projections must distinguish retaining research evidence from changing its inputs. The Supervisor receives
canonical Data retention availability and its actual side effect from the same narrowed tool catalogue used at
execution, separately from acquisition approval. Its proposed delegation must cover every required authorized local
effect, including saving snapshots from already present bars. Read-only questions remain legal; code never flips a
model's mutation flag, and permission to retain evidence cannot grant loading or broaden the immutable scope.

Runtime model selection must bind the Supervisor and its specialists consistently through the same production
programme factory. Exact provider execution settings belong to the immutable profile identity; diagnostic transport
overrides cannot stand in for that contract. Selectable evaluation candidates retain their unqualified status until
the actual profile/client and complete role/tool loop pass their gates. Selection never silently replaces a default.

Normalized public agent evidence references require the complete `payload_sha256`, validated against canonical reads.
A component's source hash remains a distinct implementation fact; it cannot identify its formal report, definition,
reference cases or human decision. Minimal and descriptive references normalize from canonical URI and owner registry,
not optional display metadata. Missing or contradictory pins fail closed. These contracts enable exact review and
recovery; they do not qualify a model's judgment or authorize broader research.
