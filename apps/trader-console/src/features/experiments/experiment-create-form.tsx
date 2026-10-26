"use client";

import { useRef, useState } from "react";
import { WorkflowGate } from "../connection/workflow-gate";
import { createExperiment, type ExperimentCreate, type NamedExperiment } from "./client";
import styles from "../backtest-authoring/backtest-authoring-workspace.module.css";

export function ExperimentCreateForm({ onCreated }: { onCreated: (experiment: NamedExperiment) => void }) {
  const [name, setName] = useState("");
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef<ExperimentCreate | null>(null);
  return <WorkflowGate required={["experiments"]}><form onSubmit={(event) => {
    event.preventDefault();
    if (!name.trim() || busy) return;
    const values = { name: name.trim(), question: question.trim() || null };
    if (!pending.current || pending.current.name !== values.name || pending.current.question !== values.question) pending.current = { ...values, idempotency_key: crypto.randomUUID() };
    setBusy(true); setError("");
    void createExperiment(AbortSignal.timeout(15_000), pending.current).then((experiment) => {
      pending.current = null; setName(""); setQuestion(""); onCreated(experiment);
    }).catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Experiment could not be created. Your input is retained for retry."))
      .finally(() => setBusy(false));
  }}>
    <div className={styles.formGrid}><label>Experiment name<input required maxLength={120} value={name} onChange={(event) => setName(event.target.value)} /></label></div>
    <label className={styles.fullField}>Question or aim (optional)<textarea maxLength={2000} value={question} onChange={(event) => setQuestion(event.target.value)} /></label>
    <p className={styles.muted}>A short name is enough to begin. No research brief or approval is required for this local backtest workflow.</p>
    {error && <p className={styles.issueError} role="alert">{error}</p>}
    <div className={styles.actions}><button className={styles.button} disabled={busy || !name.trim()} type="submit">{busy ? "Creating experiment…" : "Create experiment"}</button></div>
  </form></WorkflowGate>;
}
