"""Trusted server-side authority for component authoring tools.

The runtime injects this context; no model-facing tool accepts its identities or
permissions. Governance agent keys are exact and have no alias parser. Tool
adapters intersect their role policy with the trusted delegation's capabilities
and effects before resolving any service or touching an artifact.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Annotated, Any

from pydantic import TypeAdapter, WithJsonSchema

from trader_research.coding import CodingWorkspaceService
from trader_research.foundation import ArtifactReference, BookLink, ResearchArtifactStore
from trader_research.governance import ConversationContext, ConversationService, ComponentDecisionService
from trader_research.methodology import ComponentServices, component_definition_schema

from .contracts import SideEffect


CONVERSATION_READ_TOOLS = frozenset({"research_get_conversation", "research_get_conversation_history"})
COMPONENT_READ_TOOLS = frozenset({
    "research_get_component", "research_get_component_brief", "research_get_component_work",
    "research_get_component_attempt", "research_get_component_receipt",
})
CATALOGUE_READ_TOOLS = frozenset({
    "research_search_implementations", "research_get_implementation", "research_compare_implementation",
})
COMPONENT_EVIDENCE_TOOLS = frozenset({"research_browse_component_evidence", "research_search_component_evidence", "research_get_component_evidence"})
CODING_READ_TOOLS = frozenset({
    "coding_get_workspace", "coding_get_candidate_write_status", "coding_search_repository", "coding_read_repository_file",
    "coding_read_candidate_file", "coding_resolve_dependencies",
})
CODING_WRITE_TOOLS = frozenset({
    "coding_package_candidate", "coding_create_workspace", "coding_write_candidate_file", "coding_run_check", "coding_destroy_workspace",
})
AUTHORING_READ_TOOLS = CONVERSATION_READ_TOOLS | COMPONENT_READ_TOOLS | CATALOGUE_READ_TOOLS | CODING_READ_TOOLS | COMPONENT_EVIDENCE_TOOLS
ROLE_TOOL_POLICY = {
    "research_coordinator": CONVERSATION_READ_TOOLS | COMPONENT_READ_TOOLS | CATALOGUE_READ_TOOLS | COMPONENT_EVIDENCE_TOOLS,
    "quant_methods_agent": frozenset({
        "research_define_component", "research_validate_component", "research_get_component",
        "research_get_component_brief", "research_get_component_work", "research_get_component_receipt",
    }),
    "strategy_engineering_agent": (AUTHORING_READ_TOOLS - COMPONENT_EVIDENCE_TOOLS) | CODING_WRITE_TOOLS | {"research_submit_python_revision"},
}


class AuthoringToolDenied(ValueError):
    """Trusted role, effect, delegation or selected-context authority is absent."""


@dataclass(frozen=True)
class RetainedCandidate:
    """Host-pinned package or closed numerical write, with its original author."""

    package_id: str
    source_hash: str
    author_attempt_id: str
    closed_workspace_id: str | None = None


@dataclass(frozen=True)
class AuthoringToolContext:
    """One runtime-bound caller and immutable research context.

    Attributes:
        role: Exact Governance AgentDefinition key, not a model-supplied persona.
        capabilities: Trusted delegation capability subset, intersected per call.
        effects: Trusted delegation side-effect subset, never caller-expandable.
        definition_ref: Optional exact selected meaning captured at delegation.
        working_id: Optional owner-scoped working record captured at delegation.
        book_links: Exact bookmarks selected by the host for this Methods assignment.
        seeds: Runtime-pinned random seeds for a generated Python bundle.
    """

    requested_by: str
    scope_id: str
    actor: str
    role: str
    conversation_id: str
    attempt_id: str
    delegation_id: str
    capabilities: frozenset[str]
    effects: frozenset[SideEffect]
    working_id: str | None = None
    definition_ref: ArtifactReference | None = None
    authorization_receipt_id: str | None = None
    seeds: Mapping[str, int] = field(default_factory=dict)

    retained_candidate: RetainedCandidate | None = None
    book_links: tuple[BookLink, ...] = ()

    def __post_init__(self) -> None:
        """Freeze trusted context and reject unknown roles or human impersonation."""
        for name in ("requested_by", "scope_id", "actor", "conversation_id", "attempt_id", "delegation_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or len(value) > 200:
                raise ValueError(f"trusted {name} requires bounded nonempty text")
        if self.role not in ROLE_TOOL_POLICY or self.actor == self.requested_by:
            raise ValueError("authoring requires an exact agent role and a distinct actual actor")
        capabilities = frozenset(self.capabilities)
        if self.retained_candidate is not None and (
            self.role != "strategy_engineering_agent" or capabilities != {"research_submit_python_revision"}
            or self.definition_ref is None or not self.authorization_receipt_id or not self.working_id
            or self.retained_candidate.author_attempt_id == self.attempt_id
        ):
            raise ValueError("retained candidate checks require a distinct checker and submission-only authority")
        effects = frozenset(SideEffect(item) for item in self.effects)
        if any(not isinstance(item, str) for item in capabilities):
            raise ValueError("trusted capabilities must be tool names")
        if effects - {SideEffect.READ_ONLY, SideEffect.LOCAL_MUTATING}:
            raise ValueError("authoring cannot receive broker or external mutation authority")
        if any(not isinstance(key, str) or type(value) is not int for key, value in self.seeds.items()):
            raise ValueError("trusted bundle seeds must be named integers")
        selected = ConversationContext(selected_ref=self.definition_ref).selected_ref
        object.__setattr__(self, "definition_ref", selected)
        object.__setattr__(self, "capabilities", capabilities)
        object.__setattr__(self, "effects", effects)
        object.__setattr__(self, "seeds", MappingProxyType(dict(self.seeds)))

    def authorize(self, command: str) -> None:
        """Enforce both the server role policy and trusted delegation narrowing."""
        effect = authoring_effect(command)
        if command not in ROLE_TOOL_POLICY[self.role] or command not in self.capabilities:
            raise AuthoringToolDenied("tool is outside the actual role or delegated capabilities")
        if effect not in self.effects:
            raise AuthoringToolDenied("tool effect is outside the trusted delegation")

    def require_working(self, working_id: str | None = None) -> str:
        """Prevent a caller from retargeting the selected working record."""
        if self.working_id is None or working_id not in {None, self.working_id}:
            raise AuthoringToolDenied("tool requires the exact delegated working record")
        return self.working_id


@dataclass(frozen=True)
class AuthoringServices:
    """Trusted owner-bound ports; concrete providers belong in runtime composition."""

    artifacts: ResearchArtifactStore
    components: ComponentServices
    decisions: ComponentDecisionService | None = None
    conversations: ConversationService | None = None
    coding: CodingWorkspaceService | None = None

    def assert_binding(self, context: AuthoringToolContext) -> None:
        """Reject a misconfigured provider before it can serve another owner."""
        for service in (self.components, self.decisions, self.conversations):
            if service is None:
                continue
            if (service.requested_by, service.scope_id) != (context.requested_by, context.scope_id):
                raise AuthoringToolDenied("service provider does not match the trusted owner/scope")
        if self.components.actor != context.actor or (
            self.decisions is not None and self.decisions.actor != context.actor
        ):
            raise AuthoringToolDenied("service provider does not match the actual agent actor")
        if self.components.store is not self.artifacts or (
            self.decisions is not None and self.decisions.artifacts is not self.artifacts
        ):
            raise AuthoringToolDenied("services must share the exact canonical artifact store")


AuthoringContextProvider = Callable[[], AuthoringToolContext | None]
AuthoringServiceProvider = Callable[[AuthoringToolContext], AuthoringServices]


def authoring_effect(command: str) -> SideEffect:
    """Resolve the closed side-effect policy for this bounded tool family."""
    if command not in frozenset().union(*ROLE_TOOL_POLICY.values()):
        raise AuthoringToolDenied("unknown authoring capability")
    return SideEffect.READ_ONLY if command in AUTHORING_READ_TOOLS else SideEffect.LOCAL_MUTATING


def resolve_authoring_access(
    command: str, *, context_provider: AuthoringContextProvider | None,
    service_provider: AuthoringServiceProvider | None,
) -> tuple[AuthoringToolContext, AuthoringServices]:
    """Resolve trusted authority anew on every call, before service selection."""
    if context_provider is None or service_provider is None:
        raise AuthoringToolDenied("trusted authoring context and services are not configured")
    context = context_provider()
    if not isinstance(context, AuthoringToolContext):
        raise AuthoringToolDenied("no active trusted authoring context")
    context.authorize(command)
    services = service_provider(context)
    if not isinstance(services, AuthoringServices):
        raise AuthoringToolDenied("authoring provider returned no bounded services")
    services.assert_binding(context)
    return context, services


def _pin_schema() -> dict[str, Any]:
    schema = TypeAdapter(ArtifactReference).json_schema()
    schema.update(additionalProperties=False, required=["artifact_type", "path", "uri", "metadata"])
    schema["properties"]["path"] = {"type": "null"}
    schema["properties"]["uri"] = {"type": "string", "pattern": "^research://postgres/[^/]+/[^/]+$"}
    schema["properties"]["metadata"] = {
        "type": "object", "additionalProperties": False, "required": ["payload_sha256"],
        "properties": {"payload_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"}},
    }
    return schema


def _definition_schema() -> dict[str, Any]:
    """Derive the request schema from canonical meaning, excluding owned fields."""
    schema = component_definition_schema()
    definitions = schema.pop("$defs", {})
    definitions["ArtifactReference"] = _pin_schema()
    for owned_field in ("requested_by", "scope_id"):
        schema["properties"].pop(owned_field)
        schema["required"].remove(owned_field)
    schema["additionalProperties"] = False
    def inline(value):
        if isinstance(value, dict):
            if "$ref" in value:
                return inline(definitions[value["$ref"].rsplit("/", 1)[-1]])
            return {key: inline(child) for key, child in value.items()}
        return [inline(child) for child in value] if isinstance(value, list) else value
    return inline(schema)


ExactReferencePayload = Annotated[dict[str, Any], WithJsonSchema(_pin_schema())]
DefinitionPayload = Annotated[dict[str, Any], WithJsonSchema(_definition_schema())]
