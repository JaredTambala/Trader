"use client";

import Link from "next/link";

import { useEffect, useState } from "react";
import { ExperimentCreateForm } from "./experiment-create-form";
import { loadExperiment, loadExperiments, type NamedExperiment } from "./client";
import styles from "../backtest-authoring/backtest-authoring-workspace.module.css";

export function ExperimentPicker({ value, onChange, disabled = false }: { value: string; onChange: (value: string) => void; disabled?: boolean }) {
  const [items, setItems] = useState<NamedExperiment[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [offset, setOffset] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(15_000)]);
    let active = true;
    void loadExperiments(signal, offset).then(async (response) => {
      const selected = value && !response.items.some((item) => item.experiment_id === value) ? await loadExperiment(signal, value) : null;
      if (!active) return;
      setItems((previous) => [...(offset ? previous : []), ...response.items, ...(selected ? [selected] : [])].filter((item, index, all) => all.findIndex((other) => other.experiment_id === item.experiment_id) === index));
      setHasMore(response.page.has_more); setError("");
    }).catch((reason: unknown) => { if (active) { setItems([]); setError(reason instanceof Error ? reason.message : "Experiments are unavailable."); } })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; controller.abort(); };
  }, [value, offset, attempt]);
  return <section className={styles.panel} aria-labelledby="experiment-heading"><h2 id="experiment-heading">Experiment</h2>
    <p className={styles.muted}>Keep this run with a named question or aim. Each run retains its own exact Data scope and settings.</p>
    <div className={styles.formGrid}><label>Selected experiment<select aria-label="Selected experiment" value={value} disabled={disabled || loading} onChange={(event) => onChange(event.target.value)}><option value="">Choose an experiment</option>{items.map((item) => <option value={item.experiment_id} key={item.experiment_id}>{item.name}</option>)}</select></label></div>
    {error && <p className={styles.issueError} role="alert">{error} <Link href="/">Connection and sign-in</Link></p>}
    {hasMore && <button className={styles.secondaryButton} type="button" disabled={disabled || loading} onClick={() => { setLoading(true); setOffset((current) => current + 20); }}>Load more experiments</button>}
    {error && <button className={styles.secondaryButton} type="button" disabled={loading} onClick={() => { setLoading(true); setAttempt((current) => current + 1); }}>Retry experiments</button>}
    {value && <p><a href={`/experiments/${encodeURIComponent(value)}`}>Open experiment workspace</a></p>}
    {!disabled && <details><summary>Create a new experiment</summary><ExperimentCreateForm onCreated={(created) => { setItems((current) => [created, ...current]); onChange(created.experiment_id); }} /></details>}
  </section>;
}
