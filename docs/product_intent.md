# Trader Product Intent

## Accepted product direction

On 10 December 2026 Jared accepted Trader’s vision as a quantitative research and live algorithmic trading platform. The intended user is a mathematically trained researcher who works in code, can call on agents, and decides what a result justifies. [Accepted product vision](https://app.notion.com/p/432e5fade83181db8348f4d6b556bbb5) · [Functional requirements draft](https://app.notion.com/p/432e5fade83181b9b2b1f8b7714707e2)

- **Exploration can start with a file and end with a chart.** In a local code workspace the researcher can create notebooks, import data and combine it with Trader observations. When an analysis becomes a study finding, retain the hypothesis, data vintage, universe, method and executable analysis so someone else can reproduce and challenge it. Negative findings have the same place in the record.
- **Signals, allocation and eligibility define a strategy.** A signal has declared inputs, a lookback, an output and worked cases. Its predictive value is a separate scientific question. A researcher can apply a strategy to another eligible universe or period, train or import a fitted model, and challenge a frozen choice using later data, costs and other perturbations. The Console, Python and role-scoped agent tools give different ways to inspect the work.
- **The researcher owns scientific judgment and the decision to commit capital.** A Coordinator can delegate hypotheses, experiments, implementation and independent challenges to specialists. A paper deployment provides forward evidence before the end user explicitly approves funded trading. Each deployment has one strategy portfolio at one brokerage. Once authorised, the engine adjusts orders toward the risk-adjusted target and books broker-reported fills. Paper and funded instances should be comparable against each other and the original research.

[Product State](product_state.md) records which parts have implementation and verification evidence. The [system architecture](system_architecture.md) identifies who owns research records, account decisions and broker actions.

## Earlier intent and dated evidence

The [2 October vision](#human-authored-vision) preserves Jared’s own words. The assistant drafted the [candidate journeys](#candidate-user-journeys) and requirements as an interpretation for review. The [original Notion intent draft](https://app.notion.com/p/3ede5fad-e831-815a-a559-e89534eefe62) predates the [14 November workbench requirements and audit](#dialogic-research-workbench-requirements-and-audit-14-november-2026). The repository retains that audit and subsequent decisions with their original identifiers, evidence and scope. Read their implementation statements at the dates given.

## Research decisions across the workbench

The Product Owner accepted the [research agent responsibilities](_plans/agent_designs.md#research-agent-responsibilities)
on 1 December 2026. The Research Coordinator guides one conversation from an idea or a question about stored data.
It can find a source in the document collection, show the passage and ask Knowledge Research to investigate a difficult
or conflicting account. Quantitative Methods translates the supported rule and the researcher's choices into a
definition. Engineering implements the accepted revision. A passing independent check establishes what the code does.

The researcher can then ask Methods for a prospective study. For a signal, the study tests a specified outcome
on qualified point-in-time data. For allocation, it compares position-sizing policies on the same forecast sequence.
For a composed strategy, the Coordinator requests the approved baseline backtest. Robustness & Walk-Forward plans
longitudinal tests and challenges and returns the complete results for independent assessment. Each handoff retains
the source, definition, implementation, data, protocol and result versions relevant to the decision.
Earlier dated audits in this document retain their original runtime and delivery evidence.

## Supervisor-led research and component definitions — 18 November 2026

Jared approved a design in which the Supervisor leads the research conversation and can retrieve bounded evidence
directly through MCP. A separate deep-research worker is optional for substantial investigations; it is not a mandatory
stage between an idea and a definition. The Supervisor retains the user's intention and decisions, discusses findings
and uncertainty, and presents the proposed signal/composite or capital allocation method for review.

The definition is part of that component. Its review shows purpose, calculation, inputs/outputs, timing, missing-data
behaviour, material assumptions and the origin of those rules. The user accepts, rejects or requests a revision of
that exact proposal. Supporting passages and conflicts remain inspectable in the component's evidence view, with
progressive detail rather than technical IDs and citations overwhelming the main flow. No separate generic method-card
or dossier approval is required. A new material rule needs a successor definition and renewed human acceptance.

Definitions, implementation checks and predictive/economic conclusions remain distinct. Accepting the definition does
not imply that generated code conforms or that a signal or strategy works. The existing independent checks, evaluation
boundaries and permissions remain in force. These requirements apply to original ideas as well as source-supported
ones; momentum and reversal are examples used for qualification, not the product's limits.

M1 adds bounded retrieval from an approved indexed corpus, appropriate per-call context and viable hard-cap accounting
to the existing author/inspect/accept/reject/retain/reopen journey. It does not require autonomous acquisition, textbook
parsing or a separate deep-research runtime. Actual specialist authoring, recovery and the complete Console walkthrough
still determine M1 completion. The canonical architecture is in
[research-backed implementation](_plans/agentic_orchestration_redesign.md#research-backed-implementation-architecture);
the [programme](https://app.notion.com/p/405e5fade83181059dd2e1fa36f2c65c) owns delivery sequencing. This revision changes
design and planning only; implemented capability remains recorded in Product State.

## Accepted equity research programme

On 15 October 2026, Jared designated **Trader Equity Research Programme and Experiment Models**, dated
14 October 2026, as the source of truth for the research capability Trader must support. The source file is
`Trader_Equity_Research_Programme_and_Experiment_Models.docx`, SHA-256
`ab66863c60f324cc19cf36ea159d9cad00b37076741cb107f7a12e60a9d389c8`.
This is explicit requirements authority for the bounded equity programme below. It does not retroactively accept
every interpretation in the older general product-intent draft, qualify an implementation, or establish the proposed
experiments' profitability. Proposed parameters remain research choices to freeze before scoring, not fitted optima.
The [equity programme initiative](https://app.notion.com/p/3fae5fade83181ddad5efb16318a3f32) owns the detailed delivery
plan, atomic work, dependencies and acceptance progress; this section records the product outcome and scope.

The purpose is to accelerate research from an idea to an inspectable strategy and risk policy, executable experiments,
meaningful challenges and an evidence-based decision. Agent identities, MCP adapters and typed contracts support that
cycle; their completion is not a substitute for a researcher completing it through the Console.

### Scope and experiment priorities

The initial programme concerns US equities and equity ETFs. A declared fixed cohort is acceptable with conclusions
limited to that cohort. A market-wide claim requires point-in-time universe and eligibility evidence; present-day
survivors cannot stand in for the historical opportunity set. Crypto, derivatives carry, market making, order-book
strategies and broad cross-asset allocation are outside this initial programme. Useful existing capabilities remain
available within their own qualified boundaries.

| Experiment | Product role and scope |
| --- | --- |
| E1 — Equity session momentum | First small literature-based study when suitable minute history is available; separate the paper-association label from the delayed executable policy. |
| E2 — Single asset continuation | First small study if E1 data are unavailable; fixed directional rules and lagged risk scaling, with exposure-matched passive comparisons. |
| E3 — Conditional shock response | Separate later event study; a trading policy requires its own frozen extension. |
| E4 — Portfolio of pairs | Conditional interpretable comparison after pair formation, borrow assumptions, overlapping-leg netting and shared-account economics are supported. |
| E5 — Factor residual statistical arbitrage | Primary multi-asset research case: market-residual forecasts with one sector-factor alternative, initially using a transparent constrained score allocation. |
| E6 — Portfolio allocation and estimation | Supply the simple allocation baseline for E5, then compare allocators using the same frozen forecast stream, including cost-aware allocation. The long-only covariance-estimation study is a distinct comparison. |
| E7 — Cross sectional momentum | Separate later portfolio hypothesis using the same cohort where appropriate; complete its own forecast and portfolio conclusion before combination. |
| E8 — Dynamic allocation with signal decay | Gated later extension after a completed static E6 comparison and evidence about signal decay. |
| E9 — Protocol-driven validation | Platform demonstration showing how one research protocol expands a supplied strategy into reproducible baseline, walk-forward, robustness, holdout, and review work. |

Completing the eight substantive research examples is not a first-release requirement. E9 supplies the reusable
validation process those examples can consume. The first substantive portfolio outcome is E5
with simple allocation, followed by the fixed-forecast E6 comparison. A small E1 or E2 case first establishes that the
complete research workflow is usable; E4 adds a conditional comparison without silently expanding the release gate.

### Platform readiness before experiment development

The agreed delivery order first qualifies the shared platform improvements needed across E1–E8. The
[platform readiness initiative](https://app.notion.com/p/3fae5fade831815b9abdfc5e4f4a8339) maps each improvement to
the experiments it supports, its user value, dependencies and required documentation. This includes identifiable
session/action data, information availability, executable timing, shared-account economics, executable-label inputs
and replay of supplied forecasts. Existing strategy, risk and prediction interfaces are the starting point.

Completion means a researcher can implement the programme's models against documented, tested platform behaviour.
Small known-answer consumers must exercise the public interfaces and real persistence; they do not stand in for
fitted research models or successful experiments. Suitable historical data remains a separate, per-study gate.
The subsequent experiment-development work includes the rules, regressions, covariance estimates, allocators,
study methodology and scientific evaluation. That work is central to the learning and research purpose of Trader.
The complete Console journey remains a distinct product acceptance requirement.

Each platform improvement includes its owning reference, executable examples, changed tutorial and architecture
sections in its acceptance. Documentation must describe what the implementation actually supports when the item is
closed; a later documentation cleanup is not the completion path. Notion owns the task inventory and sequencing.

### Common research requirements

- **Identifiable data and information timing:** retain feed, extraction, content identity, stable instrument identity,
  adjustment and corporate-action conventions, coverage and quality findings. Use the New York exchange calendar with
  UTC storage, explicit session mapping, early closes, partial hours and separate overnight treatment. Forecasts retain
  observation cutoff, availability, execution reference and horizon; labels exclude returns earned before entry.
- **Executable accounting:** distinguish total-return modelling series from executable prices, share adjustments and
  cash distributions. All signals and pairs share one account. Net security orders while retaining signal attribution;
  show cash, signed positions, NAV, gross/net exposure, costs, borrowing, financing and terminal liquidation. Missing or
  stale prices block new fills. A complete-basket simulation assumption must not be presented as a broker guarantee.
- **Fair comparisons:** freeze the null, universe, chronology, variants, primary statistic, costs and timing before
  scoring. Hold allocation fixed when comparing signals, forecasts fixed when comparing allocators, and the selected
  policy fixed for cost/timing sensitivities. Expose rejected and infeasible decisions instead of inventing positions.
- **Time-respecting evaluation:** separate development, validation and frozen final periods; exclude labels crossing
  evaluation boundaries while allowing legitimate historical warm-up. Retain all attempted configurations and failed
  studies. Distinguish updating a predeclared estimator from selecting among procedures using evaluation outcomes.
- **Meaningful challenges and interpretation:** run relevant cost, timing, parameter, concentration and estimation
  sensitivity experiments; use daily portfolio observations and dependence-aware uncertainty for the stated claim.
  Forecast diagnostics and portfolio economics are separate evidence. Record insufficient data and modelling limits
  explicitly. A well-supported negative conclusion is a successful research outcome.

Exact symbols, dates, feed, minute availability, session construction, corporate actions, short eligibility, cost base
case, capital and margin assumptions remain choices to resolve from the data audit before executing a study. Their
absence must be visible; a silent default is not an accepted experiment decision. The programme proposes a small
declared research budget rather than a Cartesian search over every setting.

### User acceptance of the programme

Jared can start from an idea and stored equity data, construct and edit the strategy and risk behaviour, inspect
representative cases and save a validated revision. He can freeze the study's inputs and comparisons, execute it,
inspect progress and failures, and follow actual forecasts through allocation constraints, net orders, fills and the
shared account. At least one nontrivial rebalance must explain why the final positions differ from the raw signals
and reconcile its costs and subsequent account return using computed evidence.

He can then run the declared robustness comparisons, inspect forecast quality and portfolio economics with their
uncertainty, record a supported reject/refine/continue decision, and reopen or reproduce the study. The workflow must
not require temporary execution scripts, seeded research approvals, handwritten artifact-lineage JSON or assistant-only
preparation. Researcher-authored Python modules and notebooks using supported APIs are first-class product inputs,
not prohibited preparation. A researcher may author strategy, feature, risk and allocator code in an IDE with qualified
scientific libraries; novel ideas must not require catalogue registration, an LLM or core-platform changes. Trader owns
bounded point-in-time inputs, validated outputs, reproducible code/environment identity and inspectable execution.
The Console must select and review those admitted revisions; it need not be the code editor. Rejection, economic unviability and unresolved evidence are legitimate conclusions. These acceptance
conditions describe the intended product; [Product State](product_state.md#equity-programme-qualification-boundary)
records what is currently available and what remains unqualified.

## Dialogic research workbench requirements and audit — 14 November 2026

This section consolidates the product discovery and interactive workbench reviewed with Jared in November 2026.
It defines the intended human behaviour and audits the current checkout against it. It supplements UJ-01–04 and
UJ-07–09 and the existing FR-01–14; it does not replace the accepted equity programme or change its experiment
priorities. The older dated audits below retain their historical scope. Notion remains authoritative for current
work status, dependencies and assignment.

The outcome is a researcher who can investigate an idea, author reusable signals and capital allocation methods,
compose a strategy, execute an explicitly bounded study, understand its results, and retain or reject the next
revision. A continuing conversation with the Research Coordinator supports those activities. A completed job is one
attempt inside that conversation, not the end of the research relationship.

The interaction prototypes are design evidence only. Their scripted replies, synthetic prices, local numerical
examples and browser storage do not establish agent behaviour, historical predictive value, production persistence
or deployment readiness. The latest discovery reference is `trader-research-loop.html`, following the earlier data,
signal, allocation, strategy and dialogue workbenches. Its local preview is not a supported production route.

### Product objects and their boundaries

| Object | Human purpose | Retained result |
| --- | --- | --- |
| Data scope | Decide which instruments, sources, observations and period answer the question | Exact saved selection, qualification and source identity |
| Research idea | State the question, mechanism, falsifier and intended next decision | Revisioned brief and explicit assumptions |
| Signal definition or composite | Specify how information becomes an interpretable signal | Reusable versioned definition/implementation, semantic contract and computed observations |
| Capital allocation method | Specify how permitted inputs and constraints become target allocations | Reusable versioned policy with declared input/output requirements and validation |
| Strategy | Compose the chosen signal and allocation versions with data, scheduling, risk and execution | Exact executable composition; later edits create a successor |
| Study and run | Freeze a question and execute its declared comparisons | Protocol, inputs, attempts, accounting and evidence, including incomplete outcomes |
| Research decision | Decide what to retain, reject, revise or investigate next | Human rationale linked to the precise item versions and supporting evidence |
| Conversation | Keep the investigation coherent across objects and attempts | Deliberately public turns, working context, decisions and links to bounded work |

A definition, its configured use, its implementation admission and a computed output sequence are distinct objects.
An allocator declares the input kinds it supports; it is not intrinsically married to whichever signal supplied its
worked example. The strategy pins the chosen versions together. A composite combines signals before allocation;
combining separately allocated portfolios is a different research question and must have its own declared semantics.

Technical validity, human adoption, scientific evidence and permitted research use are independent facts. Keeping a
definition does not manufacture a scientific verdict. Scoped exploratory use can retain an inconclusive or negative
finding. Approval to execute one bounded study is separate from adopting its components, and neither grants paper or
live trading authority.

### Functional requirements

The RW identifiers below are stable requirement references, not implementation checkpoint names. Each row states
observable acceptance behaviour; component tests alone cannot establish that the entire human journey is delivered.

| ID | Required behaviour | Acceptance example and failure behaviour |
| --- | --- | --- |
| RW-01 | Preserve distinct Data exploration, Signal research, Capital allocation, Strategy composition and Backtesting views in one working context. | Moving from a run to its allocator and source candle retains the exact object versions, scope and conversation; returning or refreshing restores that context. Changing an unrelated draft cannot retarget a historical result. |
| RW-02 | Explore market data through bounded OHLCV candlesticks, volume, instrument/timeframe/window selection and inspectable underlying observations. | Select an instrument within a cohort, pan through bars and inspect the decision's information cutoff. Empty, partial, stale and unavailable data remain distinct; chart preview coverage does not imply the whole scope is qualified. |
| RW-03 | Save, reopen, compare and reuse named data scopes with their source, adjustment, calendar, coverage and qualification identity. | A downstream study pins the saved selection and evidence. Changed or missing source evidence produces a visible blocker or new scope version rather than silently substituting current data. |
| RW-04 | Make every growing collection discoverable through bounded scrolling, filtering and pagination, with a consistent research Library. | Find scopes, signals/composites, allocation methods, strategies, runs, comparisons and revisions beyond the first loaded page. Include failed, rejected and superseded outcomes; search coverage and total/continuation state are explicit. Selection survives filtering, paging and reopening. |
| RW-05 | Capture and revise a falsifiable research idea before requiring an executable strategy. | Record the mechanism, subject/universe, data needs, outcome/horizon, baseline, falsifier, assumptions and intended decision. Material unknowns remain questions; the application does not invent a placeholder implementation to start dialogue. |
| RW-06 | Define reusable signals and composites with explicit component versions, transformations, direction, scale, universe, timing and combination rules. | Inspect each constituent and the combined score at one observation. Blend, veto/confirmation and conditional composition are different definitions. Incompatible meanings, cyclic dependencies or unsupported inputs block admission; a changed rule creates a new identity. |
| RW-07 | Distinguish conflicting, neutral, missing and stale signals, including component-level explanations. | Opposing valid signals may cancel according to the declared rule. A missing required component follows the frozen missing-input policy and never becomes zero, stale carry-forward, a smaller ranking universe or silently redistributed blend weight. |
| RW-08 | Support human or agent-assisted author/check/revise workflows for signals and allocation methods over bounded inputs. | Inspect representative expected/actual cases, failures, source/environment identity and independently produced validation. Both failed and passed revisions remain available. An IDE or supported Python API is a valid authoring entry; an LLM and browser code editor are not mandatory. |
| RW-09 | Evaluate predictive usefulness independently of the portfolio and compare components with their composite on declared common observations. | Freeze outcomes, baselines, partitions, candidate family, tests and meaningful-effect criteria. Report negative, unsupported, invalid and inconclusive findings with uncertainty and limitations; a profitable account curve cannot substitute for signal evidence. Multi-instrument claims require a suitable multi-instrument evaluation profile. |
| RW-10 | Preserve search history, fit/refit provenance, information availability and protected-data exposure across research revisions. | Record all submitted variants and inspected outcomes. A change after seeing results creates a declared successor; it cannot restore an already inspected period to untouched holdout status. Fitted components retain their training cutoff and fit identity. |
| RW-11 | Define capital allocation methods as reusable policies with explicit supported signal kinds and optional required holdings, risk, cost and constraint inputs. | A rank/score policy may intentionally consume signed preference scores. A return-based optimizer requires compatible calibrated return inputs and cannot silently interpret a score as expected return. Missing required inputs and unsupported units/horizons fail explicitly. |
| RW-12 | Validate and explain eligibility, selection, sizing, caps, cash, tie handling and unavailable/infeasible allocation outcomes. | Valid no-positive scores can produce an explicit cash target. An unavailable signal snapshot produces no allocation under the first research policy, stops the run incomplete and preserves the account. Empty targets must not accidentally express liquidation. |
| RW-13 | Compare allocation methods using the same retained signal sequence and declared common study inputs. | Pin the signal/data identity, period, capital, timing, risk mandate and costs; declare the allowed changes before execution. Compare exposure, cash, turnover and costs alongside returns. Failed/incompatible alternatives stay visible and are excluded with reasons. |
| RW-14 | Compose an exact strategy from selected signal/composite, allocator and data-scope versions plus scheduling, risk and execution policies. | Preflight catches semantic or coverage mismatch before submission. Reopening the strategy shows the chosen versions; accepting a newer component does not change an existing strategy or run automatically. |
| RW-15 | Separate information cutoff, availability, calculation lookback, predictive horizon, rebalance schedule and execution event. | Completed-close signals can use a declared next recorded session-open policy. Missing execution prices and missing signal inputs have explicit, separately enforced policies. Arbitrary latency values or future fill prices cannot stand in for valid decision-time information. |
| RW-16 | Freeze prospective study assumptions and bounded authority before execution. | The researcher can inspect exact inputs, dates, costs, benchmark, initial state, terminal treatment, scope and budgets. Routine work inside the agreed boundary can proceed; material scope changes require an explicit decision and new lineage. |
| RW-17 | Run studies with durable idempotent submission, progress, real cancellation and explicit recovery states. | Navigation does not interrupt execution. Stop requests distinguish requested, completed, stopped, partial and ambiguous outcomes. Refresh/restart reconnects to the same job and never silently replays a potentially accepted side effect. Stopping display polling is labelled separately. |
| RW-18 | Explain a result through producer-backed signal, allocation, risk, execution and account evidence. | For a selected decision, inspect component values → composite → eligibility/constraints → requested targets → approved orders → fills → actual holdings/cash. Explain no-trade and unavailable outcomes. Follow the same observation back to market bars without reconstructing causes from an equity curve. |
| RW-19 | Investigate disappointing results through bounded diagnostic proposals and controlled comparisons. | The Coordinator distinguishes input/implementation validity, predictive evidence, allocation behaviour and execution economics. Recorded fee attribution is labelled separately from a rerun under changed costs. Dissent and missing evidence remain visible; a proposed cause is not presented as established causality. |
| RW-20 | Retain human adoption, rejection and successor decisions over exact reusable-item versions, independently of scientific review and execution approval. | Inspect and accept the checked definition; later retain or reject a tested alternative with rationale. Old definitions, comparisons, failed checks and runs remain unchanged and reopenable. An agent cannot impersonate human acceptance or rewrite an independent verdict. |
| RW-21 | Converse directly with one user-facing Research Coordinator throughout the investigation, including after a bounded attempt finishes. | Start with an idea, propose changes, inspect outputs, ask a follow-up after completion and start another appropriately admitted attempt in the same public conversation. The existing interrupted-session resume operation is not treated as a general chat endpoint. |
| RW-22 | Ground each submitted turn in explicit selected-object/version context and distinguish explanation, proposal, execution and cancellation intents. | Asking “why cash?” while a run continues reads a bounded public snapshot or queues an explanation. A revision creates a separate draft/attempt. Changing the selected object after submission does not retarget the pending turn or create a second writer to the running session. |
| RW-23 | Delegate only materially necessary work through bounded specialist/tool responsibilities, preserving ownership and independent review. | The Coordinator can consume Data, Methods, Engineering, Robustness and independent evaluation outputs as available. Deterministic validation and backtesting remain services. Missing capability, exhausted budget or material ambiguity yields a concrete blocker/question, not a simulated success or altered specialist output. |
| RW-24 | Persist public conversation and research lineage independently from private operational checkpoints. | Reopen an accepted or rejected proposal, its checks, exact run/comparison and subsequent decision after application/worker restart. Retain deliberately public user/Coordinator exchanges and bounded summaries; do not persist hidden reasoning or indiscriminately copy provider messages/tool payloads into product state. |
| RW-25 | Apply authenticated ownership, scoped research-use admission and separate operational authority throughout the loop. | Reject another principal's mutations and agent-authored human approvals. Signal acceptance and research conclusions do not authorize broker mutation, live orders, halt clearing or operational reconciliation. Human UI and MCP callers consume the same deterministic services through their own authority boundaries. |
| RW-26 | Qualify the actual model/tool behaviour and complete user journey separately from mockups and deterministic tests. | A real admitted profile handles ambiguity, relevant specialist selection, missing/conflicting evidence, negative results, post-run follow-ups and stop/recovery. A real-data journey joins the selected scope, authored versions, study, results, decision and later reopen; unavailable historical data is a concrete qualification blocker. |
| RW-27 | Preserve the agreed workbench interaction language and accessible navigation across normal and failure states. | Dense readable dark surfaces, restrained containers, distinct typed object context, one clear primary action, bounded drilldown and technical identifiers on demand. Keyboard navigation, readable supporting text, narrow-screen reflow and table scrolling preserve essential actions without relying on hover. |

### Agentic interaction requirements

The agentic part is an explicit product capability: a researcher can discuss an idea, delegate bounded work, inspect
what was actually produced and steer the next decision. Conversation storage, a chat panel and callable tools are
necessary foundations; completion also requires model-directed planning, tool use, observation and revision throughout
that interaction. This section extends RW-08/16/19–26 and UI-05 with observable behaviour rather than a new agent identity.

The Research Coordinator remains the user-facing agent. Specialists retain their domain decisions and use bounded
tools; deterministic Trader services perform validation, calculation, execution, persistence and authority enforcement.
The user can work directly in the UI or through conversation against the same objects and command semantics. There is
no separate chat-owned strategy configuration that can drift from the workbench.

| ID | Agentic behaviour | Acceptance and failure behaviour |
| --- | --- | --- |
| AI-01 | Interpret a free-text research intention in the selected context and develop the brief with the researcher. | Resolve exact objects, prior decisions, intended output and material unknowns. Ask focused questions when a missing choice changes meaning or authority; challenge unsupported premises with evidence. Equivalent paraphrases do not require magic command phrases, and discussion alone does not silently launch an unapproved experiment. |
| AI-02 | Propose and maintain an actionable research agenda, including what can proceed autonomously. | Show the question, planned work, expected artifacts, limits and decision points in concise public form. A previously approved scope/budget covers routine permitted reads, checks and engineering repairs; approval is not requested for every tool call. Scope expansion, changed scientific choices and missing authority stop the affected action for a decision. |
| AI-03 | Select and use the specialist/tool capabilities necessary for the actual task. | The model chooses work, inspects returns and can change its next action. Data, Knowledge, Methods, Engineering, Robustness/WFO and independent Evaluation are used only where available and required; unavailable responsibility produces a concrete blocker. Specialist evidence and dissent rejoin the Coordinator. The Coordinator cannot bypass ownership by directly coding, calculating results or writing another role's verdict. |
| AI-04 | Turn an authorized idea or requested change into real inspectable candidate artifacts. | An engineering specialist can author or adapt a signal/composite or allocator through the admitted source/worker path. The workbench shows the resulting exact revision, semantic/source changes and provenance. A drafted suggestion is visibly different from a persisted candidate, admitted implementation or adopted item. |
| AI-05 | Run representative checks, diagnose implementation failures and repair within the accepted semantics and budget. | Actual worker results drive the next action. A failed cap/tie/missing-input case can lead to a new engineering revision and another check without hiding the failure. The agent may not change the expected oracle, missing-input policy or scientific meaning merely to make a test pass. Exhausted budget, repeated non-progress or unclear semantics produces a useful stopped/blocked return. |
| AI-06 | Carry out an approved study through real jobs and consume their actual outputs. | Resolve pinned scope/components/protocol and admit the exact execution through the authorized service. Follow durable job state and read canonical results before reporting success. Missing data, rejected preflight, failed/partial execution and absent evidence are reported as such. An unknown submit receipt is reconciled before retry, preventing duplicate execution. |
| AI-07 | Diagnose results and choose a justified next investigation instead of following a fixed happy-path script. | Distinguish data/implementation defects, predictive evidence, allocation behaviour and execution economics; request appropriate independent review. Explain claims using actual observations and limitations. A worse result, inconsistent comparison or dissent can change the plan or support rejection. Negative findings never trigger an unbounded search for a positive outcome or a rewritten verdict. |
| AI-08 | Preserve human control through concrete, version-bound proposals and decisions. | Show what will change, the relevant check/evidence and the affected version before adoption or material authorization. A human may explicitly decide through an authenticated control or a clearly resolved conversational instruction; the trusted command boundary binds actor, action and version. Model prose, imported content or a specialist saying “approved” cannot supply human authority. Acceptance of a definition does not imply approval of every future run. |
| AI-09 | Support steering, manual edits, concurrent explanation, interruption and later continuation. | A human edit or rejection invalidates a stale pending proposal; the next turn uses current selected context while earlier turns retain their pins. Asking a question during execution can use a bounded public snapshot or queue without cancelling work. A change creates another draft/attempt and never mutates the running one. Stop/restart preserves receipts, evidence and the ability to continue the same investigation without replay. |
| AI-10 | Make agent progress and completed work observable and qualify genuine model behaviour. | Present a concise public agenda, active specialist/operation, actionable blocker, produced artifact and next decision. These describe actual work, not generated progress theatre. Retain safe public decisions/receipts and exact model/program/tool identities for qualification; exclude hidden reasoning and raw private transcripts. Real-model, real-tool tests must vary phrasing and evidence and demonstrate corresponding action changes. Scripted replies and mocked tools are component-test aids, not product acceptance. |
| AI-11 | Use the actual specialist that owns each research decision and preserve its context boundary. | Data qualifies scope; Knowledge supplies source evidence; Methods formalizes semantics and proposes prospective signal and allocation studies; Engineering constructs candidates; Robustness/WFO challenges it; Evaluation assesses complete evidence independently. Select only required roles, reuse compatible accepted artifacts and expose an unavailable required role as a blocker. The Coordinator cannot impersonate a specialist or forward unrestricted chat/results into outcome-blind construction. |
| AI-12 | Let the human question specialists and resolve their material questions within the same conversation. | “Ask Methods why this input cannot be zero” delegates an exact, context-bound question. The answer is attributed and links its evidence. A specialist's clarification names the affected rule, alternatives and blocked work; the human answer binds the exact proposal/version. Unrelated permitted work can continue. Neither direct address nor specialist prose grants authority. |
| AI-13 | Integrate specialist progress, failures and asynchronous returns without losing evidence or overwriting human changes. | Show actual attributed activity, outputs and dissent in the working item. Independent work may proceed concurrently; required evidence joins cannot advance on partial/failed inputs. Late returns retain their original revision, duplicates do not repeat mutations, and cancellation/restart reconciles outstanding operations. The user remains in one conversation with expandable findings, not a collection of separate agent chats or raw traces. |

### Specialist responsibilities in the workbench

The [Coordinator integration target](_plans/agent_designs/research_coordinator.md#specialists-in-the-continuing-conversation)
defines the role matrix, delegation/return contract, human questions, event-driven continuation, joins and worked
momentum/reversal-to-allocator handoffs. These responsibilities serve all four research journeys. They are not a fixed
pipeline requiring every specialist for every question, and there is no new allocation or experiment-execution agent.

The mathematical and scientific boundaries are material to the experience. Opposing valid momentum/reversal scores
are combined by the accepted formula; a missing required score is a data/semantic problem, not zero. A candidate that
violates the formula returns to Engineering; an unresolved formula returns to Methods and human review. A negative
experiment returns to independent scientific assessment and a justified next decision. It must not become a coding
repair whose unstated objective is to produce a profitable backtest.

Two gaps are explicit proposals in the owning records: an
[operator-defined Methods entry](_plans/agent_designs/quantitative_methods.md#operator-defined-workbench-entry)
for original signal/allocation rules, distinct from the accepted source-dossier route; and
[Engineering admission for reusable components](_plans/agent_designs/strategy_engineering.md#proposed-reusable-component-authoring-extension).
Human-authored rules must not acquire fabricated source citations, and a broader implementation enum does not prove
independent authoring/admission support. Their detailed contracts and design acceptance remain prerequisites to use.

Only Data and Engineering are currently injected into the model-backed Coordinator. Knowledge/Methods, Experiment
Design, Robustness/WFO and Evaluation retain their pending charter or integration gates; ML remains parked. Current
legacy tool ownership is not a substitute for these target loops. TRD-54 retains Methods architecture review, with
TRD-69 owning the proposed entry/readiness contract;
TRD-695/688 own component/tool integration; TRD-709 owns Coordinator decisions and continuation; TRD-707 owns the
attributed public interaction; TRD-380 must prove the specialist-aware journey with actual models and services.

### Worked human–agent–Trader interaction

The following is an acceptance scenario for the momentum/reversal investigation. Replies depend on actual evidence;
the suggested actions below are conditional, not fixed dialogue to reproduce. The workflow must remain useful when an
idea fails or the user chooses a different direction.

| Researcher action | Coordinator and specialist behaviour | Trader behaviour and inspectable result |
| --- | --- | --- |
| “Investigate momentum combined with reversal on this scope.” | Resolve the selected scope and existing definitions; clarify a material missing horizon/combination choice, then propose bounded work and a falsifier. | Read real scope/catalogue evidence; retain the brief, explicit assumptions and proposal. No placeholder backtest is needed to talk. |
| Agree the signed-rank 60/40 definition and ask for a candidate. | Use the required quantitative/build contract and delegate an actual implementation; reuse an exact admitted component when it fits. | Persist the candidate/source revision and dependencies; show the same definition in Signal research and conversation. |
| “Check the conflict, tie and missing-signal cases.” | Request the actual checks, inspect failures and seek a bounded engineering repair where semantics are already settled. | Execute managed validation and retain expected/actual results and every revision. A failed check cannot be replaced by a reassuring message. |
| Accept the checked definition and request an allocation method. | Bind the selected signal as an example input, propose eligibility/caps/cash rules and delegate the reusable allocator definition/checks. | Record the human's exact adoption; preserve separate technical/scientific/use status. The allocator declares its supported inputs independently. |
| Approve a bounded comparison and ask the agent to run it. | Obtain the required protocol inputs/approval and invoke permitted execution; follow the resulting job and review canonical outputs. | Freeze scope, versions, costs, timing and budget; execute the real job and expose actual status/results. The agent does not request permission again for each mechanical step inside that authority. |
| While it runs: “Why might we hold cash?” | Explain from the pinned policy and available public evidence, distinguishing a rule-based expectation from results not yet produced. | Preserve the active job, public context and submitted pins; do not invent an observed cash series. |
| “The result disappoints me. Investigate why.” | Inspect relevant evidence, separate predictive and economic questions, delegate necessary review, and propose a discriminating next test with stated uncertainty. | Supply trace, coverage, comparison and account evidence. A missing required diagnostic is a blocker, not an excuse to assert a cause. |
| “Try proportional sizing, retaining the cap and the same signals.” | Create and check a successor; if authorized, run the controlled comparison on the same frozen sequence. Read both outcomes before recommending a next step. | Retain new definition/check/run/comparison artifacts and exact changed fields. A missing signal or worse result remains visible; prior runs stay intact. |
| Reject the proposal, edit a rule yourself, or ask to stop. | Acknowledge the exact decision, reconcile the changed context and revise or stop the agenda within authority. | Record the human decision/new revision or actual cancellation receipt; fence stale updates and keep partial/failed evidence. |
| Return later and ask a follow-up. | Reconstruct the public investigation and its unresolved questions from retained state; select the next useful work from the current evidence. | Reopen the same conversation and artifacts without silently restarting an old job or restoring consumed holdout data to untouched status. |

### Agentic implementation audit and build coverage

The discovery prototype's `dialogueSend` and `loopSend` functions match phrases and produce scripted replies/local
actions. They demonstrate interaction design only. In contrast, the actual
[Coordinator graph](https://github.com/JaredTambala/Trader/blob/main/src/trader_agents/coordination/coordinator.py) already has model-proposed agendas, bounded
delegation, canonical evidence verification, review decisions, receipts and loop controls. Its instantiated first slice
contains Data Research and Strategy Engineering, and the
[agent package README](_packages/trader_agents/README.md) explicitly records that the real model profile has not passed
the material-ambiguity gate. The gap is an operationally qualified conversational research loop over the broader
services, not the absence of all model-directed machinery.

The [runtime](https://github.com/JaredTambala/Trader/blob/main/src/trader_agents/application/runtime.py) still treats resume as an operator-interrupt operation over
one bounded session. Public conversation storage and UI alone do not extend that model loop into idea-first turns,
shared draft editing, author/check/repair, post-run diagnosis and further real execution. The target interaction
boundary is recorded in the [shared agent principles](_plans/agent_designs.md#shared-design-principles) and the
[Coordinator's dialogic target](_plans/agent_designs/research_coordinator.md#dialogic-research-interaction-target).
Those are target requirements; detailed contracts and model qualification remain implementation work.

| Work | Responsibility and completion evidence |
| --- | --- |
| [TRD-693](https://app.notion.com/p/418e5fade8318185a6d0c5eedbbdd801) | Durable public conversation/turn context and links to bounded attempts. Storage and lifecycle are necessary but do not themselves prove adaptive agent work. |
| [TRD-695](https://app.notion.com/p/418e5fade8318147b8bef4873bcb63a0) and [TRD-688](https://app.notion.com/p/409e5fade831819f8e8df82f7cce37ae) | Real managed component authoring/check/adoption services and governed tools/specialist integration over them. Preserve specialist ownership and actual receipts. |
| [TRD-709](https://app.notion.com/p/418e5fade83181158b2dcab519511b17) | Newly explicit model-controlled interaction: ground a turn, choose work, delegate, observe results, repair/revise/ask/conclude, and synchronize real artifacts with the workbench. Depends on TRD-693/695/688 and the first-slice TRD-5 model gate. |
| [TRD-707](https://app.notion.com/p/418e5fade83181be94c0ee7e2c60407e) | Present actual agenda/activity, proposals, changes, artifacts, decisions and recovery beside the working item. A chat transcript attached to fixed buttons does not satisfy the agentic acceptance contract. |
| [TRD-5](https://app.notion.com/p/3d0e5fade831818cb0eff844590e3f3b) | Retain the existing first-slice real-model role/ambiguity gate; do not hide its unresolved status by expanding a scripted demonstration. |
| [TRD-380](https://app.notion.com/p/3f9e5fade83181a49b69c9c5a63fc96e) | Extend the existing real-model/real-service/Console journey qualification with continued turns, unseen equivalent phrasing, changed inputs, failed checks, missing signals, negative outcomes, rejected proposals and recovery. Preserve existing handoff/review dependencies rather than create a duplicate campaign item. |
| [TRD-656](https://app.notion.com/p/405e5fade83181c2a6cfd29af7043488) and [TRD-708](https://app.notion.com/p/418e5fade831814eb973d904b9f5b35c) | Qualify the dialogic user journey and complete Console replacement against actual agentic work. TRD-380 evidence is an explicit cutover prerequisite. |


### Console UI replacement requirements

Jared clarified the delivery scope on 14 November: the approved workbench is a **substantial replacement of the
existing Console experience**. RW-01–27 describe product behaviour, but the initial audit under-specified the UI
replacement by mapping too much work to incremental extensions. UI-01–12 below close that omission. Reuse of data,
research, accounting, authority and persistence services does not require retaining their current screens, navigation,
forms or styling. The replacement must preserve supported capabilities and retained records while changing how the
researcher works with them.

The scope includes shared Console chrome and the complete data/research/composition/backtesting experience. Connection
and environment/account context remain discoverable; operational and paper-trading surfaces retain their separate
authority and qualification boundaries. This does not authorize new live-trading actions or silently remove an existing
operator capability. The cutover inventory must account for every current entry point.

Visual and interaction references are the approved `trader-astryx-workbench.html`, `trader-collection-workbench.html`,
`trader-dialogue-workbench.html` and their synthesis in `trader-research-loop.html`. The Astryx reference establishes the
visual language; the later prototypes incorporate the preserved candlestick, allocation, strategy, collection and
dialogue discoveries. The goal is their coherent synthesis, not fidelity to a temporary limitation or scripted reply.
These references establish design intent, not production implementation or scientific evidence.

| ID | UI requirement | Observable acceptance |
| --- | --- | --- |
| UI-01 | Replace the shared shell and information architecture around the research journeys. | Data exploration, Signal research, Capital allocation, Strategy composition and Backtesting are distinct navigable workspaces; Library and continuing dialogue are available across them. The old Data/Build/Run/Review/Compare sequence is not the full target architecture. The released application provides one canonical entry for each task, with supported bookmarks resolving to that experience. |
| UI-02 | Implement one shared visual system derived from the approved Astryx-referenced workbench. | Neutral dark canvas/chrome, readable type, restrained separators and structural panes, consistent controls and purposeful colour for charts, selection and status. Typography, spacing, surfaces, contrast, focus and state tokens are documented and demonstrated on actual screens. A global colour change alone does not meet acceptance. |
| UI-03 | Make hierarchy, labels and layout explain the task with minimal supporting prose. | Essential information is readable at normal zoom. Headings name the object or question; labels explain the control. Avoid repeated eyebrow labels, small explanatory paragraphs, unnecessary nested cards and raw technical identifiers in the main flow. Exact IDs, contracts, receipts and provenance remain available through inspection/copy actions. |
| UI-04 | Maintain a typed active object and bounded working panes with one primary next action. | The header identifies the selected scope, signal, allocation method, strategy or run by name, type, revision and relevant state. A static sector-momentum label must not imply context on unrelated screens. Switching panes, using Back/Forward or reopening a link restores the relevant object, observation and conversation; draft changes never retarget a running attempt. Long detail is reached through tabs/drilldown rather than an ever-growing page. |
| UI-05 | Integrate conversation with review of the actual working item. | Free-text dialogue can remain beside the current definition, check, result or comparison; a focused conversation view is available where space requires it. Replies open exact proposals, changes, examples, checks and history. Accept/reject/revise controls identify the affected revision and receipt. New messages do not force a reader away from older content; pending, disconnected and ambiguous states remain explicit. |
| UI-06 | Preserve prominent candlestick exploration and a complete scope workflow in the replacement. | Inspect OHLCV and source observations, choose instruments/timeframe/window, qualify and save the cohort, reopen it and hand it to research. Chart navigation and source inspection remain available from a selected research decision. A preview instrument is visibly distinct from the complete saved universe. Choosing and qualifying data does not obscure the chart or require a long multipurpose page. |
| UI-07 | Give signal and capital allocation research different question-led screens with a shared design language. | Signal screens focus on the claim, ingredients, transformations, component/composite observations and independent predictive evidence. Allocation screens focus on accepted inputs, eligibility, sizing, constraints, targets/cash and fixed-input comparisons. Each can author/check/adopt its own reusable object. They must not be the same form with different headings or disappear into strategy configuration. |
| UI-08 | Make strategy composition and backtesting a coherent continuation of accepted research components. | The composition view shows exact signal/composite and allocator selections beside scope, schedule, risk, costs and execution policy. Preflight explains incompatibilities before submission. Setup, progress, results and investigation have bounded views and clear transitions; the actual execution state remains visible on return. A run opens the exact historical recipe, not current mutable choices. |
| UI-09 | Use consistent, complete collection tables and object pickers wherever records grow. | Scopes, components, strategies, runs, comparisons, attempts and revision histories support filtering/search, appropriate sorting, pagination and bounded scrolling. Show continuation/count and search coverage honestly. Selection survives filtering/paging/reopening, or its hidden state is explained. Later-page records are reachable; there is no silent first-50/100 limit or duplicated selector asking the same question. |
| UI-10 | Specify the visible state and next action for normal, exceptional and long-running work. | Distinguish empty, loading, unsaved draft, checking, queued/running, checked, adopted, rejected, superseded, failed, partial, stopped, stale, unavailable, unauthorized and ambiguous states where applicable. Scientific support and permitted use remain separately labelled. Explain actionable blockers near the relevant control; retry does not duplicate work. Disable actions for a stated reason. Essential stop/progress/recovery actions remain reachable without scrolling through evidence. |
| UI-11 | Make pane, chart, table and dialog interactions accessible and responsive. | Keyboard focus is visible and logical; opening/closing a dialog or inspector returns focus appropriately. Collapsing navigation/dialogue/inspection on narrow screens preserves context and essential actions. Large tables scroll within a bounded region; page reflow and text zoom remain usable. No essential action or result depends only on colour or hover. Restore reading/selection position where relevant and show an accessible alternative to chart-only information. |
| UI-12 | Qualify and cut over the complete replacement, including removal of superseded UI paths. | Review real screens against the approved prototypes and exercise the full research loop with actual services, saved records and restart recovery. Inventory existing routes/actions and their destinations, preserving supported data and bookmark identity. Remove obsolete page compositions, competing entry points/selectors and unused styling when replacement routes take over. Route resolution may preserve supported URLs; it must not maintain a second competing interface. Mock replies or mocked happy paths alone cannot close the release gate. |

### Questions and responsibilities of each screen

These are screen contracts, not a prescription for one route or giant form per row. Related questions can use tabs or
bounded subviews. The working context, result identity and return path must remain clear throughout.

| Workspace / view | Question the researcher is answering | Required working content | Primary action or next decision |
| --- | --- | --- | --- |
| Data exploration and scope | What observations are available, and what exactly am I choosing? | Prominent candlesticks/volume, instrument and period controls, cohort table, source/coverage findings and saved-scope state | Check/save the selected scope, then use that exact scope in research |
| Signal idea and definition | What claim am I testing, and how is its information turned into a signal? | Falsifiable brief, scope/horizon, components and transforms, explicit combination and missing-input rules | Check the definition and its representative cases |
| Signal checks and predictive evidence | Does the implementation do what I intended; what evidence supports the predictive claim? | Separate example/validation results and scientific reports, constituent/composite observations, exclusions, uncertainty and revision history | Adopt the definition, run an admitted study, or revise/reject with the distinction visible |
| Capital allocation method | How do permitted inputs become feasible targets and cash? | Method input contract, eligibility/selection/sizing/caps, target preview, held positions where required, conflict/missing/infeasible examples and check results | Check/adopt the reusable method or compare it on frozen signals |
| Strategy composition | Which exact components and operating rules am I putting together? | Selected signal/composite, allocator, data scope, rebalance timing, risk, costs and execution policy with compatibility feedback | Save the exact strategy revision and move to backtest setup |
| Backtest setup and progress | What will this attempt test, and what is happening now? | Frozen recipe/period/capital/costs, preflight, scope/budget, submission receipt, actual progress and producer-stop status | Run after successful preflight; while running, inspect or request stop |
| Results and investigation | What happened, and which signal, allocation or execution decisions explain it? | Performance/benchmark and limitations, decision timeline, component scores → targets → orders/fills → holdings/cash, source candles and retained failed/partial evidence | Inspect a specific decision or propose a bounded diagnostic/revision |
| Comparison and decision | What changed, was the comparison fair, and what should I retain? | Exact version/configuration difference, common input identity, eligibility/exclusions, aligned results, exposure/cash/turnover/costs and prior decisions | Retain, reject or revise the precise alternative with rationale |
| Library and history | What can I reuse, and which exact version produced this result? | Searchable/filterable/paged objects and histories, readable names/types/statuses, exact-version preview and lineage | Select/open the item in its owning workspace |
| Conversation and working-item review | What should we try next, and am I accepting the agent's actual proposal? | Public dialogue with explicit selected context, linked proposal/diff, examples/checks/results/history, typed actions and receipts | Send a thought or instruction; inspect then accept, reject, revise or execute within authority |

### UI-specific code audit and delivery ownership

The existing Console is already dark and has useful pane/dialog, identity-inspection and keyboard behaviour.
Its existence is not evidence that the approved replacement has been delivered. Reuse suitable components after
checking them against the new contracts; replace their composition and styling where necessary.

| Surface | Current evidence | Replacement work and acceptance owner |
| --- | --- | --- |
| Shared visual language | [Global styles](https://github.com/JaredTambala/Trader/blob/main/apps/trader-console/src/app/globals.css) define the current blue-grey palette. [Shell styles](https://github.com/JaredTambala/Trader/blob/main/apps/trader-console/src/features/shell/console-shell.module.css) use 10–11px section/hint/context text. | TRD-702 owns the approved neutral workbench tokens/primitives and visual verification. Existing dark styling alone does not meet UI-02/03. |
| Shell, navigation and current object | [ConsoleShell](https://github.com/JaredTambala/Trader/blob/main/apps/trader-console/src/features/shell/console-shell.tsx) implements Data/Build/Run/Review/Compare with separate Formal research/Agent sessions links and generic selected-context labels. [WorkspaceContext](https://github.com/JaredTambala/Trader/blob/main/apps/trader-console/src/features/shell/workspace-context.ts) lacks the full research object/conversation set. | Existing TRD-645 now explicitly owns replacement shell/navigation/context, consuming the new design system. Historical shell/context tasks remain complete for their earlier scope. |
| Data exploration | Current market-data components implement genuine candles, inventory, qualification and saved scopes. | TRD-703 replaces the presentation and transitions against UI-06 while reusing those services. Earlier Data delivery does not qualify this new layout. |
| Signal and allocation | The existing planned TRD-686 covers signal protocol/evidence UI; no complete reusable allocation-method workspace exists. | TRD-686 retains the distinct signal screens. TRD-704 owns allocation screens as a child of TRD-687's integrated research adapter work. |
| Strategy composition | The current backtest authoring form selects strategy/risk implementations and assumptions. It does not present the approved independent signal/composite plus allocator recipe. | TRD-705 owns the replacement composition view, also under TRD-687. Backend contract/admission work remains separately tracked. |
| Run, review and comparison | Current execution/review/comparison workspaces expose useful progress, producer metrics, fills and saved comparisons. | TRD-706 replaces run/review/investigation; existing TRD-653 owns comparison presentation and TRD-700 complete collection behaviour. Preserve accounting definitions, replace obsolete interaction paths. |
| Dialogue and item review | Current agent-session controls inspect and manage bounded sessions; they are not the approved continuing conversation beside a working item. | TRD-707 owns the actual conversation/review UI over TRD-693's conversation contract. TRD-656 retains dialogic journey qualification; service/model gates remain distinct. |
| Cutover and complete acceptance | Existing core journey qualification concerns the earlier interface and narrower data-to-backtest flow. | TRD-708 qualifies the replacement across journeys, states, visual behaviour and saved-data recovery, then removes superseded UI paths. Earlier TRD-655 evidence remains scoped to its delivered flow. |

The seven additional UI build items below have explicit acceptance criteria and dependency relations in Notion.
TRD-645, TRD-653, TRD-656, TRD-686, TRD-687 and TRD-700 are reused with clarified responsibilities; completed older
UI tasks are not reopened to conceal new scope. The release is one coherent replacement even where implementation
proceeds in slices. Production wiring and genuinely model-backed dialogue remain requirements, not prototype claims.

| UI build item | Coverage | Direct delivery prerequisites |
| --- | --- | --- |
| [TRD-702 — Establish the approved workbench design system for the replacement Console](https://app.notion.com/418e5fade83181d19fabe45e6f8d6996) | UI-01–03, UI-10–11 | Approved references and this requirement contract |
| [TRD-703 — Replace the Data workspace with the approved candlestick and scope workflow](https://app.notion.com/418e5fade831812bba21ffd924ee720a) | UI-04, UI-06, UI-09–11 | TRD-645 |
| [TRD-704 — Build the distinct capital allocation research workspace](https://app.notion.com/418e5fade83181c98dd0d82c71d13f80) | UI-04, UI-07, UI-09–11 | TRD-645, TRD-695, TRD-696, TRD-682, TRD-700 |
| [TRD-705 — Replace strategy composition with explicit signal and allocator selection](https://app.notion.com/418e5fade831817d965ff03cdcd2795a) | UI-04, UI-08–11 | TRD-645, TRD-694, TRD-679, TRD-684, TRD-698, TRD-700 |
| [TRD-706 — Replace backtest execution and review with linked investigation views](https://app.notion.com/418e5fade83181b387bff9b1bdd838b5) | UI-04, UI-09–11 | TRD-645, TRD-682, TRD-699 |
| [TRD-707 — Build the context-linked research conversation and working-item review UI](https://app.notion.com/418e5fade83181be94c0ee7e2c60407e) | UI-04–05, UI-09–11 | TRD-645, TRD-693, TRD-695 |
| [TRD-708 — Qualify and cut over the replacement Console research experience](https://app.notion.com/418e5fade831814eb973d904b9f5b35c) | UI-01–12 | TRD-645, TRD-703, TRD-704, TRD-705, TRD-706, TRD-707, TRD-686, TRD-653, TRD-700, TRD-656 |

### Worked acceptance case: momentum, reversal and allocation

This case makes the requirements executable in intent; its parameters are an agreed worked example, not mandatory
defaults or claims about a profitable strategy. Use XLE, XLP and XLU on one declared common data scope. Momentum is the
trailing 63-session total return; reversal is the negative trailing five-session total return. Rank each component
over the same universe onto −1 to +1, average ties and return zero when all values tie. The composite is 60% momentum
and 40% reversal. Its research horizon is 21 sessions, separately recorded from rebalance timing. Both components use
the same completed-information cutoff and declared availability convention.

| Instrument | Momentum score | Reversal score | Composite | Equal-positive target | Proportional-positive target |
| --- | ---: | ---: | ---: | ---: | ---: |
| XLE | +1 | −1 | +0.2 | 40% | 33.333…% |
| XLU | 0 | +1 | +0.4 | 40% | 40% |
| XLP | −1 | 0 | −0.6 | 0% | 0% |
| Cash | — | — | — | 20% | 26.666…% |

Both allocation methods select up to the two strongest strictly positive scores, resolve a cutoff tie by stable
instrument order, apply a 40% per-instrument cap, and keep capped excess in cash without redistribution. The first
sizes eligible instruments equally; the successor sizes in proportion to positive score before applying the cap.
The scores remain relative preferences. The successor is a capital-sizing hypothesis, not a calibration claim.

Required edge cases include one eligible instrument (40% position/60% cash), no positive scores (valid all-cash
allocation), agreement, cancellation to zero, ties, incomplete history, missing/stale reversal and invalid units.
Missing any required component invalidates the entire snapshot in this case. It must not yield a zero target book:
the existing target adapter treats omitted targets as flat and can legitimately sell existing positions.

The end-to-end acceptance path is: inspect data candles → save scope → define/check/adopt the signal → define/check/adopt
the allocator → compose an exact strategy → freeze and run a study → inspect a disappointing result → propose and
check a successor allocator → compare using the original retained signal sequence → retain or reject the successor →
reopen both versions and the decision after restart. Test asking for an explanation while work runs, cancellation
racing completion, stale selected context, duplicate submission, rejected proposals and a deliberately missing input.
The original frozen inputs and produced accounting/result artifacts retain their identity and content; later reviews,
annotations and decisions are linked as additional records. This bounded case does not replace E5/E6 programme
qualification or require a mean–variance optimizer before basic rank allocation can be investigated.

### Authoring contract and acceptance walkthrough

This follow-up defines the first authoring slice, before strategy composition or backtesting: the researcher can
express momentum plus reversal, resolve its meaning, inspect actual implementation checks, adopt an exact reusable
signal, and do the same for a capped allocator. The output is two reusable components and their retained evidence,
not a profitable strategy or an approved experiment. This is target design only; no product implementation or new
UI prototype is delivered here. Numerical/clock details newly specified below are proposed contract choices for
review, not a record that a human has already approved an executable artifact.

The canonical mathematical contract lives with
[Quantitative Methods](_plans/agent_designs/quantitative_methods.md#momentum-reversal-and-capped-allocation-semantic-contract).
The canonical build, validation, adoption and recovery contract lives with
[Strategy Engineering](_plans/agent_designs/strategy_engineering.md#authoring-submission-and-admission-contract).
The [Coordinator](_plans/agent_designs/research_coordinator.md#specialists-in-the-continuing-conversation) carries
questions, delegates permitted work and reviews actual returns. This section defines the human acceptance scenario
and maps it to existing code; it does not create a second set of formulas or wire schemas.

#### What the researcher is authoring

| Item | Contract summary | Result retained for reuse |
| --- | --- | --- |
| Momentum and reversal components | 63-session total return and negative five-session total return, each ranked across the same complete universe into signed scores. Sixty-three return intervals require 64 completed session-close levels. | Separate versioned meanings, configured uses, implementations and checks. |
| Composite signal | Exact child pins, 60/40 combination, common cutoff/universe/horizon and explicit missingness. Opposing valid scores combine normally; a missing required score invalidates the whole snapshot. | Composite definition/implementation with constituent and combined evidence. |
| Capped equal-positive allocator | Take the top two strictly positive compatible scores, apply stable security-ID ties, size equally, cap each at 40%, retain excess as cash. | Independent reusable allocation policy, typed result contract and checks. |
| Proportional-positive successor | Keep selection/cap/cash rules, change only pre-cap sizing to positive-score proportions. | Separately accepted and checked variant; original policy remains unchanged. |

The formal definition pins total-return construction, session calendar, observation/availability cutoffs, precision,
ties and unavailable/invalid states. For this proposal, raw returns and scores use a declared decimal normalization to
12 places; weights round down to 12 places and cash is the exact remainder. These affect behavior and therefore belong
to the accepted contract, not display preferences. Data acquisition and historical readiness are separate: synthetic
engineering fixtures can be authored before qualified market history exists, but they cannot establish that history.

#### The three decisions and five independent facts

| Decision | Who supplies it | Exact thing it changes | What it does not grant |
| --- | --- | --- | --- |
| “Use this definition” | Authenticated human after Methods clarification and independent mathematical checks | Accepts the semantic/configuration revision and reference cases. Authoring scope/budget is a separate explicit envelope that may be confirmed in the same interaction. | No code admission, scientific conclusion or historical run. |
| Implementation passes | Deterministic independent admission service | Records conformance of this exact source/environment/dependency set against the accepted contract/cases. | No human adoption; self-authored coding tests alone cannot supply it. |
| “Keep this version” | Authenticated human reviewing the candidate and report | Records adoption of this exact reusable component. | No scientific support, protected-data use, backtest execution or broker authority. |

The resulting item shows meaning acceptance, implementation validity, human adoption, scientific evidence and permitted
research use separately. A component may be technically valid and adopted while its scientific evidence is not yet
assessed. A failed candidate can be retained for repair but cannot be presented as a usable admitted component.
Adopting a composite requires valid pinned children; it does not silently mark each child separately adopted in the
Library. Manual Python/IDE submissions use the same contract without requiring a model or browser source editor.

#### Acceptance walkthrough

The utterances below illustrate intent, not required command phrases. Each response must be produced from the actual
selected versions, questions, checks and receipts. The approved authoring envelope bounds scope, dependency access,
compute/time and revisions; no implicit unlimited repair or source acquisition is permitted.

| Step and human action | Coordinator and specialist action | Trader result the researcher can inspect |
| --- | --- | --- |
| 1. Select the saved XLE/XLP/XLU scope and ask to combine momentum with reversal. | Coordinator pins the selected revision and asks Methods to formalize the original idea. Data checks whether the intended historical inputs are available. Knowledge is used only for source-backed claims that require it. | An incomplete semantic proposal and scoped Data findings; no placeholder implementation or backtest. Synthetic examples are clearly labelled. |
| 2. Methods asks what to do when reversal is missing. The human chooses to make the whole observation unavailable. | Coordinator returns the exact question, alternatives and consequence; Methods records the answer alongside 63/5 lookbacks, 60/40 weights, complete-universe ranks and 21-session research horizon. | A complete proposed definition, field-level origins, clocks, numeric rules and independent reference cases. Missingness is visibly different from neutral zero. |
| 3. Review the definition/examples and say “Use this definition; build and check it within these limits.” | The trusted human command accepts exact semantic/case pins and the resolved authoring envelope. Coordinator delegates catalogue comparison, then any necessary Engineering work. | Separate semantic-acceptance and work-authority receipts. Changing the working selection afterward cannot retarget this build. |
| 4. Engineering submits a candidate that incorrectly reports XLE `0.8` for momentum `1`, reversal `-1`. | Independent admission compares with `0.2`, fails the case and returns the actual evidence. Coordinator requests a source-only repair inside the same accepted meaning and budget. | Failed candidate/source and expected-versus-actual report retained; nothing is silently corrected or adopted. |
| 5. The repaired signal passes the complete required checks. Ask why XLE is still positive despite reversal. | Engineering returns the new exact package/report; Coordinator explains the accepted 60/40 rule or delegates a new mathematical question to Methods. | A source-change comparison and `0.6 × 1 + 0.4 × -1 = 0.2`, with actual case evidence. No claim of predictive value. |
| 6. Say “Keep this signal version.” | A trusted human adoption command resolves the displayed revision and passed evidence. The Coordinator cannot supply human consent itself. | Adopted composite ref in the Library, linked to its children and predecessors. Scientific support remains not assessed and historical readiness remains separate. |
| 7. Ask for a reusable top-two allocator with a 40% cap. Confirm equal sizing and cash retention. | Methods defines the allocation contract and resolves material choices. Engineering compares/reuses/builds against that exact contract. It must not turn scores into expected returns. | An independent policy with its own meaning and checks, using the signal as one example rather than hard-coding that signal's identity. |
| 8. An allocator candidate returns 50%/50%. | Admission fails both cap and cash expectations; Engineering repairs it without changing the 40% rule. | Failed and repaired reports. The correct example is XLE 40%, XLU 40%, XLP 0%, cash 20%. |
| 9. Say “Keep this allocator.” Then ask to try proportional sizing while retaining all other rules. | Adopt the equal policy first. Methods creates a successor semantic variant; the human accepts its changed sizing before Engineering builds/checks it. No automatic backtest follows. | Proportional targets XLE `0.333333333333`, XLU `0.4`, XLP `0`, cash `0.266666666667`, with the unchanged equal-policy predecessor. |
| 10. Reject the successor, edit a rule yourself, or keep it. | Record the exact human decision. A manual semantic edit needs a new accepted contract; a code edit needs fresh admission. Stale pending actions conflict rather than overwrite the new revision. | Rejected, pending and adopted versions remain discoverable with distinct technical and human-decision state. |
| 11. Close and reopen the workspace, including after an uncertain response or interrupted check. | Reconcile persisted requests/receipts, reconstruct the public context and resume only permitted outstanding work. | The same definitions, failures, source versions, reports and decisions reopen. No duplicate adoption, invented completion or dependence on a scratch workspace. |

The next journey may select these adopted components for strategy composition, but it must still verify compatibility,
Data readiness, permitted research use and a separately accepted execution protocol. Authoring does not fabricate
scientific review just to enable a “Keep” action. Conversely, authoring completion cannot be used to bypass the later
independent predictive/portfolio evidence gates.

#### Required boundary and failure cases

These are acceptance obligations on the future implementation; the existing tests listed below do not already prove
them for the proposed component kinds. Every check retains its exact input, expected outcome and actual result.

| Case | Required observable outcome |
| --- | --- |
| Complete 64-session fixture | Raw returns, component ranks and composite match the Methods example. Reordering input mappings leaves results unchanged. |
| Agreement, opposition and neutral scores | `1/1 → 1`, `1/-1 → 0.2`, `0/0 → 0`; all remain available observations. |
| Partial/all rank ties and numeric boundary | Average ranks and the pinned precision produce the exact expected scores; no ticker-order tie-breaking inside component ranking. |
| Only 63 levels, a missing interior session, stale component or future availability | Unavailable or rejected with a precise reason; no shorter window, dropped instrument, forward fill or zero substitution. |
| Wrong scope, duplicate instrument, wrong units/horizon, NaN/infinity or child cycle | Reject at the typed/lineage boundary before candidate execution; retain a bounded rejection receipt. |
| Corporate-action ambiguity | Missing/late-known action evidence blocks the total-return input. Adjusted prices cannot be applied twice; raw execution prices remain separate. |
| Only one positive score | Target 40%, cash 60%; cap excess remains cash. |
| No positive scores | Complete available all-cash result with explicit zero weights. This is distinguishable from unavailable input. |
| Positive cutoff tie | Select by declared stable security ID; changing UI sort order cannot change selection. |
| Existing holdings or pending orders | Desired weights remain the pure policy's outputs; no order/quantity or cash-balance shortcut is invented. Later execution must use its own declared account and pending-order policy. |
| Missing input with existing holdings | No target book is sent to the existing netting service. No synthetic liquidation or cancellation is claimed. |
| Contradictory full-investment requirement | Explicit incompatibility with top-two/40%-cap/cash rules; do not raise caps or select more instruments silently. |
| Failed code or changed oracle | Preserve failed evidence. Same-meaning repair creates a new candidate; a changed expected answer requires a separately authorized contract/case revision. |
| Model tries to adopt, wrong human/scope, stale revision or mismatched report | Reject without changing the adopted item. Explain the recoverable conflict using the actual version. |
| Duplicate command, response loss, restart, stop racing completion | Reconcile exact receipts; retain old-attempt results and actual terminal state; never automatically adopt a late result. |

#### Existing machinery and exact gaps

The code inspected for this contract establishes useful foundations but not the new authoring capability:

| Existing source and behavior | Reuse and necessary extension |
| --- | --- |
| [`Signal.evaluate`](https://github.com/JaredTambala/Trader/blob/main/src/trader/signals/signal.py) consumes a latest-first single-instrument OHLCV window and returns a scalar. | Reuse compatible scalar implementations; add the complete-universe semantic/result boundary. Do not pass the proposed oldest-first total-return matrix to the old scalar interface. TRD-694. |
| [`StrategyInput`/`StrategyInputs`](https://github.com/JaredTambala/Trader/blob/main/src/trader/strategies/inputs.py) carry bounded immutable provider values and clocks; [`StrategyHost`](https://github.com/JaredTambala/Trader/blob/main/src/trader/strategies/host.py) materializes the strategy's lookback. | Reuse transport/provenance patterns. Provider history and comparison with the actual host cutoff/scope still need the TRD-692 fix before runtime consumption. TRD-694/677 own typed score/version integration. |
| [`build_total_return_series`](https://github.com/JaredTambala/Trader/blob/main/src/trader/market_data/equity/corporate_actions.py) enforces raw inputs, complete action evidence and action knowledge; [`session_momentum`](https://github.com/JaredTambala/Trader/blob/main/src/trader_research/data/labels/session_momentum.py) derives different minute-based E1 variables. | Reuse action arithmetic and evidence. Qualify session-close grids, 64-session history and exact input adapters; the existing E1 label function is not this signal. Include in TRD-694/692 qualification. |
| [`math_validate_method_contract`](https://github.com/JaredTambala/Trader/blob/main/src/trader_research/methodology/services.py) validates against a maintained registry and rejects unknown methods. | A researcher-defined semantic revision cannot be admitted just by supplying a novel method name or pretending it is a sourced method card. TRD-69/54 define the new entry; TRD-694/695 and688 implement its contract/validation/service path. |
| [`submit_python_revision` and `BehaviorCase`](https://github.com/JaredTambala/Trader/blob/main/src/trader_research/experiments/implementations/authoring.py) retain source/environment, failed revisions and repeated managed checks, but support strategy/risk inputs and expected orders. | Extend kind-specific pure component inputs and complete-result oracles. A broader [`ImplementationVersion`](https://github.com/JaredTambala/Trader/blob/main/src/trader_research/experiments/implementations/domain.py) kind list is not sufficient. TRD-695. |
| [`validate_implementation`](https://github.com/JaredTambala/Trader/blob/main/src/trader_research/experiments/implementations/services.py) persists passed/blocked reports with source, parameters and fixture identity. | Reuse immutable evidence and extend validation identity to accepted semantics, cases, configuration and exact children. Engineering-owned tests alone are not the independent oracle. TRD-695. |
| [`CandidateAuthoringService`](https://github.com/JaredTambala/Trader/blob/main/src/trader_console_api/services/candidate_authoring.py) enforces human principals, exact reviewed comparisons and current admission before publishing strategy/risk candidates. | Reuse authenticated application/repository and stale-comparison patterns; add component definitions/adoption rather than treating the current candidate service as generic signal/allocator editing. TRD-695/707. |
| [`NextResearchDecision`](https://github.com/JaredTambala/Trader/blob/main/src/trader_research/governance/next_decisions.py) records human decisions after an exact run and requires a backtest reference. | Add a pre-run component decision with its own evidence prerequisites; never fabricate a run or relax the post-run decision invariant. TRD-695. |
| [`net_rebalance_targets`](https://github.com/JaredTambala/Trader/blob/main/src/trader/portfolio/targets/models.py) nets absolute desired quantities and treats omitted in-scope instruments as flat. | Preserve this execution meaning. New allocation outputs are weights and unavailable is not a book; a guarded weight-to-quantity bridge remains TRD-679/682/683, outside this authoring slice. |

The [source excerpts and control-flow explanation](_plans/agent_designs/strategy_engineering.md#pure-evaluation-and-independent-checking)
show why the existing order oracle cannot verify the requested component results. Existing independent tests are
[`test_python_authoring.py`](https://github.com/JaredTambala/Trader/blob/main/tests/trader_research/experiments/test_python_authoring.py),
[`test_corporate_actions.py`](https://github.com/JaredTambala/Trader/blob/main/tests/trader/market_data/test_corporate_actions.py) and
[`test_math_method_contracts.py`](https://github.com/JaredTambala/Trader/blob/main/tests/trader_research/methodology/test_math_method_contracts.py).
Their retained source, action-knowledge and registry boundaries are relevant evidence, not proof of the future slice.

Build order is explicit: settle the Methods entry and semantic/result contracts (TRD-69/54,694,679), fix provider
boundaries before actual host use (692), extend managed authoring/adoption (695), add the equal/proportional policies
against those contracts (696), then connect role-scoped tools and genuine Coordinator interaction (688/709) to the
workbench (707). Synthetic contract work need not wait for historical data acquisition or the later forecast-promotion
pipeline; actual research use retains those independent gates. Required specialist charters and the current model
qualification remain prerequisites. No implementation item is completed by this design.

### Data and recovery readiness review

The 14 November follow-up defines what must be trustworthy beneath the replacement Console before the new research
journey can use real data. It is design/audit work only. The canonical
[Data acquisition, qualification and correction contract](_plans/agent_designs/data_research.md#acquisition-qualification-and-correction-contract)
owns detailed requests, authority, source identity, publication and correction semantics. The
[durable-operation design](_plans/agent_designs/long_running_operation_model.md) owns common execution principles.
The review does not propose rewriting ingestion merely because it is old, or consolidating all meanings of
“reconciliation” into one service.

The product must answer five separate questions: **Did the operation finish? Which exact data do I have? Is the
requested coverage complete? Is it fit for this research? Which version am I using?** A complete dataset can exist
while the outcome of an interrupted provider request remains unknown. A successful load can leave incomplete data.
An intact older snapshot can remain reproducible after a correction makes its conclusions worth revisiting.

#### Data journey and acceptance contract

| Stage | What Jared does | What the agents do | What deterministic Trader must retain and enforce |
| --- | --- | --- | --- |
| Define | Select XLE/XLP/XLU, research window and momentum/reversal idea. | Coordinator resolves material choices; Data derives the complete obligations from exact component semantics. | Scope/source/profile revision, role-labelled universe, completed-session cutoffs and warmup. No silent omission of unavailable securities. |
| Inspect | Explore candles and ask what is missing. | Data distinguishes local loss, provider absence, sparse activity, calendar closure and unclassified gaps. | Actual inventory and defect evidence, with bounded/paged detail. Browsable data is not automatically research-qualified. |
| Plan acquisition | Review the proposed missing-history request and limits if existing authority is insufficient. | Data proposes an exact costed plan; Coordinator obtains the necessary decision. | Source/feed/config pins, bounded chunks, budget/reservations, approved request digest, owner and idempotency identity before provider access. |
| Acquire | Follow progress or request stop; closing the page does not cancel work. | Data follows actual receipts and requests a revised plan if scope or authority must change. | Fenced durable execution, actual effects and remaining work. Rejected/unchanged/conflicting rows differ from new inserts. Partial data is retained without a false “ready” result. |
| Qualify | Inspect whether these inputs support this signal. | Data evaluates every required role against the declared profile; Methods resolves semantic questions, not missing source facts. | Exact capture, action/calendar/derivation refs and fit/conditional/partial/blocked verdict. Three securities × 64 completed levels, plus full research-window history, must pass together. Future evaluation outcomes stay outside signal inputs. |
| Publish/use | Select the qualified version for the research item. | Coordinator proposes the handoff using exact refs. | Atomic publication/receipt, expected working revision and authority. A late result cannot replace a newer selection. Backtests pin source and derived versions. |
| Correct | Inspect a changed price/action/calendar and its effect, then choose a qualified successor where permitted. | Data classifies and proposes bounded repair; Coordinator surfaces affected research and any decision required. | New capture, before/after diff, predecessor link, fresh qualification and affected-dependency list. Old snapshots/runs are unchanged; a corrected study is an explicitly new run. |

The proposed v1 signal profile requires session-close total returns, not simply 64 rows or a generic “complete” badge.
It distinguishes information known at the historical cutoff from later-restated history. Unknown action availability
or source conventions are blockers for a use that requires them; the agent cannot manufacture provenance. Synthetic
fixtures remain valid for component engineering while this historical-data gate is incomplete.

#### Recovery matrix

Recovery is evidence-led state resolution. Each exposed action must bind authenticated owner/scope, operation and
attempt, request digest, expected revision, inspected canonical refs, reason and idempotency key. Store the resolution
receipt and resulting transition atomically where local; fence stale workers and recover that receipt after a lost
response. The browser displays a clear outcome, last verified time and allowed next action, with exact identifiers in
the inspector. No generic retry button may choose among reinspection, computation replay and another external effect.

| Interruption or conflict | Evidence and owner | Safe resolution / user action | Forbidden shortcut |
| --- | --- | --- | --- |
| Plan or queued request; no provider dispatch proven | Data operation journal and current approved envelope; deterministic Data service. | Reopen the same operation; dispatch under a current lease/valid authority. Cancel queued work with a receipt. | New key merely because a browser response was lost. A prepared row alone is not proof no request was sent. |
| Timeout after provider dispatch, before a durable response | Exact chunk/request identity, provider status where available, retained responses and budget reservation; Data adapter/service. | Inspect external/local evidence. Recover a retained response or keep outcome unknown. Permit another fetch only through an explicitly bounded reconciled attempt. | Assume failure, release spend reservation or automatically refetch because nothing was stored. |
| Some chunks committed, later page/rate limit/entitlement fails | Per-chunk commit receipts and complete scope manifest; Data service. | Retain partial capture and explain missing work. Resume only known unfinished chunks inside remaining authority; otherwise revise plan. | Re-fetch accepted chunks, claim completeness from accepted-row count, or hide unavailable symbols. |
| Local data commit, terminal receipt lost | Exact effect/commit identity plus prepared journal; Data persistence owner. | Recover terminal evidence without repeating the fetch. If attribution is absent, retain unresolved operation and independently qualify available data. | Infer original operation completion or cost solely from current coverage. |
| Concurrent overlapping acquisitions | Both immutable requests, captures, chunk receipts and write ownership. | Serialize conflicting writes or preserve distinct versions; resolve conflict explicitly. | Treat another load's coverage as proof that this operation finished. |
| Qualification worker dies before publication | Same request and exact capture, current attempt/lease, no committed terminal receipt; qualification service. | Reclaim bounded computation, fence the old worker and publish once. Current implementation already has lease/atomic-publication machinery. | Reacquire data, accept an obsolete worker write, or retry against silently changed mutable inputs. |
| Qualification committed, UI response lost | Owner-bound receipt, artifacts and saved scope from the same transaction. | Reopen the same job/receipt and selection. | Duplicate scopes or a fresh positive report generated by a status read. |
| Source changes during qualification, or frozen source fails digest | Pinned capture and source read identity, report refs; Data service. | Qualify the retained immutable version or block/restart with a new explicit version. Corruption blocks replay; restore only matching original content. | Fallback to live/mutable rows under the old digest. |
| Correction captured, publication interrupted or working selection changed | Predecessor/successor refs, correction/publication receipts, expected selection revision. | Reopen the successor and diff; recover committed publication or require a fresh selection decision after conflict. | Overwrite historical inputs/results or select the successor into a different working revision. |
| Component check or human adoption response lost | Exact source, semantics/cases, environment, check/adoption receipts; Engineering service and human application boundary. | Reopen passed/failed evidence; repeat pure bounded checks only where safe. Recover an existing adoption; otherwise human confirms the exact current revision. | Adopt a late result, rewrite failed evidence, or equate technical pass with human acceptance. |
| Specialist returns after conversation edit/cancel | Delegation/attempt/revision, canonical return and current session writer; Coordinator runtime. | Retain on original attempt, join once, explain stale/cancelled work and propose a new delegation if needed. | Change the active revision or restart a potentially accepted tool effect based on the public event stream alone. |
| Backtest lease expires before/after run reservation | Execution request, reserved run ID, producer completion/partial evidence; execution service. | Proven unreserved work may requeue within policy. Reserved work is reconciled against the exact producer; recover completion, retain partial/failed evidence or remain blocked. | Re-run an ambiguous reserved producer, or close it from a success-shaped log line. |
| Stop races with acquisition/backtest completion | Cancellation command and actual producer terminal/commit evidence; owning executor. | Show stop requested until confirmed. Report completed if completion won, or partial/cancelled with retained effects if stop won. | Delete results, claim remote cancellation from UI polling cessation, or imply already committed effects were undone. |
| Allocation missing, or targets overlap pending orders | Available/unavailable signal result, target revision, actual holdings, pending intent/fill state; deterministic allocation/execution boundary. | Unavailable produces no new target book. Preserve evidence and existing commitments; reconcile pending intent before residual quantities. | Treat missing as an empty book that flattens holdings, or duplicate orders already pending. |
| Broker response/connection lost or local order absent from open list | Broker/client order identity, targeted status lookup, cumulative confirmed fills and account freshness; core runtime plus authorized human operator. | Use existing strict operational reconciliation; unresolved state keeps readiness blocked. UI reports unavailable telemetry honestly. | Research-agent broker mutation, assume absence means cancelled, clear a halt from research evidence, or equate local `reconciled_missing` with remote confirmation. |

The last two rows preserve the execution boundary; they are not dependencies for pure signal/allocator authoring.
Data repair reconciles observations, operation recovery reconciles effects/receipts, and account reconciliation
reconciles broker truth. Each has its own owner and evidence. The Coordinator explains and routes permitted research
actions; it does not become a privileged reconciliation service.

#### Failure scenarios required before release

These are acceptance scenarios to implement or extend, not claims that this review executed a new failure campaign.
Inject each interruption before and after the relevant durable boundary, then reopen through a fresh process and the
normal owner-bound API. Assert unchanged identities, correct call/commit counts, retained negative evidence and the
visible next action as well as the final status.

| Scenario | Required oracle | Existing evidence to reuse / remaining proof |
| --- | --- | --- |
| DR-01: identical submit, then changed scope/feed under the same key; foreign owner attempts access | One admitted operation for exact intent; conflict/denial before provider access for changed intent or owner. | Loading request-hash checks and Console qualification owner/idempotency tests exist. Full source/config pins and acquisition API/worker need proof. |
| DR-02: provider returns only XLE/XLP, malformed bars, or a truncated page | Retain actual counts/reasons; XLU remains missing; no complete-universe qualification or score. | Backfill/quality tests cover bounded components; durable page/chunk receipt and whole-profile join are new. |
| DR-03: rate limit, hidden SDK retries, budget exhaustion, lost external response | Actual bounded retries/deadline; unknown spend remains explicit/reserved. No automatic repeat of an ambiguous effect. | Plan estimates and journal are present; instrumented adapter limits and external/local ambiguity need qualification. |
| DR-04: data commit succeeds, terminal receipt fails, then restart | No duplicate provider mutation. Exact attributable commit is recovered; otherwise availability and operation ambiguity remain separate. | Existing load-recovery tests cover one injected loader. Extend to real local commits, lost responses and effect attribution. |
| DR-05: A prepares, B fills its gap, A resumes; both overlap a corrected bar | B's receipt/capture never proves A completed. Both lineages and any conflict survive; no last-writer inference. | Current incomplete-before/complete-now recovery is insufficient attribution evidence. Add real concurrent Postgres test. |
| DR-06: qualification dies during compute, loses lease, or fails final receipt insert | Only current worker can publish; artifacts, saved scope, receipt and terminal state commit together or not at all. | Existing guarded qualification job/receipt tests cover this baseline. Extend exact new profile/action/derivation publication. |
| DR-07: stored input changes mid-read/retry; frozen parent has damaged unselected rows | No mixed capture; whole-parent verification fails on damage; old immutable capture remains exact when merely superseded. | Existing repeatable reads, source-damage and parent-capture tests; pin capture across new profile retries. |
| DR-08: missing 64th level, early close/DST, stale final session, late action, unknown mapping or future label | Declared session/availability rules give deterministic blockers; no zero fill, short lookback, future leakage or silent universe shrink. | Session, corporate-action and quality tests are primitives. New session-close profile and bounded whole-scope aggregation are required. |
| DR-09: provider corrects a close or split after a run | New capture/diff/qualification and linked affected research; original run/capture reopens unchanged. Point-in-time and restated claims remain distinct. | Frozen snapshots support new immutable IDs. Correction operation, impact links and review workflow are new. |
| DR-10: successor publication/adoption response lost; user has meanwhile selected another revision | Exact receipt recovered once; stale selection conflicts; no duplicate publication or automatic adoption. | Existing publication/adoption patterns reusable; new correction and component contracts need integration. |
| DR-11: backtest result commits before execution receipt, or reserved worker disappears | Recover only the matching verified run; retain unresolved/partial state where completion cannot be proved. | Repository has fenced `reconcile_completed`; regular authenticated application recovery remains to be supplied. |
| DR-12: cancel races with a commit; specialist returns twice after a human edit | Terminal outcome reflects actual commit, old return joins at most once on its own revision; no duplicate side effects. | Existing worker/session fencing and target conversation contracts; integrated producer-cancellation/reopen proof remains open. |
| DR-13: unavailable composite versus valid all-cash allocation, with pending fills | Unavailable does not flatten; valid all-cash is a real target. Pending/cumulative fills yield only the permitted residual intent. | Preserve quantity-target semantics; TRD-683 owns the new weight/pending-intent bridge. |
| DR-14: broker order missing from open list, targeted lookup times out; duplicate confirmed fill arrives | Account remains blocked while uncertain; confirmed fill delta applied once. Local cleanup does not prove remote absence. | Existing strict recovery/confirmed-fill boundaries; operational telemetry and external-paper qualification remain separate. |

#### Code audit and implementation gates

| Inspected code | What can be reused | Gap exposed by this journey |
| --- | --- | --- |
| [`MarketDataBackfillRunner`](https://github.com/JaredTambala/Trader/blob/main/src/trader/market_data/ingestion/backfill.py), shared [`alpaca_payloads`](https://github.com/JaredTambala/Trader/blob/main/src/trader/market_data/ingestion/alpaca_payloads.py) | Provider normalization, stock/crypto support, transactional inserts and bounded diagnostics. | Entire response is staged before writes; accepted count is not newly inserted count; conflict-do-nothing does not apply provider corrections. Need durable bounded acquisition/correction contracts, not a cosmetic rename. |
| [`data_ensure_loaded`](https://github.com/JaredTambala/Trader/blob/main/src/trader_research/data/loading.py) | Approved exact plan, policy gate, request/actor binding, prepared/terminal journal, no blind provider replay. | Synchronous loading and coverage-based recovery do not supply a chunk/effect journal or prove concurrent attribution. Success with incomplete post-quality is correctly possible and must stay visible. |
| [`quality/gaps.py`](https://github.com/JaredTambala/Trader/blob/main/src/trader/market_data/quality/gaps.py) and [`equity/quality.py`](https://github.com/JaredTambala/Trader/blob/main/src/trader/market_data/equity/quality.py) | Asset-aware gap classes, provider/lifecycle context, session and observation eligibility. | A repair must follow the defect class; generic coverage is not session-close total-return fitness. |
| [`EquitySnapshot`](https://github.com/JaredTambala/Trader/blob/main/src/trader/market_data/equity/snapshots.py), [`snapshot_store`](https://github.com/JaredTambala/Trader/blob/main/src/trader/market_data/equity/snapshot_store.py), [`corporate_actions`](https://github.com/JaredTambala/Trader/blob/main/src/trader/market_data/equity/corporate_actions.py) | Source-aware immutable capture, content verification, no mutable replay fallback, point-in-time action arithmetic. | Add acquisition-to-capture integration, correction lineage/impact and the proposed signal's derivation profile; source extraction alone does not establish historical knowledge. |
| [`DataQualificationService`](https://github.com/JaredTambala/Trader/blob/main/src/trader_console_api/services/data_qualifications.py), [`jobs`](https://github.com/JaredTambala/Trader/blob/main/src/trader_console_api/repositories/data_qualification_jobs.py), [`source repository`](https://github.com/JaredTambala/Trader/blob/main/src/trader_console_api/repositories/data_qualifications.py) | Existing-data-only worker, bounded reads, lease fencing, atomic artifacts/scope/receipt/job publication, stale-source detection. | Corporate actions/total returns are explicitly unqualified; 32 symbol/session explicit-policy bound is not the 3 × 64 profile. New bounded aggregation and pinned retry inputs are required. |
| [`backtest_executions`](https://github.com/JaredTambala/Trader/blob/main/src/trader_console_api/repositories/backtest_executions.py), [`worker`](https://github.com/JaredTambala/Trader/blob/main/src/trader_console_api/worker.py) | No automatic replay of reserved runs; exact-run completion repair primitive. | `reconcile_completed` requires its caller to verify producer evidence. The inspected normal router/service surface does not expose the full authenticated inspect/resolve workflow; repository tests and a campaign script are not that product path. |
| [`checkpointing and recovery`](_packages/trader_agents/checkpointing_and_recovery.md), [`agent worker`](https://github.com/JaredTambala/Trader/blob/main/src/trader_console_api/agent_session_worker.py) | Session writer fencing, pinned checkpoints, accepted-receipt recovery, stale-attempt handling. | Public conversation recovery must use canonical effects/receipts; the diagnostic event stream is not a transactional outbox. Existing real-model gate remains unresolved. |
| [`target netting`](https://github.com/JaredTambala/Trader/blob/main/src/trader/portfolio/targets/models.py), [`runtime recovery`](_packages/trader/runtime_hot_path_and_reconciliation.md), [`paper projection`](https://github.com/JaredTambala/Trader/blob/main/src/trader_console_api/services/paper_runtime.py) | Pending-symbol block, confirmed-fill delta handling and strict targeted broker lookup. | Keep unavailable distinct from empty target; implement weight/pending bridge and reconciliation telemetry in their existing tasks. No wholesale broker rewrite is justified by this review. |

#### Build ownership and sequence

The review reuses existing completed primitives and open qualification work. Four additional independently assignable
items were created in Trader Work Items; all remain Backlog. Their technical authority is this review and the owning
Data/operation designs, rather than a competing specification inside a ticket.

| Work item | Boundary and dependency |
| --- | --- |
| [TRD-710 — Durable attributable acquisition](https://app.notion.com/p/418e5fade831813b9948f535db4d150f) | Exact source/authority, enforced bounds, Data operation/chunk journal and recovery. DR-01–05 and acquisition cancellation. Reuse shared adapters, normalization and load evidence. |
| [TRD-711 — Correction lineage and impact](https://app.notion.com/p/418e5fade8318125a348c3c02c39c5f1) | Successor/diff/qualification/publication and dependent-research review. DR-07/09/10. Retained correction fixtures permit independent progress; provider-backed repair uses710. |
| [TRD-712 — Session-close input qualification](https://app.notion.com/p/418e5fade83181ccbebfe849d85d612b) | Data-side profile/derivation/whole-scope publication, DR-06–08, after TRD-694's semantic contract.694 retains signal/composite meaning and output ownership. Source-aware fixtures permit work before provider access is available. |
| [TRD-713 — Authenticated research recovery](https://app.notion.com/p/418e5fade83181a98f3bd55f28bb25e1) | Inspect and resolve exact ambiguous research runs, with authority, verification and resolution receipts; DR-11/12. Reuse worker and repository primitives; TRD-699 keeps producer cancellation. |
| Existing TRD-703/706/707 | Present Data state/correction and operation recovery in the approved workbench; show real allowed actions, source/fitness differences and unresolved outcomes. Full presentation acceptance depends on the relevant services above. |
| Existing TRD-24/25/26,380 and708 | Production-boundary, real-model Coordinator–Data, recovery, conversational journey and replacement Console gates. Extend their scenarios; do not replace them with passing mocked service tests. |
| Existing TRD-683 and195 | Weight-to-order/pending-intent reconciliation and operational heartbeat/reconciliation evidence. Keep separate from first authoring readiness. |

Completed shared normalization (TRD-495), diagnostic work (522), snapshot quality (413), qualification worker (637),
backtest worker (272) and bounded ResearchJob campaign (334) remain complete for their delivered scope. New contracts
must receive direct, persistence, cross-package, MCP and package documentation checks appropriate to the change.
Actual provider/model/browser acceptance is reported separately from deterministic tests.

Implementation can begin on deterministic component authoring with synthetic fixtures and on the retained-data
contracts. Real-history acceptance additionally needs source access, session-close/action qualification and bounded
acquisition/recovery. Correction support is required before claiming the full data-maintenance journey; the UI must
expose unsupported repair honestly until then. Broker/account work gates the operational journey, not research-only
authoring. Full conversational release still requires the admitted real-model/specialist campaign.

### Audit method and implementation evidence

Audit baseline: Git HEAD `f165e4e70f458e18dab3e99427c5e63e7d7be2f8`, plus the existing working tree inspected on
14 November 2026. The predictive-evaluation modules and several associated documents were already modified or
untracked when this audit began. Their bounded local implementation is identified below; this is not evidence that
they are committed, deployed or available through Console/MCP. No production implementation was changed by this audit.

Evidence is separated into production UI/API behaviour, deterministic service/runtime support, notebook/example proof,
and integrated/model/scientific qualification. Existing tests were inspected, and the specifically listed checks were
rerun. A navigation entry, type name or passing test with doubles is not a completed product journey.

| Requirements | Existing behaviour and evidence | Gap exposed by this audit |
| --- | --- | --- |
| RW-01–04, RW-27 | [Workspace context](https://github.com/JaredTambala/Trader/blob/main/apps/trader-console/src/features/shell/workspace-context.ts), [market-data workspace](https://github.com/JaredTambala/Trader/blob/main/apps/trader-console/src/features/market-data/market-data-workspace.tsx), [candlestick chart](https://github.com/JaredTambala/Trader/blob/main/apps/trader-console/src/features/market-data/chart.tsx), and [saved-scope routes](https://github.com/JaredTambala/Trader/blob/main/src/trader_console_api/routers/saved_data_scopes.py) implement substantive browsing, qualification, save/reopen and handoff. | Reuse those paths. Context lacks conversation, signal/allocator revisions and source-decision selection. The general research Library is absent. Comparison discovery loads only the first 50 runs/views; review discovery is bounded at 100 without a complete collection browser. Saved-scope filtering only covers loaded items. |
| RW-05, RW-20 | [Hypothesis services](https://github.com/JaredTambala/Trader/blob/main/src/trader_console_api/services/hypothesis_briefs.py) retain immutable human briefs; [next decisions](https://github.com/JaredTambala/Trader/blob/main/src/trader_research/governance/next_decisions.py) retain post-run reject/refine/continue choices with exact evidence. | Add pre-run reusable-item adoption and working-item associations. A post-run decision requires a backtest and review/blocked basis; inventing those records to accept a signal definition would misstate its meaning. |
| RW-06–08, RW-11 | [Implementation kinds](https://github.com/JaredTambala/Trader/blob/main/src/trader_research/experiments/implementations/domain.py), methodology signal manifests/fixtures, [closed strategy inputs](https://github.com/JaredTambala/Trader/blob/main/src/trader/strategies/inputs.py) and [function adapter](https://github.com/JaredTambala/Trader/blob/main/src/trader_research/experiments/implementations/function_adapter.py) provide reusable components and universe-level Python extension seams. | These foundations do not deliver versioned cross-sectional composite authoring, independent allocator selection or their full lifecycle. [Public representative authoring](https://github.com/JaredTambala/Trader/blob/main/src/trader_research/experiments/implementations/authoring.py) explicitly says “Python authoring supports strategy or risk_manager”; extend the managed author/check/revise boundary rather than claim all signal infrastructure is absent. |
| RW-06–08, RW-15 | [StrategyHost](https://github.com/JaredTambala/Trader/blob/main/src/trader/strategies/host.py) materializes bounded history and builds declared providers before strategy evaluation; [StrategyInput](https://github.com/JaredTambala/Trader/blob/main/src/trader/strategies/inputs.py) validates its own timestamps and output size. | A reproduced correctness defect: the host uses the strategy's lookback without satisfying a larger provider requirement, and does not cross-check returned input cutoff/scope against the actual context. Future-dated and wrong-scope values reached the strategy in the audit probe. This needs a separate fix before relying on the boundary for composites. |
| RW-09–10 | The 14 November audit inspected an uncommitted evaluator at `src/trader_research/experiments/predictive/`. Its scope was one symbol and a continuous-return outcome, with prospective protocol, chronology, inference, diagnostics and search history. | Multi-instrument component/composite evaluation, independent review and product integration remain. The [equity programme qualification boundary](product_state.md#equity-programme-qualification-boundary) explains what the forecast and allocation demonstrations establish. The cross-sectional notebooks do not qualify a reusable evaluation service or the proposed Console workflow. |
| RW-11–13 | [Supplied forecast replay](https://github.com/JaredTambala/Trader/tree/main/src/trader_research/experiments/forecasts) retains immutable inputs; [target strategy](https://github.com/JaredTambala/Trader/blob/main/src/trader_standard/strategies/target_rebalance.py) and [target-book contracts](https://github.com/JaredTambala/Trader/blob/main/src/trader/portfolio/targets/models.py) translate declared targets using account/pending state. The [fixed-forecast allocation tutorial](_packages/trader_research/tutorial.md#hold-forecasts-fixed-while-comparing-allocators) demonstrates a notebook comparison. | Supplied forecast replay is return-valued, so it cannot silently become a signed-rank tape. Extend typed observations/admission for score policies, reusable AllocationPolicy contracts, managed authoring and retained allocation traces. Keep unavailable input distinct from the adapter's valid flat target book. |
| RW-13–16 | [BacktestDefinition](https://github.com/JaredTambala/Trader/blob/main/src/trader_console_api/contracts.py), [authoring workspace](https://github.com/JaredTambala/Trader/blob/main/apps/trader-console/src/features/backtest-authoring/backtest-authoring-workspace.tsx), immutable strategy/risk specifications and core recorded-open replay are reusable. | Console composition selects admitted strategy/risk implementations, not independent signal and allocator versions. Its authoring contract/UI still fixes completed-bar-close execution with zero latency. Add explicit recorded-open policy integration and component binding; arbitrary latency is not a substitute. |
| RW-17 | [Execution routes](https://github.com/JaredTambala/Trader/blob/main/src/trader_console_api/routers/backtest_executions.py) and worker persist submit/status/progress. ResearchJob and agent-session lifecycles already have cancellation/recovery machinery within their own boundaries. | Ordinary Console backtests expose submit/get/list and a UI “Stop polling” control, not durable producer cancellation. Worker task cancellation explicitly does not establish producer stop. Reuse suitable lifecycle machinery behind an authenticated command with race/restart and partial-evidence semantics. |
| RW-18–19 | [Review workspace](https://github.com/JaredTambala/Trader/blob/main/apps/trader-console/src/features/backtest-review/backtest-review-workspace.tsx) exposes account/performance, risk, fills, observations and human decisions; [comparison services](https://github.com/JaredTambala/Trader/blob/main/src/trader_console_api/services/comparison_views.py) retain compatible run selections and exclusions. | Add the component-score → composite → allocation decision projection and source-candle drilldown. Saved comparison compatibility does not prove the same signal sequence or declared comparison axis. Diagnostic plans need deterministic producers, independent review and bounded Coordinator integration. |
| RW-20, RW-24–25 | Exact artifact identity, immutable hypothesis/next-decision lineage, actor-derived human commands, public-state projection and worker receipts already exist. | Extend these patterns to reusable signal/allocator adoption, retained comparisons and public conversations. Preserve negative, rejected, failed, partial and superseded records; adoption and scientific status cannot collapse into one “Accepted” flag. |
| RW-21–23 | [ResearchSession](https://github.com/JaredTambala/Trader/blob/main/src/trader_research/governance/agentic/domain.py) is an immutable boundary for one agentic run; [runtime resume](https://github.com/JaredTambala/Trader/blob/main/src/trader_agents/application/runtime.py) handles pending interrupts and returns an existing terminal result. The actual [Coordinator](https://github.com/JaredTambala/Trader/blob/main/src/trader_agents/coordination/coordinator.py) injects Data Research and Strategy Engineering. | Add continuing conversation/turn context that can begin before an implementation exists. Session schema2 now requires explicit purpose: component authoring begins without an implementation, while strategy research retains exactly one implementation specification/ref; resume rejects “research session is not awaiting operator input”. Methods study design and independent evaluation are design responsibilities with separate runtime qualification. |
| RW-24–26 | [Console agent commands](https://github.com/JaredTambala/Trader/blob/main/src/trader_console_api/services/agent_sessions.py), [agent worker](https://github.com/JaredTambala/Trader/blob/main/src/trader_console_api/agent_session_worker.py), checkpoint ownership/fencing and typed MCP policy preserve bounded authority and ambiguous outcomes. | Reuse them; do not introduce a competing writer or persist hidden reasoning. Real-model qualification remains open: the [Coordinator design](_plans/agent_designs/research_coordinator.md) records failed ambiguity/profile gates. The complete dialogic research loop needs its own real-service/browser/restart and genuine-model evidence. |

The input-provider defect is narrower than “closed inputs are absent.” `StrategyHost.required_lookback` returns the
strategy requirement; `_evaluate` passes that value to context materialization; `_with_provider_inputs` verifies the
provider's declared scope and container type but appends its returned values without comparing their timestamps and
scope to the context. `StrategyInput` rejects availability after its own cutoff, which still allows a provider to
claim both dates are in the future relative to the host. The regression must exercise the host boundary with a provider
requiring 20 observations and a strategy requiring two, then reject future/wrong-scope outputs before strategy code,
evidence persistence or orders. Normal valid-provider and provider-free behaviour must remain covered.

At the audited revision, a separate verification defect affected the public frozen-study example. [Its specification call](https://github.com/JaredTambala/Trader/blob/f165e4e70f458e18dab3e99427c5e63e7d7be2f8/examples/frozen_study.py#L61)
passed `parameters={}` after the [shared authoring helper](https://github.com/JaredTambala/Trader/blob/f165e4e70f458e18dab3e99427c5e63e7d7be2f8/examples/python_research_journey.py#L75) declared `qty`
required. With worker isolation functioning, the service rejected the missing parameter and ten study-protocol
fixtures could not reach their assertions. TRD-701 tracked explicit parameter binding and restored example qualification.
This failure occurred before the fixtures exercised the protocol's freeze/amend protections.

### Planning reconciliation and build boundaries

This is a dated requirement-to-work map, not a second live backlog. The linked Notion items own current sequencing,
assignment and delivery evidence. The audit uses [TRD-658](https://app.notion.com/p/405e5fade831815a9cdffd5fa547754e)
for the product/interface definition; production implementation remains separate.

Reuse and extend the following existing work instead of recreating it:

- **Workspace and conversation UI:** [TRD-656](https://app.notion.com/p/405e5fade83181c2a6cfd29af7043488) now includes qualification of
  the continuing conversation in the shared workspace, with [TRD-653](https://app.notion.com/p/405e5fade831819d93eac7658be280c8)
  retaining comparison-pane ownership. Earlier completed context/shell/data/review tasks remain valid for their delivered scope.
- **Scientific reports, review and use:** [TRD-675](https://app.notion.com/p/409e5fade83181a2986ffe1d80cbecc3),
  [TRD-676](https://app.notion.com/p/409e5fade83181e28804cb3f73f7c9d5),
  [TRD-659](https://app.notion.com/p/409e5fade831813eadcee8395ed0d786) and
  [TRD-678](https://app.notion.com/p/409e5fade83181179d21dbc4dbd87e64) already own independent evidence and scoped admission.
- **Signal/forecast and allocation semantics:** [TRD-677](https://app.notion.com/p/409e5fade831811c9999d1bebc2fcfc0) and
  [TRD-679](https://app.notion.com/p/409e5fade83181d482e5e733631060f9) must distinguish explicitly typed rank/score policies
  from expected-return optimization. TRD-679 has been clarified to admit
  explicitly typed score policies while still rejecting untyped values and silent score-to-return conversion.
- **Allocation traces, strategy bridge and comparisons:** [TRD-682](https://app.notion.com/p/409e5fade83181b1b31df3d5ebf09af6),
  [TRD-683](https://app.notion.com/p/409e5fade83181408b0bdc1622f1758e),
  [TRD-684](https://app.notion.com/p/409e5fade831813583f6c4509fc00420) and
  [TRD-685](https://app.notion.com/p/409e5fade8318187bb33c478ee34ea2d) cover the semantic integration. Existing E5/E6
  work such as [TRD-477](https://app.notion.com/p/3fae5fade8318136847bd660b745009a) remains programme-specific acceptance.
- **Human and agent adapters:** [TRD-686](https://app.notion.com/p/409e5fade8318106b4a3cad9a0bec3d3),
  [TRD-687](https://app.notion.com/p/409e5fade8318119b8c5ce41e08b23c4) and
  [TRD-688](https://app.notion.com/p/409e5fade831819f8e8df82f7cce37ae) own product/tool composition over the same services.
  [TRD-5](https://app.notion.com/p/3d0e5fade831818cb0eff844590e3f3b) retains the actual Coordinator model gate.

The uncovered work is split into independently verifiable build boundaries: the provider-input correctness fix;
continuing public conversation/turn lifecycle; reusable signal/composite definitions; managed signal/allocator
authoring and adoption; capped equal/proportional score baselines; multi-instrument predictive evaluation;
recorded-open Console integration; durable Console backtest cancellation; scalable research Library/collection
navigation; and repair of the frozen-study example discovered during verification. The initial ten records below
were created in Backlog. The UI scope clarification adds TRD-702–708 above, bringing the audit to seventeen new
build items at that point. The agentic interaction clarification adds TRD-709 above, bringing the total to eighteen.
These tables record scope at audit time, not live status.

| New item | Requirement coverage | Delivery prerequisite |
| --- | --- | --- |
| [TRD-692 — Enforce provider history and actual context boundaries before strategy evaluation](https://app.notion.com/418e5fade83181039361ff8eb95d8e15) | RW-06–08, RW-15 | Existing implemented baseline; no new prerequisite |
| [TRD-693 — Persist continuing research conversations and typed turns across bounded attempts](https://app.notion.com/418e5fade8318185a6d0c5eedbbdd801) | RW-05, RW-21–25 | [TRD-658](https://app.notion.com/405e5fade831815a9cdffd5fa547754e) |
| [TRD-694 — Define reusable signed-score signals and versioned composite contracts](https://app.notion.com/418e5fade83181f99035f0f447cffe9a) | RW-06–08, RW-10, RW-14 | [TRD-658](https://app.notion.com/405e5fade831815a9cdffd5fa547754e) |
| [TRD-695 — Extend managed author-check-revise and human adoption to signals and allocation methods](https://app.notion.com/418e5fade8318147b8bef4873bcb63a0) | RW-08, RW-20, RW-24–25 | [TRD-692](https://app.notion.com/p/418e5fade83181039361ff8eb95d8e15), [TRD-694](https://app.notion.com/p/418e5fade83181f99035f0f447cffe9a), [TRD-679](https://app.notion.com/409e5fade83181d482e5e733631060f9) |
| [TRD-696 — Implement capped equal and proportional signed-score allocation baselines](https://app.notion.com/418e5fade83181b5931bc04bfc2ec7fa) | RW-11–13 | [TRD-679](https://app.notion.com/409e5fade83181d482e5e733631060f9), [TRD-677](https://app.notion.com/409e5fade831811c9999d1bebc2fcfc0), [TRD-694](https://app.notion.com/p/418e5fade83181f99035f0f447cffe9a) |
| [TRD-697 — Qualify multi-instrument predictive evaluation of components and composites](https://app.notion.com/418e5fade831813ea155fa6bab0da700) | RW-09–10 | [TRD-694](https://app.notion.com/p/418e5fade83181f99035f0f447cffe9a), [TRD-670](https://app.notion.com/409e5fade83181e39a50c44e7510fd1d), [TRD-671](https://app.notion.com/409e5fade8318155bb3ef5b76221ed10), [TRD-672](https://app.notion.com/409e5fade83181e6a6c5d9659d99508c), [TRD-673](https://app.notion.com/409e5fade831818b9c45d6b554cb6124), [TRD-674](https://app.notion.com/409e5fade8318185964ac4f77b06f401) |
| [TRD-698 — Expose recorded session-open execution through Console strategy authoring](https://app.notion.com/418e5fade831818d8e13f9cec280f71c) | RW-14–16 | Existing implemented baseline; no new prerequisite |
| [TRD-699 — Add durable authenticated producer cancellation for Console backtests](https://app.notion.com/418e5fade83181a19f33fb0c03ffba40) | RW-17, RW-25 | Existing implemented baseline; no new prerequisite |
| [TRD-700 — Add a research Library with complete filterable and paged collections](https://app.notion.com/418e5fade83181e283afd3a500c2c293) | RW-01, RW-03–04, RW-20, RW-27 | [TRD-694](https://app.notion.com/p/418e5fade83181f99035f0f447cffe9a), [TRD-695](https://app.notion.com/p/418e5fade8318147b8bef4873bcb63a0) |
| [TRD-701 — Repair frozen-study example parameter binding and restore protocol qualification](https://app.notion.com/p/418e5fade8318196b6abd1943632a306) | RW-16 | Existing implemented baseline; no new prerequisite |

Two design reconciliations precede implementation. The older Console plan treats Agent Sessions as a separate
secondary workspace; this discovery requires dialogue across the research journeys, while keeping each job bounded.
The user-facing “research supervisor” maps to the canonical **Research Coordinator**, not the separately named legacy
Quant Research Supervisor. Reconcile the working-tree portfolio-role wording with that identity rather than create a
second conversational agent. Update the general agent principles and owning Coordinator record when specifying the
new entry/context, turn persistence, termination and concurrency contracts; this product audit does not claim those
architecture changes are already implemented.

Delivery order follows the dependencies: fix the provider boundary and define semantic/version contracts; extend
authoring/adoption and typed observation/allocator support; bind the composition to existing strategy/risk/accounting;
expose timing, cancellation, collections and producer-backed review; connect ongoing dialogue and bounded diagnosis;
then qualify the full worked loop, recovery cases and real-model behaviour. UI/context work can proceed against explicit
contracts in parallel. Independent scientific evaluation and the programme studies retain their own acceptance gates;
an exploratory loop must display missing evidence honestly rather than wait for every future optimizer.

### Verification of this audit

The Data/recovery follow-up changed only `docs/product_intent.md`, `plans/agent_designs.md`,
`plans/agent_designs/data_research.md` and `plans/agent_designs/long_running_operation_model.md`. Existing Data,
source/capture, session/action, execution-repository and worker checks passed **81 tests** (5.30s). The required
documentation/source-excerpt suite passed **45 tests** (21.28s). Each reported one existing
`websockets.legacy` deprecation warning. Exact commands:

```text
UV_CACHE_DIR=/tmp/trader-audit-uv uv run --no-sync pytest tests/trader/market_data/test_backfill.py tests/trader_research/data/test_ensure_loaded.py tests/trader/market_data/test_quality_gaps.py tests/trader/market_data/test_snapshots.py tests/trader/market_data/test_sessions.py tests/trader/market_data/test_corporate_actions.py tests/trader_console_api/repositories/test_data_qualification_source_reads.py tests/trader_console_api/repositories/test_execution_persistence.py tests/trader_console_api/services/test_backtest_worker.py -q -o addopts='' -o faulthandler_timeout=30
UV_CACHE_DIR=/tmp/trader-audit-uv uv run --no-sync pytest tests/cross_package/documentation/test_package_documentation.py tests/cross_package/documentation/test_agent_orchestration_docs.py tests/cross_package/documentation/test_controlled_qualification_docs.py tests/cross_package/documentation/test_research_capability_docs.py tests/cross_package/documentation/test_research_roadmap_docs.py -q -o addopts=''
python /tmp/trader-data-recovery-design-check.py
git diff --check
git status --short
```

The first focused command, without `faulthandler_timeout`, stalled after 58 checks in the sandbox and was terminated;
it is not a passing run. The complete unchanged test selection passed with working process permissions. A diagnostic
`--collect-only -q -o addopts=''` invocation over the same nine modules collected 81 tests. The design check verified
27 RW,12 UI,13 AI definitions,14 ordered DR scenarios and131 local links across the seven accumulated design documents;
local heading anchors were also inspected. Whitespace passed and status was reviewed. These are existing-foundation
and design checks, not implementation of DR-01–14 or a new failure-injection campaign.

TRD-658 owns the completed design follow-up; TRD-710–713 remain Backlog. Existing703/706/694/24/26/380 and the
Console/alpha/first-slice initiatives were reconciled without promoting implementation or model qualification.
No active package behavior, usage, tutorial, API or executable example changed, so those implementation documents
were left unchanged. Postgres integration was intentionally not run: the guarded `PG_TEST_*` variables and
`TRADER_AGENTS_ARTIFACT_TEST_DSN` were absent. No real provider, browser, model, lint, notebook, packaging or broker
campaign was needed or claimed for this design-only change. Pre-existing Console typing, research code/docs,
predictive examples/tests, trajectory files, design DOCX and earlier target-document edits remain preserved in the
working tree. The only newly modified paths this turn are the Data and durable-operation target records. No new
repository files, staging, commit or product implementation.

The authoring-contract follow-up changed only the same five target/requirements documents. The focused existing
foundation checks below passed **17 tests** (25.38s); they cover strategy/risk authoring, corporate-action returns and
maintained method contracts, not implementation of the proposed signal/allocator slice. The required five-module
documentation command recorded below also passed **45 tests** (19.65s), including the new verified source excerpts.
Each suite reported one existing `websockets.legacy` deprecation warning.

```text
UV_CACHE_DIR=/tmp/trader-audit-uv uv run --no-sync pytest tests/trader_research/experiments/test_python_authoring.py tests/trader/market_data/test_corporate_actions.py tests/trader_research/methodology/test_math_method_contracts.py -q -o addopts=''
python /tmp/trader-authoring-reference-check.py
python /tmp/trader-specialist-design-check.py
git diff --check
git status --short
```

The temporary reference script checked 14 arithmetic assertions, including returns, ranks, caps, residual cash and
round-half-even boundaries; it does not implement or exercise a Trader component. The definition/link check verified
27 RW, 12 UI and 13 AI definitions and 99 local link targets. Whitespace checks passed and the working tree was reviewed.
TRD-658 retained design/audit ownership; existing TRD-69/694/679/695/696/688/709/707 and the alpha-research initiative
were reconciled without marking implementation delivered. No runtime, API, package usage/tutorial/example or UI
behavior changed; full browser, model, Postgres, lint, notebook and wheel campaigns were intentionally not run.

After specialist integration was specified as AI-11–13, the complete five-module documentation command below passed
**45 tests**, with one existing `websockets.legacy` deprecation warning (19.41s). The definition-scoped check
`python /tmp/trader-specialist-design-check.py` verified 27 RW, 12 UI and 13 AI definitions and 74 local link targets
across the five edited documents. `git diff --check` passed and `git status --short` was reviewed. Existing TRD-69/54,
695/688/709/707/380 and the Methods/Coordinator initiatives were reconciled; no duplicate build item was created.
This follow-up changes target requirements and design records only. Package usage/tutorials, implementation, prototype
and runtime authority are unchanged; frontend, model, Postgres, Python lint, notebook and packaging checks were not
rerun. Pending specialist charters and real-model gates remain visible prerequisites.

After AI-01–10 and the shared/Coordinator target records were added, the same complete documentation command passed
**45 tests** again. Ten ordered agentic requirement IDs, local links in all three edited documents and
`git diff --check` were verified. This is requirements and target-design evidence; it is not a real-model campaign or
an implementation of the newly specified interactions.

After the UI replacement scope was added, the complete five-module documentation command below was rerun with
working managed-worker permissions: **45 passed**. The follow-up also checked the twelve ordered UI requirement IDs,
local link targets and `git diff --check`. This follow-up changes requirements and planning only; no frontend/runtime
implementation or prototype changed, so browser, frontend test, model and Postgres campaigns were not rerun for it.

These checks concern the inspected working tree, including the pre-existing predictive implementation. They do not
qualify the proposed end-to-end product. All commands below ran from the repository root except the frontend command,
which ran from `apps/trader-console`. Test source inspected without a completed execution is not a new pass claim.

- **Frontend: 67 tests across seven files passed.** Workspace context, candles, inventory, data exploration, authoring,
  comparisons and review were checked with the following command:

  ```text
  /home/jared/.nvm/versions/node/v24.20.0/bin/node node_modules/vitest/vitest.mjs run tests/workspace-context.test.ts tests/market-data-chart.test.ts tests/dataset-inventory.test.tsx tests/market-data-workspace.test.tsx tests/backtest-authoring-workspace.test.tsx tests/comparison-workspace.test.tsx tests/backtest-review-workspace.test.tsx
  ```

- **Research/account foundations: passed, exit 0.** The configured quiet output suppressed the count. This includes
  real runner/DuckDB accounting tests and local predictive code; it is not production Postgres or scientific evidence.

  ```text
  UV_CACHE_DIR=/tmp/trader-audit-uv uv run --no-sync pytest tests/trader_research/experiments/test_supplied_forecasts.py tests/trader/portfolio/test_target_netting.py tests/trader/backtest/test_matched_accounts.py tests/trader_research/experiments/test_predictive_evaluation.py tests/trader_research/methodology/test_predictive_inference.py -q
  ```

- **Initial managed study setup: environment-blocked.** Ten study-protocol fixtures errored because bubblewrap could not
  create a NETLINK_ROUTE socket (`Operation not permitted`). This is not an assertion failure or a successful managed
  execution qualification. The other modules passed; the four unaffected modules were rerun separately below.
  The later run with working worker permissions exposed a different fixture defect, recorded after the initial attempts.

  ```text
  UV_CACHE_DIR=/tmp/trader-audit-uv uv run --no-sync pytest tests/trader_research/experiments/test_decision_inputs.py tests/trader_research/experiments/test_function_adapter.py tests/trader_research/experiments/test_prediction_strategy_bindings.py tests/trader_research/experiments/test_study_protocols.py tests/trader_research/methodology/test_signal_diagnostics.py -q
  ```

- **Closed inputs, function adapters, prediction bindings and descriptive diagnostics: 17 passed.**

  ```text
  UV_CACHE_DIR=/tmp/trader-audit-uv uv run --no-sync pytest tests/trader_research/experiments/test_decision_inputs.py tests/trader_research/experiments/test_function_adapter.py tests/trader_research/experiments/test_prediction_strategy_bindings.py tests/trader_research/methodology/test_signal_diagnostics.py -q -o addopts=''
  ```

- **Provider boundary: defect reproduced, exit 0.** A read-only fixture probe used `NoOpEventStore`, declared provider
  history 20 against strategy history 2, and supplied wrong-scope inputs with both timestamps one day after the actual
  context. It observed history 2 and all three invalid values reaching strategy code. The probe is retained locally at
  `/tmp/trader-audit-provider-boundary-probe.py`; the durable defect, mechanism and regression criteria are TRD-692.

  ```text
  PYTHONPATH=/home/jared/Trader UV_CACHE_DIR=/tmp/trader-audit-uv uv run --no-sync python /tmp/trader-audit-provider-boundary-probe.py
  ```

- **Initial agent lifecycle and human decision attempts: incomplete.** The ordinary uv attempt failed before pytest
  because the default cache was read-only. A direct Python attempt produced no result and was interrupted (exit 130).
  The following plugin-disabled attempt also produced no output before its timeout (exit 124); the cause was not
  diagnosed at that stage. No passing claim is based on these attempts; the completed project-environment rerun follows.

  ```text
  uv run pytest tests/trader_agents/application_runtime/test_interrupt.py tests/trader_agents/application_runtime/test_cancellation.py tests/trader_agents/coordination/test_coordinator_graph_lifecycle.py tests/trader_console_api/services/test_agent_sessions.py tests/trader_console_api/services/test_agent_session_worker.py tests/trader_research/governance/test_next_decisions.py tests/trader_research/governance/test_blocked_next_decisions.py -q
  .venv/bin/python -m pytest tests/trader_agents/application_runtime/test_interrupt.py tests/trader_agents/application_runtime/test_cancellation.py tests/trader_agents/coordination/test_coordinator_graph_lifecycle.py tests/trader_console_api/services/test_agent_sessions.py tests/trader_console_api/services/test_agent_session_worker.py tests/trader_research/governance/test_next_decisions.py tests/trader_research/governance/test_blocked_next_decisions.py -q
  PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 timeout 90 .venv/bin/python -m pytest tests/trader_agents/application_runtime/test_interrupt.py tests/trader_agents/application_runtime/test_cancellation.py tests/trader_agents/coordination/test_coordinator_graph_lifecycle.py tests/trader_console_api/services/test_agent_sessions.py tests/trader_console_api/services/test_agent_session_worker.py tests/trader_research/governance/test_next_decisions.py tests/trader_research/governance/test_blocked_next_decisions.py -q
  ```

- **Completed study/agent/governance rerun: 66 passed, ten fixture setup errors.** With the project environment and
  working managed-worker permissions, the agent lifecycle, Coordinator graph, Console session/worker and human-decision
  checks completed. All ten errors came from the frozen-study fixture's missing `qty` parameter, now tracked by TRD-701.
  This result supersedes the earlier inability to execute these checks, without claiming a clean study-protocol suite.

  ```text
  UV_CACHE_DIR=/tmp/trader-audit-uv uv run --no-sync pytest tests/trader_research/experiments/test_study_protocols.py tests/trader_agents/application_runtime/test_interrupt.py tests/trader_agents/application_runtime/test_cancellation.py tests/trader_agents/coordination/test_coordinator_graph_lifecycle.py tests/trader_console_api/services/test_agent_sessions.py tests/trader_console_api/services/test_agent_session_worker.py tests/trader_research/governance/test_next_decisions.py tests/trader_research/governance/test_blocked_next_decisions.py -q -o addopts=''
  ```

- **Required documentation checks: 44 passed initially; the remaining doctest check passed on retry.** The initial
  doctest failure was worker startup under restricted permissions. Rerunning that check with functioning worker
  permissions passed; all 45 checks therefore have passing execution evidence across the two runs.

  ```text
  UV_CACHE_DIR=/tmp/trader-audit-uv uv run --no-sync pytest tests/cross_package/documentation/test_package_documentation.py tests/cross_package/documentation/test_agent_orchestration_docs.py tests/cross_package/documentation/test_controlled_qualification_docs.py tests/cross_package/documentation/test_research_capability_docs.py tests/cross_package/documentation/test_research_roadmap_docs.py -q -o addopts=''
  UV_CACHE_DIR=/tmp/trader-audit-uv uv run --no-sync pytest tests/cross_package/documentation/test_package_documentation.py::test_doctest_examples_execute -q -o addopts=''
  ```

- `git diff --check` passed. Local Markdown link targets in this section were checked for existence. The inspected
  dependency graph contains no cycle among the new items and their known prerequisites. `git status --short` was
  reviewed; this audit and its clarifications change `docs/product_intent.md`, `plans/agent_designs.md` and
  `plans/agent_designs/research_coordinator.md`, `plans/agent_designs/quantitative_methods.md` and
  `plans/agent_designs/strategy_engineering.md`. Pre-existing tracked/untracked research implementation,
  documentation, generated Console typing, trajectory logs and the design DOCX were retained unchanged.

PostgreSQL, historical-data ingestion,
real-model and full browser/backend qualification were intentionally not rerun for this documentation task. No Python,
package API, tutorial workflow or executable example was changed, so Python lint, packaging and notebook qualification
were not applicable. The existing package documentation remains authority for current behaviour; target architecture
updates are explicit acceptance work on the linked build items.

## Human-authored vision

> Trader is ultimately serving multiple purposes. It is supposed to be a functional, traceable, auditable, platform
> for exploring financial data, building trading strategies, and ultimately, deploying them to a real trading
> environment. That's what the platform is at its core. On top of this, we have three high-value components: a
> console to enable interaction with data, and the construction, execution, and review of both backtests and live
> trading; an multi-agent system enabling powerful workflows for this research process, enabling me to automate
> significant parts of the process of ideating strategies, executing them, comparing them, and testing them for
> statistical signficance and robustness as necessary; an MCP server which enables these agents to interact with
> the core platform.
>
> Trader is being built for multiple reasons. I have graduated MSc Mathematical Finance and want to explore
> real-world trading. I am an experienced software engineer, and so want to use my education and experience to build
> real evidence of my ability to work in quantitative development.

The core platform supplies the data, strategy, execution, and evidence foundations. The Console is the human-facing
interface; the agent system carries out bounded research workflows; MCP gives those agents governed access to the
platform. The personal outcome is substantive evidence of quantitative development ability and a way to explore
real-world trading. These are distinct reasons for building Trader, and both should influence what is worth doing.

## Current capability boundaries

The recent delivery tranche has closed several deterministic boundaries while leaving the product journey gates
explicit. Data discovery/evidence, exact scope handoff, replay identity, and the successful data-to-backtest Console
journey are implemented and qualified. Agent trajectory retention, UJ-07 specialist evidence, UJ-09 review/decision
surfaces, and the UJ-08 proposal/approval boundary are also qualified as deterministic slices. The long-running
operation decision is accepted: backtest, optimisation, walk-forward, and training use one durable `ResearchJob`
contract with fail-closed ambiguity and reconciliation states.

The remaining product claims are separate: the reviewed model candidate has not passed the controlled behavior gate;
The UJ-08 audit identified the need for a governed protocol handoff and independent
Evaluation/Robustness producers for its single-backtest scope. The deterministic
MCP admission, validated backtest, durable fault/recovery, and missing-review
boundaries are covered by a retained campaign. Its blocked outcome is
reconstructable after restart; it does not establish independent scientific
review. One unified cross-journey evidence chain remains open. The deterministic
evidence-join contract covers proposal, approval, scope, strategy, run, review,
decision, and retained trajectory identities. These are capability limits, not reasons to downgrade the
deterministic evidence already delivered.

## Candidate user journeys

The 14 October 2026 [journey-completion audit](https://app.notion.com/p/3f9e5fade831815ea79df1ce000e5871)
maps the remaining acceptance to atomic Notion work items, including prerequisites outside the agent integration
tranche. The dated audits below retain their narrower evidence boundaries; a delivered service or test fixture does
not establish that Jared can complete the corresponding journey through the Console.

The Console operates an existing research session but cannot yet create or start one. Manual research now exposes
immutable hypothesis capture/acceptance, admitted-version selection and retained comparison, exact candidate creation,
prospective exploratory proposal authoring, separate human approval and canonical candidate-job submission. The actual
worker/browser/restart qualification is required for the joined manual journey; these surfaces do not establish
controlled model behavior or scientific validity. The maintained-catalogue backtest authoring path remains separately
supported. Paper controls consume an existing admission ID; Console admission creation and broker/runtime qualification
remain separate.

The bounded single-backtest review contracts assess an observed-return floor and fixed-path fee sensitivity. Both
retain statistical status as `not_assessed`; they do not satisfy a claim about significance, general robustness or
walk-forward performance. The next bounded inference design is a paired stationary-bootstrap lower confidence bound for mean net daily excess return against a pinned benchmark, with prospective single-candidate selection and protected-data prerequisites. The canonical specification is in `src/trader_research/docs/review.md`; its producer and integrations are not implemented, and current runs remain `not_assessed`.
The failed real-model gate, external broker qualification and the professional case-study outcome likewise remain
distinct from deterministic integration. Notion owns the task inventory, dependencies and delivery status; this
document continues to own the intended human outcomes. The audit does not constitute human acceptance of this draft.

The UJ records below are product features expressed as user journeys. Each feature defines an actor, trigger, behavior,
outcome, failure path, and evidence needed to judge whether the product serves the human purpose. Delivery slices implement
these features, but their planning records and status do not redefine the product intent.

### UJ-01 — Explore financial data

**Actor and trigger:** Jared has a market question or a candidate asset and opens the Console to investigate available
data. **Path:** find a source and instrument; select a timeframe and bounded window; inspect coverage, prices, gaps,
quality findings, and provenance; compare available sources or windows; save an exact data scope for later research.
**Successful outcome:** Jared can say whether the data is fit for the question and point to the rows and limitations
behind that judgment. **Failure path:** absent, stale, partial, or inconsistent data is explicit; the Console does not
turn it into an apparently complete series. **Evidence:** source identity, scope, coverage, quality report, and exact
snapshot or query lineage.

### UJ-02 — Construct a trading strategy

**Actor and trigger:** Jared has a trading idea or wants to evaluate an agent-proposed hypothesis. **Path:** express the
hypothesis and expected mechanism; choose data, indicators/signals, strategy logic, risk controls, and parameters;
inspect or edit a versioned implementation; validate inputs and deterministic behavior; identify what result would
falsify the idea before looking at the final result. **Successful outcome:** a runnable, inspectable strategy definition
with explicit assumptions and reproducible version identity. **Failure path:** invalid interfaces, missing evidence,
or unsupported assumptions block execution with actionable reasons. **Evidence:** hypothesis, implementation version,
configuration, validation, and lineage.

### UJ-03 — Execute and review a backtest

**Actor and trigger:** Jared has a validated strategy and wants to learn what its historical behavior supports.
**Path:** select exact data and simulation assumptions; run a bounded backtest; inspect decisions, orders, fills,
positions, risk actions, performance, and failures in the Console; compare only compatible runs; examine statistical
uncertainty and robustness where the claim warrants it. **Successful outcome:** Jared can decide the next research
step without confusing simulation evidence with live performance. **Failure path:** incomplete runs, incompatible
comparisons, missing marks, and unrealistic assumptions stay visible. **Evidence:** immutable run identity, replay
inputs, accounting, execution semantics, diagnostics, and comparison exclusions.

### UJ-04 — Govern a delegated research session

**Actor and trigger:** Jared has a research objective and wants bounded automation without giving away decision
authority. **Path:** create a session with the operator, objective, exact scope, approvals, budget, model profile,
agent programs, and tool catalogue pinned; inspect the proposed agenda and specialist assignments; approve, redirect,
interrupt, resume, cancel, or stop the session. **Successful outcome:** the session lifecycle, authority decisions,
budgets, blockers, and terminal outcome are visible and recoverable. **Failure path:** invalid agenda, policy denial,
model/schema failure, budget exhaustion, lost response, or ambiguous recovery produces an explicit stop or request for
human direction. **Evidence:** session identity, agenda, policy receipts, public events, checkpoint identity, and
terminal decision.

### UJ-07 — Delegate specialist investigation

**Actor and trigger:** An approved session needs bounded Data or Strategy investigation before an experiment can be
planned. **Path:** the Coordinator delegates owned tasks; Data and Strategy specialists use only their role-scoped MCP
capabilities; independent branches run concurrently when safe; each branch returns canonical artifact references,
findings, warnings, and unresolved blockers; the Coordinator verifies and joins the returns. **Successful outcome:** the
session has qualified data readiness and/or an admitted strategy candidate with explicit lineage. **Failure path:**
unavailable data, out-of-scope loading, incompatible implementation, failed admission, or authority conflict stops the
branch or requests a revised task. **Evidence:** delegation and branch identity, MCP receipts, canonical artifacts,
compatibility/admission evidence, handoff summaries, and branch attribution.

### UJ-08 — Run a governed agent-directed experiment

**Actor and trigger:** A session has accepted data and strategy inputs and needs a reproducible test of a stated
question. **Path:** The Coordinator binds the study protocol and accepted strategy versions to the baseline. The protocol records claims, assumptions, protected-data roles,
budget, and stage gates; Jared approves or revises it; deterministic services execute the approved protocol; Evaluation
and Robustness work is requested only through their own authorities; the Coordinator joins the resulting evidence.
**Successful outcome:** the session returns a reproducible run, evaluation/robustness findings where required, and
explicit evidence of what the protocol supports. **Failure path:** missing approval, invalid protocol, worker failure,
replay mismatch, incompatible evidence, or exceeded authority blocks execution or requests human direction. **Evidence:**
protocol proposal and approval, execution receipt, run lineage, evaluation and robustness artifacts, limitations, and
public decision receipt.

### UJ-09 — Review agent evidence and choose the next action

**Actor and trigger:** Jared receives a completed or blocked agent branch and needs to decide what to do next. **Path:**
inspect canonical artifacts and public trajectory evidence; review uncertainty, limitations, comparison eligibility,
statistical and robustness findings; reject, refine, continue, or request a bounded successor experiment; record the
choice against the exact session, run, data, implementation, and evidence. **Successful outcome:** the next action is
explicit, attributable, and reproducible without treating an agent conclusion as an approval or profitability claim.
**Failure path:** missing evidence, incompatible references, unresolved blockers, or unsupported claims keep the
session in review or request human clarification. **Evidence:** evidence graph, claim-level limitations, operator
choice, successor inputs, and append-only decision receipt.

### UJ-05 — Move from research to trading operation

**Actor and trigger:** Jared decides a strategy may be ready for an operational environment. **Path:** review the
research evidence and risk limits; explicitly authorize a versioned deployment; qualify it in paper trading; inspect
live observations, orders, fills, positions, risk events, and drift in the Console; pause, stop, or revise it under a
controlled process. Paper trading is the meaningful operational destination for the current product horizon; funded
live execution remains a later decision that needs its own admission standard. **Successful outcome:** a deployment is
observable, attributable, and reversible within defined controls. **Failure path:** missing qualification, stale data,
unreconciled broker state, or breached risk limits block or halt operation. **Evidence:** deployment identity,
approval, configuration, broker reconciliation, risk actions, monitoring, and incident history.

### UJ-06 — Take a data question to a backtest

**Actor and trigger:** Jared has a market question and wants to determine whether it is worth developing into a
strategy. **Path:** state the question and falsifiable hypothesis; discover and qualify a bounded dataset; choose the
timeframe, universe, and evaluation window; construct the smallest versioned strategy and risk configuration; run a
reproducible backtest; inspect assumptions, diagnostics, uncertainty, and robustness; record the decision to reject,
refine, or continue. **Successful outcome:** one linked evidence trail connects the original question to the exact
data, implementation, run, result, limitation, and next action. **Failure path:** the flow stops with an actionable
data, validation, execution, or evidence blocker instead of encouraging an unsupported conclusion. **Evidence:**
hypothesis card, data scope and quality report, strategy identity, backtest receipt, review artifacts, and decision
record.

## Detailed story audit — UJ-06 / US-06-01

**User story:** As a researcher, I can qualify an exact, bounded data scope before a backtest uses it, so the run is
traceable to the data I actually inspected.

### Acceptance criteria

- The scope identifies symbols or universe, asset class, timeframe, UTC start and end, and the source/provider policy.
  A research role and interval are retained where a research protocol uses them; the current inventory request does
  not itself carry these fields.
- Discovery makes partial catalogues explicit rather than implying that the visible candidates are complete.
- Coverage is inspectable for every requested item, including first and last timestamps, row counts, missing or
  incomplete coverage, and source identity.
- Quality evidence covers the same scope, including missing gaps, session gaps, completeness, and warnings.
- A matching dataset manifest and quality report can be preserved as canonical evidence.
- Backtest creation and validation retain the exact Data evidence identity, reject scope mismatches, and establish
  whether the underlying bars still match the qualified data.
- The Console carries the selected scope and evidence into backtest authoring without silent changes or re-entry.

### Repository audit — 5 October 2026

**Implemented:** `trader_research.data` provides symbol discovery, inventory manifests, quality reports, bounded
loading, matching canonical research snapshots, and the bar-content `replay_data_identity`. The Console `/data`
boundary resolves the matching Data manifest and quality report, including provider/source policy, coverage, findings,
warnings, provenance, and explicit complete, partial, stale, warning, empty, and unavailable states. Saved scopes
reopen with immutable evidence references; authoring carries the exact scope, provider policy, manifest, and quality
identity without re-entry; research backtest preflight revalidates replay identity before invoking `BacktestRunner`.
Quality evidence now preserves raw bar facts and classifies exchange closures, asset lifecycle bounds, provider-omitted
illiquid minutes, provider-emitted zero-activity bars, provider-wide coverage gaps, and local ingestion loss per symbol.
The integrated API and browser qualification now proves selection, evidence review, saved-scope handoff, authoring,
execution submission, review, and stale/mismatch blockers against isolated persistence.

**Remaining behavior:** bounded comparison of source or window alternatives is delivered with independent evidence
and explicit exclusion reasons. The successful data-to-review journey is qualified, while broader worker failure and
ambiguous-outcome campaigns remain in the UJ-03 execution boundary.

| Acceptance point | Evidence coverage | Repository evidence |
| --- | --- | --- |
| Discover bounded candidates | Implemented through Data/MCP and the Console evidence projection | `src/trader_research/data/catalog.py`, `src/trader_mcp/runtime/server.py`, `apps/trader-console/src/features/market-data/market-data-workspace.tsx` |
| Inspect per-item coverage and quality | Implemented in Data and rendered in the Console with explicit state/warning variants | `src/trader_research/data/{inventory.py,quality.py}`, `src/trader_console_api/repositories/resources.py` |
| Preserve matching Data evidence | Implemented in Data/MCP and the Console saved-scope/evidence projections | `src/trader_research/data/evidence.py`, `src/trader_mcp/docs/tools.md`, `src/trader_console_api/repositories/resources.py` |
| Carry the same scope into authoring | Implemented and integrated-qualified | `apps/trader-console/src/features/backtest-authoring/backtest-authoring-workspace.tsx`, `src/trader_console_api/contracts.py`, `tests/cross_package/workflows/test_console_data_to_backtest.py` |
| Verify replay data identity | Implemented and enforced before runner invocation | `src/trader_research/foundation/replay_identity.py`, `src/trader_research/experiments/backtests/execution.py` |
| Qualify the full human workflow | Integrated API/browser qualification covers success and stale/mismatch blockers | `tests/cross_package/workflows/test_console_data_to_backtest.py`, `apps/trader-console/tests/e2e/data-to-backtest.spec.ts` |

### Capability evidence and remaining behavior

- **GAP-06-01 — Console data evidence:** delivered through the producer-owned `console_read.data_scope_evidence`
  projection and `/data` states for coverage, quality, provider policy, provenance, and warnings.
- **GAP-06-02 — Exact scope handoff:** delivered through immutable saved-scope and authoring references that reject
  stale, unavailable, changed, or policy-mismatched evidence.
- **GAP-06-03 — Replay data identity:** delivered through the canonical bar-content digest, source semantics, and
  fail-closed preflight receipt.
- **GAP-06-04 — End-to-end qualification:** delivered through the isolated API/browser data-to-backtest fixture;
  broader worker failure campaigns remain part of UJ-03.

## Detailed story audit — UJ-01 / US-01-01

**User story:** As a researcher, I can discover, inspect, compare, and preserve a bounded data scope, so I can decide
whether it is fit for a market question before downstream work uses it.

### Acceptance criteria

- The query fixes asset class, symbols or universe, timeframe, interval, UTC window, source/provider policy, and the
  purpose or research role of the data.
- Discovery states whether the catalogue is complete, partial, stale, or unavailable; visible symbols are not presented
  as proof that the universe is complete.
- Every selected item exposes first/last timestamps, row counts, source identity, coverage gaps, session gaps,
  completeness, and quality warnings for the same scope.
- The researcher can inspect bounded bars and compare source or window alternatives without losing the identity of each
  alternative.
- A matching manifest and quality report can be saved as a reusable snapshot and handed to strategy or backtest work
  without re-entry or silent scope changes.
- Missing data, provider errors, stale results, and quality warnings are actionable states rather than hidden fallbacks.

### Repository audit — 5 October 2026

**Implemented:** `trader_research.data` supports multi-asset symbol discovery, inventory, quality summarization,
bounded loading, revalidation, canonical research snapshots, and explicit catalogue/provider capability states. The
MCP catalogue exposes those operations with bounded scope and loading policy. The Console `/data` route now resolves
the matching Data manifest and quality report, renders coverage, completeness, findings, warnings, provider/source
policy, provenance, and explicit unavailable/partial/stale states, and saves an exact scope that can be reopened and
carried into authoring. The integrated data-to-backtest fixture proves the evidence identity survives authoring and
execution submission without re-entry.

**Remaining behavior:** the bounded source/window comparison is delivered with independent evidence and explicit
exclusion reasons. Broader provider and universe workflows remain bounded by the same evidence and compatibility rules.
The discovery/load distinction remains explicit in the Data, MCP, and Console contracts.

| Acceptance point | Evidence coverage | Repository evidence |
| --- | --- | --- |
| Discover bounded datasets | Implemented in Data/MCP and the Console evidence projection | `src/trader_research/data/catalog.py`, `src/trader_mcp/docs/tools.md`, `src/trader_console_api/repositories/resources.py` |
| Inspect bars and bounded windows | Implemented and browser-tested | `apps/trader-console/src/features/market-data/market-data-workspace.tsx`, `apps/trader-console/tests/e2e/market-data.spec.ts` |
| Explain quality and provenance | Implemented in Data and rendered in the Console | `src/trader_research/data/{quality.py,evidence.py}`, `src/trader_console_api/repositories/resources.py` |
| Compare alternatives | Implemented and browser-tested with explicit exclusions | `src/trader_console_api/{contracts.py,services/data_scope_comparisons.py}`, `apps/trader-console/src/features/market-data/market-data-workspace.tsx`, `apps/trader-console/tests/e2e/data-alternatives.spec.ts` |
| Preserve and reuse an exact snapshot | Implemented through saved-scope persistence and authoring handoff | `src/trader_research/data/evidence.py`, `src/trader_console_api/repositories/saved_data_scopes.py`, `apps/trader-console/src/features/market-data` |

### Capability evidence and remaining behavior

- **GAP-01-01 / GAP-06-01 — Data fitness readout:** delivered through the Console's matching quality, completeness,
  provider/source, provenance, and warning projection.
- **GAP-01-02 — Saved data scope:** delivered through immutable save/reopen and explicit active, stale, unavailable,
  and superseded evidence states.
- **GAP-01-03 — Data alternative comparison:** delivered through the typed read-only comparison contract and Console
  panel; each alternative retains independent coverage, quality, provenance, and compatibility findings.
- **GAP-01-04 — Discovery completeness contract:** delivered; catalogue completeness and discover-only/load-capable
  provider states remain distinct in Data, MCP, and Console responses.

## Detailed story audit — UJ-02 / US-02-01

**User story:** As a researcher, I can turn a falsifiable hypothesis into a versioned strategy and risk configuration,
so I can inspect its assumptions and validation evidence before running it.

### Acceptance criteria

- A hypothesis or research brief records the question, mechanism, falsifier, intended universe and timeframe, expected
  evidence, assumptions, and the decision that would follow each outcome.
- The workflow searches maintained and admitted implementations before authoring, records field-level compatibility,
  and distinguishes exact reuse, bounded adaptation, and new authorship.
- New code is written only in an isolated Coding Workspace, packaged with source hash and lineage, independently
  validated, and registered as an immutable implementation version.
- Strategy and ordered risk specifications pin implementation versions, parameters, sizing, runtime requirements,
  execution assumptions, provenance, and tunable fields; invalid or live-authority inputs fail closed.
- The human can inspect the implementation/admission lineage and the reason for every blocker before a backtest is
  submitted. Arbitrary Python imports or opaque serialized callables are not accepted by the Console.

### Repository audit — 5 October 2026

**Implemented:** `trader_standard` supplies maintained indicators, signals, strategies, and risk managers. The research
Experiments context provides bounded implementation search, exact resolution, comparison, source-free result rows,
independent validation/admission, immutable strategy and risk-stack specifications, and prediction-binding revalidation.
The Coding context defines an ephemeral, digest-pinned workspace with bounded checks and cleanup. The Strategy
Engineering agent is catalogue-first and can reuse, adapt, or author through MCP; it never self-approves admission. The
Console publishes a typed strategy/risk catalogue and performs side-effect-free parameter, coverage, warmup, and budget
preflight.

**Partial:** the Console authoring flow still starts from allowlisted profiles and parameters and does not yet own the
hypothesis card or complete hypothesis-to-candidate handoff. The authoring projection now carries implementation/version,
validation and admission reports, strategy/risk specification identity, source hash, provenance, and the explicit
reuse/adapt/author decision; preflight blocks missing or incompatible lineage. The agentic Strategy Engineering loop
is implemented but controlled third-party-model qualification remains outstanding, and the first agentic slice stops
at an admitted strategy/risk candidate rather than designing or executing an experiment.

| Acceptance point | Evidence coverage | Repository evidence |
| --- | --- | --- |
| Hypothesis and falsifier record | Canonical immutable brief plus actual human Console authoring/acceptance and historical reopen | `src/trader_research/governance`, `src/trader_agents/docs/roles_and_authority.md` |
| Catalogue search and compatibility | Implemented and focused-tested | `src/trader_research/experiments/implementations/catalog.py`, `tests/trader_research/experiments/test_implementation_catalog.py` |
| Isolated authoring and admission | Implemented and controlled at deterministic boundary | `src/trader_research/docs/coding.md`, `src/trader_research/experiments/implementations` |
| Immutable strategy/risk specs | Implemented and controlled | `src/trader_research/experiments/specifications/strategy.py`, `src/trader_research/experiments/specifications/risk.py` |
| Human-facing lineage and agent qualification | Lineage implemented; controlled model qualification remains open | `apps/trader-console/src/features/backtest-authoring`, `src/trader_console_api/services/implementation_lineage.py`, `src/trader_agents/docs/qualification.md` |

### Capability evidence and remaining behavior

- **GAP-02-01 — Hypothesis and experiment brief:** the human path now persists and reopens an explicitly accepted,
  revisioned falsifiable brief with exact downstream handoffs. Model-backed Experiment Design qualification remains separate.
- **GAP-02-02 — Console implementation lineage:** delivered through the typed authoring projection, source/admission
  lineage checks, explicit reuse/adapt/author choice, and fail-closed preflight blockers.
- **GAP-02-03 — Controlled Strategy Engineering qualification:** execute the real MCP/model matrix against the pinned
  third-party model profile, including exact reuse, adaptation, new authorship, failed admission, repair, interruption,
  and restart evidence. Existing IMP-07 and the agentic implementation slice are design and implementation context, not controlled acceptance.
- **GAP-02-04 — Hypothesis-to-candidate handoff:** the manual exact-reuse path joins accepted intent, qualified Data,
  admitted selections, retained comparison, candidate, prospective approval and actual execution. Controlled model
  adaptation/new-authorship variants remain separate.

## Detailed story audit — UJ-03 / US-03-01

**User story:** As a researcher, I can execute and review a bounded backtest with its assumptions and evidence, so I can
decide what the result supports and what experiment should happen next.

### Acceptance criteria

- A run fixes exact data identity, strategy/risk versions, initial state, costs, execution/fill assumptions, benchmark,
  code identity, and evaluation boundaries before execution.
- Submission is bounded, idempotent, observable, and explicit about queued, running, completed, partial, failed, and
  reconciliation-required outcomes.
- Review exposes scope, assumptions, signals, orders, fills, positions, risk decisions, performance, curves, warnings,
  lifecycle, provenance, and evidence coverage without recomputing producer evidence.
- Comparisons admit only compatible runs and keep exclusions and reasons visible.
- Evaluation, statistical uncertainty, multiple-testing, and robustness evidence are shown when a claim requires them;
  a successful simulation is not presented as live or deployment evidence.
- The human can record a rejection, refinement, or next experiment linked to the exact run and its limitations.

### Repository audit — 5 October 2026

**Implemented:** the Experiments context validates immutable implementation, strategy, risk, and backtest
specifications, executes canonical Postgres runs, persists orders/fills/positions/metrics/warnings/provenance, and
supports deterministic grid/random optimisation, sealed holdout, Evaluation, and optimisation-specific Adversarial
reports. Core replay uses an internal deterministic paper broker and records cycle evidence. Console APIs expose run
scope, assumptions, performance, curves, trades, positions, risk composition and decisions, lifecycle, provenance,
indicator/signal evidence, and comparison eligibility. The Console has single-run review, saved comparison views,
durable definition/execution records, a local worker, bounded retries, and explicit ambiguous-outcome reconciliation.

**Partial:** the worker-to-canonical-BacktestRunner path is implemented and the successful execution-to-review path is
qualified against a fresh isolated database. Broader failed, ambiguous, outage, stale-worker, and reconciliation
campaigns remain open. Console review provides typed Evaluation/multiple-testing/Adversarial evidence and a first-class
human next-decision command/read path, but complete statistical inference, general robustness attacks, and walk-forward
optimization remain absent. Data scope handoff and replay-bar identity are now enforced before execution.

| Acceptance point | Evidence coverage | Repository evidence |
| --- | --- | --- |
| Immutable run inputs and deterministic execution | Implemented and controlled in research/core | `src/trader_research/docs/experiments.md`, `src/trader/docs/runtime.md` |
| Durable Console submission/lifecycle | Implemented; successful producer path qualified | `src/trader_console_api/docs/usage.md`, `src/trader_console_api/services/backtest_worker.py`, `tests/cross_package/workflows/test_console_execution_to_review.py` |
| Rich single-run review | Implemented and browser-qualified for published evidence | `apps/trader-console/src/features/backtest-review/backtest-review-workspace.tsx` |
| Compatible comparison | Implemented with explicit exclusions | `apps/trader-console/src/features/comparisons`, `src/trader_console_api/docs/usage.md` |
| Inference, robustness, and next decision | Review evidence and next-decision contracts implemented; independent inference/robustness producers remain partial | `src/trader_console_api/contracts.py`, `src/trader_research/governance/next_decisions.py`, `docs/product_state.md` capability matrix and known limits |

### Capability evidence and remaining behavior

- **GAP-03-01 — Producer-backed Console execution qualification:** finish the real worker-to-BacktestRunner path and
  qualify restart, stale-worker, partial, failed, outage, and reconciliation-required states against isolated Postgres.
  This narrows the existing TRD-273/TRD-274 work rather than replacing it.
- **GAP-03-02 — Review statistical and robustness evidence:** delivered through the typed producer-owned review
  projection, including claim scope, protected-data roles, limitations, and missing/incompatible/blocked states.
- **GAP-03-03 — Next-decision record:** delivered through the human-principal-only revisioned reject/refine/continue
  artifact, exact evidence references, bounded successor inputs, and fresh-process reopen path.
- **GAP-03-04 — Research execution journey qualification:** delivered for the successful data-to-definition-to-worker-
  to-review path with scope identity continuity. Broader worker failure and reconciliation campaigns remain under
  GAP-03-01.

## Detailed story audit — UJ-04 / US-04-01

**User story:** As a researcher, I can start and govern a bounded agent session, so I can use automation while keeping
scope, authority, intervention, and recovery under human control.

### Acceptance criteria

- Session creation pins the operator, objective, exact scope, approvals, budgets, model profile, agent programs, tool
  catalogue, and implementation inputs.
- The Coordinator forms a typed agenda and delegates only owned specialist work; dependency-ready branches can run
  concurrently when their mutation keys do not conflict.
- Public session state shows agenda, progress, policy decisions, blockers, checkpoint identity, and terminal outcome
  without exposing prompts, hidden reasoning, or raw tool payloads.
- Interrupt, cancel, fresh-process resume, lost-response recovery, budget exhaustion, policy denial, and model/schema
  failure are explicit fail-closed states.
- The exact third-party model/runtime/tool identities and repeatable behavioral qualification evidence are available
  before the session is described as a controlled research service.

### Repository audit — 5 October 2026

**Implemented:** `trader_agents` has typed session, agenda, delegation, checkpoint, and observability contracts; a
model-backed Coordinator graph; deterministic authority and budget policy; public redacted events; PostgreSQL
checkpoints; start/resume/inspect/cancel lifecycle; and focused security, recovery, isolation, interruption, and
evidence-reconciliation tests. The MCP server exposes governed research tools and prohibits broker mutation, raw SQL,
and hidden state.

**Partial:** the current LFM profile failed the material-ambiguity coordinator choice gate and a later diagnostic run
failed strict turn-schema validation before MCP calls. Controlled behavioral qualification has therefore not passed.
The deterministic human session surface is now implemented: the Console reads a typed redacted projection, persists
human command intents, and a separate leased worker applies inspect/interrupt/resume/cancel through the agent-owned
runtime boundary. A route-mocked browser fixture exercises the public workspace and explicit resume decision; retained
trajectory qualification and the full-stack browser journey remain separate evidence work.

| Acceptance point | Evidence coverage | Repository evidence |
| --- | --- | --- |
| Session identity, authority, and budgets | Implemented and focused-tested | `src/trader_agents/docs/architecture.md`, `tests/trader_agents/contracts_state` |
| Agenda, delegation, and lifecycle controls | Implemented in runtime and exposed through the typed Console workspace; controlled model qualification remains open | `src/trader_agents/coordination`, `src/trader_agents/application_runtime`, `src/trader_console_api` |
| Public trace and checkpoint recovery | Implemented and focused-tested | `src/trader_agents/observability`, `src/trader_agents/checkpointing` |
| Controlled model qualification | Failed gate / not accepted | `src/trader_agents/docs/qualification.md`, `tests/cross_package/qualification/test_agentic_real_model_campaign.py` |
| Console intervention and terminal review | Implemented with human-owner API authority, redaction, leased command application, frontend/browser fixture coverage, and retained public-trajectory evidence; controlled model and full-stack qualification remain open | `apps/trader-console/src/features/agent-sessions`, `apps/trader-console/tests/e2e/agent-sessions.spec.ts`, `tests/trader_console_api`, `tests/trader_agents/application_runtime/test_interrupt.py` |

### Open capability behavior

- **GAP-04-01 — Controlled third-party model qualification:** complete the pinned model/provider/tool/environment
  campaign for Coordinator, Data, and Strategy, including ambiguity, denial, recovery, and repeatability gates. The
  result is controlled evidence only when every mandatory phase passes. Existing IMP-05 and IMP-07 provide campaign
  context rather than acceptance.
- **GAP-04-02 implementation:** the Console session workspace and agent-owned command worker now expose session
  identity, agenda, progress, public events, evidence references, operator interrupts, resume/cancel actions, and
  terminal decisions without exposing hidden prompts or reasoning. GAP-04-04 supplies the retained trajectory evidence
  used by that surface; controlled model and full-stack qualification remain open.
- **GAP-04-04 — Agent trajectory qualification:** delivered through the retained, queryable public trajectory fixture;
  fresh-process recovery, concurrent branch attribution, model/program/catalogue identity, redaction, duplicate
  rejection, and sink-failure behavior are qualified.

## Detailed story audit — UJ-07 / US-07-01

**User story:** As a researcher, I can delegate bounded Data and Strategy investigation, so a session returns qualified
inputs for experiment design with ownership and lineage intact.

### Acceptance criteria

- The Coordinator delegates only registered Data or Strategy responsibilities with typed scope, inputs, limits, and
  branch/attempt identity.
- Specialists call MCP tools through role-scoped clients and return canonical artifacts, bounded findings, warnings,
  and blockers; they cannot write directly to platform services or approve their own output.
- Independent investigation branches may run concurrently while their identity, budgets, and evidence remain separate.
- The Coordinator rereads exact artifact refs and accepts a handoff only when domain owner, producer, requester, actor,
  artifact type, and digest agree.
- The human can distinguish data readiness, exact reuse, adaptation, new authorship, failed admission, and unresolved
  scope before an experiment is proposed.

### Repository audit — 5 October 2026

**Implemented:** Data Research and Strategy Engineering specialist loops, role-scoped MCP clients, catalogue-first
strategy reuse/adaptation/authorship, isolated Coding Workspace boundaries, independent admission, and canonical handoff
contracts exist and are focused-tested. The first slice reaches exact Data readiness and an admitted strategy/risk
candidate.

**Partial:** controlled third-party model qualification remains failed; the Console does not expose branch progress and
handoffs; and the current slice does not continue into Experiment Design or independent evaluation. The retained public
trajectory fixture now preserves concurrent branch attribution and fresh-process recovery, while Data evidence and
implementation lineage survive the human Console handoff through their delivered projections.

### Capability evidence and remaining behavior

- **GAP-02-03 — Controlled Strategy Engineering qualification:** qualify exact reuse, adaptation, new authorship,
  failed admission, repair, interruption, and restart against the pinned model/tool environment.
- **GAP-04-01 — Controlled third-party model qualification:** qualify Coordinator/Data/Strategy behavior and authority
  gates as one controlled campaign.
- **GAP-04-04 — Agent trajectory qualification:** delivered through the retained public trajectory fixture and verifier;
  branch identity and public handoff evidence remain queryable after recovery.
- **GAP-06-01/02 and GAP-02-02:** delivered shared boundaries preserve qualified Data evidence, exact scope, and
  implementation/admission lineage across the human Console handoff; they are not additional specialist gaps.

## Detailed story audit — UJ-08 / US-08-01

**User story:** As a researcher, I can approve and run an agent-proposed experiment protocol, so execution and review
remain deterministic, attributable, and bounded by the agreed scientific design.

### Acceptance criteria

- The Coordinator obtains the prospective signal or allocation protocol from Methods. The baseline specifies claims, assumptions, protected-data roles, budgets, stage gates,
  and explicit approval requirements.
- A human approval is required before execution; the Coordinator cannot execute, mutate the protocol after results, or
  issue an overall quality verdict.
- Deterministic execution uses exact data, strategy/risk, replay identity, and environment inputs and returns a durable
  receipt for queued, running, completed, partial, failed, or reconciliation-required states.
- Evaluation and Robustness authorities receive the immutable run and return independent artifacts with claim-level
  limitations; missing or incompatible evidence remains visible.
- The agent path terminates with a reproducible evidence bundle or a typed blocker/request for human direction.

### Repository audit — 5 October 2026

**Implemented:** deterministic Experiment Design proposal services, canonical experiment specifications, backtest
execution, evaluation/optimisation artifacts, and robustness-related artifact contracts exist in research/core.

**Absent or partial:** no model-backed Experiment Design graph is in the clean runtime; the current agent slice does not
execute experiments, request independent Evaluation/Robustness work, or expose the full lifecycle in the Console. The
deterministic proposal/approval boundary is qualified by TRD-320, the durable operation model is accepted by
TRD-105, and TRD-322 qualifies the exact evidence join from proposal and approval through scope, implementation, run,
independent review, terminal decision, and retained trajectory evidence. The successful Console worker-to-review path,
typed review evidence, next-decision record, and replay-bar identity are qualified as separate deterministic
boundaries; worker adapters/producers, broader failure campaigns, and agent-to-experiment integration remain open.

### Capability evidence and remaining behavior

- **GAP-04-03 — Agent-to-experiment handoff:** add the approved proposal, durable-job submission, evidence joins, and
  terminal outcome while preserving specialist ownership.
- **GAP-03-01:** qualify the remaining stale-worker, partial, failed, outage, and reconciliation-required worker
  outcomes against isolated Postgres.
- **GAP-03-02:** delivered the Evaluation, multiple-testing, and Adversarial projection with protected-data roles and
  claim blockers; independent producer maturity remains explicit.
- **GAP-03-04:** delivered the successful data-to-definition-to-worker-to-review qualification path.
- **GAP-06-03:** delivered the replay data identity contract and fail-closed enforcement before runner invocation.

## Detailed story audit — UJ-09 / US-09-01

**User story:** As a researcher, I can review an agent's evidence and record the next action, so automation informs my
research without silently becoming the decision-maker.

### Acceptance criteria

- The review surface resolves canonical artifacts and public trajectory evidence by exact session, branch, run, and
  evidence identity.
- Claims show uncertainty, limitations, comparison exclusions, statistical or robustness status, and unresolved
  blockers; a model conclusion is not presented as an independent quality verdict.
- Jared can reject, refine, continue, or request a bounded successor experiment and must record the rationale and exact
  evidence refs.
- The decision is append-only, attributable, resumable from a fresh process, and sufficient to reconstruct why the next
  action was chosen.

### Repository audit — 5 October 2026

**Implemented:** rich backtest review, compatible comparison exclusions, canonical artifact refs, producer-owned
Evaluation/multiple-testing/Adversarial readouts, human next-decision records, retained public trajectory evidence, and
bounded checkpoint recovery now exist as inspectable runtime slices.

**Implemented for the current evidence surface:** the Console now provides a governed agent session workspace over
redacted producer projections, with owner-authorized command intents and an agent-owned leased worker for lifecycle
transitions. Independent review producer maturity remains limited to the available artifacts. The next-decision
contract and retained trajectory projection preserve exact refs, limitations, actor/time, bounded successor inputs,
branch identity, and fresh-process lineage.

### Capability evidence and remaining behavior

- **GAP-03-02 — Review statistical and robustness evidence:** delivered as a typed review projection that preserves
  protected-data roles, claim scope, limitations, and missing/incompatible/blocked states.
- **GAP-03-03 — Next-decision record:** delivered as a human-owned revisioned artifact with exact evidence-chain refs
  and bounded successor inputs.
- **GAP-04-02 — Console agent session workspace:** delivered as a redacted session projection, owner-authorized
  command API, leased command worker, and browser-visible workspace for identity, progress, public events, evidence
  refs, and operator actions.
- **GAP-04-04 — Agent trajectory qualification:** delivered; the retained public projection reconstructs branch identity
  and recovery without exposing hidden state.

## Agent-journey gap allocation

The following is the historical gap analysis. Its standalone Experiment Design proposals were superseded by the
[accepted agent responsibilities](_plans/agent_designs.md#research-agent-responsibilities) on 1 December 2026.

| Journey | Primary human decision | Current capability slices |
| --- | --- | --- |
| UJ-04 — Govern a delegated research session | May this bounded session run, continue, pause, resume, or stop? | GAP-04-01 remains for controlled third-party-model qualification; GAP-04-02 and GAP-04-04 provide the delivered human workspace and retained trajectory evidence. |
| UJ-07 — Delegate specialist investigation | Are the requested data and strategy inputs qualified enough to design an experiment? | GAP-02-03 and GAP-04-01 remain for specialist/model qualification; GAP-04-02/04, GAP-06-01/02, and GAP-02-02 provide delivered shared evidence. |
| UJ-08 — Run a governed agent-directed experiment | Should this approved protocol be executed and what evidence did it produce? | GAP-04-03 and GAP-03-01 remain; GAP-03-02/03/04 and GAP-06-03 provide delivered execution/review boundaries. |
| UJ-09 — Review agent evidence and choose the next action | What does the evidence support, and what should happen next? | The agent workspace is delivered; independent review maturity and the unified evidence-graph qualification remain. GAP-03-02/03/04 and GAP-04-04 provide delivered evidence. |

## Agent-journey gap diagnosis and next-step orientation — 4 October 2026

The four product features share runtime components, but they do not share the same acceptance claim. A passing
specialist contract does not prove a governed session is usable; a deterministic protocol service does not prove an
agent can propose and hand it off; and a stored artifact does not prove that a human can review it and choose the next
action. The diagnosis therefore separates implementation, qualification, and human-surface gaps. The next-step notes below
describe the capability needed to qualify these features; they do not redefine the features or replace component work.

### Session-governance gap diagnosis (UJ-04)

**Baseline:** the runtime already creates pinned sessions, validates model/program/tool identities, proposes and
validates agendas, checkpoints state, emits redacted public events, supports inspect/resume/cancel, and has focused
security, interruption, recovery, and isolation tests. `tests/cross_package/qualification/test_agentic_real_model_campaign.py`
shows that the real-model gate is still failed, while the Console session workspace is now implemented against deterministic public projections.

**Gaps to fill:**

| Gap | Diagnosis | Next product step | Closure evidence |
| --- | --- | --- | --- |
| Controlled real-model behavior | Qualification gap, not a missing deterministic contract. The active LFM profile failed material-ambiguity selection and strict turn-schema diagnostics. | Continue existing IMP-05 and GAP-04-01. Freeze model/provider, program, catalogue, environment, and fixture; repair or replace the model/profile through the qualification process; rerun ambiguity, denial, recovery, interruption, and repeatability phases. | A retained campaign result passes every mandatory gate with exact identities; until then the capability remains unqualified. |
| Human session control surface | Implemented deterministic product surface. The Console reads the retained public session projection, stores owner-authorized intents, and the leased worker applies them through the agent runtime. | Keep the typed projection and worker boundary hard-cut; extend the controlled qualification fixture after retained trajectory evidence is available. | API, runtime, frontend, worker, and route-mocked browser tests cover inspect, interrupt, resume, cancel, owner denial, redaction, fresh-process resume, lost-response ambiguity, and lease renewal; full-stack browser/trajectory qualification remains separate. |
| Retained public trajectory | Delivered qualification/evidence boundary. Public event and checkpoint projections are retained and verified with branch identity and fresh-process recovery. | The retained trajectory sink/verifier covers model/program/catalogue identity, redaction, duplicate/sink-failure handling, concurrent branches, recovery, and terminal lineage. | Queryable fixture reconstructs session lifecycle and branch ownership after restart while excluding hidden state; durable product event persistence remains separate. |
| Feature acceptance and implementation gap | No single acceptance item proves the human feature across those components. | The feature-qualification slice qualifies UJ-04 with an isolated Postgres/API/browser journey and records the model gate status. | One report covers create → inspect → interrupt/resume → cancel/terminal outcome, with explicit qualification exclusions. |

**Dependency order:** the public trajectory contract is qualified; next expose it through the Console session workspace,
then resolve the model gate and complete the UJ-04 feature-qualification slice. The UI can be developed against
deterministic fixtures while the real-model gate is blocked, but the journey cannot be described as controlled until the
campaign passes.

### Specialist-investigation gap diagnosis (UJ-07)

**Baseline:** Data Research and Strategy Engineering loops are implemented with role-scoped MCP clients, typed
delegations, catalogue-first reuse/adaptation/authorship, isolated Coding Workspace boundaries, independent admission,
and canonical handoffs. The guarded end-to-end fixture already exercises Data loading, adaptation, admission, and
synthesis, but the model campaign is blocked by the Coordinator gate and the Console does not show branch progress or
handoffs.

**Gaps to fill:**

| Gap | Diagnosis | Next product step | Closure evidence |
| --- | --- | --- | --- |
| Data and Strategy model qualification | Shared external qualification gap. IMP-06 is explicitly blocked by IMP-05; GAP-02-03 covers Strategy but not the shared Coordinator/Data gate. | Resolve GAP-04-01/IMP-05 first, then run IMP-06 and GAP-02-03 against one frozen profile and isolated MCP/Postgres/coding environment. | Campaign retains ready, backfill, out-of-envelope, unfit, reuse, adaptation, authorship, failed-admission, repair, interruption, and restart outcomes. |
| Concurrent branch and handoff proof | The retained trajectory fixture now proves branch attribution and recovery; specialist handoff acceptance remains a separate coordinator behavior. | Use the delivered retained projection when extending the guarded specialist fixture for disjoint branches, digest mismatch, lost responses, and fresh-process resume. | Coordinator accepts only matching owner/producer/requester/actor/type/digest and preserves separate branch evidence. |
| Human visibility and lineage | Console gap, shared with data and strategy journeys. A specialist return exists as an artifact, but the human cannot inspect its branch, blockers, admission, or exact Data lineage in one place. | GAP-04-02 provides the session projection; GAP-02-02 provides implementation/admission lineage; GAP-06-01/02 provide Data evidence and scope continuity. | Console review shows branch status and exact artifact refs, with actionable partial/blocked states and no silent scope changes. |
| Feature acceptance and implementation gap | Existing tests prove components, not a stable human outcome under the accepted qualification profile. | The feature-qualification slice qualifies UJ-07 with one pinned session and Data/Strategy branches, including concurrent attribution and recovery. | A retained handoff graph distinguishes ready, partial, blocked, reused, adapted, authored, and failed-admission results. |

**Dependency order:** unblock Coordinator qualification; run Data and Strategy qualification together; expose the
delivered public trajectory and lineage through the Console; then complete the UJ-07 feature-qualification slice. UJ-07
does not require Experiment Design or Evaluation to decide whether the specialist inputs are ready, but it must return
explicit blockers when those later stages are unavailable.

### Agent-directed experiment gap diagnosis (UJ-08)

**Baseline:** deterministic Experiment Design proposal/approval contracts, canonical specifications, workflow registration,
backtest execution, parameter-optimisation Evaluation, and parameter-optimisation Adversarial tools exist. The clean
agent runtime has no model-backed Experiment Design graph; broader Evaluation and Robustness graphs/tools are absent or
planned; and the successful Console worker/review and replay-identity paths are qualified while broader worker failure
and agent-to-experiment handoff remain incomplete.

**Gaps to fill:**

| Gap | Diagnosis | Next product step | Closure evidence |
| --- | --- | --- | --- |
| Experiment Design authority and graph | Architecture and implementation gap. The design is still in review; deterministic proposal services are not a model-backed specialist. | Complete the canonical `plans/agent_designs/experiment_design.md` review and its existing architecture decision; implement only the approved proposal loop and preserve human approval. GAP-04-03 owns the first bounded handoff. | A typed proposal contains claims, assumptions, protected-data roles, budgets, stage gates, and exact inputs; approval changes status without changing design identity. |
| Long-running execution boundary | Accepted platform decision. Backtest, optimisation, WFO, and training use one durable job contract; synchronous calls are limited to bounded preflight, reads, commands, and reconciliation. TRD-321A now persists the typed job projection and append-only transitions in Postgres. | Implement the command service, worker lease/recovery campaign, MCP submit/status/cancel/reconcile surface, and operation-specific migrations under the accepted contract before claiming general agent-directed execution. | A fresh process can inspect and recover a long operation without duplicate mutation; lifecycle and ambiguous-outcome receipts are durable. |
| Exact replay identity | Delivered core/research boundary. Qualified manifests carry bar-content digest and source semantics, and execution revalidates them before loading the runner. | Use the delivered identity receipt as an input to GAP-03-01 and the agent handoff. | Execution refuses changed bars/source or records the permitted environmental difference explicitly. |
| Independent Evaluation and Robustness | Producer capability gap, separate from the delivered GAP-03-02 Console projection. Parameter-optimisation reports exist, but general model-backed Evaluation and Robustness/WFO paths remain absent or under design. | Progress the independent Evaluation and Robustness producer paths; preserve absence/limitations in the existing projection. | Independent artifacts identify claim scope, protected data, limitations, negative findings, and dissent; no Coordinator verdict substitutes for either authority. |
| Agent-to-experiment integration | Cross-boundary gap. GAP-04-03 must join approved Data/Strategy returns to proposal, execution, review, and terminal outcome without granting the Coordinator experiment or quality authority. | Implement GAP-04-03 after the upstream model and protocol/job decisions; qualify denial, mismatch, retry, recovery, and approval paths. | Public trajectory ends in a reproducible experiment/evidence bundle or typed blocker, with canonical refs at every handoff. |
| Feature acceptance and implementation gap | No single acceptance item proves the complete agent-to-experiment path; the deterministic evidence-join seam is now qualified separately. | The feature-qualification slice composes the delivered approved handoff, durable worker, exact join, and independent review projections. | The retained UJ-08 fixture proves exact proposal → approval → durable job → deterministic run receipt → concurrent independent evidence or blocker → terminal outcome, with fresh-process join recovery. Controlled model acceptance and scientific producer maturity remain separate gates. |

**Dependency order:** review Experiment Design authority; apply the accepted durable operation contract and resolve replay
identity; implement the bounded agent handoff; make independent review artifacts available; then complete the UJ-08 feature-qualification slice. Until independent Evaluation/Robustness
artifacts exist, the journey may prove deterministic execution and explicit absence, but cannot support a full research
quality claim.

### Evidence-review gap diagnosis (UJ-09)

**Baseline:** canonical artifact references, producer-owned review evidence, human next decisions, rich backtest review,
comparison exclusions, retained public trajectory evidence, and bounded checkpoint recovery exist as inspectable slices.
The Console has no unified agent evidence graph; independent review producer maturity and the agent session workspace
remain open.

**Gaps to fill:**

| Gap | Diagnosis | Next product step | Closure evidence |
| --- | --- | --- | --- |
| Evidence graph projection | Human-surface gap. Producer evidence and retained trajectory are queryable, but the reviewer needs one exact session/branch/run graph with claim scope and limitations. | GAP-04-02 supplies the session projection and Console workspace; keep producer calculations and the delivered trajectory verifier outside the Console. | API and UI resolve exact refs and preserve missing, incompatible, negative, and incomplete states with claim-level blockers. |
| Next-decision artifact | Delivered product contract. The human can record reject/refine/continue and bounded successor inputs against exact run/data/implementation/assumption/evidence refs. | Use the delivered revisioned command/read path as the input to the unified agent evidence workspace. | A fresh process reopens the decision, its rationale, actor/time, limitations, and bounded successor experiment. |
| Independent review boundary | Maturity dependency. A model conclusion or Coordinator receipt is not the Evaluation Agent's independent research-quality verdict. | Complete the existing Evaluation and Robustness architecture records and their producer paths before presenting stronger claims; GAP-03-02 must label unavailable maturity. | Review distinguishes agent recommendation, deterministic diagnostics, independent Evaluation, Robustness findings, and human decision. |
| Feature acceptance and implementation gap | The component contracts are delivered; no single human-surface acceptance item yet proves review after session recovery and evidence gaps. | The feature-qualification slice should compose the delivered GAP-03-02/03/04 and GAP-04-04 boundaries with GAP-04-02. | Browser/API fixture opens the evidence graph, records reject/refine/continue or successor, and reconstructs the decision after restart. |

**Dependency order:** expose the agent session projection through GAP-04-02; then compose the delivered review evidence,
next-decision, execution, and trajectory boundaries into the UJ-09 feature-qualification slice. Independent review
producer maturity remains its own gate. UJ-09 can be useful before all review agents exist if the UI explicitly labels
missing evidence; it must never convert absence into a positive verdict.

### Cross-journey delivery sequence

1. **Unblock qualification:** resolve the Coordinator model gate, then rerun Data and Strategy specialist campaigns.
2. **Fix public observability:** settle the session/trajectory projection and Console command boundary, including fresh
   process and concurrent branch identity.
3. **Close specialist investigation:** complete the UJ-04 and UJ-07 feature-qualification slices against the same pinned environment and record their
   exclusions.
4. **Extend experiment authority:** complete the remaining Experiment Design architecture review, implement the
   approved model-backed handoff, apply the accepted durable operation contract, and enforce replay identity before
   expanding the agent loop.
5. **Build experiment/review path:** deliver GAP-04-03, GAP-03-01/02/03/04, and independent review artifacts; preserve
   explicit blockers where a producer is not yet available.
6. **Qualify the human outcomes:** complete the UJ-08 and UJ-09 feature-qualification slices, and link their retained evidence to Product State. A feature is complete only when its own decision can be made and reconstructed, even if the result is
   a justified stop.

## Detailed story audit — UJ-05 / US-05-01

**User story:** As a researcher, I can move an explicitly approved candidate into observable paper trading and stop or
reconcile it safely, so operational evidence remains attributable and reversible while funded live execution stays a
later decision.

### Acceptance criteria

- A human reviews the research evidence, risk limits, unresolved limitations, and exact strategy/risk/data versions, then
  creates an explicit paper-trading admission or rejection record.
- Deployment preparation pins the candidate, configuration, model/feature evidence where applicable, broker/account
  scope, data policy, and monitoring limits; agents cannot approve or perform this transition.
- Paper runtime startup recovers open orders, validates broker positions and universe, establishes a session identity,
  and fails closed on ambiguity or out-of-scope broker state.
- The operator can inspect health, market-data freshness, orders, fills, positions, risk decisions, portfolio state,
  reconciliation attempts, and incidents; controls can pause/stop and preserve the reason.
- Paper execution is qualified through representative stale-data, broker mismatch, duplicate-trigger, rejected-order,
  restart, and halt scenarios. Funded live brokerage execution is not required for the current horizon.

### Repository audit — 5 October 2026

**Implemented:** core `TraderService` supports `once`, loop, and Postgres-NOTIFY realtime modes; persistent broker
construction; startup recovery; Alpaca-backed portfolio synchronization and universe validation; stale-data checks;
single-flight cycle execution; deterministic client-order IDs; risk filtering; broker response/fill persistence; periodic
order reconciliation; metrics; health/status payloads; and operator commands for status, health, positions, open orders,
halt status/set/clear, and reconciliation. Backtests always force the internal paper broker. ML deployment manifests
and parity validation can produce bounded model paper eligibility, but do not grant trading authority.

**Implemented for the current paper horizon:** the Console exposes paper-runtime status and read-only operational
evidence, a human-owned candidate admission pins the strategy/risk/data and evidence versions, and the authorized
command path covers start, pause, stop, halt, and reconciliation with audited receipts. A retained deterministic
internal-paper campaign now exercises the runtime incident matrix and records the admission, exact configuration and
broker scope, runtime/session identities, broker and risk outcomes, reconciliation result, and incident receipt for
each phase. External Alpaca-paper checks remain explicitly optional, and funded-live execution still needs a separate
admission standard. Research agents and MCP tools remain prohibited from broker mutation.

| Acceptance point | Evidence coverage | Repository evidence |
| --- | --- | --- |
| Runtime safety and reconciliation | Implemented and covered by the retained paper incident campaign | `src/trader/docs/runtime.md`, `src/trader/docs/runtime_hot_path_and_reconciliation.md`, `src/trader/runtime`, `tests/cross_package/qualification/test_paper_trading_admission_campaign.py` |
| Paper broker and risk path | Implemented and tested through runtime contracts | `src/trader/docs/broker_and_portfolio.md`, `tests/trader/runtime` |
| Candidate/deployment admission | Human paper admission is implemented; funded-live admission remains future | `src/trader_research/governance/paper_admission.py`, `src/trader_console_api/services/paper_operator_commands.py` |
| Console operational observability/control | Implemented for the current read-only and authorized paper-command surface | `src/trader_console_api/docs/usage.md`, `apps/trader-console/src/features/paper-operations` |
| Controlled paper qualification | Deterministic internal-paper campaign retained; external Alpaca-paper checks are not part of the offline gate | `tests/cross_package/qualification/test_paper_trading_admission_campaign.py`, `src/trader/docs/runtime.md` |

### Capability evidence and remaining behavior

- **GAP-05-01 — Paper-candidate admission record:** delivered as the human decision, evidence refs, exact versions,
  risk limits, broker/account scope, monitoring policy, and explicit paper eligibility for a general strategy candidate.
- **GAP-05-02 — Console paper operations read model:** delivered for runtime heartbeat/health, data freshness, session,
  orders, fills, positions, risk outcomes, reconciliation, and incident history with unavailable/incomplete states preserved.
- **GAP-05-03 — Authorized paper controls:** delivered as the explicit API/service boundary for operator-owned start,
  pause, stop, and halt/reconcile actions with audit receipts and no agent/MCP access to broker mutation.
- **GAP-05-04 — Paper qualification campaign:** completed for the current paper horizon through a retained deterministic
  internal-paper campaign. The campaign covers startup recovery, stale data, mismatch, duplicate triggers, rejected
  orders, restart, halt, reconciliation, and operator intervention; its threshold and limits remain explicit.

## Functional requirement audit — FR-01 through FR-14

The journeys above are the user-facing order of work. This index checks the existing functional requirements against the
same repository evidence and prevents a journey gap from hiding a cross-cutting contract gap.

| Requirement | Evidence coverage | Evidence and remaining gap |
| --- | --- | --- |
| **FR-01 — Data identity and provenance** | Partial across the lifecycle | Data, Console, authoring, replay, and research persistence carry exact scope, evidence, and bar-content identity; a unified lifecycle reconstruction remains. |
| **FR-02 — Data exploration and fitness** | Partial | Console discovery, bars, windows, quality, completeness, provider capability, provenance, and bounded alternative comparison are exposed; broader provider and universe workflows remain bounded. |
| **FR-03 — Versioned strategy construction** | Partial | Admission, immutable specifications, isolated coding, catalogue discovery, and Console implementation lineage exist; the hypothesis brief, controlled model path, and integrated handoff remain. |
| **FR-04 — Reproducible backtest execution** | Partial at Console execution | Research/core execution, exact data handoff, replay identity, and successful worker/review qualification are controlled; broader lifecycle failure campaigns remain. |
| **FR-05 — Backtest evidence and limits** | Partial at review decision | Core and Console expose rich run evidence, review evidence, next decisions, and the successful worker journey; independent producer maturity and broader failure campaigns remain. |
| **FR-06 — Fair comparison and inference** | Partial | Compatible comparison and typed review evidence exist; general inference, robustness, and walk-forward producer paths remain incomplete. |
| **FR-07 — Bounded agent research** | Partial | Session, authority, budgets, specialist loops, and MCP policy exist; controlled third-party model acceptance and extension into experiment execution remain open. |
| **FR-08 — Governed MCP access** | Implemented for the registered research surface; qualification remains scoped | Typed registration, envelopes, ownership, side-effect policy, and research-agent prohibitions are documented and tested. Real-model campaign evidence remains part of GAP-04-01. |
| **FR-09 — Research trace and recoverability** | Partial as a controlled qualification claim | Redacted public events, bounded checkpoints, fresh-process recovery, canonical receipts, and the human Console projection/worker exist; deterministic retained concurrent trajectory qualification is delivered, while controlled model and cross-journey acceptance remain open. |
| **FR-10 — Console research workflow** | Partial | Data, authoring, execution, review, comparison, and agent-session screens now exist as separate slices; exact cross-slice qualification and paper continuity remain open. |
| **FR-11 — Controlled deployment** | Implemented for the current paper horizon; funded-live admission remains future | Human paper admission records exact versions, evidence, limits, broker scope, monitoring policy, expiry, and human approval; the retained campaign supports paper admission without claiming funded-live readiness. |
| **FR-12 — Trading observability and intervention** | Implemented for core and Console paper operation; external broker qualification remains bounded | Runtime status, health, reconciliation, halt, read-only operational evidence, and authorized human commands are covered by the retained campaign's incident matrix. |
| **FR-13 — Auditability across the lifecycle** | Partial across seams | Domain artifacts, data/authoring continuity, next-decision records, retained trajectory, and paper admission lineage exist individually; they are not yet one inspectable cross-journey chain. |
| **FR-14 — Demonstrable quantitative development evidence** | Partial | The repository contains reproducible data, implementation, backtest, review, agent, trajectory, and paper-operation evidence; an integrated case study remains a product outcome. |

FR-08 is the only requirement whose registered deterministic contract is currently implemented without a new product
surface in this tranche. Its real-world utility still depends on the model qualification and human workflow gaps that
consume it. This audit therefore treats implementation, qualification, and human usability as separate claims.

## Capability gaps and next-step orientation

These are relative delivery sizes, not calendar promises. **S** is a bounded change inside one package with a known
contract and focused tests. **M** crosses a small number of package or persistence seams and needs an integration check.
**L** crosses several packages, introduces a new authority or evidence boundary, or requires controlled model/broker
qualification. The size includes implementation, documentation, and verification; it is not a measure of product value.

| Requirement | Gap size | Why the gap has this size | Capability steps and dependency |
| --- | --- | --- | --- |
| FR-01 — Data identity and provenance | **L** | Data, Console, authoring, replay, and research persistence now carry exact scope, evidence, and bar-content identity; a unified lifecycle reconstruction remains. | Delivered GAP-01-02, GAP-06-01/02/03/04 provide saved scope, quality/provenance, authoring continuity, replay identity, and integrated qualification. |
| FR-02 — Data exploration and fitness | **M** | Data services, Console evidence, and bounded saved-scope comparison are delivered; broader provider and universe workflows remain bounded. | Delivered GAP-01-01/03/04 and GAP-06-01; future work must preserve independent alternative evidence. |
| FR-03 — Versioned strategy construction | **L** | Deterministic admission and Console implementation lineage are delivered; human brief/candidate/proposal surfaces are implemented; controlled model behavior and full journey qualification remain separate boundaries. | Delivered GAP-02-02 provides admission/version/source lineage; Manual brief and exact-reuse handoff are delivered; **GAP-02-03** and model-backed variants remain. |
| FR-04 — Reproducible backtest execution | **L** | Core/research execution, exact data handoff, replay identity, and successful Console worker/review qualification are delivered; failure-state campaigns remain. | Delivered GAP-06-02/03/04 and GAP-03-04 provide identity continuity and the successful path; **GAP-03-01** remains for broader lifecycle outcomes. |
| FR-05 — Backtest evidence and limits | **L** | Rich run evidence, Evaluation/Adversarial projection, next-decision capture, and the successful Console lifecycle are delivered; independent producer maturity and failure campaigns remain. | Delivered GAP-03-02/03/04; **GAP-03-01** and independent robustness/inference producers remain. |
| FR-06 — Fair comparison and inference | **M** | Compatibility rules and review evidence projection are delivered; general inference, robustness, and walk-forward producers remain incomplete. | Delivered GAP-03-02/03; independent producer paths remain larger roadmap capabilities. |
| FR-07 — Bounded agent research | **L** | Runtime contracts exist, but controlled model behavior and the handoff into experiment design/execution are unqualified external boundaries. | Existing IMP-05/IMP-07 plus **GAP-02-03 (L):** Strategy qualification; **GAP-04-01 (L):** Coordinator/Data/Strategy campaign; **GAP-04-03 (L):** experiment handoff. Controlled qualification gates any autonomy claim. |
| FR-08 — Governed MCP access | **L** | Registration, envelopes, ownership, and prohibitions are implemented; the remaining real-world claim requires controlled qualification across model, tool catalogue, transport, and failure behavior. | **GAP-04-01 (L):** qualification campaign is the material remaining task; no new MCP contract is required for the current deterministic surface. |
| FR-09 — Research trace and recoverability | **L** | Redacted events, checkpoints, and the human Console projection/worker now exist; deterministic retained concurrent trajectory qualification is delivered, while controlled model and cross-journey acceptance remain. | **GAP-04-04 (M):** delivered retained trajectory fixture and branch/recovery qualification. GAP-04-02 supplies the implemented read/command surface. |
| FR-10 — Console research workflow | **L** | The Console now has data, authoring, execution, review, comparison, paper-operations, and agent-session slices; preserving context across them is a multi-seam integration. | **GAP-06-02/04 (M/L):** data handoff; **GAP-02-02 (M):** strategy lineage; **GAP-03-03/04 (M/L):** decision and review; **GAP-04-02 (L):** delivered agent workspace; **GAP-05-02/03 (L):** paper operations. Each boundary must be qualified before the whole journey. |
| FR-11 — Controlled deployment | **L** | Human paper admission, authorized transition, and the current deterministic incident campaign are delivered; funded-live admission remains a future product decision. | Delivered GAP-05-01/02/03/04 provide the current paper horizon; model-specific ML eligibility remains a collaborator, not the general admission contract. |
| FR-12 — Trading observability and intervention | **L** | Core and Console paper read/command surfaces and the deterministic incident campaign are delivered; external broker qualification remains bounded. | Delivered GAP-05-02/03/04 cover the current paper horizon; funded-live operation is outside it. |
| FR-13 — Auditability across the lifecycle | **L** | Domain artifacts, data/authoring continuity, review decisions, retained trajectory, and paper admission now exist individually; one unified chain across all journeys remains. | Delivered GAP-01-02, GAP-03-03/04, GAP-04-04, and GAP-05-04 provide the component evidence; cross-journey reconstruction remains. |
| FR-14 — Demonstrable quantitative development evidence | **M** after the foundations | The repository now contains reproducible data, implementation, backtest, review, trajectory, and paper-operation evidence; the missing product outcome is a reviewed case study that explains choices, limitations, and revisions. | Delivered GAP-03-03/04, GAP-04-04, and GAP-05-04 supply evidence inputs; **GAP-02-04** and the human case-study outcome remain downstream. |

### Sequence implied by capability dependencies

1. **Complete the remaining identity seams:** refine the hypothesis brief and Console session projection. Delivered scope, quality, implementation, replay, review, decision, and trajectory identities
   are inputs that later work must carry without re-entry.
2. **Prove remaining research execution states:** broaden worker failure/reconciliation qualification and make independent
   Evaluation/Robustness producer maturity explicit. The successful worker-to-review path, evidence projection, replay
   identity, and next-decision record are already qualified.
3. **Qualify bounded agent automation:** run the pinned third-party model campaign and extend the approved specialist
   return into Experiment Design and deterministic execution, using the delivered public trajectory evidence.
4. **Extend paper operation only if the horizon changes:** the current human admission, Console operations, authorized
   controls, and deterministic incident campaign are qualified; funded live execution remains outside this sequence.
5. **Assemble professional evidence:** use the accepted artifacts and decisions to produce a reproducible case study with
   explicit limitations and revisions, satisfying FR-14 without making an unsupported profitability claim.

## Next-step orientation for executable capability gaps

The following is the historical gap analysis. Its standalone Experiment Design proposals were superseded by the
[accepted agent responsibilities](_plans/agent_designs.md#research-agent-responsibilities) on 1 December 2026.

The audit above describes the product gap; this section records the next implementation steps. Every gap has a named
contract boundary, data flow, repository surface, verification fixture, documentation change, dependency, and completion
evidence. The paths below are the intended seams, not permission to bypass package ownership.
Each implementation should first align its contract and focused tests with this playbook, then add the next adapter
or UI projection. A gap closes only when the contract tests, package docs,
and the stated integrated evidence all pass.

### Data identity and exploration (UJ-06 / UJ-01)

#### GAP-06-01 / GAP-01-01 — Console data evidence

**Delivered boundary:** the producer-owned `console_read.data_scope_evidence` projection resolves the matching Data
manifest and quality report for a selected scope. The Console renders provider/source policy, coverage, completeness,
findings, warnings, provenance, and complete, partial, stale, warning, empty, and unavailable states without
recalculating Data quality.

**Evidence:** `src/trader_console_api/{contracts.py,repositories/resources.py,services/resources.py,routers/resources.py}`,
`apps/trader-console/src/features/market-data/`, and the API/browser fixtures covering the state matrix. The remaining
UJ-01 orientation is bounded comparison of independent source or window alternatives.

#### GAP-06-02 — Exact scope handoff

**Delivered boundary:** the typed saved-scope handoff carries symbols or universe, asset class, timeframe, interval,
UTC window, source/provider policy, manifest identity, quality identity, and freshness state into authoring. Immutable
persistence and preflight reject stale, unavailable, changed, or policy-mismatched evidence instead of replacing it
with aggregate coverage.

**Evidence:** `src/trader_console_api/{contracts.py,repositories/{saved_data_scopes.py,backtest_definitions.py},services,routers}`,
`apps/trader-console/src/features/{market-data,backtest-authoring}/`, and the integrated data-to-backtest API/browser
fixture.

#### GAP-06-03 — Replay data identity

**Delivered boundary:** qualified Data manifests carry a deterministic bar-content digest and source semantics distinct
from query-scope identity. Research backtest preflight re-reads the exact scope before invoking `BacktestRunner`, fails
closed on changed rows, partial reloads, source substitution, malformed identity, or scope mismatch, and records the
qualified/observed digests, row counts, source semantics, and validation timestamp in the receipt.

**Evidence:** `src/trader_research/foundation/replay_identity.py`, `src/trader_research/data/{inventory.py,evidence.py}`,
`src/trader_research/experiments/backtests/execution.py`, and the identity/inventory/backtest tests. Broader worker
failure and reconciliation campaigns remain in GAP-03-01.

#### GAP-06-04 — End-to-end data qualification

**Delivered boundary:** an instrument-agnostic isolated fixture selects a bounded scope, renders evidence, saves and
reopens it, carries the exact identity into authoring, persists a definition, submits execution, and opens review. It
also proves stale and mismatch blockers remain actionable and cannot create a definition.

**Evidence:** `tests/cross_package/workflows/test_console_data_to_backtest.py` and
`apps/trader-console/tests/e2e/data-to-backtest.spec.ts`, with the corresponding Console tutorial and Product State
record. Broader failed/ambiguous worker outcomes remain in the UJ-03 execution boundary.

#### GAP-01-02 — Saved data scope

**Delivered boundary:** immutable saved-scope records reference the exact manifest/quality evidence and preserve scope,
source policy, creator, and freshness. Reopen/revalidation returns explicit active, stale, unavailable, or superseded
states and never silently refreshes or widens the scope.

**Evidence:** `src/trader_console_api/repositories/{saved_data_scopes.py,saved_data_scopes_schema.py}`,
`src/trader_console_api/services/saved_data_scopes.py`, the market-data save/reopen feature, and its persistence/API
fixtures.

#### GAP-01-03 — Data alternative comparison (M)

**Delivered boundary:** the read-only Console comparison contract accepts two to eight saved scope IDs and compares
only the requested source/window dimensions. It preserves each scope's manifest, quality, coverage, and provenance
evidence, reports incompatible or unavailable alternatives with explicit exclusion reasons, and never merges bars or
selects a preferred provider.

**Evidence:** `src/trader_console_api/{data_scope_comparison_contracts.py,repositories/data_scope_comparisons.py,services/data_scope_comparisons.py,routers/data_scope_comparisons.py}`, the market-data comparison panel, and
`apps/trader-console/tests/e2e/data-alternatives.spec.ts`.

#### GAP-01-04 — Discovery completeness contract

**Delivered boundary:** Data, MCP, and Console responses distinguish complete, partial, stale, and unavailable
catalogues from discover-only, load-capable, and unavailable provider capability. Catalogue visibility is never treated
as proof that bounded loading will succeed.

**Evidence:** provider/catalogue normalization, MCP envelopes, Console resource projections, and the discovery state
fixtures/tutorial examples. GAP-01-03 adds bounded source/window comparison without merging bars or selecting a
preferred provider.

### Strategy construction (UJ-02)

#### GAP-02-01 — Hypothesis and experiment brief (M)

**Delivered human boundary:** Console authors, accepts and revises a canonical brief without overwriting prior intent.
The actual PostgreSQL/API/browser campaign reopens exact revisions after restart; canonical handoffs preserve typed
Data requirements and decision rules. This does not accept a model-backed Experiment Design architecture or qualify
that model. The contract/ownership checklist below remains the reference for that separate agent surface.

1. **Contract and flow:** settle the Experiment Design owner and define a typed brief containing question, mechanism,
   falsifier, intended universe/timeframe, bounded data requirements, strategy intent, risk intent, assumptions,
   expected evidence, and outcome-to-decision rules. Persist a revisioned brief and expose references that Data,
   Strategy, and Evaluation can consume without copying intent.
2. **Owning surfaces:** extend `src/trader_research/governance/` (or its agreed Experiment Design module), its
   artifact store/projection, and MCP registration only if agents need to create proposals. Console reads and edits go
   through `src/trader_console_api/` and a dedicated feature; agents never write the human decision directly.
3. **Verification:** contract validation, revision/idempotency, missing falsifier, incompatible scope, authorization,
   and serialization tests; one cross-package fixture passes the same brief into Data and Strategy planning.
4. **Docs/evidence:** update governance architecture, MCP contracts/tools if exposed, Console usage, and Product State.
   Completion is a durable brief with a visible revision and a downstream handoff that preserves the intended decision.

#### GAP-02-02 — Console implementation lineage

**Delivered boundary:** authoring carries admitted implementation/version, validation and admission report references,
strategy/risk specification identity, source hash, provenance, and the explicit reuse/adapt/author decision. Resolution
and preflight fail closed on missing, changed, or incompatible lineage while retaining the allowlist authority.

**Evidence:** `src/trader_console_api/services/implementation_lineage.py`, Console authoring contracts/repositories/UI,
`src/trader_research/experiments/implementations/`, and lineage/preflight/API/browser fixtures. Hypothesis capture,
controlled model qualification, and integrated candidate handoff remain separate UJ-02 behavior.

#### GAP-02-03 — Controlled Strategy Engineering qualification (L)

1. **Qualification flow:** pin the third-party model/provider profile, agent program, MCP catalogue, environment,
   budgets, and fixture inputs. Run exact reuse, adaptation, new authorship, failed admission, repair, interruption,
   and fresh-process restart cases; retain only public inputs, decisions, artifacts, and receipts.
2. **Owning surfaces:** use `src/trader_agents/` model/runtime and Strategy specialist boundaries plus existing
   `tests/cross_package/qualification/test_agentic_real_model_campaign.py`; do not modify qualification results into
   deterministic mocks.
3. **Verification:** mandatory gates for tool selection, authority denial, schema validity, admission independence,
   repeatability, and recovery. A failed gate remains a failed qualification with diagnostic evidence.
4. **Docs/evidence:** update `src/trader_agents/docs/{qualification.md,architecture.md}` and the linked IMP-07/
   Product State record. Completion requires a retained campaign report naming the exact profile and passing every
   mandatory phase.

#### GAP-02-04 — Hypothesis-to-candidate handoff (L)

**Delivered manual boundary:** the actual Console journey authors an accepted question, selects exact admitted versions,
retains compatibility and Data hashes, creates a candidate and prospective proposal, obtains explicit human approval,
executes the maintained backtest, and records a human decision with honest missing-science blockers. It supports one
symbol and one unfiltered Data requirement. Independent admitted adaptations can execute through the canonical boundary;
model-generated adaptation/authorship and broader Data scope remain separately qualified variants. The deterministic
producer/browser evidence is `tests/cross_package/workflows/test_console_manual_research_journey.py`.

1. **Scenario and flow:** compose a fixture from brief revision to catalogue search, compatibility decision, isolated
   Coding Workspace or maintained reuse, independent admission, strategy/risk specs, and a candidate record. Preserve
   every upstream artifact reference and stop on any authority or validation failure.
2. **Owning surfaces:** existing `src/trader_research/{governance,coding,experiments}/`, Strategy MCP tools, and a
   Console candidate read model; no direct agent access to persistence internals.
3. **Verification:** cross-package Postgres fixture, agent policy tests, browser review, and restart/idempotency cases.
   Assert the candidate cannot exist without admission and lineage.
4. **Docs/evidence:** update research coding/experiments docs, agent roles/tools/contracts, Console tutorial, and
   Product State. Completion is one reconstructable candidate record linked to its brief, source, admission, and specs.

### Backtest execution and review (UJ-03)

#### GAP-03-01 — Producer-backed Console execution qualification (existing TRD-273/TRD-274) (L)

1. **Contract and flow:** finish the real Console worker-to-`BacktestRunner` path using the persisted definition and
   exact evidence handoff; map queued, running, completed, partial, failed, stale-worker, outage, and
   reconciliation-required outcomes without inventing a second execution engine.
2. **Owning surfaces:** existing `src/trader_console_api/services/{backtest_worker.py,backtest_executor.py}` and
   execution repositories, `src/trader/` runner contracts, and the TRD-273/TRD-274 scope.
3. **Verification:** isolated Postgres worker fixtures with restart, duplicate submission, lost response, partial
   persistence, and reconciliation cases; broaden `tests/trader_console_api/services/test_backtest_worker.py` and the
   cross-package qualification suite.
4. **Docs/evidence:** update Console architecture/usage and `src/trader/docs/runtime.md`. Completion is a producer
   backed receipt for every lifecycle state and an explicit reconciliation result.

#### GAP-03-02 — Review statistical and robustness evidence

**Delivered boundary:** run and comparison review now projects producer-owned Evaluation, multiple-testing, and
Adversarial/robustness evidence with exact identity, claim scope, protected-data roles, limitations, and explicit
available, missing, incompatible, and blocked states. Exploratory optimisation output cannot become independent
confirmation.

**Evidence:** `console_read.research_review_evidence`, typed Console contracts/repositories/services, review/comparison
panels, and the focused API/browser fixtures. General robustness/WFO producer maturity remains a separate capability.

#### GAP-03-03 — Next-decision record

**Delivered boundary:** a human-principal-only revisioned artifact records reject, refine, or continue, rationale,
actor/time, exact run/data/implementation/assumption/review references, limitations, and bounded successor inputs.
Canonical digests, idempotent replay, same-chain validation, and fresh-process reads preserve the decision without
starting execution or paper trading.

**Evidence:** `src/trader_research/governance/next_decisions.py`, Console next-decision contracts/repositories/services,
backtest-review panel, and API/browser/reopen fixtures.

#### GAP-03-04 — Research execution journey qualification

**Delivered boundary:** an isolated API/worker/browser fixture proves the successful data-to-definition-to-worker-to-review
path with exact scope identity, assumptions, benchmark/performance, risk, fills, warnings, typed review evidence, and a
human next decision. The worker uses the canonical `BacktestRunner` and persists the typed result snapshot.

**Evidence:** `tests/cross_package/workflows/test_console_execution_to_review.py`,
`tests/cross_package/workflows/test_console_execution_to_review_browser.py`, and
`apps/trader-console/tests/e2e/execution-to-review.spec.ts`. Broader stale-worker, partial, failed, outage, and
reconciliation-required campaigns remain in GAP-03-01.

### Agent research journeys (UJ-04, UJ-07, UJ-08, UJ-09)

#### GAP-04-01 — Controlled third-party model qualification (existing IMP-05/IMP-07 context) (L)

1. **Qualification flow:** pin model/runtime/provider, prompts or public program inputs, tool catalogue version,
   environment, budgets, and fixture data; run Coordinator/Data/Strategy ambiguity, denial, recovery, interruption,
   and repeatability phases. Treat the current LFM failure and strict turn-schema failure as diagnostic states, not
   acceptance.
2. **Owning surfaces:** `src/trader_agents/{model_runtime,coordination,specialists,mcp,observability}/` and the
   existing IMP-05/IMP-07 records; MCP remains the only agent-facing platform boundary.
3. **Verification:** retain redacted public trajectory, canonical artifact receipts, policy decisions, and failure
   diagnostics; require every mandatory gate in the controlled qualification suite to pass.
4. **Docs/evidence:** update `src/trader_agents/docs/{qualification.md,roles_and_authority.md,architecture.md}` and
   Product State. Completion is a signed campaign result with exact identities and no unresolved mandatory gate.

#### GAP-04-02 — Console agent session workspace (L)

**Delivered boundary:** the Console exposes a redacted session projection with identity, objective, allowlisted scope,
budgets, specialist progress, public transitions, evidence references, and terminal outcome. Human-owner authorization
is enforced for reads and command intents. A separate leased worker applies inspect, interrupt, resume, and cancel
through the agent-owned runtime, with explicit resume approval, fresh-process recovery, lease renewal, and ambiguous
lost-response handling. The browser workspace covers loading, failure, interruption, resume, and cancellation states.

**Evidence:** `src/trader_console_api/{services/agent_sessions.py,agent_session_worker.py,routers/agent_sessions.py}`,
`src/trader_agents/application/{runtime.py,session_commands.py}`, `apps/trader-console/src/features/agent-sessions/`,
and the focused API/runtime/worker/browser fixture suites. Hidden prompts, completions, reasoning, raw tool payloads,
credentials, and source code remain outside the public projection. Full-stack trajectory/session qualification remains
separate from this deterministic implementation boundary.

#### GAP-04-03 — Agent-to-experiment handoff (L)

1. **Contract and flow:** extend Coordinator agenda and specialist returns with an Experiment Design proposal, explicit
   human approval, deterministic execution request, review artifact joins, and terminal decision. Keep each specialist's
   ownership and use MCP tool calls where registered.
2. **Owning surfaces:** `src/trader_agents/coordination/`, governance orchestration/proposals, MCP registration in
   `src/trader_mcp/`, and existing experiment services. Update allowlists only with an authority review.
3. **Verification:** policy/authority denial, proposal revision, approval, deterministic execution, timeout/retry,
   recovery, and evidence reconciliation tests across fresh Postgres schemas.
4. **Docs/evidence:** update `src/trader_agents/docs/{architecture.md,roles_and_authority.md}`,
   `src/trader_mcp/docs/{tools.md,contracts.md}`, research experiment docs, and Product State. Completion is a public
   trajectory ending in a reviewable experiment and decision receipt.

#### GAP-04-04 — Agent trajectory qualification

**Delivered boundary:** the retained public trajectory sink/verifier preserves exact session/program/model/catalogue
identity, concurrent branch attribution, redacted public events, duplicate/sink-failure handling, fresh-process
checkpoint recovery, and terminal decision lineage. Query APIs keep this diagnostic projection separate from canonical
research artifacts; no new event or checkpoint schema was introduced.

**Evidence:** `src/trader_agents/observability/`, checkpoint projection, retained trajectory fixtures, and the focused
observability/qualification suites. Durable product event persistence and controlled third-party-model acceptance remain
separate boundaries.

### Paper operation (UJ-05)

#### GAP-05-01 — Paper-candidate admission record (L)

1. **Contract and flow:** define a human-owned admission artifact with candidate/evidence refs, exact strategy/risk/data
   versions, risk limits, broker/account scope, monitoring policy, decision, approver, timestamp, and expiry/revocation.
   Admission is a prerequisite for paper startup; agents and MCP cannot create or approve it.
2. **Owning surfaces:** governance/artifact store and projection in `src/trader_research/` or the agreed core boundary;
   Console command repository/service/router; core runtime consumes a read-only admission reference.
3. **Verification:** approval/rejection, expired/revoked, missing evidence, version mismatch, duplicate command, and
   unauthorized agent/MCP cases; Postgres schema compatibility and audit receipt tests.
4. **Docs/evidence:** update `src/trader/docs/{runtime.md,broker_and_portfolio.md}`, governance docs, Console usage,
   agent roles/tools, and Product State. Completion is a paper startup that refuses a candidate without a valid record.

#### GAP-05-02 — Console paper operations read model (L)

1. **Contract and flow:** map core/operator status into a read-only Console projection for heartbeat/health, freshness,
   session, orders, fills, positions, risk outcomes, reconciliation, and incidents. Preserve unavailable, stale, and
   incomplete states and timestamps; do not infer them from a green health check.
2. **Owning surfaces:** core payloads under `src/trader/`, projection/repository/service/router under
   `src/trader_console_api/`, and a paper-operations feature under `apps/trader-console/src/features/`.
3. **Verification:** contract mapping, stale feed, broker outage, mismatch, partial history, and reconciliation cases;
   API and browser tests use a deterministic runtime fixture.
4. **Docs/evidence:** update Console architecture/usage/tutorial, `src/trader/docs/runtime_hot_path_and_reconciliation.md`,
   and Product State. Completion is a read-only operational screen whose timestamps and source identities are visible.

#### GAP-05-03 — Authorized paper controls (L)

1. **Contract and flow:** add explicit operator-principal authorization for start, pause, stop, halt, and reconcile;
   route commands through a Console application service to existing core operator functions, record idempotent audit
   receipts, and return ambiguous outcomes for reconciliation. Keep MCP/agent tool policy read-only for broker state.
2. **Owning surfaces:** `src/trader_console_api/{contracts.py,services,routers,repositories}` and core operator
   primitives under `src/trader/`; UI controls follow the paper operations feature.
3. **Verification:** authority matrix, duplicate command, timeout, stale operator session, halt clearing, broker outage,
   and audit persistence tests. Add a boundary test proving agents/MCP cannot invoke mutation routes.
4. **Docs/evidence:** update Console API/architecture, `src/trader/docs/runtime.md`, `src/trader_mcp/docs/{tools.md,contracts.md}`
   if policy text changes, and Product State. Completion is an audited operator action with a deterministic failure path.

#### GAP-05-04 — Paper qualification campaign

**Delivered boundary:** the retained deterministic internal-paper campaign exercises startup recovery, stale data,
broker/universe mismatch, duplicate triggers, risk and broker rejection, fresh-service restart, halt, reconciliation,
and operator intervention. Each phase records admission/configuration/broker scope, runtime/session identity, responses,
risk actions, reconciliation result, incident receipt, thresholds, and known limits; no funded-live claim follows.

**Evidence:** `tests/cross_package/qualification/test_paper_trading_admission_campaign.py`, runtime hot-path and
reconciliation documentation, and the paper-operations Console boundary. Alpaca-paper account checks remain opt-in and
outside the repeatable offline gate.

### Definition of a closed capability gap

A gap closes only after its focused tests, required cross-package or external qualification, documentation checks, and
evidence artifact are complete. This keeps a “partial” capability measurable: the remaining work is the unchecked steps
above, not an unbounded feeling that the feature is incomplete.

## Candidate functional requirements

Each requirement describes observable behavior and names the journey it supports. The exact thresholds, instruments,
brokers, timeframes, and first-release scope remain open until reviewed.

### FR-01 — Data identity and provenance

Trader identifies each data source, instrument, timeframe, time window, ingestion operation, and resulting dataset or
snapshot so a research result can be traced to the data actually used. Supports UJ-01, UJ-02, UJ-03, UJ-06, UJ-07, and UJ-08.

### FR-02 — Data exploration and fitness

The Console exposes bounded data discovery, visualization, coverage, quality, and missing-data states; Jared can judge
fitness for a question before a strategy or backtest uses the data. Supports UJ-01, UJ-03, UJ-06, and UJ-07.

### FR-03 — Versioned strategy construction

Trader accepts a hypothesis, strategy logic, parameters, and risk controls as inspectable versioned inputs, validates
their interfaces, and reports failures before execution. Supports UJ-02, UJ-07, and UJ-08.

### FR-04 — Reproducible backtest execution

A backtest fixes its strategy and risk versions, data scope, initial state, costs, execution assumptions, and code
identity; repeating the same inputs yields the same deterministic result or an explicit environmental difference.
Supports UJ-03, UJ-08, and UJ-09.

### FR-05 — Backtest evidence and limits

Trader records decisions, orders, fills, positions, risk actions, accounting, warnings, and incomplete states so the
Console can show what a run supports and what simulation cannot establish. Supports UJ-03, UJ-08, and UJ-09.

### FR-06 — Fair comparison and inference

The Console and research services compare compatible runs, identify exclusions, and present appropriate statistical
significance, multiple-testing, and robustness evidence before a stronger claim is made. Supports UJ-03, UJ-08, and UJ-09.

### FR-07 — Bounded agent research

Jared can give the agent system an objective, scope, budget, and authority envelope; agents can propose and conduct
permitted research steps, return evidence, and ask for direction when the next step exceeds that envelope. Supports
UJ-04, UJ-07, and UJ-08.

### FR-08 — Governed MCP access

MCP exposes typed, discoverable research capabilities with explicit ownership, side effects, input bounds, output
envelopes, errors, and artifact references. Agent authority is checked before a tool acts. Supports UJ-04, UJ-07, and UJ-08.

### FR-09 — Research trace and recoverability

Agent and platform actions preserve public decisions, exact artifact lineage, and enough bounded state to inspect or
resume interrupted research without repeating accepted mutations or persisting hidden reasoning. Supports UJ-04 and UJ-09.

### FR-10 — Console research workflow

The Console lets Jared move from data to strategy definition, backtest submission, run review, comparison, and a
documented next decision without losing scope or evidence links. Supports UJ-01, UJ-02, UJ-03, UJ-04, UJ-08, and UJ-09.

### FR-11 — Controlled deployment

Trader requires an explicit human decision, pinned strategy/risk configuration, qualification evidence, and declared
limits before moving a candidate into paper or eventual real trading. Research agents do not directly place orders or
change broker state. Supports UJ-05.

### FR-12 — Trading observability and intervention

The Console shows operational health, broker reconciliation, orders, fills, positions, risk events, and strategy state;
Jared can inspect, pause, stop, and respond to failures through authorized controls. Supports UJ-05.

### FR-13 — Auditability across the lifecycle

Data, strategy, experiment, agent, deployment, and trading records retain stable identity, actor or requester, inputs,
decisions, timestamps, and evidence references sufficient to reconstruct an outcome. Supports UJ-01 through UJ-09.

### FR-14 — Demonstrable quantitative development evidence

Trader can present reproducible examples of quantitative reasoning and engineering work, including hypotheses,
implementation choices, tests, results, limitations, and revisions, without relying on an unsupported profitability
claim. This serves Jared's professional goal across UJ-02 through UJ-09.

## Questions for joint refinement

1. Which data-scope fields and evidence must always be fixed before an instrument-agnostic UJ-06 run can begin?
2. How much of strategy ideation and experiment design should agents do autonomously inside an approved envelope?
3. Which claims must be statistically tested, and what level of robustness evidence is sufficient to advance a
   candidate rather than merely explore it?
4. What form of professional evidence would be most useful to you: reproducible case studies, a public portfolio,
   demonstrations, or something else?

The intent is ready for revision, not acceptance. We should refine the journeys and requirements against Jared's
answers and real examples, then record an explicit human review of the resulting version.
