import type { components } from "../../src/generated/api";

/** Deliberately synthetic presentation fixture, with no producer or reduction claim. */
export function chartFixture(runId: string, rows: Record<string, unknown>[]): components["schemas"]["RunChartResponse"] {
  const points = rows.map((row, point_index) => ({
    run_id: runId, point_index, ts: typeof row.ts === "string" ? row.ts : null,
    strategy_equity: typeof row.strategy_equity === "number" ? row.strategy_equity : null,
    benchmark_equity: typeof row.benchmark_equity === "number" ? row.benchmark_equity : null,
    strategy_normalized: typeof row.strategy_normalized === "number" ? row.strategy_normalized : null,
    benchmark_normalized: typeof row.benchmark_normalized === "number" ? row.benchmark_normalized : null,
    strategy_drawdown: typeof row.strategy_drawdown === "number" ? row.strategy_drawdown : null,
    benchmark_drawdown: typeof row.benchmark_drawdown === "number" ? row.benchmark_drawdown : null,
    segments: { strategy_equity: 0, benchmark_equity: 0, strategy_normalized: 0, benchmark_normalized: 0, strategy_drawdown: 0, benchmark_drawdown: 0 },
  }));
  return { run_id: runId, points, coverage: { source_total: rows.length, source_count: rows.length, returned_count: rows.length, max_points: 1000, reduction: "bucket_first_last_extrema", full_start: points[0] ?? null, full_end: points.at(-1) ?? null, range_start: points[0] ?? null, range_end: points.at(-1) ?? null, series_extrema: {} } };
}
