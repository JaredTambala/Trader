"use client";

import { useEffect, useState, type RefObject } from "react";
import { TurnFormalReport } from "./turn-formal-report";
import { AgentActivity, roles } from "./agent-activity";
import { ChildPicker } from "../component-definition/child-picker";
import { DocumentScope, Reading, useDocumentScope } from "./document-scope";
import { SourceAttachments } from "./source-attachments";
import { WorkbenchButton, WorkbenchField, WorkbenchStatus } from "../workbench/workbench";
import { exactReference, loadHistory, referenceId, sameReference, type Conversation, type ExactReference, type History, type ResearchCommand, type Schema } from "./client";
import styles from "./research-authoring.module.css";

const dispatchLabels: Record<string, string> = { ready: "Saved · awaiting dispatch", queued: "Queued", dispatched: "Dispatched", cancelled: "Cancelled", stale: "Superseded before execution" };
const attemptLabels: Record<string, string> = { reserved: "Execution reserved", running: "Research in progress", succeeded: "Completed", failed: "Failed", cancelled: "Cancelled", ambiguous: "Outcome uncertain · recovery required" };

export function ConversationPane({ attachmentId, input, conversation, originUnavailable, selection, busy, refresh, run, reviewDefinition }: {
  attachmentId?: string; originUnavailable?: boolean;
  input: RefObject<HTMLTextAreaElement | null>; conversation: Conversation | null; selection: ExactReference | null; busy: boolean; refresh(): void;
  run(command: ResearchCommand): Promise<boolean>; reviewDefinition(id: string): void;
}) {
  const [history, setHistory] = useState<History | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState<number | null>(null);
  const [text, setText] = useState("");
  const [ingredients, setIngredients] = useState<{ reference: ExactReference; name: string }[]>([]);
  const [choosingIngredients, setChoosingIngredients] = useState(false);
  const documents = useDocumentScope(conversation, attachmentId);
  const [intent, setIntent] = useState<Schema["PublicIntent"]>(documents.items.length ? "explore" : "propose");

  const availableIntent = conversation || intent === "explore" ? intent : "propose";
  const [answer, setAnswer] = useState<Schema["PublicTurn"] | null>(null);
  const [revisionSource, setRevisionSource] = useState<{
    definition: ExactReference; report: ExactReference; turnId: string; revision: number;
  } | null>(null);
  const exploring = intent === "explore" && !answer && !revisionSource;
  const documentBlocked = exploring && !documents.ready;
  const [filter, setFilter] = useState("all");
  const after = page ?? Math.max(0, (conversation?.snapshot.last_turn_sequence ?? 0) - 20);
  const conversationId = conversation?.conversation_id;
  const revision = conversation?.revision;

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
    const source = nextIntent === "revise" ? revisionSource : null;
    return { kind: "conversation", conversationId: conversationId ?? null, body: {
      operation_key: crypto.randomUUID(), expected_revision: conversation?.revision ?? 0, intent: nextIntent, text: message,
      context: { selected_ref: source?.definition ?? (question ? exactReference(answer?.context.selected_ref) : selection),
        ...(nextIntent === "explore" ? { document_editions: documents.pins } : {}),
        ...(source ? { result_turn_id: source.turnId } : {}),
        evidence_refs: (question ? answer?.context.evidence_refs ?? []
          : ["stop", "defer", "decline"].includes(nextIntent) ? conversation?.context.evidence_refs ?? []
          : source ? [source.report] : ingredients.map(item => item.reference)).map(value => {
            const reference = exactReference(value);
            if (!reference) throw new Error("The saved context contains an invalid reference. Refresh before continuing.");
            return reference;
          }) },
      ...(question ? { question } : {}),
    } };
  }
  const revisionStale = Boolean(revisionSource && revisionSource.revision !== revision);
  async function submit() {
    if (!text.trim() || busy || revisionStale || documentBlocked || answerStale) return;
    try {
      if (await run(command(revisionSource ? "revise" : answer ? "answer" : availableIntent, text.trim()))) {
        if (intent === "defer" || intent === "decline") setIntent("explore");
        setText(""); setAnswer(null); setRevisionSource(null); setPage(null); setIngredients([]); setChoosingIngredients(false);
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The message could not be saved.");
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
      <SourceAttachments />
      <WorkbenchButton variant="subtle" disabled={busy} onClick={refresh}>Refresh</WorkbenchButton>
    </div>
    {conversation && !active && <p className={styles.dispatch}>No agent running</p>}
    {active && <div className={styles.execution} role="status"><WorkbenchStatus tone={active.status === "failed" || active.status === "ambiguous" ? "warning" : "neutral"}>{attemptLabels[active.status]}</WorkbenchStatus>
      {conversation && <AgentActivity conversation={conversation} />}
      {active.stop_requested && <p>Stop requested; waiting for the actual outcome.</p>}
      {active.outcome && <p>{active.outcome}</p>}
      {activeRunning && !sameReference(exactReference(active.context.selected_ref), selection) && (selection || active.context.selected_ref) && <p>This attempt remains pinned to its original definition.</p>}
    </div>}
    {error && <p role="alert" className={styles.error}>{error}</p>}
    <div className={styles.turns} tabIndex={0} aria-label="Public conversation turns">
      {!conversation && <p className={styles.emptyDialogue}>{originUnavailable
        ? "The saved evidence does not identify an authoring conversation you can reopen for this adopted version. Send a message to start a new conversation."
        : "Describe what you want to investigate."}</p>}
      {conversation && !history && <p role="status">Loading conversation…</p>}
      {visible?.map(({ turn, dispatch, question_status }) => {
        const selected = exactReference(turn.context.selected_ref);
        const staleQuestion = question_status === "stale" || Boolean((selection || selected) && !sameReference(selection, selected));
        const evidence = (turn.context.evidence_refs ?? []).map(exactReference).filter((ref): ref is ExactReference => ref !== null);
        const proposals = evidence.filter(ref => ref.artifact_type === "component_definition");
        const reports = evidence.filter(ref => ref.artifact_type === "component_formal_report");
        return <article className={styles.turn} key={turn.turn_id}>
          <header><strong>{roles[turn.role] ?? turn.role.replaceAll("_", " ")}</strong><time dateTime={turn.created_at}>{new Date(turn.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</time></header>
          <p>{turn.text}</p>
          {turn.book_links?.length ? <ul aria-label="Verified readings">
            {turn.book_links.map(link => <li key={link.source_id + ":" + link.generation_sha256 + ":" + link.page}>
              <Reading link={link} />
            </li>)}
          </ul> : null}
          {turn.intent === "defer" && <span className={styles.dispatch}>Deferred by you</span>}
          {turn.intent === "decline" && <span className={styles.dispatch}>Declined by you</span>}
          {dispatch && <span className={styles.dispatch}>{dispatchLabels[dispatch.status]}{dispatch.reason ? ` · ${dispatch.reason}` : ""}</span>}
          {proposals.map((ref, index) => <WorkbenchButton key={`${ref.uri}:${index}`} variant="subtle" onClick={() => reviewDefinition(referenceId(ref))}>Review definition{proposals.length > 1 ? ` ${index + 1}` : ""}</WorkbenchButton>)}
          {reports.map(ref => <TurnFormalReport key={ref.uri + String(ref.metadata?.payload_sha256)} reference={ref}
            disabled={busy || Boolean(activeRunning || answer || ingredients.length)}
            onRevise={turn.role === "quant_methods_agent" && turn.delegation_id && conversation ? definition => {
              const matched = proposals.find(proposal => sameReference(proposal, definition));
              if (!matched) {
                setError("The report does not match this turn’s definition. Refresh the conversation.");
                return;
              }
              setRevisionSource({ definition: matched, report: ref, turnId: turn.turn_id, revision: conversation.revision });
              input.current?.focus();
            } : undefined} />)}
          {turn.question && turn.role !== "human" && <div className={styles.question}>
            <p><strong>Question from {roles[turn.question.owner_role] ?? turn.question.owner_role.replaceAll("_", " ")}</strong></p>
            {question_status === "answered" ? <span>Answered</span> : <>
              {question_status === "open" && !staleQuestion && <p>Needs your input</p>}
              {turn.question.alternatives.map(value => <WorkbenchButton key={value} variant="subtle" disabled={busy || staleQuestion || Boolean(revisionSource)} onClick={() => { setAnswer(turn); setText(value); input.current?.focus(); }}>{value}</WorkbenchButton>)}
              <WorkbenchButton disabled={busy || staleQuestion || Boolean(revisionSource)} onClick={() => { setAnswer(turn); input.current?.focus(); }}>Answer question</WorkbenchButton>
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
      {revisionSource && <div role="status">
        Revising {referenceId(revisionSource.definition)} using report {referenceId(revisionSource.report)}.
        <WorkbenchButton variant="subtle" disabled={busy} onClick={() => setRevisionSource(null)}>Cancel revision</WorkbenchButton>
      </div>}
      {revisionStale && <p role="alert">The conversation changed. Select the report again before sending.</p>}
      {!answer && !revisionSource && <WorkbenchField label="Intent"><select value={availableIntent} onChange={event => setIntent(event.target.value as Schema["PublicIntent"])} disabled={busy}>
        <option value="propose">Propose a definition</option>
        <option value="explore">Explore books</option>
        {conversation && <>
          <option value="defer">Defer the current idea</option><option value="decline">Decline the current idea</option>
          <option value="explain">Explain this</option><option value="revise">Propose a change</option><option value="execute">Run authorized work</option>
          {selection && <option value="check_retained">Check saved candidate</option>}
        </>}
      </select></WorkbenchField>}
      {!answer && !revisionSource && <>
        {ingredients.length > 0 && <ol className={styles.ingredients} aria-label="Selected signal ingredients">{ingredients.map((item, index) =>
          <li key={item.reference.uri}><span>{item.name}</span><WorkbenchButton variant="subtle" disabled={busy} onClick={() => setIngredients(values => values.filter((_, position) => position !== index))}>Remove {item.name}</WorkbenchButton></li>
        )}</ol>}
        <WorkbenchButton disabled={busy} onClick={() => setChoosingIngredients(value => !value)}>{choosingIngredients ? "Close signal picker" : "Add signal ingredient"}</WorkbenchButton>
        {choosingIngredients && <ChildPicker selected={ingredients.map(item => item.reference)} disabled={busy} add={(reference, name) => {
          setIngredients(values => values.length >= 32 || values.some(item => sameReference(item.reference, reference)) ? values : [...values, { reference, name }]);
        }} />}
      </>}
      {!answer && !revisionSource && <DocumentScope scope={documents} busy={busy} exploring={exploring}
        activate={() => { setIntent("explore"); input.current?.focus(); }} />}
      <WorkbenchField label={revisionSource ? "Revision instructions" : answer ? "Your answer" : "Message"}><textarea ref={input} value={text} onChange={event => setText(event.target.value)} maxLength={12000} rows={3} disabled={busy} onKeyDown={event => {
        if ((event.ctrlKey || event.metaKey) && event.key === "Enter") { event.preventDefault(); void submit(); }
      }} /></WorkbenchField>
      <div className={styles.composerActions}><WorkbenchButton type="submit" variant="primary" disabled={busy || !text.trim() || documentBlocked || answerStale || revisionStale}>{busy ? "Saving…" : revisionSource ? "Send revision request" : answer ? "Send answer" : "Send"}</WorkbenchButton>
        {(activeRunning || latestPending) && <WorkbenchButton disabled={busy || Boolean(active?.stop_requested)} onClick={() => void run(command("stop", "Stop the current research work."))}>Stop</WorkbenchButton>}
      </div>
    </form>
  </section>;
}
