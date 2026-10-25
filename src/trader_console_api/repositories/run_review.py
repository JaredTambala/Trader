"""Bounded whole-domain chart selection over published producer observations.

The database materializes narrow source values, retains original observations at
bucket boundaries and extrema, and sends at most the requested display budget.
It never recalculates accounting, normalization or drawdown evidence.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

SERIES = (
    "strategy_equity", "benchmark_equity", "strategy_normalized",
    "benchmark_normalized", "strategy_drawdown", "benchmark_drawdown",
)


def _chart_sql() -> str:
    # Producer SRF estimates can be tiny even for large curves. A materialized
    # full join forces a hash/merge-capable join; the next CTE retains exactly
    # the equity domain without allowing reduction to a quadratic nested loop.
    segments = ",\n".join(
        f"count(*) FILTER (WHERE {key} IS NULL OR ts IS NULL) OVER ordered AS {key}_segment"
        for key in SERIES
    )
    series_values = ", ".join(f"('{key}', ranged.{key})" for key in SERIES)
    segment_json = ", ".join(f"'{key}', {key}_segment" for key in SERIES)
    point_values = ", ".join(f"'{key}', {key}" for key in SERIES)
    extrema_json = ", ".join(
        f"'{key}', jsonb_build_object('min', min({key}), 'max', max({key}))"
        for key in SERIES
    )
    return f"""
WITH equity_source AS MATERIALIZED (
    SELECT run_id, point_index, ts, strategy_equity, benchmark_equity
    FROM console_read.backtest_equity_curve WHERE run_id = %s
), comparison_source AS MATERIALIZED (
    SELECT run_id, point_index, strategy_normalized, benchmark_normalized,
           strategy_drawdown, benchmark_drawdown
    FROM console_read.backtest_comparison_curves WHERE run_id = %s
), joined AS MATERIALIZED (
    SELECT equity.run_id, equity.point_index, equity.ts,
           equity.strategy_equity, equity.benchmark_equity,
           comparison.strategy_normalized, comparison.benchmark_normalized,
           comparison.strategy_drawdown, comparison.benchmark_drawdown
    FROM equity_source AS equity
    FULL JOIN comparison_source AS comparison
      ON comparison.run_id = equity.run_id AND comparison.point_index = equity.point_index
), source AS MATERIALIZED (
    SELECT * FROM joined WHERE run_id IS NOT NULL
), segmented AS (
    SELECT source.*, {segments}
    FROM source
    WINDOW ordered AS (ORDER BY point_index ROWS UNBOUNDED PRECEDING)
), ranged AS MATERIALIZED (
    SELECT segmented.*, row_number() OVER (ORDER BY point_index) AS ordinal,
           count(*) OVER () AS range_count
    FROM segmented
    WHERE (%s::timestamptz IS NULL OR ts >= %s)
      AND (%s::timestamptz IS NULL OR ts <= %s)
), bucketed AS MATERIALIZED (
    SELECT ranged.*, ((ordinal - 1) * %s / greatest(range_count, 1)) AS bucket
    FROM ranged
), values_by_series AS MATERIALIZED (
    SELECT ranged.bucket, ranged.ordinal, value.key, value.value
    FROM bucketed AS ranged
    CROSS JOIN LATERAL (VALUES {series_values}) AS value(key, value)
    WHERE value.value IS NOT NULL
), minima AS (
    SELECT DISTINCT ON (bucket, key) ordinal
    FROM values_by_series ORDER BY bucket, key, value ASC, ordinal ASC
), maxima AS (
    SELECT DISTINCT ON (bucket, key) ordinal
    FROM values_by_series ORDER BY bucket, key, value DESC, ordinal ASC
), selected AS (
    SELECT min(ordinal) AS ordinal FROM bucketed GROUP BY bucket
    UNION SELECT max(ordinal) FROM bucketed GROUP BY bucket
    UNION SELECT ordinal FROM minima
    UNION SELECT ordinal FROM maxima
    UNION SELECT ordinal FROM bucketed WHERE range_count <= %s
), displayed AS (
    SELECT bucketed.* FROM bucketed JOIN selected USING (ordinal)
), points AS (
    SELECT COALESCE(jsonb_agg(jsonb_build_object(
        'run_id', run_id, 'point_index', point_index, 'ts', ts,
        {point_values}, 'segments', jsonb_build_object({segment_json})
    ) ORDER BY point_index), '[]'::jsonb) AS items
    FROM displayed
), domain AS (
    SELECT count(*) AS source_total,
           (SELECT jsonb_build_object('point_index', point_index, 'ts', ts)
            FROM source ORDER BY point_index LIMIT 1) AS full_start,
           (SELECT jsonb_build_object('point_index', point_index, 'ts', ts)
            FROM source ORDER BY point_index DESC LIMIT 1) AS full_end
    FROM source
), coverage AS (
    SELECT count(*) AS source_count,
           (SELECT jsonb_build_object('point_index', point_index, 'ts', ts)
            FROM ranged ORDER BY point_index LIMIT 1) AS range_start,
           (SELECT jsonb_build_object('point_index', point_index, 'ts', ts)
            FROM ranged ORDER BY point_index DESC LIMIT 1) AS range_end,
           jsonb_build_object({extrema_json}) AS series_extrema
    FROM ranged
)
SELECT points.items, domain.source_total, coverage.source_count,
       domain.full_start, domain.full_end, coverage.range_start, coverage.range_end,
       coverage.series_extrema
FROM points CROSS JOIN domain CROSS JOIN coverage
"""


CHART_SQL = _chart_sql()


async def read_run_chart(
    connection: Any,
    *,
    run_id: str,
    start: datetime | None,
    end: datetime | None,
    max_points: int,
) -> dict[str, Any]:
    """Select synchronized original points with an enforced response-size bound.

    Args:
        connection: The caller's read-only snapshot, shared with run admission.
        run_id: Canonical producer run identity.
        start: Inclusive UTC lower bound, or the entire domain when absent.
        end: Inclusive UTC upper bound, or the entire domain when absent.
        max_points: Display budget from 100 to 5000; each bucket uses at most 14.

    Returns:
        Plain boundary data for the public chart response. Empty selected ranges
        preserve the whole-run domain and return null per-series extrema.
    """
    # Compiling hundreds of expressions costs more than this bounded selector's
    # scans. The caller's explicit transaction restores the pool setting on exit.
    await connection.execute("SET LOCAL jit = off")
    cursor = await connection.execute(
        CHART_SQL, [run_id, run_id, start, start, end, end, max_points // 14, max_points],
    )
    row = (await cursor.fetchall())[0]
    points, total, count, full_start, full_end, range_start, range_end, extrema = row
    return {
        "run_id": run_id,
        "points": points,
        "coverage": {
            "source_total": total, "source_count": count, "returned_count": len(points),
            "max_points": max_points, "reduction": "bucket_first_last_extrema",
            "full_start": full_start, "full_end": full_end,
            "range_start": range_start, "range_end": range_end,
            "series_extrema": extrema,
        },
    }
