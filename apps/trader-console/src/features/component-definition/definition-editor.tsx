"use client";

import { useState } from "react";
import { WorkbenchButton, WorkbenchField } from "../workbench/workbench";
import type { DefinitionWorkspaceContext } from "../research-authoring/research-authoring-workspace";
import { ChildPicker } from "./child-picker";
import { pins, record, revisedMeaning, strings, text } from "./meaning";
import styles from "./domain.module.css";

/** Structured edits retain full canonical meaning and submit one immutable successor. */
export function DefinitionEditor({ context, childNames = {} }: { context: DefinitionWorkspaceContext; childNames?: Record<string, string> }) {
  const original = context.detail!.definition;
  const parameters = record(original.parameters);
  const input = record(original.input_contract);
  const kind = context.detail!.item.kind;
  const [name, setName] = useState(text(original.name));
  const [purpose, setPurpose] = useState(text(original.purpose));
  const [universe, setUniverse] = useState(strings(input.universe).join(", "));
  const [horizon, setHorizon] = useState(typeof input.horizon_sessions === "number" ? input.horizon_sessions : 0);
  const [lookback, setLookback] = useState(typeof parameters.lookback_sessions === "number" ? parameters.lookback_sessions : 0);
  const [direction, setDirection] = useState(typeof parameters.negate === "boolean" ? parameters.negate ? "reversal" : "momentum" : "");
  const [children, setChildren] = useState(pins(original.children));
  const [weights, setWeights] = useState(pins(original.children).map((_, index) => strings(parameters.weights)[index] ?? ""));
  const [names, setNames] = useState(childNames);
  const [sizing, setSizing] = useState(text(parameters.sizing));
  const [positions, setPositions] = useState(typeof parameters.max_positions === "number" ? parameters.max_positions : 0);
  const [cap, setCap] = useState(text(parameters.cap));
  const [rationale, setRationale] = useState("");
  const [choosing, setChoosing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function save() {
    setError(null);
    const params = kind === "signal" ? { lookback_sessions: lookback, negate: direction === "reversal" } : kind === "composite" ? { weights } : { sizing, max_positions: positions, cap, redistribute: false };
    const definition = revisedMeaning(original, {
      name, purpose, operation: kind === "signal" ? "ranked_session_return" : kind === "composite" ? "weighted_score_sum" : "capped_positive",
      parameters: params, children: kind === "composite" ? children : [],
      input_contract: { kind: kind === "signal" ? "session_total_return_index" : "signed_score_snapshot",
        universe: universe.split(",").map(value => value.trim()).filter(Boolean), horizon_sessions: horizon,
        clock: "completed_session_close", history_sessions: kind === "signal" ? lookback + 1 : 0 },
      output_contract: kind === "allocation" ? { kind: "target_weights", units: "fraction" } : { kind: "signed_score_snapshot", units: "dimensionless" },
      numeric_policy: "decimal34_half_even_12", missing_policy: "whole_snapshot_unavailable",
    }, rationale.trim());
    try { await context.saveDefinition(definition, rationale.trim()); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "The successor could not be saved."); }
  }
  return <form className={styles.editor} onSubmit={event => { event.preventDefault(); void save(); }}>
    <h2>Edit {kind === "allocation" ? "allocation method" : "signal definition"}</h2>
    <p>Saving creates a new version. Its meaning and permission for further work need fresh review.</p>
    {error && <p role="alert" className={styles.error}>{error}</p>}
    <WorkbenchField label="Name"><input value={name} onChange={event => setName(event.target.value)} required maxLength={200} disabled={context.busy} /></WorkbenchField>
    <WorkbenchField label="Research idea"><textarea rows={2} value={purpose} onChange={event => setPurpose(event.target.value)} required disabled={context.busy} /></WorkbenchField>
    {kind === "signal" && <div className={styles.fields}>
      <WorkbenchField label="Return lookback (sessions)"><input type="number" min={1} max={4095} step={1} value={lookback || ""} onChange={event => setLookback(event.target.valueAsNumber)} required disabled={context.busy} /></WorkbenchField>
      <WorkbenchField label="Direction"><select value={direction} onChange={event => setDirection(event.target.value)} required disabled={context.busy}><option value="" disabled>Choose direction</option><option value="momentum">Reward stronger returns</option><option value="reversal">Reward weaker returns</option></select></WorkbenchField>
    </div>}
    {kind === "composite" && <section><h3>Constituents and weights</h3><div className={styles.children}>
      {children.map((child, index) => <div className={styles.child} key={`${child.uri}:${index}`}><span>{names[child.uri ?? ""] ?? childNames[child.uri ?? ""] ?? `Selected constituent ${index + 1}`}</span><WorkbenchField label={`Weight for constituent ${index + 1}`}><input value={weights[index] ?? ""} onChange={event => setWeights(values => values.map((value, position) => position === index ? event.target.value : value))} inputMode="decimal" required disabled={context.busy} /></WorkbenchField><WorkbenchButton disabled={context.busy} onClick={() => { setChildren(values => values.filter((_, position) => position !== index)); setWeights(values => values.filter((_, position) => position !== index)); }}>Remove constituent {index + 1}</WorkbenchButton></div>)}
    </div><p>Weights are fractions and must sum exactly to one.</p><WorkbenchButton disabled={context.busy} onClick={() => setChoosing(value => !value)}>{choosing ? "Close signal picker" : "Add constituent"}</WorkbenchButton>
      {choosing && <ChildPicker disabled={context.busy} selected={children} add={(reference, name) => { setChildren(values => [...values, reference]); setWeights(values => [...values, ""]); setNames(values => ({ ...values, [reference.uri!]: name })); }} />}
    </section>}
    {kind === "allocation" && <div className={styles.fields}>
      <WorkbenchField label="Sizing"><select value={sizing} onChange={event => setSizing(event.target.value)} required disabled={context.busy}><option value="" disabled>Choose sizing</option><option value="equal">Equal positive</option><option value="proportional">Proportional positive</option></select></WorkbenchField>
      <WorkbenchField label="Maximum positions"><input type="number" min={1} max={256} step={1} value={positions || ""} onChange={event => setPositions(event.target.valueAsNumber)} required disabled={context.busy} /></WorkbenchField>
      <WorkbenchField label="Per-asset cap (fraction)"><input value={cap} onChange={event => setCap(event.target.value)} inputMode="decimal" required disabled={context.busy} /></WorkbenchField>
    </div>}
    <div className={styles.fields}>
      <WorkbenchField label="Universe (stable instrument identities)"><input value={universe} onChange={event => setUniverse(event.target.value)} required disabled={context.busy} /></WorkbenchField>
      <WorkbenchField label="Research horizon (sessions)"><input type="number" min={1} max={512} step={1} value={horizon || ""} onChange={event => setHorizon(event.target.valueAsNumber)} required disabled={context.busy} /></WorkbenchField>
    </div>
    <dl className={styles.rules}><dt>Input</dt><dd>{kind === "signal" ? `${Number.isFinite(lookback) ? lookback + 1 : "—"} completed session-close total-return levels` : "Complete signed, dimensionless scores"}</dd><dt>Missing input</dt><dd>Whole snapshot unavailable; no substitute zeros</dd><dt>Precision</dt><dd>Decimal arithmetic, 12-place output</dd><dt>Output</dt><dd>{kind === "allocation" ? "Absolute equity fractions; capped excess remains cash" : "Relative preference scores from −1 to +1"}</dd></dl>
    <WorkbenchField label="Reason for this revision"><textarea rows={2} value={rationale} onChange={event => setRationale(event.target.value)} required maxLength={4000} disabled={context.busy} /></WorkbenchField>
    <footer><WorkbenchButton type="submit" variant="primary" disabled={context.busy || !rationale.trim()}>Save new version</WorkbenchButton><WorkbenchButton onClick={context.cancelEdit} disabled={context.busy}>Cancel edit</WorkbenchButton></footer>
  </form>;
}
