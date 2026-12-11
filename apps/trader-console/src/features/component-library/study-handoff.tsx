import Link from "next/link";
import { DefinitionEvidence } from "../component-definition/definition-evidence";
import { record, strings, text } from "../component-definition/meaning";
import { CheckEvidence } from "../research-authoring/check-evidence";
import type { DefinitionDetail } from "../research-authoring/client";
import { IdentityInspector } from "../shell/identity-inspector";
import { workspaceHref } from "../shell/workspace-context";

/** Show the exact inputs to a future study from a verified, receipt-bound Library read. */
export function StudyHandoff({ detail }: { detail: DefinitionDetail }) {
  const { item, definition, originating_conversation_id: conversation, checked_workspace_id: workspace } = detail;
  const input = record(definition.input_contract);
  const params = record(definition.parameters);
  const observations = Object.entries(record(params.observations));
  const horizon = input.horizon_sessions;
  const period = typeof horizon === "number" && horizon > 0
    ? `over the next ${horizon} trading ${horizon === 1 ? "session" : "sessions"}` : "over a horizon chosen before testing";
  const assumptions = strings(definition.unresolved_fields);
  const notes = strings(definition.evidence_notes);
  const editor = conversation && workspace ? new URLSearchParams({
    conversation, folder: `/workspace/authored/${item.definition_id}`, file: `${workspace}/candidate/implementation.py`,
  }) : null;

  return <section aria-label="Next-study handoff">
    <h2>Next-study handoff</h2>
    <h3>{item.name}</h3>
    <p>{item.purpose}</p>
    <h3>Data for the study</h3>
    <dl>
      <dt>Input</dt><dd>{text(input.kind).replaceAll("_", " ") || "See the saved input contract"}</dd>
      {typeof input.history_sessions === "number" && <><dt>Lookback</dt><dd>{input.history_sessions} completed sessions</dd></>}
      {text(input.clock) && <><dt>Observation time</dt><dd>{text(input.clock).replaceAll("_", " ")}</dd></>}
      {observations.map(([key, description]) => <div key={key}><dt>{key}</dt><dd>{text(description)}</dd></div>)}
    </dl>
    <details><summary>Exact definition and input contract</summary><pre>{JSON.stringify(definition, null, 2)}</pre></details>
    <h3>Question for a future study</h3>
    <p>Do the signal values available at the decision time predict subsequent returns {period}?</p>
    <p>Choose the historical asset universe, data sample and statistical test before evaluating the claim. Data fitness and predictive performance are unassessed.</p>
    <h3>Source and assumptions</h3>
    {notes.map((note, index) => <p key={index}>{note}</p>)}
    {assumptions.length > 0 && <><p>Open definition fields</p><ul>{assumptions.map(key => <li key={key}>{key}</li>)}</ul></>}
    <DefinitionEvidence item={item} />
    <h3>Adopted implementation and independent check</h3>
    {editor ? <p><a href={`/api/investigation-editor?${editor}`}>Open adopted implementation</a></p>
      : <p>The retained evidence does not identify a unique, available copy of the adopted code in the editor.</p>}
    {conversation ? <p><Link href={workspaceHref("signals", { conversationId: conversation, definitionId: item.definition_id })}>Open originating conversation</Link></p>
      : <p>The retained evidence does not identify a unique originating conversation.</p>}
    <CheckEvidence detail={detail} fromAdoption />
    <IdentityInspector entries={[
      { label: "Adoption receipt", value: item.human_receipt_id ?? "" },
      { label: "Signal revision", value: item.definition_ref.uri ?? "" },
      { label: "Adopted code", value: item.human_implementation_ref?.uri ?? "" },
      { label: "Adopted check", value: item.technical_report_ref?.uri ?? "" },
    ]} />
  </section>;
}
