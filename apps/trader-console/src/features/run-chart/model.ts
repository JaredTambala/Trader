import type { RunChartPoint } from "../backtest-review/client";

export type ChartSeries = "strategy_equity" | "benchmark_equity" | "strategy_normalized" | "benchmark_normalized" | "strategy_drawdown" | "benchmark_drawdown";

/** Keep original row order and equal timestamps; source nulls, unavailable timestamps and segment changes break lines. */
export function seriesData(points: RunChartPoint[], key: ChartSeries): [number, number | null][] {
  const result: [number, number | null][] = [];
  let previousSegment: number | undefined;
  let missingTimestamp = false;
  for (const point of points) {
    const timestamp = Date.parse(point.ts ?? "");
    if (!Number.isFinite(timestamp)) { missingTimestamp = true; continue; }
    const segment = point.segments[key];
    if (missingTimestamp || (previousSegment !== undefined && previousSegment !== segment)) result.push([timestamp, null]);
    const value = point[key];
    result.push([timestamp, typeof value === "number" && Number.isFinite(value) ? value : null]);
    previousSegment = segment;
    missingTimestamp = false;
  }
  return result;
}

/** SVG coordinates use elapsed time, with nulls retaining the source's discontinuities. */
export function linePath(data: [number, number | null][], start: number, end: number, minimum: number, maximum: number) {
  let connected = false;
  return data.map(([timestamp, value]) => {
    if (value === null) { connected = false; return ""; }
    const command = connected ? "L" : "M";
    connected = true;
    return `${command}${((timestamp - start) / (end - start || 1) * 100).toFixed(3)} ${(92 - (value - minimum) / (maximum - minimum || 1) * 84).toFixed(3)}`;
  }).filter(Boolean).join(" ");
}
