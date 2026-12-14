# Agent Runtime Usage Reference

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

Start with a saved research session. The Python lifecycle gives the application a way to start work, inspect its public state and deliver a human decision to the same session. The first handoff below follows a proposed component from Methods back to its operator.

## Public Python lifecycle

`runtime_from_environment()` builds the exact configured system. `AgenticResearchRuntime` provides asynchronous
`start(session)`, `resume(session, response)`, `inspect(session)`, and `cancel(session, cancellation)` methods. The
runtime also exposes `interrupt(session, interruption)` for an owning-operator pause at a checkpoint boundary. The
session is an immutable `trader_research.governance.ResearchSession`, normally loaded through its canonical MCP
reference rather than constructed ad hoc.

Application callers should import stable public types and lifecycle functions from `trader_agents`. Contributors who
need an internal extension seam should use its canonical responsibility path—for example,
`trader_agents.model_runtime.providers.open_chat_model` or `trader_agents.mcp.client.open_stdio_role_session`. Flat implementation-module
imports are intentionally unsupported; source moves do not leave aliases behind.

For a new strategy session, open the configured runtime and start once with the immutable session. Keep its
identity. When the process exits or a reply is lost, open that same session and inspect the last public state. A
pending operator interrupt calls for an attributed answer. A finished return calls for evidence review. Starting
another session would give you a different history.

## Required services

- a provider matching the admitted profile: Ollama serving the pinned digest for the local default, or the configured hosted endpoint and credentials for a hosted candidate
- local stdio `trader_mcp` configured for the required capability flags
- canonical research Postgres with the required role separation
- separate LangGraph checkpoint Postgres/role
- digest-pinned Docker image for Strategy work when coding is permitted
- optional MLflow tracking sink for redacted lifecycle traces

See the root [environment guide](../../../docs/environment.md) and [research operations](../../../docs/workflows/research_operations.md).

## CLI

<!-- verified: offline-shell tests/cross_package/documentation/test_package_documentation.py::test_declared_shell_examples -->
```bash
trader-agent --log-level INFO --log-format human --help
```

The CLI is lifecycle control, not a free-form chat shell. It emits public JSON-safe results or interrupts and never
prints hidden model reasoning. Final result JSON is written to `stdout`; runtime and child MCP events are written to
`stderr`. Preserve the same session, operator, model-profile, program, tool-catalogue, and checkpoint identities on
recovery.

After a lost response, reopen the exact session in a new runtime process and call `inspect` before deciding whether
to retry. The checkpoint must match the original session content and runtime pins. Retrying `start` against an already
terminal checkpoint returns the persisted result without a second terminal event; a changed operator, scope, budget,
or root branch is rejected before public state is returned.

`--log-level INFO` is the default narrative. `--log-level DEBUG` adds model receipt/schema, policy admission,
scheduling, budgets, and checkpoint saves. Select `--log-format human` for direct reading or `--log-format json` for
one common backend envelope per line. CLI values take precedence over `TRADER_LOG_LEVEL` and
`TRADER_LOG_FORMAT`; the runtime passes the resolved values to each MCP subprocess.

Keep machine results and diagnostic events separate during a real run:

```text
uv run trader-agent --log-level DEBUG --log-format json run \
  --session /absolute/path/to/session.json \
  > result.json 2> agent-events.jsonl
```

Use `pytest -s` for uncaptured live logs or `--capture=tee-sys` when contract-test output should be both displayed and
retained by pytest.

### Competing workers and connection loss

Use `open_postgres_checkpointer()` when composing a PostgreSQL runtime yourself. `runtime_from_environment()`
already uses it. Each mutating call holds process ownership until the invocation finishes or reaches an operator
interrupt. `SessionWriterBusyError` means another process still owns the session: inspect it and wait for that owner
to stop. `SessionWriterLostError` means this invocation cannot continue; inspect from a new runtime before recovery.
Neither error grants permission to repeat an ambiguous provider mutation. A remote cancel/interrupt fails busy while
another process owns the session; it does not force ownership away from that process.

The public error types can be handled explicitly:

<!-- verified: doctest -->
```pycon
>>> from trader_agents import SessionWriterBusyError, SessionWriterLostError
>>> issubclass(SessionWriterBusyError, RuntimeError)
True
>>> issubclass(SessionWriterLostError, RuntimeError)
True
```

### Inspect a component handoff

The host loads the immutable session and the current conversation selection. The Supervisor chooses a specialist in `task.role`. For Methods it identifies the component and any mathematical rule still unresolved. For Engineering it selects the work kind and evidence it needs. Trader binds the selected task to the exact request, current grant and accepted definition required for that work.

When Methods asks a question, answer it on the selected component. Trader attaches the question identity and answer event to the successor request. If that answer turn failed, choose **Propose a change** on the same selection and ask to continue. The earlier answer keeps its event and revision.

A saved proposal gives you a different decision. Open **Review definition**, read the reference cases and decide whether to accept that version's meaning. If the final review failed after the proposal was saved, select that definition, choose **Explain this** and request review again. The reply should cite the selected version. Accepting the meaning leaves implementation authorisation as a separate human action. Later, independent checks and adoption decide the fate of the resulting implementation. See [Review proposed component meaning](#review-proposed-component-meaning).

The check below inspects the declaration presented before any source field has been verified. Observe which task alternative exposes a question. This checks the shape of the model's choice. The current human grant and the host's evidence checks govern actual dispatch.

<!-- verified: doctest -->
```pycon
>>> from trader_agents.contracts.authoring import UnsourcedDelegationChoice
>>> schema = UnsourcedDelegationChoice.model_json_schema()
>>> branches = [schema["$defs"][item["$ref"].split("/")[-1]] for item in schema["properties"]["task"]["oneOf"]]
>>> {branch["properties"]["role"]["const"]: "question" in branch["properties"] for branch in branches}
{'quant_methods_agent': True, 'strategy_engineering': False}
```

Two other returns illustrate what the Supervisor reviews. For Data readiness it verifies the complete bounded manifest and quality content against the digest. Missing or oversized content blocks review. For a component build with one catalogue candidate the first Engineering decision receives a comparison; with several candidates it chooses which to compare. A verified blocker returns to the Supervisor for explanation in the same conversation. A completed session can be reopened from its retained state without another model or tool execution.

## Running the continuing conversation

Compose `ConversationAuthoringWorker` with the authenticated `ConversationService`, canonical component decision
service, existing session-writer-aware checkpointer, native chat model and exact programme/profile/tool registries.
`AuthoringHostPolicy` supplies the admitted profile, independent validator digest, Python guide and hard execution budget.
The required `open_mcp(context, invocation)` callback opens the initialized SDK role binding. The immutable
invocation identifies the parent attempt that owns each specialist connection. The host supplies context and
checks the attempt again before discovery or a tool dispatch.
The concrete Postgres host and explicit provisioning/worker entry point are described in the Console API package.

`await worker.run_turn(conversation_id, turn_id)` consumes one actually admitted human turn. `run_pending` first serves
saved explanations, then processes the active or oldest queued turn, bounded to 32 turns per call. Both return the actual
`PublicConversation`, including genuine attempt state; neither returns a fake queued agent answer. An unresolved
ambiguous attempt returns without model or tool work. Host discovery can keep scanning the existing ledger while users
continue submitting turns.

Use the separate human command API to accept meaning, authorize bounded source work, or adopt a checked candidate.
Writing "accept" or selecting an `AUTHORIZE` conversational intent is not a substitute for the real receipt. New proposals
can open a root working item for review, but successors are not automatically selected. Replies include exact evidence
refs so the Console can open the appropriate review without retargeting the currently selected object.

### Review proposed component meaning

When a signal or sizing rule still needs your decision, the Supervisor can open its reviewed guide to check
how timing, missing observations, or a sizing constraint changes the result. It uses the actual proposal and
verified checks to explain what needs agreement. Your acceptance remains tied to the exact saved definition.
See [reviewed definition guidance](model_runtime.md#reviewed-definition-guidance) for the tool and budget behavior.

### Prepared implementation assignments

After the user accepts an exact definition and authorizes bounded implementation work, Trader retrieves the matching
brief and current work record before asking Engineering to act. These are real MCP reads with the same remaining
budget and recovery rules. Engineering starts from that verified evidence, searches for reuse, and authors or adapts
code when needed. It returns actual independent checks for review. An uncreated workspace is a next step; a missing
mathematical decision, unavailable capability or observed failure may require the user's attention. Passing checks
still requires the separate human adoption decision. If preparation is interrupted, reopen the same work rather than
creating a replacement grant. The qualification guide explains how to inspect captured model inputs in an explicitly
instrumented diagnostic; this feature does not add transcript persistence to normal research conversations.

### When an implementation check cannot run

A returned `coding_check_unavailable` is an infrastructure failure. Engineering stops without another model call,
and the Supervisor cannot spend a fresh delegation on the same failure within the turn. Restore and verify the
isolated runner before authorizing more work. An actual failed numerical or source-admission check is different:
its result can guide a repair within the accepted meaning and remaining grant. A successful compile alone does not
make an implementation available for adoption; independent admission is still required.

The bounded retained-source qualification described in [qualification](qualification.md) demonstrates one repair
through actual MCP tools. It is an operator diagnostic, not a new public resume command or proof of Console recovery.

For an already sealed candidate whose check exceeded the transport deadline before dispatch, the Console worker accepts a `check_retained` turn. Use the same conversation and selected definition. Trader verifies the closed Engineering handoff and current grant, and checks the retained bytes without asking a model to generate source. An unresolved dispatch holds the conversation for receipt reconciliation.

The same intent can recover a numerical correction when the next model call fails after a single recorded write. The earlier failed check and successor must share the grant and independent cases. A fresh checker verifies and compiles the exact file. It neither calls the model nor adopts the result.

### Data observation window

When supplying a Data scope, include the entire approved observation window in `start` and `end`. A nonzero
`warmup_bars` does not expand that permission. State whether downstream use waits for history inside that window or
requires history before its first decision; approve the needed earlier observations explicitly in the latter case.
The Data specialist reports a blocker when the requested use cannot be served within its approved scope.

When embedding Data, supply a native chat model and an initialized role-scoped `McpSessionBinding`. The model calls
the bound MCP operations, uses `data_change_phase` to enter remediation or review, and finishes with a typed
`SpecialistConclusion`. Snapshot calls omit `requested_by` and `actor` because Trader binds both from the session
and role. Direct MCP clients supply those transport fields themselves.

### Explicit model selection

`TRADER_AGENTS_MODEL_PROFILE_ID` selects an existing registry profile for the CLI/runtime; omitting it retains the
LFM default. The immutable session must name the same profile. Console workers instead receive that exact identity
in their required `AuthoringHostPolicy`. Both composition paths bind all roles with
`first_slice_programs(model_profile_id=...)` and reject a supplied registry that mixes profiles. An unknown identity
fails rather than falling back. Candidate selection enables controlled evaluation, not model qualification.

The same public factory lets a qualification harness inspect the exact configuration before opening services:

<!-- verified: doctest -->
```pycon
>>> from trader_agents import QWEN27_EVALUATION_MODEL_PROFILE_ID, development_model_profiles, first_slice_programs
>>> candidate = development_model_profiles().get(QWEN27_EVALUATION_MODEL_PROFILE_ID)
>>> candidate.ollama_options.to_dict()
{'num_gpu': 22, 'keep_alive_seconds': 60}
>>> programs = first_slice_programs(model_profile_id=candidate.profile_id)
>>> {p["model_profile_id"] for p in programs.public_manifest()["programs"]} == {candidate.profile_id}
True
```

This inspection performs no inference. The selectable Qwen candidate, its exact digest and settings require a new
frozen behavior campaign through the production client. Neither `runtime_manifest` nor successful configuration
validation is an acceptance record. Local and hosted profiles may run the same workbench journey.

### Direct OpenAI configuration

Put the API key in the untracked `.env` file as `TRADER_AGENTS_LLM_API_KEY`; do not put it in a session, host policy,
profile manifest or chat. Set `TRADER_AGENTS_MODEL_PROFILE_ID=openai-gpt61-sol-medium-native-v1` for the runtime CLI.
Launch it with `uv run --env-file .env trader-agent ...` so the existing process-configuration boundary receives the
secret. Python hosts can supply the same environment mapping to `runtime_from_environment`. The conversation worker
selects the profile through its required policy's `model_profile_id`; launch with
`uv run --env-file .env python -m trader_console_api.conversation_worker_entrypoint ...`. Its separate `--env-file`
argument continues to select the MCP configuration file.

Inspect the candidate without making a request (verified by the package documentation doctest):

<!-- verified: doctest -->
```pycon
>>> from trader_agents import OPENAI_MODEL_PROFILE_ID, development_model_profiles
>>> hosted = development_model_profiles().get("openai-gpt61-sol-medium-native-v1")
>>> hosted.profile_id == OPENAI_MODEL_PROFILE_ID
True
>>> (hosted.provider, hosted.model, hosted.reasoning_effort, hosted.temperature)
('openai', 'gpt-6.1-sol', 'medium', None)
>>> 'api_key' in hosted.to_dict()
False
```

The profile supplies the endpoint and bounded generation settings. The secret is required at request construction;
an absent key fails without a provider request. Invalid credentials, unavailable model access or exhausted API quota
remain explicit provider failures. There is no fallback or automatic promotion. Session/delegation budgets must
admit the intended workflow independently; selecting this profile does not enlarge them.

### OpenRouter authoring candidates

Use the same host credential setting, `TRADER_AGENTS_LLM_API_KEY`, with an OpenRouter key. Select
`openrouter-gpt54-mini-medium-native-v1` as `TRADER_AGENTS_MODEL_PROFILE_ID` for the CLI or
`model_profile_id` in the conversation worker policy. Use a fresh session with matching program pins.
For GPT-5.5, select `openrouter-gpt55-medium-native-v1` in the same setting.

<!-- verified: doctest -->
```pycon
>>> from trader_agents import OPENROUTER_GPT54_MINI_MODEL_PROFILE_ID, development_model_profiles
>>> candidate = development_model_profiles().get(OPENROUTER_GPT54_MINI_MODEL_PROFILE_ID)
>>> (candidate.provider, candidate.model, candidate.reasoning_effort, candidate.temperature)
('openrouter', 'openai/gpt-5.4-mini', 'medium', None)
>>> (candidate.openrouter_route.endpoint, candidate.response_strategy)
('openai', 'tool_strategy')
```

## Safe embedding

Tests may inject a scripted native chat model, an MCP SDK test session, in-memory checkpointer, and recording trace sink. Those are
explicit test compositions and never substitute for required production dependencies. Use them to prove contracts and
graph behavior, not provider behavior or controlled qualification.

### Following a tool call across processes

Join `correlation.call_id` (also the tool operation ID), session, branch and optional delegation/attempt across agent,
MCP and research records. Agent semantic names and typed recording/MLflow events are retained. Console uses
`trader_logging.LogConfig` and `resolve_config`; the old package-specific configuration classes and settings have
been removed. Standard severity thresholds are available in both environment and CLI settings.
The console projection carries bounded scalar facts, counts, up to four short evidence/code previews and an omitted-field count; it excludes model summaries,
argument/result payloads and exception prose. Full typed safe projections remain available in recording and trajectory
sinks. Logs do not replace retained research evidence or grant a tool authority.

Verification: `tests/cross_package/workflows/test_mcp_runtime_diagnostics.py` exercises admitted agent policy, a real
stdio subprocess and a real research inventory failure. `tests/trader_agents/observability/test_console_delivery.py`
checks common rendering and preserves the typed fan-out contract. This does not qualify model-driven research.

## Public observability contract

Use the event builder rather than assigning level or authority at a call site. The semantic event name fixes those
values, while the caller supplies the runtime clock, process-local sequence and exact correlation identities. The following is a historical event fixture with the programme and profile labels of its example session.

<!-- verified: doctest -->
```pycon
>>> from datetime import UTC, datetime
>>> from trader_agents import (
...     AgentEventCorrelation,
...     AgentEventName,
...     build_agent_observability_event,
... )
>>> correlation = AgentEventCorrelation(
...     session_id="session-1",
...     branch_id="branch-1",
...     role="research_coordinator",
...     program_id="research-coordinator-v1",
...     model_profile_id="ollama-lfm25-8b-json-v1",
...     tool_catalog_id="first-agentic-slice-v1",
...     process_instance_id="worker-1",
... )
>>> event = build_agent_observability_event(
...     name=AgentEventName.SESSION_STARTED,
...     timestamp=datetime(2026, 9, 3, 12, tzinfo=UTC),
...     sequence=1,
...     correlation=correlation,
...     fields={"operation": "start"},
... )
>>> (event.name.value, event.level.value, event.authority.value)
('agent.session.started', 'info', 'diagnostic')
>>> event.to_dict()["timestamp"]
'2026-09-03T12:00:00Z'
```

For agent and MCP values, build `fields` with the matching `project_*` function rather than `model_dump()`. The
projectors accept `ProjectionDetail.INFO` or `ProjectionDetail.DEBUG`; both apply the same recursive redaction and size
limits. `NoOpObservabilityEventSink` and `RecordingObservabilityEventSink` are available for isolated composition and
tests. `ConsoleObservabilityEventSink` is the production console adapter. A shared `AgentEventEmitter` supplies the
process identity, event clock, and ordered sequence; callers supply semantic correlation and projector output.

For a controlled qualification fixture, compose `RetainedTrajectorySink` as the event sink and call
`retain_checkpoint(state, process_instance_id=...)` with each complete checkpoint read. The sink stores only detached
public projections. Pass `storage_path="/tmp/trajectory.json"` when the fixture must survive process replacement; each
successful append atomically replaces that JSON document, and a new process can construct another sink with the same
path. Query a session or branch with `query(...)`, then call `verify_retained_trajectory(...)` to check identity pins,
concurrent branch ownership, process-restart markers, redaction, and terminal decision lineage. This local retention
boundary is qualification evidence; it does not replace canonical artifact or decision persistence.

For UJ-09 review, compose a graph from those retained identities and exact
artifact revisions. The verifier keeps missing and negative evidence visible:

<!-- verified: doctest -->
```pycon
>>> from trader_agents import EvidenceNode, EvidenceStatus, SessionEvidenceGraph, verify_session_evidence_graph
>>> node = EvidenceNode(
...     artifact_type="backtest_run", artifact_id="run-1", revision=1,
...     status=EvidenceStatus.AVAILABLE,
...     uri="research://postgres/backtest_run/run-1", domain_owner="Experiments",
...     branch_id="branch-root", claim_scope={"run_id": "run-1"},
... )
>>> graph = SessionEvidenceGraph(
...     session_id="session-1", session_digest="a" * 64,
...     branch_ids=("branch-root",), nodes=(node,), run_id="run-1",
... )
>>> verify_session_evidence_graph(graph)["verdict"]
'complete'
```

For an exact review, pass the named `node.key` values and a trusted reader that
performs `load_artifact_record(type, id)` and normalizes the record's public
identity and assessment facts to `ResolvedReviewArtifact`. Pass the expected
scope and strategy version to `resolve_session_review_evidence`. A newer
canonical revision returns `stale`; it never replaces the named graph revision.
Keep complete artifact payloads in the research store. This qualification API
does not record a human decision.

After resolving the named nodes, a human decision may include
`SessionReviewLink(session_id, session_digest, graph_digest, review_node_keys)`
with those exact node keys. The research decision writer and Console adapter
then pin canonical review hashes and session/revision identity. `reject` has no
successor; `refine` and `continue` require a bounded next experiment. Reopen
the immutable decision by artifact ID and compare its graph digest before
using the retained graph as evidence for another action. Agent identities
cannot issue the human command.

## Embedding the Methods specialist

Compose `QuantitativeMethodsAgent` with a native `BaseChatModel`, an initialized role-bound `McpSessionBinding`, the
catalogue and a required async `request_guard(request)`. Call
`run(session=..., request=..., program=..., profile=..., checkpointer=...)` using an explicit component-authoring session
and the Methods programme resolved for that session's role and pinned model profile. Read the [registry manifest](specialists.md) to inspect the current identity. The host must construct the request from actual
public conversation/working state. Check owner, scope, revision, cancellation, writer ownership and the frozen
`interface_contract.validator_sha256` inside the guard. If the request claims previously accepted ingredients, also
verify their actual receipt evidence. Ordinary proposed children do not require invented extra acceptance steps.

Bind the server to Governance role `quant_methods_agent` and exactly the six formal capabilities in the role catalogue.
Use no selected `definition_ref` in the server context when proposals may create a successor; the request policy pins
the predecessor and permitted ingredients, then admits only actually returned successor refs. Selected working and
receipt reads remain bound to the trusted working identity. Never give Methods full conversation/outcome reads to
work around missing context.

For `MethodsFinal.question`, supply only `MethodsQuestionContent`: question ID, semantic field, wording, reason and optional
proposed choices. Trader constructs the public `MethodsQuestion` with request ID, delegation ID and asked-against
revision from the admitted request after validating the typed final answer. Those three duplicated attribution fields are
not accepted in model question payloads. The retained question and subsequent human-answer contract are unchanged.

The model receives a transient `definition_origin_policy` derived from the exact request. It supplies the current
Methods request reference for `trader_proposed` fields and the exact values/events of any `operator_specified` known
rules. Translating free-text answers into a structured rule remains a proposal for review; the original public turn
is retained separately. An empty known-rule map therefore permits no operator-specified field badge. The canonical
definition schema explains supported operation and parameter shapes, and the same runtime guards still reject
invented provenance, unsupported semantics and changes to supplied known rules.

For observations, `summary.definition` is complete canonical content despite the envelope field's name.
`definition_summary` is the reduced recovery record. A successful full read can be inspected and formally validated;
it does not need another recovery read. Repeated equivalent calls still stop at the shared loop limit.

A `methods_needs_human` issue carries a strict attributed question for Coordinator. A
`methods_awaiting_acceptance` issue carries real reviewable proposal refs. Construct a new exact invocation after a
human answer or acceptance. For a source-backed field, ask the Supervisor to delegate the source question to Methods. Methods searches the approved corpus and reads the matching chunk. The Supervisor selects the supported field names in `task.source_fields`. When notes disagree, the Methods assignment carries the alternatives and their passage references for human review. Methods receives the observed field, exact value and binding through `ComponentResearchEntry`.
The proposed definition retains the source origin alongside original rules and evidence notes. Check its formal
report and resolve any material gaps before accepting an exact definition. Hosted-model qualification is separate.

A component request must run inside a schema-2 `ResearchSession` with explicit `purpose="component_authoring"`, both
implementation inputs absent, and no invented Data scope. A `StrategyBuildContract` instead requires
`purpose="strategy_research"`. Callers loading old purpose-free sessions receive a validation error and must create
new explicitly scoped sessions; none of the lifecycle methods infers a purpose or migrates the old checkpoint shape.

The Supervisor's provider choices follow that declared purpose. Strategy agendas use `StrategyResearchAgenda` for
Data/Engineering work or a material human question. Component turns call the Deep Agents `task` tool for
Methods/Engineering and finish with `AuthoringDecision`. Both retain existing canonical task fields, and neither authorizes changing purpose.

If a Supervisor handoff fails before Engineering starts, the saved Console turn explains the field Trader rejected.
For example, `task.required_evidence — expected array, received string` means the Supervisor supplied
text where Trader requires a list of evidence names. Reopening the conversation shows the same explanation.
A field error at this stage leaves the accepted definition available and produces no candidate implementation.
The isolated strategy agenda boundary rejects a component session before a model call. Consumers must use the current
programme/contract identities; old programme pins are not translated. See the
[runtime instruction contract](model_runtime.md#profiles-and-programs) for the single Supervisor's named operations.

## Reusable component Engineering

Call the existing `StrategyEngineeringAgent.run(..., build_contract=request, ...)` with a
`ComponentEngineeringRequest` when the Coordinator delegates signal/composite/allocator source work. Construct it
from the real current working state and separate human work-authorization receipt. `pins` must contain the exact
canonical definition, formal report and independent case-set references. The same session, admitted program/profile,
role-scoped MCP client and checkpoint boundary used for strategy engineering remain required.

The MCP server must receive trusted `AuthoringToolContext` for that conversation, owner, scope, actual role,
delegation attempt, working component and authorization receipt. Those identities do not come from model arguments.
Engineering first reads work and brief, then searches with the canonical component kind and compares exact
`component_pins`. Source submission uses the retained package and `research_submit_python_revision`; it neither
calls old strategy admission nor executes generated code in the agent host.

`ready` with an exact checked candidate means it can go to human review. Only an actual current adoption receipt makes
an existing candidate eligible for direct reuse. For a lost response, resume the same invocation/checkpoint instead
of creating a fresh attempt. `NativeEffectUncertain` with source reconciliation required requests that recovery. A returned reconciliation blocker
means the owning operation has an unresolved effect. Source failures consume the authorized attempt and can only be
repaired within the remaining grant. The graph's final current-work check rejects manual revision drift.

Engineering-v9 keeps every component catalogue search within the kind read from the accepted brief. The exposed
search schema requires that exact singleton `implementation_kinds` value. Broaden other query filters within it;
do not omit the kind or substitute another category after an empty result. A successful search with no text or
capability restrictions establishes that no candidate matches that kind and admission filter, allowing a justified
authoring decision. It does not authorize source work without the separate human grant.

Engineering receives the initial catalogue result alongside the verified brief and work authority. Compare relevant
candidates before choosing reuse, adaptation or authorship. Choosing adaptation or authorship opens the workspace
through a separately metered MCP command using the admitted delegation and build contract. Use `src/trader_standard/docs/usage.md`
for the pure component interfaces, then inspect a relevant maintained implementation when needed. The factory takes
`parameters` and returns an object with `evaluate(inputs)` for signals or composites, or `allocate(inputs)` for
allocators. The approved `trader` distribution includes the `trader_standard` package.

Inspect the repository references you need before writing the entry file. After a nonempty write you can read or
edit the candidate, report a blocker, or call `ready_to_check` with `implementation_path="implementation.py"`, version, factory
and bounded timeout. The compile check targets that entry file. Trader records the workspace, candidate revision and
content hashes of the acknowledged files before running the check.
Trader checks the current candidate, packages it on success, and submits its exact package for independent admission.
The package's `declared_functions` records parsed entry-module names. The independent checker executes the factory
and compares the resulting outputs with the accepted cases. A completed admission returns the checked implementation
and report for Supervisor review without another Engineering model call. The final Console reply cites both. A stopped Methods definition
assignment can instead return a saved draft with a failed formal check. Its reply cites the exact draft
and matching report. For example, if a return signal needs 64 closes and the definition supplies only two,
the conversation shows the validator’s history requirement. If the provider then stops responding, the
Supervisor also explains that interruption. Reopening the turn retrieves the same citations and consumes
no further model call. A write rejected before a definition is saved leaves the original rejection in the
conversation and reports that no new draft was verified.

For a blocked report on a Methods reply, choose **Revise from this report**. Supply the revision
instructions and send the request. The Console pins the result turn and the definition and report
references. The worker rejects a substituted report before continuing the assignment. It checks
the definition and validator before passing the failed check and its reasons to Methods.
If that review fails, its blocked reply keeps Engineering’s verified finding. Open the selected definition to inspect the report and make your adoption decision.
Earlier attempts remain visible in the history, including failures. Once the checked build for that work arrives,
the Supervisor can report its result without accessing a research corpus. A failed check returns the observed outcome
for diagnosis and any permitted repair. The underlying submission uses the following fields.

<!-- verified: doctest -->
```pycon
>>> from trader_agents.contracts.component_engineering import COMPONENT_SUBMISSION_MODEL_FIELDS
>>> COMPONENT_SUBMISSION_MODEL_FIELDS
('version', 'factory_name', 'timeout_seconds')
```

Trader binds the current package, name/kind, meaning pins, revision, predecessor and operation key before retaining
the pending command. A supplied owned field is rejected rather than silently overwritten. Admission context keeps
the latest successful brief within bounded retained history, uses source-free older construction observations and
allows a latest explicit source read to remain transiently complete. Reopening does not restore source excerpts.

At handoff, compare the accepted definition, independent cases and exact checked version with the human decision
still available in the Console. An implementation result can be ready for review while the user's adoption
decision is still pending. The [qualification guide](qualification.md) follows this distinction through a
retained browser and worker reopening.

### Continue a reviewed specialist result

In the same component conversation, submit a revision with the returned definition as `context.selected_ref` and the specialist reply's `turn_id` as `context.result_turn_id`. Include the formal report for that definition. Trader reopens the original assignment and checks the current working record. Review the successor and its fresh report before accepting its meaning.

For an interrupted research session, `OperatorResponse.result_request_id` selects the reviewed specialist delegation. When the interrupt offers specialist results, select one ID from `resume_schema.properties.result_request_id.enum` for an approved answer, even when only one result is offered. Pass it as `--result-request-id` in the CLI. A retry sends the original ID and answer, so it cannot answer a later question. Omit the ID when declining or answering a clarification without a specialist result. A read-only Data follow-up can answer from the original dataset and quality evidence. Its answer and its verdict on dataset fitness remain separately visible.
