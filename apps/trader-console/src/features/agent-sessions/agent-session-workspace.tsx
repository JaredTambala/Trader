"use client";

import { useCallback, useEffect, useState } from "react";
import { ConsoleShell } from "../shell/console-shell";
import {
  loadAgentSession,
  submitAgentSessionCommand,
  type AgentSessionCommand,
  type AgentSessionCommandRecord,
  type AgentSessionProjection,
} from "./client";
import styles from "./agent-session-workspace.module.css";

function format(value: string | null | undefined) {
  if (!value) return "—";
  return new Date(value).toISOString().replace("T", " ").replace(".000Z", " UTC");
}

function statusClass(status: string) {
  return `${styles.status} ${styles[status] ?? ""}`;
}

function artifactLabel(ref: AgentSessionProjection["evidence_refs"][number]) {
  const revision = ref.revision ? `revision ${ref.revision}` : "revision unavailable";
  const state = ref.status === "available" ? "available" : ref.status;
  return `${ref.artifact_type}/${ref.artifact_id} · ${revision} · ${state}`;
}

export function AgentSessionWorkspace({ sessionId }: { sessionId: string }) {
  const [session, setSession] = useState<AgentSessionProjection | null>(null);
  const [command, setCommand] = useState<AgentSessionCommandRecord | null>(null);
  const [reason, setReason] = useState("");
  const [answer, setAnswer] = useState("");
  const [approved, setApproved] = useState(true);
  const [selectedResult, setSelectedResult] = useState("");
  const results = session?.pending_interrupt?.result_request_ids ?? [];
  const needsSelection = approved && results.length > 0 && !results.includes(selectedResult);
  const [loading, setLoading] = useState(true);
  const [commandLoading, setCommandLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    void loadAgentSession(sessionId, controller.signal)
      .then((current) => {
        setSelectedResult("");
        setAnswer("");
        setSession(current);
      })
      .catch((cause: unknown) => {
        if (cause instanceof DOMException && cause.name === "AbortError") return;
        setSession(null);
        setError(cause instanceof Error ? cause.message : "Agent session evidence could not be loaded.");
      })
      .finally(() => setLoading(false));
    return () => controller.abort();
  }, [sessionId]);

  const issue = useCallback((requestedCommand: AgentSessionCommand) => {
    if (!session?.available_commands.includes(requestedCommand)) return;
    if (requestedCommand === "resume" && needsSelection) return;
    const controller = new AbortController();
    setCommandLoading(true);
    setError(null);
    void submitAgentSessionCommand(sessionId, requestedCommand, reason.trim(), answer.trim(), approved, selectedResult || undefined, controller.signal)
      .then(setCommand)
      .catch((cause: unknown) => setError(cause instanceof Error ? cause.message : "Agent session command could not be queued."))
      .finally(() => setCommandLoading(false));
  }, [answer, approved, needsSelection, reason, selectedResult, session, sessionId]);

  useEffect(() => {
    const timer = window.setTimeout(() => refresh(), 0);
    return () => window.clearTimeout(timer);
  }, [refresh]);

  return (
    <ConsoleShell>
      <main className={styles.main}>
        <header className={styles.heading}>
          <div><p className={styles.eyebrow}>AGENT SESSION</p><h1>Research workspace</h1><p className={styles.subtitle}>Inspect the bounded public trajectory and send human-owned lifecycle intents. Model prompts, completions, hidden reasoning, and raw tool payloads are never shown.</p></div>
          <button className={styles.button} type="button" onClick={refresh} disabled={loading}>{loading ? "Loading…" : "Refresh"}</button>
        </header>
        {error && <p className={styles.error} role="alert">{error}</p>}
        {!session && loading && <p role="status">Loading agent session evidence…</p>}
        {session && <>
          <section className={styles.card}>
            <span className={statusClass(session.status)}>{session.status.replaceAll("_", " ")}</span>
            <dl className={styles.facts}>
              <dt>Session</dt><dd>{session.session_id}</dd>
              <dt>Session digest</dt><dd>{session.session_digest}</dd>
              <dt>Operator</dt><dd>{session.operator_id}</dd>
              <dt>Objective</dt><dd>{session.objective}</dd>
              <dt>Success definition</dt><dd>{session.success_definition}</dd>
              <dt>Model / catalogue</dt><dd>{session.model_profile_id} · {session.tool_catalog_id}</dd>
              <dt>Agent programs</dt><dd>{session.agent_program_ids.join(", ")}</dd>
              <dt>Agenda</dt><dd>{session.agenda_summary ?? "No public agenda has been published."}</dd>
              <dt>Checkpoint</dt><dd>{session.checkpoint_sequence ?? "—"}</dd>
            </dl>
          </section>
          {session.pending_interrupt && <p className={styles.notice} role="status">Operator input requested: {session.pending_interrupt.question}</p>}
          <div className={styles.grid}>
            <section className={styles.card}><h2>Scope and budget</h2><dl className={styles.facts}><dt>Scope</dt><dd><pre>{JSON.stringify(session.scope_summary, null, 2)}</pre></dd><dt>Model calls</dt><dd>{session.budget_used.model_calls} / {session.budget_limits.max_model_calls}</dd><dt>Tool calls</dt><dd>{session.budget_used.tool_calls} / {session.budget_limits.max_tool_calls}</dd><dt>Tokens</dt><dd>{session.budget_used.tokens} / {session.budget_limits.max_tokens}</dd><dt>Duration</dt><dd>{session.budget_used.duration_ms} ms / {session.budget_limits.max_duration_seconds} s</dd><dt>Mutations</dt><dd>{session.budget_used.mutations} / {session.budget_limits.max_mutations}</dd><dt>Revisions</dt><dd>{session.budget_used.revisions} / {session.budget_limits.max_revisions}</dd><dt>Concurrency ceiling</dt><dd>{session.budget_limits.concurrency_limit}</dd></dl></section>
            <section className={styles.card}><h2>Authority and recovery</h2><dl className={styles.facts}><dt>Available commands</dt><dd>{session.available_commands.join(", ")}</dd><dt>Checkpoint</dt><dd>{session.checkpoint_sequence ?? "No public checkpoint inspected"}</dd><dt>Pending operator input</dt><dd>{session.pending_interrupt?.question ?? "None"}</dd><dt>Requested action</dt><dd>{session.pending_interrupt?.requested_action ?? "—"}</dd><dt>Command receipts</dt><dd>{session.command_ids.length}</dd></dl></section>
            <section className={styles.card}><h2>Specialist progress</h2><ul className={styles.list}>{session.delegations.length === 0 && <li className={styles.item}><small>No specialist progress has been published.</small></li>}{session.delegations.map((item) => <li className={styles.item} key={`${item.branch_id}-${item.sequence}`}><strong>{item.role} · {item.branch_id}:{item.sequence}</strong><span className={statusClass(item.specialist_status)}>{item.specialist_status}</span><small>{item.summary}</small>{item.handoff && <>{item.handoff.construction_mode && <small>Construction: {item.handoff.construction_mode.replaceAll("_", " ")}</small>}<small>Handoff owner: {item.handoff.owner} · {item.handoff.digest ? `digest ${item.handoff.digest}` : "digest unavailable"}</small><ul className={styles.references}>{item.handoff.artifact_refs.length === 0 && <li>No artifact handoff.</li>}{item.handoff.artifact_refs.map((ref) => <li key={`${ref.uri}-${ref.revision ?? "none"}`}><span className={statusClass(ref.status)}>{ref.status}</span> <code>{artifactLabel(ref)}</code><small>{ref.uri}{ref.producer_status ? ` · producer ${ref.producer_status}` : ""}{ref.payload_sha256 ? ` · payload ${ref.payload_sha256}` : ""}{ref.source_hash ? ` · source ${ref.source_hash}` : ""}</small></li>)}</ul></>}{item.evidence_refs.filter((ref) => !item.handoff?.artifact_refs.some((handoffRef) => handoffRef.uri === ref.uri)).map((ref) => <small key={ref.uri}>Evidence: <code>{artifactLabel(ref)}</code></small>)}{item.blockers.map((blocker) => <small key={blocker}>Blocker: {blocker}</small>)}</li>)}</ul></section>
            <section className={styles.card}><h2>Terminal lineage</h2>{session.terminal_decision ? <dl className={styles.facts}><dt>Outcome</dt><dd>{session.terminal_decision.status}</dd><dt>Decision</dt><dd>{session.terminal_decision.action}: {session.terminal_decision.summary}</dd><dt>Branch / sequence</dt><dd>{session.terminal_decision.branch_id}:{session.terminal_decision.sequence}</dd><dt>Evidence</dt><dd>{session.terminal_decision.evidence_refs.map((ref) => ref.uri).join(", ") || "None cited"}</dd><dt>Blockers</dt><dd>{session.terminal_decision.blockers.join(", ") || "None"}</dd></dl> : <p>No terminal decision has been published.</p>}</section>
            <section className={`${styles.card} ${styles.wide}`}><h2>Public trajectory</h2><ul className={styles.list}>{session.events.length === 0 && <li className={styles.item}><small>No public transitions have been published.</small></li>}{session.events.map((item) => <li className={styles.item} key={item.event_id}><strong>{item.event_type} · {item.status} · {item.branch_id}:{item.sequence}</strong><small>{item.summary} · {format(item.recorded_at)}</small>{item.blockers.map((blocker) => <small key={blocker}>Blocker: {blocker}</small>)}</li>)}</ul></section>
            <section className={`${styles.card} ${styles.wide}`}><h2>Human controls</h2><p>Commands are durable intents consumed by the agent runtime. They do not grant the Console model or MCP authority.</p><label className={styles.label} htmlFor="agent-command-reason">Reason (optional)<input className={styles.input} id="agent-command-reason" value={reason} onChange={(event) => setReason(event.target.value)} /></label>{session.available_commands.includes("resume") && <><label className={styles.label} htmlFor="agent-command-answer">Answer to pending interrupt (required for resume)<input className={styles.input} id="agent-command-answer" value={answer} onChange={(event) => setAnswer(event.target.value)} /></label><label className={styles.label} htmlFor="agent-command-approved">Resume decision<select className={styles.input} id="agent-command-approved" aria-label="Resume decision" value={approved ? "true" : "false"} onChange={(event) => setApproved(event.target.value === "true")}><option value="true">Approve and continue</option><option value="false">Decline and continue</option></select></label>
              {approved && results.length > 0 && (
                <label className={styles.label} htmlFor="agent-command-result">
                  Which specialist result should continue?
                  <select id="agent-command-result" className={styles.input}
                    value={selectedResult} onChange={(event) => setSelectedResult(event.target.value)}>
                    <option value="">Choose a reviewed result</option>
                    {results.map((id) => {
                      const result = session.delegations.find((item) => item.delegation_id === id);
                      return <option key={id} value={id}>{result ? `${result.summary} (${id})` : id}</option>;
                    })}
                  </select>
                </label>
              )}
            </>}<div className={styles.controls}>{(["inspect", "interrupt", "resume", "cancel"] as AgentSessionCommand[]).map((requestedCommand) => <button className={styles.button} type="button" key={requestedCommand} disabled={commandLoading || !session.available_commands.includes(requestedCommand) || (requestedCommand === "resume" && (!answer.trim() || needsSelection))} onClick={() => issue(requestedCommand)}>{requestedCommand === "interrupt" ? "Pause" : requestedCommand}</button>)}</div>{command && <p role="status">Command {command.command} is <strong>{command.status}</strong>.</p>}</section>
          </div>
        </>}
      </main>
    </ConsoleShell>
  );
}
