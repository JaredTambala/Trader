# Model Runtime

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

A model response expresses a choice. To establish what that choice can change, follow Engineering through a write to its candidate workspace. The model can suggest two writes in one response. Only one can receive a command identity, and even that command still needs current authority and a funded grant before dispatch.

## Multiple tool proposals in one response

Suppose both proposals call `coding_write_candidate_file`. The first contains the candidate the model intends to compile. The second contains different source. Before selecting either, the middleware checks the size of the batch, compares **every** operation name with this turn's menu, and validates each proposed argument object against its offered schema.

<!-- verified: source-excerpt ../model_runtime/middleware.py -->
```python
            if len(ai.tool_calls) > 8:
                raise ValueError("native tool proposal batch exceeds its bounded allowance")
            offered = {tool.name: tool for tool in request.tools if isinstance(tool, BaseTool)}
            if any(call["name"] not in offered for call in ai.tool_calls):
                raise _unavailable_tool_choice(request.tools)
            for call in ai.tool_calls:
                _validate_tool_arguments(offered[call["name"]], call["args"])
```

| What the model returns | What can reach the next stage |
| --- | --- |
| One to eight valid, offered ordinary calls | The first in returned order is eligible for sealing. Later proposals receive no reservation or execution slot. |
| A valid first write followed by an unoffered operation or invalid arguments | The whole batch yields no command. An out-of-menu selection or eligible structural schema error can receive a separately funded correction. Earlier host reads used to prepare the turn may already have run. |
| Nine ordinary proposals, or a final mixed with extra ordinary proposals | The response fails the whole-response shape check. This failure supplies neither a command nor a structural correction. |
| A first proposal that fails the role's authority or budget check | Work stops at that check. A valid later proposal cannot replace the denied one. |
| A structured final decision | The runtime validates the typed public result against the role state. Combining a final with extra ordinary proposals fails the response-shape check. |

For an eligible first proposal, the host creates a call ID and seals the admitted arguments. The pending checkpoint records the identity and argument digest. The next hook checks the writer and reserves the role's allowance before the tool node runs. This gives a replacement worker one command to account for. The other source never enters the queue, checkpoint or next model prompt. A later decision to write again must be made in light of the observation from the first call.

The Engineering regression makes the distinction observable. The scripted model supplies two different source strings. The client receives one write containing `candidate_source_1`. The test also inspects the saver and later prompts for the omitted string. A companion case changes the second name to a foreign operation and observes only the three prerequisite reads. Public events can report proposed, admitted and omitted counts without exposing either file. See `tests/trader_agents/specialists/test_component_engineering.py`.

At this point the selected write is still only eligible to run. Follow it to [the SDK dispatch boundary](mcp_integration.md#model-choice-to-real-mcp-execution) to decide what a missing reply would mean.

## Profiles and programs

[profiles.py](../model_runtime/profiles.py) defines admitted model and program identities.
[providers.py](../model_runtime/providers.py) opens a native LangChain chat model for the chosen profile.
[programs.py](../model_runtime/programs.py) supplies the role programs, including the instructions for each named
operation. The program registry and selected profile give each session a reproducible model and instruction identity.

The profile covers the provider, model revision, endpoint, temperature, context and output limits, timeout, thinking,
and explicit final-response strategy. The local options also pin GPU layers and model residency if specified.
Zero residency asks the daemon to unload the model. The OpenRouter profile records the upstream provider name and the
single allowed endpoint. All settings enter the profile digest. Native profiles have new identities, while historical
evidence retains the exact profile and program that produced it.

The model factory receives the profile and trusted process configuration. The host selects the profile by ID;
the adapter uses the provider, model and endpoint in that profile. Hosted providers receive the credential from
`TRADER_AGENTS_LLM_API_KEY`. Credential values stay in the owning process, outside profiles and checkpoints.
The async factory closes its owned provider clients when the application scope exits.

To trace a run, read its programme identity and operation instruction together. The profile establishes which
provider configuration the host can use. The programme explains the task presented to that model. Two runs using
the same provider may consequently admit different tools, demand different evidence and end for different
reasons.

## Reading and maintaining agent instructions

System prompts begin with Trader's domain purpose and canonical vocabulary. `TRADER_RESEARCH_CONTEXT` provides the complete
[research glossary](glossary.md), shipped as a runtime resource and loaded once from the installed package by
[programs.py](../model_runtime/programs.py):

<!-- verified: source-excerpt ../model_runtime/programs.py -->
```python
TRADER_RESEARCH_GLOSSARY = files("trader_agents").joinpath("model_runtime/glossary.md").read_text(encoding="utf-8").strip()
```

The glossary defines named research concepts before the role procedure uses them. For example, a signal is a reusable
calculation, its score is an output, a composite combines information, and an allocator produces targets. It explains
data timing, units, missing values, definition versus implementation, formal checks versus predictive evidence, and
the separate human decisions. Examples explain relationships without silently selecting a user's formula or policy.
Engineering and Methods select complete canonical paragraphs for construction and mathematical definition respectively.
The Supervisor selects component-authoring vocabulary through `program.system_instruction_for("component_turn")`;
its wider strategy operations retain the complete glossary. Selection changes neither meaning nor authority.
The actual text, including operation-specific system instructions, enters the programme digest. Required definition,
interface, timing, units and missing-input rules remain in the exact task brief rather than becoming a permanent
example-strategy prompt.
There is no glossary copy per role, retrieval service or fallback file. Missing selected definitions or a missing package
resource fails construction; wheel verification checks it is distributed with the code.

When adding a named concept to instructions, define it here first or use an existing term consistently. Keep exact
tool fields and permitted operations in their supplied schemas rather than copying their changing inventories into
the glossary. Review the complete glossary and role procedure together, including overloaded platform terms.
Changing glossary meaning or wording changes each programme containing that text: bump its version and qualify the affected
behavior again. Existing context and cost ceilings still apply to the larger request; no profile limit is raised
automatically, and clarity is not evidence that a small-context model can execute the whole workflow.

The same opening explains MCP as the execution route. The native model requests an actual bound tool, the framework
adapter sends the MCP call under Trader's authority checks, and the real observation informs the next choice.
Methods saves a proposal by calling `research_define_component`. Its system instruction names the two required
arguments. The `definition` object carries the proposed rules and origins. The `_trader_mutation_reason` string
explains why Methods is saving the proposal. The native runtime validates that shape before MCP dispatch.
The adapter supplies the registered names, descriptions and schemas. The Supervisor also receives a separate planning
view of specialist capabilities, which grants no permission to call another role's tools.

The next model request can carry the last acknowledged scoped read as a LangChain assistant tool call and a
`ToolMessage` with the same host call ID. Middleware checks that the current role observation projects to the
retained result before moving it out of the public JSON. The model receives that observation once. Reads with
source-bearing content, mutations and host-augmented commands are represented by the role's own bounded context.

### Reviewed definition guidance

On a proposal, clarification answer, or revision with meaning still open, the Supervisor receives a one-entry
skill index. Deep Agents reads the metadata from the packaged [definition-review guide](../skills/definition-review/SKILL.md)
using Trader's exact-path read-only backend. The index supplies its purpose and the no-argument
`load_definition_review_skill` tool. The backend exposes only the reviewed Markdown file.

The model can select the tool to review the timing, missing-input behavior, and output rules of a proposed signal,
combination, or sizing method. Trader seals the reviewed version and SHA-256, charges one read, and retains that
identity. The next prepared system message contains the guide. Its actual text and the current tool schemas enter
the same request bound as the rest of the model input, including when the protected final review uses a selected
guide. The guide supplies a procedure. The public turn and verified scoped MCP reads still supply the exact definition,
human decisions, and evidence references. Accepted-meaning, strategy-research, and saved-explanation requests omit
the skill. An open-meaning request can proceed with the index alone when the Supervisor leaves the tool unused.

On package loss or identity drift, Trader stops with the specific missing or changed guide error. A guide revision
requires review of the new bytes, a version and digest update, and fresh affected qualification. The actual OpenRouter
request test uses scripted HTTP replies and exercises the Deep Agents discovery, the read tool, scoped MCP,
checkpoint pinning, and model request accounting in
`tests/trader_agents/model_runtime/test_definition_review_skill.py`.

The [specialist guide's executable manifest](specialists.md) lists the four programme identities for this checkout. Earlier instruction sets included `research-coordinator-v37`, `data-research-v15`, `strategy-engineering-v28` and `quantitative-methods-v15`. The programmes explain each agent's purpose,
the information it receives, its work in order, the decisions it owns, and the evidence needed to finish.
Technical names appear alongside an explanation of how to use them. Clarity and completeness take precedence over
a word or token target. The Coordinator helps the user decide what research to do next; Data establishes usable
observations; Methods makes the requested rules precise; Engineering implements and independently checks those rules.
Trader reads and verifies Engineering's accepted component brief and current work authorization through the existing
accounted MCP path before the first model choice. The model then receives the verified assignment and can begin
catalogue investigation. A future operation not yet performed is not a blocker; non-ready returns require an observed
failure, an explicit unresolved definition decision or a named capability absent from the role. Known policy failures
use reviewed, fixed public guidance; private exception messages are not copied into model or user context.

Read a system instruction together with its selected operation instruction in
[programs.py](../model_runtime/programs.py). The operation supplies the immediate task: for example, a Data turn
chooses between inspecting evidence, moving to remediation or review, and returning a supported conclusion.
Engineering has separate strategy and component operations. Methods has one definition-authoring operation.
These texts are part of the programme manifest, rather than extra instructions embedded in specialist call sites.
Methods uses the glossary distinction between an unresolved rule and a specified proposal awaiting acceptance.
A complete proposal records its concrete values and their origins, leaves `unresolved_fields` empty, and can
receive a formal report and independent reference cases before the user decides whether to accept its meaning.

The Data invocation selects the operation and binds it to the actual tools and public state:

<!-- verified: source-excerpt ../specialists/data_research.py -->
```python
        return ModelTurn(public, visible, self.program.instruction_for("data_turn"))
```

The shared middleware attaches the system and operation instructions to each native model request. Changing either
instruction changes the programme digest. A missing operation fails before model dispatch. Deterministic policy
checks the selected tool and its effective arguments before MCP execution.

Supervisor planning turns receive `specialist_capabilities`. For an authorized component execution, the Supervisor instead receives `engineering_handoff` naming the available `task` tool, the Engineering role and the accepted work it can delegate. The specialist receives its own tools at dispatch. The MCP runtime
discovers the connected server's registrations with `list_tools`, then projects the MCP-owned descriptions through
the existing purpose and role catalogue. Each operation names its specialist, permitted phases, registration status
and session approval requirement. A missing registration is explicit, and discovery failure stops request construction
instead of claiming a static list is operational. This is planning information, not a Supervisor call allowlist:
specialists recheck their own connections and current authority before executing. Snapshot explanations remain tied
to saved state and perform no discovery or work. See [the MCP execution walkthrough](mcp_integration.md#model-choice-to-real-mcp-execution).

The planning operation explains the scheduler's existing vocabulary. One Data task is a hard-join `complete`
task covering the approved scope, even if it only reads data. An `investigate` task is part of a split assignment:
at least two disjoint investigations cover the scope and one hard `reconcile` task depends on all of them.
The runtime validator continues to reject an invalid plan; it does not relabel a model's output. The same instructions
explain complete Engineering tasks and catalogue/construction dependencies. This makes a previously implicit rule
visible without changing the accepted task shapes or granting broader authority.

The earlier programme identities remain historical evidence and are not registered aliases. Old sessions cannot
silently resume under revised instructions. Readability review and deterministic request tests establish that the
intended instructions reach the model; they do not establish model judgment. Qualification results belong to the
specific programme, profile and source recorded with each run.

## Structured invocation

Component authoring uses selected verbatim glossary entries in the Supervisor, Methods and Engineering system
instructions. The native packet combines those instructions with the current task, authority facts, exact required
meaning and selected observations. The request breakdown reports the size contributions by input section alongside
measured provider usage. The offline context checks compare fixed projections for retained meaning and omitted
repository text. Complete-task cost and decision quality require the separate authoring qualification.

### Reserve the request before the model can act

The Supervisor and authoring specialists derive the native graph's recursion guard from their admitted model and
tool limits. Preparation and physical inference each traverse the model hooks. A tool choice adds a tool step and
runtime-owned prerequisites and recovery can reach the tools node without inference.

<!-- verified: source-excerpt ../model_runtime/native_state.py -->
```python
    return 7 * budget.max_model_calls + 2 * budget.max_tool_calls + 10
```

This guard leaves enough graph steps to reach the actual admission checks. Time, tokens, mutations, retries and
tool calls still use their existing measured allowances.

The independent strategy-agenda prerequisite calls
`propose_coordinator_agenda` in [agenda.py](../coordination/agenda.py).
It reserves a native model call, discovers the actual SDK capability descriptions, and gives the Supervisor
the same approved scope, authority facts and agenda instruction as the strategy graph. In this prerequisite the
model can publish only a typed `StrategyResearchAgenda`. The caller's ledger receives the observed usage, and
the same deterministic scope and task-join checks accept or reject the agenda before it reaches that caller.

<!-- verified: source-excerpt ../coordination/agenda.py -->
```python
    agent = create_supervisor_agent(
        model=model, tools=(), final_schema=final_schema, middleware=middleware,
        checkpointer=None, name=operation,
    )
```

The native model middleware sends bounded public context and the selected native tool and response schemas. Each
physical call uses a durable grant, including errors and invalid outputs. Where the programme admits a structural
correction, it uses a new grant and bounded schema feedback. For example, an encoded string where the tool requires
an object produces `definition must be a JSON object with its fields supplied directly (type)`. The expected type
comes from the trusted schema; submitted values and validator exception text are excluded. This explains how to
correct the call without translating it or adding another repair. Role policy failures stop the attempt.

### Match the response to the current purpose

The Coordinator agenda schema exposes the same mutually exclusive alternatives as execution policy: a nonempty
list of material questions with no executable tasks, or a nonempty task list with no material questions. The
native `StrategyResearchAgenda` tool exposes the object properties at the root and preserves the alternatives
as JSON Schema `oneOf`. Its nested tasks expose their object properties and the legal role and work names.
Each generated branch retains the complete field schema,
required summary and unknown-field denial; providers that compile a selected union branch must not lose those common
constraints. Schema-constrained generation cannot legitimately combine both alternatives. The runtime still
validates the agenda before dispatch. This restricts output structure;
the model remains responsible for noticing missing semantics and choosing the correct alternative. A valid shape
alone does not establish that its choice is correct.

The component Supervisor offers one structured `task` tool. Its required `task` object names the
specialist in `role` and carries the expected evidence and expected information gain. The same
`AuthoringDelegationChoice` defines the provider schema and validates the response. Trader builds the SDK's
internal string description only after checking authority and sealing the delegation.
For example, Engineering needs `task.required_evidence` to be a nonempty array of strings.
An array encoded again as text is a string at this boundary. If the task fails validation, Trader records up to
four distinct field findings in the rejection events and the terminal Console reply before dispatching a specialist.
A finding uses a schema-defined path, the expected constraint and, for type errors, the received JSON type.
Unknown keys are reported against their containing object. Free-form argument values stay out of the saved finding.
Methods uses `task.question` for a focused question of up to 800 characters. Trader supplies the complete human request and selected evidence separately. If the question length is the only error, the Supervisor can use its existing funded schema correction to shorten it. Methods receives only the valid delegation. For component Engineering, Trader supplies the
accepted definition, reference cases and work grant. If a Supervisor sends an otherwise valid Engineering task
with an extra text question, the existing schema correction can ask it once to omit the field. The rejected
text stays out of the next request and delegation. A repeated error ends the attempt; mixed validation errors
retain their terminal diagnostics. Each correction consumes its normal model and token allowance.
Methods requires `task.component_kind` and can receive `task.source_fields`, `task.evidence_notes` and
`task.unresolved_fields`. Engineering consumes the host’s accepted meaning. Its branch omits all four fields
and rejects them even when the supplied value is null or empty. Before a verified field read, the Methods declaration omits source rules too. The final `AuthoringDecision` and
`MethodsFinal` tools expose their typed conclusion fields directly.

The v30 Supervisor reviews an Engineering repeat-limit, revision-limit or execution-limit failure before the turn
ends. The v27 Engineering programme identifies the recorded candidate as its next decision after a write.
The Supervisor retains the purpose-specific choices introduced in `research-coordinator-v24` and distinguishes bounded
Data content review from identity-only verification of other artifact types. Strategy agenda calls
request `StrategyResearchAgenda`, whose tasks expose only Data and Engineering. Component turns expose only Methods
and Engineering. The actual graph selects its operation instruction from the same Supervisor programme; generic
system text contains shared trust/evidence rules, not both workflows' clarification procedures. Public responsibilities,
task JSON Schema alternatives and deterministic role/work admission use one code-owned definition. The canonical
retained task shape is unchanged. This is an authority correction, not a semantic repair or model promotion.

Its strategy instruction covers every required authorized local effect, including retaining canonical Data evidence
from existing bars. `data_evidence_retention` exposes the actual catalogue capability and side effect separately from
loading authority. The model still chooses whether its task needs that effect; runtime policy neither rewrites the
flag nor turns retention permission into acquisition permission. The v9 narrow role-choice pass remains historical
evidence. Current programme changes require fresh affected model checks.

Component turns separately expose `definition_work_authorized`. When true, Methods may retain canonical definitions,
formal reports and reference cases before human acceptance. The v13 component instruction tells the model to request
local mutation for these semantic writes, even when human meaning and Engineering work receipts are absent. A question
alone can remain read-only. The runtime continues to enforce the actual chosen delegation; it never inserts a missing
mutation flag or treats a saved proposal as human approval.

When the researcher reopens a saved proposal after final review failed, the Supervisor receives the verified
Methods outcomes in order. Its response has two fields: the outcome and a short explanation. Trader attaches
the retained delegation and evidence references and publishes the decision question. A new model call does
not need to reconstruct identifiers that the conversation already owns.

For an Explore books turn, the Coordinator can compare a bounded set of exact passages in one model request.
Untrusted passage excerpts stay in memory only during the live attempt. Prepared context contains recent public
turns and actual reading locations. The native tool menu omits the specialist task and the dispatcher rejects
a specialist command for this intent. A later explicit proposal supplies authority for definition work.

## Reasoning ownership

Models decide interpretations and next actions inside their role. Code decides whether those outputs are safe and
contract-valid. Deterministic policy does not prescribe which specialist must be selected for every phrase; equally,
model reasoning cannot override authority, evidence, scheduling, or budget invariants.

The middleware checks model output before it becomes a final response, a prepared tool command, or a
checkpoint value. A provider can return inline private markup even when the profile disables thinking.
The middleware discards complete blocks marked by the reserved `think`, `analysis`, or `reasoning`
delimiters from plain replies and Coordinator summaries. It forwards the remaining plain reply through
the role's normal eligibility check and validates a changed summary against both its schema and the current
turn. Ordinary comparison notation such as `x < y` and `[r_t > 0]` passes unchanged.

Malformed blocks or reserved markers inside exact structured fields fail with
`model_private_output_rejected`. Tool arguments, including code and exact citation or identity fields,
must pass unchanged before the host can seal a command. The failure reports a fixed message without
quoting the model, and no tool is dispatched. A private block in discarded assistant narration does not
invalidate a separate admissible tool call. The worker integration test
`test_worker_admits_only_public_model_output` checks the public turn, the lack of unwanted Methods effects,
and the stored PostgreSQL checkpoint bytes. See [native agent checkpoints](checkpointing_and_recovery.md#native-agent-checkpoints).

## Provider choices

| Profile | Provider behavior |
| --- | --- |
| `ollama-lfm25-8b-native-v1` | Default development profile. `ChatOllama` invokes digest-pinned `lfm2.5:8b` with an 8,192-token context, 2,048 generated tokens, temperature zero, and thinking disabled. |
| `ollama-qwen35-27b-gpu22-keep60-native-eval-v1` | Explicit local candidate. `ChatOllama` uses the pinned Qwen 3.5 27B digest, 22 GPU layers, 60-second residency, 8,192-token context, 2,048 generated tokens and a 300-second request cap. |
| `openai-gpt56-terra-none-native-v1` | Direct GPT-5.6 Terra with native function tools on Chat Completions. This route requires reasoning effort `none` for function calls. The profile admits up to 65,536 context tokens and 8,192 output tokens. |
| `openai-gpt61-sol-medium-native-v1` | Direct OpenAI candidate. `ChatOpenAI` uses `gpt-6.1-sol` at medium reasoning effort, a 32,768-token admitted context, 8,192 generated tokens and a 120-second request cap. |
| `openrouter-nemotron3-ultra-free-medium-native-v3` | Explicit comparison candidate: `nvidia/nemotron-3-ultra-550b-a55b:free`, canonical revision `nvidia/nemotron-3-ultra-550b-a55b-20260604`, medium reasoning, 65,536-token admitted context, 8,192 output tokens and 90-second requests. Native ToolStrategy uses automatic tool choice on the NVIDIA endpoint, with no fallback. Forced tool modes corrupted multiline source in controlled probes; automatic mode preserved it. NVIDIA logs free-route prompts for service improvement; use requires suitable non-confidential inputs. Registration is not qualification or promotion. |
| `openai-gpt54-mini-low-native-v1` | Explicit inexpensive comparison candidate. Direct `ChatOpenAI` requests snapshot `gpt-5.4-mini-2026-03-17`, low reasoning, 32,768-token admitted context, 8,192 generated tokens and a 90-second request cap. Registration does not qualify or promote this profile. |
| `openrouter-hy4-flash-native-eval-v2` | Explicit HY4 Flash candidate using native tool calls with automatic tool choice for both research actions and typed finals. It requests `tencent/hy4-flash` from `tencent/fp8` only and admits the published snapshot identity `tencent/hy4-flash-20261116`. It reserves a 32,768-token context, an 8,192-token output ceiling and a 120-second request cap. |
| `openrouter-gpt54-mini-medium-native-v1` | Explicit GPT-5.4 mini authoring candidate using native ToolStrategy. It requests `openai/gpt-5.4-mini` from the standard `openai` route and admits snapshot `openai/gpt-5.4-mini-20260317`. It uses medium reasoning, no temperature override, a 32,768-token context, an 8,192-token output ceiling and a 120-second request cap. |
| `openrouter-gpt55-medium-native-v1` | Explicit GPT-5.5 authoring candidate using native ToolStrategy. It requests `openai/gpt-5.5` from the standard `openai` route and admits snapshot `openai/gpt-5.5-20260423`. It uses medium reasoning, no temperature override, a 32,768-token context, an 8,192-token output ceiling and a 120-second request cap. |

The Nemotron v3 profile selects the existing `tool_strategy_auto` adapter. When LangChain requests `required` or
`any`, the adapter binds `auto`; the response remains a native tool call and passes the same schema, authority and
budget checks. It does not execute ordinary assistant text or decode an alternate source representation. No tool
proposal remains subject to the existing bounded termination policy. Version two is no longer registered, so callers
must explicitly select v3; old evidence retains its original identity and is not requalified by this change.

The small `nemotron-tool-choice-01` controls changed only tool choice for the same source/schema/route: `required`
and a forced named tool corrupted source, whereas `auto` preserved complete multiline code, including blank lines,
quotes and backslashes. An actual LangChain/OpenRouter invocation produced the exact frozen auto request and intact
source. The endpoint omitted one final newline; no indentation or code was lost and no client normalization was used.
These controls isolate forced tool choice as the reproducible trigger, not the provider's inaccessible internal bug.
They prove source delivery only, not complete agent authoring or M1 acceptance.

### Ollama

Ollama uses a model inventory read before each generation and requires the exact tag and digest from the profile.
The model-call middleware supplies the non-streaming setting. An inventory failure prevents generation, and the
outer invocation deadline covers both the inventory read and the generation. GPU and residency settings come from
the closed `OllamaRuntimeOptions` fields.

### Direct OpenAI

Direct OpenAI uses `https://api.openai.com/v1/chat/completions`. The adapter sends `max_completion_tokens`,
`reasoning_effort` and `store=false` and omits temperature for the reasoning profile. Generated tokens include
reasoning tokens. The profile identifies the published hosted model and the observer checks the returned model.
See the [OpenAI Chat Completions contract](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create).

### OpenRouter

OpenRouter uses `https://openrouter.ai/api/v1/chat/completions` and requires the admitted provider name in its
response. The adapter requests the profile's exact route and requires support for each requested parameter.
`_openrouter_model` in [providers.py](../model_runtime/providers.py) disables retries in both layers, including the
SDK policy that otherwise defaults to retrying some server and connection errors.

<!-- verified: source-excerpt ../model_runtime/providers.py -->
```python
        client=OpenRouter(
            api_key=credential,
            server_url=profile.base_url,
            client=sync_client,
            async_client=async_client,
            timeout_ms=timeout_ms,
            retry_config=None,
        ),
```

Two v1 smoke requests returned a typed partial conclusion before executing the required research read. A diagnostic
with the same context and tools selected that read when the provider response schema was absent. The v2 profile
uses LangChain's native `ToolStrategy` so the model receives the research tool and the final contract as tool
declarations. The pinned Tencent endpoint accepts automatic tool choice. LangChain requests a forced tool choice
for `ToolStrategy`, so the v2 profile explicitly selects the OpenRouter binding that adjusts that setting.

<!-- verified: source-excerpt ../model_runtime/providers.py -->
```python
        if isinstance(tool_choice, str) and tool_choice in {"any", "required"}:
            tool_choice = "auto"
        return super().bind_tools(tools, tool_choice=tool_choice, strict=strict, **kwargs)
```

`_AutomaticToolChoiceOpenRouter.bind_tools` delegates schema conversion and invocation to the pinned adapter.
LangChain parses the typed final tool call, and Trader checks the actual evidence required to accept it. A response
without a valid call fails the admitted model step. Retained v1 evidence records its original profile and strategy.
See the [OpenRouter HY4 Flash catalog](https://openrouter.ai/tencent/hy4-flash/) and [qualification](qualification.md).

GPT-5.4 mini uses the same OpenRouter adapter with required native tool choice and `reasoning.effort=medium`.
The adapter restricts routing to OpenAI and disables fallback. Tool calls and final results go through the existing
role and evidence checks. OpenRouter listed $0.75 per million input tokens and $4.50 per million output tokens on
2026-11-17. Qualification records actual reported usage and costs. See [OpenRouter GPT-5.4 mini](https://openrouter.ai/openai/gpt-5.4-mini).

GPT-5.5 uses the same adapter settings. OpenRouter listed $5 per million input tokens and $30 per million output
tokens on 2026-11-17. See [OpenRouter GPT-5.5](https://openrouter.ai/openai/gpt-5.5).

### Request accounting

The native middleware prepares one request under a duration-only grant, then reserves its model call separately.
`request_budget.py` uses serialized UTF-8 bytes plus framing as a conservative input bound for text messages and
adds the profile's enforced output limit. This is deliberately larger than ordinary text token usage; it is not an
exact tokenizer estimate. Comparing that byte bound with a model's actual token window would wrongly reject valid
inputs, so the bound is compared with the granted spending allowance. Reported usage still has to satisfy the
profile's context and output contracts. Media inputs require a separate accounting contract and are rejected here.

Preparation renders the final declaration through the selected LangChain strategy. ToolStrategy turns the final
contract into a tool and can expand schema references during binding. ProviderStrategy renders the native
`response_format` wrapper. The request bound and the per-call size breakdown use these declarations, so a
ToolStrategy final contributes to tool schema bytes.

The actual HTTP request is checked before submission, after the native provider has serialized tools and the final
schema. If it cannot fit, there is no network dispatch and no automatic increase. Successful responses settle to
reported input/output tokens; missing acknowledgements retain the saved bound across restart. No new model session
or separate provider client is created for each step: specialists keep their own role invocation, input projection and
budget while using the configured native model adapter.

Call-start events expose the reserved total, output limit and byte counts by message role and public input field.
The qualification journal additionally records actual wire tool/final-schema sizes. These are size diagnostics only;
they contain no source, prompts, credentials or private reasoning. Request-bound and no-dispatch checks live in
`tests/trader_agents/model_runtime/test_request_budget.py`; durable recovery is checked in
`tests/trader_agents/checkpointing/test_native_agent_recovery.py`.

### Provider responses

`response_format_for` binds the role's final contract using the selected strategy. The framework handles
intermediate tool calls and parses the final response. Role-specific validation checks the resulting typed
decision against current authority and evidence.

<!-- verified: source-excerpt ../model_runtime/providers.py -->
```python
    if profile.response_strategy == "provider_strategy":
        return ProviderStrategy(final_type)
    return ToolStrategy(final_type, handle_errors=False)
```

The SDK response hook observes the provider's exact wire identity, completion status and usage before the
framework parses the result. Usage from a refused or truncated response remains available when reported under an
admitted provider identity. The capture contains input tokens, output tokens, a reasoning-token count
when reported, a known finish code and the provider-reported cost when present. Output tokens already include
reasoning tokens. A cancelled or failed request can leave usage unknown. The
[recovery contract](checkpointing_and_recovery.md) describes how interrupted reservations are settled.

The observer rejects provider refusals, truncated or filtered completions, inconsistent tool-call metadata,
missing identity or usage, exceeded token ceilings, and unexpected Ollama completion status. Its bounded failure messages omit provider
diagnostics. Middleware scopes the observer to one async call and applies the remaining deadline. It removes
unapproved provider content before saving framework state. Tests exercise the real SDK request and response path
using intercepted responses, including a final schema failure after reported usage.

The native model boundary validates each offered tool's arguments before role policy can seal a command. It uses the
tool's Pydantic model for Python tools and its advertised JSON Schema for MCP tools. For example, Methods must send
`definition` as an object and include `_trader_mutation_reason` for `research_define_component`. A non-object
definition or a missing reason can trigger correction before any MCP request. The boundary leaves argument values
unchanged and role policy still authorizes the corrected call. A structurally invalid tool choice or final response
can receive one correction per admitted native invocation when the program and budget allow it. The next model
request begins under a fresh charged allowance. The same middleware instance can include safe schema field names
and fixed error types in that request.
Rejection events carry those details, and a reopened invocation builds a fixed prompt from its saved correction
reason. Ordinary unexpected argument fields and authority violations stop the invocation. An otherwise valid Engineering delegation with a redundant text `task.question` is a narrow exception: the Supervisor can spend its funded correction to omit it. For multiple ordinary proposals apply the [batch admission rule](#multiple-tool-proposals-in-one-response). Argument values, undeclared
keys and exception text stay out of the correction and rejection event. [Recovery](checkpointing_and_recovery.md#native-agent-checkpoints)

### Engineering investigation and build history

A Nemotron investigation requested workspace creation and repository inspection together before coding. The installed asynchronous tool node can run a batch concurrently. Trader supplies it with the one admitted call described in [Multiple tool proposals in one response](#multiple-tool-proposals-in-one-response). That admission rule describes the runtime; the campaign below records how particular model versions used their menu.

The Engineering investigation stage offers `choose_build` before it offers coding workspace tools. Engineering-v22
explains this boundary explicitly: catalogue evidence supports reuse, adaptation or authorship; selecting that route
opens the next stage. An empty component-kind catalogue search supports authorship, not repeated discovery or an
invented coding tool. The host still validates the agent's choice and current authority before any workspace effect.

Engineering-v23 explains the source admission restriction that rejects `__future__` imports in candidate files,
even though maintained repository files use them. Existing runtime policy remains unchanged. Compilation is only
a syntax check; the independent admission result is still required. An unavailable runner stops the invocation
before another model call, rather than inviting source repair for an infrastructure failure.

### Interpret two provider and schema constraints

Observed source field choices are enumerated in the current task schema. Methods supplies semantic values and proposed field origins. Trader fills source attribution from the sealed assignment and still checks every assigned value before publication.

The direct OpenAI mini tool profile explicitly sets reasoning effort to none. The provider requires this setting for function tools on its Chat Completions endpoint. The versioned profile digest records the request mode; no provider fallback is automatic.

After the provider has returned an admissible choice, inspect the [dispatch
boundary](mcp_integration.md#model-choice-to-real-mcp-execution). A request accounting record alone cannot
establish completion of a tool write.
