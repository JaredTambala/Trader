"""Code-owned specialist responsibilities for each admitted research purpose.

Provider choices, task admission and public authority context use this same
definition. It describes executable capabilities, never interprets a brief or
decides whether the human has omitted a material rule.
"""

from dataclasses import dataclass
from typing import Literal, get_args


TaskRole = Literal["data_research", "strategy_engineering", "quant_methods_agent"]
TaskWorkKind = Literal["complete", "investigate", "reconcile", "catalogue", "construct", "clarify", "define", "review"]
ResearchPurpose = Literal["strategy_research", "component_authoring"]

EngineeringWork = Literal["complete", "catalogue", "construct"]
MethodsWork = Literal["complete", "investigate", "clarify", "define", "review"]

_WORK_KINDS: dict[TaskRole, tuple[TaskWorkKind, ...]] = {
    "data_research": ("complete", "investigate", "reconcile"),
    "strategy_engineering": get_args(EngineeringWork),
    "quant_methods_agent": get_args(MethodsWork),
}
_PURPOSE_RESPONSIBILITIES: dict[ResearchPurpose, tuple[tuple[TaskRole, str], ...]] = {
    "strategy_research": (
        ("data_research", "Determine exact multi-asset readiness, use approved loading when needed, revalidate after loading, and return canonical snapshot and quality evidence."),
        ("strategy_engineering", "Search and compare implementation versions, then reuse, adapt, or author code and obtain independent admission; do not execute the strategy."),
    ),
    "component_authoring": (
        ("quant_methods_agent", "Investigate approved component sources and clarify original ideas. Given a question, selected definition or failed check, return sourced findings, a question or a formally checked proposal."),
        ("strategy_engineering", "Search, compare and implement exact accepted component meaning under a separate current human work grant; return independent source checks without adopting for the human."),
    ),
}


@dataclass(frozen=True)
class SpecialistResponsibility:
    """One role's permitted work and public responsibility in an admitted purpose."""

    role: TaskRole
    work_kinds: tuple[TaskWorkKind, ...]
    description: str

    def to_dict(self) -> dict[str, object]:
        """Return bounded public facts without changing delegation authority."""
        return {"role": self.role, "work_kinds": list(self.work_kinds), "responsibility": self.description}


def responsibilities_for(purpose: str) -> tuple[SpecialistResponsibility, ...]:
    """Resolve exact supported responsibilities or reject an unknown purpose."""
    if purpose not in _PURPOSE_RESPONSIBILITIES:
        raise ValueError(f"unsupported research purpose: {purpose}")
    return tuple(SpecialistResponsibility(role, _WORK_KINDS[role], description)
                 for role, description in _PURPOSE_RESPONSIBILITIES[purpose])


def task_work_kinds(purpose: str | None) -> dict[TaskRole, tuple[TaskWorkKind, ...]]:
    """Project legal role/work pairs; retained canonical tasks span all purposes."""
    if purpose is None:
        return dict(_WORK_KINDS)
    return {item.role: item.work_kinds for item in responsibilities_for(purpose)}


def validate_task_responsibility(role: str, work_kind: str, *, purpose: str | None) -> None:
    """Reject unsupported role or work before a task can enter dispatch."""
    allowed = task_work_kinds(purpose)
    if role not in allowed:
        raise ValueError(f"specialist role {role} is not admitted for {purpose}")
    if work_kind not in allowed[role]:
        raise ValueError(f"{work_kind} is not valid for role {role}")
