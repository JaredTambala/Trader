"use client";

import { useState } from "react";
import { WorkbenchButton, WorkbenchField } from "../workbench/workbench";
import type { DefinitionWorkspaceContext } from "../research-authoring/research-authoring-workspace";
import { editableMeaning, record, strings, text } from "./meaning";
import { DefinitionEvidence } from "./definition-evidence";
import styles from "./domain.module.css";

/** Present the versioned calculation and compare the same observations under each interpretation. */
export function NumericalSignalReview({ context }: { context: DefinitionWorkspaceContext }) {
  const detail = context.detail!;
  const definition = detail.definition;
  const params = record(definition.parameters);
  const variants = Array.isArray(params.variants) ? params.variants.map(record) : [];
  const selected = text(params.selected);
  const [preview, setPreview] = useState(selected || text(variants[0]?.key));
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const variant = variants.find(row => row.key === preview);
  const rows = detail.numerical_examples?.[preview] ?? [];
  const observations = record(params.observations);
  const input = record(definition.input_contract);
  async function save() {
    if (!variant || !reason.trim()) return;
    const successor = {
      ...editableMeaning(definition),
      parameters: { ...params, selected: preview },
      field_origins: { ...record(definition.field_origins),
        "parameters.selected": { origin: "operator_specified", reference: reason.trim() } },
      unresolved_fields: strings(definition.unresolved_fields).filter(path => path !== "parameters.selected"),
    };
    try { await context.saveDefinition(successor, reason.trim()); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Could not save this revision."); }
  }
  return <section className={styles.definition} aria-label="Numerical signal review">
    <header><h2>{detail.item.name}</h2><DefinitionEvidence item={detail.item} /></header>
    <p className={styles.purpose}>{detail.item.purpose}</p>
    {strings(definition.evidence_notes).length > 0 && <section><h3>Source and interpretation</h3>
      {strings(definition.evidence_notes).map((note, index) => <p key={index}>{note}</p>)}</section>}
    <WorkbenchField label={context.editing ? "Calculation for the new revision" : "Compare calculations"}>
      <select value={preview} onChange={event => setPreview(event.target.value)}>
        {variants.map(row => <option key={text(row.key)} value={text(row.key)}>{text(row.label)}</option>)}
      </select>
    </WorkbenchField>
    {variant && <><p>{selected ? `Saved choice: ${text(variants.find(row => row.key === selected)?.label)}.` : "The calculation choice is still open."}</p>
      <dl className={styles.rules}><dt>Raw value</dt><dd><code>{text(variant.raw)}</code></dd>
        <dt>Signal score</dt><dd><code>{text(variant.score)}</code></dd>
        <dt>Timing</dt><dd>Evaluated at the close. History in completed sessions: {String(input.history_sessions)}. Research horizon in sessions: {String(input.horizon_sessions)}.</dd>
        <dt>Missing observations</dt><dd>A missing required value or a zero denominator makes that result unavailable.</dd></dl></>}
    <details className={styles.interface}><summary>Observations and units</summary>
      {Object.entries(observations).map(([name, description]) => <p key={name}><code>{name}</code> — {text(description)}</p>)}</details>
    <h3>Worked examples</h3>
    <p>These examples show what each formula means. The Review panel shows the separate implementation check. Expand a row to see its inputs, or switch calculations to compare scores.</p>
    <table className={styles.exampleTable}><thead><tr><th>Example</th><th>Raw value</th><th>Score</th></tr></thead>
      <tbody>{rows.map(row => <tr key={row.name}><th scope="row"><details><summary>{row.name}</summary>
        <dl className={styles.rules}>{Object.entries(row.inputs).map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{value ?? "Missing"}</dd></div>)}</dl>
      </details></th><td>{row.raw ?? "Unavailable"}</td><td>{row.score ?? "Unavailable"}</td></tr>)}</tbody>
    </table>
    {strings(definition.unresolved_fields).filter(field => field !== "parameters.selected").map(field => <p key={field}>Open question: {field}</p>)}
    {context.editing && <form onSubmit={event => { event.preventDefault(); void save(); }}>
      <WorkbenchField label="Reason for this revision"><textarea maxLength={4000} value={reason} onChange={event => setReason(event.target.value)} required /></WorkbenchField>
      {error && <p role="alert">{error}</p>}
      <WorkbenchButton type="submit" variant="primary" disabled={context.busy || !reason.trim() || preview === selected}>Save new version</WorkbenchButton>
      <WorkbenchButton disabled={context.busy} onClick={context.cancelEdit}>Cancel edit</WorkbenchButton>
    </form>}
  </section>;
}
