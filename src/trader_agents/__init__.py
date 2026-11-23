"""Model-backed research coordination over role-scoped Trader MCP tools.

The package owns model programs, public contracts, deterministic runtime
policy, LangGraph wiring, and operational checkpointing. It does not own
research evidence, deterministic domain services, or live-trading authority.
"""

from importlib.util import find_spec as _find_spec

if any(_find_spec(module) is None for module in ['langgraph', 'mcp']):
    raise ImportError("Install trader[agents] to use this optional integration")


from trader_agents.checkpointing.session_writer import (
    SessionWriterBusyError,
    SessionWriterLostError,
)

from .mcp.catalogue import ToolCatalogue, ToolDefinition, first_slice_tool_catalogue
from .contracts.component_engineering import ComponentEngineeringRequest
from .contracts.authoring import AuthoringDecision, AuthoringHostPolicy, AuthoringInvocation, SnapshotExplanation
from .application.conversation import ConversationAuthoringWorker
from .contracts.methods import (
    MethodsRequest, MethodsFinal, MethodsQuestion, MethodsQuestionAnswer, MethodsRule,
    ComponentResearchEntry, MethodsInterface, MethodsAuthority, MethodsLimits,
)
from .specialists.quantitative_methods import QuantitativeMethodsAgent
from .checkpointing import (
    CHECKPOINT_DSN_ENV,
    AgentCheckpointState,
    CheckpointConfigurationError,
    agent_checkpoint_digest,
    agent_public_state,
    build_agent_checkpoint_state,
    checkpoint_safe_observation,
    checkpoint_dsn_from_env,
    checkpoint_runtime_summary,
    coordinator_thread_config,
    open_postgres_checkpointer,
    specialist_thread_config,
    validate_agent_checkpoint_state,
)
from .contracts.domain import (
    AgentPhase,
    AgentRole,
    AgenticSliceResult,
    AgendaTaskProposal,
    BudgetUsage,
    CanonicalEvidenceRef,
    CompositeDataScope,
    CoordinatorAction,
    CoordinatorAgenda,
    StrategyResearchAgenda,
    CoordinatorDecision,
    DataInputRole,
    DataScopeItem,
    ParameterContract,
    OperatorInterrupt,
    OperatorCancellation,
    OperatorInterruption,
    OperatorResponse,
    PublicIssue,
    SpecialistDelegation,
    SpecialistConclusion,
    SpecialistReturn,
    SpecialistStatus,
    StrategyBuildContract,
    ToolObservation,
    build_delegation,
    build_specialist_return,
)
from .coordination.coordinator import ResearchCoordinator

from .contracts.inputs import (
    SessionInputError,
    composite_data_scope_from_session,
    strategy_build_contract_from_session,
    validate_runtime_pins,
)
from .specialists.data_research import DataResearchAgent
from .mcp.runtime import McpExecutionResult
from .observability.events import (
    OBSERVABILITY_SCHEMA_VERSION,
    AgentErrorCategory,
    AgentEventAuthority,
    AgentEventCorrelation,
    AgentEventError,
    AgentEventLevel,
    AgentEventName,
    AgentObservabilityEvent,
    NoOpObservabilityEventSink,
    ObservabilityEventSink,
    ProjectionDetail,
    RecordingObservabilityEventSink,
    build_agent_observability_event,
    validate_agent_event_stream,
    validate_observability_fields,
)
from .observability.console import (
    CompositeObservabilityEventSink,
    ConsoleObservabilityEventSink,
)
from .observability.emitter import AgentEventEmitter, EventClock
from .observability.trajectory import (
    RetainedCheckpoint,
    RetainedTrajectory,
    RetainedTrajectorySink,
    RetainedTrajectoryUnavailable,
    verify_retained_trajectory,
)
from .observability.evidence_graph import (
    EvidenceEdge,
    EvidenceGraphStore,
    EvidenceGraphUnavailable,
    EvidenceNode,
    EvidenceStatus,
    SessionEvidenceGraph,
    verify_session_evidence_graph,
)
from .observability.evidence_resolution import (
    ResolvedReviewArtifact,
    ReviewArtifactResolution,
    ReviewAssessmentStatus,
    SessionReviewResolution,
    resolve_session_review_evidence,
)
from .observability.projections import (
    project_budget_usage,
    project_checkpoint,
    project_coordinator_agenda,
    project_coordinator_decision,
    project_specialist_return,
    project_terminal_result,
    project_tool_observation,
)
from .mcp.policy import (
    AuthorizedToolCall,
    BudgetLedger,
    PolicyContext,
    PolicyViolation,
    ToolPolicy,
)
from .model_runtime.profiles import (
    OPENAI_MODEL_PROFILE_ID,
    OPENROUTER_GPT54_MINI_MODEL_PROFILE_ID,
    OPENROUTER_GPT55_MODEL_PROFILE_ID,
    QWEN27_EVALUATION_MODEL_PROFILE_ID,
    OllamaRuntimeOptions,
    AgentProgram,
    AgentProgramRegistry,
    ModelProfile,
    ModelProfileRegistry,
    development_model_profiles,
)
from .model_runtime.programs import first_slice_programs
from .coordination.scheduler import (
    BudgetReservation,
    ScheduledTask,
    SchedulingError,
    compute_ready_set,
)
from .application.runtime import (
    AgentRunOutcome,
    AgenticResearchRuntime,
    runtime_from_environment,
    runtime_manifest,
)

from .specialists.strategy_engineering import StrategyEngineeringAgent
from .mcp.client import McpSessionBinding, open_stdio_role_session
from .observability.tracing import (
    MlflowTraceSink,
    NoOpTraceSink,
    RecordingTraceSink,
    TraceCorrelation,
    TraceSink,
)

__all__ = [
    "ConversationAuthoringWorker",
    "AuthoringHostPolicy",
    "AuthoringInvocation",
    "AuthoringDecision",
    "open_chat_model",
    "response_format_for",
    "SnapshotExplanation",
    "QuantitativeMethodsAgent",
    "MethodsRequest",
    "MethodsFinal",
    "MethodsQuestion",
    "MethodsQuestionAnswer",
    "MethodsRule",
    "ComponentResearchEntry",
    "MethodsInterface",
    "MethodsAuthority",
    "MethodsLimits",

    "SessionWriterBusyError",
    "SessionWriterLostError",
    "CHECKPOINT_DSN_ENV",
    "AgentCheckpointState",
    "AgentErrorCategory",
    "AgentEventAuthority",
    "AgentEventCorrelation",
    "AgentEventError",
    "AgentEventLevel",
    "AgentEventName",
    "AgentEventEmitter",
    "AgentPhase",
    "AgentProgram",
    "AgentProgramRegistry",
    "AgentRole",
    "AgentRunOutcome",
    "AgenticResearchRuntime",
    "AgenticSliceResult",
    "AgentObservabilityEvent",
    "AgendaTaskProposal",
    "AuthorizedToolCall",
    "BudgetLedger",
    "BudgetReservation",
    "BudgetUsage",
    "CanonicalEvidenceRef",
    "CheckpointConfigurationError",
    "CompositeDataScope",
    "CompositeObservabilityEventSink",
    "ConsoleObservabilityEventSink",
    "CoordinatorAction",
    "CoordinatorAgenda",
    "StrategyResearchAgenda",
    "CoordinatorDecision",
    "DataInputRole",
    "DataResearchAgent",
    "DataScopeItem",
    "EventClock",
    "McpExecutionResult",
    "McpSessionBinding",
    "open_stdio_role_session",
    "MlflowTraceSink",
    "ModelProfile",
    "OllamaRuntimeOptions",
    "QWEN27_EVALUATION_MODEL_PROFILE_ID",
    "OPENAI_MODEL_PROFILE_ID",
    "OPENROUTER_GPT54_MINI_MODEL_PROFILE_ID",
    "OPENROUTER_GPT55_MODEL_PROFILE_ID",
    "ModelProfileRegistry",
    "NoOpTraceSink",
    "NoOpObservabilityEventSink",
    "OBSERVABILITY_SCHEMA_VERSION",
    "OperatorInterrupt",
    "OperatorCancellation",
    "OperatorInterruption",
    "OperatorResponse",
    "ObservabilityEventSink",
    "ParameterContract",
    "PolicyContext",
    "PolicyViolation",
    "PublicIssue",
    "ProjectionDetail",
    "RecordingObservabilityEventSink",
    "RetainedCheckpoint",
    "RetainedTrajectory",
    "RetainedTrajectorySink",
    "RetainedTrajectoryUnavailable",
    "EvidenceEdge",
    "EvidenceGraphStore",
    "EvidenceGraphUnavailable",
    "EvidenceNode",
    "EvidenceStatus",
    "SessionEvidenceGraph",
    "ResolvedReviewArtifact",
    "ReviewArtifactResolution",
    "ReviewAssessmentStatus",
    "SessionReviewResolution",
    "resolve_session_review_evidence",
    "RecordingTraceSink",
    "ResearchCoordinator",
    "ScheduledTask",
    "SchedulingError",
    "SessionInputError",
    "SpecialistDelegation",
    "SpecialistConclusion",
    "SpecialistReturn",
    "SpecialistStatus",
    "StrategyBuildContract",
    "ComponentEngineeringRequest",
    "StrategyEngineeringAgent",
    "ToolCatalogue",
    "ToolDefinition",
    "ToolObservation",
    "ToolPolicy",
    "TraceCorrelation",
    "TraceSink",
    "agent_checkpoint_digest",
    "agent_public_state",
    "build_agent_checkpoint_state",
    "build_agent_observability_event",
    "build_delegation",
    "build_specialist_return",
    "checkpoint_dsn_from_env",
    "checkpoint_runtime_summary",
    "checkpoint_safe_observation",
    "composite_data_scope_from_session",
    "compute_ready_set",
    "coordinator_thread_config",
    "development_model_profiles",
    "first_slice_programs",
    "first_slice_tool_catalogue",
    "open_postgres_checkpointer",
    "project_budget_usage",
    "project_checkpoint",
    "project_coordinator_agenda",
    "project_coordinator_decision",
    "project_specialist_return",
    "project_terminal_result",
    "project_tool_observation",
    "runtime_from_environment",
    "runtime_manifest",
    "specialist_thread_config",
    "validate_agent_event_stream",
    "validate_observability_fields",
    "verify_retained_trajectory",
    "verify_session_evidence_graph",
    "strategy_build_contract_from_session",
    "validate_runtime_pins",
    "validate_agent_checkpoint_state",
]

from .model_runtime.providers import open_chat_model, response_format_for
