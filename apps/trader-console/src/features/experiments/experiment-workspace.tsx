"use client";

import Link from "next/link";

import { useEffect, useState } from "react";
import type { components } from "../../generated/api";
import { ConsoleShell } from "../shell/console-shell";
import { ExperimentCreateForm } from "./experiment-create-form";
import { loadExperiment, loadExperimentExecutions, loadExperiments, type NamedExperiment } from "./client";
import styles from "../backtest-authoring/backtest-authoring-workspace.module.css";

type Executions = components["schemas"]["BacktestExecutionsResponse"];

export function ExperimentWorkspace({ experimentId }: { experimentId?: string }) {
  const [items, setItems] = useState<NamedExperiment[]>([]);
  const [experiment, setExperiment] = useState<NamedExperiment | null>(null);
  const [executions, setExecutions] = useState<Executions | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [revision, setRevision] = useState(0);
  const [offset, setOffset] = useState(0);
  const [hasMore, setHasMore] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(15_000)]);
    let active = true;
    const load = async () => {
      try {
        if (experimentId) {
          const [metadata, commands] = await Promise.all([loadExperiment(signal, experimentId), loadExperimentExecutions(signal, experimentId, offset)]);
          if (!active) return;
          setExperiment(metadata); setExecutions(commands); setHasMore(commands.page.has_more);
        } else {
          const response = await loadExperiments(signal, offset);
          if (!active) return;
          setItems(response.items); setHasMore(response.page.has_more);
        }
        setError("");
      } catch (reason) {
        if (active) { setItems([]); setExperiment(null); setExecutions(null); setError(reason instanceof Error ? reason.message : "Experiment workspace is unavailable."); }
      } finally { if (active) setLoading(false); }
    };
    void load();
    return () => { active = false; controller.abort(); };
  }, [experimentId, offset, revision]);

  const refresh = () => { setLoading(true); setRevision((current) => current + 1); };
  const savedScopeId = typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("saved_scope_id");
  const setupLink = (id: string) => `/backtests/new?${new URLSearchParams({ experiment_id: id, ...(savedScopeId ? { saved_scope_id: savedScopeId } : {}) })}`;
  return <ConsoleShell><main className={styles.main}>
    <div className={styles.heading}><div><p className={styles.eyebrow}>EXPERIMENT WORKSPACE</p><h1>{experimentId ? experiment?.name ?? "Experiment" : "Experiments"}</h1><p className={styles.subtitle}>{experimentId ? experiment?.question ?? "Keep related local backtests together and inspect each run's evidence." : "Name a question, configure a run, then return to its progress and results."}</p></div><button className={styles.secondaryButton} type="button" onClick={refresh} disabled={loading}>{loading ? "Loading…" : "Refresh"}</button></div>
    {error && <p className={styles.issueError} role="alert">{error} <Link href="/">Connection and sign-in</Link></p>}
    {loading && <p role="status">Loading experiments…</p>}
    {!experimentId && <>
      <section className={styles.panel} aria-labelledby="create-heading"><h2 id="create-heading">New experiment</h2><ExperimentCreateForm onCreated={(created) => { window.location.assign(setupLink(created.experiment_id)); }} /></section>
      <section className={styles.panel} aria-labelledby="experiments-heading"><h2 id="experiments-heading">Your experiments</h2>{!loading && !error && items.length === 0 && <p className={styles.muted}>No experiments yet. Create one above, or explore and save a scope in <a href="/data">Market data</a>.</p>}{items.map((item) => <article key={item.experiment_id}><h3><a href={`/experiments/${encodeURIComponent(item.experiment_id)}`}>{item.name}</a></h3><p className={styles.muted}>{item.question ?? "No question recorded."}</p><p className={styles.muted}>Updated {new Date(item.updated_at).toLocaleString()}</p><a className={styles.secondaryButton} href={setupLink(item.experiment_id)}>Configure a run</a></article>)}</section>
    </>}
    {experimentId && experiment && <>
      <section className={styles.panel} aria-labelledby="setup-heading"><h2 id="setup-heading">Run setup</h2><p className={styles.muted}>Choose a saved Data scope, strategy, risk and costs. Unsubmitted settings are retained in this browser for your signed-in identity and environment. Each submitted run keeps its exact definition.</p><div className={styles.actions}><a className={styles.button} href={setupLink(experimentId)}>Configure or resume a run</a><a className={styles.secondaryButton} href="/data">Explore saved data</a><a className={styles.secondaryButton} href={`/comparisons?experiment_id=${encodeURIComponent(experimentId)}`}>Compare runs</a><Link className={styles.secondaryButton} href="/experiments">All experiments</Link></div></section>
      <section className={styles.panel} aria-labelledby="runs-heading"><h2 id="runs-heading">Runs</h2>{!loading && executions?.items.length === 0 && <p className={styles.muted}>No runs submitted yet. Configure a run above to begin.</p>}{executions?.items.map((command) => <article key={command.execution_id}><h3>{command.status.replaceAll("_", " ")}</h3><p className={styles.muted}>Submitted {new Date(command.created_at).toLocaleString()} · definition revision {command.definition_revision} · {command.processed_cycles.toLocaleString()} cycles</p>{command.source_execution_id && <p><a href={`/backtests/new?execution_id=${encodeURIComponent(command.source_execution_id)}`}>Open source execution</a></p>}{command.terminal_error_message && <p className={styles.issueError}>{command.terminal_error_message}</p>}<div className={styles.actions}><a className={styles.secondaryButton} href={`/backtests/new?${new URLSearchParams({ experiment_id: experimentId, source_execution_id: command.execution_id, copy: "again" })}`}>Run again</a><a className={styles.secondaryButton} href={`/backtests/new?${new URLSearchParams({ experiment_id: experimentId, source_execution_id: command.execution_id, copy: "variation" })}`}>Create variation</a><a className={styles.secondaryButton} href={`/backtests/new?${new URLSearchParams({ experiment_id: experimentId, execution_id: command.execution_id })}`}>Execution details</a><a className={styles.secondaryButton} href={`/backtests?${new URLSearchParams({ experiment_id: experimentId, execution_id: command.execution_id, ...(command.run_id ? { run_id: command.run_id } : {}) })}`}>Review execution</a></div></article>)}</section>
    </>}
    {(offset > 0 || hasMore) && <nav className={styles.actions} aria-label="Pagination"><button className={styles.secondaryButton} type="button" disabled={offset === 0 || loading} onClick={() => { setLoading(true); setOffset((current) => Math.max(0, current - 20)); }}>Previous</button><button className={styles.secondaryButton} type="button" disabled={!hasMore || loading} onClick={() => { setLoading(true); setOffset((current) => current + 20); }}>Next</button></nav>}
  </main></ConsoleShell>;
}
