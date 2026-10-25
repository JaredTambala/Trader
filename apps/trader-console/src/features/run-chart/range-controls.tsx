"use client";
import { useState } from "react";
import styles from "./range-controls.module.css";
import type { ChartRange } from "../backtest-review/client";

/** Explicit UTC inputs request a newly reduced window, rather than clipping an old sample. */
export function RangeControls({ onChange, busy = false, domain }: { onChange: (range: ChartRange) => void; busy?: boolean; domain?: [number, number] }) {
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [zoomStart, setZoomStart] = useState(0);
  const [zoomEnd, setZoomEnd] = useState(100);
  const [error, setError] = useState("");
  return <form className={styles.form} onSubmit={(event) => {
    event.preventDefault();
    if (start && end && start > end) { setError("UTC range start must be before its end."); return; }
    setError("");
    onChange({ start: start ? new Date(`${start}Z`).toISOString() : undefined, end: end ? new Date(`${end}Z`).toISOString() : undefined });
  }}>
    <label>Chart start (UTC)<input aria-label="Chart start (UTC)" type="datetime-local" step="1" value={start} onChange={(event) => setStart(event.target.value)} /></label>{" "}
    <label>Chart end (UTC)<input aria-label="Chart end (UTC)" type="datetime-local" step="1" value={end} onChange={(event) => setEnd(event.target.value)} /></label>{" "}
    <button type="submit" disabled={busy}>Apply UTC range</button>{" "}
    <button type="button" disabled={busy} onClick={() => { setStart(""); setEnd(""); setError(""); setZoomStart(0); setZoomEnd(100); onChange({}); }}>Full run</button>
    {domain && Number.isFinite(domain[0]) && Number.isFinite(domain[1]) && <div className={styles.zoom}>
      <label>Window start %<input aria-label="Window start percent" type="range" min="0" max="99" value={zoomStart} onChange={(event) => setZoomStart(Math.min(Number(event.target.value), zoomEnd - 1))} /></label>
      <label>Window end %<input aria-label="Window end percent" type="range" min="1" max="100" value={zoomEnd} onChange={(event) => setZoomEnd(Math.max(Number(event.target.value), zoomStart + 1))} /></label>
      <button type="button" disabled={busy} onClick={() => {
        const from = new Date(domain[0] + (domain[1] - domain[0]) * zoomStart / 100).toISOString();
        const to = new Date(domain[0] + (domain[1] - domain[0]) * zoomEnd / 100).toISOString();
        setStart(from.slice(0, 19)); setEnd(to.slice(0, 19)); setError(""); onChange({ start: from, end: to });
      }}>Load zoom window</button>
    </div>}
    {error && <p role="alert">{error}</p>}
  </form>;
}
