"""Real scoped Methods services with an explicitly scripted public-model client.

The MCP SDK, policies, immutable semantic records and formal cases are real.
Only the language-model responses and injected process failure are controlled;
this support makes no claim about local-model judgment or qualified execution.
"""

from dataclasses import replace
import json

from trader_agents import (
    AgentRole, McpToolDescription, StructuredModelRunner, build_delegation,
    development_model_profiles, first_slice_programs, first_slice_tool_catalogue,
)
from trader_agents.contracts.domain import CanonicalEvidenceRef
from trader_agents.contracts.methods import (
    MethodsAuthority, MethodsInterface, MethodsLimits, MethodsRequest, OperatorDefinedEntry,
)
from trader_agents.specialists.quantitative_methods import QuantitativeMethodsAgent
from trader_agents.specialists.methods_policy import METHODS_TOOLS
from trader_mcp.catalogue.policy import load_local_environment
from trader_mcp.protocol.authoring import AuthoringToolContext
from trader_mcp.protocol.contracts import SideEffect
from trader_mcp.runtime.composition import build_authoring_service_provider
from trader_mcp.runtime.server import create_server
from trader_research.governance import DOMAIN_OWNER_BY_ARTIFACT_TYPE
from trader_research.infrastructure.conversations import InMemoryConversationStore
from tests.trader_agents.support.runtime_contracts import _session, _task
from tests.trader_research.governance.support.component_decisions import context as canonical_context, OWNER, SCOPE


def evidence(pin):
    """Copy exact actual service pins into the canonical Agent evidence value."""
    return CanonicalEvidenceRef(artifact_type=pin["artifact_type"], artifact_id=pin["uri"].rsplit("/", 1)[-1],
        domain_owner=DOMAIN_OWNER_BY_ARTIFACT_TYPE[pin["artifact_type"]], uri=pin["uri"],
        payload_sha256=pin["metadata"]["payload_sha256"])


class ActualMcpClient:
    """Call the actual SDK server in process and record only bounded test evidence."""

    read_timeout_seconds = 60.0

    def __init__(self, server):
        self.server, self.calls, self.results = server, [], []
        self.after_call = None

    async def list_tools(self):
        """Expose actual registered argument schemas to the real Agent runtime."""
        return tuple(McpToolDescription(tool.name, tool.description or "", tool.inputSchema)
                     for tool in await self.server.list_tools())

    async def call_tool(self, name, arguments):
        """Execute real immutable component services before an optional crash hook."""
        self.calls.append((name, arguments))
        result = await self.server.call_tool(name, arguments)
        payload = result.model_dump(mode="json", by_alias=True)
        self.results.append(payload["structuredContent"])
        if self.after_call is not None:
            self.after_call(name)
        return payload


class PublicScript:
    """Controlled language-model responses can inspect only actual public input."""

    def __init__(self, responses):
        self.responses, self.requests, self.contexts = list(responses), [], []

    async def complete_json(self, request):
        """Return the next prescribed test action, never a production semantic rule."""
        self.requests.append(request)
        content = request.messages[1].content
        public = json.loads(content.split("Public context:\n", 1)[1].split("\n\nReturn only JSON", 1)[0])
        self.contexts.append(public)
        if not self.responses:
            raise AssertionError("unexpected model invocation after scripted terminal action")
        response = self.responses.pop(0)
        return response(public) if callable(response) else response


def setup(*, accepted=False, definition_work=True):
    """Compose real services and a precisely scoped original-rule delegation."""
    canonical = canonical_context()
    receipt = None
    if accepted:
        from tests.trader_research.governance.support.component_decisions import command
        receipt = canonical["human"].decide(canonical["working_id"], command(canonical, "accept_meaning",
            formal_report_ref=canonical["formal"]))
    catalogue = first_slice_tool_catalogue()
    session = replace(_session(), purpose="component_authoring", operator_id=OWNER,
        implementation_specification=None, implementation_ref=None, scope_envelope={},
        approval_policy={"component_definition_work": "approved"})
    inputs = [evidence(canonical["definition"].to_dict()), evidence(canonical["formal"].to_dict())] if accepted else []
    delegation = build_delegation(session_id=session.session_id, branch_id="methods-original-rule",
        task=_task("methods", "quant_methods_agent", work_kind="define", mutation_requested=True),
        required_input_refs=inputs, permitted_side_effects=["read_only", "local_mutating"],
        reserved_model_calls=12, reserved_tool_calls=24, reserved_tokens=12_000, reserved_duration_ms=600_000, reserved_mutations=24, reserved_revisions=2, attempt=1)
    formal = canonical["methods"].validate(canonical["definition"])
    request = MethodsRequest(delegation=delegation, working_revision=1 if accepted else 0,
        component_kind="signal", purpose="Define an original momentum rule; make material choices explicit.",
        entry=OperatorDefinedEntry(public_event_id="turn-idea", unresolved_fields=("parameters.lookback_sessions",)),
        interface_contract=MethodsInterface(input_kind="session_total_return_index", output_kind="signed_score_snapshot",
            validator_sha256=formal.data["formal_report"]["validator_sha256"]),
        authority=MethodsAuthority(requested_by=OWNER, scope_id=SCOPE, conversation_id="conversation-methods",
            working_id=canonical["working_id"], definition_work_authorized=definition_work,
            meaning_receipt_id=receipt.receipt_id if receipt else None),
        budget=MethodsLimits(max_duration_seconds=120, max_revisions=2, max_artifact_bytes=16_000))
    trusted = AuthoringToolContext(requested_by=OWNER, scope_id=SCOPE, actor="agent:methods-test",
        role="quant_methods_agent", conversation_id=request.authority.conversation_id, attempt_id=delegation.attempt_id,
        delegation_id=delegation.delegation_id, capabilities=METHODS_TOOLS,
        effects=frozenset({SideEffect.READ_ONLY, SideEffect.LOCAL_MUTATING}), working_id=canonical["working_id"])
    provider = build_authoring_service_provider(artifact_store_provider=lambda: canonical["artifacts"],
        component_decision_store=canonical["store"], conversation_store=InMemoryConversationStore())
    server = create_server(load_local_environment("env.template"),
        research_artifact_store_provider=lambda: canonical["artifacts"], authoring_context_provider=lambda: trusted,
        authoring_service_provider=provider)
    return canonical, catalogue, session, request, ActualMcpClient(server)


def turn(request, action, **payload):
    """Attach every scripted public action to the exact request revision."""
    return {"request_id": request.request_id, "delegation_id": request.delegation.delegation_id,
        "working_revision": request.working_revision, "explanation": "Inspect and clarify the exact proposed meaning.",
        "action": action, **payload}


def call(request, name, arguments=None):
    """Prescribe one actual tool operation; authority remains in the server context."""
    return turn(request, "call_tool", tool_call={"call_id": name, "tool_name": name,
        "arguments": arguments or {}, "purpose": "Return exact formal evidence.", "expected_evidence": ["exact pins"],
        "mutation_reason": "Retain the bounded original proposal and independent validation."})


def result(request, *, status="partial"):
    """Conclude using actual evidence in the current model input."""
    return lambda public: turn(request, "return_result", conclusion={"status": status,
        "answered_questions": ["The original rule has independent formal evidence."],
        "findings": ["Human acceptance and implementation authority remain separate."],
        "evidence_refs": public["evidence_refs"]})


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
    """Script the genuine propose/validate/brief sequence through independent services."""
    return [turn(request, "propose_definition", definition=proposal(request, **changes)),
        lambda public: call(request, "research_validate_component", {"definition_ref": observed(public, "component_definition")}),
        lambda public: call(request, "research_get_component_brief", {
            "definition_ref": observed(public, "component_definition"),
            "formal_report_ref": observed(public, "component_formal_report")})]


async def run(context, responses, *, guard=None, checkpointer=None):
    """Execute the actual graph with controlled model output and optional crash store."""
    _, catalogue, session, request, client = context
    async def current(_):
        return None
    script = responses if isinstance(responses, PublicScript) else PublicScript(responses)
    program = first_slice_programs().for_role(AgentRole.QUANTITATIVE_METHODS)
    agent = QuantitativeMethodsAgent(StructuredModelRunner(script), client, catalogue, guard or current)
    outcome = await agent.run(session=session, request=request, program=program,
        profile=development_model_profiles().get(program.model_profile_id), checkpointer=checkpointer)
    return outcome, script
