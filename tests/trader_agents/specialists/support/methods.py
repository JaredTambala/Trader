"""Real scoped Methods services with an explicitly scripted public-model client.

The MCP SDK, policies, immutable semantic records and formal cases are real.
Only the language-model responses and injected process failure are controlled;
this support makes no claim about local-model judgment or qualified execution.
"""

from contextlib import asynccontextmanager
from dataclasses import replace

from mcp.shared.memory import create_connected_server_and_client_session

from trader_agents import (
    AgentRole, build_delegation,
    development_model_profiles, first_slice_programs, first_slice_tool_catalogue,
)
from trader_agents.contracts.domain import CanonicalEvidenceRef
from trader_agents.contracts.methods import (
    MethodsAuthority, MethodsInterface, MethodsLimits, MethodsRequest, ComponentResearchEntry,
)
from trader_agents.mcp.client import McpSessionBinding
from trader_agents.mcp.runtime import MUTATION_REASON_FIELD
from trader_agents.specialists.quantitative_methods import QuantitativeMethodsAgent
from trader_agents.specialists.methods_policy import METHODS_TOOLS
from trader_mcp.catalogue.policy import load_local_environment
from trader_mcp.protocol.authoring import AuthoringToolContext
from trader_mcp.protocol.contracts import SideEffect
from trader_mcp.runtime.composition import build_authoring_service_provider
from trader_mcp.runtime.server import create_server
from trader_research.governance import DOMAIN_OWNER_BY_ARTIFACT_TYPE
from trader_research.infrastructure.conversations import InMemoryConversationStore
from tests.trader_agents.support.native_model import ScriptedChatModel, native_final, native_tool_call
from tests.trader_agents.support.runtime_contracts import _session, _task
from tests.trader_research.governance.support.component_decisions import context as canonical_context, OWNER, SCOPE


def evidence(pin):
    """Copy exact actual service pins into the canonical Agent evidence value."""
    return CanonicalEvidenceRef(artifact_type=pin["artifact_type"], artifact_id=pin["uri"].rsplit("/", 1)[-1],
        domain_owner=DOMAIN_OWNER_BY_ARTIFACT_TYPE[pin["artifact_type"]], uri=pin["uri"],
        payload_sha256=pin["metadata"]["payload_sha256"])


class ActualMethodsMcp:
    """Observe calls at the real initialized MCP connection's receive boundary."""

    read_timeout_seconds = 60.0

    def __init__(self, server):
        self.server, self.calls, self.results, self.discoveries = server, [], [], []
        self.after_call = None

    @asynccontextmanager
    async def open(self):
        """Use actual SDK streams while allowing the fixture to drop an acknowledged response."""
        failure = None
        async with create_connected_server_and_client_session(self.server) as session:
            try:
                yield McpSessionBinding(_RecordedSession(session, self), AgentRole.QUANTITATIVE_METHODS,
                                        self.read_timeout_seconds)
            except BaseException as exc:
                # Close the real SDK stream normally before exposing the exact
                # simulated process exception to the graph recovery test.
                failure = exc
        if failure is not None:
            raise failure


class _RecordedSession:
    def __init__(self, session, record):
        self.session, self.record = session, record

    async def list_tools(self, *args, **kwargs):
        self.record.discoveries.append(True)
        return await self.session.list_tools(*args, **kwargs)

    async def call_tool(self, name, arguments, **kwargs):
        self.record.calls.append((name, arguments))
        result = await self.session.call_tool(name, arguments, **kwargs)
        self.record.results.append(result.structuredContent)
        if self.record.after_call is not None:
            self.record.after_call(name)
        return result


def setup(*, accepted=False, definition_work=True, working_selected=True):
    """Compose real services and a precisely scoped original-rule delegation."""
    canonical = canonical_context()
    receipt = None
    if accepted:
        from tests.trader_research.governance.support.component_decisions import command
        receipt = canonical["human"].decide(canonical["working_id"], command(canonical, "accept_meaning",
            formal_report_ref=canonical["formal"]))
    catalogue = first_slice_tool_catalogue()
    program = first_slice_programs().for_role(AgentRole.QUANTITATIVE_METHODS)
    session = replace(_session(max_tokens=96_000), model_profile_id=program.model_profile_id, purpose="component_authoring",
        operator_id=OWNER, implementation_specification=None, implementation_ref=None, scope_envelope={},
        approval_policy={"component_definition_work": "approved"})
    inputs = [evidence(canonical["definition"].to_dict()), evidence(canonical["formal"].to_dict())] if accepted else []
    delegation = build_delegation(session_id=session.session_id, branch_id="methods-original-rule",
        task=_task("methods", "quant_methods_agent", work_kind="define", mutation_requested=True),
        required_input_refs=inputs, permitted_side_effects=["read_only", "local_mutating"],
        reserved_model_calls=12, reserved_tool_calls=24, reserved_tokens=session.budget.max_tokens,
        reserved_duration_ms=600_000, reserved_mutations=24, reserved_revisions=2, attempt=1)
    formal = canonical["methods"].validate(canonical["definition"])
    working_id = canonical["working_id"] if working_selected else None
    request = MethodsRequest(delegation=delegation, working_revision=1 if accepted else 0,
        component_kind="signal", purpose="Define an original momentum rule; make material choices explicit.",
        entry=ComponentResearchEntry(public_event_id="turn-idea", unresolved_fields=("parameters.lookback_sessions",)),
        interface_contract=MethodsInterface(input_kind="session_total_return_index", output_kind="signed_score_snapshot",
            validator_sha256=formal.data["formal_report"]["validator_sha256"]),
        authority=MethodsAuthority(requested_by=OWNER, scope_id=SCOPE, conversation_id="conversation-methods",
            working_id=working_id, definition_work_authorized=definition_work,
            meaning_receipt_id=receipt.receipt_id if receipt else None),
        budget=MethodsLimits(max_duration_seconds=120, max_revisions=2, max_artifact_bytes=16_000))
    trusted = AuthoringToolContext(requested_by=OWNER, scope_id=SCOPE, actor="agent:methods-test",
        role="quant_methods_agent", conversation_id=request.authority.conversation_id, attempt_id=delegation.attempt_id,
        delegation_id=delegation.delegation_id, capabilities=METHODS_TOOLS,
        effects=frozenset({SideEffect.READ_ONLY, SideEffect.LOCAL_MUTATING}), working_id=working_id)
    provider = build_authoring_service_provider(artifact_store_provider=lambda: canonical["artifacts"],
        component_decision_store=canonical["store"], conversation_store=InMemoryConversationStore())
    server = create_server(load_local_environment("env.template"),
        research_artifact_store_provider=lambda: canonical["artifacts"], authoring_context_provider=lambda: trusted,
        authoring_service_provider=provider)
    return canonical, catalogue, session, request, ActualMethodsMcp(server)


def ask(question):
    """Return one native structured question, with attribution supplied by the host."""
    return native_final("MethodsFinal", {"question": question})


def call(name, arguments=None):
    """Choose an actual native operation, with mutation justification when required."""
    payload = dict(arguments or {})
    if name in {"research_define_component", "research_validate_component"}:
        payload[MUTATION_REASON_FIELD] = "Retain the bounded original proposal and independent validation."
    return native_tool_call(name, payload, call_id=f"scripted-{name}")


def result(*, status="partial"):
    """Conclude with pins returned by the actual MCP operations in this invocation."""
    return lambda invocation: native_final("MethodsFinal", {"conclusion": {
        "status": status, "answered_questions": ["The original rule has independent formal evidence."],
        "findings": ["Human acceptance and implementation authority remain separate."],
        "evidence_refs": invocation.public_context["evidence_refs"],
    }})


def proposal(request, **changes):
    """Create a fully labelled proposed fixture without inventing operator decisions."""
    from tests.trader_research.methodology.component_fixtures import definition_payload
    value = definition_payload("signal" if request.component_kind == "signal" else "allocation", **changes)
    value["field_origins"] = {key: {"origin": "trader_proposed", "reference": request.request_id}
                              for key in value["field_origins"]}
    return value


def observed(public, kind):
    """Resolve only a reference actually returned by the preceding tool execution."""
    ref = next(item for item in reversed(public["evidence_refs"]) if item["artifact_type"] == kind)
    return {"artifact_type": ref["artifact_type"], "path": None, "uri": ref["uri"],
            "metadata": {"payload_sha256": ref["payload_sha256"]}}


def authoring(request, **changes):
    """Choose actual definition, validator and brief tools over the native binding."""
    return [
        call("research_define_component", {"definition": proposal(request, **changes)}),
        lambda invocation: call("research_validate_component", {
            "definition_ref": observed(invocation.public_context, "component_definition"),
        }),
        lambda invocation: call("research_get_component_brief", {
            "definition_ref": observed(invocation.public_context, "component_definition"),
            "formal_report_ref": observed(invocation.public_context, "component_formal_report"),
        }),
    ]


async def run(context, responses, *, guard=None, checkpointer=None):
    """Use native model messages and an actual authoring SDK connection."""
    _, catalogue, session, request, transport = context

    async def current(_):
        return None

    program = first_slice_programs().for_role(AgentRole.QUANTITATIVE_METHODS)
    profile = development_model_profiles().get(program.model_profile_id)
    script = ScriptedChatModel(steps=list(responses), model_name=profile.model)
    async with transport.open() as binding:
        agent = QuantitativeMethodsAgent(script, binding, catalogue, guard or current)
        outcome = await agent.run(session=session, request=request, program=program, profile=profile, checkpointer=checkpointer)
    return outcome, script
