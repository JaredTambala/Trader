# Agent Designs

Use this workbook to decide what an agent is designed to do. The [design review register](#design-review-register) identifies each charter and its acceptance state. For a running session, check [Product State](../docs/product_state.md#agent-state), the [implemented role policy](../src/trader_agents/docs/roles_and_authority.md) and the [qualification evidence](../src/trader_agents/docs/qualification.md) before relying on that design.

This is the canonical working record for the architecture of Trader's target model-backed agents. It carries accepted
boundaries and pending decisions across review, implementation, and qualification, preventing the target from
collapsing back into a list of responsibilities. An agent is ready for charter acceptance only when every field in the
standard record has been reviewed. Acceptance here is a planning decision, not an implementation or qualification
claim. Starting implementation requires a separately authorised work item.

The overall control-plane direction remains in
[Agentic Research Orchestration Redesign](agentic_orchestration_redesign.md); capability status and dependencies remain
available as migration context in [Research Capability Roadmap](research_capability_roadmap.md). Live work assignment,
priority, dependency, and delivery progress are maintained in Notion's
[Trader Development Roadmap](https://app.notion.com/p/d1453b7a4da6468babead2a5cda7ef84) and
[Trader Work Items](https://app.notion.com/p/31131085ffc54c329f25445843e9ac52). Architecture and design decisions remain
authoritative in this workbook and its owning records.

## Research agent responsibilities

Product Owner decision, 1 December 2026. **Research Coordinator** is the single agent the researcher speaks with.
The Console currently calls it *Research Supervisor*. The registered *Quant Research Supervisor Agent* owns
deterministic workflow tools. Its identity in tool records and receipts does not confer a second conversational role.

| Research question | Who decides and what is handed on |
| --- | --- |
| What does a source establish? | The Coordinator searches the approved document collection and opens the cited passage. Optional Knowledge Research investigates difficult, conflicting or multi-source questions. The researcher can inspect the source version, equation, context and unresolved choices. |
| How is a signal measured, and does it predict the specified outcome? | Quantitative Methods defines the calculation and its reference cases, then proposes a prospective efficacy study when requested. Data Research qualifies the point-in-time observations. Strategy Engineering builds the accepted definition. Independent checks establish conformance. The approved study yields separate scientific evidence. |
| How should positions be sized? | Methods defines the allocation rule and designs the comparison using the same dated forecasts, starting portfolio and constraints. Engineering implements the accepted rule. The study records target positions and cash, and identifies which cost or execution assumptions support any economic claim. |
| What did the composed strategy actually do? | The Coordinator binds the chosen component, data, timing, risk and cost versions to the approved baseline and requests a deterministic backtest. Orders, fills, holdings and costs explain the result. |
| Does it hold up through time or under stress? | Robustness & Walk-Forward proposes the challenges, selection windows, tuning rules and evidence limits. Approved jobs return all folds, failures and combined out-of-sample results. The specialist interprets sensitivity. Independent evaluation assesses what the complete evidence supports, and the researcher decides what to retain, revise or reject. |

The research question and **versioned experiment protocol** are durable artifacts. Methods owns signal and allocation
study design. Hypothesis formation belongs to the researcher, Coordinator and Methods. The earlier standalone
[Experiment Design proposal](agent_designs/experiment_design.md) is historical. Retain its safeguards in the
[Methods study procedure](agent_designs/quantitative_methods.md#designing-signal-and-allocation-studies).
ML expertise applies when the question involves fitted models. The Evaluation charter remains provisional.

A researcher can stop after adopting a checked component. A subsequent study consumes that exact definition and
implementation alongside the qualified data. The Coordinator carries each accepted artifact into the next handoff
and preserves prior results when an assumption changes. Use this map for design work and the
[package authority reference](../src/trader_agents/docs/roles_and_authority.md) for current runtime identities.

## How shared decisions apply to component authoring

For a deployable signal, Methods specifies the calculation on completed bars. The researcher accepts the exact meaning and authorizes bounded work. Engineering receives the installed core declarations and caller source, implements a concrete `Signal` and returns evidence from the actual caller. Existing indicators are optional building blocks.

A researcher may propose meaning and Python together. Engineering receives the pinned Python as a starting
candidate only under a fresh grant for the successor. Local previews and checks do not grant authority.

Across delegations a correction carries forward the same accepted definition and independent cases. Engineering must verify the retained failure and the remaining allowance on that grant before constructing a successor. Passing the check leaves adoption to the researcher.

A worked numerical example can support a decision about meaning. It carries the exact definition and calculation choice through review. Engineering needs independent expected results and a separate human coding decision.

For component authoring, the Supervisor selects fields supported by an exact passage. The host owns the binding and Methods owns the semantic proposal. Disputed source values remain available for human review.

The component-authoring design review of 2026-11-17 adopts the
[minimal authoring path](../src/trader_agents/docs/architecture.md#minimal-component-authoring-path): models own
ambiguous research choices and implementation judgment; host code owns routine transitions, exact authority,
accounting and independent checks. Keep bounded active working context separate from durable evidence references.
Compare direct and supervised authoring on the same accepted brief before adding coordination machinery. A failed
run remains part of the evidence and budget; it does not authorize another trial or a broader architecture change.
Implementation briefs must also make the programming deliverable concrete: identify the public interfaces to inspect,
allow a suitable maintained-library adapter, and distinguish an empty file from substantive implementation. Source
locations guide MCP reads; they neither prescribe new mathematical meaning nor confer independent admission.

For an ordinary research question, the Coordinator can return a public conversational reply without invoking
a specialist. A completed research conclusion has its own evidence requirement. The
[conversation contract](agent_designs/research_coordinator.md#public-conversation-and-turn-contract) defines both outcomes.

Usable tool menus must reflect required evidence, not merely role membership: a component specialist first verifies
its accepted brief and current work record through MCP, then receives catalogue/build choices. Preserve actionable
public policy failures and stop equivalent redelegation after an unchanged prerequisite failure; a new task identity
must not reset the same blocked work. This uses the existing native loop and authority policy.

Evidence review distinguishes content verification from identity verification. The Supervisor's Data path consumes
bounded digest-verified manifest/quality findings transiently; canonical references and public decisions remain the
durable state. A specialist narrative or matching coverage count cannot replace measured integrity evidence.
Review receives the original admitted session and typed scope as well, so delegation cannot erase already-settled
requirements or turn them into new approval questions.

Model instructions must distinguish complete tool payloads from recovery projections by their actual fields.
An envelope called `summary` can carry complete evidence; its name alone must not trigger repeated recovery reads.
Keep full payloads transient and retain the existing loop guard when clarifying that distinction.

Publish model-facing command schemas for the choices the model actually owns. Bind verified custody and replay
identities in code before retaining an executable command, rejecting model-supplied substitutes. An authoring handoff
should retain exact semantic evidence and bounded source declarations while dropping superseded source excerpts;
metadata must never be mistaken for independent implementation validity.

Before Engineering writes a signal, Trader supplies the installed interface selected by the approved inputs and outputs. A passing calculation authorizes no claim about other callers.

For a checked numerical signal, Engineering can start fresh source after a catalogue comparison establishes that the compared implementation requires adaptation or authorship. The decision, source and subsequent independent report remain tied to the accepted revision and human grant.

A closed Engineering build with a sealed, compiled package can be checked by a distinct submission-only attempt under the same current human grant after a verified pre-dispatch deadline refusal. The original author and closed outcome stay attributable. The independent report belongs to the checker.

A specialist assignment may focus the work without copying the human brief. When the host already supplies that brief, a length-only rejection of the focus question can use the existing structural correction allowance.

Provider schemas must express conditional role requirements already enforced at admission. A semantic field
required for one specialist and forbidden for another belongs in explicit complete alternatives, not a nullable
field whose real requirement is hidden in a runtime validator. Never repair that mismatch by rewriting a model choice.

Supervisor runtime decision, 18 November 2026 (Deep Agents).

The approved Supervisor target uses one Deep Agents parent for component conversations and existing research
briefs. Specialists retain their own model/tool loops. Trader authenticates each delegation, accounts for every
model request and checks the evidence before a human can adopt the result. The
[Supervisor design](agent_designs/research_coordinator.md#deep-agents-supervisor) defines the cutover, the first
on-demand skill and the later cross-conversation memory boundary.

Keep procedural guidance available on demand. A Supervisor skill can help a researcher clarify missing data or
timing while reviewing a definition. Its reviewed version belongs to the agent programme. The accepted answer
belongs to the component and must be available directly to the specialist implementing it.

The native loop keeps one executable command per grant. For a bounded batch of ordinary proposals it validates all names and input shapes, then considers only the first for sealing and funding. A denied first choice leaves no other candidate to dispatch. Later work needs a new decision after observation. See the [runtime explanation](../src/trader_agents/docs/model_runtime.md#multiple-tool-proposals-in-one-response) for the exact bounds and recovery consequence.

Component-authoring delegation exposes the domain task schema directly to the model. The host owns the translation
from an admitted task and its grant to the framework's specialist dispatch arguments.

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
| [Knowledge Research Agent](agent_designs/knowledge_research.md) | optional deep-investigation boundary accepted | deferred detailed worker record | benefit must be demonstrated | Supervisor owns research intent and ordinary retrieval. Deep research is an optional bounded delegation, not a mandatory authoring stage or M1 dependency. |
| [Quantitative Methods Agent](agent_designs/quantitative_methods.md) | accepted | component authoring reviewed; signal and allocation study design assigned | component path reviewed | Owns the mathematical definition, reference cases and prospective component studies. The implementation evidence distinguishes the available authoring path from the study-design target. |
| [Strategy Engineering Agent](agent_designs/strategy_engineering.md) | accepted | accepted for first slice and authorized pure-component authoring | accepted for bounded model/tool implementation; extended qualification pending | Reusable component authoring/admission, canonical meaning projection, independent cases and exact human decisions reviewed on 2026-11-15. Extended runtime delivery remains separately verified. |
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

### Supervisor-led knowledge and component definitions

The 2026-11-18 user-approved design makes the Supervisor responsible for the research conversation, framing the
question, bounded knowledge retrieval through MCP, interpreting findings and presenting a proposed definition for
human review. It may delegate an extended source investigation when isolation or expertise justifies the additional
calls. A knowledge worker returns cited findings, conflicts, gaps and measured usage; it neither approves component
meaning nor becomes a required stage. Its context is the bounded question and relevant decisions, not the complete
conversation. A cheaper worker model is an evaluation option, not an assumed saving or capability guarantee.

Signals (including composites) and capital allocation methods own their versioned definitions. Supporting claims,
source references, human decisions, implementation briefs and check results attach to the selected component
revision. No generic method card or separate research dossier must be published to author a component. Existing
method-card tools remain implemented capabilities; removing a mandatory workflow dependency does not delete them.
An optional deep-investigation report supports the component and never substitutes for its accepted definition.

Long-running continuity means preserving intent, accepted choices, open questions and evidence references. Each model
call receives the necessary exact definitions, relevant canonical vocabulary and interfaces, selected evidence and
current working state. Retrieval scores and summaries are not authority. Missing source support stays explicit;
operator choices and Trader proposals must not be relabelled as sourced facts. Material definition changes return
to the human, create a successor and invalidate affected work. Human acceptance, numerical validation, implementation
admission and scientific evaluation remain distinct decisions.

The Supervisor selects the book readings used in a proposal and owns the evidence notes in its Methods assignment. Bookmarks identify research context. Field support requires a verified assertion. Trader preserves them when saving the
component. A verified Methods rejection returns to the Supervisor for an explanation in the same turn.

The scoped Supervisor tools retrieve evidence from already approved, indexed sources. M1 also requires context selection
and viable hard-cap accounting. It excludes autonomous source acquisition, textbook parsing, a separate
Knowledge Research runtime or broad model comparisons. M1 still requires actual specialist authoring, independent
checks, recovery/reopening and the complete Console acceptance journey. Notion owns task sequencing and status.

Model instructions must teach the agent how to do its job in plain English. Explain purpose, supplied information,
work in order, decisions, checks, return conditions and when to ask or stop. Explain technical names at the point
where they help the agent act; do not substitute internal vocabulary or accumulated failure warnings for a coherent
procedure. Clarity and explanatory completeness take precedence over brevity. Review the system instruction and
selected operation together with a real assembled request. Both instruction texts belong to the versioned programme;
context and runtime enforcement remain separate. Resolve known accepted-brief and work-record reads through the
existing accounted MCP tool path before asking Engineering for judgment. Supply its outcome, evidence and legitimate
stop conditions explicitly. Preserve genuine semantic questions and observed failures; unperformed authorised work
is not a blocker. Revised wording needs fresh affected behavioural evidence.

Begin with the domain and overall goal: Trader helps research signals and portfolio strategies for systematic
trading. Explain how market observations, signal hypotheses and combinations, capital-allocation methods,
strategy composition and historical tests contribute to an evidence-led decision. Do not assume a model knows
what Trader is from a role title. Each role receives this shared orientation in its actual system prompt.
Use the canonical [agent glossary](../src/trader_agents/docs/glossary.md) as the vocabulary authority.
Select verbatim paragraphs needed by a role, including all definitions needed to read its assignment; do not maintain
independent copies. Component Engineering and Methods select their relevant vocabulary; the Supervisor uses an
operation-specific selection for component authoring while its broader strategy operations retain the complete vocabulary. It defines named research concepts, their
relationships, and overloaded terms such as a signal rule and a signal observation. Define new named concepts
before using them in an instruction. Keep task-specific formulas, parameters and assumptions explicit choices
in the research workflow. Glossary changes revise each affected program version and digest and require fresh
affected model evidence. The glossary does not change role authority, tool access or schemas.
Explain MCP as an execution interface: request real operations and reason from their returned results. Supervisor
capability context must use the MCP-owned catalogue and actual registration discovery, with role, phase and approval
limits explicit. A descriptive overview grants no additional execution authority.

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
  Component authoring reserves its prepared Coordinator review and permitted structural repair, then delegates
  the admitted remainder. The input bound includes the actual native final declaration and the profile's enforced
  output allowance. Insufficient work-and-review capacity fails before specialist dispatch.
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

The runtime choice below describes the implemented baseline. The Product Owner's framework-reuse direction now
requires the generic model/tool machinery to be replaced through the boundary in
[Framework integration and replacement boundary](#framework-integration-and-replacement-boundary).
LangGraph remains the orchestration choice; selecting it did not establish that each custom mechanism was necessary.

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

### Framework integration and replacement boundary

Trader's purpose is systematic-trading research. Maintained frameworks should provide ordinary agent mechanics;
Trader extensions should express research and operational requirements that those frameworks cannot supply directly.
Prefer composition, middleware, tool wrappers and existing interfaces before subclasses. A retained custom mechanism
requires a named requirement and a demonstrated gap in the selected framework, not merely an existing implementation.
The replacement tranche is planned in [Trader Work Items](https://app.notion.com/p/41ae5fade83181c1aa40feace7951748).
That tracker owns sequencing, dependencies and delivery state; this section owns the target technical boundary.

| Current responsibility | Replacement target | Trader responsibility that remains |
| --- | --- | --- |
| Provider HTTP clients and JSON response plumbing in `model_runtime/client.py` and `structured.py` | Supported LangChain model integrations, structured output and standard tool-call messages | Explicit model selection, identity/configuration records, measured usage and bounded failure policy |
| Per-role JSON action interpretation and repeated model/tool loops | Framework agent loops inside LangGraph workflows/subgraphs | Role purpose, accepted research transitions, specialist attribution and public conclusions |
| MCP discovery, schema conversion and generic call/result plumbing | A supported pinned MCP-to-LangChain integration using the existing MCP server | Per-role tools, trusted caller attribution, scope, effect permissions and checked evidence envelopes |
| Manual scheduling and generic retry/recovery scaffolding | LangGraph routing, subgraphs, interrupts, checkpoints and configured failure policies | Conflict rules, no duplicate effects, exact human decisions and bounded resource ownership |
| Generic tracing and model/tool lifecycle events | Framework callbacks/events with a thin projection to Trader's existing public stream | Redaction, deliberate public explanations, usage reconciliation and artifact references |

#### Selected framework bindings

The replacement binds to `langchain==1.3.2`, `langchain-core==1.4.0`, `langgraph==1.2.2`,
`langgraph-checkpoint-postgres==3.1.0`, `langchain-openai==1.2.2`, `langchain-openrouter==0.2.3`,
`langchain-ollama==1.1.0`, `langchain-mcp-adapters==0.3.2` and `mcp==1.27.1`. These versions resolve together in
an isolated Python 3.12 environment. The implementation must lock the resolved transitive dependencies as well.
These are the implemented production bindings; their presence alone does not qualify model behavior.
The newer integrated beta MCP namespace requires a wider dependency upgrade, including an incompatible MCP major
version, and is not selected for this cutover.

The model factory takes an explicit admitted `ModelProfile` and a separate trusted credential and returns a native
LangChain `BaseChatModel`. It does not return a custom JSON client or accept ambient provider/model overrides.
Profiles pin the response strategy and provider route as well as model settings. `ChatOpenAI`, `ChatOpenRouter` and
`ChatOllama` own provider requests. Disable retries in both the adapter and underlying SDK: the selected OpenRouter
adapter's zero-retry setting alone leaves the SDK's retry policy active. A narrow response hook may verify identity,
usage or refusal fields omitted by an adapter; it must neither issue another request nor retain provider text.

A specialist delegation exposes only the fields that its selected role owns. For component authoring the Supervisor chooses a closed task shape with `task.role`, and Trader binds the accepted meaning for Engineering. A redundant restatement can use the Supervisor’s existing structural correction allowance before dispatch.

Each role is composed with `create_agent`, native framework tool calls and a typed final `structured_response`.
The old JSON `call_tool` action envelopes, schema-repair runner and per-role generic choice/dispatch loops are removed.
Use an explicit `ToolStrategy(..., handle_errors=False)` or `ProviderStrategy` from the admitted profile, followed by
domain validation. HY4's advertised endpoint supports automatic tool choice and native structured output but not
required/named tool choice. Live qualification found that two combined `ProviderStrategy` requests returned a premature
typed final without using MCP, while the same task and tool without the response schema selected the correct tool.
The revised candidate uses native `ToolStrategy` with an explicit automatic-choice profile. A narrow `ChatOpenRouter`
binding override substitutes `auto` for the framework's `any`/`required` choice only for that admitted mode; the framework
still owns tool messages, final-result schema validation and the loop. Trader rejects a missing choice, invalid whole-response shapes and mixed finals. A bounded ordinary batch follows the [native admission rule](../src/trader_agents/docs/model_runtime.md#multiple-tool-proposals-in-one-response).
This extension addresses a demonstrated provider capability limit and supplies no old protocol or provider fallback.
The former profile is not silently translated or treated as qualified. Actual combined
tool/structured-output behavior is a live qualification gate, not inferred from separate capability flags.

Nemotron's v3 profile also selects this existing automatic-choice binding. Small source-copy controls isolated
forced `required` and named-tool modes as the trigger for corrupted multiline arguments on its NVIDIA route;
automatic choice preserved the source through the actual framework client. This is a profile-level transport
decision, not a new agent protocol. Ordinary assistant text never becomes executable source, and successful source
delivery does not substitute for independent implementation admission or combined agent qualification.

The MCP binding owns one initialized SDK `ClientSession`, trusted host context and a host guard. The maintained
adapter converts actual discovered descriptors into `BaseTool` instances. Trader narrows their schemas and permissions
for the role and phase; model-supplied custody fields are rejected. A framework tool wrapper checks current authority,
binds trusted arguments and correlation, then invokes the adapter's real SDK operation. A raw-result interceptor
validates the Research envelope and returns a bounded `ToolMessage` with canonical evidence references. A descriptor
or server error cannot silently become a successful observation. Platform operations have no direct-service alternate.

#### Native state and recovery contract

The native agent graph owns model/tool routing and checkpoints. Trader supplies `AgentMiddleware` and a bounded
`AgentState` extension for authority, resource usage, one pending tool intent, canonical references and public outcomes.
Before-model and after-model hooks make reservation and exact-intent updates distinct durable graph steps. Model-call
middleware strips provider prose, hidden reasoning and unapproved metadata before a response can enter a checkpoint.
Tool-call middleware returns only a safe message and `Command` updates. No custom serializer, shadow agent runner or
second generic scheduler is introduced to reconstruct the framework loop.
Provider and tool exceptions must also be converted to bounded public errors before the framework can retain error
writes; sanitizing successful messages alone does not protect checkpoint privacy.

A parent delegating bounded work reserves the capacity to review the actual child result, including permitted
schema correction. Further discovery or another delegation consumes a separate share of the remaining allowance.
During authorized component execution, the Supervisor receives the specific Engineering handoff. The wider specialist operation catalogue remains available when planning research.

The protected final review receives the original authority and verified evidence even if a child stops for budget.
Verified completion of a component build also triggers that review, regardless of unused discovery budget.
Its implementation and validation report travel with the Supervisor's reply. A stopped definition assignment retains the verified partial output and its independent formal finding. A failed final review preserves the verified specialist finding alongside the review error.
Review the accepted deliverable and retain each attempt's own outcome. An earlier failed build is covered by a
verified result for the same work; other outstanding deliverables still require evidence.
A verified terminal Engineering blocker ends delegation for that turn. The review carries the first public cause even when the final model reply is invalid. Engineering compares a sole catalogue version through MCP before choosing reuse, adaptation or authorship.
The Supervisor reviews the result with its reserved capacity.

After an acknowledged public read, a role can retain one native assistant call and matching tool result in the
framework message channel. The call carries the exact approved model-facing arguments. At the next provider request,
middleware moves the current observation into that result only when it matches the retained projection. Older
observations and source-bearing, mutating or host-augmented operations use the role's existing public context.
Reopening the message pair draws on retained evidence and does not launch the completed operation.

One model-selected tool command is admitted per role turn initially. Its validated public arguments and stable effect
identity are checkpointed before dispatch. A fresh process treats an outstanding reservation as charged, rechecks
authority and reconciles the same effect. A new dispatch allowance is durably reserved before any additional request;
the framework can route directly to tools without another model choice. Immutable semantic writes may be repeated
only under their existing content-addressed idempotency contract. Source execution requires its existing canonical
operation receipt; an unknown outcome remains uncertain rather than being retried as a fresh execution.

Generated source and large raw tool content remain outside graph state. Source-bearing native calls use an opaque
host handle and content hash in persisted intent; the tool wrapper resolves the transient bytes for the original
dispatch. Reopening must consult a scoped Coding Workspace write-status operation before acting on a missing handle.
The Coding service owns the write journal. Its host-only `coding_get_candidate_write_status` MCP operation checks
the exact owner, workspace, operation, path and hash without returning source or promoting journal state. Engineering
reconciles through that read contract, or stops explicitly on an unresolved write; it cannot replay unknown source bytes.
Public conversation history and immutable source packages remain canonical service artifacts.

An isolated asynchronous `create_agent` proof on these exact versions exercises a lost acknowledgement, a fresh
graph/middleware instance, charged redispatch of one immutable effect and a structured final result. Its in-memory
checkpoints and pending writes contain neither provider-reasoning nor raw-tool sentinels. A separate actual SDK/MCP
proof checks narrowed schemas, trusted scope and diagnostic metadata, denied scope forgery, successful/error envelopes
and safe native tool-result persistence. These establish API feasibility. Real PostgreSQL, fresh-process source recovery
and actual HY4 behavior remain required implementation gates.

The independent component reference manifest and existing domain scenario fixtures are frozen before replacement.
Internal transport fixtures change with the native protocol; expected mathematics, human authority and observable
failure guarantees do not. New foundations may be prepared while their old callers are being removed, but the completed
cutover offers no runtime switch or compatibility adapter back to the retired path. Every removed mechanism and every
retained domain extension must be accounted for before completion.

The target interaction is: human turn -> Supervisor agent -> selected specialist agent -> real MCP operation ->
observation -> next specialist decision -> Supervisor evidence review -> human next decision. Specialist agents can
be exposed as Supervisor tools or subgraphs using supported framework composition. Actual platform operations remain
MCP calls; adapting them into framework tools must not introduce a second direct-service execution path.

The [LangChain agent API](https://docs.langchain.com/oss/python/langchain/agents) provides the model/tool loop and
middleware extension points. [Structured output](https://docs.langchain.com/oss/python/langchain/structured-output)
provides schema-bound final responses. [MCP integration](https://docs.langchain.com/oss/python/langchain/mcp) adapts
discovered server tools for agent use. The current integrated MCP namespace is marked beta; the dependency-binding
decision must select and test an appropriate pinned integration rather than assume the newest interface is required.
These capabilities support the target direction; they do not prove compatibility with Trader's exact requirements.

A follow-up clarification carries the opening idea and the earlier public answers on its own reply chain. Final meaning review binds every verified Methods attempt to the single pending proposal and leaves acceptance to the researcher. Trader attaches the answers with their original event identities. External field rules require a verified source read.
A fresh proposal starts its own context even when the researcher continues in the same conversation.

The first reference implementation must carry one real Supervisor–Methods conversation through clarification,
definition retention, independent formal cases and human review. It must then reopen after a fresh process and prove
that a lost acknowledgement causes reconciliation of the same operation, not a duplicate write. No implementation
may invent a successful definition, numerical case, specialist return or human decision to make this proof pass.
The existing numerical oracle and domain-level acceptance scenarios remain unchanged. Tests coupled solely to the
retired JSON action protocol must be replaced with equivalent observable guarantees, not retained as compatibility.

The replacement preserves immutable research artifacts, public conversations, human decision receipts and Library
items. Framework execution state is disposable operational machinery with its own version. Before cutover, settle
or explicitly terminate active old-runtime attempts and reconcile uncertain effects. Preserve their public outcomes;
do not silently translate old graph checkpoints, resume them through new code or retain a fallback runtime.
Historic product evidence must remain readable without executing its obsolete agent programme.

Framework persistence must retain enough bounded state to recover tool calls while excluding private reasoning,
credentials, raw provider transcripts and unbounded source/tool payloads. External writes still need idempotent
operation identities: framework replay cannot establish whether an unacknowledged remote effect committed. Budget,
permission and evidence guards should live at framework extension points and the existing MCP/service boundary,
with no second scheduler, message protocol or agent runner hidden inside a wrapper.

Qualification first proves deterministic framework/MCP integration, then the exact Tencent HY4 Flash profile through
real tool calls. Freeze model configuration, prompts, tools, dependencies and the independent oracle for each stage.
Record every physical request, latency, input/output/reasoning usage, provider-reported cost and public failure reason.
Stop at a failed gate; retries, budget increases and model substitution are explicit new decisions. Passing the
Supervisor's choice questions alone does not qualify specialist execution, recovery or the Console journey.

Each migrated path removes its superseded generic implementation and updates callers, fixtures, documentation and
examples together. The final deletion review must account for every custom runner, provider adapter, tool dispatcher,
schema-repair loop, state projection and legacy dependency as removed, framework-backed or a justified thin domain
extension. A parallel production stack or permanent compatibility layer is not an accepted outcome.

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

Native tool proposals and executed effects are distinct. A response may contain up to eight ordinary proposals;
validate all names/schemas and admit only the first through the existing singleton command path. Never choose a
later proposal after first-call authority rejection. Omitted calls are not queued, charged or persisted, and the model
is told to reconsider them after the actual observation. Mixed finals and malformed batches fail before effects.
This policy preserves per-command recovery and avoids shared-state races in native parallel ToolNode execution.

Stage-specific tool availability must be explained in the model's instructions and transition-tool description.
A gated tool is not an absent platform capability: name the available transition and the evidence needed to take it.
Keep the transition a validated model choice. For component authoring, Engineering decides when the candidate is ready.
The host then follows the declared check, package and independent admission sequence. Each effect retains its own
authority check, resource allowance and recovery identity.

Infrastructure failure is distinct from candidate failure: an unavailable isolated check stops further model work
and same-turn redelegation until infrastructure is restored. Context should retain accepted meaning and current
evidence while releasing older construction excerpts after a complete source write; an explicit new read remains
available. Efficiency is measured against independently accepted output, not low per-call pricing.
