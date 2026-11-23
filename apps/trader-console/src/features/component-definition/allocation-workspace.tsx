"use client";

import { useState } from "react";
import { CollectionTable } from "../workbench/collection-table";
import { WorkbenchButton, WorkbenchStatus } from "../workbench/workbench";
import { ResearchAuthoringWorkspace, type DefinitionWorkspaceContext } from "../research-authoring/research-authoring-workspace";
import { DefinitionEvidence } from "./definition-evidence";
import { DefinitionEditor } from "./definition-editor";
import { ReferenceBehavior, type BehaviorCase } from "./reference-behavior";
import { decimal, percent, record, strings, text } from "./meaning";
import { useInstrumentPage } from "./use-instrument-page";
import styles from "./domain.module.css";

const reasons: Record<string, string> = { capped: "Capped; excess stays cash", selected: "Selected", not_positive: "Score is not positive", outside_selection: "Below selection cutoff", capacity: "Position limit" };

export function AllocationTargets({ value }: { value: BehaviorCase }) {
  const output = value.outcome;
  const status = text(output.status);
  const rows = Array.isArray(output.decisions) ? output.decisions.map(record) : [];
  const page = useInstrumentPage(rows, row => text(row.security_id));
  if (status !== "available") return <div className={styles.result} data-state={status} role="status"><strong>{status === "unavailable" ? "Allocation unavailable" : status === "infeasible" ? "Allocation infeasible" : status === "invalid" ? "Invalid allocation input" : "No retained allocation output"}</strong>
    <p>No target portfolio is available. This is not an instruction to liquidate positions.</p>{strings(output.reasons).map(reason => <p key={reason}>{reason.replaceAll("_", " ")}</p>)}</div>;
  const weights = record(output.weights);
  return <>
    <div className={styles.result}><WorkbenchStatus tone="success">Available target allocation</WorkbenchStatus><p className={styles.cash}>Cash {percent(output.cash)}</p><p>Desired fractions of total equity · no orders have been placed</p></div>
    <CollectionTable label="Allocation targets" columns={[
      { key: "asset", label: "Instrument" }, { key: "score", label: "Score", numeric: true },
      { key: "eligible", label: "Eligible" }, { key: "selected", label: "Selected" },
      { key: "before", label: "Before cap", numeric: true }, { key: "reduction", label: "Cap reduction", numeric: true }, { key: "target", label: "Target fraction", numeric: true }, { key: "reason", label: "Reason" },
    ]} rowCount={page.rows.length} filters={page.filters} pagination={page.pagination} empty="No matching allocation explanations.">
      <tbody>{page.rows.map((row, index) => <tr key={text(row.security_id) || index}><th scope="row">{text(row.security_id)}</th><td data-numeric>{decimal(row.score)}</td><td>{row.eligible === true ? "Yes" : "No"}</td><td>{row.selected === true ? "Yes" : "No"}</td><td data-numeric>{decimal(row.pre_cap_weight)}</td><td data-numeric>{decimal(row.cap_reduction)}</td><td data-numeric><strong>{decimal(weights[text(row.security_id)])}</strong></td><td>{reasons[text(row.reason)] ?? text(row.reason).replaceAll("_", " ")}</td></tr>)}</tbody>
    </CollectionTable>
  </>;
}

export function AllocationDefinition({ context }: { context: DefinitionWorkspaceContext }) {
  const [tab, setTab] = useState<"meaning" | "examples">("meaning");
  const detail = context.detail;
  if (!detail) return <section className={styles.definition}><h2>Start with an allocation idea</h2><p className={styles.purpose}>Describe how capital should be assigned from complete signal scores. Review the independent allocation method and its target portfolio here.</p></section>;
  if (context.editing) return <DefinitionEditor key={detail.item.definition_id} context={context} />;
  const definition = detail.definition;
  const parameters = record(definition.parameters);
  const input = record(definition.input_contract);
  const sizing = text(parameters.sizing);
  const supported = definition.operation === "capped_positive";
  return <section className={styles.definition}>
    <header><h2>{detail.item.name}</h2><span>Allocation method</span></header>
    <p className={styles.purpose}>{detail.item.purpose}</p>
    <div className={styles.tabs} role="group" aria-label="Allocation view"><WorkbenchButton aria-pressed={tab === "meaning"} onClick={() => setTab("meaning")}>Rules</WorkbenchButton><WorkbenchButton aria-pressed={tab === "examples"} onClick={() => setTab("examples")}>Target examples</WorkbenchButton></div>
    {tab === "meaning" && !supported ? <p role="status">Allocation operation is not yet defined. Review its proposal in the conversation.</p> : tab === "meaning" ? <>
      <div className={styles.formula}>{sizing === "equal" ? "Equal positive sizing" : sizing === "proportional" ? "Proportional positive sizing" : "Sizing not defined"}{parameters.cap !== undefined ? ` · ${percent(parameters.cap)} cap` : ""}</div>
      <dl className={styles.rules}>
        <dt>Eligibility</dt><dd>Strictly positive, complete compatible scores</dd>
        <dt>Selection</dt><dd>{typeof parameters.max_positions === "number" ? `Up to ${parameters.max_positions} assets; strongest score first` : "Position limit not defined"}</dd>
        <dt>Cutoff ties</dt><dd>Stable instrument identity, ascending</dd>
        <dt>Before the cap</dt><dd>{sizing === "equal" ? "Equal shares of total equity across selected assets" : sizing === "proportional" ? "Shares proportional to selected positive scores" : "Not defined"}</dd>
        <dt>Cash</dt><dd>{parameters.redistribute === false ? "Keep capped excess in cash; no redistribution" : "Cash behavior not resolved"}</dd>
        <dt>No positive scores</dt><dd>Valid all-cash allocation</dd>
        <dt>Missing required input</dt><dd>{definition.missing_policy === "whole_snapshot_unavailable" ? "Unavailable; no target portfolio" : "Not resolved"}</dd>
      </dl>
      <details className={styles.interface}><summary>Input and output contract</summary><dl className={styles.rules}>
        <dt>Accepted input</dt><dd>Complete dimensionless signed scores from −1 to +1</dd><dt>Signal producer</dt><dd>Any compatible admitted signal; no producer is embedded in this method</dd>
        <dt>Universe</dt><dd>{strings(input.universe).join(" · ") || "Not defined"}</dd><dt>Research horizon</dt><dd>{typeof input.horizon_sessions === "number" ? `${input.horizon_sessions} sessions` : "Not defined"}</dd>
        <dt>Cutoff</dt><dd>{input.clock === "completed_session_close" ? "Completed session close; every score available by the decision cutoff" : "Not defined"}</dd>
        <dt>Output</dt><dd>Absolute equity fractions for every declared asset, plus exact remaining cash</dd><dt>Rounding</dt><dd>Target weights round down to 12 places; cash is the exact remainder</dd>
      </dl></details>
      {strings(definition.unresolved_fields).length > 0 && <p role="status">Unresolved: {strings(definition.unresolved_fields).join(", ")}</p>}
    </> : <ReferenceBehavior key={detail.item.definition_id} detail={detail} render={value => <AllocationTargets value={value} />} />}
    {tab === "meaning" && <DefinitionEvidence definition={definition} />}
  </section>;
}

export function AllocationWorkspace() { return <ResearchAuthoringWorkspace kind="allocation" title="Capital allocation" renderDefinition={context => <AllocationDefinition key={context.detail?.item.definition_id ?? "idea"} context={context} />} />; }
