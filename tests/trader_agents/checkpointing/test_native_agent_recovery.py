"""Recovery and privacy contracts for the native LangChain agent.

Subject: Native model and tool reservations, message projection and writer fencing.
Level: Agent integration through real LangChain/LangGraph and optional PostgreSQL.
Collaborators: Scripted chat model, real native tools, real in-memory/Postgres savers,
    and an inert effect owner with one immutable record per content digest.
Guarantees: Unknown work remains charged, exact tool recovery precedes another model
    choice, checkpoints hold only public projections, and old writers cannot publish.
Non-goals: Real model judgment, MCP wire behavior and research artifact qualification.
Cohesion: The native graphs, exact command and observable effect are shared across
    in-memory faults, nested delegation, and independent PostgreSQL writers.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from hashlib import sha256
import json
from uuid import uuid4

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.tools import StructuredTool
from langgraph.checkpoint.memory import InMemorySaver
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from pydantic import BaseModel, ConfigDict, Field
import pytest

from trader_agents.checkpointing.budget import add_usage, delegation_allowance, settle_delegation
from trader_agents.checkpointing.postgres import open_postgres_checkpointer
from trader_agents.checkpointing.session_writer import (
    SessionWriterBusyError, SessionWriterLostError, current_session_writer,
)
from trader_agents.contracts.domain import AgendaTaskProposal, AgentRole, BudgetUsage, build_delegation
from trader_agents.contracts.methods import MethodsFinal
from trader_agents.mcp.policy import PolicyViolation
from trader_agents.model_runtime.middleware import (
    AgentLifecycle, ModelTurn, NativeEffectUncertain, ResearchAgentMiddleware, create_research_agent,
)
from trader_agents.model_runtime.native_state import (
    AgentInvocationPins, PendingCommand, ToolOutcome, initial_agent_state, native_agent_step_limit,
)
from trader_agents.model_runtime.profiles import AgentProgram, ModelProfile
from trader_agents.observability.emitter import AgentEventEmitter
from trader_agents.observability.events import AgentEventName, RecordingObservabilityEventSink
from trader_agents.observability.tracing import TraceCorrelation
from trader_mcp.protocol.contracts import SideEffect
from trader_research.governance import AgentBudget
from tests.cross_package.qualification.support.development_postgres import assert_selected_development_connection


_PRIVATE_MODEL = "unprojected-model-scratchpad-marker"
_PRIVATE_TOOL = "unprojected-remote-payload-marker"
_PUBLIC_DEFINITION = "bounded public semantic definition"
_CONFIG = {"configurable": {"thread_id": "native-methods-invocation"}, "recursion_limit": 25}


class NativeConclusion(BaseModel):
    """A final answer grounded in an immutable effect digest."""

    model_config = ConfigDict(extra="forbid", strict=True)
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")


class ScriptedChatModel(BaseChatModel):
    """Emit provider-like native calls without making a provider request."""

    responses: list[AIMessage | BaseException]
    requests: list[dict] = Field(default_factory=list)
    instructions: list[str] = Field(default_factory=list)
    input_messages: list[tuple] = Field(default_factory=list)

    @property
    def _llm_type(self):
        return "scripted-durability-test"

    def bind_tools(self, tools, **kwargs):
        """Keep framework tool binding while serving the admitted test responses."""
        return self

    def _generate(self, messages, **kwargs):
        response = self.responses.pop(0)
        assert isinstance(messages[0], SystemMessage)
        self.instructions.append(messages[0].content)
        self.requests.append(json.loads(messages[1].content))
        self.input_messages.append(tuple(messages))
        if isinstance(response, BaseException):
            raise response
        return ChatResult(generations=[ChatGeneration(message=response)])

    async def ainvoke(self, input, config=None, **kwargs):
        """Make deterministic scripted invocations through the asynchronous graph."""
        return self._generate(input, **kwargs).generations[0].message


def _model_call(name, arguments):
    return AIMessage(
        content=[{"type": "reasoning", "reasoning": _PRIVATE_MODEL}],
        additional_kwargs={"private_provider_record": _PRIVATE_MODEL},
        response_metadata={"opaque_provider_response": _PRIVATE_MODEL},
        tool_calls=[{"name": name, "args": arguments, "id": _PRIVATE_MODEL}],
        usage_metadata={"input_tokens": 200, "output_tokens": 25, "total_tokens": 225},
    )


def _model():
    digest = sha256(_PUBLIC_DEFINITION.encode()).hexdigest()
    return ScriptedChatModel(responses=[
        _model_call("retain_definition", {"definition": _PUBLIC_DEFINITION}),
        _model_call("NativeConclusion", {"digest": digest}),
    ])


@pytest.mark.anyio
@pytest.mark.parametrize("exact_arguments", [True, False], ids=["read_pair", "host_only_arguments"])
async def test_completed_tool_context_reopens_without_dispatch(exact_arguments):
    """Only genuine model-facing arguments and the matching observation survive a fresh process."""
    saver = InMemorySaver()
    seen = []
    sealed = _PUBLIC_DEFINITION if exact_arguments else "trusted host-bound value"
    digest = sha256(sealed.encode()).hexdigest()

    def seal(name, call_id, arguments, state, ledger):
        assert arguments == {"definition": _PUBLIC_DEFINITION}
        return PendingCommand.seal(name, call_id, {"definition": sealed}, recovery="replay")

    async def retain(definition: str) -> tuple[str, dict]:
        seen.append(definition)
        return digest, {"remote_payload": _PRIVATE_TOOL}

    async def dispatch(request, handler, command, role, ledger):
        result = await handler(request)
        assert result.artifact == {"remote_payload": _PRIVATE_TOOL}
        ledger.record_tool_call(side_effect=SideEffect.LOCAL_MUTATING, duration_ms=1)
        observed = {"call_id": command.call_id, "tool_name": command.tool_name, "ok": True,
                    "evidence_refs": [], "summary": {"digest": result.content}}
        return ToolOutcome(observed, {"digest": result.content, "observations": [observed]},
                           share_interaction=True)

    graph, _, initial = _compile(saver, _model(), retain, tool_seal=seal, tool_dispatch=dispatch)
    await graph.ainvoke(initial, _CONFIG, durability="sync", interrupt_after=["tools"])
    snapshot = await graph.aget_state(_CONFIG)
    assert snapshot.values["pending_command"] is None and seen == [sealed]
    model = ScriptedChatModel(responses=[_model_call("NativeConclusion", {"digest": digest})])
    fresh, middleware, _ = _compile(saver, model, retain, tool_seal=seal, tool_dispatch=dispatch)
    with pytest.raises(ValueError, match="checkpoint version is unsupported"):
        await middleware.validate_checkpoint({**snapshot.values, "checkpoint_version": 2})
    await middleware.validate_checkpoint(snapshot.values)
    if exact_arguments:
        saved_messages = list(snapshot.values["messages"])
        saved_messages[-1] = saved_messages[-1].model_copy(update={"tool_call_id": "another-call"})
        with pytest.raises(ValueError, match="unmatched tool result"):
            await middleware.validate_checkpoint({**snapshot.values, "messages": saved_messages})
    result = await fresh.ainvoke(None, _CONFIG, durability="sync")
    assert result["structured_response"].digest == digest
    assert result["budget_usage"]["tool_calls"] == 1 and seen == [sealed]
    if exact_arguments:
        _, _, assistant, tool_result = model.input_messages[0]
        native_call, = assistant.tool_calls
        assert isinstance(tool_result, ToolMessage) and native_call["id"] == tool_result.tool_call_id
        assert native_call["args"] == {"definition": _PUBLIC_DEFINITION}
        assert json.loads(tool_result.content) == snapshot.values["role_state"]["observations"][0]
        assert model.requests[0]["observations"] == []
    else:
        assert len(model.input_messages[0]) == 2 and not snapshot.values["messages"]
        assert model.requests[0]["observations"] == snapshot.values["role_state"]["observations"]
    _assert_safe((snapshot.values, result, saver.storage, saver.blobs, saver.writes))


def _compile(saver, model, retain, *, max_tokens=16_000, duration_limit_ms=None,
             tool_budget=None, tool_dispatch=None, invocation_id="native-delegation", dynamic_tools=False,
             final_schema=NativeConclusion, event_emitter=None, max_schema_repairs=1, max_model_calls=4, tool_seal=None,
             tool_schema=None, max_tool_calls=3):
    profile = ModelProfile("native-profile", "openai", "scripted", "scripted", "https://api.openai.com/v1",
                           response_strategy="tool_strategy", timeout_seconds=2)
    program = AgentProgram("native-methods", AgentRole.QUANTITATIVE_METHODS, "1", profile.profile_id,
                           "Resolve the delegated method choice.", ("NativeConclusion",), "test-tool-policy",
                           max_schema_repairs=max_schema_repairs)
    pins = AgentInvocationPins(session_id="native-session", session_digest="a" * 64, invocation_id=invocation_id,
                               role=program.role, program_id=program.program_id, program_digest=program.program_digest,
                               model_profile_id=profile.profile_id, model_profile_digest=profile.profile_digest,
                               tool_catalog_id="native-catalogue")

    async def prepare(role_state, ledger):
        return ModelTurn(role_state, tools=(tool,) if dynamic_tools else None,
                         instruction="Author the retained definition.")

    def seal(tool_name, call_id, arguments, role_state, ledger):
        assert arguments == {"definition": _PUBLIC_DEFINITION}
        assert ledger.remaining_duration_ms > 0
        return PendingCommand.seal(tool_name, call_id, arguments, recovery="replay")

    async def dispatch(request, handler, command, role_state, ledger):
        ledger.ensure_tool_call_available(side_effect=SideEffect.LOCAL_MUTATING)
        if dynamic_tools:
            assert request.tool is None
        result = await handler(request.override(tool=tool))
        assert result.artifact == {"remote_payload": _PRIVATE_TOOL}
        assert request.tool_call["args"] == command.arguments
        ledger.record_tool_call(side_effect=SideEffect.LOCAL_MUTATING, duration_ms=1)
        return ToolOutcome({"digest": result.content}, {"digest": result.content})

    async def guard(role_state):
        assert isinstance(role_state, dict)

    def final(result, role_state):
        assert isinstance(result, NativeConclusion) and result.digest == role_state["digest"]

    def default_tool_budget(command, state):
        return BudgetUsage(tool_calls=1, mutations=1, duration_ms=300)

    lifecycle = AgentLifecycle(prepare, tool_seal or seal, tool_dispatch or dispatch, final,
                               tool_budget or default_tool_budget, guard)
    middleware = ResearchAgentMiddleware(pins=pins, profile=profile, program=program,
                                         budget=AgentBudget(max_model_calls, max_tool_calls, max_tokens, 30,
                                                            max_tool_calls, 1, 1), lifecycle=lifecycle,
                                         event_emitter=event_emitter,
                                         correlation=TraceCorrelation(pins.session_id, "native-branch",
                                             pins.program_id, pins.model_profile_id, pins.tool_catalog_id),
                                         duration_limit_ms=duration_limit_ms)
    tool = StructuredTool.from_function(coroutine=retain, name="retain_definition", args_schema=tool_schema,
                                        description="Retain the delegated semantic definition.",
                                        response_format="content_and_artifact")
    graph = create_research_agent(model=model, tools=[] if dynamic_tools else [tool], final_schema=final_schema,
                                  middleware=middleware, checkpointer=saver)
    return graph, middleware, initial_agent_state(pins, {})


async def _assert_granted(saver, dispatch_number, *, config=_CONFIG):
    saved = await saver.aget_tuple(config)
    grant = saved.checkpoint["channel_values"]["budget_reservation"]
    command = saved.checkpoint["channel_values"]["pending_command"]
    assert grant["operation"] == command["call_id"]
    assert command["arguments"] == {"definition": _PUBLIC_DEFINITION}
    assert grant["allowance"]["mutations"] == 1
    assert saved.checkpoint["channel_values"]["budget_usage"]["tool_calls"] == dispatch_number


def _assert_safe(data):
    wire = repr(data)
    assert _PRIVATE_MODEL not in wire
    assert _PRIVATE_TOOL not in wire


@pytest.fixture
def anyio_backend():
    """Run LangGraph and Psycopg on their supported asyncio backend."""
    return "asyncio"


@pytest.mark.anyio
async def test_native_preparation_can_reach_the_entire_admitted_call_count():
    """Preparation steps cannot cut off a valid specialist delegation after 100 steps."""
    digest = sha256(_PUBLIC_DEFINITION.encode()).hexdigest()

    async def retain(definition: str) -> tuple[str, dict]:
        assert definition == _PUBLIC_DEFINITION
        return digest, {"remote_payload": _PRIVATE_TOOL}

    budget = AgentBudget(24, 23, 20_000, 30, 23, 1, 1)
    calls = [_model_call("retain_definition", {"definition": _PUBLIC_DEFINITION})
             for _ in range(budget.max_tool_calls)]
    model = ScriptedChatModel(responses=[*calls, _model_call("NativeConclusion", {"digest": digest})])
    graph, _, initial = _compile(InMemorySaver(), model, retain, max_model_calls=budget.max_model_calls,
                                max_tool_calls=budget.max_tool_calls, max_tokens=budget.max_tokens)
    output = await graph.ainvoke(initial, {**_CONFIG, "recursion_limit": native_agent_step_limit(budget)},
                                 durability="sync")
    assert output["structured_response"].digest == digest
    assert output["budget_usage"]["model_calls"] == budget.max_model_calls
    assert output["budget_usage"]["tool_calls"] == budget.max_tool_calls


@pytest.mark.anyio
@pytest.mark.parametrize("max_tokens", [24_000, 8_192], ids=["funded", "exhausted"])
async def test_lost_model_ack_retains_full_allowance_without_reusing_it(max_tokens):
    """A new native graph charges known work in addition to an unknown model call."""
    saver = InMemorySaver()
    model = _model()
    model.responses.insert(0, asyncio.CancelledError())

    async def retain(definition: str) -> tuple[str, dict]:
        await _assert_granted(saver, 1)
        return sha256(definition.encode()).hexdigest(), {"remote_payload": _PRIVATE_TOOL}

    first, _, initial = _compile(saver, model, retain, max_tokens=max_tokens)
    with pytest.raises(asyncio.CancelledError):
        await first.ainvoke(initial, _CONFIG, durability="sync")
    saved = await first.aget_state(_CONFIG)
    before = BudgetUsage.model_validate(saved.values["budget_usage"])
    assert before.model_calls == 1 and 0 < before.input_tokens < 8_192
    assert before.input_tokens == saved.values["budget_reservation"]["allowance"]["input_tokens"]

    second, middleware, _ = _compile(saver, model, retain, max_tokens=max_tokens)
    await middleware.validate_checkpoint(saved.values)
    result = await second.ainvoke(None, _CONFIG, durability="sync")
    after = BudgetUsage.model_validate(result["budget_usage"])
    if max_tokens == 8_192:
        assert after == before
        assert result["failure"]["code"] == "request_budget_exhausted"
        assert model.requests == [{}]
    else:
        assert after.model_calls == 3 and after.input_tokens == before.input_tokens + 400
        assert after.duration_ms >= before.duration_ms + 1
        assert isinstance(result["structured_response"], NativeConclusion)
        assert model.requests[:2] == [{}, {}]
    _assert_safe((saver.storage, saver.blobs, saver.writes))


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("schema", "arguments", "diagnostics"),
    [
        (NativeConclusion, {"digest": _PRIVATE_MODEL, _PRIVATE_TOOL: _PRIVATE_MODEL},
         ("digest (string_pattern_mismatch)", "response (extra_forbidden)")),
        (MethodsFinal, {"question": {"question_id": "known", "field_path": _PRIVATE_MODEL,
                                     "question": "Which lookback?", "reason": "Changes meaning."}},
         ("question (semantic_field_invalid)",)),
        (MethodsFinal, {"question": {"question_id": _PRIVATE_MODEL, "field_path": "parameters",
                                     "question": "Which lookback?", "options": [{_PRIVATE_TOOL: _PRIVATE_MODEL}]}},
         ("question.reason (missing)", "question.options.item.label (missing)",
          "question.options.item (extra_forbidden)")),
        (MethodsFinal, {}, ("response (exactly_one_result)",)),
    ],
)
async def test_invalid_provider_arguments_and_exceptions_are_never_saved(schema, arguments, diagnostics):
    """Native parser events show only schema fields and safe error types; no raw output is saved."""
    saver = InMemorySaver()
    sink = RecordingObservabilityEventSink()
    model = ScriptedChatModel(responses=[_model_call(schema.__name__, arguments)])

    async def retain(definition: str) -> tuple[str, dict]:
        pytest.fail("malformed final response must not dispatch a tool")

    graph, _, initial = _compile(saver, model, retain, final_schema=schema, event_emitter=AgentEventEmitter(sink),
                                  max_schema_repairs=0)
    result = await graph.ainvoke(initial, _CONFIG, durability="sync")
    assert result["failure"]["code"] == "model_contract_invalid"
    assert BudgetUsage.model_validate(result["budget_usage"]).total_tokens == 225
    assert BudgetUsage.model_validate(result["budget_usage"]).model_calls == 1
    assert result.get("structured_response") is None
    event, = (item for item in sink.events if item.name is AgentEventName.MODEL_SCHEMA_REJECTED)
    assert event.error.code == result["failure"]["code"]
    assert event.error.message.startswith("Native final schema rejected ")
    assert all(detail in event.error.message for detail in diagnostics)
    assert not event.error.retryable
    _assert_safe((result, saver.storage, saver.blobs, saver.writes, sink.events))


@pytest.mark.anyio
@pytest.mark.parametrize("repeat", [False, True])
async def test_unavailable_tool_selection_shares_one_charged_correction(repeat):
    """A corrected choice can proceed; two unavailable selections dispatch nothing."""
    saver = InMemorySaver()
    model = _model()
    invalid = _model_call("unavailable_choice", {})
    model.responses = [invalid, invalid] if repeat else [invalid, *model.responses]
    effects = []

    async def retain(definition: str) -> tuple[str, dict]:
        effects.append(definition)
        return sha256(definition.encode()).hexdigest(), {"remote_payload": _PRIVATE_TOOL}

    graph, _, initial = _compile(saver, model, retain)
    result = await graph.ainvoke(initial, _CONFIG, durability="sync")
    assert result["schema_repairs_used"] == 1
    assert "retain_definition" in model.instructions[1]
    assert result["budget_usage"]["model_calls"] == (2 if repeat else 3)
    assert effects == ([] if repeat else [_PUBLIC_DEFINITION])
    assert result["failure"]["code"] == "model_contract_invalid" if repeat else result["failure"] is None


@pytest.mark.anyio
@pytest.mark.parametrize("fresh_process", [False, True], ids=["same_middleware", "fresh_middleware"])
async def test_native_tool_shape_correction_survives_reopen_without_dispatching_bad_input(fresh_process):
    """Persist a closed reason and fund one repair with detail scoped to the original middleware."""
    saver = InMemorySaver()
    bad = _model_call("retain_definition", {"definition": [_PRIVATE_MODEL]})
    model = _model()
    model.responses.insert(0, bad)
    effects = []

    async def retain(definition: str) -> tuple[str, dict]:
        await _assert_granted(saver, 1)
        effects.append(definition)
        return sha256(definition.encode()).hexdigest(), {"remote_payload": _PRIVATE_TOOL}

    graph, middleware, initial = _compile(saver, model, retain)
    await graph.ainvoke(initial, _CONFIG, durability="sync", interrupt_after=["model"])
    # The first model node only prepares context under a saved read allowance.
    assert not model.requests
    await graph.ainvoke(None, _CONFIG, durability="sync", interrupt_after=["model"])
    saved = await graph.aget_state(_CONFIG)
    assert saved.values["schema_repairs_used"] == 0
    assert saved.values["schema_repair_reason"] == "tool_schema"
    assert "definition (string_type)" not in repr((saver.storage, saver.blobs, saver.writes))
    assert saved.values["pending_command"] is None
    assert saved.values["budget_reservation"] is None
    assert saved.values["budget_usage"]["model_calls"] == 1
    assert not effects

    if fresh_process:
        model = _model()
        graph, middleware, _ = _compile(saver, model, retain)
    with pytest.raises(ValueError, match="checkpoint version is unsupported"):
        await middleware.validate_checkpoint({**saved.values, "checkpoint_version": 1})
    with pytest.raises(ValueError, match="invalid schema repair reason"):
        await middleware.validate_checkpoint({
            **saved.values, "schema_repair_reason": "Native tool schema rejected unknown_field (raw_value).",
        })
    await middleware.validate_checkpoint(saved.values)
    result = await graph.ainvoke(None, _CONFIG, durability="sync")
    assert result["schema_repairs_used"] == 1 and result["schema_repair_reason"] is None
    assert result["budget_usage"]["model_calls"] == 3
    assert result["budget_usage"]["tool_calls"] == 1
    assert effects == [_PUBLIC_DEFINITION]
    correction, final = model.instructions[-2:]
    assert "Your previous structured choice failed schema validation." in correction
    assert "Use the declared argument types and constraints of the offered tool." in correction
    assert ("definition (string_type)" in correction) is not fresh_process
    assert "Your previous structured choice failed schema validation." not in final
    _assert_safe((result, model.instructions, saver.storage, saver.blobs, saver.writes))


@pytest.mark.anyio
@pytest.mark.parametrize("unknown_field", [False, True], ids=["shape_only", "mixed_with_unknown_field"])
async def test_json_schema_native_tool_validates_before_seal_and_dispatch(unknown_field):
    """A dictionary schema admits one charged shape correction and rejects mixed unknown fields."""
    reason = "Retain the definition for review."
    schema = {
        "type": "object", "additionalProperties": False,
        "properties": {
            "definition": {"$ref": "#/$defs/Definition"},
            "_trader_mutation_reason": {"type": "string", "minLength": 1, "maxLength": 600},
        },
        "required": ["definition", "_trader_mutation_reason"],
        "$defs": {"Definition": {
            "type": "object", "additionalProperties": False, "required": ["text"],
            "properties": {"text": {"type": "string"}},
        }},
    }
    valid = {"definition": {"text": _PUBLIC_DEFINITION}, "_trader_mutation_reason": reason}
    invalid = {"definition": {"text": _PUBLIC_DEFINITION, _PRIVATE_TOOL: _PRIVATE_MODEL}
               if unknown_field else json.dumps({"text": _PRIVATE_MODEL})}
    responses = [_model_call("retain_definition", invalid)]
    if not unknown_field:
        responses.extend([_model_call("retain_definition", valid), _model().responses[1]])
    model = ScriptedChatModel(responses=responses)
    saver = InMemorySaver()
    sink = RecordingObservabilityEventSink()
    sealed, effects = [], []

    def seal(name, call_id, arguments, state, ledger):
        sealed.append(arguments)
        return PendingCommand.seal(name, call_id, arguments, recovery="replay")

    async def retain(definition: dict[str, str], _trader_mutation_reason: str) -> tuple[str, dict]:
        effects.append((definition, _trader_mutation_reason))
        return sha256(definition["text"].encode()).hexdigest(), {"remote_payload": _PRIVATE_TOOL}

    graph, _, state = _compile(saver, model, retain, tool_schema=schema, tool_seal=seal,
                               event_emitter=AgentEventEmitter(sink))
    result = await graph.ainvoke(state, _CONFIG, durability="sync")
    rejection, = (item for item in sink.events if item.name is AgentEventName.MODEL_SCHEMA_REJECTED)
    assert "_trader_mutation_reason is required (missing)" in rejection.error.message
    assert rejection.error.retryable is not unknown_field
    if unknown_field:
        assert "definition (additionalProperties)" in rejection.error.message
        assert result["failure"]["code"] == "model_contract_invalid"
        assert not sealed and not effects
        assert result["budget_usage"]["model_calls"] == 1
        assert result["budget_usage"]["tool_calls"] == 0
    else:
        requirement = "definition must be a JSON object with its fields supplied directly (type)"
        assert requirement in rejection.error.message
        assert requirement in model.instructions[1]
        assert "_trader_mutation_reason is required (missing)" in model.instructions[1]
        assert result["failure"] is None and result["schema_repairs_used"] == 1
        assert sealed == [valid] and effects == [(valid["definition"], reason)]
        assert result["budget_usage"]["model_calls"] == 3
        assert result["budget_usage"]["tool_calls"] == 1
    _assert_safe((result, model.instructions, saver.storage, saver.blobs, saver.writes, sink.events))


@pytest.mark.anyio
@pytest.mark.parametrize("case", ["twice_invalid", "mixed_calls", "extra_identity", "budget_exhausted", "authority_denied"])
async def test_native_schema_correction_has_one_bounded_shape_only_attempt(case):
    """A second invalid final, an ambiguous envelope, budget exhaustion or denied authority stops."""
    saver = InMemorySaver()
    bad = _model_call("NativeConclusion", {"digest": _PRIVATE_MODEL})
    responses = [bad]
    if case == "twice_invalid":
        responses.append(bad)
    elif case == "mixed_calls":
        bad.tool_calls.extend(_model_call("unknown_name", {}).tool_calls)
    elif case == "extra_identity":
        bad.tool_calls[0]["args"]["working_revision"] = 99
    elif case == "authority_denied":
        responses = _model().responses[:1]
    model = ScriptedChatModel(responses=responses)

    async def retain(definition: str) -> tuple[str, dict]:
        pytest.fail("the invalid or denied choice must never dispatch")

    def deny(*_):
        raise PolicyViolation("semantic_authority_denied", _PRIVATE_TOOL)

    graph, _, initial = _compile(saver, model, retain, max_model_calls=1 if case == "budget_exhausted" else 4,
                                  tool_seal=deny if case == "authority_denied" else None)
    result = await graph.ainvoke(initial, _CONFIG, durability="sync")
    code = {"budget_exhausted": "execution_budget_exhausted", "authority_denied": "semantic_authority_denied"}
    assert result["failure"]["code"] == code.get(case, "model_contract_invalid")
    assert result["schema_repairs_used"] == int(case == "twice_invalid")
    assert result["budget_usage"]["model_calls"] == len(responses)
    assert len(model.requests) == len(responses)
    assert result["budget_usage"]["tool_calls"] == 0
    _assert_safe((result, saver.storage, saver.blobs, saver.writes))


@pytest.mark.anyio
async def test_interrupted_schema_correction_is_charged_without_a_second_correction():
    """Reopening an unobserved repair holds its budget and never sends another repair."""
    saver = InMemorySaver()
    model = ScriptedChatModel(responses=[_model_call("NativeConclusion", {"digest": _PRIVATE_MODEL})])
    model.responses.append(asyncio.CancelledError())

    async def retain(definition: str) -> tuple[str, dict]:
        pytest.fail("the interrupted correction must never dispatch a tool")

    graph, _, initial = _compile(saver, model, retain)
    with pytest.raises(asyncio.CancelledError):
        await graph.ainvoke(initial, _CONFIG, durability="sync")
    saved = await graph.aget_state(_CONFIG)
    assert saved.values["schema_repairs_used"] == 1
    assert saved.values["budget_usage"]["model_calls"] == 2
    assert saved.values["schema_repair_reason"] == "final_schema"

    replacement = ScriptedChatModel(responses=[])
    resumed, middleware, _ = _compile(saver, replacement, retain)
    await middleware.validate_checkpoint(saved.values)
    result = await resumed.ainvoke(None, _CONFIG, durability="sync")
    assert result["failure"]["code"] == "schema_repair_unobserved"
    assert result["budget_usage"] == saved.values["budget_usage"]
    assert result["schema_repair_reason"] is None
    assert result["schema_repairs_used"] == 1 and not replacement.requests
    _assert_safe((result, saver.storage, saver.blobs, saver.writes))


@pytest.mark.anyio
async def test_delegated_native_agent_reuses_held_budget_on_parent_ack_loss():
    """Recover an actual terminal child without funding or running its native graph twice."""
    saver = InMemorySaver()
    child_config = {**_CONFIG, "configurable": {"thread_id": "distinct-child-thread"}}
    child_effects = []
    child_model = _model()
    parent_model = _model()
    delegation = build_delegation(
        session_id="native-session", branch_id="native-child-branch",
        task=AgendaTaskProposal(task_id="method", role="quant_methods_agent", work_kind="define",
                                question="Define the method.", required_evidence=["definition"],
                                expected_information_gain="Exact meaning"),
        required_input_refs=[], permitted_side_effects=["read_only", "local_mutating"],
        reserved_model_calls=2, reserved_tool_calls=1, reserved_tokens=15_000,
        reserved_duration_ms=4_500, reserved_mutations=1, reserved_revisions=0, attempt=1,
    )

    async def child_effect(definition: str) -> tuple[str, dict]:
        await _assert_granted(saver, 1, config=child_config)
        digest = sha256(definition.encode()).hexdigest()
        child_effects.append(digest)
        return digest, {"remote_payload": _PRIVATE_TOOL}

    async def delegate(definition: str) -> tuple[str, dict]:
        child, middleware, initial = _compile(
            saver, child_model, child_effect, max_tokens=15_000, duration_limit_ms=4_500,
            invocation_id=delegation.delegation_id,
        )
        snapshot = await child.aget_state(child_config)
        if snapshot.values:
            await middleware.validate_checkpoint(snapshot.values)
            value = snapshot.values
        else:
            value = await child.ainvoke(initial, child_config, durability="sync")
        return value["structured_response"].digest, value["budget_usage"]

    def tool_budget(command, role_state):
        verification = BudgetUsage(tool_calls=1, duration_ms=100)
        return verification if command.recovering else add_usage(delegation_allowance(delegation), verification)

    async def join(request, handler, command, role_state, ledger):
        result = await handler(request)
        if not command.recovering:
            raise NativeEffectUncertain()
        settle_delegation(ledger, delegation, BudgetUsage.model_validate(result.artifact))
        ledger.record_tool_call(side_effect=SideEffect.READ_ONLY, duration_ms=1)
        return ToolOutcome({"digest": result.content}, {"digest": result.content})

    first, _, initial = _compile(saver, parent_model, delegate, tool_budget=tool_budget, tool_dispatch=join)
    with pytest.raises(NativeEffectUncertain):
        await first.ainvoke(initial, _CONFIG, durability="sync")

    second, _, _ = _compile(saver, parent_model, delegate, tool_budget=tool_budget, tool_dispatch=join)
    recovered = await second.ainvoke(None, _CONFIG, durability="sync")
    assert recovered["structured_response"].digest == child_effects[0]
    assert len(child_effects) == 1
    assert len(child_model.requests) == len(parent_model.requests) == 2
    usage = BudgetUsage.model_validate(recovered["budget_usage"])
    assert usage.model_calls == 4 and usage.total_tokens == 4 * 225
    assert usage.tool_calls == 3 and usage.mutations == 1


@pytest.fixture
def native_dsn(development_postgres_settings):
    """Create an isolated checkpoint schema on the verified development cluster."""
    schema = "native774_" + uuid4().hex
    with psycopg.connect(**development_postgres_settings, autocommit=True) as connection:
        assert_selected_development_connection(connection)
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            dsn = make_conninfo(**development_postgres_settings, options=f"-c search_path={schema}")
            with psycopg.connect(dsn, autocommit=True) as isolated:
                isolated.execute("CREATE TABLE effects (digest text PRIMARY KEY, dispatches integer NOT NULL)")
            yield dsn
        finally:
            assert_selected_development_connection(connection)
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def _effect(native_dsn, saver, after_accept: Callable[[psycopg.AsyncConnection], Awaitable[None]]):
    async def retain(definition: str) -> tuple[str, dict]:
        digest = sha256(definition.encode()).hexdigest()
        async with await psycopg.AsyncConnection.connect(native_dsn, autocommit=True) as owner:
            row = await (await owner.execute("SELECT dispatches FROM effects WHERE digest = %s", (digest,))).fetchone()
            await _assert_granted(saver, (row[0] if row else 0) + 1)
            await owner.execute("INSERT INTO effects VALUES (%s, 1) ON CONFLICT (digest) "
                                "DO UPDATE SET dispatches = effects.dispatches + 1", (digest,))
            await after_accept(owner)
        return digest, {"remote_payload": _PRIVATE_TOOL}

    return retain


@pytest.mark.postgres
@pytest.mark.anyio
@pytest.mark.parametrize("lose_writer", [False, True], ids=["lost-ack", "writer-backend-lost"])
async def test_native_tool_reopens_on_fresh_postgres_connections(native_dsn, lose_writer):
    """Unacknowledged writes stay charged and recover one canonical effect without stale publication."""
    model = _model()

    async def lose(owner):
        if lose_writer:
            writer = current_session_writer()
            assert writer is not None
            result = await owner.execute("SELECT pg_terminate_backend(%s)", (writer.saver.conn.info.backend_pid,))
            assert (await result.fetchone())[0]
        else:
            raise ExceptionGroup(_PRIVATE_TOOL, [ExceptionGroup(_PRIVATE_TOOL, [NativeEffectUncertain()])])

    async def accept(owner):
        return None

    expected = SessionWriterLostError if lose_writer else NativeEffectUncertain
    async with open_postgres_checkpointer(dsn=native_dsn, setup=True) as first_saver:
        graph, _, initial = _compile(first_saver, model, _effect(native_dsn, first_saver, lose), dynamic_tools=True)
        with pytest.raises(expected):
            async with first_saver.session_writer("native-session"):
                async with open_postgres_checkpointer(dsn=native_dsn) as competitor:
                    with pytest.raises(SessionWriterBusyError):
                        async with competitor.session_writer("native-session"):
                            pytest.fail("competing native writer acquired an active session")
                await graph.ainvoke(initial, _CONFIG, durability="sync")
        assert len(model.requests) == 1

    async with open_postgres_checkpointer(dsn=native_dsn) as reopened:
        async with reopened.session_writer("native-session"):
            graph, middleware, _ = _compile(reopened, model, _effect(native_dsn, reopened, accept), dynamic_tools=True)
            pending = await graph.aget_state(_CONFIG)
            await middleware.validate_checkpoint(pending.values)
            assert pending.values["budget_usage"]["tool_calls"] == 1
            assert pending.values["pending_command"]["arguments"] == {"definition": _PUBLIC_DEFINITION}
            result = await graph.ainvoke(None, _CONFIG, durability="sync")
            usage = BudgetUsage.model_validate(result["budget_usage"])
            assert usage.tool_calls == usage.model_calls == 2
            assert result["pending_command"] is None
            terminal = await graph.aget_state(_CONFIG)
            await middleware.validate_checkpoint(terminal.values)
            assert terminal.values["structured_response"] == result["structured_response"]
            changed = {**terminal.values, "pins": {**terminal.values["pins"], "session_digest": "b" * 64}}
            with pytest.raises(ValueError, match="exact invocation pins"):
                await middleware.validate_checkpoint(changed)
            assert model.requests == [{}, {"digest": result["structured_response"].digest}]

    with psycopg.connect(native_dsn) as inspect:
        assert inspect.execute("SELECT dispatches FROM effects").fetchall() == [(2,)]
        _assert_safe(inspect.execute("SELECT checkpoint, metadata FROM checkpoints").fetchall())
        _assert_safe(inspect.execute("SELECT blob FROM checkpoint_blobs").fetchall())
        _assert_safe(inspect.execute("SELECT blob FROM checkpoint_writes").fetchall())
