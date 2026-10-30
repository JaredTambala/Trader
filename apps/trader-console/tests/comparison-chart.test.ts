import { describe, expect, it } from "vitest";
import { buildComparisonChart } from "../src/features/comparisons/chart";

const detail = (runId: string) => ({
  run: { run_id: runId },
  scope: { scope_fingerprint: "scope-1" },
  chart: { points: [
    { run_id: runId, scope_fingerprint: "scope-1", ts: "2026-09-01T00:00:00Z", strategy_normalized: 1, benchmark_normalized: 1, strategy_drawdown: 0, benchmark_drawdown: 0 },
    { run_id: runId, scope_fingerprint: "scope-1", ts: "2026-09-01T00:01:00Z", strategy_normalized: 1.01, benchmark_normalized: 1.005, strategy_drawdown: -0.01, benchmark_drawdown: -0.005 },
  ].map((row, point_index) => ({ ...row, point_index, segments: { strategy_normalized: 0, benchmark_normalized: 0, strategy_drawdown: 0, benchmark_drawdown: 0 } })) },
} as never);

describe("comparison chart adapter", () => {
  it("uses a shared UTC time axis and keeps growth and drawdown panes separate", () => {
    const option = buildComparisonChart([detail("run-a"), detail("run-b")], ["strategy_normalized", "benchmark_normalized", "strategy_drawdown"]);
    const series = option.series as Record<string, unknown>[];
    expect(option.xAxis).toHaveLength(2);
    expect(option.yAxis).toHaveLength(2);
    expect(option.series).toHaveLength(6);
    expect(option.dataZoom).toHaveLength(2);
    expect(series[0]).toMatchObject({ name: "Selected strategy · Strategy growth", xAxisIndex: 0, yAxisIndex: 0 });
    expect(series[2]).toMatchObject({ name: "Selected strategy · Strategy drawdown", xAxisIndex: 1, yAxisIndex: 1 });
  });

  it("preserves missing observations as null gaps", () => {
    const missing = { run: { run_id: "run-a" }, chart: { points: [{ run_id: "run-a", ts: "2026-09-01T00:00:00Z", strategy_normalized: 1, segments: { strategy_normalized: 0, benchmark_normalized: 0 } }] } } as never;
    const option = buildComparisonChart([missing], ["strategy_normalized", "benchmark_normalized"]);
    const series = option.series as { data: unknown[] }[];
    expect(series[1]?.data).toEqual([[Date.parse("2026-09-01T00:00:00Z"), null]]);
  });
});

it("keeps independently reduced run timestamps and duplicate observations without invented nulls", () => {
  const first = { run: { run_id: "run-a" }, chart: { points: [
    { run_id: "run-a", point_index: 0, ts: "2026-01-01T00:00:00Z", strategy_normalized: 0, segments: { strategy_normalized: 0 } },
    { run_id: "run-a", point_index: 50, ts: "2026-01-01T00:00:00Z", strategy_normalized: 1, segments: { strategy_normalized: 0 } },
    { run_id: "run-a", point_index: 100, ts: "2026-01-01T00:01:00Z", strategy_normalized: 2, segments: { strategy_normalized: 1 } },
  ] } } as never;
  const second = { run: { run_id: "run-b" }, chart: { points: [{ run_id: "run-b", point_index: 40, ts: "2026-01-01T00:00:30Z", strategy_normalized: 3, segments: { strategy_normalized: 0 } }] } } as never;
  const option = buildComparisonChart([first, second], ["strategy_normalized"]);
  const series = option.series as { data: [number, number | null][] }[];
  expect(series[0]?.data.map(([, value]) => value)).toEqual([0, 1, null, 2]);
  expect(series[1]?.data).toEqual([[Date.parse("2026-01-01T00:00:30Z"), 3]]);
});
