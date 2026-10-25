"use client";
import { useEffect, useState } from "react";
import { loadRunChart, loadRunTrades, type ChartRange, type RunChartResponse } from "./client";
import { linePath, seriesData } from "../run-chart/model";
import { RangeControls } from "../run-chart/range-controls";
import styles from "./backtest-review-workspace.module.css";

export function RunLineChart({ chart, drawdown = false, overview = false }: { chart: RunChartResponse; drawdown?: boolean; overview?: boolean }) {
  const strategy = seriesData(chart.points, drawdown ? "strategy_drawdown" : "strategy_equity");
  const benchmark = seriesData(chart.points, drawdown ? "benchmark_drawdown" : "benchmark_equity");
  const values = [...strategy, ...benchmark].map(([, value]) => value).filter((value): value is number => value !== null);
  if (!values.length) return <p className={styles.empty}>No observations are available for this chart window.</p>;
  const times = chart.points.map((point) => Date.parse(point.ts ?? "")).filter(Number.isFinite);
  if (!times.length) return <p className={styles.empty}>Chart timestamps are unavailable for this window.</p>;
  const start = Math.min(...times), end = Math.max(...times);
  const minimum = Math.min(...values), maximum = Math.max(...values);
  return <>
    <svg className={styles.chart} style={overview ? { height: 100 } : undefined} viewBox="0 0 100 100" preserveAspectRatio="none" role="img" aria-label={overview ? "Full run equity overview" : drawdown ? "Strategy and benchmark drawdown chart" : "Strategy and benchmark equity chart"}>
      <path d={linePath(strategy, start, end, minimum, maximum)} fill="none" stroke={drawdown ? "#ffb1ab" : "#9bbaff"} strokeWidth="2" vectorEffect="non-scaling-stroke" />
      <path d={linePath(benchmark, start, end, minimum, maximum)} fill="none" stroke="#f2c980" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
      {[strategy, benchmark].map((data, index) => data.length === 1 && data[0] && data[0][1] !== null ? <circle key={index} cx="0" cy={92 - (data[0][1] - minimum) / (maximum - minimum || 1) * 84} r="1" fill={index ? "#f2c980" : "#9bbaff"} /> : null)}
    </svg>
    <div className={styles.legend}><span>Strategy</span><span className={styles.benchmark}>Benchmark</span><span>{chart.points[0]?.ts} → {chart.points.at(-1)?.ts} (UTC)</span></div>
  </>;
}

export function ChartCoverage({ chart }: { chart: RunChartResponse }) {
  const coverage = chart.coverage;
  const first = chart.points[0];
  const last = chart.points.at(-1);
  return <><p>{coverage.returned_count.toLocaleString()} displayed of {coverage.source_count.toLocaleString()} source points in window · {coverage.source_total.toLocaleString()} full-run points · budget {coverage.max_points.toLocaleString()} · first/last and series extrema retained. Normalization and drawdown use the full run.</p>
    <p>Strategy equity first → last: {first?.strategy_equity ?? "Unavailable"} → {last?.strategy_equity ?? "Unavailable"}{(first?.benchmark_equity !== null && first?.benchmark_equity !== undefined || last?.benchmark_equity !== null && last?.benchmark_equity !== undefined) && <> · Benchmark equity first → last: {first?.benchmark_equity ?? "Unavailable"} → {last?.benchmark_equity ?? "Unavailable"}</>}</p>
    <p>Source-order buckets retain first/last and each series extrema; original values, no averaging.</p>
    <p>Full run: {coverage.full_start?.ts ?? "Unavailable"} → {coverage.full_end?.ts ?? "Unavailable"} · selected source: {coverage.range_start?.ts ?? "Unavailable"} → {coverage.range_end?.ts ?? "Unavailable"}</p>
    <details><summary>Exact source extrema for this window</summary><dl>{Object.entries(coverage.series_extrema).map(([key, extrema]) => <div key={key}><dt>{key.replaceAll("_", " ")}</dt><dd>{extrema.min ?? "Unavailable"} → {extrema.max ?? "Unavailable"}</dd></div>)}</dl></details></>;
}

export function RunCharts({ runId }: { runId: string }) {
  const [range, setRange] = useState<ChartRange>({});
  const [chart, setChart] = useState<RunChartResponse | null>(null);
  const [overview, setOverview] = useState<RunChartResponse | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    void loadRunChart(AbortSignal.any([controller.signal, AbortSignal.timeout(10_000)]), runId, range).then((response) => {
      if (controller.signal.aborted) return;
      setChart(response);
      if (!range.start && !range.end) setOverview(response);
      setBusy(false);
    }).catch((reason: unknown) => { if (!controller.signal.aborted) { setError(reason instanceof Error ? reason.message : "Chart unavailable."); setBusy(false); } });
    return () => controller.abort();
  }, [runId, range, retry]);
  return <section className={styles.panel} aria-labelledby="curves-heading">
    <h2 id="curves-heading">Strategy and benchmark</h2>
    <p>Explore the full run, then request a closer UTC window. Summary metrics above describe the full run.</p>
    {overview && <RunLineChart chart={overview} overview />}
    <RangeControls domain={overview ? [Date.parse(overview.coverage.full_start?.ts ?? ""), Date.parse(overview.coverage.full_end?.ts ?? "")] : undefined} busy={busy} onChange={(next) => { setBusy(true); setError(""); setChart(null); setRange(next); }} />
    {busy && <p role="status">Loading chart window…</p>}
    {error && <p role="alert">{error} <button className={styles.secondaryButton} type="button" onClick={() => { setBusy(true); setError(""); setRetry((value) => value + 1); }}>Retry chart</button></p>}
    {chart && <><ChartCoverage chart={chart} /><RunLineChart chart={chart} /><p>Drawdown</p><RunLineChart chart={chart} drawdown /></>}
  </section>;
}

export function RunTrades({ runId }: { runId: string }) {
  const [offset, setOffset] = useState(0);
  const [response, setResponse] = useState<Awaited<ReturnType<typeof loadRunTrades>> | null>(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    void loadRunTrades(AbortSignal.any([controller.signal, AbortSignal.timeout(10_000)]), runId, offset).then((next) => { if (!controller.signal.aborted) setResponse(next); }).catch((reason: unknown) => { if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Trades unavailable."); });
    return () => controller.abort();
  }, [runId, offset, retry]);
  const move = (next: number) => { setError(""); setResponse(null); setOffset(next); };
  const page = response?.page;
  return <div>
    {error && <p role="alert">{error} <button className={styles.secondaryButton} type="button" onClick={() => { setError(""); setRetry((value) => value + 1); }}>Retry trades</button></p>}
    {!response && !error && <p role="status">Loading trades…</p>}
    {response && page && <>
      <p aria-live="polite">Trades {page.total ? page.offset + 1 : 0}–{page.offset + response.items.length} of {page.total.toLocaleString()}</p>
      <div className={styles.tabs}>
        <button className={styles.secondaryButton} type="button" disabled={!page.offset} onClick={() => move(0)}>First trades</button>
        <button className={styles.secondaryButton} type="button" disabled={!page.offset} onClick={() => move(Math.max(0, page.offset - page.limit))}>Previous trades</button>
        <button className={styles.secondaryButton} type="button" disabled={!page.has_more} onClick={() => move(page.offset + page.limit)}>Next trades</button>
        <button className={styles.secondaryButton} type="button" disabled={!page.has_more} onClick={() => move(Math.max(0, Math.floor((page.total - 1) / page.limit) * page.limit))}>Last trades</button>
      </div>
      {!response.items.length ? <p>No executed trades are published.</p> : <div className={styles.tableWrap}><table><caption>Executed trades</caption><thead><tr>{["Fill index", "Client order", "Fill time", "Symbol", "Side", "Quantity", "Price", "Fee", "Realized P&L"].map((label) => <th key={label}>{label}</th>)}</tr></thead><tbody>{response.items.map((row, index) => <tr key={page.offset + index}>{["trade_index", "client_order_id", "fill_ts", "symbol", "side", "fill_qty", "fill_price", "fee_amount", "realized_pnl"].map((key) => <td key={key}>{row[key] === null || row[key] === undefined ? "—" : String(row[key])}</td>)}</tr>)}</tbody></table></div>}
    </>}
  </div>;
}
