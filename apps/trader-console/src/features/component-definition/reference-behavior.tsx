"use client";

import { useEffect, useState, type ReactNode } from "react";
import { WorkbenchButton, WorkbenchField, WorkbenchStatus } from "../workbench/workbench";
import { exactReference, loadCheckEvidence, type DefinitionDetail, type Schema } from "../research-authoring/client";
import { record, text } from "./meaning";
import styles from "./domain.module.css";

export type BehaviorCase = { name: string; outcome: Record<string, unknown>; input: unknown; checked: boolean; rejection: boolean };
const caseNames: Record<string, string> = {
  normal: "Complete input", ties: "Tied scores", missing: "Required input missing", incompatible: "Incompatible input",
  future: "Input not yet available", history: "Incomplete history", stale: "Stale input", unfinished_close: "Unfinished session",
  knowledge_before_close: "Invalid timing", no_positive: "No positive scores", one_positive: "One eligible asset",
  full_investment: "Infeasible full investment", nonfinite: "Reject non-finite input",
};

/** Select whole retained cases; the browser never evaluates the financial rule. */
export function ReferenceBehavior({ detail, render }: { detail: DefinitionDetail; render(value: BehaviorCase): ReactNode }) {
  const [mode, setMode] = useState<"expected" | "actual">("expected");
  const [page, setPage] = useState<Schema["ComponentEvidencePage"] | null>(null);
  const [selected, setSelected] = useState(0);
  const [run, setRun] = useState(0);
  const [offset, setOffset] = useState(0);
  const [previous, setPrevious] = useState<number[]>([]);
  const [error, setError] = useState<string | null>(null);
  const formal = detail.item.formal_report_ref;
  const technical = detail.item.technical_report_ref;
  const key = `${detail.item.definition_id}:${formal?.uri ?? ""}:${technical?.uri ?? ""}:${mode}:${offset}`;
  const [loadedKey, setLoadedKey] = useState("");

  useEffect(() => {
    if (!formal) return;
    const controller = new AbortController();
    async function load() {
      try {
        const checked = await loadCheckEvidence(detail.item.definition_id, formal!, 0, controller.signal);
        const reference = mode === "actual" ? technical : exactReference(checked.metadata.reference_cases);
        if (!reference) throw new Error("No retained cases are available for this definition.");
        const result = await loadCheckEvidence(detail.item.definition_id, reference, offset, controller.signal);
        if (!controller.signal.aborted) { setPage(result); setLoadedKey(key); setSelected(0); setRun(0); setError(null); }
      } catch (cause) { if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : "The retained example could not be read."); }
    }
    void load();
    return () => controller.abort();
    // Canonical immutable identities define this selection; incidental object allocation does not.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const current = loadedKey === key ? page : null;
  const row = current?.cases[selected];
  const outputs = Array.isArray(row?.actual) ? row.actual : [];
  const outcome = record(mode === "actual" ? outputs[run] : row?.expected);
  const rejection = mode === "actual" ? outputs.length === 0 && Array.isArray(row?.failure_receipts) && row.failure_receipts.length > 0 : Boolean(row?.expected_error);
  return <section className={styles.behavior} aria-label="Retained component examples">
    <div className={styles.exampleControls}>
      <WorkbenchField label="Evidence"><select value={mode} onChange={event => { setMode(event.target.value as typeof mode); setOffset(0); setPrevious([]); }}><option value="expected">Independent reference cases</option><option value="actual" disabled={!technical}>Actual implementation outputs</option></select></WorkbenchField>
      {current && <WorkbenchField label="Scenario"><select value={selected} onChange={event => { setSelected(Number(event.target.value)); setRun(0); }}>{current.cases.map((item, index) => <option value={index} key={String(item.name)}>{caseNames[text(item.name)] ?? text(item.name).replaceAll("_", " ")}</option>)}</select></WorkbenchField>}
      {mode === "actual" && outputs.length > 1 && <WorkbenchField label="Execution"><select value={run} onChange={event => setRun(Number(event.target.value))}>{outputs.map((_, index) => <option value={index} key={index}>Run {index + 1}</option>)}</select></WorkbenchField>}
    </div>
    {!formal ? <p>Check the definition to retain independent reference examples.</p> : error ? <p role="alert">{error}</p> : !current ? <p role="status">Loading retained example…</p> : row ? <>
      <p className={styles.provenance}>Synthetic engineering fixture · {mode === "actual" ? "retained execution output" : "independently specified expected behavior"}</p>
      {mode === "actual" && <WorkbenchStatus tone={row.status === "passed" ? "success" : "warning"}>Independent check: {text(row.status) || "not recorded"}</WorkbenchStatus>}
      {rejection ? <WorkbenchStatus tone="warning">Invalid input rejected; no consumable output</WorkbenchStatus> : render({ name: text(row.name), outcome, input: row.input, checked: mode === "actual", rejection })}
      <div className={styles.paging}><WorkbenchButton disabled={!previous.length} onClick={() => { setOffset(previous.at(-1)!); setPrevious(values => values.slice(0, -1)); }}>Previous cases</WorkbenchButton><span>Cases {current.page.offset + 1}–{current.page.offset + current.cases.length} of {current.page.total}</span><WorkbenchButton disabled={!current.page.has_more} onClick={() => { setPrevious(values => [...values, offset]); setOffset(current.page.offset + current.cases.length); }}>Next cases</WorkbenchButton></div>
    </> : <p>No retained cases.</p>}
  </section>;
}
