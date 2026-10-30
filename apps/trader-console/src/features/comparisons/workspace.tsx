"use client";
/* eslint-disable react-hooks/set-state-in-effect */
import { useCallback, useEffect, useMemo, useState } from "react";
import { ComparisonChart } from "./chart";
import { loadEvidence, loadExperiments, loadRuns, loadView, loadViews, previewView, saveView, type Definition, type Evaluation, type Run, type ComparisonEvidence, type SavedView } from "./client";
import { evidenceMatches, exclusionLabel, formatMetric, METRICS, newDefinition, SERIES, type MetricKey, type SeriesKey } from "./model";
import styles from "./workspace.module.css";
import { loadExperiment as loadNamedExperiment } from "../experiments/client";
import { ConfigurationDifferences } from "./configuration-differences";
import { ConsoleShell } from "../shell/console-shell";
import { IdentityInspector } from "../shell/identity-inspector";

type PageState = "loading" | "ready" | "error";
const allMetrics = Object.keys(METRICS) as MetricKey[];
const allSeries = Object.keys(SERIES) as SeriesKey[];
function experimentLabel(id: string) { return id === "standalone_backtests" ? "All backtests" : id; }
function sameDefinition(a: Definition, b: Definition) { return JSON.stringify(a) === JSON.stringify(b); }
function reviewHref(experimentId: string, runId: string) {
  return `/backtests?${new URLSearchParams({ experiment_id: experimentId, run_id: runId })}`;
}

export function ComparisonWorkspace() {
  const [experiments, setExperiments] = useState<{ experiment_id: string; run_count: number }[]>([]);
  const [experimentId, setExperimentId] = useState("");
  const [selectedName, setSelectedName] = useState<{ id: string; name: string } | null>(null);
  const [runs, setRuns] = useState<Run[]>([]);
  const [views, setViews] = useState<SavedView[]>([]);
  const [viewId, setViewId] = useState("");
  const [saved, setSaved] = useState<SavedView | null>(null);
  const [definition, setDefinition] = useState<Definition>(newDefinition);
  const [evaluation, setEvaluation] = useState<Evaluation>({ state: "empty", eligible_run_ids: [], runs: [] });
  const [details, setDetails] = useState<ComparisonEvidence[]>([]);
  const [configurationDetails, setConfigurationDetails] = useState<ComparisonEvidence[]>([]);
  const [state, setState] = useState<PageState>("loading");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [refresh, setRefresh] = useState(0);

  // Browser query parameters are adopted after hydration so the first client render matches the server.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    setExperimentId(params.get("experiment_id") ?? "");
    setViewId(params.get("view_id") ?? "");
  }, []);

  useEffect(() => {
    if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(experimentId)) return;
    const controller = new AbortController();
    void loadNamedExperiment(AbortSignal.any([controller.signal, AbortSignal.timeout(10_000)]), experimentId)
      .then((result) => { if (!controller.signal.aborted && result.experiment_id === experimentId) setSelectedName({ id: experimentId, name: result.name }); })
      .catch(() => { if (!controller.signal.aborted) setSelectedName(null); });
    return () => controller.abort();
  }, [experimentId, refresh]);
  const selectedExperimentLabel = selectedName?.id === experimentId ? selectedName.name : experimentLabel(experimentId);

  useEffect(() => { const controller = new AbortController(); setState("loading"); void loadExperiments(controller.signal).then((response) => { setExperiments(response.items); setExperimentId((current) => current || response.items[0]?.experiment_id || ""); setState("ready"); }).catch((reason: unknown) => { if (!controller.signal.aborted) { setState("error"); setError(reason instanceof Error ? reason.message : "Experiments could not be loaded."); } }); return () => controller.abort(); }, [refresh]);
  useEffect(() => { if (!experimentId) return; const controller = new AbortController(); setBusy("Loading runs and saved views…"); void Promise.all([loadRuns(controller.signal, experimentId), loadViews(controller.signal, experimentId)]).then(([runResponse, viewResponse]) => { setRuns(runResponse.items); setViews(viewResponse.items);  setBusy(""); }).catch((reason: unknown) => { if (!controller.signal.aborted) { setBusy(""); setState("error"); setError(reason instanceof Error ? reason.message : "Comparison inputs could not be loaded."); } }); return () => controller.abort(); }, [experimentId, refresh]);
  useEffect(() => { if (!experimentId || !viewId) { if (!viewId) { setSaved(null); setDefinition(newDefinition()); setEvaluation({ state: "empty", eligible_run_ids: [], runs: [] }); } return; } const controller = new AbortController(); setBusy("Loading saved view…"); void loadView(controller.signal, experimentId, viewId).then((response) => { setSaved(response.view); setDefinition(response.view.definition); setEvaluation(response.evaluation); setBusy(""); }).catch((reason: unknown) => { if (!controller.signal.aborted) { setBusy(""); setError(reason instanceof Error ? reason.message : "Saved view could not be loaded."); } }); return () => controller.abort(); }, [experimentId, viewId]);
  const updateDefinition = useCallback((update: Partial<Definition>) => { setDefinition((current) => ({ ...current, ...update })); setEvaluation({ state: "empty", eligible_run_ids: [], runs: [] }); setDetails([]); setConfigurationDetails([]); setMessage("Draft changed. Preview to refresh evidence."); }, []);
  const runById = useMemo(() => new Map(runs.map((run) => [run.run_id, run])), [runs]);
  const draft = !saved || !sameDefinition(definition, saved.definition);
  const runPreview = async () => { if (!experimentId) return; const controller = new AbortController(); setBusy("Evaluating draft…"); setError(""); try { const result = await previewView(controller.signal, experimentId, definition); setEvaluation(result); setDetails([]); setMessage("Draft evaluated against current evidence."); } catch (reason) { setError(reason instanceof Error ? reason.message : "Draft could not be evaluated."); } finally { setBusy(""); } };
  const save = async () => { if (!experimentId) return; const controller = new AbortController(); setBusy(saved ? "Saving revision…" : "Saving view…"); setError(""); try { const result = await saveView(controller.signal, experimentId, definition, saved); setSaved(result.view); setDefinition(result.view.definition); setEvaluation(result.evaluation); setViews((current) => current.some((view) => view.view_id === result.view.view_id) ? current.map((view) => view.view_id === result.view.view_id ? result.view : view) : [result.view, ...current]); setViewId(result.view.view_id); keepLink(experimentId, result.view.view_id); setMessage("Saved comparison view."); } catch (reason) { setError(reason instanceof Error && (reason as { status?: number }).status === 409 ? "This view changed elsewhere. Reload it before saving." : reason instanceof Error ? reason.message : "View could not be saved."); } finally { setBusy(""); } };
  useEffect(() => {
    const controller = new AbortController();
    if (evaluation.runs.length === 0) { setDetails([]); setConfigurationDetails([]); return () => controller.abort(); }
    setBusy("Loading comparison evidence…"); setError(""); setDetails([]);
    void loadEvidence(controller.signal, evaluation.runs.filter((item) => item.exclusion_reason !== "run_not_in_experiment").map((item) => item.run_id)).then((result) => {
      if (controller.signal.aborted) return;
      setConfigurationDetails(result.flatMap((item) => item.detail?.run.run_id === item.runId && item.detail.run.experiment_id === experimentId ? [item.detail] : []));
      setDetails(result.flatMap((item) => item.detail && evidenceMatches(item.detail, experimentId, evaluation, item.runId) ? [item.detail] : []));
      setBusy("");
    }).catch((reason: unknown) => { if (!controller.signal.aborted) { setError(reason instanceof Error ? reason.message : "Comparison evidence could not be loaded."); setBusy(""); } });
    return () => controller.abort();
  }, [evaluation, experimentId]);
  function keepLink(selectedExperiment: string, selectedView = "") {
    const params = new URLSearchParams({ experiment_id: selectedExperiment });
    if (selectedView) params.set("view_id", selectedView);
    window.history.replaceState(null, "", `/comparisons?${params.toString()}`);
  }
  const renderError = state === "error" ? <div className={styles.error} role="alert"><span>{error}</span><button type="button" onClick={() => { setError(""); setRefresh((value) => value + 1); }}>Retry</button></div> : null;
  return <ConsoleShell><div className={styles.shell}>
    <main className={styles.main}>
      <div className={styles.heading}><div><p className={styles.eyebrow}>EXPERIMENT COMPARISON</p><h1>Compare related runs</h1><p className={styles.subtitle}>Select runs from one experiment, explain compatibility, and inspect the evidence that is currently available.</p></div><button className={styles.button} type="button" onClick={() => setRefresh((value) => value + 1)} disabled={Boolean(busy)}>Refresh <span aria-hidden="true">↻</span></button></div>
      <section className={styles.panel} aria-labelledby="selection-title"><div className={styles.sectionHeading}><div><p className={styles.eyebrow}>SELECT</p><h2 id="selection-title">Experiment and saved view</h2></div><span className={styles.count}>{experiments.length} experiment{experiments.length === 1 ? "" : "s"} · {runs.length} runs</span></div>{renderError}{state !== "error" && experiments.length === 0 && <p className={styles.empty}>No published experiments are available.</p>}{experiments.length > 0 && <><div className={styles.selectorGrid}><label>Experiment<select aria-label="Experiment" value={experimentId} disabled={Boolean(busy)} onChange={(event) => { keepLink(event.target.value); setConfigurationDetails([]); setDetails([]); setExperimentId(event.target.value); setViewId(""); setSaved(null); setRuns([]); setViews([]); setDefinition(newDefinition()); setEvaluation({ state: "empty", eligible_run_ids: [], runs: [] }); }}><option value="" disabled>Select experiment</option>{experimentId && !experiments.some((item) => item.experiment_id === experimentId) && <option value={experimentId}>{selectedExperimentLabel} · requested experiment</option>}{experiments.map((experiment) => <option key={experiment.experiment_id} value={experiment.experiment_id}>{experiment.experiment_id === experimentId ? selectedExperimentLabel : experimentLabel(experiment.experiment_id)} · {experiment.run_count} runs</option>)}</select></label><label>Saved view<select aria-label="Saved view" value={viewId} disabled={Boolean(busy)} onChange={(event) => { keepLink(experimentId, event.target.value); setViewId(event.target.value); setDetails([]); setConfigurationDetails([]); }}><option value="">New draft</option>{viewId && !views.some((item) => item.view_id === viewId) && <option value={viewId}>{viewId} · requested saved view</option>}{views.map((view) => <option value={view.view_id} key={view.view_id}>{view.definition.name} · revision {view.revision}</option>)}</select></label></div><div className={styles.contextLine}><span>Experiment: {selectedExperimentLabel}</span><span>{busy || (draft ? "Draft changes" : `Revision ${saved?.revision ?? "—"}`)}</span></div><IdentityInspector entries={[{ label: "Experiment", value: experimentId }, { label: "Saved comparison view", value: viewId }, ...runs.filter((run) => definition.run_ids.includes(run.run_id)).map((run) => ({ label: run.strategy_name ?? "Selected run", value: run.run_id }))]} /></>}</section>
      {experimentId && state !== "error" && <section className={styles.panel} aria-labelledby="builder-title"><div className={styles.sectionHeading}><div><p className={styles.eyebrow}>BUILD VIEW</p><h2 id="builder-title">Definition</h2></div><span className={styles.count}>{definition.run_ids.length} selected</span></div><label className={styles.nameField}>View name<input aria-label="View name" value={definition.name} disabled={Boolean(busy)} onChange={(event) => updateDefinition({ name: event.target.value })} maxLength={120} /></label><fieldset disabled={Boolean(busy)}><legend>Runs and reference</legend><div className={styles.runList}>{runs.map((run) => { const selected = definition.run_ids.includes(run.run_id); const admission = evaluation.runs.find((item) => item.run_id === run.run_id); return <label className={`${styles.runOption} ${selected ? styles.selected : ""}`} key={run.run_id}><input type="checkbox" checked={selected} onChange={(event) => { const next = event.target.checked ? [...definition.run_ids, run.run_id] : definition.run_ids.filter((id) => id !== run.run_id); const nextReference = next.includes(definition.reference_run_id ?? "") ? definition.reference_run_id : next[0] ?? null; updateDefinition({ run_ids: next, reference_run_id: nextReference }); }} /><span><strong>{run.strategy_name ?? run.strategy_id ?? "Unnamed strategy"}</strong><small>{run.status} · {run.symbols.join(", ") || "No symbols"}</small>{admission && <em className={admission.eligible ? styles.eligible : styles.excluded}>{exclusionLabel(admission.exclusion_reason)}</em>}</span></label>; })}</div>{definition.run_ids.length > 0 && <label className={styles.reference}>Reference run<select aria-label="Reference run" value={definition.reference_run_id ?? ""} onChange={(event) => updateDefinition({ reference_run_id: event.target.value || null })}>{definition.run_ids.map((runId) => <option key={runId} value={runId}>{runById.get(runId)?.strategy_name ?? "Selected run"}</option>)}</select></label>}</fieldset><div className={styles.choiceGrid}><fieldset disabled={Boolean(busy)}><legend>Metrics</legend>{allMetrics.map((key) => <label key={key}><input type="checkbox" checked={definition.metric_keys.includes(key)} onChange={(event) => updateDefinition({ metric_keys: event.target.checked ? [...definition.metric_keys, key] : definition.metric_keys.filter((current) => current !== key) })} />{METRICS[key]}</label>)}</fieldset><fieldset disabled={Boolean(busy)}><legend>Series</legend>{allSeries.map((key) => <label key={key}><input type="checkbox" checked={definition.series_keys.includes(key)} onChange={(event) => updateDefinition({ series_keys: event.target.checked ? [...definition.series_keys, key] : definition.series_keys.filter((current) => current !== key) })} />{SERIES[key]}</label>)}</fieldset></div><div className={styles.actions}><button className={styles.secondaryButton} type="button" onClick={runPreview} disabled={Boolean(busy) || !definition.metric_keys.length && !definition.series_keys.length}>Preview eligibility</button><button className={styles.button} type="button" onClick={save} disabled={Boolean(busy) || !definition.name.trim() || !definition.metric_keys.length && !definition.series_keys.length}>{saved ? "Save revision" : "Save view"}</button></div>{error && <p className={styles.error} role="alert">{error}</p>}{message && <p className={styles.message} role="status">{message}</p>}</section>}
      {experimentId && evaluation.runs.length > 0 && <ConfigurationDifferences selection={definition} details={configurationDetails} />}
      {experimentId && <section className={styles.panel} aria-labelledby="eligibility-title"><div className={styles.sectionHeading}><div><p className={styles.eyebrow}>EVIDENCE</p><h2 id="eligibility-title">Compatibility and evidence</h2></div><span className={styles.count}>{evaluation.eligible_run_ids.length} eligible · {evaluation.runs.length - evaluation.eligible_run_ids.length} excluded</span></div>{evaluation.state === "empty" && <p className={styles.empty}>Choose one or more runs to begin a comparison.</p>}{evaluation.state === "unavailable" && <p className={styles.warning}><strong>No comparable runs yet.</strong> Keep the selection and resolve the evidence gaps below.</p>}{evaluation.state === "one_run" && <p className={styles.warning}><strong>One run is eligible.</strong> Add a compatible run to render a comparison.</p>}{evaluation.runs.length > 0 && <div className={styles.evidenceList}>{evaluation.runs.map((item) => <div className={styles.evidenceRow} key={item.run_id}><div><strong><a href={reviewHref(experimentId, item.run_id)}>{runById.get(item.run_id)?.strategy_name ?? "Unnamed strategy"}</a></strong><small>Review the source run and its retained scope evidence.</small></div><span className={item.eligible ? styles.eligible : styles.excluded}>{exclusionLabel(item.exclusion_reason)}</span></div>)}</div>}{evaluation.state === "ready" && details.length >= 2 && <><div className={styles.chartPanel}><ComparisonChart details={details} keys={definition.series_keys} /></div><div className={styles.metricTable}><table><caption>Comparison metrics</caption><thead><tr><th scope="col">Metric</th>{details.map((detail) => <th scope="col" key={detail.run.run_id}><a href={reviewHref(experimentId, detail.run.run_id)}>{detail.run.strategy_name ?? "Selected strategy"}</a></th>)}</tr></thead><tbody>{definition.metric_keys.map((key) => <tr key={key}><th scope="row">{METRICS[key]}</th>{details.map((detail) => <td key={detail.run.run_id}>{formatMetric(detail.comparison_summary, key)}</td>)}</tr>)}</tbody></table></div><div className={styles.evidenceList} aria-label="Research review evidence">{details.map((detail) => detail.review_evidence.map((item) => <div className={styles.evidenceRow} key={`${detail.run.run_id}-${item.evidence_kind}`}><div><strong><a href={reviewHref(experimentId, detail.run.run_id)}>{detail.run.strategy_name ?? "Selected strategy"} · {item.evidence_kind}</a></strong><small>{item.reason}</small></div><span className={item.status === "complete" ? styles.eligible : styles.excluded}>{item.status}{item.independent_confirmation ? " · independent" : " · bounded"}</span></div>))}</div></>}{evaluation.state === "ready" && details.length < 2 && <p className={styles.warning}>Compatible runs were admitted, but their evidence could not be reconciled into the workspace.</p>}</section>}
    </main><footer className={styles.footer}><span>Console / comparisons</span><span>Published evidence only</span></footer>
  </div></ConsoleShell>;
}
