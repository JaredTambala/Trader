"""Role-scoped MCP execution and envelope normalization for agent loops."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping, Sequence
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import dataclass, replace
import json
import re
import time
from typing import Any, Literal, cast

from langchain_core.messages import ToolCall, ToolMessage
from langchain_core.tools import BaseTool
from langchain_mcp_adapters.interceptors import MCPToolCallRequest, MCPToolCallResult
from langchain_mcp_adapters.tools import load_mcp_tools
from langgraph.prebuilt import ToolNode
from langgraph.prebuilt.tool_node import ToolCallRequest
from langgraph.runtime import Runtime
from mcp import ClientSession
from mcp.types import CallToolResult

from trader_logging import bind_context
from trader_mcp.catalogue.definitions import COMPONENT_TOOL_NAMES
from trader_mcp.protocol.contracts import SCHEMA_VERSION, SideEffect
from trader_mcp.protocol.diagnostics import diagnostic_context

from trader_research.foundation import (
    json_payload_hash, stable_research_id, parse_research_artifact_uri, research_artifact_uri,
)
from trader_research.governance import DOMAIN_OWNER_BY_ARTIFACT_TYPE

from trader_agents.checkpointing.session_writer import SessionWriterLostError, check_session_writer
from trader_agents.checkpointing.specialist import checkpoint_safe_observation
from trader_agents.contracts.responsibilities import responsibilities_for

from .catalogue import ToolCatalogue, ToolDefinition
from trader_agents.contracts.domain import (
    AgentPhase,
    AgentRole,
    CanonicalEvidenceRef,
    PublicIssue,
    StrategyBuildContract,
    ToolObservation,
)
from trader_agents.contracts.component_engineering import (
    COMPONENT_SUBMISSION_MODEL_FIELDS,
    ComponentEngineeringRequest,
)
from trader_agents.observability.events import (
    AgentErrorCategory,
    AgentEventError,
    AgentEventName,
)
from trader_agents.observability.emitter import AgentEventEmitter
from trader_agents.observability.projections import (
    project_budget_usage,
    project_tool_observation,
)
from .policy import (
    AuthorizedToolCall,
    BudgetLedger,
    PolicyContext,
    PolicyViolation,
    ToolPolicy,
    ToolRequest,
    component_tool_allowed,
)
from .client import McpSessionBinding, _Dispatch, _active_dispatch
from trader_agents.observability.tracing import (
    NoOpTraceSink,
    TraceCorrelation,
    TraceSink,
    correlated_attributes,
)


_STRATEGY_ATTRIBUTED_MUTATIONS = frozenset(
    {
        "research_register_strategy_implementation",
        "research_validate_strategy_implementation",
        "research_register_risk_manager_implementation",
        "research_validate_risk_manager_implementation",
    }
)


@dataclass(frozen=True)
class McpExecutionResult:
    """Authorized call metadata plus its normalized bounded observation."""

    authorized_call: AuthorizedToolCall
    observation: ToolObservation
    duration_ms: int
    message: ToolMessage | None = None


MUTATION_REASON_FIELD = "_trader_mutation_reason"
ToolHandler = Callable[[ToolCallRequest], Awaitable[object]]


class McpDispatchError(RuntimeError):
    """A public tool failure carrying whether the SDK request may have reached the server."""

    def __init__(self, code: str, *, dispatched: bool, side_effect: SideEffect) -> None:
        """Record an error class and the admitted effect's delivery status."""
        super().__init__({
            "mcp_envelope_invalid": "The MCP response violated its public result contract.",
            "mcp_dispatch_unavailable": "The MCP request could not be sent.",
            "mcp_transport_interrupted": "The MCP request did not return a usable response.",
            "mcp_dispatch_budget_exhausted": "The MCP call exhausted its reserved tool allowance.",
        }[code])
        self.code = code
        self.dispatched = dispatched
        self.side_effect = side_effect

    @property
    def uncertain_effect(self) -> bool:
        """State whether a mutation needs reconciliation before any new dispatch."""
        return self.dispatched and self.side_effect is not SideEffect.READ_ONLY


class _InvalidMcpEnvelope(ValueError):
    """A raw result failed the structured MCP envelope validation."""


@dataclass
class _NativeCall:
    """Transient result slot shared by the governed call and its adapter interceptor."""

    admitted: AuthorizedToolCall
    observation: ToolObservation | None = None


_native_call: ContextVar[_NativeCall | None] = ContextVar("trader_mcp_native_call", default=None)


@dataclass(frozen=True)
class RoleTools:
    """Actual native tool descriptors attached to one SDK role connection."""

    binding: McpSessionBinding
    catalogue: ToolCatalogue
    tools: tuple[BaseTool, ...]
    registered_names: frozenset[str]

    def for_context(self, context: PolicyContext) -> tuple[BaseTool, ...]:
        """Return MCP tools visible under the current phase and approved grants."""
        return tuple(
            tool.model_copy(update={
                "args_schema": _native_input_schema(
                    tool.name, cast(Mapping[str, Any], tool.args_schema), context, definition.side_effect,
                ),
            })
            for definition, tool in self._available(context)
        )

    def _available(self, context: PolicyContext) -> tuple[tuple[ToolDefinition, BaseTool], ...]:
        if context.role is not self.binding.role or context.tool_catalogue.catalogue_id != self.catalogue.catalogue_id:
            raise PolicyViolation("mcp_binding_mismatch", "The MCP connection does not match the role or tool catalogue.")
        found = {tool.name: tool for tool in self.tools}
        visible = []
        for definition in self.catalogue.available(
            role=context.role, phase=context.phase, approval_policy=context.session.approval_policy,
        ):
            if not _within_tool_grants(definition, context):
                continue
            tool = found.get(definition.name)
            if tool is None:
                raise PolicyViolation("mcp_tool_not_registered", f"Required MCP tool is absent: {definition.name}.")
            visible.append((definition, tool))
        return tuple(visible)

    def specialist_capabilities(
        self, *, purpose: str, approval_policy: Mapping[str, Any],
    ) -> tuple[dict[str, Any], ...]:
        """Project the current MCP registrations for planning without granting authority."""
        return _specialist_capabilities(self.catalogue, self.registered_names,
                                        purpose=purpose, approval_policy=approval_policy)


async def load_role_tools(
    binding: McpSessionBinding, *, catalogue: ToolCatalogue, ledger: BudgetLedger | None = None,
) -> RoleTools:
    """Discover and convert MCP tools with the maintained adapter on the role's live session."""
    timeout = binding.read_timeout_seconds
    if ledger is not None:
        timeout = min(timeout, ledger.remaining_duration_ms / 1000)
    if timeout <= 0:
        raise PolicyViolation("duration_budget_exhausted", "No time remains for MCP tool discovery.")
    started = time.perf_counter()
    try:
        async with asyncio.timeout(timeout):
            tools = await load_mcp_tools(
                # The pinned adapter uses only the public SDK list_tools and call_tool methods.
                cast(ClientSession, binding),
                server_name=binding.role.value,
                tool_interceptors=[_project_mcp_result],
                handle_tool_errors=False,
            )
    except (TimeoutError, OSError, RuntimeError):
        raise RuntimeError("MCP tool discovery failed or timed out.") from None
    finally:
        if ledger is not None:
            ledger.record_external_duration(_elapsed_ms(started))
    names = frozenset(tool.name for tool in tools)
    if len(names) != len(tools):
        raise RuntimeError("MCP server returned duplicate tool names.")
    allowed = catalogue.names_for_role(binding.role)
    role_tools = tuple(tool for tool in tools if tool.name in allowed)
    if any(not isinstance(tool.args_schema, dict) or tool.args_schema.get("type") != "object" for tool in role_tools):
        raise RuntimeError("MCP server returned an invalid tool argument schema.")
    return RoleTools(binding=binding, catalogue=catalogue, tools=role_tools, registered_names=names)


async def authorize_tool_call(
    request: ToolCallRequest,
    handler: ToolHandler,
    *,
    context: PolicyContext,
    ledger: BudgetLedger,
    correlation: TraceCorrelation,
    role_tools: RoleTools,
    policy: ToolPolicy = ToolPolicy(),
    mutation_reason: str | None = None,
    trace_sink: TraceSink = NoOpTraceSink(),
    event_emitter: AgentEventEmitter | None = None,
) -> McpExecutionResult:
    """Bind, authorize and execute the current native request exactly once through MCP."""
    context = replace(context, usage=ledger.usage)
    call = request.tool_call
    tool_name = call["name"]
    call_id = call.get("id") or ""
    try:
        ledger.ensure_tool_call_available()
        _check_correlation(context, correlation)
        available = {definition.name: tool for definition, tool in role_tools._available(context)}
        tool = available.get(tool_name)
        if tool is None:
            raise PolicyViolation("tool_not_available", "The MCP tool is outside the current phase or grants.")
        proposal = _native_tool_request(call, context=context, mutation_reason=mutation_reason)
        _validate_shallow_arguments(proposal.arguments, cast(Mapping[str, Any], tool.args_schema))
        admitted = policy.authorize(proposal, context)
        # Engineering charges repeats when observing the result. Data charges
        # before dispatch; Methods uses its per-action loop limit without this charge.
        if context.role is AgentRole.STRATEGY_ENGINEERING and context.loop_fingerprints.get(admitted.fingerprint, 0):
            ledger.ensure_revision_available()
        ledger.ensure_tool_call_available(side_effect=admitted.definition.side_effect)
        if tool_name == "research_submit_python_revision":
            requested = proposal.arguments.get("timeout_seconds")
            permitted = min(role_tools.binding.read_timeout_seconds, ledger.remaining_duration_ms / 1000)
            if not isinstance(requested, (int, float)) or isinstance(requested, bool) or requested > permitted:
                raise PolicyViolation("component_deadline_unavailable",
                                      "Source check requires a deadline within remaining transport and delegated time.")
    except PolicyViolation as exc:
        _emit_denial(event_emitter, correlation, context.role, call_id, exc.code)
        raise PolicyViolation(exc.code, f"MCP tool authorization rejected ({exc.code}).") from None
    except (ValueError, TypeError, KeyError):
        _emit_denial(event_emitter, correlation, context.role, call_id, "invalid_tool_arguments")
        raise PolicyViolation("invalid_tool_arguments", "The native MCP arguments violate the tool schema.") from None

    effect = admitted.definition.side_effect
    public_call = _native_call_fields(proposal)
    if event_emitter is not None:
        event_emitter.emit(
            name=AgentEventName.TOOL_POLICY_AUTHORIZED, correlation=correlation, role=context.role.value,
            call_id=proposal.call_id, fields={**public_call, "authorized": True,
                                             "side_effect": effect.value, "fingerprint": admitted.fingerprint},
        )
        event_emitter.emit(
            name=AgentEventName.TOOL_EXECUTION_STARTED, correlation=correlation, role=context.role.value,
            call_id=proposal.call_id, fields={**public_call, "side_effect": effect.value},
        )

    async def fence() -> None:
        await check_session_writer(context.session.session_id)
        ledger.ensure_tool_call_available(side_effect=effect)

    dispatch = _Dispatch(role_tools.binding, tool_name, fence)
    operation = _NativeCall(admitted)
    dispatch_token = _active_dispatch.set(dispatch)
    native_token = _native_call.set(operation)
    started = time.perf_counter()
    message = None
    failure: BaseException | None = None
    try:
        with trace_sink.span(
            f"agent.mcp.{tool_name}", span_type="TOOL",
            attributes=correlated_attributes(correlation, **{
                "trader.tool_name": tool_name, "trader.call_id": proposal.call_id,
                "trader.side_effect": effect.value, **_trace_identity_attributes(proposal.arguments),
            }),
        ):
            timeout = min(role_tools.binding.read_timeout_seconds, ledger.remaining_duration_ms / 1000)
            async with asyncio.timeout(timeout):
                with bind_context(_diagnostic_ids(proposal, correlation), replace=True):
                    message = await handler(request.override(
                        tool=tool, tool_call={**call, "args": proposal.arguments},
                    ))
                await check_session_writer(context.session.session_id)
        if not isinstance(message, ToolMessage) or message.tool_call_id != call_id or operation.observation is None:
            raise _InvalidMcpEnvelope
    except BaseException as exc:
        failure = exc
    finally:
        _native_call.reset(native_token)
        _active_dispatch.reset(dispatch_token)
        duration_ms = _elapsed_ms(started)
        try:
            if dispatch.started:
                ledger.record_tool_call(side_effect=effect, duration_ms=duration_ms)
            else:
                ledger.record_external_duration(duration_ms)
        except PolicyViolation as exc:
            if failure is None:
                failure = exc
    if event_emitter is not None:
        event_emitter.emit(
            name=AgentEventName.BUDGET_UPDATED, correlation=correlation, role=context.role.value,
            call_id=proposal.call_id, fields=project_budget_usage(ledger.usage),
        )
    observation = operation.observation if failure is None else None
    _trace_result(trace_sink, correlation=correlation, proposal=proposal, observation=observation)
    if failure is not None:
        code = _dispatch_failure_code(failure, dispatched=dispatch.started)
        _emit_execution(event_emitter, correlation, context.role, proposal, observation, duration_ms, code=code)
        if isinstance(failure, (SessionWriterLostError, asyncio.CancelledError)) or not isinstance(failure, Exception):
            raise failure
        raise McpDispatchError(code, dispatched=dispatch.started, side_effect=effect) from None
    assert observation is not None and isinstance(message, ToolMessage)
    _emit_execution(event_emitter, correlation, context.role, proposal, observation, duration_ms)
    return McpExecutionResult(admitted, observation, duration_ms, message)


async def invoke_role_tool(
    role_tools: RoleTools,
    *,
    tool_name: str,
    arguments: Mapping[str, Any],
    call_id: str,
    context: PolicyContext,
    ledger: BudgetLedger,
    correlation: TraceCorrelation,
    policy: ToolPolicy = ToolPolicy(),
    mutation_reason: str | None = None,
    trace_sink: TraceSink = NoOpTraceSink(),
    event_emitter: AgentEventEmitter | None = None,
) -> McpExecutionResult:
    """Run one deterministic host command through the same native ToolNode and MCP policy."""
    result: McpExecutionResult | None = None

    async def invoke(request: ToolCallRequest, handler: ToolHandler) -> ToolMessage:
        nonlocal result
        result = await authorize_tool_call(
            request, handler, context=context, ledger=ledger, correlation=correlation,
            role_tools=role_tools, policy=policy, mutation_reason=mutation_reason,
            trace_sink=trace_sink, event_emitter=event_emitter,
        )
        assert result.message is not None
        return result.message

    node = ToolNode(role_tools.tools, awrap_tool_call=invoke, handle_tool_errors=False)
    native_call: ToolCall = {"name": tool_name, "id": call_id, "args": dict(arguments), "type": "tool_call"}
    await node.ainvoke([native_call], runtime=Runtime(context=context))
    if result is None:
        raise RuntimeError("The native tool node returned before its MCP call.")
    return result


def _specialist_capabilities(
    catalogue: ToolCatalogue, registered_names: frozenset[str], *, purpose: str, approval_policy: Mapping[str, Any],
) -> tuple[dict[str, Any], ...]:
    responsibilities = responsibilities_for(purpose)
    groups = []
    for responsibility in responsibilities:
        role = AgentRole(responsibility.role)
        approved = {
            definition.name
            for phase in AgentPhase
            for definition in catalogue.available(
                role=role, phase=phase, approval_policy=approval_policy)
        }
        entries = []
        for definition in catalogue.public_manifest()["tools"]:
            name = definition["name"]
            if definition["role"] != role.value or name == "coding_get_candidate_write_status":
                continue
            if purpose == "component_authoring" and role is AgentRole.STRATEGY_ENGINEERING:
                if not component_tool_allowed(name):
                    continue
            if purpose == "strategy_research" and name in COMPONENT_TOOL_NAMES:
                continue
            entries.append({
                "name": name,
                "description": definition["description"],
                "side_effect": definition["side_effect"],
                "phases": definition["phases"],
                "registered": name in registered_names,
                "approval_key": definition["approval_key"],
                "session_approval_satisfied": name in approved,
            })
        groups.append({**responsibility.to_dict(), "tools": entries})
    return tuple(groups)


def _within_tool_grants(definition: ToolDefinition, context: PolicyContext) -> bool:
    if isinstance(context.build_contract, ComponentEngineeringRequest) and not component_tool_allowed(definition.name):
        return False
    return context.delegation is None or definition.side_effect.value in context.delegation.permitted_side_effects


def _runtime_owned_fields(tool_name: str, context: PolicyContext) -> frozenset[str]:
    fields = {
        "coding_create_workspace": {"attempt_id", "build_contract_id", "candidate_revision"},
        "coding_write_candidate_file": {"operation_id"},
        "data_create_research_snapshot": {"requested_by", "actor"},
        "data_ensure_loaded": {"requested_by", "actor", "operation_id"},
        "research_compare_implementation": {"build_contract", "component_pins"},
    }.get(tool_name, set())
    if tool_name == "coding_write_candidate_file" and context.runtime_state.get("numerical_assignment"):
        fields.add("workspace_id")
    if tool_name in _STRATEGY_ATTRIBUTED_MUTATIONS:
        fields = {"requested_by", "actor"}
    if tool_name == "research_submit_python_revision" and isinstance(context.build_contract, ComponentEngineeringRequest):
        pending = context.runtime_state.get("pending_submission")
        if isinstance(pending, Mapping):
            fields = set(pending) - set(COMPONENT_SUBMISSION_MODEL_FIELDS)
    return frozenset(fields | {"runtime"})


def _native_input_schema(
    tool_name: str, schema: Mapping[str, Any], context: PolicyContext, side_effect: SideEffect,
) -> dict[str, Any]:
    public = _component_model_schema(tool_name, schema, context)
    owned = _runtime_owned_fields(tool_name, context)
    properties = public.setdefault("properties", {})
    for name in owned:
        properties.pop(name, None)
    required = [key for key in public.get("required", ()) if key not in owned]
    if side_effect is not SideEffect.READ_ONLY:
        properties[MUTATION_REASON_FIELD] = {
            "type": "string", "minLength": 1, "maxLength": 600,
            "description": "State the public research reason for this requested effect.",
        }
        required.append(MUTATION_REASON_FIELD)
    if required:
        public["required"] = required
    else:
        public.pop("required", None)
    public["additionalProperties"] = False
    return public


def _native_tool_request(
    call: ToolCall, *, context: PolicyContext, mutation_reason: str | None,
) -> ToolRequest:
    arguments = dict(call["args"])
    named_reason = arguments.pop(MUTATION_REASON_FIELD, None)
    if named_reason is not None:
        if mutation_reason is not None:
            raise PolicyViolation("mutation_reason_ambiguous", "The tool call supplied two mutation reasons.")
        mutation_reason = named_reason
    tool_name = call["name"]
    if _runtime_owned_fields(tool_name, context).intersection(arguments):
        code = {
            "coding_create_workspace": "runtime_owned_workspace_custody",
            "data_create_research_snapshot": "runtime_owned_attribution",
            "research_submit_python_revision": "component_submission_shape",
        }.get(tool_name, "runtime_owned_argument")
        raise PolicyViolation(code, "Trader supplies the MCP tool's custody and attribution fields.")
    _validate_shallow_arguments(arguments, {})
    call_id = call.get("id")
    if not call_id:
        raise ValueError("A native request requires a tool call identity.")
    proposal = ToolRequest(call_id=call_id, tool_name=tool_name, arguments=arguments,
                           mutation_reason=mutation_reason)
    return _bind_native_operation(proposal, context)


def preflight_native_tool(
    name: str, call_id: str, arguments: Mapping[str, Any], context: PolicyContext,
) -> ToolRequest:
    """Validate a current native choice before retaining its public intent."""
    proposal = _native_tool_request({"name": name, "id": call_id, "args": dict(arguments)},
                                    context=context, mutation_reason=None)
    ToolPolicy().authorize(proposal, context)
    return proposal


def _engineering_definitions(context: PolicyContext) -> dict[str, dict[str, Any]]:
    """Resolve model-facing choices to full pins from the trusted assignment and verified brief."""
    assert isinstance(context.build_contract, ComponentEngineeringRequest)
    pins = [context.build_contract.pins.definition_ref.to_dict()]
    if context.runtime_state.get("component_brief_verified"):
        pins.extend(context.runtime_state.get("child_definition_refs", ()))
    return {pin["uri"]: pin for pin in pins}


def _bind_native_operation(proposal: ToolRequest, context: PolicyContext) -> ToolRequest:
    if proposal.tool_name == "research_get_component" and isinstance(context.build_contract, ComponentEngineeringRequest):
        uri = proposal.arguments.get("definition_uri")
        pins = _engineering_definitions(context)
        if set(proposal.arguments) != {"definition_uri"} or not isinstance(uri, str) or uri not in pins:
            raise PolicyViolation("component_pin_mismatch", "Choose the assigned definition or an exact direct child.")
        proposal = proposal.model_copy(update={"arguments": {"definition_ref": pins[uri]}})
    if proposal.tool_name == "coding_create_workspace" and isinstance(context.build_contract, StrategyBuildContract):
        candidate = context.runtime_state.get("candidate_attempt_id")
        if not isinstance(candidate, str) or not candidate:
            raise PolicyViolation("workspace_attempt_required", "Workspace creation requires an admitted candidate attempt.")
        proposal = proposal.model_copy(update={"arguments": {
            **proposal.arguments, "attempt_id": candidate, "build_contract_id": context.build_contract.contract_id,
        }})
    if proposal.tool_name == "research_submit_python_revision" and isinstance(context.build_contract, ComponentEngineeringRequest):
        pending = context.runtime_state.get("pending_submission")
        if not isinstance(pending, Mapping):
            raise PolicyViolation("component_submission_unprepared", "An exact source submission must be prepared before execution.")
        if set(proposal.arguments) != set(COMPONENT_SUBMISSION_MODEL_FIELDS):
            raise PolicyViolation("component_submission_shape", "Source submission requires only its exact model fields.")
        if any(proposal.arguments.get(key) != pending.get(key) for key in COMPONENT_SUBMISSION_MODEL_FIELDS):
            raise PolicyViolation("component_submission_changed", "The requested source submission changed after preparation.")
        proposal = proposal.model_copy(update={"arguments": dict(pending)})
    return _bind_runtime_operation(proposal, context)


def _check_correlation(context: PolicyContext, correlation: TraceCorrelation) -> None:
    if (
        correlation.session_id != context.session.session_id
        or correlation.program_id != context.program_id
        or correlation.model_profile_id != context.session.model_profile_id
        or correlation.tool_catalog_id != context.session.tool_catalog_id
    ):
        raise PolicyViolation("mcp_correlation_mismatch", "The tool correlation does not match this admitted session.")
    record = context.delegation
    if record is not None and (correlation.delegation_id, correlation.attempt_id, correlation.branch_id) != (
        record.delegation_id, record.attempt_id, record.branch_id,
    ):
        raise PolicyViolation("mcp_correlation_mismatch", "The tool correlation does not match this admitted delegation.")


def _diagnostic_ids(proposal: ToolRequest, correlation: TraceCorrelation) -> dict[str, str]:
    identities = {
        "operation_id": proposal.arguments.get("operation_id", proposal.call_id),
        "call_id": proposal.call_id, "session_id": correlation.session_id, "branch_id": correlation.branch_id,
    }
    if correlation.delegation_id is not None:
        identities["delegation_id"] = correlation.delegation_id
    if correlation.attempt_id is not None:
        identities["attempt_id"] = correlation.attempt_id
    return diagnostic_context(identities)


async def _project_mcp_result(
    request: MCPToolCallRequest,
    handler: Callable[[MCPToolCallRequest], Awaitable[MCPToolCallResult]],
) -> ToolMessage:
    operation = _native_call.get()
    runtime = request.runtime
    if operation is None or runtime is None:
        raise RuntimeError("MCP result conversion requires an admitted native tool call.")
    proposal = operation.admitted.proposal
    if request.name != proposal.tool_name or getattr(runtime, "tool_call_id", None) != proposal.call_id:
        raise RuntimeError("MCP conversion has a mismatched request.")
    response = await handler(request)
    try:
        if not isinstance(response, CallToolResult):
            raise _InvalidMcpEnvelope
        structured = response.structuredContent
        if (
            structured is None or structured.get("schema_version") != SCHEMA_VERSION
            or not isinstance(structured.get("ok"), bool) or structured["ok"] is response.isError
            or not isinstance(structured.get("data"), Mapping)
            or not isinstance(structured.get("artifacts"), Mapping)
        ):
            raise _InvalidMcpEnvelope
        observation = _normalize_response(
            {"structuredContent": structured, "isError": response.isError},
            proposal=proposal, definition=operation.admitted.definition, max_observation_bytes=32_000,
        )
    except (ValueError, TypeError, RuntimeError):
        raise _InvalidMcpEnvelope from None
    operation.observation = observation
    public = checkpoint_safe_observation(observation).model_dump(mode="json")
    public["warnings"] = [
        {"code": _public_issue_code(issue.code, "mcp_warning"), "message": "The MCP tool returned a warning."}
        for issue in observation.warnings
    ]
    public["errors"] = [
        {"code": _public_issue_code(issue.code, "mcp_tool_failed"), "message": "The MCP tool reported an application error."}
        for issue in observation.errors
    ]
    return ToolMessage(
        name=proposal.tool_name, tool_call_id=proposal.call_id,
        content=json.dumps(public, separators=(",", ":"), allow_nan=False),
        status="success" if observation.ok else "error",
    )


def _dispatch_failure_code(failure: BaseException, *, dispatched: bool) -> str:
    if isinstance(failure, _InvalidMcpEnvelope):
        return "mcp_envelope_invalid"
    if isinstance(failure, PolicyViolation) and ("budget" in failure.code or "allowance" in failure.code):
        return "mcp_dispatch_budget_exhausted"
    return "mcp_transport_interrupted" if dispatched else "mcp_dispatch_unavailable"


def _public_issue_code(code: str, fallback: str) -> str:
    return code if re.fullmatch(r"[a-z0-9_]{1,100}", code) else fallback


def _native_call_fields(proposal: ToolRequest) -> dict[str, Any]:
    return {"call_id": proposal.call_id, "tool_name": proposal.tool_name,
            "mutation_requested": proposal.mutation_reason is not None}


def _emit_denial(
    emitter: AgentEventEmitter | None, correlation: TraceCorrelation, role: AgentRole,
    call_id: str, code: str,
) -> None:
    if emitter is None:
        return
    identities = diagnostic_context({"call_id": call_id})
    emitter.emit(
        name=AgentEventName.TOOL_POLICY_DENIED, correlation=correlation, role=role.value,
        call_id=identities.get("call_id"), fields={"authorized": False, "denial_code": code},
        error=AgentEventError(code=code, category=AgentErrorCategory.POLICY,
                              message="A native MCP tool call crossed its current policy boundary."),
    )


def _emit_execution(
    emitter: AgentEventEmitter | None, correlation: TraceCorrelation, role: AgentRole,
    proposal: ToolRequest, observation: ToolObservation | None, duration_ms: int, *, code: str | None = None,
) -> None:
    if emitter is None:
        return
    ok = observation is not None and observation.ok
    fields = _native_call_fields(proposal) if observation is None else project_tool_observation(observation)
    error = None if ok else AgentEventError(
        code=code or "mcp_application_failed",
        category=(AgentErrorCategory.MCP_TRANSPORT if code == "mcp_transport_interrupted"
                  else AgentErrorCategory.MCP_APPLICATION),
        message="The MCP tool did not return a successful public observation.",
    )
    emitter.emit(
        name=AgentEventName.TOOL_EXECUTION_COMPLETED if ok else AgentEventName.TOOL_EXECUTION_FAILED,
        correlation=correlation, role=role.value, call_id=proposal.call_id,
        fields={**fields, "duration_ms": duration_ms}, error=error,
    )


def _elapsed_ms(started: float) -> int:
    return max(0, round((time.perf_counter() - started) * 1000))


def _component_model_schema(tool_name: str, input_schema: Mapping[str, Any], context: PolicyContext) -> dict[str, Any]:
    """Narrow component fields against verified brief facts."""
    schema = deepcopy(dict(input_schema))
    if tool_name == "research_get_component" and isinstance(context.build_contract, ComponentEngineeringRequest):
        return {"type": "object", "properties": {"definition_uri": {
            "type": "string", "enum": list(_engineering_definitions(context)),
            "description": "Choose the assigned definition or one of its directly referenced input signals.",
        }}, "required": ["definition_uri"], "additionalProperties": False}
    if tool_name == "research_define_component" and context.role is AgentRole.QUANTITATIVE_METHODS:
        definition = schema["properties"]["definition"]
        definition["properties"].pop("evidence_notes")
        definition["properties"].pop("book_links", None)
        definition["properties"]["field_origins"]["description"] = (
            "Attribute material fields except host_attributed_fields. Omit the host-attributed keys; "
            "Trader supplies their verified source attribution. For remaining fields use only "
            "operator_specified or trader_proposed with the reference supplied in definition_origin_policy."
        )
        origin = definition["properties"]["field_origins"]["additionalProperties"]
        origin["description"] = "One operator-specified or Trader-proposed field attribution."
        origin["properties"]["origin"]["enum"] = ["operator_specified", "trader_proposed"]

    if (tool_name == "research_submit_python_revision"
            and isinstance(context.build_contract, ComponentEngineeringRequest)):
        return {
            "type": "object",
            "properties": {
                name: schema["properties"][name]
                for name in COMPONENT_SUBMISSION_MODEL_FIELDS
            },
            "required": list(COMPONENT_SUBMISSION_MODEL_FIELDS),
            "additionalProperties": False,
        }
    if (tool_name == "research_search_implementations"
            and isinstance(context.build_contract, ComponentEngineeringRequest)
            and context.runtime_state.get("component_brief_verified")):
        kind = context.runtime_state["component_kind"]
        schema.setdefault("properties", {})["implementation_kinds"] = {
            "type": "array", "items": {"type": "string"}, "const": [kind],
            "description": "Required canonical component kind; other query filters may change within this scope.",
        }
        schema["required"] = list(dict.fromkeys([*schema.get("required", []), "implementation_kinds"]))
    return schema


def _bind_runtime_operation(
    proposal: ToolRequest,
    context: PolicyContext,
) -> ToolRequest:
    """Bind trusted contract and mutation identities before authorization.

    The model chooses which implementation to compare and whether and what to
    mutate. Runtime code supplies the exact approved comparison requirements
    and operation identity, so the model cannot weaken the build contract or
    choose replay identity.
    """
    bound_arguments = dict(proposal.arguments)
    changed = False
    if proposal.tool_name == "coding_write_candidate_file" and context.runtime_state.get("numerical_assignment"):
        workspace_id = context.runtime_state.get("workspace_id")
        if not workspace_id or context.runtime_state.get("workspace_destroyed"):
            raise PolicyViolation("component_workspace_required", "A current authorized workspace is required to write source.")
        bound_arguments["workspace_id"] = workspace_id
        changed = True
    if (proposal.tool_name == "coding_create_workspace"
            and isinstance(context.build_contract, ComponentEngineeringRequest)):
        if {"attempt_id", "build_contract_id", "candidate_revision"}.intersection(bound_arguments):
            raise PolicyViolation("runtime_owned_workspace_custody",
                "component workspace custody is supplied by Trader, not tool arguments")
        if context.delegation is None:
            raise ValueError("component workspace requires an exact delegation")
        bound_arguments.update(attempt_id=context.delegation.attempt_id,
                               build_contract_id=context.build_contract.contract_id,
                               candidate_revision=context.runtime_state.get("repair_count", 0))
        changed = True
    if proposal.tool_name == "data_create_research_snapshot":
        if {"requested_by", "actor"}.intersection(bound_arguments):
            raise PolicyViolation(
                "runtime_owned_attribution",
                "Data snapshot attribution is supplied by Trader, not tool arguments",
            )
        bound_arguments.update(
            requested_by=context.session.session_id,
            actor="Data Research Agent",
        )
        changed = True
    if proposal.tool_name == "research_compare_implementation":
        contract = context.build_contract
        if contract is None:
            raise ValueError("implementation comparison requires a build contract")
        if isinstance(contract, ComponentEngineeringRequest):
            bound_arguments.pop("build_contract", None)
            bound_arguments["component_pins"] = contract.pins.model_dump(mode="json")
        else:
            bound_arguments["build_contract"] = _comparison_contract(contract)
        changed = True
    if proposal.tool_name in _STRATEGY_ATTRIBUTED_MUTATIONS:
        bound_arguments.update(
            {
                "requested_by": context.session.session_id,
                "actor": "Strategy Engineering Agent",
            }
        )
        changed = True
    if _requires_runtime_operation(proposal):
        delegation = context.delegation
        if delegation is None:
            raise ValueError("runtime-bound operation requires a delegation")
        bound_arguments["operation_id"] = _operation_id(proposal, context)
        if proposal.tool_name == "data_ensure_loaded":
            bound_arguments.update(
                {
                    "requested_by": context.session.session_id,
                    "actor": "Data Research Agent",
                }
            )
        changed = True
    if not changed:
        return proposal
    return proposal.model_copy(update={"arguments": bound_arguments})


def _operation_id(proposal: ToolRequest, context: PolicyContext) -> str:
    retained = context.runtime_state.get("tool_operation_id")
    if retained is not None:
        if not isinstance(retained, str) or not diagnostic_context({"operation_id": retained}):
            raise ValueError("runtime-bound operation requires a valid retained identity")
        return retained
    sequence = context.runtime_state.get("step_sequence")
    if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence <= 0:
        raise ValueError("runtime-bound operation requires a positive step sequence")
    delegation = context.delegation
    assert delegation is not None
    return stable_research_id("agent_tool_operation", {
        "session_id": context.session.session_id,
        "delegation_id": delegation.delegation_id,
        "attempt_id": delegation.attempt_id,
        "step_sequence": sequence,
        "tool_name": proposal.tool_name,
    })


def _comparison_contract(contract: StrategyBuildContract) -> dict[str, Any]:
    """Project exact approved requirements into the catalogue comparison shape."""
    parameters = {
        item.name: {
            "type": item.value_type,
            "default": item.default,
            **({"minimum": item.minimum} if item.minimum is not None else {}),
            **({"maximum": item.maximum} if item.maximum is not None else {}),
        }
        for item in contract.parameters
    }
    return {
        "implementation_kind": contract.implementation_kind,
        "runtime_contract": contract.runtime_interface,
        "portfolio_mode": contract.portfolio_mode,
        "required_capabilities": list(contract.required_capabilities),
        "parameters": parameters,
    }


def _requires_runtime_operation(proposal: ToolRequest) -> bool:
    """Return whether one proposal performs a runtime-bound local mutation."""
    if proposal.tool_name == "coding_write_candidate_file":
        return True
    if proposal.tool_name != "data_ensure_loaded":
        return False
    mode = str(proposal.arguments.get("mode") or "").strip().lower()
    dry_run = proposal.arguments.get("dry_run", True)
    return mode == "sample" or (mode == "backfill" and dry_run is False)


def _trace_identity_attributes(
    arguments: Mapping[str, Any],
) -> dict[str, Any]:
    """Project only allowlisted public lineage values into trace attributes."""
    allowed = (
        "acquisition_plan_id",
        "artifact_ref",
        "attempt_id",
        "build_contract_id",
        "candidate_attempt_id",
        "candidate_package_id",
        "implementation_ref",
        "operation_id",
        "workspace_id",
    )
    projected = {
        f"trader.argument.{key}": arguments[key]
        for key in allowed
        if isinstance(arguments.get(key), (str, int, float, bool))
    }
    receipt = arguments.get("receipt")
    if isinstance(receipt, Mapping):
        receipt_id = receipt.get("receipt_id")
        if isinstance(receipt_id, str) and receipt_id:
            projected["trader.argument.receipt_id"] = receipt_id
    scope_keys = (
        "asset_class",
        "build_contract_id",
        "end",
        "fields",
        "implementation_kinds",
        "query",
        "start",
        "symbols",
        "timeframe",
    )
    scope = {key: arguments[key] for key in scope_keys if key in arguments}
    if scope:
        projected["trader.argument.scope_digest"] = json_payload_hash(scope)
    return projected


def _trace_result(
    trace_sink: TraceSink,
    *,
    correlation: TraceCorrelation,
    proposal: ToolRequest,
    observation: ToolObservation | None,
) -> None:
    """Emit one terminal result span for every authorized MCP dispatch.

    A missing observation means execution ended at the transport boundary. The
    span records only a fixed public error class; canonical journals remain the
    authority for whether a provider mutation was accepted before its response
    was lost.
    """
    evidence_refs = observation.evidence_refs if observation is not None else ()
    error_codes = (
        sorted(item.code for item in observation.errors)
        if observation is not None
        else ["mcp_transport_interrupted"]
    )
    with trace_sink.span(
        f"agent.mcp_result.{proposal.tool_name}",
        span_type="CHAIN",
        attributes=correlated_attributes(
            correlation,
            **{
                "trader.tool_name": proposal.tool_name,
                "trader.call_id": proposal.call_id,
                "trader.result_ok": (
                    observation.ok if observation is not None else False
                ),
                "trader.evidence_count": len(evidence_refs),
                "trader.evidence_types": sorted(
                    item.artifact_type for item in evidence_refs
                ),
                "trader.evidence_refs": sorted(item.uri for item in evidence_refs),
                "trader.error_codes": error_codes,
                **_trace_identity_attributes(proposal.arguments),
            },
        ),
    ):
        pass


def _normalize_response(
    response: Mapping[str, Any],
    *,
    proposal: ToolRequest,
    definition: ToolDefinition,
    max_observation_bytes: int,
) -> ToolObservation:
    """Validate one MCP envelope and project bounded model-visible evidence."""
    structured = response.get("structuredContent")
    if not isinstance(structured, Mapping):
        raise RuntimeError(f"{proposal.tool_name} returned no structured MCP envelope")
    command = str(structured.get("command") or "")
    owner = str(structured.get("agent_owner") or "")
    side_effect = str(structured.get("side_effect") or "")
    if command != proposal.tool_name:
        raise RuntimeError("MCP envelope command does not match authorized tool")
    if owner != definition.expected_owner:
        raise RuntimeError("MCP envelope agent_owner does not match role catalogue")
    if side_effect != definition.side_effect.value:
        raise RuntimeError("MCP envelope side_effect does not match role catalogue")
    transport_error = bool(response.get("isError"))
    ok = structured.get("ok") is True and not transport_error
    errors = _issues(structured.get("errors"), default_code="mcp_tool_failed")
    if not ok and not errors:
        errors = (
            PublicIssue(
                code="mcp_tool_failed",
                message=f"{proposal.tool_name} returned a failed MCP envelope",
            ),
        )
    data = structured.get("data")
    summary = dict(data) if isinstance(data, Mapping) else {}
    _validate_observation_size(summary, max_observation_bytes)
    return ToolObservation(
        call_id=proposal.call_id,
        tool_name=proposal.tool_name,
        ok=ok,
        command=command,
        agent_owner=owner,
        side_effect=_research_side_effect(definition),
        summary=summary,
        evidence_refs=list(_evidence_refs(structured.get("artifacts"))),
        warnings=list(_issues(structured.get("warnings"), default_code="mcp_warning")),
        errors=list(errors),
    )


def _evidence_refs(value: object) -> tuple[CanonicalEvidenceRef, ...]:
    """Normalize canonical refs from the public MCP artifact contract.

    Canonical application results use ``ArtifactReference`` values. The URI
    determines identity, the authoritative registry determines ownership, and
    the complete payload digest pins content. Source-code or input hashes are
    separate payload fields and cannot substitute for an artifact content pin.

    Args:
        value: Labelled artifact mapping from one structured MCP envelope.

    Returns:
        Strict canonical evidence references for Postgres-backed artifacts.

    Raises:
        RuntimeError: If a canonical URI, registry owner or payload pin is invalid.
    """
    if not isinstance(value, Mapping):
        return ()
    references = []
    for raw in value.values():
        candidates: Sequence[object]
        if isinstance(raw, Sequence) and not isinstance(raw, (str, bytes, Mapping)):
            candidates = raw
        else:
            candidates = (raw,)
        for candidate in candidates:
            if not isinstance(candidate, Mapping):
                continue
            uri = str(candidate.get("uri") or "")
            if not uri.startswith("research://postgres/"):
                continue
            metadata = candidate.get("metadata")
            metadata_mapping = metadata if isinstance(metadata, Mapping) else {}
            artifact_type = str(candidate.get("artifact_type") or "").strip()
            uri_type, artifact_id = parse_research_artifact_uri(uri)
            domain_owner = DOMAIN_OWNER_BY_ARTIFACT_TYPE.get(artifact_type)
            if (not domain_owner or uri_type != artifact_type
                    or uri != research_artifact_uri(uri_type, artifact_id)):
                raise RuntimeError("canonical MCP artifact reference has an invalid identity or owner")
            if (("id" in metadata_mapping and metadata_mapping["id"] != artifact_id)
                    or ("domain_owner" in metadata_mapping and metadata_mapping["domain_owner"] != domain_owner)):
                raise RuntimeError("canonical MCP artifact metadata contradicts its URI or registry owner")
            digest = metadata_mapping.get("payload_sha256")
            if not isinstance(digest, str) or len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
                raise RuntimeError("canonical MCP artifact reference requires a complete payload digest")
            references.append(
                CanonicalEvidenceRef(
                    artifact_type=artifact_type,
                    artifact_id=artifact_id,
                    domain_owner=domain_owner,
                    uri=uri,
                    payload_sha256=digest,
                )
            )
    return tuple(references)


def _issues(value: object, *, default_code: str) -> tuple[PublicIssue, ...]:
    """Normalize string or mapping issues at the MCP boundary."""
    if value is None:
        return ()
    raw_items: Sequence[object]
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, Mapping)):
        raw_items = value
    else:
        raw_items = (value,)
    issues = []
    for item in raw_items[:16]:
        if isinstance(item, Mapping):
            details = item.get("details")
            issues.append(
                PublicIssue(
                    code=str(item.get("code") or default_code),
                    message=str(item.get("message") or "MCP operation issue"),
                    details=dict(details) if isinstance(details, Mapping) else {},
                )
            )
        else:
            issues.append(PublicIssue(code=default_code, message=str(item)))
    return tuple(issues)


def _validate_observation_size(
    summary: Mapping[str, Any],
    max_observation_bytes: int,
) -> None:
    """Reject unbounded model context rather than silently truncating evidence."""
    try:
        encoded = json.dumps(
            dict(summary),
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise RuntimeError("MCP data must be JSON-native") from exc
    if len(encoded) > max_observation_bytes:
        raise RuntimeError(
            f"MCP observation is {len(encoded)} bytes; limit is {max_observation_bytes}"
        )


def _validate_shallow_arguments(
    arguments: Mapping[str, Any],
    schema: Mapping[str, Any],
) -> None:
    """Validate required/unknown top-level fields before MCP transport."""
    if schema.get("type") not in {None, "object"}:
        raise RuntimeError("MCP input schema is not an object")
    required = schema.get("required")
    if isinstance(required, Sequence) and not isinstance(required, (str, bytes)):
        missing = [str(key) for key in required if key not in arguments]
        if missing:
            raise ValueError("missing required MCP arguments: " + ", ".join(missing))
    properties = schema.get("properties")
    if schema.get("additionalProperties") is False and isinstance(properties, Mapping):
        unknown = set(arguments) - set(properties)
        if unknown:
            raise ValueError("unknown MCP arguments: " + ", ".join(sorted(unknown)))
    try:
        encoded = json.dumps(
            dict(arguments),
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError("MCP arguments must be JSON-native") from exc
    if len(encoded) > 64_000:
        raise ValueError("MCP arguments exceed the 64000-byte limit")


def _research_side_effect(
    definition: ToolDefinition,
) -> Literal["read_only", "local_mutating", "external_research_mutating"]:
    """Narrow code-owned side effects to the public research-only contract."""
    value = definition.side_effect.value
    if value == "read_only":
        return "read_only"
    if value == "local_mutating":
        return "local_mutating"
    if value == "external_research_mutating":
        return "external_research_mutating"
    raise RuntimeError(f"unsafe side effect entered the agent catalogue: {value}")
