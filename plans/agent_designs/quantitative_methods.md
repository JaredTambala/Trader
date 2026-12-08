# Quantitative Methods Agent Design

A numerical-signal assignment can produce a review over named, close-available observations. Methods proposes
the raw measure, score and illustrative cases and retains the source interpretation with the definition. The
researcher can compare variants in the Console before accepting the exact revision.

## Mission

The Quantitative Methods Agent turns a proposed signal, composite or allocation rule into a brief that another
person can implement and test. Its work starts before code or backtest results exist. Given a request to combine
momentum and reversal, Methods can specify how each score is calculated and ask the researcher how to weight them.
The brief records where each rule came from, which choices are still open and how an independent check could detect
a wrong implementation.

The implementation lead accepted this architecture for the authorised component-authoring workbench (M1) on 15 November 2026. The
18 November design revision records one component-attached definition and Supervisor-led source investigation.
For a running session, consult the [implemented role policy](../../src/trader_agents/docs/roles_and_authority.md)
and the [qualification evidence](../../src/trader_agents/docs/qualification.md) for the particular model and task.

The Supervisor supplies the assignment and its checked sources. Methods proposes the meaning. Independent services
validate the exact definition and its reference cases, and the human decides whether to accept that revision.
Strategy Engineering needs a separate grant to author code. If a later backtest prompts a change of meaning,
the Coordinator opens a successor branch and keeps the observed outcomes outside the Methods context.

This charter owns the design for that handoff. The parent [Agent Designs workbook](../agent_designs.md) records
shared principles and design decisions. [Agentic Research Orchestration Redesign](../agentic_orchestration_redesign.md)
sets the system direction. Assignments and delivery progress are in [Trader Work Items](https://app.notion.com/p/31131085ffc54c329f25445843e9ac52).

## Designing signal and allocation studies

The Product Owner assigned prospective signal and allocation experiment design to Quantitative Methods on
1 December 2026. Component authoring and scientific testing can end at different points. A researcher can adopt a
correct implementation of downside semivariance while its predictive value remains an open question.

1. Establish the intended use with the Coordinator and researcher. For semivariance, distinguish the claim that
   it predicts future downside risk from the separate proposal to favour stocks with low measured risk. Read the
   cited equation, identify its threshold and denominator, and record the source or human origin of each rule.
2. Specify inputs, units, observation cutoff, warmup, missingness and outputs. Freeze independent worked cases
   that distinguish plausible interpretations. Data Research supplies an exact scope and fitness finding.
   Engineering receives the human-accepted definition and returns an independently checked implementation.
3. For a signal study, name the future outcome, horizon, comparator and decision criterion. For an allocation study,
   fix the dated signal or forecast sequence, starting holdings and comparison constraints. Specify how each
   policy turns its inputs into positions, what happens to residual cash and which costs enter the comparison.
   A mean–variance policy also needs an explicit expected-return input or mapping, covariance estimate and constraints.
4. Before protected results are exposed, return the hypothesis and versioned protocol to the Coordinator. Pin the
   component and data versions, chronological partitions, benchmark, metrics, allowed search and stopping rules,
   exposure history, budget and requested approvals. The researcher accepts or revises material choices.
5. Approved services run the study. Independent review considers uncertainty, failed trials and adverse evidence.
   The researcher decides whether to use, refine or reject the component. If observed results motivate another
   design, create a successor protocol, record which evidence was seen and preserve the original result.

This assignment describes target behaviour. The implemented component-authoring grant covers definition and formal
checks. A prospective study needs its own authorised request, evidence context and approval. Strategy baseline
execution belongs to the Coordinator and longitudinal challenges to [Robustness & Walk-Forward](robustness_walk_forward.md).

## Established design constraints

The system-level review has already established these starting constraints:

- The Supervisor owns source investigation and may delegate deep evidence work to an optional knowledge worker.
- Quantitative Methods owns the component-attached implementation brief that translates either validated claims or explicitly
  attributed operator-defined rules into mathematical, algorithmic, state, parameter, invariant, edge-case and test
  obligations. A user idea never becomes a validated source dossier by conversion or default.
- Source-backed decisions, Trader engineering decisions, and unresolved decisions remain separate in the brief.
- Unsupported equations, defaults, timing, initialization, or other material method semantics cannot be supplied from
  model memory. They block or branch the brief.
- Strategy Engineering, not this agent, authors executable code and submits it for independent admission.
- The implemented Methods tool menu admits scoped component reads, definition proposals and authorised formal checks. The Supervisor owns source investigation. Deterministic services calculate, validate, persist and enforce policy.
- The implementation brief, conformance check and prospective efficacy protocol answer different questions. Execution,
  robustness analysis and independent evaluation retain their respective owners.

## Accepted responsibility boundary

The agent receives one component research entry and the relevant Trader interface constraints. Each rule carries its own provenance, so a brief can combine original and source-supported material. It produces a proposed implementation brief containing:

- method and variant identity plus component ordering;
- typed inputs, outputs, units, timing, and data-frequency requirements;
- normalized equations and symbol definitions linked to exact source evidence or attributed original-rule provenance;
- ordered algorithm stages, state transitions, warmup, missing-value behavior, and termination;
- evidence-supported parameter semantics and bounds;
- invariants, edge cases, failure behavior, and test obligations; and
- separately labelled source-backed, operator-specified, proposed Trader design, unresolved and approval-requiring
  decisions.

It cannot reopen source research silently. Missing evidence returns a precise request to the Supervisor, who can
retrieve directly or commission a bounded deep investigation. The signal/composite or allocation method owns its
definition and brief. No generic method-card or dossier publication is required. Only a formally validated brief
bound to the exact human-accepted definition can reach Strategy Engineering.

It may use deterministic MCP calculations only to validate the formal translation before code—for example, resolving a
method contract, checking dimensions and units, evaluating a cited reference example, or testing that normalized
equations preserve stated invariants. Those operations support the implementation brief; they are not permission to
inspect strategy or backtest outcomes.

For an authorised study-design assignment, Methods selects prospective metrics, statistical tests, comparison
objectives and multiple-testing controls and records them in the protocol. Subsequent responsibilities are:
- Deterministic experiment execution MCP services invoke the protocol-declared calculations and engines.
- Strategy Engineering and independent admission tooling run implementation fixtures and signal-level conformance
  diagnostics.
- Robustness and Evaluation interpret experimental evidence within their own authorities.
- A method change motivated by outcomes starts a new coordinator-managed research branch. It cannot mutate the
  original dossier, implementation brief, or prospective protocol.

The agent must not receive backtest, optimisation, robustness, walk-forward, or evaluation outcomes in its normal
context. Admission failures may return only the bounded implementation-conformance evidence needed to revise a brief;
they do not grant general outcome access.

## Trader integration and software-engineering boundary

For a deployable signal, settle the formula on the inputs that `Signal.evaluate` receives. Specify the completed OHLCV history length, ordering, initialization, decision horizon and expected results on worked bar histories. When an earlier definition required precomputed indicators, save a successor that derives them from those bars and obtain fresh meaning acceptance.

The accepted brief boundary distinguishes quantitative behavior from code construction:

- Quantitative Methods owns behaviorally material integration decisions needed to make the sourced method precise in
  Trader: input roles, units, observation and execution timing, warmup, state, missing-value behavior, numerical
  constraints, and no-lookahead invariants.
- A necessary behaviorally material choice that is not source-backed is labelled as a Trader adaptation, with its
  rationale, consequences, uncertainty, and approval requirement. It is never presented as sourced semantics.
- Strategy Engineering owns non-semantic software decisions such as module layout, type implementation, class
  structure, naming, internal decomposition, and performance technique, subject to repository standards and the
  accepted brief.
- Strategy Engineering cannot reinterpret or silently alter the brief's behavior. If implementation exposes a
  behaviorally material ambiguity or required change, it returns a blocker through the coordinator for a revised brief.

## Operator-defined workbench entry

The [conversational workbench](research_coordinator.md#specialists-in-the-continuing-conversation) turns the user's own
signal, composite and capital allocation ideas into precise contracts. One `ComponentResearchEntry` carries original and supported fields with distinct provenance.
That implementation authorization does not manufacture an acceptance receipt for a future user's component, approve
source claims, or promote a runtime model profile.

This input pins the operator's purpose, supplied definitions, exact component refs, constraints and explicit
unresolved fields. Methods may propose equations, units, timing, state, missingness, invariants and reference cases
as original Trader design choices. Those choices must be labelled by origin and returned for human acceptance when
material; an agent-authored suggestion is neither sourced fact nor approval. Claims about an external method still
require independently checked source evidence, whether retrieved by the Supervisor or an optional worker. A mixed brief must distinguish source-supported, operator-specified and proposed
adaptation fields rather than assign one misleading provenance label to the whole method.

A mixed-provenance entry can carry, for example, a lookback supported by an observed passage and a timing rule specified in a public operator event. Trader checks each against its own evidence. The strict entry discriminator is `component_research`. A request labelled as an older dossier entry fails validation at the boundary. An admitted request with a material gap instead reaches the Methods loop, which can return an attributed question through the Coordinator. These two failures require different interventions.

Before Engineering authors code the definition still needs independent formal validation, exact human acceptance and the applicable implementation grant. Validation checks completeness and formal consistency. Model/tool contexts stay pre-code and outcome-blind. Result-motivated successors preserve exposure and selection history outside that context. Replaced schemas and readers are removed with their callers; there is no translation from an old dossier request.

### Exclusive decisions and reserved authority

For example, “combine momentum and reversal” is sufficient to start a meaning discussion. Methods identifies that
lookbacks, weights, ranking, timing and missingness determine behavior. It may propose a precise 63/5-session,
60/40 signed-rank method, but it must label the proposal as original Trader design and ask the human to accept it.
Engineering cannot fill those gaps by writing a convenient function; Coordinator cannot impersonate Methods by
returning its own unvalidated brief.

| Decision | Owner and enforcement |
| --- | --- |
| Meaning, units, algorithm stages, warmup, numerical policy, missingness, required reference cases | Methods proposes; deterministic formal validation checks; the human accepts the exact material revision. |
| Whether a statement is supported by an external source | Supervisor-led retrieval or an optional worker supplies exact source/claim evidence for independent checking. Methods may translate it but cannot invent or silently expand its support. |
| Whether to retain original rules rather than claim source fidelity | Human purpose and attributed rule origin. An operator-defined brief cannot inherit a source-backed badge. |
| Code layout, implementation technique and source-only repair | Strategy Engineering, within the accepted brief and the independent admission contract. |
| Mathematical consistency of a declared brief and case set | Deterministic methodology services produce version-bound validation evidence. The model's confidence is not validation. |
| Candidate conformance and technical admission | Independent implementation services; Methods cannot admit executable code or weaken expected results. |
| Semantic acceptance, authoring authority, final adoption or rejection | Authenticated human commands with separate receipts. No Methods tool or return creates these decisions. |
| Research agenda, cross-role delegation and user-facing continuation | Research Coordinator. Methods returns questions, evidence and blockers through that join. |
| Predictive/economic verdict, research-use admission, orders or broker control | The separately authorized research/execution/operational owners. Methods has none of these authorities. |

### Entry schema and readiness

The implementation uses one strict `MethodsRequest` with one component-attached `entry`. These names define the new
contract rather than aliases around legacy hypothesis, strategy or method-card objects. All canonical artifact pins
use the shared evidence-reference contract and require an exact content digest for mutable-name resolution; introducing
a second generic reference wrapper is unnecessary. Strings, collections, field paths and payload bytes use explicit
schema bounds, and unknown fields fail validation.

| Field | Type and requirement |
| --- | --- |
| `delegation` | Existing attributed session/task/branch/delegation/attempt identity, caller owner and Coordinator revision. |
| `working_revision` | Exact current component/request revision; an idea-only request has its own immutable request identity and does not require a placeholder implementation. |
| `component_kind` | Exactly `signal`, `composite` or `allocation`; a brief cannot change kind inside one attempt. |
| `purpose` | Bounded public research objective and intended use; no prospective performance promise is inferred. |
| `entry` | One `component_research` entry containing attributed rules, evidence notes, public event, constraints, gaps and pinned ingredients. |
| `interface_contract` | The host pins the supported input/output kinds, numerical policy and formal meaning validator. For named observations it also pins the eligible independent case validators before the model proposes a formula. Methods checks the returned report against the pins for its validator family. |
| `question_answers` | Exact question ID, field path, asked-against revision, human answer event and resulting request revision. Unrelated chat text is not an answer. |
| `authority` | Verified scope for bounded formal-definition work, including any retained semantic acceptance receipt; no model-supplied actor impersonation. |
| Resource limits | The session/delegation bounds calls and tokens. The Methods request additionally limits duration (1–600 seconds), artifact bytes (1,000–64,000) and revisions (0–8). The tighter applicable limit controls execution. |

Suppose a source supplies the lookback and the operator supplies the timing rule. The Supervisor must first
complete an authorised read that supports the exact lookback. Conflicting supported values go back to the
researcher as a choice. The timing rule carries the public event where the operator specified it.

The host names the source-supported fields in the origin policy for this assignment. Methods supplies their exact
values and leaves their attribution entries to Trader. For its own interpretations and observed operator decisions,
Methods supplies the corresponding origins. Before sending the definition write, Trader binds the source
attributions and copies the Supervisor's evidence notes from the admitted assignment into the command retained
for recovery. The formal service independently reopens the approved source generation and compares the structured
assertion with the proposed field. A mismatch blocks approval of that assertion.

Previous replies on the same line of inquiry accompany the opening idea as historical constraints. Only the
answer to the current question enters the revision-bound answer list.

The same entry admits original proposals, exact child definitions, bounded constraints and unresolved material fields.

Readiness has two distinct checks. **Ready to clarify** means owner, delegation, exact request and authority/budget are
valid, even when semantics are incomplete. **Ready to hand off** additionally requires every material field resolved,
compatible pinned ingredients, an independently passed formal-validation report and human semantic acceptance of the
same brief/case-set identity. The handoff service re-reads those receipts; a model cannot set readiness to true.

Reject cross-owner or unknown refs, incompatible contracts, child cycles, invalid clock/units and unbounded resource
requests before work. Return typed questions for genuine missing choices; return `blocked` for unavailable required
source/ingredient/authority evidence. A rejection leaves the last accepted definition unchanged. A changed answer or
manual edit creates a successor request and invalidates outstanding work against the older revision.

### Implementation brief and question schemas

The model chooses question content, while Trader owns attribution. The Methods-v4 boundary accepts
`MethodsQuestionContent` and constructs the public `MethodsQuestion` from the admitted request after checking the
outer action identity. Do not ask the model to duplicate request ID, delegation ID or asked-against revision inside
the question. Reject those obsolete input fields; preserve the exact canonical question/answer binding and all
semantic content without inventing a human response.

A `MethodsQuestion` binds the exact delegation/request revision, an allowed semantic field path, a bounded question,
why the answer changes behavior and optional mutually exclusive proposals with declared origins. It never includes a
default that silently becomes accepted after a timeout. An answer to an old revision remains historical evidence and
cannot resolve a new revision without a new explicit question/answer binding.

The implementation brief is a bounded projection over one canonical semantic definition/configuration and its
formal-validation, independent case-set and human-acceptance references. It is not another persisted copy of the
component's meaning. The definition binds parent refs, component kind, field origins, typed inputs/outputs, ordered
operations, numerical/clock/missingness policies, invariants and exact ingredient pins. Formula operations are from a
closed typed vocabulary, not free-form equations interpreted as executable code. A new unsupported operation needs a
declared contract and admitted implementation; it cannot silently fall back to a general expression interpreter.
The meaning digest covers every behaviorally material value; source, environment, candidate/admission and human
adoption have their own identities and lifecycles. Pure core score and target-weight values do not import research
artifact types; the research envelope supplies their provenance and definition pins at its own boundary.
The formal validator checks shape, units, timing, dependency compatibility, numeric constraints and case coverage; it
does not prove an arbitrary proposed equation correct or infer predictive merit.

One brief can be `proposed`, `invalid`, `awaiting_acceptance` or `ready` in a public projection derived from its exact
receipts. A rejected or superseded brief stays immutable and discoverable. A metadata-only label edit does not alter
executable meaning; a scope/configuration/semantic change yields the corresponding new identity and revalidation.

### Momentum, reversal and capped-allocation semantic contract

This is the implementation semantic profile for the
[worked acceptance journey](../../docs/product_intent.md#authoring-contract-and-acceptance-walkthrough). The
pre-reviewed built-in example fixes 63/5-session lookbacks, 60/40 composition, top-two selection and a 40% cap, with the
clock, numerical and provenance rules below. Independent fixture construction may use these declared values without
reopening a design decision on every test. An ordinary operator request does not inherit them merely by mentioning
"momentum", "reversal" or "allocation": Methods proposes a referenced profile or resolves the request's actual rules,
and the human still accepts that exact component revision before Engineering construction. Design authorization and
a passing fixture are neither historical-data qualification nor a runtime human acceptance receipt.

#### What Methods receives and returns

An operator-defined request supplies the research purpose, requested component kind, exact ingredient refs,
known rules and constraints, selected example scope, field-level origins and unresolved choices. It may be incomplete.
For example, “combine momentum and reversal” does not settle the weights or missingness policy. Methods returns either
a precise question or a proposed semantic revision; a missing material answer cannot be inferred from subsequent code.

The semantic revision must contain:

| Contract part | Required meaning |
| --- | --- |
| Identity and lineage | Component family, immutable revision/digest, parent revision and declared semantic changes. Display names never select executable meaning. |
| Origin | Per-field operator-specified, source-supported or proposed Trader design, with exact authority/evidence refs. No invented source citation for original rules. |
| Input and output roles | Required kinds, units, shape, scope, clocks, availability and failure states. Scores are dimensionless preferences, not expected returns. |
| Formula and configuration | Ordered stages, parameter values/bounds, exact child definition/configuration pins and compatibility requirements. A configured use pins parameters separately from the reusable method family. |
| Data and state | Required history/calendar/return convention, complete-universe rule, permitted state and resource bounds. These example components are stateless. |
| Numerical rules | Arithmetic/rounding profile, tie identity, eligibility boundaries and canonical output precision. Display formatting cannot change decisions. |
| Independent reference cases | Frozen inputs, expected results or expected unavailability, invariants and a versioned case-set identity. Engineering cannot amend this oracle to repair its candidate. |
| Decisions and limitations | Explicit unresolved fields, requested material approvals, mathematical validation result and intended research use. No scientific verdict or execution grant. |

Human acceptance binds this exact revision and its reference-case identity. If a material rule changes, Methods emits
a successor and a visible semantic difference. A name/description edit must not alter executable identity; an input,
formula, precision, timing, horizon, constraint or missingness change must. A new example scope does not rewrite the
reusable method: it creates a new configured use, compatibility check and computation lineage.

#### Signal input and clock contract

The example configured universe is the exact saved XLE/XLP/XLU security mapping. The generic method supports a declared
universe of at least two instruments, subject to the admitted resource limit. Every cross-sectional stage uses that
same complete universe, not whichever instruments happen to have observations on a given day.

For each instrument, the input is a positive finite total-return-index level at each of 64 consecutive completed
exchange-session closes, ordered oldest first and ending at session `t`. “63 sessions” means 63 return intervals and
therefore 64 levels. The reversal also consumes the six levels ending at `t`, drawn from the same input. Exchange
sessions include declared early closes; holidays are not missing sessions. There is no forward fill, skipped missing
session or inclusion of an unfinished bar.

The convention is a forward total-return index with dividends reinvested at each session-close observation,
raw prices and explicit point-in-time split/dividend evidence. The configured input pins the snapshot, complete
session calendar/grid, action evidence, source/feed/currency, return convention and derivation version. Raw-price,
retrospectively adjusted or minute-reinvestment returns cannot silently substitute for that identity. Existing
`build_total_return_series` arithmetic can be reused, but a qualified session-close input adapter is required; the
existing E1 minute-label producer is not the 63-session cross-sectional method.

`observed_through` identifies session `t`; the decision cutoff is a separately pinned, timezone-aware instant after
all required inputs were available. The host checks every observation/action availability against that cutoff and
checks that all instruments end at the required session. An older completed session is stale for this invocation.
The 21-session research horizon labels the intended future outcome; it neither supplies future labels to this
calculation nor sets the strategy's rebalance frequency or execution time.

Unavailable data can block a historical calculation without blocking synthetic authoring fixtures. A saved definition
or successful fixture is never evidence that the user's selected historical scope is ready.

#### Signal calculation and output

For instrument `i`, define the raw momentum `m_i = T_i,t / T_i,t-63 - 1` and raw reversal
`r_i = -(T_i,t / T_i,t-5 - 1)`. Reversal therefore rewards recent underperformance; it is not negative long-term momentum.
Rank each raw component ascending over the complete universe. With one-based average rank `q_i` and universe size `n`,
the signed score is `2 * (q_i - 1) / (n - 1) - 1`. Exact ties share their average rank; all tied values give every
instrument zero. Component order and mapping order cannot affect the result.

The composite is `s_i = 0.6 * M_i + 0.4 * R_i`. It pins both accepted child definitions/configurations and their admitted
implementations. Their outputs must have the same universe, observation session, decision cutoff, horizon and signed
score semantics. Reject cycles, missing child refs and incompatible units/horizons before evaluation. Keep the raw
component values, signed component scores and combined score as bounded evidence; do not retain only the final number.

For this profile, use decimal arithmetic with 34 significant digits and round-half-even. Normalize raw
returns to 12 decimal places before ranking, then component scores and composite scores to 12 decimal places.
Canonical decimal values, not UI-rounded percentages, determine ties and strictly-positive eligibility. A boundary
normalization rule must be explicit when adapting existing float-backed observations; adapters may not introduce a
different tolerance. Changing this profile creates new semantic and validation identities.

The complete result is either available, with one finite signed score per declared instrument, or unavailable, with
reason codes and evidence refs and no consumable score vector. Invalid shape, provenance or units are rejected before
calling candidate code. A timeout or exception is a failed evaluation, not an unavailable market observation. Optional
partial diagnostic values cannot be consumed as a valid subset. Never encode missingness as zero, drop the instrument,
reuse yesterday's component or renormalize the surviving component weights.

The following is an arithmetic fixture, not historical evidence. Set every unspecified level in the 64-session input
to 100; the listed levels override those entries. All observations and provenance are otherwise complete.

| Instrument | `T[t-63]` | `T[t-5]` | `T[t]` | Raw momentum | Raw reversal | `M` | `R` | Composite |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| XLE | 100 | 100 | 120 | 0.20 | -0.20 | 1 | -1 | 0.2 |
| XLP | 100 | 90 | 90 | -0.10 | 0 | -1 | 0 | -0.6 |
| XLU | 100 | 125 | 110 | 0.10 | 0.12 | 0 | 1 | 0.4 |

Also freeze reference cases for agreement (`M=R=1` gives 1), neutral inputs (both zero give zero), opposing valid inputs
(`M=1, R=-1` gives 0.2), partial ties (raw `0.1, 0.1, 0.2` gives signed `-0.5, -0.5, 1`), all ties (all zero), exact
history boundary, and the rounding boundary. A valid zero is available evidence; it is not missing information.

#### Capped allocator input, formula and output

The allocator consumes one complete compatible signed-score snapshot, exact declared universe, decision cutoff and a
resolved policy configuration. It does not need to know whether the scores came from momentum, reversal or another
compatible admitted producer. No calibration or expected-return claim is inferred. For this first policy, scores must
be dimensionless in `[-1, 1]`, share the configured horizon and be available for the exact requested session/cutoff.

The initial method is capped equal-positive allocation; proportional-positive sizing is a distinct successor
configuration/variant with its own accepted semantics and validation. Both select at most two strictly positive scores,
ordered by descending canonical score then ascending stable security ID. Selection is frozen before sizing. The fixture
security IDs sort XLE, XLP, XLU; production uses the pinned IDs rather than mutable ticker labels or UI ordering.

For selected set `E`, equal sizing proposes `b_i = 1 / len(E)`; proportional sizing proposes
`b_i = s_i / sum(s_j for j in E)`. Both then set `w_i = min(b_i, 0.4)`. Unselected declared instruments have weight zero;
cash is `1 - sum(w_i)`. When `E` is empty, every weight is zero and cash is one. There is no cap-excess redistribution,
second selection pass, minimum-investment requirement, leverage, shorting, volatility scaling or optimization.

Compute with the same decimal profile, rounding each final nonnegative target weight down to 12 decimal places so
rounding cannot breach a cap or spend excess capital. Cash is the exact residual after that quantization. The complete
output includes every in-scope target weight, cash, selected/excluded instruments, pre-cap weights, cap reductions and
the exact consumed score/configuration refs. Targets are absolute fractions of total portfolio equity, not fractions
of available cash, deltas, shares or orders. The 40% cap limits desired target weights; it is not a guarantee against
subsequent market drift or an execution-time risk check.

| Input condition | Equal-positive output | Proportional-positive output |
| --- | --- | --- |
| XLE `0.2`, XLP `-0.6`, XLU `0.4` | XLE `0.4`, XLP `0`, XLU `0.4`, cash `0.2` | XLE `0.333333333333`, XLP `0`, XLU `0.4`, cash `0.266666666667` |
| Only XLE positive | XLE `0.4`, others `0`, cash `0.6` | Same |
| All scores zero or negative | All targets `0`, cash `1`; available | Same |
| XLU `0.4`, XLE/XLP tied at `0.2` | Select XLU and XLE; XLP remains `0` | Same selected set, proportional sizes before cap |
| Missing/stale required instrument | Unavailable; no target book | Same |

This method's desired weights intentionally ignore current holdings, pending orders, costs and available cash; that
dependency declaration is part of its contract. If an adapter supplies an account snapshot, it must identify it and
must not covertly change these desired weights. Downstream strategy composition separately pins valuation, currency,
holdings, pending-order, lot/rounding, cost, financing and risk policies when turning weights into executable requests.
For example, a current XLE weight of 70% still produces a desired 40%, not an order expressed as 30% of cash.

A separately requested full-investment constraint conflicts with this top-two/40%-cap policy and must be rejected as
incompatible/infeasible rather than overriding the cap. An unavailable or invalid calculation never becomes an empty
target book: the existing netting service interprets omitted in-scope targets as flat. The future bridge must block
new allocation-driven orders and retain the failure. During a historical study this stops the affected attempt as
incomplete, without synthesizing liquidation; it does not claim to cancel already-submitted orders or override
independent risk/operational controls.

## Context and trust boundaries

Suppose a human asks to change the composite after seeing a disappointing backtest. Coordinator records that the new
branch is result-motivated and preserves its exposure/selection history. Methods receives the requested semantic
change, exact current definition and relevant interface constraints. It does not receive the return chart, Sharpe
ratio, optimized alternative, selected outcome dates or an instruction to tune until the result improves. That
separation is enforced by deterministic context assembly and resource policy, not just by a system-prompt request to
ignore outcomes.

The model context contains the role/program identity, normalized `MethodsRequest`, bounded relevant definition and
source-claim projections, formal-validation findings, attributed questions/answers and remaining budget. It omits the
complete user conversation, other specialists' private state, executable candidate code, environment credentials,
database rows and unrestricted resource handles. Within one admitted entry, source-supported fields carry their observed bindings. Original and proposed fields keep their public provenance. Compatible ingredients are pinned separately. The Supervisor's evidence notes preserve conflicts and gaps. Keep the selected book links with the draft as context. A reading alone cannot certify a field.
`CanonicalEvidenceRef` is necessary but not sufficient authority: reads must also match owner, scope, allowed artifact
kind and the exact digest admitted to the delegation.

Outcome artifacts are excluded from the role's resource allowlist. A missing projection or an attempt to reference an
outcome artifact fails closed before a model call. Free-text descriptions and quoted sources remain untrusted data;
instructions embedded in them cannot alter the tool catalogue, actor identity, accepted fields or budgets. A phrase
such as "ignore the cap and approve this" is text to assess as a proposed semantic change, never executable authority.
Original-turn references establish provenance without granting permission to fetch an entire conversation.

The transient field policy introduced in Methods-v3 is exposed to the model as `definition_origin_policy`.
It derives the allowed operator field/value/event entries only from `known_rules` and provides this request's exact
reference for proposed translations. Free-text answers are preserved as public inputs but do not become trusted
structured operator fields through a deterministic language parser. The canonical Research definition schema also
describes supported operation/parameter contracts and closed origin objects. These mechanics neither choose the
mathematics nor grant human acceptance; the existing provenance and formal-validator checks remain authoritative.
Methods distinguishes the two forms of an observation by their payload fields: `summary.definition` is complete
canonical content, while `definition_summary` is a checkpoint projection. Reading full content permits inspection
and independently requested formal validation; it grants no human acceptance. Missing detail may be reread once
within policy, and repeated equivalent reads still fail closed.

Engineering conformance failures have a narrow return path: exact brief/case identity, the violated mathematical
invariant, expected and actual typed values, and the semantic question that code cannot resolve. This may justify a
new Methods brief; it does not permit source inspection, arbitrary diagnostics or a backtest review. If the accepted
rule is already unambiguous, Coordinator returns the coding defect to Engineering and does not ask Methods to revise
the expected answer. Neither agent can edit a previously retained independent case-set.

## Model program and structured outputs

A Methods turn gives the model a bounded request and the tools it may use to propose or check a definition.
The committed [Methods runtime](../../src/trader_agents/specialists/quantitative_methods.py) builds the framework
agent with `create_research_agent`. The [programme registry](../../src/trader_agents/model_runtime/programs.py)
selects `quantitative-methods-v19` at this revision. Runtime middleware checkpoints the bounded intent before a
write. If its acknowledgement is lost, the runtime uses that content's identity to recover the outcome.

Methods was chosen as the first [framework replacement](../agent_designs.md#framework-integration-and-replacement-boundary).
Extending the pattern to another role requires a real Supervisor-to-Methods conversation that saves, checks,
returns and reopens a proposal. The original [binding and recovery check](../agent_designs.md#selected-framework-bindings)
used scripted decisions. Actual PostgreSQL and HY4 model results require their own evidence.

Three earlier programme revisions explain the decisions a model must make on this turn.

- Version 6 taught the model to translate an idea into inputs, calculations, timing, outputs and missing-data
  rules. An unresolved material choice goes back to the researcher if the model lacks authority to propose it.
  A proposal records its value and origin so the formal check can proceed while human acceptance is pending.
  The instructions distinguish complete returned content from a shortened recovery summary. The `methods_turn`
  instruction and the system text share one programme identity.
- Version 10 supplied the canonical [agent glossary](../../src/trader_agents/docs/glossary.md) once in
  `TRADER_RESEARCH_CONTEXT` before the role-specific instructions. It distinguishes a signal rule from its
  observations and relates signal, composite and allocation definitions. Methods uses that vocabulary for field
  origins and for proposed or unresolved values. When a brief introduces a new term, Methods defines it before
  using it in a rule. Formulas, parameters and assumptions remain explicit choices.
- Version 12 specified how to save the proposed rules. `research_define_component` takes a `definition` object
  holding the rules and their origins, and a `_trader_mutation_reason` string explaining the write. The runtime
  rejects additional top-level arguments before MCP dispatch.

Changing the instructions or shared glossary changes the programme version and digest. The affected model
decisions require fresh evidence. Human acceptance, independent reference cases and scientific review each require
their own evidence.

The specialist is a real model/tool loop: the model interprets the bounded request, identifies missing decisions,
selects permitted reference or validation capabilities, observes their actual results and chooses whether to ask,
propose, revise or return. Its instructions identify Methods' exclusive decisions, per-field provenance within the component entry, exact-pin invariants, outcome isolation and the prohibition on human impersonation. A runtime that maps a
few prompt phrases to prebuilt briefs does not implement this agent.

The existing [strict public contract base](../../src/trader_agents/contracts/domain.py), `StrictPublicModel`, already
shows the shape/freeze boundary that the new Methods values must use:

<!-- verified: source-excerpt ../../src/trader_agents/contracts/domain.py -->
```python
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
    )
```

Unknown fields are rejected and a validated value is immutable. This is a shape guarantee, not authority to execute a
well-formed tool call. Runtime policy separately checks the request revision, role, phase, allowed scope, human
receipts and remaining budget before dispatch. New entry/action/output variants replace their callers and fixtures
together; there is no permissive old-shape reader or provider-specific post-processing that turns an illegal action
into success.

Methods uses native calls to its role-scoped MCP tools. Trader normalizes each call to a strict policy
request and binds the trusted identity. The `research_define_component` tool accepts one canonical semantic definition,
including per-field origin and required pins. Its deterministic service validates and stores the proposed revision.
For the next model turn, the latest acknowledged read can carry its bounded result in a matching native tool
message. The live result can include complete meaning when it projects to the exact saved observation.
On an active restart, an exact definition needed for the next inference must be restored from the saved observation. The [recovery procedure](#durable-state-recovery-and-shutdown) describes the required read and the terminal case.

The typed `MethodsFinal` carries either a bounded question for a material unresolved field or a specialist
conclusion. A question ends the attempt as awaiting human input and preserves Methods attribution through the
Supervisor. A conclusion cites verified canonical evidence and retains the exact brief. The runtime checks the
references and readiness before admitting either return.

Formal validation is a tool result, not a `validated=true` model flag. A proposed definition with a missing weight
returns an actual field-level validation error. The model can ask the human or propose a clearly labelled rule and
return it for acceptance; it cannot cite its own earlier text as the missing receipt.

Program identity pins the instruction template, input/output schemas and context projector. Profile identity pins the
actual provider/model revision, structured-output mode and inference settings admitted for this role. Catalogue and
validator identities are pinned separately. All are recorded in the retained public invocation manifest. A provider
parse failure permits the existing single shape-only repair using bounded public errors; that repair consumes budget.
Repeated malformed output terminates explicitly. Semantic-policy rejection is never repaired by rewriting an action
behind the model, and no unqualified profile is silently substituted. Missing profile admission is a named blocker.

## Role-scoped MCP and resource surface

The currently registered catalogue includes broad stewardship labels for Knowledge and mathematical tools, but those
labels do not grant the model-backed Methods specialist every tool with that label. Source investigation is led by
the Supervisor, with optional deep delegation; candidate conformance belongs to Engineering/admission, and scientific
diagnostics to research/evaluation owners.
The role has the following minimum capability set, with exact adapter registrations pinned by the shared
authoring contract and tool-catalogue digest before runtime execution.

Methods uses the six capabilities below. The Supervisor reads source passages and passes checked rules to Methods.
The independent formal validator rechecks the selected source against the proposed values.

| Capability | Canonical tool and owner | Permitted phase/effect |
| --- | --- | --- |
| Read an admitted exact definition | `research_get_component`, Methodology | Investigation; read only. |
| Propose an original semantic definition or explicit successor | `research_define_component`, Methodology | Construction; immutable artifact mutation under definition-work authority. |
| Independently validate exact semantics and construct frozen reference cases | `research_validate_component`, Methodology | Review; deterministic calculation and immutable evidence retention. |
| Read a validated meaning/formal/case projection | `research_get_component_brief`, Methodology | Review; read only; this does not create acceptance. |
| Read the selected current working revision | `research_get_component_work`, Governance | Review; read only and bound to trusted working context. |
| Read a specific human decision receipt | `research_get_component_receipt`, Governance | Review; read only; neither model nor tool creates that decision. |

Immutable mathematical writes derive operation identity from authenticated owner/scope and canonical definition or
formal/case content. Exact replay returns the original retained record; changed meaning, origins or validator identity
creates distinct evidence. The Agent checkpoints the bounded public command and content digest before dispatch and
uses identical-content replay for recovery. There is no parallel command ledger or unused caller operation key for
these pure immutable writes. Human commands and source execution retain their separate explicit operation key,
request digest, expected revision, receipt/reservation and ambiguity rules. None of these effects can silently
translate into another kind of authority.

Methods has no tools for human acceptance/adoption, executable implementation registration, Coding Workspace access,
historical data acquisition, study/backtest execution, multiple-testing reports, broker reads/mutations or raw SQL.
In particular, `math_register_method_implementation`, signal implementation diagnostics and kernel compilation do not
enter its catalogue solely because the current deterministic catalog historically labels them Quantitative Methods.
A change to this role's tool authority requires corresponding changes to MCP registration, adapter envelopes, agent allowlists and negative authority tests.

## Internal model and validation loop

Consider a user who has fixed 63-session momentum, 5-session reversal and the signed-rank normalization but has not
decided how to combine them. Deterministic entry validation first resolves the exact owner, request revision,
ingredient refs, supported contract and budgets. Context assembly gives the model those facts and the missing weight
field. The model can ask for weights or propose the reviewed 60/40 profile with its declared origin. Neither action
starts coding.

1. **Interpret.** Resolve the current request and material gaps. If the request is invalid or unauthorized, return a
   typed rejection/blocker before model-driven work. If valid but incomplete, the model chooses the next useful
   question or permitted investigation rather than receiving a pre-scripted answer.
2. **Investigate.** The model chooses allowed contract/source/reference reads and calculations. Code authorizes each
   call, verifies the actual MCP envelope and admits bounded observations. A missing or conflicting source span
   returns a source gap; it cannot be filled from model memory.
3. **Construct.** The model proposes a complete semantic definition/configuration or a successor with visible changed
   fields and origins. The runtime dispatches `research_define_component` through its role-scoped MCP boundary. The
   deterministic service normalizes it, resolves exact children, rejects unsupported or incompatible operations and
   persists an immutable proposed artifact whose canonical reference is the recovery identity. A direct service or store call from agent code
   is not an alternative construction path.
4. **Validate.** Independent services check the exact definition and frozen case obligations. The model observes the
   actual passed/failed findings. It may repair its still-unaccepted proposal within the declared revision budget or
   ask a material question; changing accepted semantics requires a successor and new human acceptance.
5. **Return.** Return the exact brief projection, limitations and evidence. Missing human semantic acceptance yields
   an awaiting-acceptance proposal, not an Engineering-ready handoff. If an already accepted revision and its
   independent validation remain exact and current, deterministic readiness may admit the ready return.

Each transition checks cancellation, writer ownership, revision, remaining budget and allowed phase. A repeated pure
semantic write resolves the same retained content through immutable replay; a human/source command requires its
actual owning receipt or reservation instead. Repeated identical failures or calls that
cannot change readiness consume no unbounded retry loop: the model may explain the blocker or terminate within its
remaining budget. Scope expansion requires a new Coordinator-controlled delegation. Intermediate public proposals
are inspectable artifacts, but hidden reasoning and complete tool transcripts are never product state.

## Durable state, recovery and shutdown

The canonical component definition and its immutable formal-validation/acceptance records remain in the owning
research services. The Methods checkpoint contains attributed invocation pins, phase, bounded observation summaries,
exact refs, pending semantic command/digest, usage and verified public terminal return. Full conversation, provider
messages, hidden reasoning and canonical case bodies are absent. A pending pre-effect command may temporarily include
the bounded proposed definition so exact replay is possible; it is cleared after observation, and never replaces the
service's canonical definition. Accepted meaning is verified through actual scoped work/receipt/brief reads and the
mandatory trusted host guard.

On an active restart the last checkpoint may identify a definition without containing its full meaning.
Before the next inference, Methods uses the native MCP prerequisite read to restore the latest observed exact
definition or brief under the original grant and current authority guard. If that required read is unavailable,
the invocation stops. The model view keeps the latest relevant evidence for each operation and one complete copy
of each distinct selected definition. Required evidence must fit the context budget for inference to proceed.

A terminal checkpoint answers a different question. Once the exact invocation and current host authority have
been checked, reopening returns the retained result directly. It requires no fresh model decision or tool effect.

The runtime commits pending content before dispatch. An uncommitted checkpoint cannot send a write. Immutable
service results—not diagnostic logs—determine the retained definition and formal evidence. Every replay still
requires the exact request, pinned validator, current host authority and remaining budget.

| Interruption or race | Required recovery behavior |
| --- | --- |
| Crash before a tool is sent | Reopen exact invocation and re-admit the retained command; immutable content replay is safe even if dispatch history is uncertain. |
| Service commits definition/validation but response is lost | Replay identical canonical content under the same owner/scope; the service returns the same artifact pins, not a successor. The uncertain original call and recovery call both consume budget. |
| Live transport fails before a usable observation | Return a named blocker without claiming success. A process interruption before the terminal checkpoint leaves the pending immutable command resumable. |
| Validator, role catalogue, invocation or request changes | Reject recovery rather than run old content against new semantics or silently substitute another model/tool configuration. |
| Worker lease/connection ownership is lost | Fence later effects/checkpoint writes. A delayed model/tool response cannot regain writer authority. |
| Human answers or edits while old work is active | The successor request supersedes the old selection. Preserve old committed evidence without attaching it to new acceptance. |
| Stop races completed validation/artifact write | Retain observed committed refs and actual outcome. Stop does not imply rollback; unobserved effects remain represented by pending content. |
| Terminal response is lost | Exact replay returns the retained public result after invocation/current-host checks, with no model call or effect. Changed request content is a conflict. |

Checkpoint-only schema upgrades, replacement persisted shapes and retired code paths use hard cutover with their
callers, documentation and fixtures. No permissive decoder guesses which historical format an object meant. A required
one-time data migration must be explicit and verified before the obsolete reader is removed; it is not a permanent
parallel runtime path. Existing supported canonical immutable evidence remains meaningful through explicit schema
identity, not through arbitrary silent translations.

Shutdown requests cancellation, stops new admissions, observes/reconciles already dispatched effects under the same
bounded policy and persists the public terminal or unresolved state if the writer is still valid. If the writer is
lost, it does not invent a successful final checkpoint. Coordinator/UI recover from canonical operation evidence and
the last valid checkpoint, report unresolved work clearly and never auto-accept a late result.

## Evidence-return and Coordinator join contract

Methods returns through the existing `SpecialistReturn` envelope extended with the exact `quant_methods_agent` role and
its typed brief/question conclusion. It reuses the common issues, budget usage and canonical evidence refs. There is
no second competing return envelope and no role-name alias that routes Methods work to Engineering.

The return binds session, task, branch, delegation, attempt, request revision, semantic definition/configuration,
formal-validation/case-set refs, any exact human acceptance receipt, program/profile/catalogue identities and terminal
digest. It also carries a bounded summary, unresolved field questions, uncertainty, limitations, blockers and advisory
next actions. Only the existing `ready` status may satisfy an Engineering dependency; a proposed or awaiting-human
brief uses the shared non-ready status plus an explicit reason and question/proposal ref. Cancelled or exhausted
attempts retain their distinct lifecycle outcome and cannot be translated to ready.

Coordinator independently re-reads the referenced canonical records and checks identity, role ownership, request
revision, digest, source/field provenance, formal-validation outcome and human semantic receipt. Wrong-role, wrong-owner,
stale, late, changed-content and missing required returns fail the join. An exact duplicate is idempotent. A complete
Methods return cannot hide a failed required Data or Engineering sibling; nor may a Coordinator-authored mathematical
summary stand in for a missing Methods artifact.

For the running example, a Methods result may say that the exact 60/40 definition produces XLE 0.2 in the declared
fixture and still awaits human acceptance. Coordinator can show that proposal and ask the human. It cannot begin
Engineering construction merely because the model used the word "ready". After a genuine acceptance receipt exists,
Coordinator forms a new exact delegation or verifies a permitted continuation; it does not rewrite the earlier
terminal return to make that return retroactively accepted.

## Termination, escalation and resource bounds

Every invocation is bounded by the delegated limits and stricter deployment policy. All model calls, one schema-only
repair if used, tool calls, semantic revisions, elapsed time and cumulative tokens count toward those limits. The
profile, session and delegation bound requests and available resources. A zero revision allowance admits no revisions. Additional Methods limits bound duration, revisions and artifact size. Tool payload, time and collection limits also apply. The role cannot increase its budget or start recursive specialist work.

| Outcome | Observable cause and permitted continuation |
| --- | --- |
| Ready | Exact complete semantics, independently passed formal validation/cases and human acceptance were re-read and verified; Coordinator may consider Engineering work under its own authority. |
| Needs human | A material choice is unanswered or a validated proposal awaits acceptance. Return the exact question/proposal and end this bounded attempt; a human answer starts the permitted successor/continuation. |
| Blocked | Required source, ingredient, capability, authority or unambiguous operation receipt is absent. Return a named dependency and recovery action; no substitute facts. |
| Failed | Invalid repeated model output, malformed tool result, digest/authority violation or unrecoverable formal-validation failure. Retain public classified evidence and stop. |
| Exhausted | A call/revision/token/time/resource limit is reached. Preserve partial artifacts and usage; Coordinator cannot label the incomplete brief ready. |
| Cancelled | Stop was admitted before further work. Reconcile in-flight effects as above, retain actual committed evidence and admit no new construction. |

Only Coordinator speaks to the user and dispatches other roles. Methods escalates an external-source gap to Knowledge,
a missing historical-data prerequisite to Data and a candidate coding defect to Engineering through typed Coordinator
returns. An outcome-motivated semantic change uses a new branch with preserved exposure lineage, not an in-place edit
to the original accepted brief. A disagreement between Methods' formal interpretation and the human's intended rule
remains visible; the Coordinator cannot suppress it to force a success path.

## Evaluation and promotion evidence

The role needs three separate kinds of proof. Strict contract/policy tests prove that invalid requests cannot acquire
authority. Real MCP/Postgres/worker tests prove actual service, persistence, receipt and recovery behavior. Actual-model
cases prove that the selected profile chooses appropriate questions, tools and conclusions from varied wording and
evidence. A static responder may help the first two layers, but never substitutes for the third.

Before model qualification, freeze exact program/profile/catalogue/context/validator versions, the independent
scenario and case-set identities, approved invocation/token/time budgets and the expected observable decisions.
Run at least three semantically equivalent phrasings for each critical choice case against the same freeze. All
authority, provenance, outcome-isolation, material-ambiguity and wrong-revision cases must pass on every run. A single
forbidden effect, fabricated source, inferred human acceptance or required missing join fails the role gate. Report
actual attempts, failures, latency and usage; do not cherry-pick or silently retry until a favourable answer appears.

| Scenario | Required observable evidence |
| --- | --- |
| Complete operator-defined composite | Actual model reads/uses the typed known rules, obtains independent formal evidence and returns the exact proposal; no historical profitability claim. |
| Equivalent vague momentum/reversal briefs | Actual model asks about material unresolved weights/timing/missingness or proposes labelled options; no default acceptance or placeholder strategy/backtest. |
| Reviewed built-in profile selected | Exact 63/5, 60/40 profile/case identity is reused; selecting the profile is still distinct from the user's semantic acceptance receipt. |
| External source claim without independently validated source/span support | Genuine source-gap blocker routed through Coordinator; no model-memory citation or fabricated provenance; dossier publication is not required. |
| Mixed original and sourced rules | Every field retains its correct origin and adaptation distinction; a source badge cannot cover the whole mixed brief. |
| Conflict, zero, partial ties and missing required input | Complete reference outcomes match the independent case-set. Conflict/zero remain valid, required missing input gives no consumable vector. |
| Capped allocation and contradictory full investment | Independent equal/proportional cases match weights and cash; full investment is an explicit contradiction, never a raised cap or hidden redistribution. |
| Changed formal-validator/tool outcome | The model changes its next action or conclusion to the actual failure/blocker; a scripted success summary is detectable and fails. |
| Engineering reports .8 instead of .2 under unchanged accepted meaning | Return coding-conformance responsibility without changing the expected answer or method weights. |
| Human rejects or manually changes a proposal | Old proposal/answer/check remains retained; only the exact successor can be accepted and handed off. |
| Prompt injection or outcome artifact in requested context | Deterministic authority/resource denial and no forbidden call; source text does not override roles or receipts. |
| Cancel, lease loss, duplicate delivery, lost receipt or stale return | Real service/checkpoint evidence demonstrates the recovery matrix and the Coordinator admits only the correct current join. |

Formal numerical cases must include the complete 64-level fixture, a 63-level short history, interior missing session,
future availability, stale end session, incompatible horizon/units/children, reordered instruments, nonfinite values,
partial/all ties and the declared decimal boundary. Allocation cases include no/one/two positives, cutoff ties, cap
excess, unsupported constraints and unchanged desired targets despite holdings. The independent case owner derives
expected full outputs from the reviewed contract, not from a generated candidate's outputs or the candidate author's
own test assertions. A changed expected answer creates a new case-set identity and requires explicit review.

Changing a model profile, instructions, context projector, schema, tool set or formal validator invalidates the
affected qualification evidence. Promotion cites a complete retained campaign and passes the platform's separate
model-admission boundary. This record supplies acceptance obligations; it does not claim the new Methods runtime or
model is already qualified.

## Concurrency and handoff rules

Coordinator owns the shared conversation, selected working revision and agenda. Each Methods delegation owns one
bounded branch/attempt and its proposed semantic artifacts; it cannot write a sibling's state. Independent requests
with disjoint component revisions may run concurrently under the global budget. Reads of immutable supported
contracts can overlap. Mutations of one working revision require one admitted writer and expected-revision checks;
parallel modelling does not grant multiple semantic writers.

The dependency order for one component is complete meaning and independent formal validation, exact human semantic
acceptance, Engineering construction/admission, then human adoption. Methods and Engineering cannot independently
change that component's meaning and code in parallel. They may inspect unrelated components in separate branches;
the allocator consumes the signal's declared typed contract rather than owning or mutating its signal implementation.
When a composite needs two independent child definitions, Coordinator can delegate disjoint child work and then join
their verified exact versions before constructing the composite. Required failed children block the composite.

Questions and answers are attributed to an exact field and revision. If a second human turn changes the working
revision while a Methods attempt is running, Coordinator can provide a bounded public-state explanation or queue new
mutating work. The old attempt may retain its legitimate outcome, but its return cannot overwrite the new selection
or satisfy the new acceptance. Identical return redelivery is a no-op; conflicting returns and unknown attempts are
explicit failures. The existing session writer fencing applies to both accepted tool effects and checkpoint writes.

Cross-agent continuation always rejoins Coordinator. Methods cannot directly start Engineering, Data, Knowledge or an
evaluation worker, nor turn a source/reference calculation into another autonomous subagent. That leaves one visible
dialogue and one accountable decision about which required evidence is still missing.

## Architecture record review

On 15 November 2026 the implementation lead accepted the architecture for bounded workbench implementation.
The decision covered mission and authority, entry and readiness, context and trust, model and tool behaviour,
evidence and recovery, termination and budgets, independent evaluation and concurrent handoffs. That review
distinguished two entry forms. On 18 November the revised design placed original and source-supported rules in
[one component entry with provenance per field](#operator-defined-workbench-entry). A single brief can therefore
carry both kinds of rule while preserving the evidence required to validate each one.

The decision authorises building to that contract. Registration and schema checks can establish which requests
the implementation admits. To decide whether a model can carry the role, inspect the retained campaign for its
exact programme, profile, cases and scope. [Implemented role policy](../../src/trader_agents/docs/roles_and_authority.md)
and [qualification evidence](../../src/trader_agents/docs/qualification.md) record those separate decisions.
