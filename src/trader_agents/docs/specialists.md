# Current Specialist Agents

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

Data establishes the evidence available for a scope. Engineering produces and checks an implementation under a bounded grant. Methods makes the proposed mathematical meaning precise enough to check. The Coordinator delegates the work and reviews what each specialist returns. To interpret a run, identify the programme it actually used: each turn receives instructions from its versioned programme.

<!-- verified: doctest -->
```pycon
>>> from trader_agents import first_slice_programs
>>> [p["program_id"] for p in first_slice_programs().public_manifest()["programs"]]
['data-research-v15', 'quantitative-methods-v21', 'research-coordinator-v46', 'strategy-engineering-v32']
```

The registry lists the programmes available in this checkout. An older run retains its own identity. [Programme definitions](../model_runtime/programs.py) hold the per-role instructions. The [model-runtime guide](model_runtime.md#reading-and-maintaining-agent-instructions) shows how a selected programme reaches the model.

## Follow the evidence between roles

Take an idea for a signal that compares a price with its recent history. A question about available history
belongs with Data. A question about whether the lookback includes the current bar belongs with Methods. A
question about how an accepted timing rule behaves against the independent cases belongs with Engineering. The
Supervisor selects the specialist and pins the request separately at each handoff. These examples describe
distinct jobs across research and component purposes.

## Data Research Agent

The Data specialist works against a typed composite scope that may contain multiple assets, timeframes, date ranges,
sources and dataset roles. LangChain binds the actual scoped MCP discovery, inventory and quality tools. Data calls
`data_change_phase` to enter remediation or review after exact inventory and quality checks cover each item. Approved
remediation can price and run a bounded load. It then rechecks the same scope before retaining fresh snapshots.

The typed `SpecialistConclusion` cites observed artifacts and reports any missing coverage or quality blocker. A ready
result must cite both complete, matching evidence artifacts for each item. Trader checks the scope and digests, and
binds snapshot requester and actor from the session and Data role. Readiness describes the approved research use.
It does not establish profitability.

The approved observation window includes any history for warmup. `warmup_bars` leaves that window unchanged.
If the declared use needs earlier observations, Data reports the scope gap. Loading after a lost response uses
the original operation ID and remaining grant. The canonical Data journal can return a terminal receipt without
running the provider again. If a prepared operation remains uncertain, Data returns a reconciliation blocker.

## Quantitative Methods Agent

`QuantitativeMethodsAgent` handles a bounded original-rule discussion before implementation or economic evaluation.
The Coordinator supplies a `MethodsRequest` with the exact owner, conversation and request revision, component kind,
attributed known rules, unresolved fields, immutable ingredient pins, interface and validator identities, and budgets.
A live host guard rechecks current authority around model work, dispatch and returned evidence.

The native LangChain agent discovers real MCP tools under its model or recovery allowance. Work and receipt reads
appear only when the request carries a selected working record. Saving a new definition leaves the request's working
selection unchanged. A delegated or observed definition reference makes definition reads and authorized formal
validation available. A brief read also requires a formal report reference. The tool menu updates after each
retained result, and execution still checks the exact references and their relationships. The live MCP and role
policies exclude conversation, implementation, source, data acquisition and outcome tools.
A valid request carries one `ComponentResearchEntry`, whose discriminator is `component_research`. Provenance belongs to each rule. An `operator_specified` or `trader_proposed` input rule carries its attributed public event. A `source_supported` rule carries an exact observed field binding. It cannot substitute an event ID for the binding. The Supervisor selects the supported field and the host attaches the evidence. Methods chooses semantic values in `research_define_component` under those constraints.

For a newly proposed field in a definition write, Methods cites the admitted request as its origin. Trader binds the provenance of verified source fields from the assignment. Readers can therefore trace an original suggestion and a supported value independently when both appear in a single proposal.

This distinction determines what happens to an incomplete idea. A request containing a supported lookback and an unresolved material timing rule can reach Methods. The specialist may ask the operator to settle the timing. A request with an obsolete entry discriminator or a purported sourced rule with no binding fails contract validation before a model turn. Reopening the conversation to answer a mathematical question helps only in the first case.

The model ends with a typed `MethodsFinal` containing one question or conclusion. The runtime attaches the admitted
request, delegation and working revision to a question, and surfaces it as `methods_needs_human`. An explicit human
answer enters the exact successor request with its question identity and answer event. A validated proposal returns
with status `partial` while human meaning acceptance is pending. The conclusion cites the
exact definition, formal-report and independent case-manifest pins for human review. `methods_awaiting_acceptance`
identifies a proposal still awaiting the human meaning decision. For a `ready` semantic handoff, Methods reads the
current working record and its exact acceptance receipt and matches all three pins to the latest verified brief.
Source execution and adoption use their own separate authorizations.

Before an MCP effect, native middleware checkpoints the normalized command and its budget allowance. The semantic
write and formal validation services retain immutable, content-addressed records. After an interrupted response a new
instance can replay the exact saved command under the remaining original allowance. The unresolved attempt remains
charged, and the replay does not count as a new semantic revision. Durable observations contain bounded summaries and
exact pins. The live model can inspect the full admitted semantic definition while the invocation remains active. A
new process can read it again through exact MCP reference. Completed native state reopens with the same public
conclusion and measured usage, with no model request or MCP discovery.

## From accepted meaning to source

Methods defines a deployable signal on completed OHLCV bars. For a crossover, the rule must explain how to seed each average and what a tie means. After human acceptance and coding authorization, the first Engineering model request includes the approved calculation, its window, the installed Python definitions of `Bar`, `Signal`, `SignalEvaluation`, and the source of the production caller. Engineering can write original arithmetic. The independent checker runs the submitted factory through that caller and compares its scores with the reviewed examples.

Methods can mix literal OHLCV rows and `{"repeat":3,"row":["10","11","9","10","100"]}` in
one example, oldest first. The authoring host expands explicit repeats to exact rows before the
scoped definition write. The saved proposal is the place to inspect the expansion and ask for a
correction. Repeating a row supplies observed fixture values only. Methods still chooses the expected
score and the horizon. When revising a selected definition, an omitted book selection keeps exactly
its background bookmarks. Opening a document rechecks the exact edition and current permission.

Once the meaning is accepted, the formal report and independent cases become fixed inputs for the implementation.
A candidate that misses a case is evidence about this source revision. If a case exposes a genuinely unresolved
timing rule, Engineering returns the ambiguity to the Coordinator. Changing the equation alongside the code would
destroy the basis for judging the repair.

## Strategy Engineering Agent

The Strategy specialist runs through LangChain’s native agent with a typed build contract and required input references.
It receives the scoped real MCP tools for its current phase and local `choose_build` and `change_phase` tools.
Its final `SpecialistConclusion` must cite actual observed evidence. Protected outcome data stays outside model context.
It must search and compare the implementation catalogue before choosing exact reuse, adaptation, or new authoring.
When code work is required, it uses only the isolated Coding Workspace tools, packages the candidate, and sends the
exact source through normal validation and immutable registration.

It can repair an admission failure within its reserved revision budget. It cannot weaken the contract, infer missing
behavioral semantics, use backtest outcomes to tune code, run host commands, admit its own source without validation, or
leave a workspace behind.

## Reusable component authoring

When a researcher supplies Python with a numerical successor, the authorized workspace starts with
that exact candidate. Engineering can inspect it, submit it for the controlled checks or repair it.
The check of a writable draft in the Console carries no authority into this process.

The same Strategy Engineering graph accepts `ComponentEngineeringRequest` for a signal, composite signal or allocation
method. It receives exact definition, formal-report and independent-case references plus the current human work grant;
it does not receive a second editable equation or a strategy/order stand-in. Through MCP it reads the current working
revision and implementation brief, derives the component's name and kind, then searches and compares the catalogue.

An exact checked component with current human adoption can be reused. An exact checked component awaiting adoption can
be returned for human review without producing another source version. Otherwise the model chooses adaptation or new
source and writes inside its delegated Coding Workspace. Once the entry file has content, the specialist can read
it back, edit it, report a blocker or select `ready_to_check`. Trader runs the candidate check
and packages the selected entry on success.
`research_submit_python_revision` binds that package to the actual canonical meaning and independent cases. It consumes
human-authorized source budget and executes the existing managed checker; the model cannot replace expected answers.

A failing candidate may receive a source-only repair. The old implementation remains evidence, the new package names
that predecessor, and the definition/formal/case pins remain unchanged. The graph reduces its requested repair limit
to the actual remaining human budget, requires cleanup before another workspace, and keeps workspace custody under the
original delegation attempt. A positive candidate revision identifies a fresh workspace and requires that actor’s
retained failed attempt under the same authorization. Material ambiguity goes back through the Coordinator to Methods. Source success cannot
accept meaning, increase authority, adopt a component, establish profitability or make it ready for live trading.

Before returning `ready`, Engineering rereads current work under a separately checkpointed close allowance and
requires exact observed implementation and report pins. The same close stage releases the disposable workspace.
A manual successor, revoked grant or unresolved earlier source operation stops that return. This is a reviewable code
handoff: the independent formal report, independent technical check and human adoption remain distinct records.

Engineering names the implementation path, version, factory and bounded timeout in its handoff. Trader supplies
the exact package and authority identities. Packaging returns `declared_functions`, parsed from the inert entry
module; these are source declarations, not validation or approved factory signatures. Engineering still selects its
factory and the independent checker decides whether it satisfies the accepted interface and complete cases.

The model's twelve-observation window keeps the latest successful canonical brief while it is present in the bounded
checkpoint history. During investigation and construction, authorized repository excerpts stay in the invocation's
memory when the model reads another file or performs an unrelated operation such as creating a workspace. Repeated
reads of one path make only its latest excerpt visible. The existing context-byte ceiling and observation window
bound this memory. Candidate file and check details stay visible for the immediate next decision.

During component admission, older construction observations use their source-free projections. A fresh authorized
read or diagnostic can still inform the immediate next decision. Fresh-process recovery has only safe projections
and can reread source when necessary under the remaining allowance. Checkpoints retain repository path and digest.

## Adding another specialist

A new specialist requires a complete role record: mission, exclusive decisions, entry/context/trust boundary, model
program, tool allowlist, phases/invariants, public state, evidence return, termination, evaluation, concurrency, and
coordinator handoff. It also requires an owning MCP capability set and behavioral tests. Adding a responsibility name to
an enum is not sufficient to create an agent.
