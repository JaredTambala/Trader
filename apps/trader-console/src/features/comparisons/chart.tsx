"use client";
import { useEffect, useRef, useState } from "react";
import type { EChartsOption } from "echarts";
import type { ComparisonEvidence } from "./client";
import { SERIES, type SeriesKey } from "./model";
import { seriesData } from "../run-chart/model";
import { chartPalette } from "../workbench/chart-palette";
import { RangeControls } from "../run-chart/range-controls";
import { ChartCoverage } from "../backtest-review/run-evidence-panels";
import { loadRunChart, type ChartRange } from "../backtest-review/client";
import styles from "./workspace.module.css";

export function buildComparisonChart(details: ComparisonEvidence[], keys: SeriesKey[], start = 0, end = 100): EChartsOption {
  const timestamps = [...new Set(details.flatMap((detail) => detail.chart.points.map((row) => Date.parse(row.ts ?? ""))))].filter(Number.isFinite).sort((a, b) => a - b);
  const min = timestamps[0];
  const max = timestamps.at(-1);
  const panes = ["growth", "drawdown"].filter((pane) => keys.some((key) => key.endsWith("drawdown") === (pane === "drawdown")));
  return {
    animation: false, useUTC: true, backgroundColor: "transparent", textStyle: { color: chartPalette.text, fontSize: 13 },
    legend: { type: "scroll", top: 0, textStyle: { color: chartPalette.text, fontSize: 13 } },
    tooltip: { trigger: "axis", renderMode: "richText", axisPointer: { type: "cross" } },
    axisPointer: { link: [{ xAxisIndex: "all" }] },
    grid: panes.map((_, index) => ({ left: 70, right: 25, top: panes.length === 1 ? 60 : index ? "58%" : 60, height: panes.length === 1 ? "66%" : "30%" })),
    xAxis: panes.map((_, gridIndex) => ({ type: "time", gridIndex, min, max, axisLabel: { hideOverlap: true } })),
    yAxis: panes.map((pane, gridIndex) => ({ type: "value", gridIndex, name: pane === "growth" ? "Growth (×)" : "Drawdown (%)", scale: true, splitLine: { lineStyle: { color: chartPalette.grid } }, axisLabel: pane === "drawdown" ? { formatter: (value: number) => `${(value * 100).toFixed(1)}%` } : {} })),
    dataZoom: [{ type: "inside", xAxisIndex: panes.map((_, i) => i), filterMode: "filter", start, end }, { type: "slider", xAxisIndex: panes.map((_, i) => i), filterMode: "filter", start, end, height: 22, bottom: 5 }],
    series: details.flatMap((detail, runIndex) => {
      return keys.map((key) => ({
        name: `${detail.run.strategy_name ?? "Selected strategy"} · ${SERIES[key]}`, type: "line" as const,
        xAxisIndex: panes.indexOf(key.endsWith("drawdown") ? "drawdown" : "growth"), yAxisIndex: panes.indexOf(key.endsWith("drawdown") ? "drawdown" : "growth"),
        data: seriesData(detail.chart.points.filter((point) => point.run_id === detail.run.run_id), key),
        connectNulls: false, showSymbol: true, symbolSize: 4,
        itemStyle: { color: chartPalette.series[runIndex % chartPalette.series.length] },
        lineStyle: { width: 2, type: key.startsWith("benchmark") ? "dashed" as const : "solid" as const },
      }));
    }),
  };
}

export function ComparisonChart({ details, keys }: { details: ComparisonEvidence[]; keys: SeriesKey[] }) {
  const container = useRef<HTMLDivElement>(null);
  const [error, setError] = useState("");
  const [range, setRange] = useState([0, 100]);
  const [windowDetails, setWindowDetails] = useState<ComparisonEvidence[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [requestRange, setRequestRange] = useState<ChartRange | null>(null);
  const displayedDetails = windowDetails ?? details;
  useEffect(() => {
    if (requestRange === null) return;
    const controller = new AbortController();
    void (async () => {
      const results: ComparisonEvidence[] = [];
      for (let offset = 0; offset < details.length; offset += 2) {
        results.push(...await Promise.all(details.slice(offset, offset + 2).map(async (detail) => ({ ...detail, chart: await loadRunChart(AbortSignal.any([controller.signal, AbortSignal.timeout(10_000)]), detail.run.run_id, requestRange) }))));
      }
      if (!controller.signal.aborted) { setWindowDetails(results); setBusy(false); }
    })().catch((reason: unknown) => { if (!controller.signal.aborted) { setError(reason instanceof Error ? reason.message : "Chart window unavailable."); setBusy(false); } });
    return () => controller.abort();
  }, [details, requestRange]);
  useEffect(() => {
    let disposed = false;
    let chart: import("echarts").ECharts | undefined;
    let observer: ResizeObserver | undefined;
    void import("echarts").then((echarts) => {
      if (disposed || !container.current) return;
      chart = echarts.init(container.current, undefined, { renderer: "svg" });
      chart.setOption(buildComparisonChart(displayedDetails, keys, range[0], range[1]));
      observer = new ResizeObserver(() => chart?.resize());
      observer.observe(container.current);
    }).catch(() => { if (!disposed) setError("Chart could not be loaded. Reload this page to try again."); });
    return () => { disposed = true; observer?.disconnect(); chart?.dispose(); };
  }, [displayedDetails, keys, range]);
  const hasValues = displayedDetails.some((detail) => detail.chart.points.some((point) => keys.some((key) => point[key] !== null)));
  const [rangeStart, rangeEnd] = range;
  return <>
    <RangeControls domain={[Math.min(...details.map((detail) => Date.parse(detail.chart.coverage.full_start?.ts ?? ""))), Math.max(...details.map((detail) => Date.parse(detail.chart.coverage.full_end?.ts ?? "")))]} busy={busy} onChange={(next) => { setError(""); setBusy(true); setWindowDetails([]); setRange([0, 100]); setRequestRange(next); }} />
    {busy && <p role="status">Loading comparison chart window…</p>}
    {displayedDetails.map((detail) => <div key={detail.run.run_id}><strong>{detail.run.strategy_name ?? "Selected strategy"}</strong><ChartCoverage chart={detail.chart} /></div>)}
    {error && <p role="alert">{error}</p>}
    {!hasValues && <p>No observations are available for the selected series.</p>}
    <div ref={container} className={styles.chart} role="img" aria-label="Comparison performance curves on a shared UTC timeline" />
    <div className={styles.controls}>
      <label>Zoom start<input aria-label="Zoom start" type="range" min="0" max="99" value={rangeStart ?? 0} onChange={(event) => setRange([Math.min(Number(event.target.value), (rangeEnd ?? 100) - 1), rangeEnd ?? 100])} /></label>
      <label>Zoom end<input aria-label="Zoom end" type="range" min="1" max="100" value={rangeEnd ?? 100} onChange={(event) => setRange([rangeStart ?? 0, Math.max(Number(event.target.value), (rangeStart ?? 0) + 1)])} /></label>
      <button type="button" onClick={() => setRange([0, 100])}>Reset zoom</button>
    </div>
  </>;
}
