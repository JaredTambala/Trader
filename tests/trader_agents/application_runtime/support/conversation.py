"""Real SDK transport and scoped services for controlled conversation orchestration.

The model is explicitly scripted. All conversation/decision repositories,
mathematical artifacts, formal cases, MCP schemas and graph checkpoints are real.
This support proves integration and recovery, not language-model quality.
"""

from contextlib import asynccontextmanager

from langgraph.checkpoint.memory import InMemorySaver

from trader_agents import development_model_profiles, first_slice_programs, first_slice_tool_catalogue, AgentRole
from trader_agents.application.conversation import ConversationAuthoringWorker
from trader_agents.contracts.authoring import AuthoringHostPolicy
from trader_agents.mcp.client import McpSessionBinding
from trader_mcp.catalogue.policy import load_local_environment
from trader_mcp.runtime.authoring_transport import open_authoring_session
from trader_mcp.runtime.composition import build_authoring_service_provider
from trader_research.governance import AgentBudget, ConversationService, PublicIntent, TurnCommand
from trader_research.infrastructure.conversations import InMemoryConversationStore, validate_component_conversation_context
from tests.trader_agents.support.native_model import ScriptedChatModel, native_tool_call, native_final
from tests.trader_research.governance.support.component_decisions import context, OWNER, SCOPE


def setup(responses, *, canonical=None, conversations=None, checkpointer=None, after_call=None,
          duration_seconds=600, read_timeout_seconds=60, component_evidence_provider=None):
    """Compose actual scoped capabilities with a deterministic model collaborator.

    Default to the production Console read timeout and controlled authoring
    duration. Recovery scenarios can exercise a longer transport ceiling.
    """
    canonical = canonical or context()
    store = conversations or InMemoryConversationStore()
    service = ConversationService(store, requested_by=OWNER, scope_id=SCOPE,
        validate_context=lambda value: validate_component_conversation_context(canonical["artifacts"], value,
            requested_by=OWNER, scope_id=SCOPE))
    provider = build_authoring_service_provider(artifact_store_provider=lambda: canonical["artifacts"],
        component_decision_store=canonical["store"], conversation_store=store,
        component_evidence_provider=component_evidence_provider)
    contexts, calls = [], []

    @asynccontextmanager
    async def open_mcp(trusted, invocation):
        contexts.append((trusted, invocation))
        async with open_authoring_session(environment=load_local_environment("env.template"),
            context_provider=lambda: trusted, service_provider=provider,
            artifact_store_provider=lambda: canonical["artifacts"]) as session:
            sdk_call = session.call_tool

            async def recorded_call(name, arguments=None, **kwargs):
                result = await sdk_call(name, arguments, **kwargs)
                payload = result.model_dump(mode="json", by_alias=True)
                calls.append((trusted.role, name, payload))
                if after_call is not None:
                    after_call(trusted.role, name, payload)
                return result

            session.call_tool = recorded_call
            role = AgentRole.STRATEGY_ENGINEERING if trusted.role == "strategy_engineering_agent" else AgentRole(trusted.role)
            yield McpSessionBinding(session, role, read_timeout_seconds)

    profiles, programs = development_model_profiles(), first_slice_programs()
    profile = profiles.get(programs.for_role(AgentRole.RESEARCH_COORDINATOR).model_profile_id)
    script = ScriptedChatModel(model_name=profile.model,
        steps=[(lambda request, callback=response: callback(request.public_context)) if callable(response) else response
               for response in responses])
    formal = canonical["methods"].validate(canonical["definition"])
    worker = ConversationAuthoringWorker(conversations=service, decisions=canonical["executor"],
        checkpointer=checkpointer or InMemorySaver(), model=script,
        tool_catalogue=first_slice_tool_catalogue(), programs=programs, model_profiles=profiles,
        policy=AuthoringHostPolicy(model_profile_id=programs.public_manifest()["programs"][0]["model_profile_id"],
            validator_sha256=formal.data["formal_report"]["validator_sha256"],
            python_quality_guide="src/trader_research/coding/component_authoring.md",
            budget=AgentBudget(max_model_calls=24, max_tool_calls=48, max_tokens=180_000,
                max_duration_seconds=duration_seconds, max_mutations=24, max_revisions=2, concurrency_limit=1)), open_mcp=open_mcp)
    return canonical, service, worker, script, contexts, calls


def start(service, *, selected=None, text="Investigate momentum and ask which completed-session lookback to use."):
    """Create an actual human proposal, optionally pinned to an existing working item."""
    from trader_research.governance import ConversationContext
    return service.start(TurnCommand(operation_key="initial-idea", expected_revision=0,
        intent=PublicIntent.PROPOSE, text=text, context=ConversationContext(selected_ref=selected)))[0]


def delegate(public, *, role="quant_methods_agent", kind="signal", mutation=False):
    """Select one genuine specialist graph; no service behavior is simulated."""
    choice = {"task": {"task_id": "clarify-meaning", "role": role,
        "work_kind": "clarify" if role == "quant_methods_agent" else "construct",
        "required_evidence": ["Exact question or formal proposal"], "expected_information_gain": "Resolve the user's selected meaning.",
    }}
    if role == "quant_methods_agent":
        choice["task"].update(mutation_requested=mutation, question="Clarify the lookback and propose a reviewable original rule.",
                              component_kind=kind, unresolved_fields=["parameters.lookback_sessions"])
        if kind == "signal":
            # These fixtures exercise the retained cross-sectional ranking definition.
            choice["task"]["signal_interface"] = "session_total_return_index"
    return native_tool_call("task", choice, call_id="delegate")


def question(public):
    """Return an attributed question with the exact request/delegation/revision."""
    return native_final("MethodsFinal", {"question": {"question_id": "lookback-" + public["delegation_id"],
        "field_path": "parameters.lookback_sessions", "question": "How many completed sessions should the rule use?",
        "reason": "This changes the mathematical meaning."}})



def ask_operator(public):
    """Review all actual returns and preserve their need for a human decision."""
    if proposal := public.get("pending_proposal"):
        return native_final("AuthoringDecision", {"action": "ask_operator",
            "summary": "The formal checks passed. Implementation still needs separate approval.",
            "criteria_applied": ["Formal proposal returned"], "operator_question": proposal["operator_question"]})
    return native_final("AuthoringDecision", {"action": "ask_operator",
        "summary": "Review the Methods question or proposal before continuing.",
        "reviewed_delegation_ids": [item["delegation_id"] for item in public["specialist_returns"]],
        "cited_evidence_refs": public["evidence_refs"][-24:], "criteria_applied": ["Exact specialist ownership"],
        "operator_question": "How would you like to proceed?"})



def propose(public):
    """Propose a labelled original rule whose formal result is still computed independently."""
    from tests.trader_research.methodology.component_fixtures import definition_payload
    value = definition_payload(name="Conversation momentum")
    value["field_origins"] = {key: {"origin": "trader_proposed", "reference": public["request_id"]}
                              for key in value["field_origins"]}
    return native_tool_call("research_define_component", {"definition": value,
        "_trader_mutation_reason": "Retain proposed meaning for human review."}, call_id="define")


def formal_call(public, name):
    """Read actual returned pins for the next independent validation operation."""
    from tests.trader_agents.specialists.support.methods import observed
    arguments = {"definition_ref": observed(public, "component_definition")}
    if name == "research_get_component_brief":
        arguments["formal_report_ref"] = observed(public, "component_formal_report")
    if name == "research_validate_component":
        arguments["_trader_mutation_reason"] = "Retain independent validation of the proposed meaning."
    return native_tool_call(name, arguments, call_id=name)



def proposed_result(public):
    """Preserve actual formal references as a proposal needing human review."""
    return native_final("MethodsFinal", {"conclusion": {"status": "partial",
        "answered_questions": ["The exact original rule has independent formal checks."],
        "findings": ["The proposal is ready for your review; meaning is not yet accepted."],
        "evidence_refs": public["evidence_refs"]}})


def proposal_sequence():
    """Return controlled choices for a real define/validate/brief/join workflow."""
    return [lambda public: delegate(public, mutation=True), propose,
        lambda public: formal_call(public, "research_validate_component"),
        lambda public: formal_call(public, "research_get_component_brief"), proposed_result, ask_operator]
