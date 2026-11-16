"""In-memory component decision transactions for tests and learning examples.

Production composition uses the Postgres adapter. No process-local state in this
adapter claims restart durability or launches authored code.
"""

from threading import RLock

from trader_research.governance.orchestration.component_decisions import (
    ComponentDecisionConflict, ComponentDecisionNotFound, ComponentMutation,
    ComponentWorkingState, validate_component_transition,
)


class InMemoryComponentDecisionStore:
    """Serialize immutable decision values behind one process-local lock."""

    def __init__(self) -> None:
        """Create an empty store without external effects."""
        self._states: dict[str, ComponentWorkingState] = {}
        self._lock = RLock()

    def create(self, state: ComponentWorkingState) -> ComponentWorkingState:
        """Insert an empty lineage or return the exact existing root."""
        if state.revision or state.receipts or state.attempts or state.definition_ref != state.initial_definition_ref:
            raise ComponentDecisionConflict("create requires an empty exact working root")
        with self._lock:
            existing = self._states.setdefault(state.working_id, state)
            if (existing.requested_by, existing.scope_id, existing.initial_definition_ref) != (
                state.requested_by, state.scope_id, state.initial_definition_ref
            ):
                raise ComponentDecisionConflict("working root belongs to another owner or definition")
            return existing

    def load(self, working_id: str) -> ComponentWorkingState:
        """Read an immutable projection without granting dispatch permission."""
        with self._lock:
            try:
                return self._states[working_id]
            except KeyError as exc:
                raise ComponentDecisionNotFound("component working state not found") from exc

    def mutate(self, working_id: str, mutation: ComponentMutation) -> ComponentWorkingState:
        """Commit one callback result only after append-only transition validation."""
        with self._lock:
            previous = self.load(working_id)
            proposed = mutation(previous)
            validate_component_transition(previous, proposed)
            self._states[working_id] = proposed
            return proposed
