"""Deterministic authority, scope, budget, and loop policy for agent actions."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from pydantic import Field

from trader_mcp.protocol.contracts import SideEffect
from trader_research.foundation import json_payload_hash
from trader_research.governance import AgentBudget, ResearchSession

from .catalogue import ToolCatalogue, ToolDefinition
from trader_agents.contracts.domain import (
    AgentPhase,
    AgentRole,
    BudgetUsage,
    CompositeDataScope,
    SpecialistDelegation,
    StrategyBuildContract,
    StrictPublicModel,
)
from trader_agents.contracts.inputs import scope_timestamps_equal
from trader_agents.contracts.component_engineering import ComponentEngineeringRequest


class PolicyViolation(ValueError):
    """Raised when a model proposal crosses deterministic runtime policy."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        """Create one actionable fail-closed policy error."""
        super().__init__(message)
        self.code = code
        self.details = dict(details or {})


class ToolRequest(StrictPublicModel):
    """A normalized native tool command entering deterministic policy."""

    call_id: str = Field(pattern=r"^[A-Za-z0-9_.:-]{1,128}$")
    tool_name: str = Field(min_length=1, max_length=150)
    arguments: dict[str, Any]
    mutation_reason: str | None = Field(default=None, min_length=1, max_length=600)


@dataclass(frozen=True)
class PolicyContext:
    """Trusted state used to authorize one model-proposed tool call.

    Attributes:
        session: Immutable operator-approved research session.
        role: Active model-backed role.
        phase: Current invocation lifecycle phase.
        program_id: Exact admitted program identity.
        tool_catalogue: Code-owned role catalogue.
        usage: Cumulative accepted session resource usage.
        runtime_state: Bounded public lifecycle facts.
        loop_fingerprints: Semantic action fingerprints and prior counts.
        delegation: Owning specialist delegation when applicable.
        data_scope: Exact composite scope for Data Research.
        build_contract: Exact implementation contract for Strategy Engineering.
    """

    session: ResearchSession
    role: AgentRole
    phase: AgentPhase
    program_id: str
    tool_catalogue: ToolCatalogue
    usage: BudgetUsage
    runtime_state: Mapping[str, Any]
    loop_fingerprints: Mapping[str, int]
    delegation: SpecialistDelegation | None = None
    data_scope: CompositeDataScope | None = None
    build_contract: StrategyBuildContract | ComponentEngineeringRequest | None = None


@dataclass(frozen=True)
class AuthorizedToolCall:
    """Deterministically admitted MCP call ready for transport."""

    proposal: ToolRequest
    definition: ToolDefinition
    fingerprint: str


class ToolPolicy:
    """Fail-closed policy over model-proposed MCP operations."""

    def authorize(
        self,
        proposal: ToolRequest,
        context: PolicyContext,
    ) -> AuthorizedToolCall:
        """Authorize one exact model-proposed MCP call.

        Args:
            proposal: Strict model output naming an MCP operation and arguments.
            context: Trusted session, role, phase, lifecycle, and budget state.

        Returns:
            Authorized call carrying code-owned operation metadata.

        Raises:
            PolicyViolation: If any authority, scope, lifecycle, budget, or
                loop rule fails.
        """
        self._validate_session_pins(context)
        try:
            definition = context.tool_catalogue.resolve(
                context.role,
                proposal.tool_name,
            )
        except KeyError as exc:
            raise PolicyViolation("tool_not_allowed", str(exc)) from exc
        available = context.tool_catalogue.available(
            role=context.role,
            phase=context.phase,
            approval_policy=context.session.approval_policy,
        )
        if definition not in available:
            raise PolicyViolation(
                "tool_not_available",
                f"{proposal.tool_name} is unavailable in phase {context.phase.value}",
            )
        if (
            definition.side_effect is not SideEffect.READ_ONLY
            and not proposal.mutation_reason
        ):
            raise PolicyViolation(
                "mutation_reason_required",
                "mutating MCP calls require a public mutation reason",
            )
        self._validate_budget(definition, context)
        self._validate_delegation(definition, context)
        self._validate_role_scope(proposal, definition, context)
        fingerprint = json_payload_hash(
            {
                "role": context.role.value,
                "phase": context.phase.value,
                "tool_name": proposal.tool_name,
                "arguments": proposal.arguments,
            }
        )
        prior_count = int(context.loop_fingerprints.get(fingerprint, 0))
        if prior_count >= max(1, context.session.budget.max_revisions):
            raise PolicyViolation(
                "low_information_loop",
                "materially equivalent action exceeded the revision limit",
                details={"fingerprint": fingerprint, "prior_count": prior_count},
            )
        return AuthorizedToolCall(
            proposal=proposal,
            definition=definition,
            fingerprint=fingerprint,
        )

    @staticmethod
    def _validate_session_pins(context: PolicyContext) -> None:
        """Require exact program, model, and tool-catalogue session pins."""
        if context.program_id not in context.session.agent_program_ids:
            raise PolicyViolation(
                "program_not_admitted",
                "active agent program is not admitted by the research session",
            )
        if context.session.tool_catalog_id != context.tool_catalogue.catalogue_id:
            raise PolicyViolation(
                "tool_catalogue_drift",
                "runtime tool catalogue does not match the research session",
            )

    @staticmethod
    def _validate_budget(
        definition: ToolDefinition,
        context: PolicyContext,
    ) -> None:
        """Reject calls that would exceed session tool/mutation budgets."""
        budget = context.session.budget
        if context.usage.tool_calls + 1 > budget.max_tool_calls:
            raise PolicyViolation(
                "tool_budget_exhausted", "tool-call budget is exhausted"
            )
        if (
            definition.side_effect is not SideEffect.READ_ONLY
            and context.usage.mutations + 1 > budget.max_mutations
        ):
            raise PolicyViolation(
                "mutation_budget_exhausted", "mutation budget is exhausted"
            )
        if context.usage.total_tokens > budget.max_tokens:
            raise PolicyViolation("token_budget_exhausted", "token budget is exhausted")
        if context.usage.duration_ms > budget.max_duration_seconds * 1_000:
            raise PolicyViolation(
                "duration_budget_exhausted", "duration budget is exhausted"
            )

    @staticmethod
    def _validate_delegation(
        definition: ToolDefinition,
        context: PolicyContext,
    ) -> None:
        """Require specialist calls to remain inside delegated side effects."""
        if context.role is AgentRole.RESEARCH_COORDINATOR:
            if context.delegation is not None:
                raise PolicyViolation(
                    "unexpected_delegation",
                    "coordinator tool calls cannot borrow specialist delegation authority",
                )
            return
        if context.delegation is None:
            raise PolicyViolation(
                "delegation_required",
                "specialist MCP calls require an admitted delegation",
            )
        if context.delegation.task.role != context.role.value:
            raise PolicyViolation(
                "delegation_role_mismatch",
                "delegation role does not match the active specialist",
            )
        if (
            definition.side_effect.value
            not in context.delegation.permitted_side_effects
        ):
            raise PolicyViolation(
                "side_effect_not_delegated",
                f"{definition.side_effect.value} is outside delegated authority",
            )
        if context.usage.tool_calls + 1 > context.delegation.reserved_tool_calls:
            raise PolicyViolation(
                "delegation_tool_budget_exhausted",
                "specialist tool-call reservation is exhausted",
            )
        if context.usage.total_tokens > context.delegation.reserved_tokens:
            raise PolicyViolation(
                "delegation_token_budget_exhausted",
                "specialist token reservation is exhausted",
            )

    def _validate_role_scope(
        self,
        proposal: ToolRequest,
        definition: ToolDefinition,
        context: PolicyContext,
    ) -> None:
        """Dispatch role-specific scope and lifecycle checks."""
        if context.role is AgentRole.DATA_RESEARCH:
            self._validate_data_scope(proposal, definition, context)
        elif context.role is AgentRole.STRATEGY_ENGINEERING:
            self._validate_strategy_lifecycle(proposal, context)
        elif context.role is AgentRole.RESEARCH_COORDINATOR:
            self._validate_coordinator_call(proposal, context)

    @staticmethod
    def _validate_data_scope(
        proposal: ToolRequest,
        definition: ToolDefinition,
        context: PolicyContext,
    ) -> None:
        """Reject Data calls outside the exact composite scope."""
        scope = context.data_scope
        if scope is None:
            raise PolicyViolation(
                "data_scope_required", "Data Research requires a composite scope"
            )
        if scope.session_id != context.session.session_id:
            raise PolicyViolation(
                "data_scope_session_mismatch", "Data scope belongs to another session"
            )
        if proposal.tool_name in {MCP_HEALTH, MCP_CONFIG}:
            return
        if proposal.tool_name == "data_ensure_loaded" and not scope.loading_approved:
            raise PolicyViolation(
                "data_loading_not_approved",
                "composite Data scope does not approve loading",
            )
        if proposal.tool_name == "data_ensure_loaded":
            _validate_data_acquisition(proposal, context, scope)
        if proposal.tool_name == "data_create_research_snapshot":
            _require_argument(
                proposal.arguments,
                "requested_by",
                context.session.session_id,
            )
            _require_argument(
                proposal.arguments,
                "actor",
                "Data Research Agent",
            )
        arguments = proposal.arguments
        requested_symbols = _string_sequence(arguments.get("symbols"), "symbols")
        if requested_symbols:
            allowed_symbols = {
                symbol for item in scope.items for symbol in item.symbols
            }
            outside = set(requested_symbols) - allowed_symbols
            if outside:
                raise PolicyViolation(
                    "data_scope_expansion",
                    "Data call contains symbols outside approved scope",
                    details={"outside_symbols": sorted(outside)},
                )
        provider = arguments.get("provider")
        if provider is not None:
            permitted = {
                item_provider
                for item in scope.items
                for item_provider in item.permitted_providers
            }
            if str(provider) not in permitted:
                raise PolicyViolation(
                    "data_provider_not_approved",
                    "Data call provider is outside the acquisition envelope",
                )
        for key in ("timeframe", "start", "end", "asset_class"):
            value = arguments.get(key)
            if value is None:
                continue
            matches_scope = any(
                (
                    scope_timestamps_equal(value, getattr(item, key))
                    if key in {"start", "end"}
                    else str(getattr(item, key)) == str(value)
                )
                for item in scope.items
            )
            if not matches_scope:
                raise PolicyViolation(
                    "data_scope_mismatch",
                    f"Data call {key} is outside approved scope",
                )
        if (
            definition.side_effect is not SideEffect.READ_ONLY
            and not proposal.mutation_reason
        ):
            raise PolicyViolation(
                "mutation_reason_required",
                "mutating Data call requires a public mutation reason",
            )

    @staticmethod
    def _validate_strategy_lifecycle(
        proposal: ToolRequest,
        context: PolicyContext,
    ) -> None:
        """Enforce catalogue-first, workspace, package, and admission ordering."""
        contract = context.build_contract
        if isinstance(contract, ComponentEngineeringRequest):
            _validate_component_lifecycle(proposal, context)
            return
        if contract is None:
            raise PolicyViolation(
                "build_contract_required",
                "Strategy Engineering requires an accepted build contract",
            )
        if contract.session_id != context.session.session_id:
            raise PolicyViolation(
                "build_contract_session_mismatch",
                "build contract belongs to another research session",
            )
        name = proposal.tool_name
        state = context.runtime_state
        if name in {MCP_HEALTH, MCP_CONFIG}:
            return
        definition = context.tool_catalogue.resolve(context.role, name)
        if definition.side_effect is not SideEffect.READ_ONLY:
            if not proposal.mutation_reason:
                raise PolicyViolation(
                    "mutation_reason_required",
                    "mutating Strategy call requires a public mutation reason",
                )
        if name in {
            "research_get_implementation",
            "research_compare_implementation",
        } and not state.get("catalogue_searched"):
            raise PolicyViolation(
                "catalogue_search_required",
                "implementation resolution/comparison requires prior catalogue search",
            )
        if name == "coding_create_workspace":
            if state.get("build_decision") not in {"adapt", "author"}:
                raise PolicyViolation(
                    "build_decision_required",
                    "workspace creation requires an adapt or author decision",
                )
            _require_argument(
                proposal.arguments,
                "build_contract_id",
                contract.contract_id,
            )
            _require_argument(
                proposal.arguments,
                "attempt_id",
                str(state.get("candidate_attempt_id") or ""),
            )
        workspace_operations = {
            "coding_get_workspace",
            "coding_get_candidate_write_status",
            "coding_search_repository",
            "coding_read_repository_file",
            "coding_write_candidate_file",
            "coding_read_candidate_file",
            "coding_resolve_dependencies",
            "coding_run_check",
            "coding_package_candidate",
            "coding_destroy_workspace",
        }
        if name in workspace_operations and name not in {
            "coding_search_repository",
            "coding_read_repository_file",
        }:
            workspace_id = str(state.get("workspace_id") or "")
            if not workspace_id:
                raise PolicyViolation(
                    "workspace_required",
                    f"{name} requires an active workspace",
                )
            _require_argument(proposal.arguments, "workspace_id", workspace_id)
        if name == "coding_package_candidate" and not state.get("checks_passed"):
            raise PolicyViolation(
                "candidate_checks_required",
                "candidate packaging requires at least one passed isolated check",
            )
        if name.startswith("research_register_") and not state.get("package_id"):
            raise PolicyViolation(
                "candidate_package_required",
                "implementation registration requires an exact candidate package",
            )
        if name.startswith("research_register_"):
            if proposal.arguments.get("source_code") is not None:
                raise PolicyViolation(
                    "direct_registration_source_forbidden",
                    "Strategy Engineering must register the immutable package identity, not relay source text",
                )
            _require_argument(
                proposal.arguments,
                "candidate_package_id",
                str(state.get("package_id") or ""),
            )
            _require_argument(proposal.arguments, "name", contract.name)
            dependencies = set(
                _string_sequence(
                    proposal.arguments.get("dependencies"),
                    "dependencies",
                )
            )
            outside_dependencies = dependencies - set(contract.permitted_dependencies)
            if outside_dependencies:
                raise PolicyViolation(
                    "dependency_scope_expansion",
                    "registration includes dependencies outside the build contract",
                    details={"dependencies": sorted(outside_dependencies)},
                )
            metadata = proposal.arguments.get("metadata")
            if not isinstance(metadata, Mapping):
                raise PolicyViolation(
                    "package_metadata_required",
                    "registration metadata must identify the candidate package",
                )
            if metadata.get("candidate_package_id") != state.get("package_id"):
                raise PolicyViolation(
                    "package_identity_mismatch",
                    "registration metadata does not match the accepted package",
                )
            _require_argument(
                proposal.arguments,
                "requested_by",
                context.session.session_id,
            )
            _require_argument(
                proposal.arguments,
                "actor",
                "Strategy Engineering Agent",
            )
        if name.startswith("research_validate_"):
            implementation_ref = str(state.get("implementation_ref") or "")
            if not implementation_ref:
                raise PolicyViolation(
                    "implementation_ref_required",
                    "independent admission requires an exact implementation ref",
                )
            supplied = {
                str(proposal.arguments.get("implementation_version_id") or ""),
                str(proposal.arguments.get("implementation_version_uri") or ""),
            }
            supplied.discard("")
            if supplied != {implementation_ref}:
                raise PolicyViolation(
                    "implementation_ref_mismatch",
                    "admission input does not match the registered implementation",
                )
            _require_argument(
                proposal.arguments,
                "requested_by",
                context.session.session_id,
            )
            _require_argument(
                proposal.arguments,
                "actor",
                "Strategy Engineering Agent",
            )

    @staticmethod
    def _validate_coordinator_call(
        proposal: ToolRequest,
        context: PolicyContext,
    ) -> None:
        """Keep coordinator persistence and reads bound to its own session."""
        arguments = proposal.arguments
        if proposal.tool_name == "research_create_agent_session":
            session_payload = arguments.get("session")
            if not isinstance(session_payload, Mapping):
                raise PolicyViolation(
                    "session_payload_required",
                    "session creation requires a structured session payload",
                )
            if session_payload.get("session_id") != context.session.session_id:
                raise PolicyViolation(
                    "session_identity_mismatch",
                    "coordinator cannot create a different research session",
                )
        if proposal.tool_name == "research_get_agent_session":
            session_ref = str(arguments.get("session_ref") or "")
            allowed = {
                context.session.session_id,
                f"research://postgres/research_session/{context.session.session_id}",
            }
            if session_ref not in allowed:
                raise PolicyViolation(
                    "session_identity_mismatch",
                    "coordinator can resolve only its owning research session",
                )
        if proposal.tool_name == "research_record_agent_decision":
            receipt = arguments.get("receipt")
            if not isinstance(receipt, Mapping):
                raise PolicyViolation(
                    "decision_receipt_required",
                    "decision recording requires a structured receipt",
                )
            if receipt.get("session_id") != context.session.session_id:
                raise PolicyViolation(
                    "session_identity_mismatch",
                    "coordinator cannot record a decision for another session",
                )
            if receipt.get("program_id") != context.program_id:
                raise PolicyViolation(
                    "program_identity_mismatch",
                    "decision receipt program does not match the coordinator",
                )
            if receipt.get("model_profile_id") != context.session.model_profile_id:
                raise PolicyViolation(
                    "model_identity_mismatch",
                    "decision receipt model does not match the session",
                )


def _validate_data_acquisition(
    proposal: ToolRequest,
    context: PolicyContext,
    scope: CompositeDataScope,
) -> None:
    """Require costed dry-run evidence before provider-backed mutation."""
    arguments = proposal.arguments
    mode = str(arguments.get("mode") or "").strip().lower()
    dry_run = arguments.get("dry_run", True)
    if not isinstance(dry_run, bool):
        raise PolicyViolation(
            "invalid_tool_arguments",
            "data_ensure_loaded dry_run must be a boolean",
        )
    mutating = mode == "sample" or (mode == "backfill" and not dry_run)
    if mutating:
        _require_argument(
            arguments,
            "requested_by",
            context.session.session_id,
        )
        _require_argument(arguments, "actor", "Data Research Agent")
        if not str(arguments.get("operation_id") or "").strip():
            raise PolicyViolation(
                "data_operation_id_required",
                "mutating Data loading requires a runtime-bound operation ID",
            )
    if mode != "backfill":
        return
    if dry_run:
        if arguments.get("acquisition_plan_id") is not None:
            raise PolicyViolation(
                "unexpected_acquisition_plan",
                "dry-run planning cannot claim a prior acquisition plan",
            )
        return
    plan = context.runtime_state.get("acquisition_plan")
    if not isinstance(plan, Mapping):
        raise PolicyViolation(
            "acquisition_plan_required",
            "provider-backed loading requires a successful matching dry run",
        )
    plan_id = str(plan.get("plan_id") or "")
    _require_argument(arguments, "acquisition_plan_id", plan_id)
    estimated_cost = plan.get("estimated_cost")
    if (
        isinstance(estimated_cost, bool)
        or not isinstance(estimated_cost, (int, float))
        or estimated_cost < 0
    ):
        raise PolicyViolation(
            "invalid_acquisition_estimate",
            "accepted acquisition plan has no valid estimated cost",
        )
    if scope.max_loading_cost is None:
        raise PolicyViolation(
            "loading_cost_envelope_required",
            "provider-backed loading requires max_loading_cost",
        )
    if float(estimated_cost) > scope.max_loading_cost:
        raise PolicyViolation(
            "loading_cost_exceeded",
            "estimated acquisition cost exceeds the approved envelope",
            details={
                "estimated_cost": float(estimated_cost),
                "max_loading_cost": scope.max_loading_cost,
            },
        )


@dataclass
class ExecutionBudget:
    """Transient measured outcome under one already checkpointed allowance."""

    ceiling: BudgetUsage
    usage: BudgetUsage | None = None


_execution_limit: ContextVar[ExecutionBudget | None] = ContextVar("agent_execution_budget", default=None)


@contextmanager
def execution_budget_limit(ceiling: BudgetUsage):
    """Apply one checkpointed node's allowance without creating another ledger."""
    execution = ExecutionBudget(ceiling)
    token = _execution_limit.set(execution)
    try:
        yield execution
    finally:
        _execution_limit.reset(token)


@dataclass
class BudgetLedger:
    """Mutable in-process ledger for accepted model and MCP resource use."""

    budget: AgentBudget
    usage: BudgetUsage = field(default_factory=BudgetUsage)
    duration_limit_ms: int | None = None

    @property
    def remaining_duration_ms(self) -> int:
        """Return unspent accumulated external-work time, including any sublimit."""
        ceiling = self.budget.max_duration_seconds * 1_000
        if self.duration_limit_ms is not None:
            ceiling = min(ceiling, self.duration_limit_ms)
        execution = _execution_limit.get()
        if execution is not None:
            ceiling = min(ceiling, execution.ceiling.duration_ms)
        return max(0, ceiling - self.usage.duration_ms)

    def ensure_model_call_available(self) -> None:
        """Reject a provider call before it crosses a hard call ceiling."""
        if self.usage.model_calls + 1 > self.budget.max_model_calls:
            raise PolicyViolation(
                "model_budget_exhausted",
                "model-call budget is exhausted",
            )
        if self.usage.total_tokens >= self.budget.max_tokens:
            raise PolicyViolation(
                "token_budget_exhausted",
                "token budget is exhausted",
            )
        if self.remaining_duration_ms <= 0:
            raise PolicyViolation(
                "duration_budget_exhausted",
                "duration budget is exhausted",
            )
        execution = _execution_limit.get()
        if execution is not None and (self.usage.model_calls >= execution.ceiling.model_calls
                or self.usage.total_tokens >= execution.ceiling.total_tokens):
            raise PolicyViolation("execution_budget_exhausted", "checkpointed model allowance is exhausted")

    def ensure_tool_call_available(self, *, side_effect: SideEffect | None = None) -> None:
        """Fence a tool before it can cross remaining time or call authority."""
        if self.remaining_duration_ms <= 0:
            raise PolicyViolation("duration_budget_exhausted", "duration budget is exhausted")
        execution = _execution_limit.get()
        ceiling = min(self.budget.max_tool_calls, execution.ceiling.tool_calls) if execution else self.budget.max_tool_calls
        if self.usage.tool_calls >= ceiling:
            raise PolicyViolation("tool_budget_exhausted", "tool-call allowance is exhausted")
        if side_effect is not None and side_effect is not SideEffect.READ_ONLY:
            mutations = min(self.budget.max_mutations, execution.ceiling.mutations) if execution else self.budget.max_mutations
            if self.usage.mutations >= mutations:
                raise PolicyViolation("mutation_budget_exhausted", "live mutating-call allowance is exhausted")

    def ensure_revision_available(self) -> None:
        """Reject a repeated action before dispatch when its reserved revision is spent."""
        execution = _execution_limit.get()
        ceiling = min(self.budget.max_revisions, execution.ceiling.revisions) if execution else self.budget.max_revisions
        if self.usage.revisions >= ceiling:
            raise PolicyViolation("revision_budget_exhausted", "Repeated-action allowance is exhausted.")

    def record_model_call(
        self,
        *,
        input_tokens: int,
        output_tokens: int,
        duration_ms: int,
    ) -> BudgetUsage:
        """Record one completed model call and enforce hard limits."""
        candidate = self.usage.model_copy(
            update={
                "model_calls": self.usage.model_calls + 1,
                "input_tokens": self.usage.input_tokens + input_tokens,
                "output_tokens": self.usage.output_tokens + output_tokens,
                "duration_ms": self.usage.duration_ms + duration_ms,
            }
        )
        self.usage = candidate
        self._validate(candidate)
        return candidate

    def record_tool_call(
        self,
        *,
        side_effect: SideEffect,
        duration_ms: int,
    ) -> BudgetUsage:
        """Record one accepted MCP call and enforce hard limits."""
        candidate = self.usage.model_copy(
            update={
                "tool_calls": self.usage.tool_calls + 1,
                "duration_ms": self.usage.duration_ms + duration_ms,
                "mutations": self.usage.mutations
                + (0 if side_effect is SideEffect.READ_ONLY else 1),
            }
        )
        self.usage = candidate
        self._validate(candidate)
        return candidate

    def record_revision(self) -> BudgetUsage:
        """Record one material model/tool loop revision."""
        candidate = self.usage.model_copy(
            update={"revisions": self.usage.revisions + 1}
        )
        self.usage = candidate
        self._validate(candidate)
        return candidate

    def record_external_duration(self, duration_ms: int) -> BudgetUsage:
        """Charge supporting network work without inventing a model/tool call."""
        self.usage = self.usage.model_copy(update={"duration_ms": self.usage.duration_ms + duration_ms})
        self._validate(self.usage)
        return self.usage

    def merge(self, usage: BudgetUsage) -> BudgetUsage:
        """Merge one completed invocation into cumulative session usage."""
        candidate = BudgetUsage(
            model_calls=self.usage.model_calls + usage.model_calls,
            tool_calls=self.usage.tool_calls + usage.tool_calls,
            input_tokens=self.usage.input_tokens + usage.input_tokens,
            output_tokens=self.usage.output_tokens + usage.output_tokens,
            duration_ms=self.usage.duration_ms + usage.duration_ms,
            mutations=self.usage.mutations + usage.mutations,
            revisions=self.usage.revisions + usage.revisions,
        )
        self.usage = candidate
        self._validate(candidate)
        return candidate

    def _validate(self, usage: BudgetUsage) -> None:
        """Reject usage beyond the immutable session budget."""
        execution = _execution_limit.get()
        if execution is not None:
            execution.usage = usage
        exceeded = []
        if usage.model_calls > self.budget.max_model_calls:
            exceeded.append("model_calls")
        if usage.tool_calls > self.budget.max_tool_calls:
            exceeded.append("tool_calls")
        if usage.total_tokens > self.budget.max_tokens:
            exceeded.append("tokens")
        duration_limit = self.budget.max_duration_seconds * 1_000
        if self.duration_limit_ms is not None:
            duration_limit = min(duration_limit, self.duration_limit_ms)
        execution = _execution_limit.get()
        if execution is not None:
            duration_limit = min(duration_limit, execution.ceiling.duration_ms)
        if usage.duration_ms > duration_limit:
            exceeded.append("duration")
        if usage.mutations > self.budget.max_mutations:
            exceeded.append("mutations")
        if usage.revisions > self.budget.max_revisions:
            exceeded.append("revisions")
        if execution is not None:
            for name in ("model_calls", "tool_calls", "mutations", "revisions"):
                if getattr(usage, name) > getattr(execution.ceiling, name):
                    exceeded.append("execution_" + name)
            if usage.total_tokens > execution.ceiling.total_tokens:
                exceeded.append("execution_tokens")
        if exceeded:
            raise PolicyViolation(
                "session_budget_exceeded",
                "session budget exceeded: " + ", ".join(exceeded),
            )


MCP_HEALTH = "mcp_health"
MCP_CONFIG = "mcp_get_config"


_COMPONENT_READS = frozenset({
    "research_get_component_work", "research_get_component_brief", "research_get_component_attempt",
    "research_get_component_receipt", "research_get_component",
})
_COMPONENT_CATALOGUE = frozenset({
    "research_search_implementations", "research_get_implementation", "research_compare_implementation",
})
_COMPONENT_WORKSPACE = frozenset({
    "coding_get_workspace", "coding_get_candidate_write_status", "coding_search_repository", "coding_read_repository_file",
    "coding_write_candidate_file", "coding_read_candidate_file", "coding_resolve_dependencies",
    "coding_run_check", "coding_package_candidate", "coding_destroy_workspace",
})


def component_tool_allowed(name: str) -> bool:
    """Expose and authorize the same closed set of pure-component capabilities."""
    return name in (_COMPONENT_READS | _COMPONENT_CATALOGUE | _COMPONENT_WORKSPACE | {
        MCP_HEALTH, MCP_CONFIG, "coding_create_workspace", "research_submit_python_revision",
    })


def _validate_component_lifecycle(proposal: ToolRequest, context: PolicyContext) -> None:
    """Fence pure-component work to current canonical meaning and bounded human authority."""
    request = context.build_contract
    assert isinstance(request, ComponentEngineeringRequest)
    if request.session_id != context.session.session_id or context.delegation is None:
        raise PolicyViolation("component_context_mismatch", "component invocation requires its exact session and delegation")
    name, args, state = proposal.tool_name, proposal.arguments, context.runtime_state
    if not component_tool_allowed(name):
        raise PolicyViolation("component_capability_forbidden", "component Engineering cannot change meaning, authority or use strategy admission")
    if name in {"research_get_component", "research_get_component_brief"}:
        readable = [request.pins.definition_ref.to_dict()]
        if name == "research_get_component" and state.get("component_brief_verified"):
            readable.extend(state.get("child_definition_refs", ()))
        if args.get("definition_ref") not in readable:
            raise PolicyViolation("component_pin_mismatch", "component read must preserve the exact delegated meaning")
        if name == "research_get_component_brief" and args.get("formal_report_ref") != request.pins.formal_report_ref.to_dict():
            raise PolicyViolation("component_pin_mismatch", "component brief must preserve its independent formal report")
    if name in _COMPONENT_READS | {MCP_HEALTH, MCP_CONFIG, "coding_destroy_workspace"}:
        if name == "coding_destroy_workspace":
            _require_argument(args, "workspace_id", str(state.get("workspace_id") or ""))
        return
    if not state.get("component_brief_verified") or not state.get("component_authority_verified"):
        raise PolicyViolation("component_prerequisite_required", "read the exact accepted brief and current human work authority before construction")
    if name == "research_search_implementations":
        if args.get("implementation_kinds") != [state["component_kind"]]:
            raise PolicyViolation("component_kind_mismatch", "search must use the actual canonical component kind")
    elif name in _COMPONENT_CATALOGUE and not state.get("catalogue_searched"):
        raise PolicyViolation("catalogue_search_required", "inspect catalogue results before resolving or comparing candidates")
    if name == "coding_create_workspace":
        if state.get("build_decision") not in {"adapt", "author"} or int(state.get("remaining_attempts", 0)) < 1:
            raise PolicyViolation("component_construction_not_authorized", "construction requires a recorded build choice and remaining human work budget")
        if state.get("workspace_id") and not state.get("workspace_destroyed"):
            raise PolicyViolation("workspace_cleanup_required", "destroy the previous workspace before constructing another")
        _require_argument(args, "build_contract_id", request.contract_id)
        _require_argument(args, "attempt_id", context.delegation.attempt_id)
        revision = args.get("candidate_revision")
        if type(revision) is not int or revision != state.get("repair_count", 0):
            raise PolicyViolation("candidate_revision_mismatch", "Workspace creation must preserve the exact authorized revision.")
    if name in _COMPONENT_WORKSPACE - {"coding_search_repository", "coding_read_repository_file"}:
        _require_argument(args, "workspace_id", str(state.get("workspace_id") or ""))
    if name == "coding_package_candidate" and not state.get("checks_passed"):
        raise PolicyViolation("candidate_checks_required", "packaging requires an actual passed isolated candidate check")
    if name == "research_submit_python_revision":
        if context.phase is not AgentPhase.ADMIT or not state.get("package_id"):
            raise PolicyViolation("candidate_package_required", "source submission requires an exact checked inert package")
        expected = {
            "candidate_package_id": state["package_id"], "name": state["component_name"],
            "implementation_kind": state["component_kind"], "definition_ref": request.pins.definition_ref.to_dict(),
            "formal_report_ref": request.pins.formal_report_ref.to_dict(),
            "expected_revision": state["expected_working_revision"],
            "operation_key": state["submission_operation_key"],
            "previous_implementation_ref": state.get("repair_predecessor"),
        }
        if any(args.get(key) != value for key, value in expected.items()):
            raise PolicyViolation("component_submission_mismatch", "source submission differs from its accepted meaning, predecessor or reserved operation")
        timeout = args.get("timeout_seconds")
        if type(timeout) is not int or not 1 <= timeout <= state["max_wall_time_seconds"]:
            raise PolicyViolation("component_deadline_exceeded", "submission must fit the actual human authoring deadline")
        if not state.get("pending_submission") and int(state.get("remaining_attempts", 0)) < 1:
            raise PolicyViolation("component_authoring_exhausted", "human source-check budget is exhausted")


def _string_sequence(value: object, label: str) -> tuple[str, ...]:
    """Normalize an optional JSON string sequence."""
    if value is None:
        return ()
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise PolicyViolation("invalid_tool_arguments", f"{label} must be a list")
    normalized = tuple(str(item).strip() for item in value)
    if any(not item for item in normalized):
        raise PolicyViolation(
            "invalid_tool_arguments", f"{label} contains an empty value"
        )
    return normalized


def _require_argument(
    arguments: Mapping[str, Any],
    key: str,
    expected: str,
) -> None:
    """Require one exact lifecycle-bound model argument."""
    if not expected or str(arguments.get(key) or "") != expected:
        raise PolicyViolation(
            "lifecycle_identity_mismatch",
            f"tool argument {key} does not match accepted runtime state",
        )
