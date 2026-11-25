# Agent Runtime Tutorial

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

A researcher asks whether the stored bars are good enough for a strategy study. Before anyone starts a model, what can the host establish about the investigation? This lesson begins with the installed Python package. You will inspect the roles, the exact model profile and a proposed inventory call. Then you will use the same distinctions to read the public outcome of a real session.

Install the `agents` extra from the checkout (`uv sync --extra agents`), or use the full development environment. The first four examples use local contracts. The [research glossary](glossary.md) explains the distinction between a signal, its observed scores and a portfolio target.

## 1. Inspect admitted roles

<!-- verified: doctest -->
```pycon
>>> from trader_agents import AgentRole
>>> [role.value for role in AgentRole]
['research_coordinator', 'data_research', 'strategy_engineering', 'quant_methods_agent']
```

The list tells you what this installation can compose. The research Coordinator is the Supervisor the operator addresses. A strategy-research session can delegate to Data to inspect the bars or to Engineering to prepare an implementation; a component-authoring session can instead send an unresolved mathematical rule to Methods. The session purpose narrows that choice again. Each specialist receives its own bounded assignment and history. A Methods turn precedes code or outcome evidence.

## 2. Inspect the pinned model profile

<!-- verified: doctest -->
```pycon
>>> from trader_agents import development_model_profiles
>>> profiles = development_model_profiles()
>>> manifest = profiles.public_manifest()
>>> manifest["profiles"][0]["provider"]
'ollama'
>>> manifest["profiles"][0]["model"]
'lfm2.5:8b'
>>> manifest["profiles"][0]["thinking"]
False
```

The profile includes an exact model digest, context and output ceilings, temperature, deadline, and provider endpoint.
Session creation pins the profile identity; the provider adapter verifies the served Ollama model digest before
generation. Programme/profile consistency is checked before graph execution.

An explicitly selected evaluation candidate must bind the Supervisor and every specialist together. Inspecting it
does not start inference or promote it over the default:

<!-- verified: doctest -->
```pycon
>>> from trader_agents import QWEN27_EVALUATION_MODEL_PROFILE_ID, runtime_manifest
>>> selected = runtime_manifest({"TRADER_AGENTS_MODEL_PROFILE_ID": QWEN27_EVALUATION_MODEL_PROFILE_ID})
>>> selected["selected_model_profile_id"] == QWEN27_EVALUATION_MODEL_PROFILE_ID
True
>>> all(p["model_profile_id"] == selected["selected_model_profile_id"] for p in selected["agent_programs"]["programs"])
True
>>> runtime_manifest({})["selected_model_profile_id"]
'ollama-lfm25-8b-native-v1'
```

For a hosted candidate, inspect `OPENAI_MODEL_PROFILE_ID` through the [Direct OpenAI configuration](usage.md#direct-openai-configuration). Its key belongs in host configuration. Its medium-reasoning profile counts reasoning tokens within the output limit. In either deployment, a profile identifies which model would be asked; the role programme and the selected operation determine what question that model receives. The [instructions guide](model_runtime.md#reading-and-maintaining-agent-instructions) shows how shared glossary text and role instructions reach it. Changing either produces a new programme identity whose behaviour needs its own evidence.

## 3. Inspect a strict model output

Suppose Data selects an inventory read for AAPL. The following value is an offline example of the public request shape. Constructing it produces no inventory observation.

<!-- verified: doctest -->
```pycon
>>> from trader_agents.mcp.policy import ToolRequest
>>> request = ToolRequest(
...     call_id="inspect-1",
...     tool_name="data_get_inventory",
...     arguments={"symbols": ["AAPL"], "asset_class": "stocks", "timeframe": "1Hour",
...                "start": "2026-01-02T14:30:00Z", "end": "2026-01-02T20:30:00Z"},
... )
>>> request.tool_name
'data_get_inventory'
>>> request.model_config["extra"]
'forbid'
```

The request carries a tool name and public inputs, and its contract rejects unrecognised top-level fields. To see
what an installed role could actually do, compare two bounded SDK fixtures. You can read the following observations
without starting a server. Each fixture opened an in-process session with its own deliberately chosen registrations.

The Supervisor's planning context calls its role groups `specialist_capabilities`. In a strategy session the
planning fixture finds the following entries for Data:

<!-- verified: source-excerpt ../../../tests/trader_agents/mcp/test_capability_context.py -->
```python
    data = next(group for group in groups if group["role"] == "data_research")
    entries = {tool["name"]: tool for tool in data["tools"]}
    assert entries["data_get_inventory"]["registered"]
    assert entries["data_get_inventory"]["description"] == DATA_TOOL_DESCRIPTIONS["data_get_inventory"]
    assert not entries["data_create_research_snapshot"]["registered"]
```

This Supervisor can plan for an inventory read. Its fixture did not register snapshot creation. The specialist’s
own turn has a narrower question: which native tools can this particular role receive now? A second fixture
registers the Data snapshot tool and an unrelated operation. It inspects the actual menu returned by
`for_context(context)` after checking the Data delegation:

<!-- verified: source-excerpt ../../../tests/trader_agents/mcp/test_native_role_tools.py -->
```python
            assert tools.registered_names == {_SNAPSHOT, "ungranted"}
            native_tool, = tools.for_context(context)
            assert native_tool.name == _SNAPSHOT
            assert set(native_tool.args_schema["properties"]) == {"symbols", MUTATION_REASON_FIELD}
```

Here `_SNAPSHOT` names `data_create_research_snapshot`. Data receives one operation and its model-facing schema;
the unrelated registration is absent. Neither fixture describes the menu on your deployment. Inspect its live
discovery, grant and phase before treating an operation as available. A proposal still needs argument, scope
and budget checks before dispatch. Follow the [SDK boundary](mcp_integration.md#model-choice-to-real-mcp-execution)
to decide whether it reached the service.

## 4. Understand a real session

An operator creates an immutable research session through MCP. It includes the natural-language brief, structured Data
and Strategy contracts where applicable, authority/approval envelope, budgets, and exact program/model/tool identities.
The coordinator may select only Data, only Strategy, both, or interrupt on material ambiguity. No code prescribes a
fixed phase sequence beyond the safety and evidence invariants described in [Architecture](architecture.md).

The immutable purpose limits the available responsibilities: strategy research admits Data/Engineering, while
component authoring admits Methods/Engineering. A deployed specialist is not automatically available in both. The
provider contract for strategy agendas preserves the existing public agenda fields:

<!-- verified: doctest -->
```pycon
>>> from trader_agents import CoordinatorAgenda, StrategyResearchAgenda
>>> clarification = StrategyResearchAgenda(
...     objective_summary="Resolve the operator's intended behavior.",
...     material_ambiguities=["Which rule should apply when the stated conditions conflict?"],
... )
>>> clarification.tasks
[]
>>> retained = CoordinatorAgenda.model_validate(clarification.model_dump(mode="json"))
>>> retained.model_dump(mode="json") == clarification.model_dump(mode="json")
True
```

The model must identify that missing choice itself. Authority validation cannot infer it from the summary or insert
an answer. The existing programme remains the Supervisor for both purposes, with separate trusted operation instructions.

## 5. Start, inspect, resume, or cancel

Check the observation window before starting Data research. For a scope beginning on 1 January with 24 hourly
warmup bars, the specialist inspects from 1 January; the downstream component waits until its history is available.
If the research instead needs an output at the first timestamp, the required earlier observations must be in the
approved scope. Warmup is not permission for the agent to subtract a day from the start date.

When Data elects to save its findings, it proposes the snapshot's research scope. Trader supplies the session and
Data-agent attribution before saving. The Supervisor then rereads the retained records; a successful tool proposal
alone is not evidence that a snapshot exists or belongs to this session.

The CLI is an integration surface requiring the selected model provider, stdio MCP server configuration, checkpoint Postgres, and
canonical research Postgres. MLflow tracing is optional when explicitly configured.

<!-- verified: offline-shell tests/cross_package/documentation/test_package_documentation.py::test_declared_shell_examples -->
```bash
trader-agent --log-level INFO --log-format human --help
```

Use the subcommands documented by `--help` to start an exact session reference, inspect its public state, resume an
operator interrupt, or cancel as the owning operator. A new process may perform those lifecycle operations against the
same checkpoints. Only one process may mutate a session at a time. If another process is active, inspect the public
state and allow that owner to stop before retrying a control operation. A lost writer connection cannot be reused;
open a new runtime and recover the last committed checkpoint. Independent sessions may still run concurrently.

## 6. Read a run as it happens

INFO mode narrates session start/recovery, model completion, accepted specialist actions, MCP execution, delegation
joins, evidence review, committed decisions, and the terminal outcome. Every line includes session, branch, role,
program, model profile, catalogue, and process identities. Delegated work additionally includes delegation and attempt
identities, so concurrent Data and Strategy lines remain attributable.

For a terminal and a log that can be queried afterward, use JSON mode and split the streams:

```text
uv run trader-agent --log-level DEBUG --log-format json run \
  --session /absolute/path/to/session.json \
  > result.json 2> agent-events.jsonl
```

The result is the public lifecycle outcome. The event file is diagnostic evidence, not a canonical research artifact.
It never contains raw prompts, model completions, hidden reasoning, source text, credentials, or full MCP payloads.
Warnings and failures remain visible in either threshold.

## Follow the operation, then inspect the evidence

With common JSON logging selected, locate the agent's `agent.tool.execution_started` record and its `call_id`.
The MCP child reports `trader.mcp.tool.started` with that ID; research reports its own service outcome under the same
operation. Then inspect the MCP result and retained artifact rather than treating a completed transport call as a
scientific conclusion. A missing database produces a research failure and an errored MCP outcome with the same IDs.
The executable seam check is `tests/cross_package/workflows/test_mcp_runtime_diagnostics.py`; it uses no model or
live provider. See [usage](usage.md#following-a-tool-call-across-processes) for configuration and projection limits.

## 7. Interpret the result honestly

In the Data example, start with the exact manifest and quality report the specialist returned. The Supervisor independently reopens the records in the approved scope and verifies their content digests. Coverage, duplicate timestamps or invalid OHLCV values can change a readiness decision even when an inventory read succeeded. A completed session can reopen that reviewed outcome without a new model call or another snapshot.

This is the stopping point for the first session lesson. You have identified its purpose, its possible specialists, the pinned profile, what the proposed operation could do and which evidence would settle the decision. The [qualification guide](qualification.md#evidence-layers) distinguishes the scripted policy, persistence, isolation and recovery checks from actual model judgement. The admitted LFM model missed the material-ambiguity Coordinator gate; a successful local inspection leaves that limitation intact.

## From a saved idea to a continuing discussion

Start with a human proposal in the existing conversation service. No strategy specification or qualified market-data
scope is required for discussing a pure component. The worker creates one bounded component-authoring session. When
the Coordinator delegates a missing semantic choice, Methods returns its actual attributed question. Answer that
question using its retained reference; the next attempt receives the original idea and exact human answer together.

## Original-rule Methods discussion

Start from the missing decision, rather than inventing a complete strategy to reach the specialist. An attributed
question preserves the semantic field and exact revision; its optional choices remain proposals.

<!-- verified: doctest -->
```pycon
>>> from trader_agents import MethodsQuestion, MethodsQuestionAnswer
>>> question = MethodsQuestion(
...     question_id="question-lookback", request_id="methods_request_example",
...     delegation_id="delegation-example", field_path="parameters.lookback_sessions",
...     asked_against_revision=0, question="Which completed-session lookback should momentum use?",
...     reason="The lookback changes the signal meaning.",
...     options=[{"label": "63 sessions", "proposal": "Use 63 completed sessions."}],
... )
>>> question.options[0].origin
'trader_proposed'
>>> answer = MethodsQuestionAnswer(
...     question_id=question.question_id, field_path=question.field_path,
...     asked_against_revision=0, answer_event_id="human-answer", resulting_revision=1,
...     answer="Use 63 completed sessions.",
... )
>>> answer.resulting_revision > question.asked_against_revision
True
```

Coordinator verifies the actual human answer and builds the successor `MethodsRequest`; unrelated chat text cannot
fill that field. A model may instead propose a complete original rule. It chooses definition, independent formal
validation and brief reads through MCP. The resulting exact definition/report/case pins can be shown for review.
They do not permit Engineering until actual human meaning acceptance and a separate work grant exist.

When an idea cites an indexed note, the Supervisor can search the approved corpus and read the
exact passage before delegating the supported field to Methods. In the signal or allocation definition,
open **Field origins and evidence** to inspect the cited source and chunk alongside material gaps.
A manual successor records edited fields as operator choices and preserves source origins on unchanged
fields. Review the exact formal report before accepting the definition and granting implementation work.

The runnable service walkthrough is `tests/trader_agents/specialists/test_quantitative_methods.py`: its scripted model
controls only public choices while actual MCP, component validation, case generation and human-receipt services run.
`test_methods_recovery.py` also loses a response after a real write and reopens the same graph. These checks establish
execution contracts; they do not establish the quality of any local language model.

When Methods instead proposes complete rules, Trader retains the definition, independently validates its mathematics
and cases, and opens a working root. If Methods exhausts its allowance after saving a draft, use
**Review definition** on the stopped reply to see the formal finding. An input-only return offers no draft link. The Coordinator rereads the complete content pins and returns them for review.
Inspect those rules and deliberately accept the meaning before authorizing Engineering. If an existing signal turns up, Trader compares its checked meaning with yours before Engineering chooses a build path. A verified Engineering blocker appears in this conversation and ends that turn. A checked implementation later
returns as evidence for your decision; source conformance is not Library adoption or market profitability.
If the Supervisor stops during final review after Engineering has returned its checked result, open the selected
definition. Compare the implementation report with the accepted cases, then choose whether to adopt the version.

If Methods returns a proposed rule with a question about its input timing, review which observations the rule
may use and what it should do when an input is missing. An open-meaning turn allows the Supervisor to consult
its reviewed definition guide while checking the exact proposal and reference cases. Your answer becomes part
of that discussion. Accept the definition separately once it expresses the rule you intend.

If the proposal is visible but the final Supervisor reply failed, open **Review definition** in that conversation.
Use **Explain this** to review both the attempted work and the saved proposal. Choose **Accept meaning** to
confirm the definition, or edit the definition to revise it.

If Methods cannot submit the rule, the Supervisor explains the rejection. Check the reason in the conversation
before resuming the idea. Resuming creates a new turn and leaves the failed attempt available for inspection.

When you run authorized component work, the Supervisor can delegate it directly to Engineering. A Console message that the model requested an unavailable tool means that call stopped before execution.

During any of this, an explanation names the saved revision it actually describes:

<!-- verified: doctest -->
```pycon
>>> from trader_agents import SnapshotExplanation
>>> explanation = SnapshotExplanation(snapshot_revision=7, text="At that revision, Methods was waiting for your lookback choice.")
>>> explanation.snapshot_revision
7
```

This value is not an artifact or a claim about current execution. The host checks it against the actual saved snapshot
and publishes only its deliberate public text. `tests/trader_agents/application_runtime/test_conversation_authoring.py`
executes the complete question/answer and proposal/formal-review paths through initialized SDK MCP streams; the recovery
module covers interrupted acknowledgements and concurrent explanation workers. Those tests script the model's choices;
real local-model qualification remains an explicit unmet delivery gate.

## Follow a reusable component from accepted meaning to checked code

Start after the researcher has accepted an exact signal/composite/allocator meaning and separately authorized bounded
source work. The Research tutorial shows those canonical records. The Coordinator passes their references and current
working revision to Engineering, not an editable copy of the equation. You can inspect that public entry contract
without granting any work or invoking a model:

<!-- verified: doctest -->
```pycon
>>> from trader_agents import ComponentEngineeringRequest
>>> fields = ComponentEngineeringRequest.model_fields
>>> fields["entry_kind"].default
'component'
>>> all(name in fields for name in ("pins", "expected_revision", "authorization_receipt_id", "max_repairs"))
True
>>> any(name in fields for name in ("parameters", "expected_outputs", "source_code"))
False
```

Follow the resulting conversation as evidence-producing steps. First, work and brief reads confirm current authority
and meaning. Second, catalogue comparison can find an adopted exact implementation to reuse or a checked candidate
already suitable for human review. Third, when source is needed, the model writes and checks a candidate in its own
workspace, packages it, and asks for independent admission against the retained cases. A failed check keeps its source
and report; a repair changes code while preserving meaning and expected answers. A successful check returns exact
implementation/report references and cleans up the workspace, leaving human adoption outstanding.

If the response disappears during admission, reopen the same specialist invocation. It resolves the retained operation
before another model turn, so a completed check is recovered instead of run twice. A reserved or ambiguous operation
requires reconciliation. The scripted graph qualification covers these transitions; actual model judgment and Docker
candidate checks remain separate qualification gates rather than being inferred from a successful deterministic test.

During construction the specialist first reads the repository interfaces it needs. It can inspect or edit the acknowledged candidate, report a blocker or select `ready_to_check` with the path, version, factory and bounded timeout. The host invokes check, package and submission through MCP. Independent admission compares the candidate with the accepted definition; discovering a callable factory and compiling it establish earlier prerequisites only. Engineering can still see the accepted brief after older source excerpts leave context. The scripted worker exercises this path in `tests/trader_agents/specialists/test_managed_component_engineering.py`.

On reopening conversation history, find the report for the checked version. Earlier failed attempts retain their messages. Adoption remains the researcher’s decision.

### Prepared implementation assignments

After the user accepts an exact definition and authorizes bounded implementation work, Trader retrieves the matching
brief and current work record before asking Engineering to act. These are real MCP reads with the same remaining
budget and recovery rules. Engineering starts from that verified evidence, searches for reuse, and authors or adapts
code when needed. It returns actual independent checks for review. An uncreated workspace is a next step; a missing
mathematical decision, unavailable capability or observed failure may require the user's attention. Passing checks
still requires the separate human adoption decision. If preparation is interrupted, reopen the same work rather than
creating a replacement grant. A complete Engineering build uses the existing work grant to open a workspace and submit the selected component. A catalogue inspection can only read existing versions. The qualification guide explains how to inspect captured model inputs in an explicitly
instrumented diagnostic; this feature does not add transcript persistence to normal research conversations.

## 8. Extend only through a complete agent boundary

Adding a specialist requires a model program, strict turn/result schemas, authority and tool policy, isolated state,
evidence-return and coordinator-review behavior, termination rules, recovery, traces, and behavioral tests. Start with
[Specialists](specialists.md), then read [Contracts](contracts.md), [MCP Integration](mcp_integration.md), and
[Checkpointing And Recovery](checkpointing_and_recovery.md). Do not create an agent merely to rename a deterministic
execution function.
