"""Native agent middleware for bounded choices, admission and effect recovery."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from decimal import Decimal
import json
import re
from time import perf_counter
from typing import Any, Protocol, cast, get_args
from uuid import uuid4

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError as JsonSchemaError
from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware, hook_config
from langchain.agents.middleware.types import ExtendedModelResponse, ModelRequest, ModelResponse, ToolCallRequest
from langchain.agents.structured_output import (
    ProviderStrategy, StructuredOutputError, StructuredOutputValidationError, ToolStrategy,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, RemoveMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph.message import REMOVE_ALL_MESSAGES
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from langgraph.types import Command
from langsmith import tracing_context
from pydantic import BaseModel, ValidationError
from pydantic_core import ErrorType
from referencing import Registry

from trader_agents.checkpointing.budget import ExecutionReservation, add_usage, reserve_execution
from trader_agents.checkpointing.postgres import SessionPostgresSaver
from trader_agents.checkpointing.session_writer import SessionWriterLostError, check_session_writer, current_session_writer
from trader_agents.contracts.authoring import AuthoringDecision, AuthoringDelegationChoice
from trader_agents.contracts.domain import BudgetUsage, CoordinatorDecision, PublicIssue
from trader_agents.model_runtime.schema_diagnostics import DelegationSchemaViolation, schema_field_path
from trader_agents.mcp.policy import BudgetLedger, PolicyViolation, execution_budget_limit
from trader_agents.observability.emitter import AgentEventEmitter
from trader_agents.observability.events import AgentErrorCategory, AgentEventError, AgentEventName
from trader_agents.observability.tracing import TraceCorrelation
from trader_research.foundation import json_payload_hash
from trader_research.governance import AgentBudget

from .native_state import (
    NATIVE_CHECKPOINT_VERSION, AgentInvocationPins, PendingCommand, ResearchAgentState,
    SchemaRepairReason, ToolOutcome, bounded_payload,
)
from .profiles import AgentProgram, ModelProfile
from .providers import response_format_for
from .public_output import NonPublicModelOutput, require_public_payload, without_inline_deliberation
from .request_budget import context_breakdown, prepared_request_body, prepared_request_bound, request_token_allowance


PublicState = Mapping[str, Any]
ToolHandler = Callable[[ToolCallRequest], Awaitable[ToolMessage | Command]]
_RENEW_MESSAGE = "trader-tool-reservation-renewal"
_COMPLETED_MESSAGE = "trader-completed-tool-call"
_INTERACTION_ARGUMENT_BYTES = 4_096
_START_MESSAGE = "Follow the active research role and use its scoped tools."
_PRIVATE_OUTPUT_REJECTION = "The model response could not be admitted as public research content."
_PYDANTIC_ERROR_TYPES = frozenset(get_args(ErrorType))
_PUBLIC_VALIDATOR_CODES = {
    "Value error, Methods final requires exactly one question or conclusion": "exactly_one_result",
    "Value error, field path is outside the semantic request contract": "semantic_field_invalid",
}
_STRUCTURAL_ERROR_TYPES = frozenset({
    "missing", "model_type", "model_attributes_type", "dict_type", "list_type", "tuple_type",
    "string_type", "string_too_long", "string_too_short", "string_pattern_mismatch", "int_type", "int_parsing",
    "int_from_float", "float_type", "float_parsing", "bool_type", "bool_parsing", "enum", "literal_error",
    "too_short", "too_long", "greater_than", "greater_than_equal", "less_than", "less_than_equal", "finite_number",
    "union_tag_invalid", "union_tag_not_found", "none_required", "json_invalid",
})
_JSON_SCHEMA_REPAIR_CODES = {
    "required": "missing", "type": "type", "minLength": "minLength", "maxLength": "maxLength",
    "minItems": "minItems", "maxItems": "maxItems",
}
_JSON_SCHEMA_TERMINAL_CODES = frozenset({"additionalProperties", "unevaluatedProperties", "const", "not"})
_SCHEMA_CORRECTION = (
    "Your previous structured choice failed schema validation. Correct its shape and return exactly one admitted "
    "tool call or final response. Preserve the original task, authority and evidence. "
)
_SCHEMA_CORRECTIONS: dict[SchemaRepairReason, str] = {
    "tool_schema": "Use the declared argument types and constraints of the offered tool.",
    "final_schema": "Use the declared fields and constraints of the native final response.",
}


class _NativeToolSchemaError(ValueError):
    def __init__(self, feedback: str, *, structural: bool) -> None:
        super().__init__("Native tool arguments did not satisfy their schema.")
        self.feedback = feedback
        self.structural = structural


def _unavailable_tool_choice(tools: Sequence[BaseTool]) -> _NativeToolSchemaError:
    """Allow a corrected selection only while the role can still choose a tool."""
    names = sorted(tool.name for tool in tools if isinstance(tool, BaseTool))
    if not names:
        return _NativeToolSchemaError("Only the declared final response is permitted.", structural=False)
    return _NativeToolSchemaError(
        "The requested tool is unavailable. No call was dispatched. Choose from the currently offered "
        "tools or the declared final response. Offered tools: " + ", ".join(names) + ".",
        structural=True,
    )


class NativeEffectUncertain(RuntimeError):
    """An effect may have committed and must be recovered from the saved command."""

    def __init__(self, *, requires_source_reconciliation: bool = False) -> None:
        """Keep the source-operation fence classification without retaining raw output."""
        super().__init__("The tool outcome is uncertain. Reopen the retained operation before continuing.")
        self.requires_source_reconciliation = requires_source_reconciliation is True


@dataclass(frozen=True)
class ModelTurn:
    """Transient role context, scoped tools and optional projection of live tool detail."""

    public_context: PublicState
    tools: Sequence[BaseTool] | None = None
    instruction: str | None = None
    checkpoint_observation: Callable[[PublicState], PublicState] | None = None
    system_instruction: str | None = None
    max_request_tokens: int | None = None
    max_output_tokens: int | None = None

    def output_limit(self, profile: ModelProfile) -> int:
        """Resolve the operation's output ceiling within the selected model profile."""
        if self.max_output_tokens is None:
            return profile.max_output_tokens
        if type(self.max_output_tokens) is not int or not 0 < self.max_output_tokens <= profile.max_output_tokens:
            raise ValueError("the operation output limit must fit the admitted model profile")
        return self.max_output_tokens


@dataclass(frozen=True)
class AgentLifecycle:
    """Role-specific policy hooks. Only sealed commands and safe projections persist.

    Args:
        prepare_model: Assemble the next model input using the active grant.
        seal_tool: Validate one raw native call and select its recovery policy.
        execute_tool: Execute or reconcile the exact command under the supplied ledger.
        validate_final: Verify the typed conclusion against actual role observations.
        tool_allowance: Declare the maximum cost of one tool command and its support work.
        guard: Validate current authority around external work and on reopen.
        prepare_tool: Select a known prerequisite through the same durable tool path,
            before spending a model call. It must not perform external work.
        prepare_final: Return a terminal conclusion already established by verified
            role evidence. The ordinary final validator and current authority still apply.
        host_only_tools: Reject model proposals for these commands before schema repair.
        public_reply: Bind a provider's public answer to a typed conversational outcome
            on an eligible turn. Specialist and evidence-review roles omit this hook.
    """

    prepare_model: Callable[[PublicState, BudgetLedger], Awaitable[ModelTurn]]
    seal_tool: Callable[[str, str, PublicState, PublicState, BudgetLedger], PendingCommand]
    execute_tool: Callable[[ToolCallRequest, ToolHandler, PendingCommand, PublicState, BudgetLedger], Awaitable[ToolOutcome]]
    validate_final: Callable[[BaseModel, PublicState], None]
    tool_allowance: Callable[[PendingCommand, PublicState], BudgetUsage]
    guard: Callable[[PublicState], Awaitable[None]]
    prepare_tool: Callable[[PublicState], tuple[str, dict[str, Any]] | None] | None = None
    prepare_final: Callable[[PublicState], BaseModel | None] | None = None
    public_reply: Callable[[str, PublicState], BaseModel | None] | None = None
    host_only_tools: frozenset[str] = frozenset()


class _ProviderUsage(Protocol):
    @property
    def input_tokens(self) -> int: ...

    @property
    def output_tokens(self) -> int: ...

    @property
    def finish_reason(self) -> str: ...

    @property
    def cost_usd(self) -> Decimal | None: ...

    @property
    def reasoning_tokens(self) -> int | None: ...


class _ProviderAttempt(Protocol):
    submitted: bool

    @property
    def response(self) -> _ProviderUsage | None: ...


class ResearchAgentMiddleware(AgentMiddleware[ResearchAgentState]):
    """Reserve physical work and sanitize native messages before any durable write."""

    state_schema = ResearchAgentState

    def __init__(
        self, *, pins: AgentInvocationPins, profile: ModelProfile, program: AgentProgram,
        budget: AgentBudget, lifecycle: AgentLifecycle, duration_limit_ms: int | None = None,
        model_support_duration_ms: int = 0,
        capture_model_response: Callable[[], AbstractContextManager[_ProviderAttempt]] | None = None,
        correlation: TraceCorrelation | None = None, event_emitter: AgentEventEmitter | None = None,
    ) -> None:
        """Bind one exact role invocation and its original resource ceiling."""
        if (pins.role is not program.role or pins.program_id != program.program_id
                or pins.program_digest != program.program_digest or pins.model_profile_id != profile.profile_id
                or pins.model_profile_digest != profile.profile_digest):
            raise ValueError("native agent program or profile identity differs from its invocation pins")
        if (duration_limit_ms is not None and duration_limit_ms <= 0) or model_support_duration_ms < 0:
            raise ValueError("native agent requires a positive execution duration limit")
        self.pins = pins
        self.profile = profile
        self.program = program
        self.budget = budget
        self.lifecycle = lifecycle
        self.duration_limit_ms = duration_limit_ms
        self.model_support_duration_ms = model_support_duration_ms
        self.capture_model_response = capture_model_response
        self.correlation = correlation
        self.event_emitter = event_emitter
        self._issued: set[str] = set()
        self._required_writer: SessionPostgresSaver | None = None
        self._transient_schema_detail: str | None = None
        self._prepared: tuple[ModelTurn, list[BaseMessage], str, int] | None = None
        self._initial_tools: Sequence[BaseTool] = ()
        self._final_schema: type[BaseModel] | None = None

    def bind_request_contract(self, tools: Sequence[BaseTool], final_schema: type[BaseModel],
                              checkpointer: BaseCheckpointSaver[Any] | None) -> None:
        """Bind the tool and response declarations used for the actual request grant."""
        if isinstance(checkpointer, AsyncPostgresSaver) and not isinstance(checkpointer, SessionPostgresSaver):
            raise TypeError("native PostgreSQL agents require the Trader session-aware checkpointer")
        if any(tool.return_direct for tool in tools):
            raise ValueError("native research tools must return through a typed research conclusion")
        self._required_writer = checkpointer if isinstance(checkpointer, SessionPostgresSaver) else None
        self._initial_tools = tuple(tools)
        self._final_schema = final_schema

    async def validate_checkpoint(self, state: Mapping[str, Any]) -> None:
        """Validate live authority and exact saved state before resume or terminal replay."""
        self._validate_identity(state)
        await self._guard(state["role_state"])
        if state.get("structured_response") is not None:
            self.lifecycle.validate_final(state["structured_response"], state["role_state"])

    async def _guard(self, state: PublicState) -> None:
        await self._check_writer()
        await self.lifecycle.guard(state)
        await self._check_writer()

    async def _check_writer(self) -> None:
        if self._required_writer is not None:
            writer = current_session_writer()
            if writer is None or writer.owner is not self._required_writer:
                raise _writer_lost()
        await check_session_writer(self.pins.session_id)

    def _validate_identity(self, state: Mapping[str, Any]) -> None:
        if type(state.get("checkpoint_version")) is not int or state["checkpoint_version"] != NATIVE_CHECKPOINT_VERSION:
            raise ValueError("native agent checkpoint version is unsupported")
        if state.get("pins") != self.pins.model_dump(mode="json"):
            raise ValueError("native agent checkpoint differs from its exact invocation pins")
        bounded_payload(state["role_state"])
        command = validate_pending_command(state)
        repairs = state["schema_repairs_used"]
        if type(repairs) is not int or not 0 <= repairs <= self.program.max_schema_repairs:
            raise ValueError("native agent checkpoint contains an invalid repair count")
        repair_reason = state["schema_repair_reason"]
        if repair_reason is not None and (command is not None or state["failure"] is not None
                or not isinstance(repair_reason, str) or repair_reason not in _SCHEMA_CORRECTIONS):
            raise ValueError("native agent checkpoint contains an invalid schema repair reason")
        if state["failure"] is not None:
            PublicIssue.model_validate(state["failure"])
        final = state.get("structured_response")
        if final is not None:
            if not isinstance(final, BaseModel):
                raise ValueError("native agency checkpoint contains an invalid conclusion type")
            bounded_payload(final.model_dump(mode="json"), max_bytes=32_000)

    def _reserve(self, state: ResearchAgentState, operation: str, requested: BudgetUsage) -> dict[str, Any]:
        if state["budget_reservation"] is not None:
            raise ValueError("native agent cannot replace an unobserved reservation")
        grant = reserve_execution(operation, self.budget, BudgetUsage.model_validate(state["budget_usage"]),
                                  requested, duration_limit_ms=self.duration_limit_ms)
        self._issued.add(grant.reservation_id)
        return {"budget_reservation": grant.model_dump(mode="json"),
                "budget_usage": add_usage(grant.base_usage, grant.allowance).model_dump(mode="json")}

    def _take(self, state: ResearchAgentState, operation: str) -> ExecutionReservation | None:
        grant = ExecutionReservation.model_validate(state["budget_reservation"])
        if grant.operation != operation:
            raise ValueError("native agent reservation belongs to another operation")
        if grant.reservation_id not in self._issued:
            return None
        self._issued.remove(grant.reservation_id)
        return grant

    def _ledger(self, grant: ExecutionReservation) -> BudgetLedger:
        return BudgetLedger(self.budget, grant.base_usage, duration_limit_ms=self.duration_limit_ms)

    @hook_config(can_jump_to=["tools", "end"])
    async def abefore_model(self, state: ResearchAgentState, runtime: Runtime) -> dict[str, Any]:
        """Checkpoint a model allowance or renew an uncertain exact tool command."""
        try:
            self._validate_identity(state)
            if state["failure"] is not None:
                return {"jump_to": "end"}
            await self._check_writer()
            if state["renew"] == "tool":
                command = PendingCommand.model_validate(state["pending_command"])
                command = command.model_copy(update={"recovering": True})
                return {
                    **self._reserve_tool(state, command), "pending_command": command.model_dump(mode="json"),
                    "renew": None, "messages": [RemoveMessage(id=_RENEW_MESSAGE)], "jump_to": "tools",
                }
            if self.lifecycle.prepare_tool is not None or self.lifecycle.prepare_final is not None:
                await self._guard(state["role_state"])
            if self.lifecycle.prepare_final is not None:
                final = self.lifecycle.prepare_final(state["role_state"])
                if final is not None:
                    if self._final_schema is None or not isinstance(final, self._final_schema):
                        raise ValueError("prepared result differs from the bound final response schema")
                    bounded_payload(final.model_dump(mode="json"), max_bytes=32_000)
                    self.lifecycle.validate_final(final, state["role_state"])
                    return {"structured_response": final, "messages": [RemoveMessage(id=REMOVE_ALL_MESSAGES)],
                            "jump_to": "end"}
            if self.lifecycle.prepare_tool is not None:
                prerequisite = self.lifecycle.prepare_tool(state["role_state"])
                if prerequisite is not None:
                    name, arguments = prerequisite
                    ledger = BudgetLedger(self.budget, BudgetUsage.model_validate(state["budget_usage"]),
                                          self.duration_limit_ms)
                    command = self.lifecycle.seal_tool(name, uuid4().hex, arguments, state["role_state"], ledger)
                    return {
                        **self._reserve_tool(state, command),
                        "pending_command": command.model_dump(mode="json"), "renew": None,
                        "messages": [*_start_messages(), AIMessage(content="", tool_calls=[{
                            "name": command.tool_name, "id": command.call_id, "args": {"digest": command.argument_hash},
                        }])], "jump_to": "tools",
                    }
            correction = state["schema_repair_reason"] is not None
            if correction and state["schema_repairs_used"] >= self.program.max_schema_repairs:
                raise PolicyViolation("schema_repair_exhausted", "The native schema correction limit is exhausted.")
            # Preparation can discover scoped MCP tools. Give that read work its
            # own durable time allowance, without reserving an unprepared prompt.
            prepared = self._prepared
            requested_tokens = prepared[3] if prepared is not None else 0
            if requested_tokens > self.budget.max_tokens - BudgetUsage.model_validate(state["budget_usage"]).total_tokens:
                raise PolicyViolation("request_budget_exhausted", "The prepared model request cannot fit the remaining token budget.")
            return {
                **self._reserve(state, "model", BudgetUsage(
                    model_calls=int(prepared is not None), input_tokens=requested_tokens,
                    duration_ms=round(self.profile.timeout_seconds * 1_000) + self.model_support_duration_ms,
                )),
                "renew": None, "jump_to": None,
                "schema_repairs_used": state["schema_repairs_used"] + int(correction and prepared is not None),
                "messages": [] if _completed_pair(state["messages"]) is not None else _start_messages(),
            }
        except SessionWriterLostError:
            raise _writer_lost() from None
        except Exception as exc:
            return {**_failure(exc, "agent_admission_failed", "Research work could not be admitted."),
                    "schema_repair_reason": None, "jump_to": "end"}

    async def awrap_model_call(self, request: ModelRequest, handler: Callable[..., Awaitable[ModelResponse]]) -> ExtendedModelResponse:
        """Consume a current grant and return only a newly projected model response."""
        try:
            self._validate_identity(request.state)
            # ModelRequest exposes only AgentState. This middleware installs
            # ResearchAgentState and verifies its pins before consuming a grant.
            state = cast(ResearchAgentState, request.state)
            grant = self._take(state, "model")
            if grant is None:
                if (state["schema_repair_reason"] is not None
                        and state["budget_reservation"] is not None
                        and state["budget_reservation"]["allowance"]["model_calls"]):
                    return _model_update({
                        "budget_reservation": None, "schema_repair_reason": None,
                        "failure": PublicIssue(code="schema_repair_unobserved", message=(
                            "The previous schema correction was not acknowledged. Its allowance remains charged."
                        )).model_dump(mode="json"),
                    })
                return _model_update({"budget_reservation": None, "renew": "model"})
        except Exception as exc:
            return _model_update({**_failure(exc, "agent_admission_failed", "Model work could not be admitted."),
                                  "schema_repair_reason": None})

        ledger = self._ledger(grant)
        with execution_budget_limit(add_usage(grant.base_usage, grant.allowance)):
            if grant.allowance.model_calls == 0:
                return await self._prepare_model(request, grant, ledger)
            return await self._model_call(request, handler, grant, ledger)

    async def _prepare_model(self, request, grant, ledger) -> ExtendedModelResponse:
        """Prepare transient context under a saved read grant, then checkpoint its model allowance."""
        try:
            await self._guard(request.state["role_state"])
            turn = await self.lifecycle.prepare_model(request.state["role_state"], ledger)
            instruction = turn.system_instruction or self.program.system_instruction
            if turn.instruction:
                instruction = f"{instruction}\n\n{turn.instruction}"
            if reason := request.state["schema_repair_reason"]:
                instruction = f"{instruction}\n\n{_SCHEMA_CORRECTION}{_SCHEMA_CORRECTIONS[reason]}"
                if self._transient_schema_detail is not None:
                    instruction = f"{instruction} {self._transient_schema_detail}"
            messages = _provider_messages(turn, request.messages)
            bound = prepared_request_bound([SystemMessage(instruction), *messages],
                turn.tools if turn.tools is not None else self._initial_tools, self._final_schema,
                response_strategy=self.profile.response_strategy)
            tokens = bound + turn.output_limit(self.profile)
            if turn.max_request_tokens is not None and tokens > turn.max_request_tokens:
                raise PolicyViolation("request_budget_exhausted", "The prepared context exceeds its input and output allowance.")
            self._prepared = (turn, messages, instruction, tokens)
            return _model_update({**_settled(grant, ledger, True), "renew": "model"})
        except SessionWriterLostError:
            raise _writer_lost() from None
        except Exception as exc:
            self._prepared = None
            return _model_update({**_settled(grant, ledger, True),
                **_failure(exc, "agent_preparation_failed", "The model request could not be prepared."),
                "schema_repair_reason": None})

    async def _model_call(self, request, handler, grant, ledger) -> ExtendedModelResponse:
        role_state = request.state["role_state"]
        self._transient_schema_detail = None
        measured: _ProviderUsage | None = None
        started: float | None = None
        accounted = False
        responding = False
        usage: tuple[int, int] | None = None
        call_id = grant.reservation_id
        attempt: _ProviderAttempt | None = None
        try:
            await self._guard(role_state)
            if self._prepared is None:
                raise ValueError("A model grant requires its exact in-process prepared request.")
            turn, messages, instruction, _ = self._prepared
            self._prepared = None
            ledger.ensure_model_call_available()
            model_request = request.override(
                messages=messages, system_message=SystemMessage(instruction),
            )
            if turn.tools is not None:
                model_request = model_request.override(tools=list(turn.tools))
            output_limit = turn.output_limit(self.profile)
            if output_limit < self.profile.max_output_tokens:
                if self.profile.provider == "ollama":
                    model_request = model_request.override(model=model_request.model.model_copy(update={"num_predict": output_limit}))
                else:
                    output_field = "max_completion_tokens" if self.profile.provider == "openai" else "max_tokens"
                    model_request = model_request.override(model_settings={**model_request.model_settings, output_field: output_limit})
            if self.profile.provider == "ollama":
                model_request = model_request.override(model_settings={**model_request.model_settings, "stream": False})
            self._emit_model(AgentEventName.MODEL_CALL_STARTED, call_id,
                reserved_tokens=grant.allowance.total_tokens, output_limit_tokens=output_limit,
                context_breakdown=context_breakdown(prepared_request_body(
                    [SystemMessage(instruction), *messages], model_request.tools, self._final_schema,
                    response_strategy=self.profile.response_strategy)))
            started = perf_counter()
            capture = self.capture_model_response() if self.capture_model_response is not None else nullcontext()
            with capture as attempt, tracing_context(enabled=False), request_token_allowance(
                grant.allowance.total_tokens, output_limit=output_limit,
            ):
                try:
                    async with asyncio.timeout(min(self.profile.timeout_seconds, ledger.remaining_duration_ms / 1_000)):
                        response = await handler(model_request)
                    responding = True
                finally:
                    measured = attempt.response if attempt is not None else None
            ai = _single_native_message(response)
            usage = _model_tokens(measured, ai)
            if usage is not None:
                accounted = True
                _record_model(ledger, usage, started, self.profile)
                if usage[1] > output_limit:
                    raise PolicyViolation("request_budget_exhausted", "The provider exceeded the operation's output limit.")
            self._emit_model(AgentEventName.MODEL_RESPONSE_RECEIVED, call_id)
            await self._guard(role_state)
            result_fields = {**_settled(grant, ledger, accounted), "schema_repair_reason": None}
            result = self._validate_model_result(response, ai, model_request, role_state, result_fields)
            self._emit_model(AgentEventName.MODEL_SCHEMA_ACCEPTED, call_id)
            proposed = len(ai.tool_calls) if response.structured_response is None else 0
            self._emit_model(AgentEventName.ACTION_DOMAIN_ACCEPTED, call_id,
                             proposed_tool_calls=proposed, admitted_tool_calls=int(proposed > 0),
                             omitted_tool_calls=max(0, proposed - 1))
            self._emit_model(AgentEventName.MODEL_CALL_COMPLETED, call_id,
                             **_model_metrics(started, usage, measured))
            return result
        except SessionWriterLostError:
            raise _writer_lost() from None
        except Exception as exc:
            parse_rejected = isinstance(exc, StructuredOutputError)
            account_error: PolicyViolation | None = None
            if not accounted:
                if parse_rejected and isinstance(rejected := getattr(exc, "ai_message", None), AIMessage):
                    usage = _model_tokens(measured, rejected)
                elif measured is not None:
                    usage = (measured.input_tokens, measured.output_tokens)
            if started is not None and usage is not None and not accounted:
                accounted = True
                try:
                    _record_model(ledger, usage, started, self.profile)
                except PolicyViolation as failure:
                    account_error = failure
            provider_replied = responding or parse_rejected
            event_name = AgentEventName.MODEL_SCHEMA_REJECTED if provider_replied else AgentEventName.MODEL_CALL_FAILED
            code = "model_contract_invalid" if provider_replied else "model_call_failed"
            message = "The model could not supply an admissible research choice."
            repair_reason = _schema_repair_reason(exc, request.response_format)
            can_repair = (repair_reason is not None and accounted and account_error is None
                          and request.state["schema_repairs_used"] < self.program.max_schema_repairs)
            guard_error: Exception | None = None
            if can_repair:
                try:
                    await self._guard(role_state)
                except Exception as failure:
                    _propagate_recovery_signal(failure)
                    guard_error = failure
                    can_repair = False
            diagnostic = (exc.feedback if isinstance(exc, _NativeToolSchemaError)
                          else _structured_output_diagnostic(exc, request.response_format))
            if isinstance(exc, DelegationSchemaViolation) and self.event_emitter and self.correlation:
                self.event_emitter.emit(name=AgentEventName.ACTION_DOMAIN_REJECTED,
                    correlation=self.correlation, role=self.pins.role.value, call_id=call_id,
                    fields={"tool_name": "task"}, error=AgentEventError(code=exc.code,
                        category=AgentErrorCategory.DOMAIN_VALIDATION, message=str(exc)))
            public_failure = _failure(exc, code, message)["failure"]
            self._emit_model(event_name, call_id, error=AgentEventError(
                code=public_failure["code"],
                category=AgentErrorCategory.POLICY if isinstance(exc, PolicyViolation) else AgentErrorCategory.MODEL_PROVIDER,
                message=diagnostic or public_failure["message"], retryable=can_repair,
            ), **_model_metrics(started, usage, measured))
            known = accounted or started is None or (attempt is not None and not attempt.submitted)
            settled = _settled(grant, ledger, known)
            if can_repair:
                self._transient_schema_detail = diagnostic
                return _model_update({**settled, "schema_repair_reason": repair_reason})
            return _model_update({**settled, "schema_repair_reason": None,
                                  **_failure(account_error or guard_error or exc, code, message)})

    def _validate_model_result(self, response, ai, request, role_state, settled) -> ExtendedModelResponse:
        public_prose, final = _project_model_output(ai, response.structured_response)
        if any(call["name"].startswith("broker_") for call in ai.tool_calls):
            raise _NativeToolSchemaError("Research agents have no broker authority.", structural=False)
        if any(call["name"] in self.lifecycle.host_only_tools for call in ai.tool_calls):
            raise _NativeToolSchemaError("Only Trader may issue this command.", structural=False)
        provider_final = self.profile.response_strategy == "provider_strategy" and final is not None
        if (not provider_final and final is None
                and not ai.invalid_tool_calls and len(ai.tool_calls) > 1):
            if len(ai.tool_calls) > 8:
                raise ValueError("native tool proposal batch exceeds its bounded allowance")
            offered = {tool.name: tool for tool in request.tools if isinstance(tool, BaseTool)}
            if any(call["name"] not in offered for call in ai.tool_calls):
                raise _unavailable_tool_choice(request.tools)
            for call in ai.tool_calls:
                _validate_tool_arguments(offered[call["name"]], call["args"])
        final_count_invalid = final is not None and len(ai.tool_calls) != int(not provider_final)
        if (self.lifecycle.public_reply and self._final_schema is not None
                and self.profile.response_strategy == "tool_strategy_auto" and not ai.invalid_tool_calls
                and final is None and not ai.tool_calls):
            public_prose = public_prose.strip()
            reply = self.lifecycle.public_reply(public_prose, role_state)
            if reply is not None:
                self.lifecycle.validate_final(reply, role_state)
                return _model_update(settled, final=reply)
            if len(public_prose) > 1500:
                raise _NativeToolSchemaError(
                    "The public answer exceeds 1,500 characters. Give the essential finding, citation and "
                    "next question in a shorter answer. Do not repeat tool calls.", structural=True)
            raise _NativeToolSchemaError(
                f"Plain text was returned without a tool choice. Call {self._final_schema.__name__} "
                "to deliver a public answer, or select one currently offered tool for research work.",
                structural=True,
            )
        if ai.invalid_tool_calls or final_count_invalid or (final is None and not ai.tool_calls):
            raise ValueError("native model output must contain exactly one structured choice")
        if final is not None:
            bounded_payload(final.model_dump(mode="json"), max_bytes=32_000)
            self.lifecycle.validate_final(final, role_state)
            return _model_update(settled, final=final)
        # Only this proposal becomes a pending effect. Others are never queued or
        # persisted: the model must reconsider them after the selected observation.
        native_call = ai.tool_calls[0]
        name = native_call["name"]
        tool = next((item for item in request.tools if isinstance(item, BaseTool) and item.name == name), None)
        if tool is None:
            raise _unavailable_tool_choice(request.tools)
        _validate_tool_arguments(tool, native_call["args"])
        call_id = uuid4().hex
        ledger = BudgetLedger(self.budget, BudgetUsage.model_validate(settled["budget_usage"]), self.duration_limit_ms)
        with execution_budget_limit(BudgetUsage(
            model_calls=self.budget.max_model_calls, tool_calls=self.budget.max_tool_calls,
            input_tokens=self.budget.max_tokens, duration_ms=self.budget.max_duration_seconds * 1_000,
            mutations=self.budget.max_mutations, revisions=self.budget.max_revisions,
        )):
            command = self.lifecycle.seal_tool(name, call_id, native_call["args"], role_state, ledger)
        if command.tool_name != name or command.call_id != call_id or command.recovering:
            raise ValueError("tool seal changed the admitted native command identity")
        command = PendingCommand.model_validate({
            **command.model_dump(mode="json"),
            "model_arguments_match": command.argument_hash == json_payload_hash(native_call["args"]),
        })
        safe = AIMessage(content="", tool_calls=[{
            "name": command.tool_name, "id": command.call_id, "args": {"digest": command.argument_hash},
        }])
        return _model_update({**settled, "pending_command": command.model_dump(mode="json")}, message=safe)

    @hook_config(can_jump_to=["model", "end"])
    async def aafter_model(self, state: ResearchAgentState, runtime: Runtime) -> dict[str, Any] | None:
        """Checkpoint an admitted tool grant before the native tools node can run."""
        if state["failure"] is not None:
            return {"jump_to": "end"}
        if state["renew"] == "model" or state["schema_repair_reason"] is not None:
            return {"jump_to": "model"}
        if state["pending_command"] is None:
            return None
        try:
            await self._check_writer()
            command = PendingCommand.model_validate(state["pending_command"])
            return self._reserve_tool(state, command)
        except SessionWriterLostError:
            raise _writer_lost() from None
        except Exception as exc:
            return {**_failure(exc, "tool_admission_failed", "The tool could not be admitted."), "jump_to": "end"}

    def _reserve_tool(self, state: ResearchAgentState, command: PendingCommand) -> dict[str, Any]:
        requested = self.lifecycle.tool_allowance(command, state["role_state"])
        return self._reserve(state, command.call_id, requested)

    async def awrap_tool_call(self, request: ToolCallRequest, handler: ToolHandler) -> Command:
        """Rehydrate exact approved arguments and commit only typed public observations."""
        state = request.state
        call = request.tool_call
        command: PendingCommand | None = None
        grant: ExecutionReservation | None = None
        ledger: BudgetLedger | None = None
        try:
            self._validate_identity(state)
            command = PendingCommand.model_validate(state["pending_command"])
            if (call["id"] != command.call_id or call["name"] != command.tool_name
                    or call["args"] != {"digest": command.argument_hash}):
                raise ValueError("native tool dispatch does not match the saved command")
            grant = self._take(state, command.call_id)
            if grant is None:
                marker = ToolMessage(content="", tool_call_id=command.call_id, name=command.tool_name, id=_RENEW_MESSAGE)
                return Command(update={"messages": [marker], "budget_reservation": None, "renew": "tool"})
            ledger = self._ledger(grant)
            return await self._execute_tool(request, handler, command, state, grant, ledger)
        except Exception as exc:
            _propagate_recovery_signal(exc)
            if command is None or call["id"] != command.call_id:
                raise RuntimeError("Native tool dispatch failed its exact checkpoint identity check.") from None
            message = ToolMessage(content="", tool_call_id=command.call_id, name=command.tool_name, status="error")
            settled = (_settled(grant, ledger, True) if grant is not None and ledger is not None
                       and isinstance(exc, PolicyViolation) else {"budget_reservation": None})
            return Command(update={
                **_failure(exc, "tool_execution_failed", "The scoped tool could not complete admitted work."),
                **settled, "messages": [message],
            })

    async def _execute_tool(self, request, handler, command, state, grant, ledger) -> Command:
        with execution_budget_limit(add_usage(grant.base_usage, grant.allowance)), tracing_context(enabled=False):
            await self._guard(state["role_state"])
            hydrated = request.override(tool_call={**request.tool_call, "args": command.arguments})
            try:
                outcome = await self.lifecycle.execute_tool(hydrated, handler, command, state["role_state"], ledger)
            except TimeoutError:
                raise NativeEffectUncertain() from None
            await self._guard(outcome.role_state)
        value = bounded_payload(outcome.value, max_bytes=32_000)
        role_state = bounded_payload(outcome.role_state)
        messages: list[BaseMessage] = [RemoveMessage(id=REMOVE_ALL_MESSAGES)]
        if (outcome.ok and outcome.share_interaction and command.model_arguments_match
                and len(json.dumps(command.arguments, separators=(",", ":")).encode()) <= _INTERACTION_ARGUMENT_BYTES
                and value.get("tool_name") == command.tool_name and value.get("call_id") == command.call_id):
            messages = [
                *_start_messages(),
                AIMessage(id=_COMPLETED_MESSAGE, content="", tool_calls=[{
                    "name": command.tool_name, "id": command.call_id, "args": command.arguments,
                }]),
                ToolMessage(content=json.dumps(value, separators=(",", ":")),
                            tool_call_id=command.call_id, name=command.tool_name),
            ]
        return Command(update={**_settled(grant, ledger, True), "messages": messages,
                               "pending_command": None, "role_state": role_state, "jump_to": None})

    def _emit_model(self, name, call_id, *, error=None, **metrics) -> None:
        if self.event_emitter is None or self.correlation is None:
            return
        fields = {"model_provider": self.profile.provider, "model_name": self.profile.model, **metrics}
        self.event_emitter.emit(name=name, correlation=self.correlation, role=self.pins.role.value,
                                call_id=call_id, fields=fields, error=error)


def create_research_agent(
    *, model: BaseChatModel, tools: Sequence[BaseTool], final_schema: type[BaseModel],
    middleware: ResearchAgentMiddleware, checkpointer: BaseCheckpointSaver[Any] | None, name: str | None = None,
) -> CompiledStateGraph:
    """Compile the native asynchronous research loop for one scoped invocation.

    Callers with a saver invoke the graph with ``durability="sync"`` and the
    session writer active. They validate loaded state before a terminal replay.
    """
    middleware.bind_request_contract(tools, final_schema, checkpointer)
    return create_agent(
        model, tools=list(tools), system_prompt=middleware.program.system_instruction,
        response_format=response_format_for(middleware.profile, final_schema),
        middleware=[middleware], checkpointer=checkpointer, name=name,
    )


def _structured_output_diagnostic(error: Exception, strategy: object) -> str | None:
    if not isinstance(error, StructuredOutputValidationError) or not isinstance(strategy, (ProviderStrategy, ToolStrategy)):
        return None
    schema = strategy.schema
    if not isinstance(schema, type) or not issubclass(schema, BaseModel):
        return None
    source = _output_validation_cause(error)
    if not isinstance(source, ValidationError):
        return "Native final schema parsing failed."
    if schema is AuthoringDecision and _misplaced_operator_question(source):
        return "Only ask_operator takes operator_question. Omit it for conclude, or return JSON null."
    return _schema_diagnostic(source, schema, "Native final schema rejected ")


def _output_validation_cause(error: StructuredOutputValidationError) -> BaseException | None:
    source = error.source
    # LangChain's schema adapter wraps the original parser exception in a ValueError.
    return source if isinstance(source, (ValidationError, json.JSONDecodeError)) else source.__cause__


def _misplaced_operator_question(error: ValidationError) -> bool:
    issues = error.errors(include_input=False, include_context=False, include_url=False)
    return (len(issues) == 1 and issues[0]["type"] == "value_error"
            and issues[0]["msg"] == "Value error, operator_question is allowed only for ask_operator")


def _is_structural(error: ValidationError) -> bool:
    issues = error.errors(include_input=False, include_context=False, include_url=False)
    return bool(issues) and all(issue["type"] in _STRUCTURAL_ERROR_TYPES for issue in issues)


def _validate_tool_arguments(tool: BaseTool, arguments: dict[str, Any]) -> None:
    schema = tool.tool_call_schema
    prefix = f"Native tool schema rejected {tool.name}: "
    if isinstance(schema, type) and issubclass(schema, BaseModel):
        try:
            schema.model_validate(arguments, extra="forbid")
        except ValidationError as error:
            if issubclass(schema, AuthoringDelegationChoice) and arguments:
                # Only redundant prose can be corrected here. Mixed or substantive errors
                # keep their field diagnostics and never qualify for this exception.
                issues = error.errors(include_input=False, include_context=False, include_url=False)
                if (len(issues) == 1 and issues[0]["type"] == "extra_forbidden"
                        and issues[0]["loc"] == ("task", "strategy_engineering", "question")
                        and isinstance(arguments["task"]["question"], str)):
                    raise _NativeToolSchemaError(
                        "Omit task.question for Engineering. Trader supplies the accepted brief. "
                        "Resubmit the task using the declared Engineering fields.", structural=True,
                    ) from None
                if (len(issues) == 1 and issues[0]["type"] == "string_too_long"
                        and issues[0]["loc"] == ("task", "quant_methods_agent", "question")):
                    raise _NativeToolSchemaError(
                        "Shorten task.question to one focused Methods question (at most 800 characters). "
                        "Trader supplies the full human request and the selected evidence separately.",
                        structural=True,
                    ) from None
                raise DelegationSchemaViolation(error, arguments) from None
            raise _NativeToolSchemaError(_schema_diagnostic(error, schema, prefix),
                                         structural=_is_structural(error)) from None
    elif isinstance(schema, dict):
        # Resolve local schema references without retrieving schemas over the network.
        validator = Draft202012Validator(schema, registry=Registry())
        details: dict[str, None] = {}
        structural = True
        for issue in validator.iter_errors(arguments):
            if (tool.name == "research_define_component" and schema.get("title") == "NumericalProposal"
                    and tuple(issue.path) in (("history_sessions",), ("horizon_sessions",))
                    and issue.validator in ("minimum", "maximum")):
                field = issue.path[0]
                if len(details) < 4:
                    details.setdefault(
                        f"{field} must be an integer from 1 to 4096. History counts completed input "
                        "sessions. Horizon counts forward sessions. Keep agreed timing or ask for clarification",
                        None,
                    )
                continue
            code = _JSON_SCHEMA_REPAIR_CODES.get(issue.validator)
            if code is None:
                structural = False
                code = issue.validator if issue.validator in _JSON_SCHEMA_TERMINAL_CODES else "validation_error"
            if len(details) < 4:
                for path in _json_schema_error_paths(schema, issue):
                    details.setdefault(_json_schema_requirement(path, code, issue), None)
                    if len(details) == 4:
                        break
        if details:
            raise _NativeToolSchemaError(prefix + ", ".join(details) + ".", structural=structural)


def _json_schema_requirement(path: str, code: str, error: JsonSchemaError) -> str:
    expected_types = {
        "object": "a JSON object with its fields supplied directly",
        "array": "a JSON array", "string": "a string", "integer": "an integer",
        "number": "a number", "boolean": "a boolean", "null": "null",
    }
    if error.validator == "type" and isinstance(error.validator_value, str):
        expected = expected_types.get(error.validator_value)
        if expected is not None:
            return f"{path} must be {expected} ({code})"
    if code == "missing":
        return f"{path} is required (missing)"
    return f"{path} ({code})"


def _json_schema_error_paths(schema: dict[str, Any], error: JsonSchemaError) -> list[str]:
    location = tuple(error.absolute_path)
    if error.validator == "required" and isinstance(error.validator_value, list) and isinstance(error.instance, dict):
        # Only the trusted schema identifies missing fields. Never expose the validator's message or instance.
        missing = [key for key in error.validator_value if key not in error.instance]
        if missing:
            return [schema_field_path(schema, (*location, key)) for key in missing]
    return [schema_field_path(schema, location)]


def _schema_repair_reason(error: Exception, strategy: object) -> SchemaRepairReason | None:
    if isinstance(error, _NativeToolSchemaError):
        return "tool_schema" if error.structural else None
    if not isinstance(error, StructuredOutputValidationError) or not isinstance(strategy, (ProviderStrategy, ToolStrategy)):
        return None
    schema = strategy.schema
    if not isinstance(schema, type) or not issubclass(schema, BaseModel) or error.tool_name != schema.__name__:
        return None
    message = error.ai_message
    if message.invalid_tool_calls:
        return None
    if isinstance(strategy, ToolStrategy):
        if len(message.tool_calls) != 1 or message.tool_calls[0]["name"] != schema.__name__:
            return None
    elif message.tool_calls:
        return None
    source = _output_validation_cause(error)
    if schema is AuthoringDecision and isinstance(source, ValidationError) and _misplaced_operator_question(source):
        return "final_schema"
    if isinstance(source, json.JSONDecodeError) or (isinstance(source, ValidationError) and _is_structural(source)):
        return "final_schema"
    return None


def _schema_diagnostic(error: ValidationError, schema: type[BaseModel], prefix: str) -> str:
    schema_json = schema.model_json_schema()
    details = []
    for issue in error.errors(include_input=False, include_context=False, include_url=False)[:8]:
        issue_type = issue["type"]
        if issue_type == "value_error":
            # Compare only known fixed validator messages, and never emit the original.
            issue_type = _PUBLIC_VALIDATOR_CODES.get(issue["msg"], "value_error")
        elif issue_type not in _PYDANTIC_ERROR_TYPES:
            issue_type = "validation_error"
        path = schema_field_path(schema_json, issue["loc"])
        detail = f"{path} ({issue_type})"
        if detail not in details:
            details.append(detail)
        if len(details) == 4:
            break
    return prefix + ", ".join(details) + "."


def _project_model_output(ai: AIMessage, final: object) -> tuple[str, BaseModel | None]:
    try:
        public_prose = without_inline_deliberation(str(ai.text))
        if final is None:
            for call in ai.tool_calls:
                require_public_payload((call["name"], call["args"]))
            return public_prose, None
        if not isinstance(final, BaseModel):
            raise ValueError("native final response must be a typed public contract")
        # Only the Coordinator's deliberate summary is projected into public
        # prose here. Findings, evidence, code and commands keep exact semantics.
        payload = final.model_dump(mode="json")
        if isinstance(final, CoordinatorDecision):
            summary = without_inline_deliberation(final.summary)
            if summary != final.summary:
                if not summary.strip():
                    raise NonPublicModelOutput
                payload["summary"] = summary.strip()
                final = type(final).model_validate(payload)
        require_public_payload(payload)
        return public_prose, final
    except (NonPublicModelOutput, ValidationError):
        raise PolicyViolation(
            "model_private_output_rejected",
            _PRIVATE_OUTPUT_REJECTION,
        ) from None


def _single_native_message(response: ModelResponse) -> AIMessage:
    messages = [message for message in response.result if isinstance(message, AIMessage)]
    if len(messages) != 1:
        raise ValueError("native model output must contain exactly one response message")
    return messages[0]


def _start_messages() -> list[BaseMessage]:
    return [RemoveMessage(id=REMOVE_ALL_MESSAGES), HumanMessage(_START_MESSAGE)]


def _completed_pair(messages: Sequence[BaseMessage]) -> tuple[AIMessage, ToolMessage] | None:
    if len(messages) == 3:
        _, assistant, result = messages
        if isinstance(assistant, AIMessage) and assistant.id == _COMPLETED_MESSAGE and isinstance(result, ToolMessage):
            return assistant, result
    return None


def _provider_messages(turn: ModelTurn, messages: Sequence[BaseMessage]) -> list[BaseMessage]:
    public = bounded_payload(turn.public_context, persisted=False)
    history: list[BaseMessage] = []
    pair = _completed_pair(messages)
    observations = public.get("observations")
    if pair is not None and isinstance(observations, list):
        assistant, result = pair
        if not isinstance(result.content, str):
            raise ValueError("A completed tool result requires JSON text.")
        retained = json.loads(result.content)
        matches = [
            item for item in observations if isinstance(item, dict) and item.get("call_id") == result.tool_call_id
        ]
        if len(matches) == 1:
            try:
                value = bounded_payload(matches[0], max_bytes=32_000)
                projected = turn.checkpoint_observation(value) if turn.checkpoint_observation is not None else value
            except ValueError:
                # Some live role observations contain excerpts or exceed the tool-message ceiling.
                pass
            else:
                if projected == retained:
                    public["observations"] = [item for item in observations if item is not matches[0]]
                    history = [assistant, result.model_copy(update={"content": json.dumps(value, separators=(",", ":"))})]
    return [HumanMessage(json.dumps(public, separators=(",", ":"))), *history]


def validate_pending_command(state: Mapping[str, Any]) -> PendingCommand | None:
    """Verify the saved command against its scheduler messages and charged grant."""
    usage = BudgetUsage.model_validate(state["budget_usage"])
    pending = state["pending_command"]
    command = PendingCommand.model_validate(pending) if pending is not None else None
    if state["budget_reservation"] is not None:
        grant = ExecutionReservation.model_validate(state["budget_reservation"])
        if add_usage(grant.base_usage, grant.allowance) != usage:
            raise ValueError("native agent checkpoint contains an uncharged allowance")
        if grant.operation != (command.call_id if command else "model"):
            raise ValueError("native agent checkpoint contains an unrelated allowance")
    if state["renew"] not in {None, "model", "tool"}:
        raise ValueError("native agent checkpoint contains an unknown transition")
    if state["renew"] is not None and (state["renew"] == "tool") != (command is not None):
        raise ValueError("native agent recovery transition does not match its pending command")
    _validate_saved_messages(state["messages"], command)
    return command


def _validate_saved_messages(messages: Sequence[BaseMessage], pending: PendingCommand | None) -> None:
    if not messages and pending is None:
        return
    if not messages or not isinstance(messages[0], HumanMessage) or messages[0].content != _START_MESSAGE:
        raise ValueError("native agent checkpoint lacks its scheduler message")
    for message in messages:
        if message.additional_kwargs or message.response_metadata:
            raise ValueError("native agent checkpoint contains unprojected message metadata")
    if len(messages) == 1 and pending is None:
        return
    pair = _completed_pair(messages)
    if len(messages) not in (2, 3) or (pending is None) != (pair is not None):
        raise ValueError("native agent checkpoint contains unrelated tool messages")
    assistant = messages[1]
    if (not isinstance(assistant, AIMessage) or assistant.content != "" or assistant.invalid_tool_calls
            or assistant.usage_metadata is not None or len(assistant.tool_calls) != 1):
        raise ValueError("native agent checkpoint contains unprojected assistant messages")
    call = assistant.tool_calls[0]
    if pending is not None and (assistant.id == _COMPLETED_MESSAGE or
            (call["name"], call["id"], call["args"]) != (
                pending.tool_name, pending.call_id, {"digest": pending.argument_hash},
            )):
        raise ValueError("native agent checkpoint tool message differs from the pending command")
    if len(messages) == 3:
        result = messages[2]
        if (not isinstance(result, ToolMessage) or not isinstance(result.content, str) or result.artifact is not None
                or result.tool_call_id != call["id"] or result.name != call["name"]):
            raise ValueError("native agent checkpoint contains an unmatched tool result")
        if pair is not None:
            bounded_payload(call["args"], max_bytes=_INTERACTION_ARGUMENT_BYTES)
            value = bounded_payload(json.loads(result.content), max_bytes=32_000)
            if (result.status != "success" or value.get("ok") is not True
                    or value.get("call_id") != call["id"] or value.get("tool_name") != call["name"]):
                raise ValueError("native agent checkpoint contains an invalid completed observation")
        elif result.content or (result.id != _RENEW_MESSAGE and result.status != "error"):
            raise ValueError("native agent checkpoint contains an unprojected pending result")


def _model_tokens(usage: _ProviderUsage | None, ai: AIMessage) -> tuple[int, int] | None:
    if usage is not None:
        return usage.input_tokens, usage.output_tokens
    if ai.usage_metadata is not None:
        counts = ai.usage_metadata["input_tokens"], ai.usage_metadata["output_tokens"]
        if all(type(value) is int and value >= 0 for value in counts):
            return counts
    return None


def _model_metrics(started: float | None, usage: tuple[int, int] | None, provider: _ProviderUsage | None) -> dict[str, Any]:
    metrics: dict[str, Any] = {}
    if started is not None:
        metrics["duration_ms"] = _elapsed_ms(started)
    if usage is not None:
        metrics.update(input_tokens=usage[0], output_tokens=usage[1])
    if provider is not None:
        metrics["finish_reason"] = provider.finish_reason
        if provider.cost_usd is not None:
            metrics["cost_usd"] = str(provider.cost_usd)
        if provider.reasoning_tokens is not None:
            metrics["reasoning_tokens"] = provider.reasoning_tokens
    return metrics


def _elapsed_ms(started: float) -> int:
    return max(0, round((perf_counter() - started) * 1_000))


def _record_model(ledger: BudgetLedger, usage: tuple[int, int], started: float, profile: ModelProfile) -> None:
    ledger.record_model_call(input_tokens=usage[0], output_tokens=usage[1], duration_ms=_elapsed_ms(started))
    if usage[1] > profile.max_output_tokens or sum(usage) > profile.context_window_tokens:
        raise PolicyViolation("model_profile_token_limit", "Provider use exceeded the admitted model profile.")


def _settled(grant: ExecutionReservation, ledger: BudgetLedger, known: bool) -> dict[str, Any]:
    usage = ledger.usage if known else add_usage(grant.base_usage, grant.allowance)
    return {"budget_reservation": None, "budget_usage": usage.model_dump(mode="json")}


def _model_update(update: dict[str, Any], *, message: AIMessage | None = None,
                  final: BaseModel | None = None) -> ExtendedModelResponse:
    if message is not None:
        result = [*_start_messages(), message]
    elif update.get("schema_repair_reason") or update.get("renew") == "model":
        result = []
    else:
        result = [RemoveMessage(id=REMOVE_ALL_MESSAGES)]
    return ExtendedModelResponse(ModelResponse(result=result, structured_response=final), Command(update=update))


def _failure(exc: Exception, code: str, message: str) -> dict[str, Any]:
    if isinstance(exc, _NativeToolSchemaError):
        message = exc.feedback
    if isinstance(exc, PolicyViolation) and re.fullmatch(r"[a-z0-9_]{1,100}", exc.code):
        code = exc.code
        message = {
            "request_budget_exhausted": (
                "The complete prepared request and output allowance do not fit the admitted budget. "
                "No provider request was sent; review the context and remaining allowance."
            ),
            "engineering_required_context_exceeded": (
                "Required definition, authority and current evidence do not fit this request. "
                "Review the context allowance; no required meaning was omitted."
            ),
            "methods_required_context_exceeded": (
                "Required definition, authority and current evidence do not fit this request. "
                "Review the context allowance; no required meaning was omitted."
            ),
            "model_private_output_rejected": _PRIVATE_OUTPUT_REJECTION,
            "low_information_loop": "The same tool and arguments were proposed again after the repeat allowance was used.",
            "authoring_selected_kind_changed": "The proposed assignment changed the type of the selected component.",
            "authoring_checked_evidence_required": "Cite the checked implementation and its validation report.",
            "methods_fabricated_operator_rule": "Methods attributed a rule to the researcher without a matching saved answer.",
            "methods_proposal_origin_invalid": "Methods assigned a proposed rule to a different request.",
            "engineering_work_unfinished": "Authorised work remains. Return a checked result or a supported missing decision, capability or observed failure.",
            "component_deadline_unavailable": "The independent check could not start within the remaining tool and work deadlines.",
            "component_deadline_exceeded": "The requested check duration exceeds the human work grant.",
            "component_pin_mismatch": "The requested definition or formal report differs from the versions allowed by this assignment.",
            "component_comparison_unavailable": "Trader could not compare the catalogue candidate with the accepted definition.",
            "component_prerequisite_unavailable": "Trader could not verify the current accepted brief or work permission.",
            "engineering_infrastructure_unavailable": (
                "The isolated code check is unavailable. Restore the runner before resuming the retained candidate; "
                "do not repeat source edits or delegate the same work again."
            ),
            "component_prerequisite_required": (
                "Read the accepted brief with research_get_component_brief and current work authorization "
                "with research_get_component_work before searching the catalogue or constructing code."
            ),
            "authoring_task_reused": (
                "This task has already been dispatched. Review its retained result; do not dispatch the same task again."
            ),
            "definition_review_unavailable": "The packaged definition-review guide is unavailable. Restore the reviewed package before continuing.",
            "definition_review_changed": "The definition-review guide differs from its reviewed identity. Restore the matching package before continuing.",
            "definition_review_forbidden": "This turn does not permit the definition-review guide.",
            "authoring_prerequisite_unchanged": (
                "Engineering already failed a prerequisite for this work in the current turn. "
                "Return its blocker for review; a new task ID cannot retry the same work."
            ),
        }.get(code, message)
        if isinstance(exc, DelegationSchemaViolation):
            message = str(exc)
    details = {}
    if isinstance(exc, PolicyViolation) and exc.details.get("undispatched_role") == "quant_methods_agent":
        details["undispatched_role"] = "quant_methods_agent"
    return {"failure": PublicIssue(code=code, message=message, details=details).model_dump(mode="json")}


def _writer_lost() -> SessionWriterLostError:
    return SessionWriterLostError("Research session writer ownership was lost. Inspect before recovery.")


def _propagate_recovery_signal(error: Exception) -> None:
    # SDK task-group shutdown may wrap a failure already classified by the role.
    pending = [error]
    uncertain = False
    source = False
    while pending:
        current = pending.pop()
        if isinstance(current, SessionWriterLostError):
            raise _writer_lost() from None
        if isinstance(current, NativeEffectUncertain):
            uncertain = True
            source = source or current.requires_source_reconciliation
        if isinstance(current, ExceptionGroup):
            pending.extend(current.exceptions)
    if uncertain:
        raise NativeEffectUncertain(requires_source_reconciliation=source) from None
