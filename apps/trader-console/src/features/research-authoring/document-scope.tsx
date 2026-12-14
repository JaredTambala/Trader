"use client";

import { useCallback, useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { PdfEditionReader } from "../component-definition/book-reader";
import { JourneyDialog } from "../shell/journey-dialog";
import { WorkbenchButton } from "../workbench/workbench";
import type { Conversation, Schema } from "./client";
import { SourceAttachments } from "./source-attachments";
import { findEdition, loadAttachmentDocument, readAttachment, retryAttachment, type SourceAttachment } from "./source-attachments-client";
import styles from "./research-authoring.module.css";

type Pin = Schema["DocumentEdition"];
type Target = { attachment: string } | { pin: Pin };

function matches(target: Target, item: SourceAttachment) {
  return "attachment" in target ? target.attachment === item.attachment_id
    : target.pin.source_id === item.source_id && target.pin.content_sha256 === item.content_sha256;
}

function useReceipt(target: Target) {
  const [item, setItem] = useState<SourceAttachment>();
  const [error, setError] = useState("");
  const [retrying, setRetrying] = useState(false);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let timer: number | undefined;
    async function read() {
      try {
        const value = "pin" in target ? await findEdition(target.pin, signal) : await readAttachment(target.attachment, signal);
        if (signal.aborted) return;
        if (value.status === "indexed") setError("");
        setItem(value);
        if (value.status === "queued" || value.status === "indexing") timer = window.setTimeout(read, 1500);
      } catch (cause) {
        if (!signal.aborted) setError(cause instanceof Error ? cause.message : "Document unavailable.");
      }
    }
    void read();
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [target, revision]);
  async function retry() {
    setError("");
    setRetrying(true);
    try {
      if (item && item.status !== "indexed") await retryAttachment(item.attachment_id);
      setRevision(value => value + 1);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not retry indexing.");
    } finally { setRetrying(false); }
  }
  return { item, error, retry, retrying };
}

/** Keep draft choices independent of polling and of any earlier citations. */
export function useDocumentScope(conversation: Conversation | null, attachmentId?: string) {
  const [items, setItems] = useState<Target[]>(() => !conversation && attachmentId
    ? [{ attachment: attachmentId }] : (conversation?.context.document_editions ?? []).map(pin => ({ pin })));
  const [resolved, setResolved] = useState<Map<Target, SourceAttachment>>(new Map());
  const resolve = useCallback((target: Target, value: SourceAttachment) => {
    setResolved(current => new Map(current).set(target, value));
  }, []);
  const pins = items.flatMap(target => {
    const item = resolved.get(target);
    return item?.status === "indexed" && item.source_id
      ? [{ source_id: item.source_id, content_sha256: item.content_sha256 }] : [];
  });
  function choose(item: SourceAttachment) {
    setItems(current => current.some(target => matches(target, item)) ? current : [...current, { attachment: item.attachment_id }]);
  }
  function remove(target: Target) {
    setItems(current => current.filter(value => value !== target));
    setResolved(current => { const next = new Map(current); next.delete(target); return next; });
  }
  return { items, resolve, choose, remove, pins, ready: pins.length === items.length };
}

type Scope = ReturnType<typeof useDocumentScope>;

function Selected({ target, scope, busy }: { target: Target; scope: Scope; busy: boolean }) {
  const { item, error, retry, retrying } = useReceipt(target);
  const { resolve } = scope;
  useEffect(() => {
    if (item?.status === "indexed" && item.source_id) resolve(target, item);
  }, [item, resolve, target]);
  const title = item?.title ?? ("pin" in target ? target.pin.source_id : "PDF");
  return <li>
    <span>{title}{item && <> · {item.content_sha256.slice(0, 12)}</>}</span>
    <span role="status">{error || (item?.status === "failed" ? item.failure_message || "Indexing failed"
      : item?.status === "indexed" ? item.is_current ? "Indexed" : "Indexed · previous edition"
      : item ? "Indexing…" : "Opening…")}</span>
    {(error || (item && item.status !== "indexed")) && <WorkbenchButton disabled={busy || retrying} onClick={() => void retry()}>
      {retrying ? "Retrying…" : !item ? "Try again" : item.status === "failed" ? "Retry indexing" : "Resume interrupted indexing"}
    </WorkbenchButton>}
    <WorkbenchButton disabled={busy} variant="subtle" onClick={() => scope.remove(target)}>Remove {title}</WorkbenchButton>
  </li>;
}

export function DocumentScope({ scope, exploring, activate, busy }: {
  scope: Scope; exploring: boolean; activate(): void; busy: boolean;
}) {
  return <div className={styles.documentScope}>
    <div className={styles.composerActions}>
      <SourceAttachments disabled={busy || scope.items.length >= 16} choose={item => { scope.choose(item); activate(); }} />
    </div>
    {scope.items.length > 0 ? <>
      <small>{exploring ? "Search only these editions. Removing one keeps it in your Library." :
        "These editions apply only to Explore books."}</small>
      <ul aria-label="Selected documents">{scope.items.map(target =>
        <Selected key={"pin" in target ? target.pin.source_id : target.attachment} target={target} scope={scope} busy={busy} />)}</ul>
    </> : exploring && <small>No document selected. Search all available sources.</small>}
  </div>;
}

/** Resolve the citation itself, even when the current draft targets another edition. */
export function Reading({ link }: { link: Schema["BookLink"] }) {
  const [open, setOpen] = useState(false);
  const { source_id, file_sha256, title, page } = link;
  const load = useCallback(async (signal: AbortSignal) => {
    const item = await findEdition({ source_id, content_sha256: file_sha256 }, signal);
    return loadAttachmentDocument(item.attachment_id, file_sha256, signal);
  }, [source_id, file_sha256]);
  return <>
    <WorkbenchButton variant="subtle" aria-haspopup="dialog" onClick={() => setOpen(true)}>{title} · PDF page {page}</WorkbenchButton>
    {open && createPortal(<JourneyDialog open title="Cited document" onClose={() => setOpen(false)}>
      <PdfEditionReader title={title} start={page} startLabel="Cited page" load={load} back={() => setOpen(false)} />
    </JourneyDialog>, document.body)}
  </>;
}
