"use client";

import { useEffect, useRef, useState } from "react";
import { createRunObservation, loadRunObservations, type ObservationTarget, type RunObservationCreate, type RunObservationsResponse } from "./client";
import styles from "./backtest-review-workspace.module.css";
import { IdentityInspector } from "../shell/identity-inspector";

/** Ordinary human notes reuse the exact command identity and never act as scientific approval. */
export function RunObservationsPanel({ target }: { target: ObservationTarget }) {
  const identity = "executionId" in target ? `${target.experimentId}:${target.executionId}:${target.runId ?? ""}` : target.runId;
  return <ObservationPanel key={identity} target={target} />;
}

function ObservationPanel({ target }: { target: ObservationTarget }) {
  const [response, setResponse] = useState<RunObservationsResponse | null>(null);
  const [observation, setObservation] = useState("");
  const [nextAction, setNextAction] = useState("");
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [saveError, setSaveError] = useState("");
  const [saved, setSaved] = useState(false);
  const pending = useRef<RunObservationCreate | null>(null);
  const active = useRef<AbortController | null>(null);
  const runId = target.runId;
  const experimentId = "experimentId" in target ? target.experimentId : undefined;
  const executionId = "executionId" in target ? target.executionId : undefined;

  useEffect(() => {
    const controller = new AbortController();
    const selection = experimentId && executionId ? { experimentId, executionId, runId } : { runId: runId! };
    void loadRunObservations(AbortSignal.any([controller.signal, AbortSignal.timeout(10_000)]), selection, offset)
      .then((result) => { if (!controller.signal.aborted) { setResponse(result); setLoadError(""); } })
      .catch((reason: unknown) => { if (!controller.signal.aborted) { setResponse(null); setLoadError(reason instanceof Error ? reason.message : "Observations could not be loaded."); } })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [experimentId, executionId, runId, offset, revision]);
  useEffect(() => () => active.current?.abort(), []);

  async function save() {
    if (!response || !observation.trim() || saving) return;
    const controller = new AbortController(); active.current = controller;
    const body = pending.current ?? {
      observation: observation.trim(), next_action: nextAction.trim() || null,
      expected_run_id: response.execution.run_id ?? null, idempotency_key: crypto.randomUUID(),
    };
    pending.current = body; setSaving(true); setSaveError(""); setSaved(false);
    try {
      await createRunObservation(AbortSignal.any([controller.signal, AbortSignal.timeout(10_000)]), target, body);
      if (controller.signal.aborted) return;
      pending.current = null; setObservation(""); setNextAction(""); setSaved(true);
      setOffset(0); setLoading(true); setRevision((value) => value + 1);
    } catch (reason) {
      if (!controller.signal.aborted) setSaveError(reason instanceof Error ? reason.message : "Observation was interrupted. Retry the same observation.");
    } finally { if (!controller.signal.aborted) setSaving(false); }
  }

  function edited() { pending.current = null; setSaved(false); setSaveError(""); }
  const command = response?.execution;
  return <section className={styles.panel} aria-labelledby="observations-heading">
    <div className={styles.sectionHeading}><div><p className={styles.eyebrow}>HUMAN REVIEW</p><h2 id="observations-heading">Observations and next actions</h2></div></div>
    <p className={styles.scopeNotice}>Your observations are saved for this exact execution and experiment. They are human notes; independent assessment and governed research decisions remain separate.</p>
    {loading && <p role="status">Loading human observations…</p>}
    {loadError && <div className={styles.errorBox} role="alert"><p>{loadError}</p><p>Sign in as the named experiment owner. Historical standalone runs do not establish ownership for new observations.</p><button className={styles.secondaryButton} type="button" onClick={() => { setLoading(true); setRevision((value) => value + 1); }}>Retry observations</button></div>}
    {command && <>
      <div className={styles.contextLine}><span>Execution selected</span><span>Experiment selected</span><span>Outcome: {command.status.replaceAll("_", " ")}</span><span>{command.run_id ? "Published run recorded" : "No producer run recorded"}</span><IdentityInspector entries={[{ label: "Execution", value: command.execution_id ?? "" }, { label: "Experiment", value: command.experiment_id ?? "" }, { label: "Run", value: command.run_id ?? "" }, { label: "Definition", value: command.definition_id ?? "" }]} /></div>
      {command.status !== "completed" && <p className={styles.scopeNotice}>This execution is {command.status.replaceAll("_", " ")}. A note does not change its outcome or establish successful publication.</p>}
      {command.terminal_error_message && <p className={styles.errorBox}>{command.terminal_error_message}</p>}
      <form onSubmit={(event) => { event.preventDefault(); void save(); }}>
        <label className={styles.field}>Observation<textarea aria-label="Human observation" required maxLength={5000} rows={4} disabled={saving} value={observation} onChange={(event) => { edited(); setObservation(event.target.value); }} /></label>
        <label className={styles.field}>Next action (optional)<textarea aria-label="Observation next action" maxLength={2000} rows={2} disabled={saving} value={nextAction} onChange={(event) => { edited(); setNextAction(event.target.value); }} /></label>
        <button className={styles.button} type="submit" disabled={saving || loading || !observation.trim()}>{saving ? "Saving observation…" : saveError ? "Retry same observation" : "Save observation"}</button>
      </form>
      {saveError && <div className={styles.errorBox} role="alert"><p>{saveError}</p><p>Retry keeps the same request. If run identity changed, refresh the execution before writing a new observation.</p><button className={styles.secondaryButton} type="button" onClick={() => { pending.current = null; setSaveError(""); setLoading(true); setRevision((value) => value + 1); }}>Refresh observation context</button></div>}
      {saved && <p role="status">Observation saved.</p>}
      {!loading && response.items.length === 0 && <p>No human observations have been recorded for this execution.</p>}
      {response.items.map((note) => <article key={note.observation_id} className={styles.scopeNotice}><p>{note.observation}</p>{note.next_action && <p>Next action: {note.next_action}</p>}<p>{note.owner} · {note.created_at} · {note.run_id ? "Run recorded" : "No run recorded when written"}</p><IdentityInspector entries={[{ label: "Observation", value: note.observation_id }, { label: "Execution", value: note.execution_id ?? "" }, { label: "Run", value: note.run_id ?? "" }]} /></article>)}
      <div className={styles.contextLine}><span>{response.page.total} observations</span><button className={styles.secondaryButton} disabled={loading || offset === 0} type="button" onClick={() => { setLoading(true); setOffset(Math.max(0, offset - 20)); }}>Previous observations</button><button className={styles.secondaryButton} disabled={loading || !response.page.has_more} type="button" onClick={() => { setLoading(true); setOffset(offset + 20); }}>Next observations</button></div>
    </>}
  </section>;
}
