"""User-facing runtime lifecycle for first-slice agentic research sessions."""

from __future__ import annotations

from trader_logging import LogConfig, resolve_config

import asyncio
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import AsyncExitStack, asynccontextmanager, suppress
from dataclasses import dataclass, field
import os
from pathlib import Path
import shlex
import sys
from typing import Any, overload
from uuid import uuid4

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.types import Command

from trader_research.foundation import stable_research_id
from trader_research.governance import ResearchSession

from trader_agents.mcp.catalogue import ToolCatalogue, first_slice_tool_catalogue
from trader_agents.checkpointing import (
    AgentCheckpointState,
    agent_checkpoint_digest,
    agent_public_state,
    build_agent_checkpoint_state,
    coordinator_thread_config,
    open_postgres_checkpointer,
    validate_agent_checkpoint_state,
)
from trader_agents.checkpointing.postgres import SessionPostgresSaver
from trader_agents.contracts.domain import (
    AgentPhase,
    AgentRole,
    AgenticSliceResult,
    OperatorCancellation,
    OperatorInterruption,
    OperatorInterrupt,
    OperatorResponse,
)
from trader_agents.coordination.coordinator import ResearchCoordinator
from trader_agents.specialists.data_research import DataResearchAgent
from trader_agents.contracts.inputs import validate_runtime_pins
from trader_agents.observability.events import (
    AgentErrorCategory,
    AgentEventError,
    AgentEventName,
)
from trader_agents.observability.console import (
    ConsoleObservabilityEventSink,
)
from trader_agents.observability.emitter import AgentEventEmitter
from trader_agents.observability.projections import (
    project_checkpoint,
    project_terminal_result,
)
from trader_agents.model_runtime.profiles import (
    DEVELOPMENT_MODEL_PROFILE_ID,
    AgentProgramRegistry,
    ModelProfileRegistry,
    development_model_profiles,
)
from trader_agents.model_runtime.programs import first_slice_programs
from trader_agents.specialists.strategy_engineering import StrategyEngineeringAgent
from trader_agents.model_runtime.providers import open_chat_model
from trader_agents.mcp.client import McpSessionBinding, open_stdio_role_session
from trader_agents.observability.tracing import (
    MlflowTraceSink,
    NoOpTraceSink,
    TraceCorrelation,
    TraceSink,
    correlated_attributes,
)


_PROCESS_INSTANCE_ID = uuid4().hex
"""Public random process identity used only for recovery trace correlation."""


AgentRunOutcome = AgenticSliceResult | OperatorInterrupt
"""Public result of starting or resuming an agentic research session."""

McpBindingDecorator = Callable[[McpSessionBinding], McpSessionBinding]
"""Decorate an initialized role binding within its existing transport lifetime."""


@dataclass
class AgenticResearchRuntime:
    """Start, interrupt, resume, cancel, and inspect one checkpoint-backed coordinator system.

    Attributes:
        coordinator: Fully wired coordinator and specialist system.
        checkpointer: Dedicated operational LangGraph checkpoint backend.
        tool_catalogue: Exact code-owned MCP catalogue.
        programs: Exact versioned agent programs.
        model_profiles: Exact admitted model profiles.
        trace_sink: Redacted lifecycle root-span sink shared with all runtime
            components.
        event_emitter: Process-scoped public event stream shared with all runtime
            components.
    """

    coordinator: ResearchCoordinator
    checkpointer: BaseCheckpointSaver[Any]
    tool_catalogue: ToolCatalogue
    programs: AgentProgramRegistry
    model_profiles: ModelProfileRegistry
    trace_sink: TraceSink = field(default_factory=NoOpTraceSink)
    event_emitter: AgentEventEmitter = field(default_factory=AgentEventEmitter)
    _active_tasks: dict[str, asyncio.Task[Any]] = field(
        default_factory=dict,
        init=False,
        repr=False,
    )

    async def start(self, session: ResearchSession) -> AgentRunOutcome:
        """Start, recover, or return the current exact research session.

        Args:
            session: Complete immutable operator-approved session.

        Returns:
            Terminal grounded result or bounded operator interrupt.
        """
        self._validate_session(session)
        with self._trace_operation(session, "start"):
            async with self._active_session(session.session_id):
                return await self._start_unlocked(session)

    def _authoring_identity(self) -> dict[str, str]:
        binding = self.coordinator.authoring_execution
        if binding is None:
            return {}
        invocation = binding.invocation
        return {
            "conversation_id": invocation.conversation_id,
            "turn_id": invocation.turn_id,
            "parent_attempt_id": invocation.attempt_id,
        }

    async def _start_unlocked(
        self,
        session: ResearchSession,
    ) -> AgentRunOutcome:
        """Run start/recovery while this runtime owns the session task."""
        graph = self.coordinator.build_graph(
            session=session,
            checkpointer=self.checkpointer,
        )
        config = coordinator_thread_config(session.session_id)
        snapshot = await graph.aget_state(config)
        if snapshot.values:
            self._validate_checkpoint_session(session, snapshot.values)
            self._emit_checkpoint(AgentEventName.CHECKPOINT_RECOVERED, snapshot.values)
            self.event_emitter.emit(
                name=AgentEventName.SESSION_RESUMED,
                correlation=self._event_correlation(session),
                role=AgentRole.RESEARCH_COORDINATOR.value,
                fields={"lifecycle_operation": "start", "recovered": True, **self._authoring_identity()},
            )
            current = _outcome_if_available(session.session_id, snapshot.values)
            if current is not None:
                return current
            output = await graph.ainvoke(None, config, durability="sync")
            self._emit_checkpoint(AgentEventName.CHECKPOINT_SAVED, output)
            return self._emit_outcome(
                session,
                _outcome(session.session_id, output),
            )
        coordinator_program = self.programs.for_role(AgentRole.RESEARCH_COORDINATOR)
        initial = build_agent_checkpoint_state(
            session_id=session.session_id,
            session_digest=session.session_digest,
            branch_id=_root_branch_id(session.session_id),
            coordinator_program_id=coordinator_program.program_id,
            model_profile_id=session.model_profile_id,
            tool_catalog_id=self.tool_catalogue.catalogue_id,
        )
        if session.purpose == "component_authoring":
            from trader_agents.contracts.authoring import AuthoringCheckpoint
            if self.coordinator.authoring_execution is None:
                raise ValueError("Component authoring requires a bound invocation.")
            initial["authoring"] = AuthoringCheckpoint(
                invocation=self.coordinator.authoring_execution.invocation
            ).model_dump(mode="json")
            validate_agent_checkpoint_state(initial)
        self.event_emitter.emit(
            name=AgentEventName.SESSION_STARTED,
            correlation=self._event_correlation(session),
            role=AgentRole.RESEARCH_COORDINATOR.value,
            fields={
                "lifecycle_operation": "start",
                "recovered": False,
                **self._authoring_identity(),
            },
        )
        output = await graph.ainvoke(initial, config, durability="sync")
        self._emit_checkpoint(AgentEventName.CHECKPOINT_SAVED, output)
        return self._emit_outcome(session, _outcome(session.session_id, output))

    async def resume(
        self,
        session: ResearchSession,
        response: OperatorResponse,
    ) -> AgentRunOutcome:
        """Resume one exact interrupted coordinator thread.

        Args:
            session: Same immutable session used to start the thread.
            response: Bounded operator identity, approval, and public answer.

        Returns:
            Terminal grounded result or a later bounded interrupt.
        """
        self._validate_session(session)
        if response.operator_id != session.operator_id:
            raise ValueError("operator response identity does not match the session")
        with self._trace_operation(session, "resume"):
            async with self._active_session(session.session_id):
                return await self._resume_unlocked(session, response)

    async def _resume_unlocked(
        self,
        session: ResearchSession,
        response: OperatorResponse,
    ) -> AgentRunOutcome:
        """Resume while this runtime owns the session task."""
        graph = self.coordinator.build_graph(
            session=session,
            checkpointer=self.checkpointer,
        )
        config = coordinator_thread_config(session.session_id)
        snapshot = await graph.aget_state(config)
        if not snapshot.values:
            raise ValueError("research session has no operational checkpoint")
        self._validate_checkpoint_session(session, snapshot.values)
        receipt = snapshot.values.get("continuation_receipts", {}).get(response.result_request_id)
        if receipt is not None:
            if not response.approved or receipt["answer"] != response.answer.strip():
                raise ValueError("A newer request already continued the selected specialist result")
            return _outcome(session.session_id, receipt)
        pending = snapshot.values.get("pending_interrupt") or {}
        offered = pending.get("resume_schema", {}).get("properties", {}).get("result_request_id", {}).get("enum", ())
        if response.result_request_id is not None:
            if not response.approved or response.result_request_id not in offered:
                raise ValueError("Select a specialist result from the review presented to this operator")
        elif response.approved and offered:
            raise ValueError("Choose one reviewed specialist result to continue")
        self._emit_checkpoint(AgentEventName.CHECKPOINT_RECOVERED, snapshot.values)
        self.event_emitter.emit(
            name=AgentEventName.SESSION_RESUMED,
            correlation=self._event_correlation(session),
            role=AgentRole.RESEARCH_COORDINATOR.value,
            fields={"lifecycle_operation": "resume", "recovered": True},
        )
        current = _outcome_if_available(session.session_id, snapshot.values)
        if isinstance(current, AgenticSliceResult):
            return current
        if not snapshot.interrupts:
            if (
                "await_operator" in snapshot.next
                and isinstance(snapshot.values.get("pending_interrupt"), Mapping)
                and snapshot.values.get("pending_interrupt")
            ):
                # A Console pause persists the edge before LangGraph has run
                # the interrupt node. Materialize it after a fresh-process
                # recovery, then apply the normal typed resume command.
                await graph.ainvoke(None, config, durability="sync")
                snapshot = await graph.aget_state(config)
            if not snapshot.interrupts:
                raise ValueError("research session is not awaiting operator input")
        output = await graph.ainvoke(
            Command(resume=response.model_dump(mode="json")),
            config,
        durability="sync")
        self._emit_checkpoint(AgentEventName.CHECKPOINT_SAVED, output)
        return self._emit_outcome(session, _outcome(session.session_id, output))

    async def interrupt(
        self,
        session: ResearchSession,
        interruption: OperatorInterruption,
    ) -> OperatorInterrupt:
        """Pause one checkpointed session at a resumable operator boundary.

        The owning runtime task is cancelled after its latest completed
        checkpoint. The checkpoint is then advanced through the coordinator's
        existing ``await_operator`` edge with a bounded synthetic interrupt.
        A later :meth:`resume` materializes that edge in LangGraph before
        applying the operator response, so a worker restart does not lose the
        pause request.
        """
        self._validate_session(session)
        if interruption.operator_id != session.operator_id:
            raise ValueError("operator interruption identity does not match the session")
        with self._trace_operation(session, "interrupt"):
            return await self._interrupt_unlocked(session, interruption)

    async def _interrupt_unlocked(
        self,
        session: ResearchSession,
        interruption: OperatorInterruption,
    ) -> OperatorInterrupt:
        """Cancel active work and persist one synthetic operator boundary."""
        current_task = asyncio.current_task()
        active_task = self._active_tasks.get(session.session_id)
        if (
            active_task is not None
            and active_task is not current_task
            and not active_task.done()
        ):
            active_task.cancel()
            with suppress(asyncio.CancelledError):
                await active_task
        async with self._active_session(session.session_id):
            graph = self.coordinator.build_graph(
                session=session,
                checkpointer=self.checkpointer,
            )
            config = coordinator_thread_config(session.session_id)
            snapshot = await graph.aget_state(config)
            if not snapshot.values:
                raise ValueError("research session has no operational checkpoint")
            self._validate_checkpoint_session(session, snapshot.values)
            current = _outcome_if_available(session.session_id, snapshot.values)
            if isinstance(current, AgenticSliceResult):
                raise ValueError("a terminal research session cannot be interrupted")
            existing_pending = snapshot.values.get("pending_interrupt")
            if isinstance(existing_pending, Mapping) and existing_pending:
                existing = _outcome_if_available(session.session_id, snapshot.values)
                if isinstance(existing, OperatorInterrupt):
                    return existing
                raise RuntimeError("research session has an invalid pending interrupt")
            reservation = snapshot.values.get("budget_reservation")
            if reservation and reservation.get("operation") not in {"interpret_brief", "review_evidence"}:
                raise ValueError("The current effect must be reconciled before pausing research.")
            if snapshot.values.get("active_delegations"):
                raise ValueError("The active specialist work must be reconciled before pausing research.")
            pending = {
                "kind": "operator_pause",
                "question": (
                    "The owning operator paused this session. "
                    + interruption.reason[:600]
                ),
                "requested_action": "resume or cancel",
                "resume_schema": {
                    "type": "operator_response",
                    "fields": ["approved", "answer", "operator_id"],
                },
            }
            updates: AgentCheckpointState = {
                "pending_interrupt": pending,
                "status": "awaiting_operator",
                "phase": AgentPhase.AWAITING_OPERATOR.value,
                # The cancelled read/model allowance remains fully charged.
                # Resuming requires its own fresh reservation.
                "budget_reservation": {},
                "budget_retry": False,
            }
            await graph.aupdate_state(config, updates, as_node="commit_decision")
            paused = await graph.aget_state(config)
            outcome = _outcome_if_available(session.session_id, paused.values)
            if not isinstance(outcome, OperatorInterrupt):
                raise RuntimeError("operator interruption did not persist a resumable boundary")
            self._emit_checkpoint(AgentEventName.CHECKPOINT_SAVED, paused.values)
            return self._emit_outcome(session, outcome)

    async def cancel(
        self,
        session: ResearchSession,
        cancellation: OperatorCancellation,
    ) -> AgenticSliceResult:
        """Cancel one checkpointed session and persist the public transition.

        An in-flight invocation owned by this runtime is cancelled first. The
        last completed checkpoint is then advanced to an explicit terminal
        state with a canonical cancelled decision receipt. Provider mutations
        interrupted at that boundary remain protected by their operation
        journals and are not blindly replayed.

        Args:
            session: Exact immutable research session to terminate.
            cancellation: Owning operator identity and bounded public reason.

        Returns:
            Terminal cancelled result retained in the coordinator checkpoint.
        """
        self._validate_session(session)
        if cancellation.operator_id != session.operator_id:
            raise ValueError("operator cancellation identity does not match session")
        with self._trace_operation(session, "cancel"):
            return await self._cancel_unlocked(session, cancellation)

    async def _cancel_unlocked(
        self,
        session: ResearchSession,
        cancellation: OperatorCancellation,
    ) -> AgenticSliceResult:
        """Apply cancellation inside one correlated lifecycle trace."""
        current_task = asyncio.current_task()
        active_task = self._active_tasks.get(session.session_id)
        if (
            active_task is not None
            and active_task is not current_task
            and not active_task.done()
        ):
            active_task.cancel()
            with suppress(asyncio.CancelledError):
                await active_task
        async with self._active_session(session.session_id):
            return await self._cancel_owned(session, cancellation)

    async def _cancel_owned(
        self,
        session: ResearchSession,
        cancellation: OperatorCancellation,
    ) -> AgenticSliceResult:
        """Persist cancellation only while holding exclusive writer ownership."""
        graph = self.coordinator.build_graph(
            session=session,
            checkpointer=self.checkpointer,
        )
        config = coordinator_thread_config(session.session_id)
        snapshot = await graph.aget_state(config)
        if not snapshot.values:
            raise ValueError("research session has no operational checkpoint")
        self._validate_checkpoint_session(session, snapshot.values)
        current = _outcome_if_available(session.session_id, snapshot.values)
        if isinstance(current, AgenticSliceResult):
            if current.status == "cancelled":
                return current
            raise ValueError("a terminal research session cannot be cancelled")
        retained = snapshot.values["operator_cancellation"]
        command = cancellation.model_dump(mode="json")
        if retained and retained != command:
            raise ValueError("pending cancellation differs from its original operator command")
        # Retire any uncertain allowance without refunding it. The existing
        # writer has stopped before this explicit operator transition.
        updates = {"operator_cancellation": command, "budget_reservation": {},
                   "budget_retry": False, "budget_failure": {},
                   "decision_usage": snapshot.values["decision_usage"] if retained else snapshot.values["budget_usage"]}
        await graph.aupdate_state(config, updates, as_node="cancel_requested")
        await graph.ainvoke(None, config, durability="sync")
        terminal_snapshot = await graph.aget_state(config)
        terminal = _outcome_if_available(
            session.session_id,
            terminal_snapshot.values,
        )
        if not isinstance(terminal, AgenticSliceResult):
            raise RuntimeError("cancellation did not produce a terminal result")
        self._emit_checkpoint(
            AgentEventName.CHECKPOINT_SAVED,
            terminal_snapshot.values,
        )
        return self._emit_outcome(session, terminal)

    async def inspect(self, session: ResearchSession) -> dict[str, Any]:
        """Return the redacted operator-visible checkpoint projection."""
        self._validate_session(session)
        with self._trace_operation(session, "inspect"):
            graph = self.coordinator.build_graph(
                session=session,
                checkpointer=self.checkpointer,
            )
            snapshot = await graph.aget_state(
                coordinator_thread_config(session.session_id)
            )
            if not snapshot.values:
                raise ValueError("research session has no operational checkpoint")
            self._validate_checkpoint_session(session, snapshot.values)
            public_state = agent_public_state(snapshot.values)
            self.event_emitter.emit(
                name=AgentEventName.SESSION_INSPECTED,
                correlation=self._event_correlation(session),
                role=AgentRole.RESEARCH_COORDINATOR.value,
                fields={
                    "status": str(public_state.get("status") or "unknown"),
                    "phase": str(public_state.get("phase") or "unknown"),
                    "next_sequence": int(public_state.get("next_sequence") or 1),
                },
            )
            return public_state

    def _validate_session(self, session: ResearchSession) -> None:
        """Validate all immutable runtime pins before touching checkpoints."""
        validate_runtime_pins(
            session,
            model_profiles=self.model_profiles,
            agent_programs=self.programs,
            tool_catalogue=self.tool_catalogue,
        )

    def _validate_checkpoint_session(
        self,
        session: ResearchSession,
        state: Mapping[str, Any],
    ) -> None:
        """Reject a foreign or drifted checkpoint before projecting or mutating it."""
        validate_agent_checkpoint_state(state)
        expected = {
            "session_id": session.session_id,
            "session_digest": session.session_digest,
            "branch_id": _root_branch_id(session.session_id),
            "coordinator_program_id": self.programs.for_role(
                AgentRole.RESEARCH_COORDINATOR
            ).program_id,
            "model_profile_id": session.model_profile_id,
            "tool_catalog_id": self.tool_catalogue.catalogue_id,
        }
        for name, value in expected.items():
            if state.get(name) != value:
                raise ValueError(f"checkpoint {name} does not match research session")
        if state.get("terminal_result"):
            _outcome_if_available(session.session_id, state)

    def _trace_operation(self, session: ResearchSession, operation: str) -> Any:
        """Return one root span joining a public lifecycle trajectory."""
        program = self.programs.for_role(AgentRole.RESEARCH_COORDINATOR)
        correlation = TraceCorrelation(
            session_id=session.session_id,
            branch_id=_root_branch_id(session.session_id),
            program_id=program.program_id,
            model_profile_id=session.model_profile_id,
            tool_catalog_id=self.tool_catalogue.catalogue_id,
        )
        return self.trace_sink.span(
            f"agent.session.{operation}",
            span_type="CHAIN",
            attributes=correlated_attributes(
                correlation,
                **{
                    "trader.lifecycle_operation": operation,
                    "trader.process_instance_id": _PROCESS_INSTANCE_ID,
                },
            ),
        )

    def _event_correlation(self, session: ResearchSession) -> TraceCorrelation:
        """Return the stable coordinator correlation for console events."""
        program = self.programs.for_role(AgentRole.RESEARCH_COORDINATOR)
        return TraceCorrelation(
            session_id=session.session_id,
            branch_id=_root_branch_id(session.session_id),
            program_id=program.program_id,
            model_profile_id=session.model_profile_id,
            tool_catalog_id=self.tool_catalogue.catalogue_id,
        )

    def _emit_checkpoint(
        self,
        name: AgentEventName,
        state: Mapping[str, Any],
    ) -> None:
        """Emit one coordinator checkpoint identity without its state payload."""
        checkpoint_state = {
            key: value
            for key, value in state.items()
            if key in AgentCheckpointState.__annotations__
        }
        session_id = str(checkpoint_state.get("session_id") or "")
        if not session_id:
            raise ValueError("checkpoint event requires session_id")
        sequence = _checkpoint_sequence(state)
        correlation = TraceCorrelation(
            session_id=session_id,
            branch_id=str(
                checkpoint_state.get("branch_id") or _root_branch_id(session_id)
            ),
            program_id=str(
                checkpoint_state.get("coordinator_program_id") or "unknown-program"
            ),
            model_profile_id=str(
                checkpoint_state.get("model_profile_id") or "unknown-profile"
            ),
            tool_catalog_id=str(
                checkpoint_state.get("tool_catalog_id") or "unknown-catalogue"
            ),
        )
        self.event_emitter.emit(
            name=name,
            correlation=correlation,
            role=AgentRole.RESEARCH_COORDINATOR.value,
            transition_sequence=sequence,
            fields=project_checkpoint(
                checkpoint_digest=agent_checkpoint_digest(checkpoint_state),
                transition_sequence=sequence,
                status=str(checkpoint_state.get("status") or "running"),
                phase=str(checkpoint_state.get("phase") or AgentPhase.INTERPRET.value),
            ),
        )

    @overload
    def _emit_outcome(
        self,
        session: ResearchSession,
        outcome: AgenticSliceResult,
    ) -> AgenticSliceResult: ...

    @overload
    def _emit_outcome(
        self,
        session: ResearchSession,
        outcome: OperatorInterrupt,
    ) -> OperatorInterrupt: ...

    def _emit_outcome(
        self,
        session: ResearchSession,
        outcome: AgentRunOutcome,
    ) -> AgentRunOutcome:
        """Emit the public result or operator interrupt returned by the runtime."""
        correlation = self._event_correlation(session)
        if isinstance(outcome, OperatorInterrupt):
            self.event_emitter.emit(
                name=AgentEventName.SESSION_INTERRUPTED,
                correlation=correlation,
                role=AgentRole.RESEARCH_COORDINATOR.value,
                fields={
                    "kind": outcome.kind,
                    "question": outcome.question,
                    "requested_action": outcome.requested_action,
                },
            )
            return outcome
        if outcome.status in {"failed", "blocked"}:
            self.event_emitter.emit(
                name=AgentEventName.SESSION_FAILED,
                correlation=correlation,
                role=AgentRole.RESEARCH_COORDINATOR.value,
                fields=project_terminal_result(outcome),
                error=AgentEventError(
                    code=(
                        "research_session_blocked"
                        if outcome.status == "blocked"
                        else "research_session_failed"
                    ),
                    category=(
                        AgentErrorCategory.DOMAIN_VALIDATION
                        if outcome.status == "blocked"
                        else AgentErrorCategory.INTERNAL
                    ),
                    message=(
                        "The research session reached a fail-closed blocker."
                        if outcome.status == "blocked"
                        else "The research session failed before a usable conclusion."
                    ),
                ),
            )
        elif outcome.status == "awaiting_operator":
            self.event_emitter.emit(
                name=AgentEventName.SESSION_INTERRUPTED,
                correlation=correlation,
                role=AgentRole.RESEARCH_COORDINATOR.value,
                fields=project_terminal_result(outcome),
            )
        else:
            name = (
                AgentEventName.SESSION_CANCELLED
                if outcome.status == "cancelled"
                else AgentEventName.SESSION_COMPLETED
            )
            self.event_emitter.emit(
                name=name,
                correlation=correlation,
                role=AgentRole.RESEARCH_COORDINATOR.value,
                fields=project_terminal_result(outcome),
            )
        return outcome

    @asynccontextmanager
    async def _active_session(
        self,
        session_id: str,
    ) -> AsyncIterator[None]:
        """Own one local task and, for Postgres, one non-reconnecting backend."""
        if isinstance(self.checkpointer, AsyncPostgresSaver) and not isinstance(
            self.checkpointer, SessionPostgresSaver
        ):
            raise RuntimeError(
                "Postgres runtime requires open_postgres_checkpointer for session writer ownership"
            )
        task = asyncio.current_task()
        if task is None:
            raise RuntimeError("agent runtime requires an active asyncio task")
        existing = self._active_tasks.get(session_id)
        if existing is not None and existing is not task and not existing.done():
            raise RuntimeError("research session already has an active runtime task")
        self._active_tasks[session_id] = task
        try:
            if isinstance(self.checkpointer, SessionPostgresSaver):
                async with self.checkpointer.session_writer(session_id):
                    yield
            else:
                yield
        finally:
            if self._active_tasks.get(session_id) is task:
                self._active_tasks.pop(session_id, None)


@asynccontextmanager
async def runtime_from_environment(
    environ: Mapping[str, str] | None = None,
    *,
    setup_checkpoint_schema: bool = False,
    mcp_binding_decorator: McpBindingDecorator | None = None,
    console_config: LogConfig | None = None,
) -> AsyncIterator[AgenticResearchRuntime]:
    """Open the production model, MCP, trace, and Postgres runtime.

    One native chat model serves the pinned profile. Three initialized MCP SDK
    sessions isolate the Coordinator, Data, and Strategy traffic.

    Args:
        environ: Environment overrides; defaults to the process environment.
        setup_checkpoint_schema: Whether to run idempotent LangGraph checkpoint
            schema setup. Use true during initial environment setup.
        mcp_binding_decorator: Optional trusted verification seam applied to
            each initialized role binding after its persistent transport opens.
        console_config: Optional already-validated console override. Normal CLI
            composition supplies this after applying command-line precedence.

    Yields:
        Ready user-facing runtime. Closing the context stops MCP subprocesses
        and releases the provider clients and Postgres checkpointer connection.
    """
    values = dict(os.environ)
    if environ is not None:
        values.update(environ)
    resolved_console_config = console_config or resolve_config(environ=values)
    values["TRADER_LOG_LEVEL"] = resolved_console_config.level
    values["TRADER_LOG_FORMAT"] = resolved_console_config.format
    catalogue = first_slice_tool_catalogue()
    profiles = development_model_profiles()
    profile_id = values.get(
        "TRADER_AGENTS_MODEL_PROFILE_ID",
        DEVELOPMENT_MODEL_PROFILE_ID,
    )
    profile = profiles.get(profile_id)
    programs = first_slice_programs(model_profile_id=profile.profile_id)
    trace_sink = _trace_sink(values)
    event_emitter = AgentEventEmitter(
        sink=ConsoleObservabilityEventSink(config=resolved_console_config),
        process_instance_id=_PROCESS_INSTANCE_ID,
    )
    server_command = values.get("TRADER_AGENTS_MCP_COMMAND", sys.executable)
    server_args = tuple(
        shlex.split(
            values.get(
                "TRADER_AGENTS_MCP_ARGS",
                "-m trader_mcp.runtime.server",
            )
        )
    )
    server_cwd = Path(values.get("TRADER_AGENTS_MCP_CWD", str(Path.cwd()))).resolve()
    read_timeout = int(values.get("TRADER_AGENTS_MCP_TIMEOUT_SECONDS", "180"))

    mcp_environment = _mcp_process_environment(values)
    async with AsyncExitStack() as stack:
        model = await stack.enter_async_context(open_chat_model(profile, environment=values))
        bindings = {}
        for role in (AgentRole.RESEARCH_COORDINATOR, AgentRole.DATA_RESEARCH, AgentRole.STRATEGY_ENGINEERING):
            binding = await stack.enter_async_context(open_stdio_role_session(
                role=role,
                command=server_command,
                args=server_args,
                cwd=server_cwd,
                env=mcp_environment,
                read_timeout_seconds=read_timeout,
            ))
            bindings[role] = mcp_binding_decorator(binding) if mcp_binding_decorator else binding
            if bindings[role].role is not role:
                raise ValueError("MCP binding role differs from its admitted composition.")
        checkpointer = await stack.enter_async_context(open_postgres_checkpointer(
            environ=values,
            setup=setup_checkpoint_schema,
        ))
        coordinator = ResearchCoordinator(
            model=model,
            mcp_binding=bindings[AgentRole.RESEARCH_COORDINATOR],
            data_agent=DataResearchAgent(
                model=model,
                mcp_binding=bindings[AgentRole.DATA_RESEARCH],
                tool_catalogue=catalogue,
                trace_sink=trace_sink,
                event_emitter=event_emitter,
            ),
            strategy_agent=StrategyEngineeringAgent(
                model=model,
                mcp_binding=bindings[AgentRole.STRATEGY_ENGINEERING],
                tool_catalogue=catalogue,
                trace_sink=trace_sink,
                event_emitter=event_emitter,
            ),
            tool_catalogue=catalogue,
            programs=programs,
            model_profiles=profiles,
            trace_sink=trace_sink,
            event_emitter=event_emitter,
        )
        yield AgenticResearchRuntime(
            coordinator=coordinator,
            checkpointer=checkpointer,
            tool_catalogue=catalogue,
            programs=programs,
            model_profiles=profiles,
            trace_sink=trace_sink,
            event_emitter=event_emitter,
        )


def runtime_manifest(environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Return the configured evaluation profile and consistently bound programs.

    Args:
        environ: Explicit selection environment, or the actual process environment.

    Returns:
        Credential-free identities; selectable candidates are not qualified models.
    """
    values = os.environ if environ is None else environ
    profiles = development_model_profiles()
    try:
        profile = profiles.get(values.get("TRADER_AGENTS_MODEL_PROFILE_ID", DEVELOPMENT_MODEL_PROFILE_ID))
    except KeyError as exc:
        raise ValueError("selected agent model profile is not admitted for evaluation") from exc
    catalogue = first_slice_tool_catalogue()
    return {
        "selected_model_profile_id": profile.profile_id,
        "model_profiles": profiles.public_manifest(),
        "agent_programs": first_slice_programs(model_profile_id=profile.profile_id).public_manifest(),
        "tool_catalogue": {
            "catalogue_id": catalogue.catalogue_id,
            **catalogue.public_manifest(),
        },
    }


def _mcp_process_environment(environ: Mapping[str, str]) -> dict[str, str]:
    # The stdio subprocess only needs its own service settings. Provider and
    # checkpoint credentials belong to the host processes that use them.
    host_prefixes = (
        "TRADER_AGENTS_", "TRADER_CHECKPOINT_", "PG_CHECKPOINT_", "TRADER_CONSOLE_",
        "OPENAI_", "OPENROUTER_", "LANGSMITH_", "LANGCHAIN_",
    )
    return {
        name: value for name, value in environ.items()
        if not name.startswith(host_prefixes) and name != "OLLAMA_API_KEY"
    }


def _outcome(
    session_id: str,
    output: Mapping[str, Any],
) -> AgentRunOutcome:
    """Normalize raw LangGraph output into one strict public result."""
    outcome = _outcome_if_available(session_id, output)
    if outcome is not None:
        return outcome
    raise RuntimeError("agent graph returned neither terminal result nor interrupt")


def _outcome_if_available(
    session_id: str,
    state: Mapping[str, Any],
) -> AgentRunOutcome | None:
    """Return a strict public result when state is terminal or interrupted."""
    terminal = state.get("terminal_result")
    if isinstance(terminal, Mapping) and terminal:
        result = AgenticSliceResult.model_validate(terminal)
        if result.session_id != session_id:
            raise ValueError("terminal result belongs to another research session")
        if result.branch_id != state.get("branch_id"):
            raise ValueError("terminal result belongs to another research branch")
        receipt = state.get("decision_receipt_ref")
        if isinstance(receipt, Mapping) and receipt:
            if result.decision_receipt_ref is None:
                raise ValueError("terminal result is missing its decision receipt")
            if result.decision_receipt_ref.uri != receipt.get("uri"):
                raise ValueError("terminal decision receipt does not match checkpoint")
        for name, specialist_return in (
            ("data", result.data_return),
            ("strategy", result.strategy_return),
        ):
            if specialist_return is not None and specialist_return.session_id != session_id:
                raise ValueError(f"terminal {name} return belongs to another session")
        return result
    pending = state.get("pending_interrupt")
    if isinstance(pending, Mapping) and pending:
        resume_schema = pending.get("resume_schema")
        return OperatorInterrupt(
            session_id=session_id,
            kind=str(pending.get("kind") or ""),
            question=str(pending.get("question") or ""),
            requested_action=str(pending.get("requested_action") or ""),
            resume_schema=(
                dict(resume_schema) if isinstance(resume_schema, Mapping) else {}
            ),
        )
    return None


def _trace_sink(environ: Mapping[str, str]) -> TraceSink:
    """Build optional MLflow tracing only from explicit configuration."""
    tracking_uri = str(environ.get("TRADER_AGENTS_MLFLOW_TRACKING_URI") or "").strip()
    if not tracking_uri:
        return NoOpTraceSink()
    experiment = str(
        environ.get("TRADER_AGENTS_MLFLOW_EXPERIMENT") or "trader-agentic-research"
    ).strip()
    return MlflowTraceSink(
        tracking_uri=tracking_uri,
        experiment_name=experiment,
    )


def _root_branch_id(session_id: str) -> str:
    """Return the deterministic coordinator root-branch identity."""
    return stable_research_id(
        "agent_root_branch",
        {"session_id": session_id},
    )


def _checkpoint_sequence(state: Mapping[str, Any]) -> int:
    """Return the positive coordinator transition represented by a checkpoint."""
    value = state.get("next_sequence", 1)
    return (
        value
        if isinstance(value, int) and not isinstance(value, bool) and value > 0
        else 1
    )
