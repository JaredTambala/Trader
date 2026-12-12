"""FastAPI composition root for the Trader Console API."""

from __future__ import annotations

from argparse import ArgumentParser
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Protocol

from fastapi import FastAPI, Request
import psycopg
from psycopg_pool import PoolTimeout

from trader_logging import RuntimeLogger, resolve_config
from .diagnostics import console_logging, emit
from .request_diagnostics import RequestDiagnostics

from .authentication import LocalBasicAuthenticationProvider
from .configuration import ConsoleApiSettings
from .contracts import TraderPrincipal
from .repositories import (
    ConsoleDatabase,
    ConsoleDatabaseUnavailable,
    PoolFactory,
    ConsoleResourceRepository,
    SchemaCompatibilityRepository,
    create_connection_pool,
)
from .routers import (
    backtest_definition_router,
    backtest_execution_router,
    catalogue_router,
    context_router,
    agent_session_router,
    health_router,
    resource_router,
    saved_data_scope_router,
    data_scope_comparison_router,
    paper_runtime_router,
    paper_operator_command_router,
    next_research_decision_router,
)
from .services.catalogue import (
    CatalogueService,
    ImplementationLineageResolver,
    PreflightService,
)
from .services.backtest_definitions import BacktestDefinitionService
from .services.backtest_executions import BacktestExecutionService
from .services import ContextService, HealthService, ResourceService
from .services.saved_data_scopes import SavedDataScopeService
from .services.data_qualifications import DataQualificationService
from .routers.data_qualifications import router as data_qualification_router
from .services.paper_runtime import PaperRuntimeService
from .repositories.paper_runtime import PaperRuntimeRepository
from .repositories.paper_operator_commands import PaperOperatorCommandRepository
from .services.paper_operator_commands import PaperOperatorCommandService
from .repositories.next_research_decisions import NextResearchDecisionRepository
from .services.next_research_decisions import NextResearchDecisionService
from .repositories.agent_sessions import AgentSessionRepository
from .services.agent_sessions import AgentSessionService
from .repositories.decision_basis import DecisionBasisRepository
from .services.decision_basis import DecisionBasisService
from .routers.decision_basis import router as decision_basis_router
from .repositories.hypothesis_briefs import HypothesisBriefRepository
from .repositories.strategy_candidates import StrategyCandidateRepository
from .repositories.candidate_authoring import CandidateAuthoringRepository
from .repositories.protocol_proposals import HumanProtocolProposalRepository
from .services.protocol_proposals import HumanProtocolProposalService
from .routers.protocol_proposals import router as protocol_proposals_router
from .repositories.candidate_executions import CandidateExecutionRepository
from .services.candidate_executions import CandidateExecutionService
from .routers.candidate_executions import router as candidate_executions_router
from .repositories.protocol_reviews import ProtocolReviewRepository
from .services.hypothesis_briefs import HypothesisBriefService
from .services.strategy_candidates import StrategyCandidateService
from .services.protocol_reviews import ProtocolReviewService
from .routers.hypothesis_briefs import router as hypothesis_brief_router
from .routers.strategy_candidates import router as strategy_candidate_router
from .routers.protocol_reviews import router as protocol_review_router
from .repositories.component_library import ComponentLibraryRepository
from .services.component_library import ComponentLibraryService
from .repositories.source_attachments import SourceAttachmentRepository
from .routers.source_attachments import router as source_attachment_router
from .services.source_attachments import SourceAttachmentService
from trader_research.knowledge.embeddings import build_embedding_provider_from_env
from .routers.component_library import router as component_library_router
from .repositories.research_authoring import ResearchAuthoringRepository
from .services.research_authoring import ResearchAuthoringService
from .routers.research_authoring import router as research_authoring_router


class AuthenticationProvider(Protocol):
    """Extension point for a deployment-owned Trader principal provider."""

    async def authenticate(self, request: Request) -> TraderPrincipal:
        """Resolve the Trader principal represented by one request."""
        ...


class ConsoleStartupError(RuntimeError):
    """Raised when the API cannot establish its startup dependencies."""


def create_app(
    settings: ConsoleApiSettings | None = None,
    *,
    pool_factory: PoolFactory = create_connection_pool,
    runtime_logger: RuntimeLogger | None = None,
    authentication_provider: AuthenticationProvider | None = None,
    implementation_lineage_resolver: ImplementationLineageResolver | None = None,
) -> FastAPI:
    """Create the Trader Console API for one configured scope.

    Args:
        settings: Explicit settings, or ``None`` to load the local environment
            baseline.
        runtime_logger: Application-owned diagnostic sink; omitted uses common stderr settings.
        pool_factory: Injectable database connection/authentication composition.
            The default consumes the configured DSN; a deployment can provide a
            secret-manager, managed-identity, or proxy-backed factory later.
        authentication_provider: Optional request-principal extension point.
            Current health and public configuration routes do not invoke it or
            make authorization claims. Local settings compose a supported loopback provider.
        implementation_lineage_resolver: Optional research-owned resolver for
            rechecking exact implementation and validation evidence during
            Console preflight.

    Returns:
        A FastAPI application whose lifespan owns exactly one bounded pool.
    """
    configured_settings = settings or ConsoleApiSettings.from_environment()
    if configured_settings.local_authentication is not None:
        if authentication_provider is not None:
            raise ValueError("Choose local authentication settings or an injected provider")
        authentication_provider = LocalBasicAuthenticationProvider(
            configured_settings.local_authentication, configured_settings.scope.scope_id
        )
    logger = runtime_logger or RuntimeLogger("trader_console_api", resolve_config())

    @asynccontextmanager
    async def database_lifespan(app: FastAPI) -> AsyncIterator[None]:
        from .repositories.comparison_views import ComparisonViewRepository
        from .services.comparison_views import ComparisonViewService
        from .repositories.backtest_definitions import BacktestDefinitionRepository
        from .repositories.backtest_executions import BacktestExecutionRepository
        from .repositories.data_scope_comparisons import DataScopeComparisonRepository
        from .services.data_scope_comparisons import DataScopeComparisonService

        pool = pool_factory(configured_settings)
        database = ConsoleDatabase(pool, configured_settings)
        compatibility_repository = SchemaCompatibilityRepository(database)
        from .repositories.workflow_readiness import WorkflowReadinessRepository
        health_service = HealthService(
            scope_id=configured_settings.scope.scope_id,
            compatibility_repository=compatibility_repository,
            workflow_repository=WorkflowReadinessRepository(database, configured_settings.scope.scope_id),
        )
        resource_repository = ConsoleResourceRepository(database, configured_settings.scope.scope_id)
        resource_service = ResourceService(resource_repository)
        catalogue_service = CatalogueService.default()
        from .repositories.saved_data_scopes import SavedDataScopeRepository
        from .repositories.data_qualifications import DataQualificationRepository
        from .equity_snapshot_replay import PostgresEquitySnapshotReplayReader
        calendar = None
        if configured_settings.equity_calendar_path:
            from .data_qualification_composition import read_configured_calendar
            calendar = read_configured_calendar(configured_settings.equity_calendar_path)
        data_qualification_service = DataQualificationService(DataQualificationRepository(
            database, configured_settings.scope.scope_id, calendar,
        ))
        saved_data_scope_service = SavedDataScopeService(
            SavedDataScopeRepository(database, configured_settings.scope.scope_id),
            qualification_validator=data_qualification_service,
        )
        data_scope_comparison_service = DataScopeComparisonService(
            DataScopeComparisonRepository(database, configured_settings.scope.scope_id)
        )
        from .services.implementation_lineage import PooledResearchArtifactLineageResolver
        from .services.implementation_admissions import ImplementationAdmissionService
        from .repositories.implementation_admissions import ImplementationAdmissionRepository
        app.state.implementation_admission_service = ImplementationAdmissionService(
            ImplementationAdmissionRepository(database, configured_settings.scope.scope_id),
        )
        preflight_service = PreflightService.default(
            resource_repository,
            lineage_resolver=implementation_lineage_resolver or PooledResearchArtifactLineageResolver(database),
            saved_scope_lookup=saved_data_scope_service,
            snapshot_replay_reader=PostgresEquitySnapshotReplayReader(configured_settings.database_url.get_secret_value()),
        )
        backtest_definition_service = BacktestDefinitionService(
            BacktestDefinitionRepository(database, configured_settings.scope.scope_id),
            preflight_service,
        )
        from .repositories.named_experiments import NamedExperimentRepository
        from .services.named_experiments import NamedExperimentService
        app.state.named_experiment_service = NamedExperimentService(
            NamedExperimentRepository(database, configured_settings.scope.scope_id)
        )
        from .repositories.run_observations import RunObservationRepository
        from .services.run_observations import RunObservationService
        app.state.run_observation_service = RunObservationService(
            RunObservationRepository(database, configured_settings.scope.scope_id)
        )
        backtest_execution_service = BacktestExecutionService(
            BacktestExecutionRepository(database, configured_settings.scope.scope_id)
        )
        comparison_view_service = ComparisonViewService(
            ComparisonViewRepository(database, configured_settings.scope.scope_id)
        )
        paper_runtime_service = PaperRuntimeService(
            PaperRuntimeRepository(database), configured_settings.scope
        )
        paper_operator_command_service = PaperOperatorCommandService(
            PaperOperatorCommandRepository(database, configured_settings.scope.scope_id),
            configured_settings.scope,
        )
        next_research_decision_service = NextResearchDecisionService(
            NextResearchDecisionRepository(database, configured_settings.scope.scope_id)
        )
        agent_session_service = AgentSessionService(
            AgentSessionRepository(database, configured_settings.scope.scope_id)
        )
        opened = False
        app.state.database = database
        app.state.health_service = health_service
        app.state.resource_service = resource_service
        app.state.catalogue_service = catalogue_service
        app.state.preflight_service = preflight_service
        app.state.backtest_definition_service = backtest_definition_service
        app.state.backtest_execution_service = backtest_execution_service
        app.state.comparison_view_service = comparison_view_service
        app.state.saved_data_scope_service = saved_data_scope_service
        app.state.data_qualification_service = data_qualification_service
        app.state.data_scope_comparison_service = data_scope_comparison_service
        app.state.paper_runtime_service = paper_runtime_service
        app.state.paper_operator_command_service = paper_operator_command_service
        app.state.next_research_decision_service = next_research_decision_service
        app.state.agent_session_service = agent_session_service
        app.state.decision_basis_service = DecisionBasisService(
            DecisionBasisRepository(database, configured_settings.scope.scope_id)
        )
        app.state.hypothesis_brief_service = HypothesisBriefService(
            HypothesisBriefRepository(database, configured_settings.scope.scope_id)
        )
        if configured_settings.source_attachment_root is not None:
            app.state.source_attachment_service = SourceAttachmentService(
                SourceAttachmentRepository(configured_settings.database_url.get_secret_value(),
                                           configured_settings.scope.scope_id,
                                           max_connections=configured_settings.pool_max_size),
                configured_settings.source_attachment_root, build_embedding_provider_from_env,
            )
        app.state.component_library_service = ComponentLibraryService(
            ComponentLibraryRepository(database, configured_settings.scope.scope_id,
                source_root=configured_settings.research_editor_source_root,
                corpus_path=configured_settings.component_corpus_path,
                editors=configured_settings.investigation_editors(),
                editor_conversations=frozenset(configured_settings.research_editor_ports)),
            source_review_path=configured_settings.source_review_path,
            corpus_path=configured_settings.component_corpus_path, book_dsn=configured_settings.book_library_dsn,
            attachment_dsn=(configured_settings.database_url if configured_settings.source_attachment_root else None),
        )
        app.state.research_authoring_service = ResearchAuthoringService(
            ResearchAuthoringRepository(database, configured_settings.scope.scope_id,
                                       component_corpus_path=configured_settings.component_corpus_path),
            editors=configured_settings.investigation_editors(),
            editor_ports=configured_settings.research_editor_ports,
            workspaces=configured_settings.research_editor_workspaces,
            source_root=configured_settings.research_editor_source_root,
            draft_image=configured_settings.research_draft_image,
        )
        app.state.strategy_candidate_service = StrategyCandidateService(
            StrategyCandidateRepository(database),
            CandidateAuthoringRepository(database, configured_settings.scope.scope_id),
        )
        app.state.protocol_review_service = ProtocolReviewService(
            ProtocolReviewRepository(database, configured_settings.scope.scope_id)
        )
        app.state.human_protocol_proposal_service = HumanProtocolProposalService(
            HumanProtocolProposalRepository(CandidateAuthoringRepository(database, configured_settings.scope.scope_id))
        )
        app.state.candidate_execution_service = CandidateExecutionService(
            CandidateExecutionRepository(database, configured_settings.scope.scope_id),
            code_identity=configured_settings.research_code_identity,
            environment_identity=configured_settings.research_environment_identity,
        )
        try:
            try:
                await pool.open(
                    wait=True,
                    timeout=configured_settings.pool_open_timeout_seconds,
                )
                opened = True
            except (psycopg.Error, PoolTimeout) as exc:
                raise ConsoleStartupError(
                    "Console API could not open its database connection pool"
                ) from exc
            try:
                await health_service.require_startup_readiness()
            except ConsoleDatabaseUnavailable as exc:
                raise ConsoleStartupError(
                    "Console API could not inspect database compatibility"
                ) from exc
            yield
        finally:
            if opened:
                await pool.close(
                    timeout=configured_settings.pool_close_timeout_seconds
                )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        with console_logging(logger):
            emit("console.api.starting", "Console API starting")
            try:
                async with database_lifespan(app):
                    emit("console.api.ready", "Console API startup admission passed")
                    yield
            except BaseException:
                emit("console.api.failed", "Console API lifecycle failed", level="ERROR", reason="lifecycle_failed")
                raise
            finally:
                emit("console.api.stopped", "Console API lifespan ended")

    app = FastAPI(
        title="Trader Console API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.add_middleware(RequestDiagnostics, logger=logger)
    app.state.scope = configured_settings.scope
    app.state.context_service = ContextService(configured_settings.scope)
    app.state.authentication_provider = authentication_provider
    from .routers.authentication import router as authentication_router

    from .routers.implementation_admissions import router as implementation_admissions_router
    app.include_router(implementation_admissions_router)
    app.include_router(authentication_router)
    app.include_router(health_router)
    app.include_router(context_router)
    app.include_router(catalogue_router)
    app.include_router(backtest_definition_router)
    from .routers.named_experiments import router as named_experiment_router
    app.include_router(named_experiment_router)
    from .routers.run_observations import router as run_observation_router
    app.include_router(run_observation_router)
    app.include_router(backtest_execution_router)
    app.include_router(resource_router)
    app.include_router(saved_data_scope_router)
    app.include_router(data_qualification_router)
    app.include_router(data_scope_comparison_router)
    app.include_router(paper_runtime_router)
    app.include_router(paper_operator_command_router)
    app.include_router(next_research_decision_router)
    app.include_router(decision_basis_router)
    app.include_router(agent_session_router)
    app.include_router(hypothesis_brief_router)
    app.include_router(component_library_router)
    app.include_router(research_authoring_router)
    app.include_router(source_attachment_router)
    app.include_router(strategy_candidate_router)
    app.include_router(protocol_review_router)
    app.include_router(protocol_proposals_router)
    app.include_router(candidate_executions_router)
    from .routers.comparison_views import router as comparison_view_router

    app.include_router(comparison_view_router)
    return app


def main(arguments: list[str] | None = None) -> None:
    """Run the Console API using environment-owned configuration."""
    parser = ArgumentParser(description="Run the Trader Console API.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--log-level", choices=("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"))
    parser.add_argument("--log-format", choices=("human", "json"))
    parsed = parser.parse_args(arguments)

    import uvicorn

    logger = RuntimeLogger("trader_console_api", resolve_config(level=parsed.log_level, format=parsed.log_format))
    try:
        settings = ConsoleApiSettings.from_environment()
        if settings.local_authentication is not None:
            from urllib.parse import urlsplit

            origin = urlsplit(settings.local_authentication.api_origin)
            if parsed.host != origin.hostname or parsed.port != origin.port:
                raise ValueError("Local authentication API origin must match the loopback CLI binding")
        app = create_app(settings=settings, runtime_logger=logger)
    except Exception:
        with console_logging(logger):
            emit("console.api.configuration_failed", "Console API configuration failed", level="ERROR")
        raise SystemExit(1) from None
    uvicorn.run(
        app,
        host=parsed.host,
        port=parsed.port,
        reload=False,
        access_log=False,
        log_config={"version": 1, "disable_existing_loggers": False,
                    "handlers": {"safe_console": {"class": "trader_console_api.diagnostics.SafeServerHandler", "level_name": parsed.log_level, "format_name": parsed.log_format}},
                    "loggers": {"uvicorn": {"handlers": ["safe_console"], "level": "WARNING", "propagate": False},
                                "uvicorn.error": {"handlers": ["safe_console"], "level": "WARNING", "propagate": False},
                                "uvicorn.access": {"handlers": [], "propagate": False}}},
    )


__all__ = [
    "AuthenticationProvider",
    "ConsoleStartupError",
    "create_app",
    "main",
]
