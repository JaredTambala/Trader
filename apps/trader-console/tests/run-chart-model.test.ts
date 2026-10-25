/** Subject: bounded chart presentation. Unit tests with plain contract fixtures;
 * guarantees: source order, time spacing and discontinuities; excludes SQL reduction and real API evidence.
 */
import { describe, expect, it } from "vitest";
import { linePath, seriesData } from "../src/features/run-chart/model";
import type { RunChartPoint } from "../src/features/backtest-review/client";
const point = (index: number, ts: string | null, value: number | null, segment = 0) => ({ run_id: "run-1", point_index: index, ts, strategy_equity: value, benchmark_equity: null, strategy_normalized: null, benchmark_normalized: null, strategy_drawdown: null, benchmark_drawdown: null, segments: { strategy_equity: segment } }) as RunChartPoint;

describe("source chart rows", () => {
  it("retains zero and duplicate timestamps without inventing gaps across reduced indices", () => {
    const data = seriesData([point(0, "2026-01-01T00:00:00Z", 0), point(50, "2026-01-01T00:00:00Z", 2), point(500, "2026-01-01T00:01:00Z", 4)], "strategy_equity");
    expect(data.map(([, value]) => value)).toEqual([0, 2, 4]);
    expect(linePath(data, data[0]![0], data[2]![0], 0, 4)).toBe("M0.000 92.000 L0.000 50.000 L100.000 8.000");
  });
  it("breaks on explicit null and source segment changes even when missing rows were reduced out", () => {
    const data = seriesData([point(0, "2026-01-01T00:00:00Z", 1), point(1, "2026-01-01T00:00:01Z", null), point(2, "2026-01-01T00:00:02Z", 2, 1), point(100, "2026-01-01T00:00:04Z", 3, 2)], "strategy_equity");
    expect(data.map(([, value]) => value)).toEqual([1, null, null, 2, null, 3]);
    expect(linePath(data, data[0]![0], data.at(-1)![0], 1, 3)).toBe("M0.000 92.000 M50.000 50.000 M100.000 8.000");
  });
});

it("breaks across unavailable or invalid source timestamps without assigning them an invented time", () => {
  const data = seriesData([point(0, "2026-01-01T00:00:00Z", 1), point(1, null, 2), point(2, "2026-01-01T00:00:02Z", 3), point(3, "invalid", 4), point(4, "2026-01-01T00:00:04Z", 5)], "strategy_equity");
  expect(data.map(([, value]) => value)).toEqual([1, null, 3, null, 5]);
  expect(data.every(([timestamp]) => Number.isFinite(timestamp))).toBe(true);
  expect(linePath(data, data[0]![0], data.at(-1)![0], 1, 5)).toBe("M0.000 92.000 M50.000 50.000 M100.000 8.000");
});
