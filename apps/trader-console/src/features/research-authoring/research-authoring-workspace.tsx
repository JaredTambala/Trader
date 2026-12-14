"use client";

import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { Suspense, useState, type ReactNode } from "react";
import { AuthoringWorkspaceFrame } from "../shell/authoring-workspace-frame";
import { WorkbenchButton } from "../workbench/workbench";
import { workspaceHref } from "../shell/workspace-context";
import { ComponentReview } from "./component-review";
import { CheckEvidence } from "./check-evidence";
import { InvestigationEditor } from "./investigation-editor";
import { EngineeringStatus } from "./engineering-status";
import { ConversationPane } from "./conversation-pane";
import { useResearchWorkspace } from "./use-research-workspace";
import { acceptedCurrentMeaning, engineeringStartKey, loadConversation, loadWorking, sameReference, type DefinitionDetail, type Working } from "./client";
import styles from "./research-authoring.module.css";

export type DefinitionWorkspaceContext = {
  detail: DefinitionDetail | null;
  working: Working | null;
  editing: boolean;
  busy: boolean;
  saveDefinition(definition: Record<string, unknown>, rationale: string): Promise<void>;
  cancelEdit(): void;
};
type Props = {
  kind: "signal" | "allocation";
  title: string;
  renderDefinition?: (context: DefinitionWorkspaceContext) => ReactNode;
};

function ResearchSignIn({ title, refresh }: { title: string; refresh(): void }) {
  const [waiting, setWaiting] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  async function signIn() {
    setWaiting(true);
    setProblem(null);
    try {
      // Keep the native /api/ credential challenge, but do not follow its redirect to Connection.
      const response = await fetch("/api/authentication?sign_in=true", {
        credentials: "same-origin", redirect: "manual", cache: "no-store",
      });
      if (response.type === "opaqueredirect" || response.ok) refresh();
      else if (response.status === 401 && response.headers.has("www-authenticate"))
        setProblem("Sign-in was not completed. Try again with your Console account.");
      else setProblem("Sign-in is unavailable. Check Connection or try again.");
    } catch {
      setProblem("Could not complete sign-in. Check your connection and try again.");
    } finally {
      setWaiting(false);
    }
  }
  return <AuthoringWorkspaceFrame title={title} selection={null}>
    <section className={styles.signIn} aria-labelledby="research-sign-in">
      <h2 id="research-sign-in">Sign in to continue</h2>
      <p>Use your Trader Console account. Your research will open here.</p>
      <WorkbenchButton variant="primary" disabled={waiting} onClick={() => void signIn()}>
        {waiting ? "Signing in…" : "Sign in"}
      </WorkbenchButton>
      {problem && <p role="alert">{problem}</p>}
    </section>
  </AuthoringWorkspaceFrame>;
}

function Workspace({ kind, title, renderDefinition }: Props) {
  const state = useResearchWorkspace();
  const attachmentId = useSearchParams().get("attachment_id") ?? undefined;
  const [startError, setStartError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const detail = state.detail ?? null;
  const working = state.working ?? null;
  const editing = Boolean(detail && editingId === detail.item.definition_id);
  const matchingKind = !detail || (kind === "signal" ? detail.item.kind !== "allocation" : detail.item.kind === "allocation");
  const disabled = starting || state.busy || Boolean(state.pending) || !state.loaded || state.unavailable;
  async function saveDefinition(definition: Record<string, unknown>, rationale: string) {
    if (detail && (!working || !sameReference(working.definition_ref, detail.item.definition_ref))) throw new Error("Make this exact version current before editing.");
    const saved = working && detail
      ? await state.run({ kind: "revision", workingId: working.working_id, body: { operation_key: crypto.randomUUID(), expected_revision: working.revision, base_ref: detail.item.definition_ref, rationale, definition } })
      : await state.run({ kind: "create", body: { definition } });
    if (!saved) throw new Error("The definition has not been confirmed saved. Review the workspace message before retrying.");
    setEditingId(null);
  }
  async function startEngineering(repair?: string, retained?: boolean): Promise<boolean> {
    if (!detail || !state.conversation) return false;
    setStartError(null);
    setStarting(true);
    try {
      const [current, conversation] = await Promise.all([
        loadWorking(detail.item.lineage_root_id), loadConversation(state.conversation.conversation_id),
      ]);
      if (!current?.authorization_receipt_id || !acceptedCurrentMeaning(detail, current)) {
        setStartError("The selected revision or permission changed. Refresh and review it before starting Engineering.");
        return false;
      }
      const operationKey = await engineeringStartKey(conversation, current, repair);
      if (!operationKey) { state.refresh(); return false; }
      const started = await state.run({ kind: "conversation", conversationId: conversation.conversation_id, body: {
        operation_key: operationKey, expected_revision: conversation.revision,
        intent: retained ? "check_retained" : "execute", text: retained
          ? "Verify the saved Engineering correction for this revision and run the independent checks without rewriting or adopting it."
          : detail.definition.operation === "bar_signal_v1"
          ? (repair
            ? `Have Strategy Engineering correct failed check ${repair} on this accepted bar signal under the remaining grant. Repair the candidate and rerun its independent bar checks. Stop before adoption.`
            : "Implement the accepted core Trader Signal revision. Follow the reviewed OHLCV rule and window, then run the independent bar checks. Stop before adoption.")
          : repair
          ? `Have Strategy Engineering correct failed check ${repair} for this exact numerical signal under its remaining grant. Read the failed cases. Use full precision for intermediate values, rounding raw and score only for output. Write a new candidate and rerun every independent case. Stop before adoption.`
          : "Have Strategy Engineering implement this exact accepted numerical signal in the local workspace and run its independent checks.",
        context: { selected_ref: detail.item.definition_ref, evidence_refs: [] },
      } });
      if (!started) setStartError("Permission is saved. Check the conversation and retry the Engineering start if it was not queued.");
      return started;
    } catch {
      setStartError("The Engineering start could not be confirmed. Refresh this investigation to inspect its activity and retry.");
      return false;
    } finally {
      setStarting(false);
    }
  }
  if (state.signedOut) return <ResearchSignIn title={title} refresh={state.refresh} />;
  if (!state.loaded && !state.error) return <AuthoringWorkspaceFrame title={title} selection={null}>
    <p className={styles.surface} role="status">Opening research…</p>
  </AuthoringWorkspaceFrame>;
  const selection = {
    ...(state.conversation ? { conversation: { conversationId: state.conversation.conversation_id, title: "Research conversation" } } : {}),
    ...(detail ? { definition: { definitionId: detail.item.definition_id, name: detail.item.name, kind: detail.item.kind } } : {}),
  };
  return <AuthoringWorkspaceFrame title={title} selection={selection}
    actions={<Link className={styles.libraryLink} href={workspaceHref("library", state.context)}>Open Library</Link>}
    conversation={<ConversationPane attachmentId={attachmentId} input={state.composer} key={state.conversation?.conversation_id ?? attachmentId ?? "new"} conversation={state.conversation ?? null}
      originUnavailable={state.loaded && !state.context.conversationId && detail?.item.human === "adopted" && !detail.originating_conversation_id}
      selection={detail?.item.definition_ref ?? null} busy={disabled} refresh={state.refresh} run={state.run} reviewDefinition={definitionId => { setEditingId(null); state.navigate({ definitionId }); }} />}>
    <div className={styles.surface}>
      {startError && <p role="alert">{startError}</p>}
      {state.error && <div role="alert" className={styles.error}><p>{state.error}</p><WorkbenchButton disabled={state.busy} onClick={state.refresh}>Refresh saved state</WorkbenchButton></div>}
      {state.pending && !state.busy && <div className={styles.recovery} role="status"><p>A saved command needs its original receipt. Retrying uses the same request.</p><WorkbenchButton variant="primary" onClick={() => void state.run(state.pending!, true)}>Retry saved command</WorkbenchButton></div>}
      {state.notice && <p className={styles.notice} role="status">{state.notice}</p>}
      {state.loaded && !matchingKind && <p>This definition belongs to {detail!.item.kind === "allocation" ? "capital allocation" : "signal research"}. <Link href={workspaceHref(detail!.item.kind === "allocation" ? "allocation" : "signals", state.context)}>Open its workspace</Link>.</p>}
      {state.loaded && matchingKind && !state.unavailable && <InvestigationEditor key={`${state.conversation?.conversation_id}:${detail?.item.definition_id}`} conversation={state.conversation ?? null} numericalRevision={detail && (detail.independent_numerical_cases || detail.definition.operation === "bar_signal_v1") ? detail.item.definition_id : undefined}
        draft={state.conversation?.editable_workspace && detail?.definition.operation === "numerical_signal_v1" && working
          && sameReference(working.definition_ref, detail.item.definition_ref)
          ? { conversationId: state.conversation.conversation_id, detail, working, saveDefinition, busy: disabled } : undefined}
        detail={detail ?? undefined}
        engineeringAuthorized={Boolean(detail && acceptedCurrentMeaning(detail, working) && working?.authorization_receipt_id)}
        engineeringStatus={detail?.definition.operation === "bar_signal_v1" && state.conversation && working?.authorization_receipt_id
          && !working.adoption_receipt_id && acceptedCurrentMeaning(detail, working)
          && <EngineeringStatus key={working.authorization_receipt_id} conversation={state.conversation}
            working={working} detail={detail} submitting={starting} busy={disabled} start={startEngineering} />}
        review={detail && !editing && <ComponentReview key={detail.item.definition_id} detail={detail} working={working} busy={disabled} run={state.run} startEngineering={state.conversation ? startEngineering : undefined} edit={renderDefinition && detail.definition.operation !== "bar_signal_v1" ? () => setEditingId(detail.item.definition_id) : undefined} evidence={<CheckEvidence detail={detail} />} />}>
        {renderDefinition ? renderDefinition({ detail, working, editing, busy: disabled, saveDefinition, cancelEdit: () => setEditingId(null) })
          : detail ? <section className={styles.meaning}><h2>{detail.item.name}</h2><p>{detail.item.purpose}</p></section>
          : <section className={styles.start}><h2>Start with a research idea</h2><p>Use the conversation to develop {kind === "signal" ? "a signal" : "an allocation method"}. Review the proposed definition here before authorizing its implementation.</p></section>}
      </InvestigationEditor>}
    </div>
  </AuthoringWorkspaceFrame>;
}

/** Domain panes render canonical meaning; this shared surface owns dialogue, review and recovery. */
export function ResearchAuthoringWorkspace(props: Props) {
  return <Suspense fallback={<p role="status">Opening research…</p>}><Workspace {...props} /></Suspense>;
}
