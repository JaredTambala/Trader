"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { CollectionTable } from "../workbench/collection-table";
import { WorkbenchButton, WorkbenchStatus } from "../workbench/workbench";
import { useWorkspaceContext } from "../shell/console-shell";
import { workspaceHref } from "../shell/workspace-context";
import { ResearchAuthoringWorkspace, type DefinitionWorkspaceContext } from "../research-authoring/research-authoring-workspace";
import { loadDefinition, referenceId, sameReference } from "../research-authoring/client";
import { NumericalSignalReview } from "./numerical-signal-review";
import { DefinitionEvidence } from "./definition-evidence";
import { DefinitionEditor } from "./definition-editor";
import { ReferenceBehavior, type BehaviorCase } from "./reference-behavior";
import { decimal, pins, record, strings, text } from "./meaning";
import { useInstrumentPage } from "./use-instrument-page";
import styles from "./domain.module.css";

export function SignalScores({ value, names }: { value: BehaviorCase; names: string[] }) {
  const output = value.outcome;
  const scores = record(output.scores);
  const raw = record(output.raw_values);
  const ranked = record(output.ranked_values);
  const series = Object.keys(raw);
  const status = text(output.status);
  const page = useInstrumentPage(Object.entries(scores), row => row[0]);
  if (status !== "available") return <div className={styles.result} data-state={status} role="status"><strong>{status === "unavailable" ? "Signal unavailable" : status === "invalid" ? "Invalid signal input" : "No retained signal output"}</strong><p>No consumable score vector.</p>{strings(output.reasons).map(reason => <p key={reason}>{reason.replaceAll("_", " ")}</p>)}</div>;
  function seriesName(key: string, index: number) { const child = Number(key.split(":")[0]); return key.includes(":") ? names[child] ?? `Constituent ${child + 1}` : names[index] ?? "Return"; }
  return <>
    <div className={styles.result}><WorkbenchStatus tone="success">Available score snapshot</WorkbenchStatus><p>Relative preferences · zero is a valid neutral score</p></div>
    <CollectionTable label="Signal scores" columns={[
      { key: "asset", label: "Instrument" },
      ...series.flatMap((key, index) => [{ key: `${key}:raw`, label: `${seriesName(key, index)} raw`, numeric: true }, { key: `${key}:rank`, label: `${seriesName(key, index)} rank`, numeric: true }]),
      { key: "score", label: series.length > 1 ? "Combined score" : "Signed score", numeric: true },
    ]} rowCount={page.rows.length} filters={page.filters} pagination={page.pagination} empty="No matching scores.">
      <tbody>{page.rows.map(([asset, score]) => <tr key={asset}><th scope="row">{asset}</th>{series.flatMap(key => [<td data-numeric key={`${key}:raw`}>{decimal(record(raw[key])[asset])}</td>, <td data-numeric key={`${key}:rank`}>{decimal(record(ranked[key])[asset])}</td>])}<td data-numeric><strong>{decimal(score)}</strong></td></tr>)}</tbody>
    </CollectionTable>
  </>;
}

export function SignalDefinition({ context }: { context: DefinitionWorkspaceContext }) {
  const [tab, setTab] = useState<"meaning" | "examples">("meaning");
  const [childNames, setChildNames] = useState<Record<string, string>>({});
  const [childError, setChildError] = useState<string | null>(null);
  const workspace = useWorkspaceContext();
  const detail = context.detail;
  const definition = detail?.definition ?? {};
  const children = pins(definition.children);
  const childKey = children.map(child => `${child.uri}:${child.metadata?.payload_sha256}`).join("|");
  useEffect(() => {
    const controller = new AbortController();
    async function resolve() {
      try {
        const resolved = await Promise.all(children.map(async reference => {
          const child = await loadDefinition(referenceId(reference), controller.signal);
          if (!sameReference(reference, child.item.definition_ref)) throw new Error("A constituent no longer matches its exact content pin.");
          return [reference.uri!, child.item.name] as const;
        }));
        if (!controller.signal.aborted) { setChildNames(Object.fromEntries(resolved)); setChildError(null); }
      } catch (cause) { if (!controller.signal.aborted) setChildError(cause instanceof Error ? cause.message : "Constituents are unavailable."); }
    }
    void resolve();
    return () => controller.abort();
    // Canonical child pins, rather than response-object identity, determine this read.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [childKey]);
  if (!detail) return <section className={styles.definition}><h2>Start with a signal idea</h2><p className={styles.purpose}>Describe the relationship you want to investigate in the conversation. Its proposed meaning, constituent signals and examples will appear here.</p></section>;
  if (definition.operation === "bar_signal_v1") {
    const parameters = record(definition.parameters);
    const input = record(definition.input_contract);
    const examples = Array.isArray(parameters.examples) ? parameters.examples.map(record) : [];
    return <section className={styles.definition}>
      <h2>{detail.item.name}</h2><p>{detail.item.purpose}</p>
      <h3>Calculation</h3><p>{String(parameters.calculation ?? "")}</p>
      <p>Trader supplies {String(input.history_sessions)} completed OHLCV bars, latest first.
        The signal returns a SignalEvaluation in {String(record(definition.output_contract).units)} units.</p>
      <dl className={styles.rules}>
        <dt>Research horizon</dt><dd>{String(input.horizon_sessions)} {input.horizon_sessions === 1 ? "session" : "sessions"} ahead</dd>
        <dt>Insufficient history</dt><dd>No score until the full window is available.</dd>
        <dt>Score check</dt><dd>{parameters.score_comparison === "exact" ? "Exact match" : "Relative tolerance of one part in a trillion, with exact zero."}</dd>
      </dl>
      <h3>Worked examples</h3>{examples.map(example => <details key={String(example.label)}>
        <summary>{String(example.label)} · expected score {String(example.expected)}</summary>
        <table><caption>Completed bars, oldest first</caption><thead><tr>{["Open", "High", "Low", "Close", "Volume"].map(field => <th key={field}>{field}</th>)}</tr></thead>
          <tbody>{Array.isArray(example.bars) && example.bars.map((row, index) => <tr key={index}>{Array.isArray(row) && row.map((value, field) => <td key={field}>{String(value)}</td>)}</tr>)}</tbody>
        </table></details>)}
      <DefinitionEvidence key={detail.item.definition_id} item={detail.item} />
    </section>;
  }
  if (definition.operation === "numerical_signal_v1") return <NumericalSignalReview key={`${detail.item.definition_id}:${context.editing}`} context={context} />;
  if (context.editing) return <DefinitionEditor key={detail.item.definition_id} context={context} childNames={childNames} />;
  const input = record(definition.input_contract);
  const output = record(definition.output_contract);
  const parameters = record(definition.parameters);
  const composite = detail.item.kind === "composite";
  const weights = strings(parameters.weights);
  return <section className={styles.definition}>
    <header><h2>{detail.item.name}</h2><span>{composite ? "Composite signal" : "Signal"}</span><DefinitionEvidence key={detail.item.definition_id} item={detail.item} /></header>
    <p className={styles.purpose}>{detail.item.purpose}</p>
    <div className={styles.tabs} role="group" aria-label="Signal view"><WorkbenchButton aria-pressed={tab === "meaning"} onClick={() => setTab("meaning")}>Meaning</WorkbenchButton><WorkbenchButton aria-pressed={tab === "examples"} onClick={() => setTab("examples")}>Examples</WorkbenchButton></div>
    {tab === "meaning" ? <>
      <div className={styles.formula}>{composite && definition.operation === "weighted_score_sum" ? children.map((child, index) => `${weights[index] ?? "?"} × ${childNames[child.uri!] ?? `constituent ${index + 1}`}`).join(" + ") || "Combination not yet defined"
        : definition.operation === "ranked_session_return" && typeof parameters.lookback_sessions === "number" && typeof parameters.negate === "boolean" ? `${parameters.negate === true ? "−" : ""}(T[t] / T[t − ${parameters.lookback_sessions}] − 1)` : "Signal operation not yet fully defined"}</div>
      {!composite && definition.operation === "ranked_session_return" && <p>Rank the raw values across the complete universe onto −1 to +1. Equal values share their average rank; all equal values produce zero.</p>}
      {composite && <>
        {childError && <p role="alert" className={styles.error}>{childError}</p>}
        <div className={styles.children}>{children.map((child, index) => <div className={styles.child} key={child.uri}><Link href={workspaceHref("signals", { ...workspace, definitionId: referenceId(child) })}>{childNames[child.uri!] ?? `Constituent ${index + 1}`}</Link><span>Weight {weights[index] ?? "not defined"}</span><span>Exact version</span></div>)}</div>
        {definition.operation === "weighted_score_sum" && <p>Opposing valid scores combine normally. {definition.missing_policy === "whole_snapshot_unavailable" ? "A required missing constituent makes the complete snapshot unavailable." : "Missing-input behavior is not resolved."}</p>}
      </>}
      <dl className={styles.rules}><dt>Universe</dt><dd>{strings(input.universe).join(" · ") || "Not defined"}</dd><dt>Research horizon</dt><dd>{typeof input.horizon_sessions === "number" ? `${input.horizon_sessions} sessions` : "Not defined"}</dd><dt>Missing input</dt><dd>{definition.missing_policy === "whole_snapshot_unavailable" ? "Whole snapshot unavailable" : "Not resolved"}</dd></dl>
      <details className={styles.interface}><summary>Input and output contract</summary><dl className={styles.rules}>
        <dt>Input</dt><dd>{input.kind === "session_total_return_index" ? "Session-close total-return levels" : input.kind === "signed_score_snapshot" ? "Complete signed score snapshots" : "Not defined"}</dd>
        <dt>History</dt><dd>{typeof input.history_sessions === "number" ? `${input.history_sessions} completed levels` : "Not defined"}</dd>
        <dt>Observation clock</dt><dd>{input.clock === "completed_session_close" ? "Completed session close; available by the decision cutoff" : "Not defined"}</dd>
        <dt>Output</dt><dd>{output.kind === "signed_score_snapshot" ? "Complete dimensionless preference scores" : "Not defined"}</dd>
        <dt>Numeric policy</dt><dd>{definition.numeric_policy === "decimal34_half_even_12" ? "Decimal precision 34; half-even normalization to 12 places" : "Not resolved"}</dd>
      </dl></details>
      {strings(definition.unresolved_fields).length > 0 && <p role="status">Unresolved: {strings(definition.unresolved_fields).join(", ")}</p>}
    </> : <ReferenceBehavior key={detail.item.definition_id} detail={detail} render={value => <SignalScores value={value} names={children.length ? children.map(child => childNames[child.uri!] ?? "Constituent") : [detail.item.name]} />} />}
  </section>;
}

export function SignalWorkspace() { return <ResearchAuthoringWorkspace kind="signal" title="Signal research" renderDefinition={context => <SignalDefinition key={context.detail?.item.definition_id ?? "idea"} context={context} />} />; }
