"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { loadAuthentication } from "../connection/client";
import { useWorkspaceContext } from "../shell/console-shell";
import { contextSearch } from "../shell/workspace-context";
import { executeCommand, loadConversation, loadDefinition, loadWorking, referenceId, ResearchRequestError, type Conversation, type DefinitionDetail, type ResearchCommand, type Working } from "./client";
import { recoveryKey, restoreCommand, retainCommand } from "./recovery";

type Loaded = { key: string; recovery: string; detail: DefinitionDetail | null; working: Working | null; conversation: Conversation | null };

/** One exact URL selection, authenticated read boundary and recoverable command lane. */
export function useResearchWorkspace() {
  const context = useWorkspaceContext();
  const router = useRouter();
  const pathname = usePathname();
  const key = `${context.definitionId ?? ""}:${context.conversationId ?? ""}`;
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [signedOut, setSignedOut] = useState(false);
  const [readError, setReadError] = useState<string | null>(null);
  const [pending, setPending] = useState<ResearchCommand | null>(null);
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const [notice, setNotice] = useState<string | null>(null);
  const inFlight = useRef(false);
  const composer = useRef<HTMLTextAreaElement>(null);
  const focusAfterSend = useRef<string | null>(null);
  const definitionId = context.definitionId;
  const conversationId = context.conversationId;
  const refresh = useCallback(() => setRevision(value => value + 1), []);

  useEffect(() => {
    let live = true;
    const controller = new AbortController();
    async function read() {
      try {
        const authentication = await loadAuthentication(controller.signal);
        if (!live) return;
        if (!authentication.authenticated || !authentication.principal_id || !authentication.scope_id) {
          setLoaded(null);
          setPending(null);
          setNotice(null);
          setReadError(null);
          setError(null);
          setSignedOut(true);
          return;
        }
        setSignedOut(false);
        const recovery = recoveryKey(authentication.principal_id, authentication.scope_id);
        const [detail, conversation] = await Promise.all([
          definitionId ? loadDefinition(definitionId, controller.signal) : null,
          conversationId ? loadConversation(conversationId, controller.signal) : null,
        ]);
        const working = detail ? await loadWorking(detail.item.lineage_root_id, controller.signal) : null;
        if (live) {
          setLoaded({ key, recovery, detail, working, conversation });
          setPending(restoreCommand(recovery));
          setReadError(null);
        }
      } catch (cause) {
        if (live) setReadError(cause instanceof Error ? cause.message : "Research is unavailable.");
      }
    }
    void read();
    return () => { live = false; controller.abort(); };
  }, [key, definitionId, conversationId, revision]);

  useEffect(() => {
    if (!conversationId) return;
    const timer = window.setInterval(() => { if (!inFlight.current && document.visibilityState === "visible") refresh(); }, 5000);
    return () => window.clearInterval(timer);
  }, [conversationId, refresh]);

  const current = loaded?.key === key ? loaded : null;
  const origin = current?.detail?.originating_conversation_id;
  useEffect(() => {
    if (conversationId || !definitionId || !origin) return;
    const params = new URLSearchParams(window.location.search);
    if (params.get("definition_id") !== definitionId || params.has("conversation_id")) return;
    params.set("conversation_id", origin);
    router.replace(pathname + "?" + params.toString() + window.location.hash, { scroll: false });
  }, [conversationId, definitionId, origin, pathname, router]);

  useEffect(() => {
    if (conversationId && current?.conversation?.conversation_id === conversationId
        && focusAfterSend.current === conversationId && composer.current && !composer.current.disabled) {
      composer.current.focus();
      focusAfterSend.current = null;
    }
  });

  function navigate(selection: { definitionId?: string; conversationId?: string }) {
    if ((selection.definitionId ?? context.definitionId) === context.definitionId &&
        (selection.conversationId ?? context.conversationId) === context.conversationId) return;
    router.replace(`${pathname}${contextSearch({ ...context, ...selection })}`, { scroll: false });
  }

  async function run(command: ResearchCommand, replay = false): Promise<boolean> {
    if (!current || readError || inFlight.current || (pending && !replay)) return false;
    inFlight.current = true;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      retainCommand(current.recovery, command);
    } catch {
      inFlight.current = false;
      setBusy(false);
      setError("This browser could not retain the command for recovery. Enable session storage, then try again.");
      return false;
    }
    setPending(command);
    try {
      const response = await executeCommand(command);
      sessionStorage.removeItem(current.recovery);
      setPending(null);
      if (response.kind === "conversation") {
        const engineering = command.kind === "conversation" && command.body.operation_key.startsWith("implement-");
        if (!engineering && command.kind === "conversation" && command.body.intent !== "stop") {
          focusAfterSend.current = response.value.conversation.conversation_id;
        }
        setLoaded(previous => previous && ({ ...previous, conversation: response.value.conversation }));
        navigate({ conversationId: response.value.conversation.conversation_id });
        setNotice(engineering ? null : command.kind === "conversation" && command.body.intent === "stop" ? "Stop requested. The retained execution status will show its outcome." : "Turn saved. Execution status is shown in the conversation.");
      } else {
        setLoaded(previous => previous && ({ ...previous, working: response.value }));
        navigate({ definitionId: referenceId(response.value.definition_ref) });
        setNotice(command.kind === "check" ? "Definition check retained. Review its result below." : "Decision saved.");
      }
      refresh();
      return true;
    } catch (cause) {
      const definite = cause instanceof ResearchRequestError && cause.status !== undefined && cause.status >= 400 && cause.status < 500;
      if (definite) {
        sessionStorage.removeItem(current.recovery);
        setPending(null);
        refresh();
      }
      setError(definite && cause instanceof Error ? cause.message : "The reply was lost or unavailable. The outcome is uncertain; retry the saved command to recover its original receipt.");
      return false;
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  return { context, composer, signedOut, ...current, loaded: Boolean(current), unavailable: Boolean(readError), error: error ?? readError, notice, pending, busy, refresh, run, navigate };
}
