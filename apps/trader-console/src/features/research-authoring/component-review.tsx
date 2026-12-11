"use client";

import { useState, type ReactNode } from "react";
import Link from "next/link";
import { studyHandoffHref } from "../shell/workspace-context";
import { WorkbenchButton, WorkbenchField, WorkbenchStatus } from "../workbench/workbench";
import { acceptedCurrentMeaning, loadDefinition, sameReference, type DefinitionDetail, type ResearchCommand, type Schema, type Working } from "./client";
import styles from "./research-authoring.module.css";

export function ComponentReview({ detail, working, busy, run, edit, evidence, startEngineering }: {
  detail: DefinitionDetail; working: Working | null; busy: boolean; run(command: ResearchCommand): Promise<boolean>;
  edit?: () => void; evidence?: ReactNode; startEngineering?: () => Promise<boolean>;
}) {
  const numerical = detail.definition.operation === "numerical_signal_v1";
  const barSignal = detail.definition.operation === "bar_signal_v1";
  const canStart = barSignal;
  const researchSignal = detail.item.kind === "signal" && !barSignal;
  const [note, setNote] = useState("");
  const [attempts, setAttempts] = useState(canStart ? 2 : 1);
  const [seconds, setSeconds] = useState(canStart ? 120 : 60);
  const [openError, setOpenError] = useState<string | null>(null);
  const item = detail.item;
  const caller = detail.signal_caller;
  const incompatible = Boolean(caller && (item.human_implementation_ref || item.implementation_ref)
    && caller.recorded !== caller.required);
  const isCurrent = sameReference(item.definition_ref, working?.definition_ref);
  const accepted = acceptedCurrentMeaning(detail, working);
  const meaningReviewOnly = numerical && !detail.independent_numerical_cases;
  const authorized = accepted && Boolean(working?.authorization_receipt_id);
  const adopted = isCurrent && Boolean(working?.adoption_receipt_id);
  const attempt = isCurrent ? working?.latest_attempt : null;
  const grantingEngineering = Boolean(canStart && startEngineering && accepted && !meaningReviewOnly && !authorized && !adopted);
  const grantNote = `Implement the accepted ${item.name} revision and run its independent checks.`;
  const [codingNote, setCodingNote] = useState(grantNote);

  function decision(action: Schema["ComponentDecisionCommand-Input"]["action"]) {
    if (!working) return;
    const body: Schema["ComponentDecisionCommand-Input"] = {
      operation_key: crypto.randomUUID(), expected_revision: working.revision, action, definition_ref: item.definition_ref, rationale: action === "authorize_work" && grantingEngineering ? codingNote.trim() : note.trim(),
      ...(action === "accept_meaning" ? { formal_report_ref: item.formal_report_ref } : {}),
      ...(action === "authorize_work" ? { budget: { max_attempts: attempts, max_wall_time_seconds: seconds } } : {}),
      ...(action === "adopt" || action === "reject" ? { implementation_ref: item.implementation_ref, report_ref: item.technical_report_ref } : {}),
    };
    void run({ kind: "decision", workingId: working.working_id, body }).then(async saved => {
      if (!saved) return;
      setNote("");
      if (action === "authorize_work" && canStart && startEngineering) await startEngineering();
    });
  }

  async function open() {
    setOpenError(null);
    try {
      const root = item.lineage_root_id === item.definition_id ? detail : await loadDefinition(item.lineage_root_id);
      await run({ kind: "open", body: { definition_ref: root.item.definition_ref } });
    } catch (cause) { setOpenError(cause instanceof Error ? cause.message : "This definition could not be opened."); }
  }
  const canDecide = !busy && Boolean(note.trim());
  return <section className={styles.review} aria-labelledby="review-heading">
    <header><h2 id="review-heading">Review</h2>{edit && isCurrent && <WorkbenchButton disabled={busy} onClick={edit}>Edit definition</WorkbenchButton>}</header>
    <dl className={styles.reviewFacts}>
      <div><dt>Meaning</dt><dd><WorkbenchStatus tone={accepted ? "success" : "neutral"}>{accepted ? "Accepted" : "Not accepted for current work"}</WorkbenchStatus></dd></div>
      <div><dt>Definition check</dt><dd><WorkbenchStatus tone={item.formal === "blocked" ? "warning" : item.formal === "passed" ? "success" : "neutral"}>{item.formal === "passed" ? "Passed" : item.formal === "blocked" ? "Needs correction" : "Not checked"}</WorkbenchStatus></dd></div>
      <div><dt>Implementation check</dt><dd><WorkbenchStatus tone={item.technical === "blocked" ? "warning" : item.technical === "passed" ? "success" : "neutral"}>{item.technical === "passed" ? "Passed" : item.technical === "blocked" ? "Failed" : "Not checked"}</WorkbenchStatus></dd></div>
      <div><dt>Your decision</dt><dd>{incompatible && item.human === "adopted" ? "Adoption retained" : adopted ? "Adopted for reuse" : item.human === "rejected" ? "Latest reviewed implementation rejected" : item.human === "adopted" ? "A checked implementation was adopted; current applicability requires review" : "Not adopted"}</dd></div>
    </dl>
    {caller && <section aria-label="Signal interface">
      <strong>{barSignal ? "Core bar signal" : numerical ? "Research calculation" : "Session signal"} · <code>{caller.required.split(".").at(-1)}</code></strong>
      <p>{barSignal ? "Trader calls a concrete Signal subclass with completed OHLCV bars, latest first, and expects a SignalEvaluation." : numerical
        ? "The caller supplies named observations available by the cutoff. The calculation returns a raw value, score and availability. Runtime signal authoring requires a new definition over OHLCV bars."
        : "The caller supplies completed session data for the full universe. It receives a ScoreSnapshot with scores across instruments or a reason they are unavailable."}</p>
      {incompatible ? <p className={styles.stale}>The saved implementation records {caller.recorded?.split(".").at(-1) ?? "no interface"}. Its original results remain available. Managed execution requires a newly checked revision with the correct interface.</p>
        : caller.check ? <p>Caller check {caller.check} for the {item.human === "adopted" ? "adopted" : "latest checked"} implementation.</p>
        : caller.recorded && <p>This report has no separate caller verdict.</p>}
    </section>}
    {(detail.formal_blockers.length > 0 || detail.technical_blockers.length > 0) && <ul className={styles.blockers}>{[...detail.formal_blockers, ...detail.technical_blockers].map((blocker, index) => <li key={index}>{blocker}</li>)}</ul>}
    {attempt && <div className={styles.attempt} role="status">
      <strong>{attempt.status === "reserved" ? "Checks reserved; completion not yet recorded" : attempt.status === "ambiguous" ? "Check outcome uncertain — recovery required" : attempt.status === "failed" ? "Latest check failed" : "Latest check completed"}</strong>
      {attempt.reason && <p>{attempt.reason}</p>}
    </div>}
    {researchSignal && <p>To build a Trader Signal, ask Methods for a bar-based revision in this conversation. Its rule must derive its inputs from completed OHLCV bars.</p>}
    {evidence}
    {openError && <p role="alert">{openError}</p>}
    {!working ? <WorkbenchButton variant="primary" disabled={busy} onClick={() => void open()}>Open for review</WorkbenchButton> : <>
      {!isCurrent && <p className={styles.stale}>You are viewing a historical version. Making it current will require fresh meaning acceptance and permission for further work.</p>}
      {isCurrent && working?.meaning_receipt_id && !accepted && <p>The reference checks have changed. Inspect the new answers and accept their meaning before authorizing Engineering.</p>}
      {grantingEngineering && <WorkbenchField label="Coding authorization note"><textarea rows={2} maxLength={4000} value={codingNote} disabled={busy} onChange={event => setCodingNote(event.target.value)} /></WorkbenchField>}
      {!grantingEngineering && !adopted && (!isCurrent || item.formal === "passed") && <WorkbenchField label="Decision note"><textarea rows={2} maxLength={4000} value={note} disabled={busy} onChange={event => setNote(event.target.value)} /></WorkbenchField>}
      {isCurrent && meaningReviewOnly && <WorkbenchButton disabled={busy} onClick={() => void run({ kind: "check", workingId: working.working_id, body: { definition_ref: item.definition_ref } })}>Check for independent cases</WorkbenchButton>}
      {isCurrent && accepted && meaningReviewOnly && <p>Meaning accepted. Independent implementation cases are required before Engineering can start.</p>}
      {numerical && detail.independent_numerical_cases && <p>Independent cases are available for this exact calculation. Engineering will be checked against their saved answers.</p>}
      {grantingEngineering && <p>Meaning accepted. Review the coding note and limits, then authorize Engineering. This click saves your permission and requests implementation.</p>}
      {isCurrent && accepted && !researchSignal && !meaningReviewOnly && !authorized && !adopted && <div className={styles.budget}>
        <WorkbenchField label="Maximum attempts"><input type="number" min={1} max={32} step={1} value={attempts} onChange={event => setAttempts(event.target.valueAsNumber)} /></WorkbenchField>
        <WorkbenchField label="Seconds per attempt"><input type="number" min={1} max={3600} step={1} value={seconds} onChange={event => setSeconds(event.target.valueAsNumber)} /></WorkbenchField>
      </div>}
      <div className={styles.reviewActions}>
        {!isCurrent ? <WorkbenchButton variant="primary" disabled={!canDecide} onClick={() => decision("select_version")}>Make this version current</WorkbenchButton>
          : item.formal !== "passed" ? <WorkbenchButton variant="primary" disabled={busy} onClick={() => void run({ kind: "check", workingId: working.working_id, body: { definition_ref: item.definition_ref } })}>Check definition</WorkbenchButton>
          : !accepted ? <WorkbenchButton variant="primary" disabled={!canDecide} onClick={() => decision("accept_meaning")}>Accept meaning</WorkbenchButton>
          : !researchSignal && !meaningReviewOnly && !authorized && !adopted ? <WorkbenchButton variant="primary" disabled={busy || !(grantingEngineering ? codingNote.trim() : note.trim()) || !Number.isInteger(attempts) || attempts < 1 || attempts > 32 || !Number.isInteger(seconds) || seconds < 1 || seconds > 3600} onClick={() => decision("authorize_work")}>{canStart && startEngineering ? "Authorize Engineering and start" : "Authorize checks"}</WorkbenchButton>
          : !researchSignal && !adopted && !incompatible && item.technical === "passed" && item.implementation_ref && item.technical_report_ref ? <WorkbenchButton variant="primary" disabled={!canDecide} onClick={() => decision("adopt")}>Adopt checked version</WorkbenchButton> : null}
        {isCurrent && !adopted && item.implementation_ref && item.technical_report_ref && <WorkbenchButton disabled={!canDecide} onClick={() => decision("reject")}>Reject implementation</WorkbenchButton>}
        {authorized && !adopted && <WorkbenchButton disabled={!canDecide} onClick={() => decision("revoke_authority")}>Revoke permission</WorkbenchButton>}
      </div>
      {authorized && !canStart && !researchSignal && !attempt && !adopted && <p>Checks are authorized. Use “Run authorized work” in the conversation to request execution.</p>}
      {adopted && <p>Available for reuse. Predictive value and portfolio performance remain unassessed.</p>}
      {item.kind !== "allocation" && item.human === "adopted" && item.human_receipt_id &&
        <Link href={studyHandoffHref(item.definition_id, item.human_receipt_id)}>Next-study handoff</Link>}
    </>}
  </section>;
}
