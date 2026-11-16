"""Persist canonical research artifacts and typed projections in Postgres.

The store validates artifact identity and governance metadata and writes the base
record and context-owned projection atomically. Mutable writes update their row;
immutable writes insert once and reject conflicting retries, including attempts
through the mutable writer. Incompatible legacy schemas fail closed rather
than being read through a compatibility layer.
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from trader_research.foundation.artifacts import (
    ResearchArtifactConflict,
    ResearchArtifactNotFound,
    ResearchArtifactRecord,
    ResearchArtifactStoreError,
    build_artifact_record,
)
from trader_research.foundation.artifacts.store import normalize_immutable_record, validate_immutable_replay
from .projections import ProjectionRegistry, default_projection_registry

try:  # pragma: no cover - exercised by postgres integration tests
    import psycopg
    from psycopg.rows import dict_row
    from psycopg.types.json import Jsonb
except ImportError:  # pragma: no cover - optional dependency
    psycopg = None  # type: ignore[assignment]
    dict_row = None  # type: ignore[assignment]
    Jsonb = None  # type: ignore[misc,assignment]


RESEARCH_ARTIFACT_SCHEMA_STATEMENTS: tuple[str, ...] = (
    """
    DO $$
    BEGIN
        IF EXISTS (
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name = 'research_artifacts'
              AND column_name = 'agent_owner'
        ) THEN
            RAISE EXCEPTION
                'legacy research_artifacts schema detected; drop the table before the ORCH-GOV cutover';
        END IF;
    END
    $$
    """,
    """
    CREATE TABLE IF NOT EXISTS research_artifacts (
        artifact_type TEXT NOT NULL,
        artifact_id TEXT NOT NULL,
        domain_owner TEXT NOT NULL,
        producer_tool TEXT NOT NULL,
        requested_by TEXT,
        actor TEXT,
        status TEXT,
        schema_version TEXT NOT NULL,
        source_hash TEXT,
        immutable BOOLEAN NOT NULL DEFAULT FALSE,
        recorded_txid BIGINT NOT NULL DEFAULT txid_current(),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
        payload JSONB NOT NULL,
        PRIMARY KEY (artifact_type, artifact_id)
    )
    """,
    "ALTER TABLE research_artifacts ADD COLUMN IF NOT EXISTS immutable BOOLEAN NOT NULL DEFAULT FALSE",
    "ALTER TABLE research_artifacts ADD COLUMN IF NOT EXISTS recorded_txid BIGINT NOT NULL DEFAULT txid_current()",
    """
    CREATE OR REPLACE FUNCTION protect_immutable_research_artifact() RETURNS trigger
    LANGUAGE plpgsql AS $$
    BEGIN
        IF OLD.immutable THEN
            RAISE EXCEPTION 'immutable research artifact cannot be changed';
        END IF;
        IF TG_OP = 'DELETE' THEN
            RETURN OLD;
        END IF;
        RETURN NEW;
    END
    $$
    """,
    """CREATE OR REPLACE TRIGGER research_artifact_immutable_guard BEFORE UPDATE OR DELETE ON research_artifacts
       FOR EACH ROW EXECUTE FUNCTION protect_immutable_research_artifact()""",
    """
    CREATE TABLE IF NOT EXISTS research_objectives (
        objective_id TEXT PRIMARY KEY,
        status TEXT NOT NULL,
        requested_by TEXT NOT NULL,
        actor TEXT NOT NULL,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_agent_sessions (
        session_id TEXT PRIMARY KEY,
        operator_id TEXT NOT NULL,
        model_profile_id TEXT NOT NULL,
        tool_catalog_id TEXT NOT NULL,
        status TEXT NOT NULL,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_agent_decision_receipts (
        receipt_id TEXT PRIMARY KEY,
        session_id TEXT NOT NULL,
        branch_id TEXT NOT NULL,
        sequence INTEGER NOT NULL,
        actor TEXT NOT NULL,
        program_id TEXT NOT NULL,
        model_profile_id TEXT NOT NULL,
        action TEXT NOT NULL,
        status TEXT NOT NULL,
        decision_digest TEXT NOT NULL,
        evidence_ref_count INTEGER NOT NULL DEFAULT 0,
        payload JSONB NOT NULL,
        UNIQUE (session_id, branch_id, sequence)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_next_decisions (
        artifact_id TEXT PRIMARY KEY,
        decision_id TEXT NOT NULL,
        revision INTEGER NOT NULL CHECK (revision >= 1),
        outcome TEXT NOT NULL CHECK (outcome IN ('reject', 'refine', 'continue')),
        source_run_id TEXT NOT NULL,
        operator TEXT NOT NULL,
        decided_at TIMESTAMPTZ NOT NULL,
        supersedes_artifact_id TEXT,
        decision_digest TEXT NOT NULL,
        payload JSONB NOT NULL,
        UNIQUE (decision_id, revision)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_experiment_protocol_proposals (
        proposal_id TEXT PRIMARY KEY,
        protocol_id TEXT NOT NULL,
        objective_id TEXT NOT NULL,
        task_id TEXT NOT NULL,
        design_digest TEXT NOT NULL,
        status TEXT NOT NULL,
        requested_by TEXT NOT NULL,
        proposed_by TEXT NOT NULL,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_experiment_protocols (
        protocol_id TEXT PRIMARY KEY,
        objective_id TEXT NOT NULL,
        status TEXT NOT NULL,
        requested_by TEXT NOT NULL,
        proposed_by TEXT NOT NULL,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_workflow_plans (
        plan_id TEXT PRIMARY KEY,
        objective_id TEXT NOT NULL,
        protocol_id TEXT NOT NULL,
        template_id TEXT NOT NULL,
        template_version TEXT NOT NULL,
        status TEXT NOT NULL,
        requested_by TEXT NOT NULL,
        actor TEXT NOT NULL,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_workflow_outcomes (
        outcome_id TEXT PRIMARY KEY,
        workflow_id TEXT NOT NULL,
        plan_id TEXT NOT NULL,
        status TEXT NOT NULL,
        review_ref_count INTEGER NOT NULL DEFAULT 0,
        requested_by TEXT NOT NULL,
        actor TEXT NOT NULL,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_implementation_versions (
        implementation_version_id TEXT PRIMARY KEY,
        implementation_kind TEXT NOT NULL,
        name TEXT NOT NULL,
        version TEXT NOT NULL,
        status TEXT NOT NULL,
        source_hash TEXT NOT NULL,
        authoring_origin TEXT NOT NULL,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_implementation_validations (
        validation_id TEXT PRIMARY KEY,
        implementation_version_id TEXT NOT NULL,
        implementation_kind TEXT NOT NULL,
        status TEXT NOT NULL,
        valid BOOLEAN NOT NULL,
        source_hash TEXT NOT NULL,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_strategy_specifications (
        strategy_specification_id TEXT PRIMARY KEY,
        implementation_version_id TEXT NOT NULL,
        status TEXT NOT NULL,
        source_hash TEXT NOT NULL,
        tunable_fields TEXT[] NOT NULL DEFAULT '{}',
        decision_scope TEXT NOT NULL DEFAULT 'per_symbol',
        prediction_binding_count INTEGER NOT NULL DEFAULT 0,
        payload JSONB NOT NULL
    )
    """,
    "ALTER TABLE research_strategy_specifications ADD COLUMN IF NOT EXISTS decision_scope TEXT NOT NULL DEFAULT 'per_symbol'",
    "ALTER TABLE research_strategy_specifications ADD COLUMN IF NOT EXISTS prediction_binding_count INTEGER NOT NULL DEFAULT 0",
    """
    CREATE TABLE IF NOT EXISTS research_strategy_specification_validations (
        validation_id TEXT PRIMARY KEY,
        strategy_specification_id TEXT NOT NULL,
        status TEXT NOT NULL,
        valid BOOLEAN NOT NULL,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_risk_stack_specifications (
        risk_stack_specification_id TEXT PRIMARY KEY,
        implementation_version_ids TEXT[] NOT NULL DEFAULT '{}',
        status TEXT NOT NULL,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_risk_stack_specification_validations (
        validation_id TEXT PRIMARY KEY,
        risk_stack_specification_id TEXT NOT NULL,
        status TEXT NOT NULL,
        valid BOOLEAN NOT NULL,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_backtest_specifications (
        backtest_specification_id TEXT PRIMARY KEY,
        strategy_specification_id TEXT NOT NULL,
        risk_stack_specification_id TEXT,
        dataset_id TEXT NOT NULL,
        status TEXT NOT NULL,
        parent_specification_ref TEXT,
        selection_origin_ref TEXT,
        variant_reason TEXT,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_backtest_specification_validations (
        validation_id TEXT PRIMARY KEY,
        backtest_specification_id TEXT NOT NULL,
        status TEXT NOT NULL,
        valid BOOLEAN NOT NULL,
        dataset_hash TEXT NOT NULL,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_parameter_optimization_plans (
        optimization_plan_id TEXT PRIMARY KEY,
        base_backtest_specification_id TEXT NOT NULL,
        objective_implementation_version_id TEXT NOT NULL,
        direction TEXT NOT NULL,
        seed BIGINT NOT NULL,
        max_trials INTEGER NOT NULL,
        status TEXT NOT NULL,
        parent_plan_ref TEXT,
        variant_reason TEXT,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_parameter_optimization_runs (
        optimization_run_id TEXT PRIMARY KEY,
        optimization_plan_id TEXT NOT NULL,
        engine_name TEXT NOT NULL,
        engine_version TEXT NOT NULL,
        engine_configuration_digest TEXT NOT NULL,
        seed BIGINT NOT NULL,
        status TEXT NOT NULL,
        selected_trial_id TEXT,
        selected_backtest_specification_id TEXT,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_parameter_optimization_trials (
        trial_id TEXT PRIMARY KEY,
        optimization_run_id TEXT NOT NULL,
        optimization_plan_id TEXT NOT NULL,
        sequence INTEGER NOT NULL,
        status TEXT NOT NULL,
        objective_value DOUBLE PRECISION,
        parameters JSONB NOT NULL,
        child_backtest_specification_id TEXT,
        child_backtest_run_id TEXT,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_experiment_tracking_projections (
        projection_id TEXT PRIMARY KEY,
        canonical_run_id TEXT NOT NULL,
        tracking_profile TEXT NOT NULL,
        status TEXT NOT NULL,
        authoritative BOOLEAN NOT NULL,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_parameter_optimization_evaluations (
        report_id TEXT PRIMARY KEY,
        optimization_run_id TEXT NOT NULL,
        holdout_backtest_run_id TEXT,
        status TEXT NOT NULL,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_parameter_optimization_audit_plans (
        audit_plan_id TEXT PRIMARY KEY,
        baseline_optimization_run_id TEXT NOT NULL,
        status TEXT NOT NULL,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_parameter_optimization_robustness_reports (
        report_id TEXT PRIMARY KEY,
        audit_plan_id TEXT NOT NULL,
        baseline_optimization_run_id TEXT NOT NULL,
        status TEXT NOT NULL,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_methodology_candidates (
        candidate_id TEXT PRIMARY KEY,
        status TEXT,
        families TEXT[] NOT NULL DEFAULT '{}',
        source_ids TEXT[] NOT NULL DEFAULT '{}',
        chunk_ids TEXT[] NOT NULL DEFAULT '{}',
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_methodology_field_extractions (
        extraction_id TEXT PRIMARY KEY,
        candidate_id TEXT NOT NULL,
        status TEXT NOT NULL,
        populated_field_count INTEGER NOT NULL DEFAULT 0,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_methodology_evidence_packets (
        evidence_packet_id TEXT PRIMARY KEY,
        candidate_id TEXT NOT NULL,
        family TEXT NOT NULL,
        readiness_goal TEXT NOT NULL,
        status TEXT NOT NULL,
        source_ids TEXT[] NOT NULL DEFAULT '{}',
        chunk_ids TEXT[] NOT NULL DEFAULT '{}',
        missing_roles TEXT[] NOT NULL DEFAULT '{}',
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_methodology_validations (
        validation_id TEXT PRIMARY KEY,
        candidate_id TEXT NOT NULL,
        status TEXT NOT NULL,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_backtest_runs (
        run_id TEXT PRIMARY KEY,
        backtest_kind TEXT NOT NULL,
        status TEXT,
        dataset_id TEXT,
        backtest_specification_id TEXT NOT NULL,
        strategy_specification_id TEXT NOT NULL,
        risk_stack_specification_id TEXT,
        selection_origin_ref TEXT,
        parent_specification_ref TEXT,
        variant_reason TEXT,
        summary JSONB NOT NULL DEFAULT '{}'::jsonb,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_ml_deployments (
        deployment_id TEXT PRIMARY KEY,
        model_version_id TEXT NOT NULL,
        feature_set_id TEXT NOT NULL,
        adapter_profile TEXT NOT NULL,
        inference_scope TEXT NOT NULL,
        decision_scope TEXT NOT NULL,
        eligibility TEXT[] NOT NULL DEFAULT '{}',
        status TEXT NOT NULL,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_ml_deployment_validations (
        validation_id TEXT PRIMARY KEY,
        deployment_id TEXT NOT NULL,
        status TEXT NOT NULL,
        valid BOOLEAN NOT NULL,
        adapter_status TEXT NOT NULL,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_paper_candidate_admissions (
        admission_id TEXT PRIMARY KEY,
        candidate_ref TEXT NOT NULL,
        strategy_version TEXT NOT NULL,
        risk_version TEXT NOT NULL,
        data_version TEXT NOT NULL,
        decision TEXT NOT NULL,
        approver TEXT NOT NULL,
        decided_at TIMESTAMPTZ NOT NULL,
        expires_at TIMESTAMPTZ,
        revoked_at TIMESTAMPTZ,
        status TEXT NOT NULL,
        payload JSONB NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_jobs (
        job_id TEXT PRIMARY KEY,
        operation_kind TEXT NOT NULL CHECK (
            operation_kind IN ('backtest', 'optimization', 'walk_forward', 'training')
        ),
        request_ref TEXT NOT NULL,
        request_digest TEXT NOT NULL,
        idempotency_key TEXT NOT NULL UNIQUE,
        requested_by TEXT NOT NULL,
        actor TEXT NOT NULL,
        code_identity TEXT NOT NULL,
        environment_identity TEXT NOT NULL,
        status TEXT NOT NULL CHECK (
            status IN (
                'queued', 'running', 'partial', 'succeeded', 'failed',
                'cancelled', 'ambiguous', 'reconciliation_required'
            )
        ),
        attempt INTEGER NOT NULL CHECK (attempt >= 0),
        lease_id TEXT,
        lease_expires_at TIMESTAMPTZ,
        produced_artifact_refs JSONB NOT NULL DEFAULT '[]'::jsonb,
        warnings JSONB NOT NULL DEFAULT '[]'::jsonb,
        blockers JSONB NOT NULL DEFAULT '[]'::jsonb,
        retryable BOOLEAN NOT NULL DEFAULT FALSE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_job_transitions (
        transition_id BIGSERIAL PRIMARY KEY,
        job_id TEXT NOT NULL REFERENCES research_jobs(job_id),
        from_status TEXT,
        to_status TEXT NOT NULL,
        attempt INTEGER NOT NULL CHECK (attempt >= 0),
        lease_id TEXT,
        lease_expires_at TIMESTAMPTZ,
        produced_artifact_refs JSONB NOT NULL DEFAULT '[]'::jsonb,
        warnings JSONB NOT NULL DEFAULT '[]'::jsonb,
        blockers JSONB NOT NULL DEFAULT '[]'::jsonb,
        retryable BOOLEAN NOT NULL DEFAULT FALSE,
        occurred_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX IF NOT EXISTS research_artifacts_type_status_idx ON research_artifacts(artifact_type, status)",
    """CREATE INDEX IF NOT EXISTS research_artifacts_immutable_scope_idx ON research_artifacts
        (requested_by, (metadata->>'scope_id'), artifact_type, created_at DESC, artifact_id DESC)
        WHERE immutable""",
    (
        "CREATE INDEX IF NOT EXISTS research_job_transitions_job_idx "
        "ON research_job_transitions(job_id, transition_id)"
    ),
    (
        "CREATE INDEX IF NOT EXISTS research_workflow_outcomes_plan_status_idx "
        "ON research_workflow_outcomes(plan_id, status)"
    ),
    (
        "CREATE INDEX IF NOT EXISTS research_agent_decisions_session_branch_idx "
        "ON research_agent_decision_receipts(session_id, branch_id, sequence)"
    ),
    (
        "CREATE INDEX IF NOT EXISTS research_next_decisions_run_revision_idx "
        "ON research_next_decisions(source_run_id, decision_id, revision)"
    ),
    (
        "CREATE INDEX IF NOT EXISTS research_methodology_candidates_status_idx "
        "ON research_methodology_candidates(status)"
    ),
    "CREATE INDEX IF NOT EXISTS research_backtest_runs_kind_status_idx ON research_backtest_runs(backtest_kind, status)",
    (
        "CREATE INDEX IF NOT EXISTS research_ml_deployments_model_status_idx "
        "ON research_ml_deployments(model_version_id, status)"
    ),
    (
        "CREATE INDEX IF NOT EXISTS research_optimization_trials_run_sequence_idx "
        "ON research_parameter_optimization_trials(optimization_run_id, sequence)"
    ),
    (
        "CREATE INDEX IF NOT EXISTS research_optimization_runs_plan_status_idx "
        "ON research_parameter_optimization_runs(optimization_plan_id, status)"
    ),
    (
        "CREATE INDEX IF NOT EXISTS research_paper_candidate_admissions_decision_idx "
        "ON research_paper_candidate_admissions(decision, expires_at)"
    ),
)


class PostgresResearchArtifactStore:
    """Structured Postgres store for research artifacts and evidence bundles."""

    backend = "postgres"

    def __init__(
        self,
        *,
        dsn: str | None = None,
        host: str | None = None,
        port: int | None = None,
        dbname: str | None = None,
        user: str | None = None,
        password: str | None = None,
        ensure_schema: bool = True,
        projection_registry: ProjectionRegistry | None = None,
    ) -> None:
        if psycopg is None:
            raise ImportError(
                "psycopg is required to use PostgresResearchArtifactStore"
            )
        if dsn:
            self._connection = psycopg.connect(dsn, row_factory=dict_row)
        else:
            self._connection = psycopg.connect(
                host=host,
                port=port,
                dbname=dbname,
                user=user,
                password=password,
                row_factory=dict_row,
            )
        self._connection.autocommit = True
        self._owns_connection = True
        self._projection_registry = projection_registry or default_projection_registry()
        if ensure_schema:
            self.ensure_schema()

    @classmethod
    def from_connection(cls, connection: Any, *,
                        projection_registry: ProjectionRegistry | None = None) -> PostgresResearchArtifactStore:
        """Use a caller-owned synchronous connection in its existing transaction.

        The caller supplies mapping rows and owns pool checkout, commit, rollback,
        timeouts and close. Construction performs no connection, schema or
        autocommit change. This lets an outer application commit canonical
        artifacts and governance receipts together before acknowledging a command.
        ``close`` never closes this borrowed connection.
        """
        instance = cls.__new__(cls)
        instance._connection = connection
        instance._owns_connection = False
        instance._projection_registry = projection_registry or default_projection_registry()
        return instance

    def ensure_schema(self) -> None:
        """Create and migrate research-artifact tables."""
        try:
            with self._connection.cursor() as cursor:
                for statement in RESEARCH_ARTIFACT_SCHEMA_STATEMENTS:
                    cursor.execute(statement)
        except Exception as exc:  # pragma: no cover - driver-specific details
            raise ResearchArtifactStoreError(
                f"failed to initialize research artifact schema: {exc}"
            ) from exc

    def runtime_summary(self) -> Mapping[str, Any]:
        """Return non-secret store runtime metadata."""
        return {"backend": self.backend, "configured": True, "schema": "public"}

    def save_immutable_artifact(self, record: ResearchArtifactRecord) -> ResearchArtifactRecord:
        """Atomically insert immutable content, or verify an identical retry.

        Conflicting identities never update payloads, provenance or timestamps.
        Concurrent inserts serialize at the unique key; projections commit with
        the winning insert. A mutable identity cannot be silently converted.
        """
        record = normalize_immutable_record(record)
        with self._connection.transaction():
            inserted = self._connection.execute(
                """
                INSERT INTO research_artifacts (
                    artifact_type, artifact_id, domain_owner, producer_tool,
                    requested_by, actor, status, schema_version, source_hash,
                    metadata, payload, immutable
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,TRUE)
                ON CONFLICT (artifact_type, artifact_id) DO NOTHING
                RETURNING artifact_id
                """,
                [record.artifact_type, record.artifact_id, record.domain_owner, record.producer_tool,
                 record.requested_by, record.actor, record.status, record.schema_version,
                 record.source_hash, Jsonb(dict(record.metadata)), Jsonb(dict(record.payload))],
            ).fetchone()
            if inserted is not None:
                self._projection_registry.write(self._connection, record, json_value=Jsonb)
            else:
                row = self._connection.execute(
                    "SELECT immutable FROM research_artifacts WHERE artifact_type=%s AND artifact_id=%s FOR UPDATE",
                    [record.artifact_type, record.artifact_id],
                ).fetchone()
                if row is None or not row["immutable"]:
                    raise ResearchArtifactConflict("identity belongs to a mutable artifact")
            retained = self.load_artifact_record(record.artifact_type, record.artifact_id)
            validate_immutable_replay(retained, record)
            return retained

    def save_artifact(
        self,
        *,
        artifact_type: str,
        artifact_id: str,
        domain_owner: str,
        producer_tool: str,
        payload: Mapping[str, Any],
        requested_by: str | None = None,
        actor: str | None = None,
        status: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        source_hash: str | None = None,
    ) -> ResearchArtifactRecord:
        """Persist a canonical artifact and its typed projection atomically.

        The record is normalized and governance-validated before an upsert of the
        base ``research_artifacts`` row. The registered context writer then updates
        its query projection inside the same Postgres transaction; either both
        writes commit or both roll back.

        Returns:
            The normalized record submitted to Postgres.
        """
        record = build_artifact_record(
            artifact_type=artifact_type,
            artifact_id=artifact_id,
            domain_owner=domain_owner,
            producer_tool=producer_tool,
            payload=payload,
            requested_by=requested_by,
            actor=actor,
            status=status,
            metadata=metadata,
            source_hash=source_hash,
        )
        with self._connection.transaction():
            write = self._connection.execute(
                """
                INSERT INTO research_artifacts (
                    artifact_type, artifact_id, domain_owner, producer_tool,
                    requested_by, actor, status, schema_version, source_hash,
                    metadata, payload
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (artifact_type, artifact_id) DO UPDATE SET
                    domain_owner = EXCLUDED.domain_owner,
                    producer_tool = EXCLUDED.producer_tool,
                    requested_by = EXCLUDED.requested_by,
                    actor = EXCLUDED.actor,
                    status = EXCLUDED.status,
                    schema_version = EXCLUDED.schema_version,
                    source_hash = EXCLUDED.source_hash,
                    metadata = EXCLUDED.metadata,
                    payload = EXCLUDED.payload,
                    updated_at = now()
                WHERE NOT research_artifacts.immutable
                """,
                [
                    record.artifact_type,
                    record.artifact_id,
                    record.domain_owner,
                    record.producer_tool,
                    record.requested_by,
                    record.actor,
                    record.status,
                    record.schema_version,
                    record.source_hash,
                    Jsonb(dict(record.metadata)),
                    Jsonb(dict(record.payload)),
                ],
            )
            if write.rowcount != 1:
                raise ResearchArtifactConflict("immutable artifact cannot be overwritten")
            self._projection_registry.write(
                self._connection,
                record,
                json_value=Jsonb,
            )
        return record

    def load_artifact(self, artifact_type: str, artifact_id: str) -> Mapping[str, Any]:
        """Load one artifact payload by type and ID."""
        return self.load_artifact_record(artifact_type, artifact_id).payload

    def load_artifact_record(
        self, artifact_type: str, artifact_id: str
    ) -> ResearchArtifactRecord:
        """Load and normalize one complete canonical artifact record.

        Ownership, producer, workflow attribution, status, hashes, timestamps,
        metadata, and payload are reconstructed from the base table rather than a
        typed projection.

        Raises:
            ResearchArtifactNotFound: If the exact type and ID do not exist.
        """
        row = self._connection.execute(
            """
            SELECT artifact_type, artifact_id, domain_owner, producer_tool,
                   requested_by, actor, status, schema_version, source_hash,
                   created_at, updated_at, metadata, payload
            FROM research_artifacts
            WHERE artifact_type = %s AND artifact_id = %s
            """,
            [artifact_type, artifact_id],
        ).fetchone()
        if row is None:
            raise ResearchArtifactNotFound(
                f"unknown research artifact: {artifact_type}/{artifact_id}"
            )
        return ResearchArtifactRecord(
            artifact_type=str(row["artifact_type"]),
            artifact_id=str(row["artifact_id"]),
            domain_owner=str(row["domain_owner"]),
            producer_tool=str(row["producer_tool"]),
            requested_by=row["requested_by"],
            actor=row["actor"],
            status=row["status"],
            schema_version=str(row["schema_version"]),
            source_hash=row["source_hash"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            metadata=dict(row["metadata"] or {}),
            payload=dict(row["payload"] or {}),
        )

    def list_artifacts(
        self,
        *,
        artifact_type: str | None = None,
        artifact_ids: Sequence[str] | None = None,
    ) -> tuple[ResearchArtifactRecord, ...]:
        """List complete canonical records with optional type and ID filters.

        Filters are translated to parameterized SQL and results are ordered by
        artifact type and ID. Each row is normalized to the same record shape as
        ``load_artifact_record``; projection tables are not consulted.
        """
        where: list[str] = []
        params: list[Any] = []
        if artifact_type:
            where.append("artifact_type = %s")
            params.append(artifact_type)
        if artifact_ids:
            where.append("artifact_id = ANY(%s)")
            params.append(list(artifact_ids))
        query = """
            SELECT artifact_type, artifact_id, domain_owner, producer_tool,
                   requested_by, actor, status, schema_version, source_hash,
                   created_at, updated_at, metadata, payload
            FROM research_artifacts
        """
        if where:
            query += " WHERE " + " AND ".join(where)
        query += " ORDER BY artifact_type, artifact_id"
        rows = self._connection.execute(query, params).fetchall()
        return tuple(
            ResearchArtifactRecord(
                artifact_type=str(row["artifact_type"]),
                artifact_id=str(row["artifact_id"]),
                domain_owner=str(row["domain_owner"]),
                producer_tool=str(row["producer_tool"]),
                requested_by=row["requested_by"],
                actor=row["actor"],
                status=row["status"],
                schema_version=str(row["schema_version"]),
                source_hash=row["source_hash"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
                metadata=dict(row["metadata"] or {}),
                payload=dict(row["payload"] or {}),
            )
            for row in rows
        )

    def connection(self) -> Any:
        """Return the underlying psycopg connection for integration tests."""
        return self._connection

    def close(self) -> None:
        """Close an owned connection; leave a caller's borrowed connection open."""
        if self._owns_connection:
            self._connection.close()
