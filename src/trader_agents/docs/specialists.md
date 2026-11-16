# Current Specialist Agents

## Data Research Agent

The Data specialist works against a typed composite scope that may contain multiple assets, pairs, timeframes, date
ranges, sources, and dataset roles. The model selects among discovery, inventory, quality, bounded loading, operation
reconciliation, snapshot, and canonical-read tools. Code validates every call against the delegated scope.

It returns readiness per scope item, canonical dataset/quality/loading references, limitations, blockers, and a
recommended next step. It cannot change the research question, choose strategy semantics, accept partial scope as
complete, or call a provider outside configured capability and cost policy.

The Data program makes the observation-window boundary explicit: `warmup_bars` never authorizes an
earlier inventory start. Initial observations may supply warmup before downstream outputs become eligible. If the
declared use requires earlier history, the specialist reports a scope blocker. Inventory, quality and snapshot
calls still use the exact approved window; no deterministic code rewrites a model's proposed dates.

`data-research-v8` also removes snapshot attribution from model choices. The model omits `requested_by` and `actor`;
Trader binds them from the current session and Data role. A proposal that supplies either field is rejected before
MCP. The specialist still needs delegated retention authority and exact-scope evidence.

## Strategy Engineering Agent

The Strategy specialist receives a typed build contract and required input references, but no protected outcome data.
It must search and compare the implementation catalogue before choosing exact reuse, adaptation, or new authoring.
When code work is required, it uses only the isolated Coding Workspace tools, packages the candidate, and sends the
exact source through normal validation and immutable registration.

It can repair an admission failure within its reserved revision budget. It cannot weaken the contract, infer missing
behavioral semantics, use backtest outcomes to tune code, run host commands, admit its own source without validation, or
leave a workspace behind.

## Adding another specialist

A new specialist requires a complete role record: mission, exclusive decisions, entry/context/trust boundary, model
program, tool allowlist, phases/invariants, public state, evidence return, termination, evaluation, concurrency, and
coordinator handoff. It also requires an owning MCP capability set and behavioral tests. Adding a responsibility name to
an enum is not sufficient to create an agent.

## Reusable component authoring

The same Strategy Engineering graph accepts `ComponentEngineeringRequest` for a signal, composite signal or allocation
method. It receives exact definition, formal-report and independent-case references plus the current human work grant;
it does not receive a second editable equation or a strategy/order stand-in. Through MCP it reads the current working
revision and implementation brief, derives the component's name and kind, then searches and compares the catalogue.

An exact checked component with current human adoption can be reused. An exact checked component awaiting adoption can
be returned for human review without producing another source version. Otherwise the model chooses adaptation or new
source, writes inside its delegated Coding Workspace, runs the named candidate checks and retains an inert package.
`research_submit_python_revision` binds that package to the actual canonical meaning and independent cases. It consumes
human-authorized source budget and executes the existing managed checker; the model cannot replace expected answers.

A failing candidate may receive a source-only repair. The old implementation remains evidence, the new package names
that predecessor, and the definition/formal/case pins remain unchanged. The graph reduces its requested repair limit
to the actual remaining human budget, requires cleanup before another workspace, and keeps workspace custody under the
original delegation attempt. Material ambiguity goes back through the Coordinator to Methods. Source success cannot
accept meaning, increase authority, adopt a component, establish profitability or make it ready for live trading.

Before returning `ready`, Engineering rereads current work and requires exact observed implementation and report pins.
A manual successor, revoked grant or unresolved earlier source operation stops that return. This is a reviewable code
handoff: the independent formal report, independent technical check and human adoption remain distinct records.

## Quantitative Methods Agent

`QuantitativeMethodsAgent` handles a bounded original-rule discussion before code or economic outcomes. Coordinator
supplies `MethodsRequest`: exact owner/conversation/request revision, requested signal/composite/allocator kind,
attributed known rules and unresolved fields, immutable ingredient pins, supported interfaces, numerical/validator
identity and budgets. Empty known rules are valid. A trusted host guard rechecks current authority before model work,
after each model result, before dispatch and before accepting tool evidence.

The real structured model selects one action: ask an attributed question, propose a canonical definition, call an
admitted formal tool, or return its evidence. Code never supplies momentum weights or lookbacks from phrase matching.
Methods can read definitions, briefs, current work and human receipts, or retain definitions and independent formal
validation. The actual server and Agent catalogue deny conversation history, implementation/source, data acquisition
and outcome tools. Proposed fields cite their Methods request; operator fields must match the exact known rule/event.
Original-rule requests cannot invent source support. The distinct sourced entry reports
`methods_source_capability_unavailable` because the current host has no passed-dossier resolver.

A question returns `methods_needs_human` with a strict `MethodsQuestion` in the shared public issue. Validated proposals
return their exact definition, formal report and case manifest with `methods_awaiting_acceptance`. Only an actual
current human meaning receipt binding all three pins can support `ready`. That status is a semantic handoff, not a
work authorization, candidate admission, adoption or profitability claim. Required accepted ingredients are checked by
the host guard; ordinary exact draft children may be proposed for human review without individual leaf approvals.
