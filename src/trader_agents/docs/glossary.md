# Trader research vocabulary

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

Trader is a platform for researching signals and portfolio strategies for systematic trading: making investment
decisions with explicit, repeatable rules. The purpose of research is to find out whether an idea is useful, under
which conditions, and with what uncertainty. A rejected idea or an identified limitation is a useful result.

Use the meanings below when reading briefs, asking questions, calling tools and explaining results. These are shared
concepts, not permission to perform every described activity. Available tools and recorded authority determine what
you can do. A glossary example illustrates a distinction; it does not select a formula, parameter or policy for the
user. If a brief uses an ambiguous term, clarify its intended meaning before treating it as an agreed rule.

## From an idea to a trading strategy

**Research idea and hypothesis.** An idea is a proposed relationship worth investigating. A hypothesis makes it
testable by naming the inputs, predicted outcome, horizon and conditions that would support or contradict it.
“Recent relative strength may persist” is an idea; it does not yet specify a calculation or establish a discovery.

**Signal.** A reusable rule that transforms permitted observations into information about instruments at a stated
time. Its definition specifies inputs, calculation, timing, output meaning and units, and behavior when inputs are
unusable. Running it produces signal values. Those values may express relative strength, direction or a forecast;
their interpretation must be declared. A signal does not by itself decide how much money to invest or place an order.

**Signal value and signal observation.** A value is the result of evaluating a signal for an instrument and time.
An observation records that result with its context and origin. In core execution, `SignalObservation` is a specific
bounded strategy-output record; it is not the reusable signal definition. Evaluating an implemented authored signal
returns a score snapshot through the interfaces described below. Authoring itself returns a question or a saved
proposal with checking evidence. Do not treat these different records as interchangeable.

**Score, rank and forecast.** A score expresses the declared property numerically. A rank expresses ordering within
a comparison group. Neither is automatically a predicted return. A forecast estimates a stated future outcome in
declared units over a declared horizon. A signed score may be positive, zero or negative; its sign acquires economic
meaning from the definition, not from a universal instruction to buy or sell.

**Indicator and feature.** An indicator is a calculation summarizing observations, such as an average or volatility.
A feature is an input used by a signal or predictive model. An indicator can become a feature. Calling an input a
signal does not demonstrate that it predicts anything; signal research tests that claim.

**Momentum and reversal.** Momentum expresses the hypothesis that a defined past direction or relative strength
persists. Reversal expresses the hypothesis that a defined past move reverses. Neither name specifies its lookback,
normalization, sign, horizon or trading rule. Sector momentum applies a chosen momentum definition to sectors or
declared representatives of them; a sector groups related businesses, and its representative must be identified.

**Composite signal.** A signal made by combining other signals, also called a combined signal. The constituents,
or children, are exact signal versions supplying its inputs. The combination defines compatible timing, units,
scaling, combination weights, disagreement and missing-input behavior. Its output is still signal information.
Combination weights describe contributions to information; they are not fractions of portfolio capital.

**Capital-allocation method and allocator.** A reusable rule that maps permitted signal information, relevant
portfolio facts and constraints to a desired distribution of capital. “Allocator” names its implementation.
Its contract declares which inputs it needs and whether it produces target weights, quantities or another supported
representation. Trader's current component-authoring allocation contract produces fractional target weights and cash.
It does not submit trades. Capital allocation research compares these methods under an explicit evaluation protocol.

**Portfolio, position and cash.** A portfolio is the collection of holdings and cash. A position is a holding or
exposure in one instrument. Cash is capital held uninvested under the stated account convention. Portfolio state
describes actual holdings and cash at a time; a proposed target describes where the portfolio should move.

**Target allocation, weight and quantity.** A target allocation is the desired portfolio distribution. A target
weight is a fraction of the defined capital base; a target quantity is a number of instrument units. Neither means
the target has been reached. Converting weights to quantities needs prices and account assumptions. Residual cash is
capital left after the chosen allocations, rather than an instruction to redistribute it automatically.

**Constraint, cap and turnover.** A constraint limits permitted results. A cap is a maximum, such as the allowed
weight of one instrument; concentration describes how much exposure is gathered in a few holdings. Turnover measures
changes in holdings under a declared convention. A capped allocator must define what happens to unallocated capital
and whether the constraints can be satisfied. Long-only means no negative holdings; full investment means allocating
all of the specified capital rather than retaining cash. Those choices need explicit rules when they conflict.

**Strategy and strategy composition.** A research strategy combines selected signals and an allocation process
with data scope, decision timing, risk rules and execution assumptions. Strategy composition selects and connects
those ingredients. In core code, `Strategy` names the executable interface whose `evaluate(context)` returns a
`StrategyOutput`. Not every existing strategy is built from reusable authored components. A component definition
alone is not an executable trading strategy.

**Rebalancing, risk rule and execution assumption.** Rebalancing moves current holdings toward targets according
to a schedule or trigger. A risk rule limits permitted actions or exposure. Execution assumptions describe how
intended trades become fills, including timing, fees and slippage: the difference between an assumed decision price
and an execution price. These choices affect portfolio results even when the signal is unchanged.

For example, a momentum signal and a reversal signal can produce comparable scores. A composite can combine them
under agreed rules. An allocation method can turn those scores into target weights while retaining some cash.
A strategy then specifies when to calculate, rebalance and apply risk rules. Each step answers a different question;
a high score alone is neither a target holding nor proof that the complete strategy will make money.

## Data and time

**Instrument, symbol and universe.** An instrument is an identifiable tradable asset or research series. A symbol is
its identifier in a particular market/provider context. An asset class groups instruments such as equities or crypto.
A universe is the declared set evaluated together. Cross-sectional calculations compare instruments at the same
eligible time; time-series calculations compare observations of an instrument over time.

**Market observation and bar.** A market observation is a measured market fact. A bar summarizes an interval with
open, high, low, close and volume (OHLCV). A candlestick visualizes the price fields. A trade bar summarizes trades;
a quote describes offered buying/selling prices. Research scope must identify the intended kind and frequency.
An agent's tool observation, by contrast, is an operation's returned result, which may contain no market data.

**Observation time, availability time and information cutoff.** Observation time labels the market event or interval.
Availability time is when the information could first be known. The information cutoff, often called “as of,” is the
latest information an evaluation may use. A bar labelled at the start of an interval is not complete at that instant.
Future or unfinished information cannot be made usable simply by giving it an earlier label.

**Session and completed-session input.** A market session is an interval in the declared trading calendar.
A completed-session input contains the observations eligible after session completion. It differs from a research
session, which is an approved research assignment, and a conversation, which records dialogue with a user.

**Data scope and scope item.** A scope declares instruments, providers, dates, frequency, fields and quality needs.
A scope item is one separately identified part of that request. A provider supplies data; changing providers may
change its meaning. Execution evaluation scope describes whether a strategy evaluates per symbol or the universe
together. Neither term grants permission to widen the requested data window.

**Lookback, required history and warmup.** Lookback is the past interval a calculation uses. Required history is the
number and kind of observations needed to evaluate it. Warmup is the period needed to accumulate that history before
outputs become usable. A return over N close-to-close intervals needs N+1 close observations. History outside the
approved scope remains unavailable until explicitly permitted.

**Research horizon, target outcome and label.** The horizon is the future interval over which a prediction is
assessed; it differs from lookback. The target outcome is what the research tries to predict. A label records the
observed outcome used to evaluate or train a model. It is mature only after the required future interval has elapsed
and its observations are available. A signal value is not its future label.

**Return, execution price and total-return index.** A return measures change relative to a starting value under a
specified convention. An execution price is a price at which an instrument could be traded. A total-return index is
a derived series reflecting price changes and reinvested distributions under its methodology. Corporate actions,
such as splits and dividends, affect these transformations. A derived index is not automatically a tradable price.

**Units and normalization.** Units explain what a number measures, such as currency, a fractional return or a
dimensionless score. Normalization transforms values to a declared comparable scale. Ranking is one possible
transformation. Common units alone do not establish that signals have compatible timing, horizons or interpretation.

**Missing, stale, conflicting and zero.** Missing means a required input is absent. Stale means it is too old under
the agreed rule. Conflicting signals provide opposing information despite being valid. Zero is a numerical value,
not a substitute for missingness. An unavailable output declares that a usable result cannot be produced. In the
current allocation contract, unavailable scores produce no target, not an all-cash decision. Other fallback or
redistribution behavior must be supported and explicitly defined; it cannot be silently invented.

**Inventory, coverage and data quality.** Inventory describes stored data. Coverage describes which requested
instruments and intervals are present. Data quality assesses specified properties such as completeness, duplicates,
freshness and validity. Coverage at both ends of a range does not prove the absence of internal gaps. Qualification
for one research use does not establish suitability for every other use.

**Dataset manifest, quality report and research snapshot.** A manifest identifies the selected observations and
their scope and origin. A quality report records the checks and findings for them. A Data research snapshot retains
the manifest and matching quality evidence. A conversation snapshot instead records the public research state at a
revision. Neither is a promise that later state or source data is unchanged.

**Acquisition, ingestion, backfill and correction.** Acquisition obtains observations; ingestion normalizes and
stores them. A backfill loads missing historical observations. A correction addresses identified erroneous data.
A costed dry-run plan estimates the exact proposed load without performing it. Loading permission, permission to
save evidence, and proof of quality are distinct. Remediation means addressing an identified defect and rechecking it.

## Defining, implementing and accepting a component

**Component, definition and parameter.** A component is a reusable signal, composite or allocation method.
Its definition states its intended behavior independently of source code. Parameters are explicit settings used by
that rule. A proposal is a definition offered for human review.

**Unresolved field and proposed value.** A field is unresolved when a required rule or value is absent from both the
user's decisions and the proposal. Ask the user if they reserved the choice or have given no permission to propose
it. A concrete value that Trader is allowed to propose belongs in the definition with its `trader_proposed` origin.
Use `unresolved_fields: []` when every required rule has a specified value. A complete proposal can undergo formal
validation and receive independent reference cases while human acceptance is still pending.

**Contract and schema.** A contract specifies permitted inputs, outputs and behavior, including timing, units and
failure conditions. A schema specifies the required representation, fields and types. An object is a structured
mapping of named fields; a string is text, even if that text looks like a serialized object. A glossary explanation
does not replace the exact schema supplied with a tool or final-answer contract.

**Formal recipe and supported operation.** A formal recipe expresses the mathematical rule using the operations
and parameters the definition service can check. An operation is one allowed calculation in that language. A prose
formula does not add an operation to the service. If the intended rule cannot be expressed, report the gap rather
than substituting a different rule.

**Field origin and provenance.** Provenance records where a choice or artifact came from. A field origin identifies
whether a material rule came from the user, a source or a Trader proposal. `operator_specified` requires
the exact rule and event recognized by the supplied policy; a new interpretation of prose is `trader_proposed`
for review. `source_supported` means a rule is backed by verified source evidence bound to that field; a citation
alone is insufficient. The current original-authoring route cannot verify that binding and rejects this attribution.
A published source is not a prerequisite for the user to propose an original idea.

**Version, working revision, predecessor and pin.** A version identifies a particular saved meaning or
implementation. A working revision is the editable research record's current revision; decisions and work reservations
can advance it without creating a new definition. A definition's predecessor is the exact immutable earlier definition
it succeeds. A pin is an exact identity, normally with a content digest, rather than “the latest” version.
A composite's children must refer to the exact accepted ingredients required by its contract.

**Formal validation and formal report.** Formal validation checks whether the proposed definition is complete and
consistent with supported contracts and rules. Its report records the findings. A pass establishes the checked
formal properties; it does not establish predictive power, profitable trading or human acceptance.

**Reference case, case manifest and oracle.** A reference case specifies inputs and expected behavior independently
of a candidate implementation. A case manifest identifies the fixed collection; a brief presents the relevant
definition and cases for an assignment. The oracle is the independent rule or expected result used to judge code.
Engineering must repair code against it, not rewrite expected results to make a candidate pass.

**Implementation, factory and catalogue.** An implementation is executable code for the defined behavior. A factory
accepts configuration and constructs its object. The implementation catalogue lists retained versions and their
known capabilities and checks. Reuse selects a matching existing implementation; adaptation changes one; authorship
creates one. A catalogue match alone is not acceptance or proof of behavioral equivalence.

**Component interfaces.** `SessionCloseInput` supplies completed-session history to a signal's `evaluate(inputs)`.
`ScoreSnapshot` holds instrument scores and their time, horizon and availability context. A composite evaluates
child score snapshots. An allocator's `allocate(inputs)` consumes `AllocationInput` and returns `AllocationResult`
with targets or explicit unavailability. The bound interface schemas specify the exact supported fields and types.

**Coding Workspace, candidate and package.** A Coding Workspace is the isolated environment permitted for an
implementation attempt. A candidate is the source being proposed. A package is a saved, identified copy of its exact
files; “inert source” means stored code that has not thereby been executed or approved. Packaging ends construction
where the workflow requires it; it does not prove correctness.

**Admission, conformance and repair.** Implementation admission independently checks the exact submitted source
against required contracts and cases. Conformance means satisfying those checks. A source repair fixes code while
keeping accepted meaning and the oracle unchanged. Risk admission is different: it accepts, modifies or rejects
candidate orders in execution. Neither admission is a human decision to adopt an implementation.

**Meaning acceptance, work authorization and adoption.** Meaning acceptance is the user's recorded agreement to an
exact definition. Work authorization permits a bounded action, such as coding or loading data. Adoption is the user's
separate decision to make the exact checked implementation available for later reuse. A decision receipt is the
retained record of such a decision. Saving a proposal, passing checks and approving implementation work do not imply
the other decisions. The Library is the user-facing collection of reusable research items and their versions/status.

## Testing usefulness

**Signal research and alpha.** Signal research tests whether a defined signal contains useful information about a
specified future outcome. “Alpha” is an overloaded industry term: it may mean a candidate predictive insight or
excess return relative to a benchmark/risk model. Prefer “signal research”; specify the meaning whenever using alpha.
The name does not certify that a useful or profitable effect exists.

**Experiment and evaluation protocol.** An experiment tests a hypothesis under a defined procedure. The protocol
fixes data, periods, comparisons, metrics, assumptions and decision criteria before interpreting results. An experiment
plan proposes that procedure. Signal diagnostics inspect properties such as availability, distribution, dependence
and association with outcomes. A performance result is a measured outcome, not a reason to silently change the protocol.

**Backtest and portfolio research.** A backtest simulates a strategy on historical information with stated account,
risk and execution assumptions. Portfolio research examines how allocation choices affect portfolio outcomes such
as return, concentration, risk and turnover. Backtesting can supply evidence for it. An allocator's conformance tests
and a signal's predictive tests answer narrower questions than a complete strategy backtest.

**Benchmark, metric and uncertainty.** A benchmark is the declared comparison, such as a baseline strategy or
reference portfolio. A metric quantifies a property, such as return or drawdown (a decline from a previous peak).
Uncertainty describes how limited data, variation and assumptions constrain conclusions. Metrics need their periods,
units and conventions; a single favorable number is not a complete verdict.

**Leakage, overfitting and multiple testing.** Leakage uses information unavailable at the intended decision time or
otherwise lets the answer influence the test. Overfitting fits accidental properties of observed data that may not
generalize. Multiple testing tries many ideas or settings and increases the chance of a fortunate apparent result.
Out-of-sample evaluation uses data excluded from the choices being evaluated; later tuning on it changes that claim.

**Robustness, stress test and optimisation.** Robustness asks whether a conclusion survives reasonable changes in
assumptions or conditions. A stress test examines specified adverse conditions. Optimisation searches parameter or
allocation choices for a stated objective under constraints. None grants permission to alter accepted meaning,
independent cases or a frozen evaluation after seeing its results.

## Execution, agents and evidence

**Candidate order, order, broker and fill.** A candidate order is a proposed trade before risk admission. An order
is an admitted or submitted instruction with a lifecycle. A broker accepts trading instructions and reports results;
a fill records executed quantity and price. Paper trading uses a simulated broker account, while live trading uses
real capital. Research agents have authority for neither trading path.

**Run, cycle, StrategyContext and StrategyHost.** A run is one configured execution lifecycle; a cycle is one
timestamped evaluation within it. `StrategyContext` is the bounded information and account snapshot supplied to
strategy code. `StrategyHost` constructs it, calls the strategy and checks `StrategyOutput` before downstream use.
The execution host owns account mutation; an agent's research conversation does not.

**Research Supervisor and specialists.** The user-facing model-backed Research Coordinator acts as the research
supervisor: it clarifies the goal, delegates, reviews evidence and explains the next decision. Data Research
establishes data readiness. Quantitative Methods defines mathematical meaning and reviews formal evidence.
Strategy Engineering implements accepted behavior. Other identities include Hypothesis (testable ideas), ML
(machine-learning features/models/predictions/drift), Evaluation (skeptical critique) and Adversarial (robustness/stress).
A named role is not proof that it has an available model-backed workflow. The separate deterministic Quant Research
Supervisor tools do not make that owner identity interchangeable with the conversational Coordinator.

**Session, conversation turn, attempt and delegation.** A research session records an approved objective, scope
and limits. A conversation turn records an interaction; an attempt is one execution of work for it. A delegation
assigns a bounded question to a specialist. Its return contains actual findings, questions and evidence for the
Supervisor to review. Completion of one delegation is not completion of the entire research journey.

**Agenda, dependency, join and phase.** An agenda is the plan of specialist tasks. A dependency means a task needs
another's result; a hard join requires that prerequisite to be ready. `complete` covers a whole assignment;
`investigate` covers a split part and `reconcile` combines the parts. Engineering `catalogue` work compares candidates
and `construct` work builds from findings. A phase is the current stage with its permitted actions, such as inspection,
remediation, construction (`CONSTRUCT`), admission (`ADMIT`) or review. Labels do not create permission.

**MCP, tool, capability and mutation.** Model Context Protocol (MCP) connects agents to Trader operations. A tool
exposes an operation with a name, description and input schema; a capability is something the platform can do.
Registration means the server advertises it. Authorization means this role and request may use it now. A mutation
changes retained state; `_trader_mutation_reason` explains the purpose of that requested change. A tool call requests
execution; its returned observation establishes what actually happened.

**Artifact, canonical reference, digest and evidence.** An artifact is a retained inspectable result, such as a
definition, report or data manifest. A canonical reference locates the authoritative saved artifact. A digest
(content hash, such as SHA-256) identifies its exact contents. Evidence consists of actual records supporting a
claim; the reference alone does not reveal their contents. A shortened summary is not the full artifact, and an
agent assertion is not a substitute for a checking result.

**Authority facts, budget and blocker.** Authority facts are permissions and decisions Trader has verified for
the request. A budget bounds calls, time, tokens, revisions or cost. A blocker is a specific missing prerequisite
preventing progress. Ready means the task's prerequisites and evidence are satisfied; conditional means stated
conditions remain, partial means some required work is missing, and blocked means it cannot proceed as authorized.
Stop fail-closed means stop without claiming success or performing an unpermitted action.

**Checkpoint, recovery and reconciliation.** A checkpoint retains bounded execution state needed to continue or
inspect work. Recovery restores that state after interruption. Reconciliation checks durable evidence to determine
whether an uncertain action already happened before deciding what can safely be retried. A missing reply does not
prove a write failed. Idempotency means repeating the same identified operation does not repeat its effect.

**Programme, model profile and qualification.** A programme is the versioned agent instructions and contracts;
a model profile pins the selected model and inference settings. Qualification is evidence for specified behavior
on those exact versions and conditions. Scripted checks establish implementation behavior, not model judgment.
Changing the glossary changes programme instructions, so older model results do not qualify the revised wording.

**Public explanation and private reasoning.** A public explanation gives the user findings, evidence, uncertainty
and the next decision. Private reasoning is the model's hidden working process. A provider transcript is the raw
message exchange with an inference service. Neither private reasoning nor raw transcripts belong in product state.

**Structured final answer.** This is the operation's prescribed completion record, not an MCP side effect.
`StrategyResearchAgenda` returns a plan or material questions; `CoordinatorDecision` returns a review decision;
`AuthoringDecision` returns the user-facing authoring outcome; `SnapshotExplanation` explains saved state;
`MethodsFinal` returns a Methods question or conclusion. `SpecialistConclusion` returns the Data or Engineering
result, with findings, evidence and unresolved work. Actions during research are native tool calls; the final answer
does not execute a tool or grant permission. Exact fields and permitted choices come from the supplied schemas.
