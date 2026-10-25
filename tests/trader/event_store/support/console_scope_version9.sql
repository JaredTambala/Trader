-- Historical producer definitions from 0c79d03, Console contract version 9.
-- Retained only for the bounded migration integration fixture.

CREATE OR REPLACE VIEW console_read.backtest_scope
WITH (security_barrier=false, security_invoker=false) AS

WITH run_meta AS (
    SELECT
        br.experiment_run_id,
        br.experiment_id,
        br.run_id,
        br.status,
        br.created_at,
        br.finished_at,
        br.strategy_id,
        br.strategy_name,
        br.strategy_version,
        br.symbols,
        COALESCE(
            br.asset_class,
            r.config_snapshot #>> '{backtest,asset_class}',
            r.config_snapshot #>> '{payload,backtest,asset_class}',
            r.config_snapshot #>> '{market_data,asset_class}',
            r.config_snapshot #>> '{payload,market_data,asset_class}'
        ) AS asset_class,
        COALESCE(
            br.timeframe,
            r.config_snapshot #>> '{backtest,timeframe}',
            r.config_snapshot #>> '{payload,backtest,timeframe}'
        ) AS timeframe,
        COALESCE(br.start_ts, r.start_ts) AS start_ts,
        COALESCE(br.end_ts, r.end_ts) AS end_ts,
        br.error_message,
        r.config_snapshot
    FROM console_read.backtest_runs AS br
    LEFT JOIN public.runs AS r ON r.run_id = br.run_id
), config AS (
    SELECT
        meta.*,
        COALESCE(meta.config_snapshot #> '{backtest}', meta.config_snapshot #> '{payload,backtest}', '{}'::jsonb) AS backtest_config,
        COALESCE(meta.config_snapshot #> '{logging,persist}', meta.config_snapshot #> '{payload,logging,persist}', '{}'::jsonb) AS persist_config,
        COALESCE(meta.config_snapshot #> '{market_data}', meta.config_snapshot #> '{payload,market_data}', '{}'::jsonb) AS market_data_config
    FROM run_meta AS meta
)

SELECT
    run_meta.experiment_run_id, run_meta.experiment_id, run_meta.run_id,
    COALESCE(run_meta.finished_at, run_meta.created_at) AS observed_at,
    NULL::text AS scope_fingerprint, run_meta.asset_class, run_meta.symbols,
    run_meta.timeframe, run_meta.start_ts AS replay_start, run_meta.end_ts AS replay_end,
    NULL::text AS data_scope_id, NULL::text AS benchmark_id,
    NULL::text AS benchmark_method, NULL::text AS benchmark_allocation,
    NULLIF(config.backtest_config->>'initial_cash', '')::double precision AS initial_cash,
    CASE WHEN jsonb_typeof(config.backtest_config->'initial_positions') = 'array'
         THEN jsonb_array_length(config.backtest_config->'initial_positions') ELSE 0 END AS initial_position_count,
    config.backtest_config #>> '{assumptions,fill_model}' AS fill_model,
    NULLIF(config.backtest_config #>> '{assumptions,latency_ms}', '')::double precision AS latency_ms,
    NULLIF(config.backtest_config #>> '{assumptions,fees,fixed_per_order}', '')::double precision AS fee_fixed_per_order,
    NULLIF(config.backtest_config #>> '{assumptions,fees,bps}', '')::double precision AS fee_bps,
    NULLIF(config.backtest_config #>> '{assumptions,fees,minimum_fee}', '')::double precision AS fee_minimum,
    NULLIF(config.backtest_config #>> '{assumptions,slippage,bps}', '')::double precision AS slippage_bps,
    NULLIF(config.backtest_config #>> '{assumptions,data,allow_latest_prior_bar}', '')::boolean AS allow_latest_prior_bar,
    NULLIF(config.backtest_config #>> '{assumptions,data,allow_price_carry_forward}', '')::boolean AS allow_price_carry_forward,
    NULL::text AS variant_fingerprint, run_meta.strategy_id AS variant_strategy_id,
    run_meta.strategy_version AS variant_strategy_version, NULL::text AS variant_parameters_fingerprint
FROM run_meta
JOIN config ON config.run_id = run_meta.run_id;

CREATE OR REPLACE VIEW console_read.indicator_series
WITH (security_barrier=true, security_invoker=false) AS
SELECT
    event.run_id,
    event.session_id,
    event.cycle_id,
    event.symbol,
    event.indicator_name,
    COALESCE(NULLIF(document #>> '{metadata,series_id}', ''), event.indicator_name) AS series_id,
    COALESCE(NULLIF(document #>> '{metadata,series_label}', ''), event.indicator_name) AS series_label,
    COALESCE(NULLIF(document #>> '{metadata,display,pane}', ''), 'unknown') AS pane,
    COALESCE(NULLIF(document #>> '{metadata,display,scale_group}', ''), 'unknown') AS scale_group,
    COALESCE(NULLIF(document #>> '{metadata,display,unit}', ''), 'unknown') AS unit,
    COALESCE(NULLIF(document #>> '{metadata,display,series_kind}', ''), 'unknown') AS series_kind,
    event.value,
    event.bar_ts,
    document #>> '{metadata,signal_name}' AS signal_name,
    document #>> '{metadata,signal_event_id}' AS signal_event_id,
    runs.strategy_id,
    runs.strategy_version,
    scope.variant_fingerprint,
    scope.data_scope_id,
    scope.variant_parameters_fingerprint AS parameters_fingerprint
FROM (
    SELECT
        source.run_id,
        source.session_id,
        source.cycle_id,
        source.symbol,
        source.indicator_name,
        source.value,
        source.bar_ts,
        COALESCE(NULLIF(source.payload, ''), '{}')::jsonb AS document
    FROM public.indicator_events AS source
) AS event
LEFT JOIN console_read.backtest_runs AS runs ON runs.run_id = event.run_id
LEFT JOIN console_read.backtest_scope AS scope ON scope.run_id = event.run_id;

CREATE OR REPLACE VIEW console_read.backtest_comparison_curves
WITH (security_barrier=true, security_invoker=false) AS
WITH points AS (
    SELECT
        curves.experiment_run_id,
        curves.experiment_id,
        curves.run_id,
        scope.scope_fingerprint,
        scope.variant_fingerprint,
        scope.variant_strategy_id,
        scope.variant_strategy_version,
        curves.point_index,
        curves.ts,
        curves.strategy_equity,
        curves.benchmark_equity,
        curves.observed_at
    FROM console_read.backtest_equity_curve AS curves
    JOIN console_read.backtest_scope AS scope
      ON scope.run_id = curves.run_id
     AND scope.scope_fingerprint IS NOT NULL
), starts AS (
    SELECT
        points.*,
        FIRST_VALUE(strategy_equity) OVER (
            PARTITION BY run_id ORDER BY (strategy_equity IS NULL), point_index
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        ) AS strategy_start,
        FIRST_VALUE(benchmark_equity) OVER (
            PARTITION BY run_id ORDER BY (benchmark_equity IS NULL), point_index
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        ) AS benchmark_start,
        MAX(strategy_equity) OVER (
            PARTITION BY run_id ORDER BY point_index
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS strategy_peak,
        MAX(benchmark_equity) OVER (
            PARTITION BY run_id ORDER BY point_index
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS benchmark_peak
    FROM points
)
SELECT
    experiment_run_id,
    experiment_id,
    run_id,
    scope_fingerprint,
    variant_fingerprint,
    variant_strategy_id,
    variant_strategy_version,
    point_index,
    ts,
    strategy_equity / NULLIF(strategy_start, 0) AS strategy_normalized,
    benchmark_equity / NULLIF(benchmark_start, 0) AS benchmark_normalized,
    1 - strategy_equity / NULLIF(strategy_peak, 0) AS strategy_drawdown,
    1 - benchmark_equity / NULLIF(benchmark_peak, 0) AS benchmark_drawdown,
    observed_at
FROM starts;

CREATE OR REPLACE VIEW console_read.backtest_comparison_runs
WITH (security_barrier=true, security_invoker=false) AS
SELECT
    scope.experiment_run_id,
    scope.experiment_id,
    scope.run_id,
    runs.status,
    scope.scope_fingerprint,
    scope.data_scope_id,
    scope.benchmark_id,
    scope.variant_fingerprint,
    scope.variant_strategy_id,
    scope.variant_strategy_version,
    performance.strategy_total_return,
    performance.benchmark_total_return,
    performance.strategy_max_drawdown,
    performance.benchmark_max_drawdown,
    performance.strategy_sharpe,
    performance.strategy_trade_count,
    performance.warnings_count,
    scope.observed_at
FROM console_read.backtest_scope AS scope
JOIN console_read.backtest_runs AS runs ON runs.run_id = scope.run_id
LEFT JOIN console_read.backtest_performance AS performance ON performance.run_id = scope.run_id
WHERE scope.scope_fingerprint IS NOT NULL;
