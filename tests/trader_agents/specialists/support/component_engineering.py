"""Controlled MCP outcomes for component Engineering control-flow qualification.

Actual canonical meanings and synthetic human decisions come from Research
services. Source checks and transport loss are explicit doubles; these fixtures
never claim a real model, generated worker execution or production acceptance.
"""

from dataclasses import replace
from hashlib import sha256

from trader_agents import (
    AgentPhase,
    AgentRole,
    ToolCatalogue,
    ToolDefinition,
    build_delegation,
    first_slice_tool_catalogue,
)
from mcp.types import CallToolResult, ListToolsResult, Tool

from trader_agents.contracts.component_engineering import ComponentEngineeringRequest
from trader_agents.mcp.runtime import McpSessionBinding, MUTATION_REASON_FIELD
from trader_agents.model_runtime.profiles import development_model_profiles
from trader_agents.model_runtime.programs import first_slice_programs
from trader_mcp.catalogue.definitions import COMPONENT_TOOL_DESCRIPTIONS
from trader_mcp.protocol.contracts import SCHEMA_VERSION, side_effect_for_operation
from trader_mcp.protocol.diagnostics import CORRELATION_META_KEY
from trader_research.foundation import ArtifactReference, json_payload_hash
from trader_research.governance import AgentBudget, ComponentPins, agent_owner_for_tool
from tests.trader_agents.support.native_model import ScriptedChatModel, native_final, native_tool_call
from tests.trader_agents.support.runtime_contracts import _session, _task
from tests.trader_research.experiments.support.component_authoring import _setup


def context(canonical=None):
    """Build a genuine meaning/grant and an explicitly scoped test catalogue."""
    canonical = canonical or _setup("equal")
    old = first_slice_tool_catalogue()
    definitions = {
        (item.role, item.name): item
        for role in AgentRole
        for phase in AgentPhase
        for item in old.available(
            role=role,
            phase=phase,
            approval_policy={
                "coding_workspace": "approved",
                "data_loading": "approved",
            },
        )
    }
    for name, description in COMPONENT_TOOL_DESCRIPTIONS.items():
        if name in {
            "research_browse_component_evidence", "research_search_component_evidence", "research_get_component_evidence",
            "research_define_component",
            "research_validate_component",
            "research_get_conversation",
            "research_get_conversation_history",
        }:
            continue
        definitions[(AgentRole.STRATEGY_ENGINEERING, name)] = ToolDefinition(
            name,
            AgentRole.STRATEGY_ENGINEERING,
            agent_owner_for_tool(name),
            description,
            side_effect_for_operation(name),
            (AgentPhase.ADMIT,)
            if name == "research_submit_python_revision"
            else tuple(AgentPhase),
        )
    get = definitions[(AgentRole.STRATEGY_ENGINEERING, "research_get_implementation")]
    definitions[(get.role, get.name)] = replace(
        get, phases=(*get.phases, AgentPhase.ADMIT)
    )
    catalogue = ToolCatalogue(definitions.values())
    session = replace(
        _session(),
        purpose="component_authoring",
        implementation_specification=None, implementation_ref=None, scope_envelope={},
        tool_catalog_id=catalogue.catalogue_id,
        model_profile_id=_profile().profile_id,
        budget=AgentBudget(
            max_model_calls=24,
            max_tool_calls=24,
            max_tokens=60_000,
            max_duration_seconds=600,
            max_mutations=20,
            max_revisions=3,
            concurrency_limit=1,
        ),
    )
    delegation = build_delegation(
        session_id=session.session_id,
        branch_id="component-branch",
        task=_task("component", "strategy_engineering", mutation_requested=True),
        required_input_refs=[],
        permitted_side_effects=["read_only", "local_mutating"],
        reserved_model_calls=24,
        reserved_tool_calls=24,
        reserved_tokens=60_000, reserved_duration_ms=600_000, reserved_mutations=24, reserved_revisions=2,
        attempt=1,
    )
    request = ComponentEngineeringRequest(
        session_id=session.session_id,
        branch_id=delegation.branch_id,
        conversation_id="component-conversation",
        working_id=canonical["working_id"],
        pins=ComponentPins(
            definition_ref=canonical["definition"],
            formal_report_ref=canonical["formal"],
            case_set_ref=ArtifactReference(
                **canonical["brief"].artifacts["reference_cases"]
            ),
        ),
        expected_revision=2,
        authorization_receipt_id=canonical["authorization"].receipt_id,
        max_repairs=2,
    )
    return canonical, catalogue, session, delegation, request


def reference(kind, suffix):
    """Create an explicitly synthetic immutable full-payload evidence identity."""
    identity = f"component-test-{suffix}"
    return {
        "artifact_type": kind,
        "path": None,
        "uri": f"research://postgres/{kind}/{identity}",
        "metadata": {
            "payload_sha256": json_payload_hash({"kind": kind, "identity": identity})
        },
    }


def evidence(pin):
    """Represent an exact test artifact in the current agent evidence contract."""
    from trader_research.governance import DOMAIN_OWNER_BY_ARTIFACT_TYPE

    return {
        "artifact_type": pin["artifact_type"],
        "artifact_id": pin["uri"].rsplit("/", 1)[-1],
        "domain_owner": DOMAIN_OWNER_BY_ARTIFACT_TYPE[pin["artifact_type"]],
        "uri": pin["uri"],
        "payload_sha256": pin["metadata"]["payload_sha256"],
    }


def _profile():
    program = first_slice_programs().for_role(AgentRole.STRATEGY_ENGINEERING)
    return development_model_profiles().get(program.model_profile_id)


def script(steps):
    """Construct a native model for the Engineering test profile."""
    return ScriptedChatModel(steps=steps, model_name=_profile().model)


def binding(client):
    """Provide the actual adapter with one explicitly synthetic SDK fixture."""
    return McpSessionBinding(client, AgentRole.STRATEGY_ENGINEERING, client.read_timeout_seconds)


def turn(name, arguments=None):
    """Prescribe a native tool call without simulating its result."""
    payload = dict(arguments or {})
    if name not in {"choose_build", "change_phase", "ready_to_check"} and side_effect_for_operation(name).value != "read_only":
        payload[MUTATION_REASON_FIELD] = "Perform the authorized bounded component work."
    return native_tool_call(name, payload, call_id=name)


def conclusion(client, *, status="ready"):
    """Return the exact checked synthetic pins without granting human adoption."""
    return native_final("SpecialistConclusion", {
        "status": status,
        "answered_questions": ["The exact candidate is checked."],
        "findings": ["Independent technical evidence is available; human adoption remains separate."],
        "evidence_refs": [evidence(client.implementation_pin), evidence(client.report_pin)] if status == "ready" else [],
        "blockers": [] if status == "ready" else [{"code": "test_blocked", "message": "Candidate not requested."}],
        "advisory_next_actions": ["human review"],
    })


def construction(number):
    """Choose actual candidate source and submit its controlled package identity."""
    return [
        turn(
            "coding_write_candidate_file",
            {
                "workspace_id": f"workspace-{number}",
                "relative_path": "implementation.py",
                "content": f"candidate_source_{number}",
            },
        ),
        turn(
            "ready_to_check",
            {
                "implementation_path": "implementation.py",
                "version": str(number),
                "factory_name": "build_component",
                "timeout_seconds": 30,
            },
        ),
    ]


class ComponentClient:
    """Explicit authoring/check double with retained operation outcomes and loss injection."""

    read_timeout_seconds = 60.0

    def __init__(
        self,
        canonical,
        catalogue,
        request,
        *,
        fail_first=False,
        lose_reply=False,
        disposition=None,
    ):
        self.canonical, self.catalogue, self.request = canonical, catalogue, request
        self.fail_first, self.lose_reply, self.disposition = (
            fail_first,
            lose_reply,
            disposition,
        )
        self.calls, self.attempts = [], {}
        self.workspace_count, self.submissions, self.revision = (
            0,
            0,
            request.expected_revision,
        )
        self.implementation_pin = reference(
            "implementation_version", "2" if fail_first else "1"
        )
        self.report_pin = reference(
            "implementation_validation_report", "2" if fail_first else "1"
        )
        self.catalogue_rows = [{"implementation_uri": self.implementation_pin["uri"]}] if disposition else []
        self.sources = {}
        self.repository_files = {}
        self.remaining_override = None
        self.recovery_status = None
        self.change_on_final_read = False

    async def list_tools(self, **kwargs):
        """Expose explicit test MCP descriptors for the adapter to bind."""
        fields = {
            "research_get_component_brief": ("definition_ref", "formal_report_ref"),
            "research_search_implementations": ("implementation_kinds", "query"),
            "research_compare_implementation": ("implementation_ref",),
            "coding_read_repository_file": ("relative_path", "max_bytes"),
            "coding_create_workspace": ("attempt_id", "build_contract_id"),
            "coding_write_candidate_file": ("workspace_id", "relative_path", "content", "operation_id"),
            "coding_run_check": ("workspace_id", "check_name"),
            "coding_package_candidate": ("workspace_id", "implementation_path"),
            "coding_destroy_workspace": ("workspace_id",),
            "research_submit_python_revision": ("version", "factory_name", "timeout_seconds"),
        }
        return ListToolsResult(tools=[Tool(name=item["name"], description=item["description"],
            inputSchema={"type": "object", "properties": {key: {} for key in fields.get(item["name"], ())}})
            for item in self.catalogue.public_manifest()["tools"] if item["role"] == "strategy_engineering"])

    async def call_tool(self, name, arguments, **kwargs):
        """Return controlled domain-shaped outcomes, retaining each source operation once."""
        self.calls.append((name, dict(arguments)))
        data, artifacts, errors = {}, {}, []
        if name == "research_get_component_brief":
            data, artifacts = (
                dict(self.canonical["brief"].data),
                dict(self.canonical["brief"].artifacts),
            )
            data.pop("reference_cases")
        elif name == "research_get_component_work":
            if (
                self.change_on_final_read
                and sum(call[0] == name for call in self.calls) > 1
            ):
                self.revision += 1
            data = {
                "working": {
                    "working_id": self.request.working_id,
                    "definition_ref": self.request.pins.definition_ref.to_dict(),
                    "authorization_receipt_id": self.request.authorization_receipt_id,
                    "revision": self.revision,
                    "authorization_budget": {
                        "authorization_receipt_id": self.request.authorization_receipt_id,
                        "remaining_attempts": self.remaining_override
                        if self.remaining_override is not None
                        else 2 - self.submissions,
                        "max_wall_time_seconds": 30,
                    },
                    "latest_attempt": None,
                }
            }
        elif name == "research_search_implementations":
            rows = [] if arguments.get("query") else self.catalogue_rows
            data = {"result_count": len(rows), "implementations": rows}
        elif name == "research_compare_implementation":
            data = {
                "component_disposition": self.disposition,
                "direct_reuse_eligible": self.disposition == "direct_reuse",
                "fields": [],
            }
            artifacts = {
                "implementation_version": self.implementation_pin,
                "implementation_validation_report": self.report_pin,
            }
        elif name == "coding_create_workspace":
            self.workspace_count += 1
            data = {"workspace": {"workspace_id": f"workspace-{self.workspace_count}"}}
        elif name == "coding_read_repository_file":
            path = arguments["relative_path"]
            content = self.repository_files[path]
            data = {"relative_path": path, "content": content,
                    "content_sha256": sha256(content.encode()).hexdigest()}
        elif name == "coding_run_check":
            data = {"check": {"workspace_id": arguments["workspace_id"], "check_name": arguments["check_name"], "status": "passed"}}
        elif name == "coding_package_candidate":
            digest = sha256(
                f"candidate_source_{self.workspace_count}".encode()
            ).hexdigest()
            data = {
                "candidate_package": {
                    "package_id": f"package-{self.workspace_count}",
                    "workspace_id": arguments["workspace_id"],
                    "implementation_path": arguments["implementation_path"],
                    "files": [{"relative_path": arguments["implementation_path"], "content_sha256": digest}],
                    "source_hash": digest,
                }
            }
        elif name == "coding_write_candidate_file":
            data = {key: arguments[key] for key in ("workspace_id", "operation_id", "relative_path")}
            data["content_sha256"] = sha256(arguments["content"].encode()).hexdigest()
        elif name == "coding_destroy_workspace":
            data = {"accepted": True}
        elif name == "research_submit_python_revision":
            self.submissions += 1
            self.revision += 1
            implementation_pin = reference(
                "implementation_version", str(self.submissions)
            )
            report_pin = reference(
                "implementation_validation_report", str(self.submissions)
            )
            failed = self.fail_first and self.submissions == 1
            self.attempts[arguments["operation_key"]] = {
                "operation_key": arguments["operation_key"],
                "working_id": self.request.working_id,
                "authorization_receipt_id": self.request.authorization_receipt_id,
                "actor": "agent:" + kwargs["meta"][CORRELATION_META_KEY]["attempt_id"],
                "timeout_seconds": arguments["timeout_seconds"],
                "pins": self.request.pins.model_dump(mode="json"),
                "revision": self.revision,
                "status": self.recovery_status or ("failed" if failed else "completed"),
                "implementation_ref": implementation_pin,
                "report_ref": report_pin,
            }
            self.sources[implementation_pin["uri"]] = sha256(
                f"candidate_source_{self.workspace_count}".encode()
            ).hexdigest()
            artifacts = {
                "implementation_version": implementation_pin,
                "implementation_validation_report": report_pin,
            }
            if self.lose_reply:
                self.lose_reply = False
                raise ConnectionError(
                    "synthetic lost acknowledgement after retained source check"
                )
            if failed:
                errors = [
                    {
                        "code": "implementation_validation_failed",
                        "message": "actual output differs from fixed expected answer",
                    }
                ]
        elif name == "research_get_component_attempt":
            attempt = self.attempts.get(arguments["operation_key"])
            if attempt is None:
                errors = [
                    {
                        "code": "authoring_attempt_not_found",
                        "message": "No source attempt exists for this operation.",
                    }
                ]
            else:
                data = {"attempt": attempt, "implementation_identity": {
                    "source_hash": self.sources[attempt["implementation_ref"]["uri"]],
                    "implementation_kind": "allocation",
                    "component_pins": self.request.pins.model_dump(mode="json"),
                }}
                artifacts = {
                    "implementation_version": attempt["implementation_ref"],
                    "implementation_validation_report": attempt["report_ref"],
                }
        elif name == "research_get_implementation":
            data = {
                "implementation": {
                    "source_hash": self.sources[arguments["implementation_ref"]],
                    "implementation_kind": "allocation",
                    "component_pins": self.request.pins.model_dump(mode="json"),
                }
            }
        else:
            raise AssertionError(name)
        return CallToolResult(content=[], structuredContent={
                "schema_version": SCHEMA_VERSION,
                "command": name,
                "agent_owner": agent_owner_for_tool(name),
                "side_effect": side_effect_for_operation(name).value,
                "ok": not errors,
                "data": data,
                "artifacts": artifacts,
                "errors": errors,
                "warnings": [],
            }, isError=bool(errors))
