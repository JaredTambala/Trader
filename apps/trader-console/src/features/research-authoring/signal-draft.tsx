"use client";

import { useEffect, useState } from "react";
import { editableMeaning, record, strings, text } from "../component-definition/meaning";
import { WorkbenchButton, WorkbenchField } from "../workbench/workbench";
import { localDraft, sameReference, type DefinitionDetail, type Schema, type Working } from "./client";
import styles from "./research-authoring.module.css";

type Preview = Schema["SignalDraftView"];
export type DraftContext = {
  conversationId: string;
  detail: DefinitionDetail;
  working: Working;
  busy: boolean;
  saveDefinition(definition: Record<string, unknown>, rationale: string): Promise<void>;
};

function formula(definition: Record<string, unknown>) {
  const params = record(definition.parameters);
  const variants = Array.isArray(params.variants) ? params.variants.map(record) : [];
  return variants.find(v => v.key === params.selected);
}

export function hasSelectedCalculation(detail: DefinitionDetail) {
  return Boolean(formula(detail.definition));
}

function output(row?: Record<string, unknown>) {
  if (!row) return "—";
  if (row.rejected) return "Rejected";
  if (row.error) return text(row.error);
  return <>{text(row.raw) || "Unavailable"}<br />{text(row.score) || "Unavailable"}</>;
}

function DraftReview({ preview, detail, results }: {
  preview: Preview; detail: DefinitionDetail; results?: Schema["DraftComparison"][];
}) {
  const saved = formula(detail.definition);
  const proposed = formula(preview.definition);
  const before = detail.numerical_examples?.[text(saved?.key)] ?? [];
  const independent = results?.filter(row => !row.example);
  const inputs = record(preview.definition.input_contract);
  return <section className={styles.comparison}>
    <h3>Calculation</h3>
    <table><thead><tr><th>Expression</th><th>Saved version</th><th>Draft</th></tr></thead>
      <tbody>{["raw", "score"].map(key => <tr key={key}><th>{key === "raw" ? "Raw value" : "Score"}</th>
        <td><code>{text(saved?.[key])}</code></td><td><code>{text(proposed?.[key])}</code></td></tr>)}</tbody>
    </table>
    <p>At session close · {String(inputs.history_sessions)} sessions of history · {String(inputs.horizon_sessions)} session horizon</p>
    <details><summary>Draft inputs and interpretation</summary>
      <p>{text(preview.definition.purpose)}</p>
      {Object.entries(record(record(preview.definition.parameters).observations)).map(([key,value]) =>
        <p key={key}><strong>{key}</strong> {text(value)}</p>)}
      {strings(preview.definition.evidence_notes).map((note,index) => <p key={index}>{note}</p>)}
    </details>
    <h3>Worked examples</h3>
    <p>Each cell shows the raw value above the score. Saved results appear for matching inputs.</p>
    <table><thead><tr><th>Inputs</th><th>Saved version</th><th>Draft expected</th><th>Code returned</th></tr></thead>
      <tbody>{preview.examples.map((row,index) => {
        const observations = record(row.inputs);
        const prior = before.find(entry => Object.keys(entry.inputs).length === Object.keys(observations).length
          && Object.entries(observations).every(([key,value]) => entry.inputs[key] === value));
        const result = results?.[index];
        return <tr key={text(row.name)}><th>{text(row.name)}<small>{Object.entries(observations).map(([k,v]) =>
          k + " = " + (v ?? "missing")).join(", ")}</small></th>
          <td>{output(prior)}</td><td>{output(row)}</td>
          <td>{output(result?.actual)}{result && !result.passed && <small className={styles.blockers}>Mismatch</small>}</td></tr>;
      })}</tbody>
    </table>
    {independent && <details><summary>Independent cases · {independent.filter(row => row.passed).length} of {independent.length} passed</summary>
      <table><thead><tr><th>Case</th><th>Expected</th><th>Code returned</th><th>Result</th></tr></thead>
        <tbody>{independent.map(row => <tr key={row.name}><th>{row.name.replaceAll("_"," ")}</th>
          <td>{output(row.expected)}</td><td>{output(row.actual)}</td><td>{row.passed ? "Pass" : "Mismatch"}</td></tr>)}</tbody>
      </table>
    </details>}
    <details><summary>Exact draft identity</summary><p>Saved files · <code>{preview.fingerprint}</code></p>
      <p>Python source · <code>{preview.source_sha256}</code></p></details>
  </section>;
}

/** Keep one saved-file preview while switching between the editor and the review. */
export function SignalDraft({ context, code, selectFolder }: {
  context: DraftContext; code: boolean; selectFolder(name: string): void;
}) {
  const { detail, working, conversationId } = context;
  const [preview, setPreview] = useState<Preview>();
  const [checked, setChecked] = useState<Preview>();
  const [pending, setPending] = useState<string>();
  const [error, setError] = useState("");
  const [readError, setReadError] = useState("");
  const [retry, setRetry] = useState(0);
  const [reason, setReason] = useState("");
  const folder = preview?.folder;
  const target = { working_id: working.working_id, base_ref: detail.item.definition_ref };
  const key = JSON.stringify(target);
  const current = sameReference(working.definition_ref, detail.item.definition_ref);
  useEffect(() => {
    const controller = new AbortController();
    localDraft(conversationId, { ...JSON.parse(key), action: "open" }, controller.signal)
      .then(next => {
        if (controller.signal.aborted) return;
        setPreview(next);
        selectFolder(next.folder);
      })
      .catch(cause => {
        if (controller.signal.aborted) return;
        // Leave the investigation root accessible for correcting a malformed draft.
        setError(cause instanceof Error ? cause.message : "Cannot open the working draft.");
        selectFolder("");
      });
    return () => controller.abort();
  }, [conversationId, key, selectFolder, retry]);
  useEffect(() => {
    if (!folder) return;
    const controller = new AbortController();
    let timer: number;
    async function refresh() {
      try {
        if (document.visibilityState === "visible") {
          const next = await localDraft(conversationId, { ...JSON.parse(key), action: "preview" }, controller.signal);
          if (controller.signal.aborted) return;
          if (next.folder !== folder) throw new Error("New Engineering source is available. Return to the saved version and reopen the draft.");
          setReadError("");
          setPreview(old => old?.fingerprint === next.fingerprint ? old : next);
        }
      } catch (cause) {
        if (!controller.signal.aborted) setReadError(cause instanceof Error ? cause.message : "Cannot read the editor files.");
      } finally {
        if (!controller.signal.aborted) timer = window.setTimeout(refresh, 1500);
      }
    }
    void refresh();
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [folder, key, conversationId]);

  async function act(action: "check" | "prepare") {
    setError("");
    setPending(action);
    if (action === "check") setChecked(undefined);
    try {
      const next = await localDraft(conversationId, { ...target, action, fingerprint: preview?.fingerprint });
      if (action === "check") {
        setChecked(next);
      } else {
        await context.saveDefinition(editableMeaning(next.definition), reason.trim());
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Draft request failed.");
    } finally {
      setPending(undefined);
    }
  }
  const busy = Boolean(pending) || context.busy;
  const results = checked && !readError && checked.fingerprint === preview?.fingerprint ? checked.comparisons ?? undefined : undefined;
  const failed = results?.filter(row => !row.passed);
  if (!preview) return error
    ? <section><p className={styles.error} role="alert">{error}</p>
        <WorkbenchButton onClick={() => {setError(""); setRetry(n => n + 1);}}>Retry draft</WorkbenchButton></section>
    : <p role="status">Opening working draft…</p>;
  return <section aria-label="Signal draft" className={styles.draft}>
    {error && <p className={styles.error} role="alert">{error}</p>}
    <div className={styles.editorActions}>
      <WorkbenchButton disabled={busy || !!readError} onClick={() => void act("check")}>{pending === "check" ? "Running…" : "Run checks"}</WorkbenchButton>
      {code && <span>Save <code>definition.py</code> to update the examples. Checks run <code>implementation.py</code>.</span>}
    </div>
    {readError && <p className={styles.error} role="alert">{readError}</p>}
    <div role="status">{checked && !results && "Previous check is out of date."}
      {results && (failed?.length ? `${failed.length} mismatches. Review the expected and actual values.`
        : `All ${results.filter(row => row.example).length} examples and ${results.filter(row => !row.example).length} independent cases passed.`)}</div>
    {!code && !readError && <>
      <DraftReview preview={preview} detail={detail} results={results} />
      <p>{preview.edited_code ? "Your saved Python will be the starting candidate for Engineering." : "Engineering can implement the revised calculation."} A new revision needs fresh meaning acceptance and coding permission.</p>
      {current ? <><WorkbenchField label="Reason for this revision"><textarea maxLength={4000} value={reason} onChange={e => setReason(e.target.value)} /></WorkbenchField>
        <WorkbenchButton variant="primary" disabled={busy || !preview.changed || !reason.trim()} onClick={() => void act("prepare")}>Save as new revision</WorkbenchButton></>
        : <p>Make this saved version current before saving a successor.</p>}
    </>}
  </section>;
}
