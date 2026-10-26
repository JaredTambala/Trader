"""Read existing storage shapes and execution leases without installing anything."""

from ..contracts import WorkflowCheck
from .database import ConsoleDatabase
from . import (
    backtest_definitions_schema as definitions,
    backtest_executions_schema as executions,
    data_qualifications_schema as qualifications,
    data_qualification_jobs_schema as qualification_jobs,
    hypothesis_briefs_schema as hypotheses,
    implementation_admissions_schema as admissions,
    named_experiments_schema as experiments,
    protocol_reviews_schema as reviews,
    run_observations_schema as observations,
    saved_data_scopes_schema as scopes,
    candidate_authoring_schema as candidates,
    protocol_proposals_schema as proposals,
    candidate_executions_schema as research_commands,
    agent_sessions_schema as agents,
    paper_operator_commands_schema as paper,
)


class WorkflowReadinessRepository:
    """Inspect existing capability prerequisites in a bounded read-only transaction."""

    def __init__(self, database: ConsoleDatabase, scope_id: str) -> None:
        """Bind the configured database and server-owned scope."""
        self._database, self._scope_id = database, scope_id

    async def inspect(self) -> tuple[WorkflowCheck, ...]:
        """Report storage separately from worker activity; an idle worker is unobserved."""
        checks: list[WorkflowCheck] = []
        async with self._database.transaction() as connection:
            cursor = await connection.execute("SELECT to_regclass('public.research_artifacts'), to_regclass('public.research_jobs')")
            artifacts, jobs = await cursor.fetchone()
            for key, label, module in (
                ("data_qualification", "Data qualification", qualifications),
                ("data_qualification_jobs", "Data qualification commands", qualification_jobs),
                ("saved_scopes", "Saved data scopes", scopes),
                ("strategy_admission", "Maintained strategy admission", admissions),
                ("experiments", "Named experiments", experiments),
                ("definitions", "Saved run configurations", definitions),
                ("executions", "Backtest queue", executions),
                ("observations", "Run observations", observations),
                ("hypotheses", "Formal hypotheses", hypotheses),
                ("candidates", "Formal candidate selection", candidates),
                ("proposals", "Protocol proposals", proposals),
                ("protocol_reviews", "Protocol decisions", reviews),
                ("research_commands", "Approved research queue", research_commands),
                ("paper_commands", "Paper command storage", paper),
            ):
                rows = await (await connection.execute(module.CATALOG_SQL)).fetchall()
                compatible = dict(rows) == module.COLUMNS
                requires_artifacts = key in {"data_qualification", "saved_scopes", "strategy_admission", "hypotheses",
                                             "candidates", "proposals", "protocol_reviews", "research_commands"}
                canonical_missing = (requires_artifacts and artifacts is None) or (key == "research_commands" and jobs is None)
                compatible = compatible and not canonical_missing
                checks.append(WorkflowCheck(
                    key=key, label=label, status="available" if compatible else "unavailable",
                    detail="Storage is installed; request-specific validation still applies." if compatible else
                        ("Canonical Research storage is missing. Install the Research artifact/job storage explicitly." if canonical_missing else
                         f"Storage is missing or incompatible. Run the explicit {module.__name__} installer."),
                ))
            rows = await (await connection.execute(agents.CATALOG_SQL)).fetchall()
            compatible = agents._catalog(rows) == {
                ("public", "research_agent_sessions"): agents.SESSION_COLUMNS,
                ("public", "research_agent_decision_receipts"): agents.RECEIPT_COLUMNS,
                ("console_app", "agent_session_commands"): agents.COMMAND_COLUMNS,
                ("console_app", "agent_session_public_states"): agents.PUBLIC_STATE_COLUMNS,
            }
            checks.append(WorkflowCheck(key="agents", label="Agent session storage",
                status="available" if compatible else "unavailable",
                detail="Storage is installed. Agent worker availability is checked per session." if compatible else
                    "Agent storage is missing or incompatible. Install agent_sessions_schema explicitly."))
            execution_ready = next(check for check in checks if check.key == "executions").status == "available"
            if execution_ready:
                cursor = await connection.execute(
                    "SELECT count(*) FILTER (WHERE status = 'running' AND lease_expires_at > clock_timestamp()), "
                    "count(*) FILTER (WHERE status = 'running' AND lease_expires_at <= clock_timestamp()), "
                    "count(*) FILTER (WHERE status = 'queued') "
                    "FROM console_app.backtest_executions WHERE scope_id = %s", [self._scope_id],
                )
                active, expired, queued = await cursor.fetchone()
                detail = (f"{active} active execution lease(s), {expired} expired lease(s), {queued} queued command(s). "
                          "Queue submission does not guarantee immediate execution. Start trader-console-worker if commands remain queued.")
                checks.append(WorkflowCheck(key="backtest_worker", label="Backtest worker activity",
                    status="available" if active else "unknown", detail=detail if active or expired or queued else
                    "No active execution lease. An idle worker cannot be distinguished from an absent worker here. Start trader-console-worker to consume queued runs."))
            else:
                checks.append(WorkflowCheck(key="backtest_worker", label="Backtest worker activity", status="unavailable",
                    detail="Install backtest queue storage before starting trader-console-worker."))
        return tuple(checks)
