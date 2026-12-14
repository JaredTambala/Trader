"""Project typed agent events onto the common backend diagnostic renderer."""
from collections.abc import Sequence
from dataclasses import dataclass, field
import sys
import json
from typing import TextIO

from trader_logging import LogConfig, RuntimeLogger, Scalar, bind_context
from .events import AgentObservabilityEvent, ObservabilityEventSink

# Public semantic events retain their complete typed projections in recording and
# trace sinks. Console exposes bounded scalar facts, never arbitrary prose.
_FIELDS = frozenset((
    'assignment_id', 'parent_branch_id', 'plan_revision', 'work_kind', 'turn_id',
    'conversation_id', 'parent_attempt_id', 'join_mode',
    'operation', 'lifecycle_operation', 'status', 'tool_name', 'side_effect', 'task_id',
    'duration_ms', 'elapsed_ms', 'artifact_count', 'warning_count', 'error_count',
    'authorized', 'cached', 'reused', 'recovered', 'transition_sequence', 'next_sequence',
    'phase', 'next_phase', 'action', 'build_decision', 'ok', 'command', 'agent_owner',
    'denial_code', 'decision_action', 'decision_receipt_ref', 'checkpoint_digest',
    'finding_count', 'unresolved_question_count', 'material_ambiguity_count', 'task_count',
    'model_calls', 'tool_calls', 'wall_time_ms', 'argument_count', 'evidence_count',
    'schema_name', 'schema_repair', 'model_provider', 'model_name', 'mutations', 'revisions',
))
_COLLECTION_COUNTS = {'evidence_refs': 'visible_evidence_count', 'warning_codes': 'warning_count',
                      'error_codes': 'error_count', 'blocker_codes': 'blocker_count'}


@dataclass
class ConsoleObservabilityEventSink:
    """Render agent semantics with common settings; preserve other typed sinks."""

    config: LogConfig = field(default_factory=LogConfig)
    stream: TextIO = field(default_factory=lambda: sys.stderr)
    runtime_logger: RuntimeLogger = field(init=False)

    def __post_init__(self) -> None:
        """Compose one private common emitter without global handlers."""
        self.runtime_logger = RuntimeLogger('trader_agents', self.config, stream=self.stream)

    def emit(self, event: AgentObservabilityEvent) -> None:
        """Emit safe scalar facts and identities without error or model prose."""
        event = AgentObservabilityEvent.model_validate(event.to_dict())
        correlation = event.correlation
        identities = {key: value for key, value in {
            'operation_id': correlation.call_id or correlation.session_id,
            'session_id': correlation.session_id, 'branch_id': correlation.branch_id,
            'process_id': correlation.process_instance_id, 'call_id': correlation.call_id,
            'delegation_id': correlation.delegation_id, 'attempt_id': correlation.attempt_id,
        }.items() if value is not None}
        fields: dict[str, Scalar] = {
            'sequence': event.sequence, 'authority': event.authority.value,
            'role': correlation.role, 'program_id': correlation.program_id,
            'model_profile_id': correlation.model_profile_id,
            'tool_catalog_id': correlation.tool_catalog_id,
        }
        included = set()
        for key in sorted(_FIELDS):
            value = event.fields.get(key)
            if isinstance(value, (str, int, float, bool)) and (not isinstance(value, str) or 0 < len(value) <= 512):
                if len(fields) < 19:
                    fields[key] = value
                    included.add(key)
        for key, count_name in _COLLECTION_COUNTS.items():
            if isinstance(event.fields.get(key), list):
                values = event.fields[key]
                fields[count_name] = len(values)
                visible = [value for value in values[:4] if isinstance(value, str) and len(value) <= 100]
                preview = json.dumps(visible, ensure_ascii=True)
                if visible and len(preview) <= 512:
                    fields[key] = preview
                included.add(key)
        fields['omitted_field_count'] = len(event.fields.keys() - included)
        if event.error is not None:
            fields.update(error_code=event.error.code, error_category=event.error.category.value,
                          retryable=event.error.retryable)
        try:
            with bind_context(identities, replace=True):
                self.runtime_logger.emit(event.name.value, 'Agent lifecycle observation',
                    level=event.level.value.upper(), fields=fields,
                    allowed_fields=_FIELDS | frozenset(_COLLECTION_COUNTS) | frozenset(_COLLECTION_COUNTS.values()) | frozenset(('sequence', 'authority', 'role', 'program_id',
                        'model_profile_id', 'tool_catalog_id', 'omitted_field_count',
                        'error_code', 'error_category', 'retryable')), timestamp=event.timestamp)
        except (TypeError, ValueError):
            self.runtime_logger.emit('logging.invalid_context', 'Agent diagnostic identity unavailable', level='WARNING')


@dataclass(frozen=True)
class CompositeObservabilityEventSink:
    """Deliver one validated event to every configured sink in order.

    Attributes:
        sinks: Ordered destinations. Any sink failure propagates to the emitter.
    """

    sinks: Sequence[ObservabilityEventSink]

    def __post_init__(self) -> None:
        """Require at least one explicit destination."""
        if not self.sinks:
            raise ValueError("composite observability sink requires a destination")

    def emit(self, event: AgentObservabilityEvent) -> None:
        """Revalidate and detach the event before ordered fan-out."""
        validated = AgentObservabilityEvent.model_validate(event.to_dict())
        for sink in self.sinks:
            sink.emit(validated)
