"""Postgres event-store schema definitions."""

from __future__ import annotations

from typing import Final


CONSOLE_INDICATOR_INDEX_SQL: Final[str] = """
CREATE INDEX IF NOT EXISTS indicator_events_run_clock_idx
ON public.indicator_events(run_id, bar_ts)
"""

# Tables accepted by the generic append-only event insertion path.
POSTGRES_EVENT_TABLES: Final[frozenset[str]] = frozenset(
    {
        "runs",
        "trading_sessions",
        "run_events",
        "stock_bar_events",
        "crypto_bar_events",
        "signal_events",
        "indicator_events",
        "prediction_events",
        "order_events",
        "fill_events",
        "account_action_events",
        "rebalance_plans",
        "cash_financing_policies",
        "cash_accrual_events",
        "backtest_account_boundaries",
        "daily_account_series",
        "matched_account_comparisons",
        "rebalance_executions",
        "short_borrow_policies",
        "borrow_charge_events",
        "risk_compositions",
        "risk_decisions",
        "position_snapshots",
        "portfolio_snapshots",
        "config_kv",
        "metrics_snapshots",
        "experiments",
        "experiment_runs",
    }
)

# Market-data event tables with idempotent bar insertion constraints.
BAR_EVENT_TABLES: Final[frozenset[str]] = frozenset({"stock_bar_events", "crypto_bar_events"})

# Idempotent schema creation and migration statements for the event store.
POSTGRES_SCHEMA_STATEMENTS: Final[tuple[str, ...]] = (
    """CREATE TABLE IF NOT EXISTS evidence_streams (
        stream_id TEXT PRIMARY KEY,
        owner_id TEXT NOT NULL,
        committed_sequence BIGINT NOT NULL DEFAULT 0 CHECK (committed_sequence >= 0)
    )""",
    """CREATE TABLE IF NOT EXISTS evidence_groups (
        stream_id TEXT NOT NULL REFERENCES evidence_streams(stream_id),
        sequence BIGINT NOT NULL CHECK (sequence > 0),
        digest TEXT NOT NULL CHECK (length(digest) = 64),
        event_count INTEGER NOT NULL CHECK (event_count > 0),
        committed_at TIMESTAMPTZ NOT NULL DEFAULT transaction_timestamp(),
        PRIMARY KEY (stream_id, sequence)
    )""",
    """CREATE TABLE IF NOT EXISTS matched_account_comparisons (
        comparison_id TEXT PRIMARY KEY, payload JSONB NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS short_borrow_policies (
        run_id TEXT PRIMARY KEY, policy_id TEXT NOT NULL, policy JSONB NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS borrow_charge_events (
        event_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, policy_id TEXT NOT NULL,
        start_at TIMESTAMPTZ NOT NULL, end_at TIMESTAMPTZ NOT NULL,
        cash_before DOUBLE PRECISION NOT NULL, cash_after DOUBLE PRECISION NOT NULL,
        borrow_fee DOUBLE PRECISION NOT NULL, collateral DOUBLE PRECISION NOT NULL, evidence JSONB NOT NULL,
        UNIQUE (run_id,start_at,end_at)
    )""",
    """CREATE TABLE IF NOT EXISTS rebalance_executions (
        run_id TEXT NOT NULL, cycle_id TEXT NOT NULL, plan_id TEXT, execution_at TIMESTAMPTZ NOT NULL,
        outcome TEXT NOT NULL, evidence JSONB NOT NULL, PRIMARY KEY (run_id, cycle_id)
    )""",
    """CREATE TABLE IF NOT EXISTS daily_account_series (
        series_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, payload JSONB NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS backtest_account_boundaries (
        run_id TEXT NOT NULL, kind TEXT NOT NULL, occurred_at TIMESTAMPTZ NOT NULL, evidence JSONB NOT NULL,
        PRIMARY KEY (run_id, kind)
    )""",
    """CREATE TABLE IF NOT EXISTS cash_financing_policies (
        run_id TEXT PRIMARY KEY, policy_id TEXT NOT NULL, policy JSONB NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS cash_accrual_events (
        event_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, policy_id TEXT NOT NULL,
        start_at TIMESTAMPTZ NOT NULL, end_at TIMESTAMPTZ NOT NULL,
        cash_before DOUBLE PRECISION NOT NULL, cash_after DOUBLE PRECISION NOT NULL,
        amount DOUBLE PRECISION NOT NULL, kind TEXT NOT NULL,
        UNIQUE (run_id, start_at, end_at)
    )""",
    """CREATE TABLE IF NOT EXISTS rebalance_plans (
        run_id TEXT NOT NULL, cycle_id TEXT NOT NULL, plan_id TEXT NOT NULL,
        decision_at TIMESTAMPTZ NOT NULL, netting_policy TEXT NOT NULL, plan JSONB NOT NULL,
        PRIMARY KEY (run_id, cycle_id)
    )""",
            """CREATE TABLE IF NOT EXISTS portfolio_snapshots (
                snapshot_id TEXT PRIMARY KEY, snapshot_sequence BIGSERIAL UNIQUE,
                asof_ts TIMESTAMPTZ NOT NULL, position_count INTEGER NOT NULL CHECK (position_count >= 0),
                cash_balance DOUBLE PRECISION NOT NULL, run_id TEXT, cycle_id TEXT, session_id TEXT
            )""",

            """CREATE TABLE IF NOT EXISTS account_action_events (
                event_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL, policy_id TEXT NOT NULL,
                snapshot_id TEXT NOT NULL, evidence_id TEXT NOT NULL,
                action_id TEXT NOT NULL, symbol TEXT NOT NULL, security_id TEXT NOT NULL,
                effective_at TIMESTAMPTZ NOT NULL, kind TEXT NOT NULL, value DOUBLE PRECISION NOT NULL,
                cash_timing TEXT NOT NULL,
                qty_before DOUBLE PRECISION NOT NULL, qty_after DOUBLE PRECISION NOT NULL,
                avg_price_before DOUBLE PRECISION, avg_price_after DOUBLE PRECISION,
                cash_before DOUBLE PRECISION NOT NULL, cash_after DOUBLE PRECISION NOT NULL,
                cash_delta DOUBLE PRECISION NOT NULL,
                UNIQUE (run_id, action_id)
            )""",
            """
            CREATE TABLE IF NOT EXISTS runs (
                run_id TEXT PRIMARY KEY,
                run_type TEXT,
                started_at TIMESTAMPTZ,
                finished_at TIMESTAMPTZ,
                status TEXT,
                error_message TEXT,
                config_snapshot JSONB,
                mode TEXT,
                symbols TEXT[],
                timeframe TEXT,
                start_ts TIMESTAMPTZ,
                end_ts TIMESTAMPTZ
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS trading_sessions (
                session_id TEXT PRIMARY KEY,
                strategy_id TEXT,
                started_at TIMESTAMPTZ,
                finished_at TIMESTAMPTZ,
                status TEXT,
                error_message TEXT,
                config_snapshot JSONB,
                mode TEXT,
                symbols TEXT[],
                timeframe TEXT,
                start_ts TIMESTAMPTZ,
                end_ts TIMESTAMPTZ
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS experiments (
                experiment_id TEXT PRIMARY KEY,
                name TEXT UNIQUE,
                description TEXT,
                tags TEXT[],
                created_at TIMESTAMPTZ,
                updated_at TIMESTAMPTZ,
                metadata JSONB
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS experiment_runs (
                experiment_run_id TEXT PRIMARY KEY,
                experiment_id TEXT,
                run_id TEXT,
                status TEXT,
                created_at TIMESTAMPTZ,
                finished_at TIMESTAMPTZ,
                strategy_id TEXT,
                strategy_name TEXT,
                strategy_version TEXT,
                symbols TEXT[],
                asset_class TEXT,
                timeframe TEXT,
                start_ts TIMESTAMPTZ,
                end_ts TIMESTAMPTZ,
                parameters JSONB,
                assumptions JSONB,
                provenance JSONB,
                data_quality JSONB,
                result_summary JSONB,
                artifact_dir TEXT,
                error_message TEXT
            )
            """,
            """
            ALTER TABLE IF EXISTS run_events
            DROP CONSTRAINT IF EXISTS run_events_pkey
            """,
            """
            CREATE TABLE IF NOT EXISTS run_events (
                cycle_id TEXT PRIMARY KEY,
                run_id TEXT,
                session_id TEXT,
                strategy_id TEXT,
                mode TEXT,
                decision_ts TIMESTAMPTZ,
                started_at TIMESTAMPTZ,
                finished_at TIMESTAMPTZ,
                status TEXT,
                error_message TEXT
            )
            """,
            """
            ALTER TABLE IF EXISTS run_events
            ADD COLUMN IF NOT EXISTS cycle_id TEXT
            """,
            """
            ALTER TABLE IF EXISTS run_events
            ADD COLUMN IF NOT EXISTS run_id TEXT
            """,
            """
            ALTER TABLE IF EXISTS run_events
            ADD COLUMN IF NOT EXISTS session_id TEXT
            """,
            """
            ALTER TABLE IF EXISTS run_events
            ADD COLUMN IF NOT EXISTS strategy_id TEXT
            """,
            """
            ALTER TABLE IF EXISTS run_events
            ADD COLUMN IF NOT EXISTS mode TEXT
            """,
            """
            ALTER TABLE IF EXISTS run_events
            ADD COLUMN IF NOT EXISTS decision_ts TIMESTAMPTZ
            """,
            """
            ALTER TABLE IF EXISTS run_events
            ADD COLUMN IF NOT EXISTS started_at TIMESTAMPTZ
            """,
            """
            ALTER TABLE IF EXISTS run_events
            ADD COLUMN IF NOT EXISTS finished_at TIMESTAMPTZ
            """,
            """
            ALTER TABLE IF EXISTS run_events
            ADD COLUMN IF NOT EXISTS status TEXT
            """,
            """
            ALTER TABLE IF EXISTS run_events
            ADD COLUMN IF NOT EXISTS error_message TEXT
            """,
            """
            CREATE TABLE IF NOT EXISTS stock_bar_events (
                symbol TEXT,
                timeframe TEXT,
                ts TIMESTAMPTZ,
                ingested_at TIMESTAMPTZ,
                open DOUBLE PRECISION,
                high DOUBLE PRECISION,
                low DOUBLE PRECISION,
                close DOUBLE PRECISION,
                volume DOUBLE PRECISION,
                trade_count DOUBLE PRECISION,
                vwap DOUBLE PRECISION,
                source TEXT
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS crypto_bar_events (
                symbol TEXT,
                timeframe TEXT,
                ts TIMESTAMPTZ,
                ingested_at TIMESTAMPTZ,
                open DOUBLE PRECISION,
                high DOUBLE PRECISION,
                low DOUBLE PRECISION,
                close DOUBLE PRECISION,
                volume DOUBLE PRECISION,
                trade_count DOUBLE PRECISION,
                vwap DOUBLE PRECISION,
                source TEXT
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS signal_events (
                signal_event_id TEXT,
                run_id TEXT,
                session_id TEXT,
                cycle_id TEXT,
                symbol TEXT,
                signal_name TEXT,
                signal_value DOUBLE PRECISION,
                target_qty DOUBLE PRECISION,
                generated_at TIMESTAMPTZ,
                prediction_event_refs TEXT,
                mapper_id TEXT,
                payload TEXT
            )
            """,
            "ALTER TABLE signal_events ADD COLUMN IF NOT EXISTS signal_event_id TEXT",
            "ALTER TABLE signal_events ADD COLUMN IF NOT EXISTS signal_name TEXT",
            "ALTER TABLE signal_events ADD COLUMN IF NOT EXISTS prediction_event_refs TEXT",
            "ALTER TABLE signal_events ADD COLUMN IF NOT EXISTS mapper_id TEXT",
            "ALTER TABLE signal_events ADD COLUMN IF NOT EXISTS payload TEXT",
            """
            CREATE TABLE IF NOT EXISTS indicator_events (
                run_id TEXT,
                session_id TEXT,
                cycle_id TEXT,
                symbol TEXT,
                indicator_name TEXT,
                value DOUBLE PRECISION,
                bar_ts TIMESTAMPTZ,
                payload TEXT
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS prediction_events (
                prediction_event_id TEXT PRIMARY KEY,
                run_id TEXT,
                session_id TEXT,
                cycle_id TEXT,
                deployment_id TEXT,
                deployment_validation_id TEXT,
                model_version_id TEXT,
                feature_set_id TEXT,
                feature_batch_hash TEXT,
                decision_ts TIMESTAMPTZ,
                symbol TEXT,
                output_name TEXT,
                semantics TEXT,
                horizon TEXT,
                value_payload TEXT,
                latency_ms DOUBLE PRECISION,
                status TEXT,
                error_message TEXT,
                payload TEXT
            )
            """,
            """
            ALTER TABLE signal_events
            ADD COLUMN IF NOT EXISTS session_id TEXT
            """,
            """
            ALTER TABLE indicator_events
            ADD COLUMN IF NOT EXISTS session_id TEXT
            """,
            """
            ALTER TABLE indicator_events
            ADD COLUMN IF NOT EXISTS payload TEXT
            """,
            """
            CREATE TABLE IF NOT EXISTS order_events (
                order_event_id TEXT PRIMARY KEY,
                client_order_id TEXT,
                signal_event_id TEXT,
                run_id TEXT,
                session_id TEXT,
                cycle_id TEXT,
                symbol TEXT,
                side TEXT,
                qty DOUBLE PRECISION,
                order_type TEXT,
                status TEXT,
                broker_order_id TEXT,
                rejection_reason TEXT,
                decision_evidence TEXT,
                created_at TIMESTAMPTZ
            )
            """,
            """
            ALTER TABLE order_events
            ADD COLUMN IF NOT EXISTS rejection_reason TEXT
            """,
            """
            ALTER TABLE order_events
            ADD COLUMN IF NOT EXISTS signal_event_id TEXT
            """,
            """
            ALTER TABLE order_events
            ADD COLUMN IF NOT EXISTS session_id TEXT
            """,
            """
            ALTER TABLE order_events
            ADD COLUMN IF NOT EXISTS decision_evidence TEXT
            """,
            """
            CREATE TABLE IF NOT EXISTS risk_compositions (
                risk_composition_record_id TEXT PRIMARY KEY,
                run_id TEXT,
                session_id TEXT,
                catalogue_version TEXT,
                composition_fingerprint TEXT,
                manager_count INTEGER,
                managers JSONB,
                created_at TIMESTAMPTZ
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS risk_decisions (
                risk_decision_id TEXT PRIMARY KEY,
                composition_fingerprint TEXT,
                run_id TEXT,
                session_id TEXT,
                cycle_id TEXT,
                client_order_id TEXT,
                decision_ts TIMESTAMPTZ,
                manager_id TEXT,
                manager_type TEXT,
                manager_position INTEGER,
                outcome TEXT,
                reason_code TEXT,
                before_qty DOUBLE PRECISION,
                after_qty DOUBLE PRECISION,
                before_order JSONB,
                after_order JSONB
            )
            """,
            """
            ALTER TABLE order_events
            DROP CONSTRAINT IF EXISTS order_events_pkey
            """,
            """
            ALTER TABLE order_events
            ADD COLUMN IF NOT EXISTS order_event_id TEXT
            """,
            """
            UPDATE order_events
            SET order_event_id = CONCAT('order_evt_', md5(random()::text || clock_timestamp()::text))
            WHERE order_event_id IS NULL
            """,
            """
            ALTER TABLE order_events
            ALTER COLUMN order_event_id SET NOT NULL
            """,
            """
            ALTER TABLE order_events
            ADD PRIMARY KEY (order_event_id)
            """,
            """
            CREATE TABLE IF NOT EXISTS fill_events (
                fill_event_id TEXT,
                client_order_id TEXT,
                run_id TEXT,
                session_id TEXT,
                cycle_id TEXT,
                fill_ts TIMESTAMPTZ,
                fill_qty DOUBLE PRECISION,
                raw_fill_price DOUBLE PRECISION,
                slippage_amount DOUBLE PRECISION,
                fee_amount DOUBLE PRECISION,
                fill_price DOUBLE PRECISION
            )
            """,
            """
            ALTER TABLE fill_events
            ADD COLUMN IF NOT EXISTS fill_event_id TEXT
            """,
            """
            ALTER TABLE fill_events
            ADD COLUMN IF NOT EXISTS session_id TEXT
            """,
            """
            ALTER TABLE fill_events
            ADD COLUMN IF NOT EXISTS raw_fill_price DOUBLE PRECISION
            """,
            """
            ALTER TABLE fill_events
            ADD COLUMN IF NOT EXISTS slippage_amount DOUBLE PRECISION
            """,
            """
            ALTER TABLE fill_events
            ADD COLUMN IF NOT EXISTS fee_amount DOUBLE PRECISION
            """,
            """
            CREATE TABLE IF NOT EXISTS position_snapshots (
                asof_ts TIMESTAMPTZ,
                symbol TEXT,
                qty DOUBLE PRECISION,
                avg_price DOUBLE PRECISION,
                cash_balance DOUBLE PRECISION,
                run_id TEXT,
                session_id TEXT,
                cycle_id TEXT
            )
            """,
            """ALTER TABLE position_snapshots ADD COLUMN IF NOT EXISTS snapshot_id TEXT""",
            """CREATE INDEX IF NOT EXISTS position_snapshots_snapshot_id_idx ON position_snapshots(snapshot_id)""",
            """
            CREATE TABLE IF NOT EXISTS config_kv (
                key TEXT PRIMARY KEY,
                value TEXT
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS paper_operator_commands (
                command_id UUID PRIMARY KEY,
                scope_id TEXT NOT NULL,
                command TEXT NOT NULL CHECK (command IN ('start', 'pause', 'stop', 'set_halt', 'clear_halt', 'reconcile')),
                admission_id TEXT NOT NULL,
                idempotency_key TEXT NOT NULL,
                request_digest TEXT NOT NULL,
                requested_by TEXT NOT NULL,
                reason TEXT,
                status TEXT NOT NULL CHECK (status IN ('requested', 'accepted', 'completed', 'rejected', 'ambiguous', 'failed')),
                outcome_code TEXT,
                outcome_message TEXT,
                requested_at TIMESTAMPTZ NOT NULL DEFAULT transaction_timestamp(),
                accepted_at TIMESTAMPTZ,
                completed_at TIMESTAMPTZ,
                UNIQUE (scope_id, idempotency_key)
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS paper_operator_commands_pending_idx
            ON paper_operator_commands(status, requested_at)
            """,
            """
            ALTER TABLE position_snapshots
            ADD COLUMN IF NOT EXISTS cash_balance DOUBLE PRECISION
            """,
            """
            ALTER TABLE position_snapshots
            ADD COLUMN IF NOT EXISTS run_id TEXT
            """,
            """
            ALTER TABLE position_snapshots
            ADD COLUMN IF NOT EXISTS session_id TEXT
            """,
            """
            ALTER TABLE position_snapshots
            ADD COLUMN IF NOT EXISTS cycle_id TEXT
            """,
            """
            CREATE UNIQUE INDEX IF NOT EXISTS stock_bar_events_unique
            ON stock_bar_events(symbol, timeframe, ts, source)
            """,
            """
            CREATE UNIQUE INDEX IF NOT EXISTS crypto_bar_events_unique
            ON crypto_bar_events(symbol, timeframe, ts, source)
            """,
            """
            CREATE UNIQUE INDEX IF NOT EXISTS run_events_cycle_unique
            ON run_events(cycle_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS run_events_run_id_idx
            ON run_events(run_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS run_events_session_id_idx
            ON run_events(session_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS signal_events_run_id_idx
            ON signal_events(run_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS signal_events_event_id_idx
            ON signal_events(signal_event_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS signal_events_session_id_idx
            ON signal_events(session_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS indicator_events_run_id_idx
            ON indicator_events(run_id)
            """,
            CONSOLE_INDICATOR_INDEX_SQL,
            """
            CREATE INDEX IF NOT EXISTS indicator_events_session_id_idx
            ON indicator_events(session_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS prediction_events_run_id_idx
            ON prediction_events(run_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS prediction_events_session_id_idx
            ON prediction_events(session_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS prediction_events_model_version_id_idx
            ON prediction_events(model_version_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS order_events_recovery_clock_idx
            ON order_events (created_at DESC, order_event_id DESC)
            """,
            """
            CREATE INDEX IF NOT EXISTS fill_events_recovery_client_idx
            ON fill_events (client_order_id, fill_ts DESC, fill_event_id DESC)
            """,
            """
            CREATE INDEX IF NOT EXISTS order_events_run_id_idx
            ON order_events(run_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS order_events_session_id_idx
            ON order_events(session_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS order_events_client_order_id_idx
            ON order_events(client_order_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS order_events_signal_event_id_idx
            ON order_events(signal_event_id)
            """,
            """
            CREATE UNIQUE INDEX IF NOT EXISTS risk_compositions_run_id_idx
            ON risk_compositions(run_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS risk_decisions_run_id_idx
            ON risk_decisions(run_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS risk_decisions_cycle_id_idx
            ON risk_decisions(cycle_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS risk_decisions_client_order_id_idx
            ON risk_decisions(client_order_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS risk_decisions_decision_ts_idx
            ON risk_decisions(decision_ts)
            """,
            """
            CREATE INDEX IF NOT EXISTS risk_decisions_manager_outcome_idx
            ON risk_decisions(manager_id, outcome)
            """,
            """
            CREATE INDEX IF NOT EXISTS fill_events_run_id_idx
            ON fill_events(run_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS fill_events_event_id_idx
            ON fill_events(fill_event_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS fill_events_session_id_idx
            ON fill_events(session_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS position_snapshots_run_id_idx
            ON position_snapshots(run_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS position_snapshots_session_id_idx
            ON position_snapshots(session_id)
            """,
            """
            CREATE TABLE IF NOT EXISTS metrics_snapshots (
                ts TIMESTAMPTZ,
                run_id TEXT,
                session_id TEXT,
                cycle_id TEXT,
                payload TEXT
            )
            """,
            """
            ALTER TABLE metrics_snapshots
            ADD COLUMN IF NOT EXISTS session_id TEXT
            """,
            """
            CREATE INDEX IF NOT EXISTS metrics_snapshots_run_id_idx
            ON metrics_snapshots(run_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS metrics_snapshots_session_id_idx
            ON metrics_snapshots(session_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS experiment_runs_experiment_id_idx
            ON experiment_runs(experiment_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS experiment_runs_run_id_idx
            ON experiment_runs(run_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS experiment_runs_status_idx
            ON experiment_runs(status)
            """,
            """
            CREATE INDEX IF NOT EXISTS experiment_runs_created_at_idx
            ON experiment_runs(created_at)
            """,
)
