"use client";

import { useEffect, useRef, useState } from "react";
import { WorkbenchButton, WorkbenchField, WorkbenchStatus } from "../workbench/workbench";
import { exactReference, loadHistory, referenceId, sameReference, type Conversation, type ExactReference, type History, type ResearchCommand, type Schema } from "./client";
import styles from "./research-authoring.module.css";

const roles: Record<string, string> = {
  human: "You", research_coordinator: "Research Supervisor", data_research: "Data Research",
  quant_methods_agent: "Quantitative Methods", strategy_engineering: "Strategy Engineering",
};
const dispatchLabels: Record<string, string> = { ready: "Saved · awaiting dispatch", queued: "Queued", dispatched: "Dispatched", cancelled: "Cancelled", stale: "Superseded before execution" };
const attemptLabels: Record<string, string> = { reserved: "Execution reserved", running: "Research in progress", succeeded: "Completed", failed: "Failed", cancelled: "Cancelled", ambiguous: "Outcome uncertain · recovery required" };

export function ConversationPane({ conversation, selection, busy, refresh, run, reviewDefinition }: {
  conversation: Conversation | null; selection: ExactReference | null; busy: boolean; refresh(): void;
  run(command: ResearchCommand): Promise<boolean>; reviewDefinition(id: string): void;
}) {
  const [history, setHistory] = useState<History | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState<number | null>(null);
  const [text, setText] = useState("");
  const [intent, setIntent] = useState<"propose" | "explain" | "revise" | "execute">("propose");
  const [answer, setAnswer] = useState<Schema["PublicTurn"] | null>(null);
  const [filter, setFilter] = useState("all");
  const input = useRef<HTMLTextAreaElement>(null);
  const restoreComposerFocus = useRef(false);
  const after = page ?? Math.max(0, (conversation?.snapshot.last_turn_sequence ?? 0) - 20);
  const conversationId = conversation?.conversation_id;
  const revision = conversation?.revision;

  useEffect(() => {
    if (!busy && restoreComposerFocus.current && input.current) {
      input.current.focus();
      restoreComposerFocus.current = false;
    }
  });

  useEffect(() => {
    if (!conversationId) return;
    const controller = new AbortController();
    const read = () => loadHistory(conversationId, after, controller.signal).then(value => {
      if (!controller.signal.aborted) { setHistory(value); setError(null); }
    }).catch(cause => { if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : "Conversation history is unavailable."); });
    void read();
    const timer = window.setInterval(() => { if (document.visibilityState === "visible") void read(); }, 5000);
    return () => { controller.abort(); window.clearInterval(timer); };
  }, [conversationId, revision, after]);

  function command(nextIntent: Schema["PublicIntent"], message: string): ResearchCommand {
    const question = nextIntent === "answer" ? answer?.question : null;
    return { kind: "conversation", conversationId: conversationId ?? null, body: {
      operation_key: crypto.randomUUID(), expected_revision: conversation?.revision ?? 0, intent: nextIntent, text: message,
      context: { selected_ref: question ? exactReference(answer?.context.selected_ref) : selection, evidence_refs: [] },
      ...(question ? { question } : {}),
    } };
  }
  async function submit() {
    if (!text.trim() || busy) return;
    if (await run(command(answer ? "answer" : conversation ? intent : "propose", text.trim()))) {
      restoreComposerFocus.current = true;
      setText(""); setAnswer(null); setPage(null);
    }
  }
  const active = conversation?.active_attempt;
  const activeRunning = active && ["reserved", "running", "ambiguous"].includes(active.status);
  const latestPending = history?.items.some(item => item.dispatch && ["ready", "queued"].includes(item.dispatch.status));
  const visible = history?.items.filter(item => filter === "all" || (filter === "human" ? item.turn.role === "human" : item.turn.role !== "human"));
  const answerSelection = exactReference(answer?.context.selected_ref);
  const retainedSelection = exactReference(conversation?.context.selected_ref);
  const answerStale = Boolean(answer && (((selection || answerSelection) && !sameReference(selection, answerSelection))
    || ((retainedSelection || answerSelection) && !sameReference(retainedSelection, answerSelection))));

  return <section className={styles.dialogue} aria-label="Research dialogue">
    <div className={styles.dialogueToolbar}>
      <select aria-label="Filter this page of conversation" value={filter} onChange={event => setFilter(event.target.value)}><option value="all">All turns</option><option value="human">Your turns</option><option value="specialist">Agent turns</option></select>
      <WorkbenchButton variant="subtle" disabled={busy} onClick={refresh}>Refresh</WorkbenchButton>
    </div>
    {active && <div className={styles.execution} role="status"><WorkbenchStatus tone={active.status === "failed" || active.status === "ambiguous" ? "warning" : "neutral"}>{attemptLabels[active.status]}</WorkbenchStatus>
      {active.stop_requested && <p>Stop requested; waiting for the actual outcome.</p>}
      {active.outcome && <p>{active.outcome}</p>}
      {activeRunning && !sameReference(exactReference(active.context.selected_ref), selection) && (selection || active.context.selected_ref) && <p>This attempt remains pinned to its original definition.</p>}
    </div>}
    {error && <p role="alert" className={styles.error}>{error}</p>}
    <div className={styles.turns} tabIndex={0} aria-label="Public conversation turns">
      {!conversation && <p className={styles.emptyDialogue}>Describe what you want to investigate.</p>}
      {conversation && !history && <p role="status">Loading conversation…</p>}
      {visible?.map(({ turn, dispatch, question_status }) => {
        const selected = exactReference(turn.context.selected_ref);
        const staleQuestion = question_status === "stale" || Boolean((selection || selected) && !sameReference(selection, selected));
        const proposals = (turn.context.evidence_refs ?? []).map(exactReference).filter((ref): ref is ExactReference => Boolean(ref?.artifact_type === "component_definition"));
        return <article className={styles.turn} key={turn.turn_id}>
          <header><strong>{roles[turn.role] ?? turn.role.replaceAll("_", " ")}</strong><time dateTime={turn.created_at}>{new Date(turn.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</time></header>
          <p>{turn.text}</p>
          {dispatch && <span className={styles.dispatch}>{dispatchLabels[dispatch.status]}{dispatch.reason ? ` · ${dispatch.reason}` : ""}</span>}
          {proposals.map((ref, index) => <WorkbenchButton key={ref.uri} variant="subtle" onClick={() => reviewDefinition(referenceId(ref))}>Review definition{proposals.length > 1 ? ` ${index + 1}` : ""}</WorkbenchButton>)}
          {turn.question && turn.role !== "human" && <div className={styles.question}>
            <p><strong>Question from {roles[turn.question.owner_role] ?? turn.question.owner_role.replaceAll("_", " ")}</strong></p>
            {question_status === "answered" ? <span>Answered</span> : <>
              {question_status === "open" && !staleQuestion && <p>Needs your input</p>}
              {turn.question.alternatives.map(value => <WorkbenchButton key={value} variant="subtle" disabled={busy || staleQuestion} onClick={() => { setAnswer(turn); setText(value); input.current?.focus(); }}>{value}</WorkbenchButton>)}
              <WorkbenchButton disabled={busy || staleQuestion} onClick={() => { setAnswer(turn); input.current?.focus(); }}>Answer question</WorkbenchButton>
              {staleQuestion && <p>This question concerns a different definition. Reopen that version before answering.</p>}
            </>}
          </div>}
        </article>;
      })}
      {history && visible?.length === 0 && <p>No matching turns on this page.</p>}
    </div>
    {conversation && <div className={styles.historyPaging}>
      <WorkbenchButton disabled={busy || after === 0} onClick={() => setPage(Math.max(0, after - 20))}>Earlier</WorkbenchButton>
      <span>Turns {history?.items[0]?.turn.sequence ?? 0}–{history?.items.at(-1)?.turn.sequence ?? 0}</span>
      <WorkbenchButton disabled={busy || !history?.next_after_sequence} onClick={() => setPage(history!.next_after_sequence)}>Later</WorkbenchButton>
    </div>}
    <form className={styles.composer} onSubmit={event => { event.preventDefault(); void submit(); }}>
      {answer && <div role="status">Answering {roles[answer.question?.owner_role ?? ""] ?? "specialist"}<WorkbenchButton variant="subtle" onClick={() => setAnswer(null)}>Cancel answer</WorkbenchButton></div>}
      {answerStale && <p role="alert">Selection changed. Reopen the question’s definition or cancel this answer.</p>}
      {conversation && !answer && <WorkbenchField label="Intent"><select value={intent} onChange={event => setIntent(event.target.value as typeof intent)} disabled={busy}>
        <option value="propose">Explore an idea</option><option value="explain">Explain this</option><option value="revise">Propose a change</option><option value="execute">Run authorized work</option>
      </select></WorkbenchField>}
      <WorkbenchField label={answer ? "Your answer" : "Message"}><textarea ref={input} value={text} onChange={event => setText(event.target.value)} maxLength={12000} rows={3} disabled={busy} onKeyDown={event => {
        if ((event.ctrlKey || event.metaKey) && event.key === "Enter") { event.preventDefault(); void submit(); }
      }} /></WorkbenchField>
      <div className={styles.composerActions}><WorkbenchButton type="submit" variant="primary" disabled={busy || !text.trim() || answerStale}>{busy ? "Saving…" : answer ? "Send answer" : "Send"}</WorkbenchButton>
        {(activeRunning || latestPending) && <WorkbenchButton disabled={busy || Boolean(active?.stop_requested)} onClick={() => void run(command("stop", "Stop the current research work."))}>Stop</WorkbenchButton>}
      </div>
    </form>
  </section>;
}
