"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { PdfEditionReader } from "../component-definition/book-reader";
import { loadAttachmentDocument } from "./source-attachments-client";
import { createPortal } from "react-dom";
import { JourneyDialog } from "../shell/journey-dialog";
import { WorkbenchButton, WorkbenchField, WorkbenchStatus } from "../workbench/workbench";
import { attachPdf, importReadiness, listAttachments, readAttachment, retryAttachment, type SourceAttachment } from "./source-attachments-client";
import styles from "./source-attachments.module.css";

type Page = Awaited<ReturnType<typeof listAttachments>>;
type View = { kind: "list" } | { kind: "upload"; replaces?: SourceAttachment } | { kind: "receipt"; id: string };
const pending = (item: SourceAttachment) => item.status === "queued" || item.status === "indexing";
const pagePending = (page: Page) => page.items.some(pending);
const statuses = { queued: "Queued for indexing", indexing: "Indexing", indexed: "Indexed", failed: "Indexing failed" };
const message = (cause: unknown) => cause instanceof Error ? cause.message : "The source request failed.";

function Status({ item }: { item: SourceAttachment }) {
  return <WorkbenchStatus tone={item.status === "failed" ? "danger" : item.status === "indexed" ? "success" : "neutral"}>
    {item.status === "indexed" && !item.is_current ? "Previous edition" : statuses[item.status]}
  </WorkbenchStatus>;
}

/** Poll only pending receipts. Closing the dialog or selecting a new read cancels the old request. */
function useSourceRead<T>(load: (signal: AbortSignal) => Promise<T>, needsUpdate: (value: T) => boolean) {
  const [state, setState] = useState<{ value?: T; error?: string }>({});
  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    async function read() {
      try {
        const value = await load(controller.signal);
        if (controller.signal.aborted) return;
        setState({ value });
        if (needsUpdate(value)) timer = window.setTimeout(read, 2000);
      } catch (cause) {
        if (!controller.signal.aborted) setState({ error: message(cause) });
      }
    }
    void read();
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [load, needsUpdate]);
  return state;
}

const once = () => false;

function ImportConfiguration() {
  const { value, error } = useSourceRead(importReadiness, once);
  if (error) return <p role="alert">Cannot check import settings. Check the Console attachment store before uploading.</p>;
  if (!value) return <p role="status">Checking import settings…</p>;
  return <>
    {!value.originals_writable && <p role="alert">The originals folder is not writable. Check the Console attachment directory.</p>}
    {!value.embeddings_configured && <p role="alert">Indexing needs an embedding provider and model. Configure them on the Console API, then retry the saved edition.</p>}
    {value.originals_writable && value.embeddings_configured &&
      <p>Storage and embedding settings configured. Search requires successful indexing.</p>}
  </>;
}

function Upload({ replaces, done, back }: {
  replaces?: SourceAttachment; done(item: SourceAttachment): void; back(): void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState(replaces?.title ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const operation = useRef("");
  const form = useRef<HTMLFormElement>(null);
  async function upload() {
    if (!file || !title.trim() || saving) return;
    if (file.size === 0 || file.size > 32 * 1024 * 1024) {
      setError("Choose a nonempty PDF of up to 32 MiB."); return;
    }
    if (file.type !== "application/pdf" && !(/\.pdf$/i.test(file.name) && (!file.type || file.type === "application/octet-stream"))) {
      setError("Choose a PDF file."); return;
    }
    operation.current ||= crypto.randomUUID();
    setSaving(true); setError("");
    try {
      const accepted = await attachPdf(file, title.trim(), operation.current, replaces?.attachment_id);
      // Dismissal leaves the server upload intact but detaches it from the draft.
      if (form.current) done(accepted);
    } catch (cause) {
      setError(message(cause));
    } finally { setSaving(false); }
  }
  return <form ref={form} className={styles.form} onSubmit={event => { event.preventDefault(); void upload(); }}>
    <h3>{replaces ? "Replace source edition" : "Attach a PDF"}</h3>
    <p>The PDF stays in your private Library for this research scope. Its text goes to the configured embedding provider for indexing. Saving does not send a question.</p>
    <ImportConfiguration />
    {saving && <p role="status">Closing now leaves the upload running. You can find the saved PDF in your Library.</p>}
    {replaces && <p>The current edition stays available while its replacement indexes.</p>}
    <WorkbenchField label="PDF file (up to 32 MiB)"><input type="file" accept=".pdf,application/pdf" required disabled={saving}
      onChange={event => {
        const next = event.target.files?.[0] ?? null;
        if (next && (!title || title === file?.name.replace(/\.pdf$/i, ""))) setTitle(next.name.replace(/\.pdf$/i, "").slice(0, 300));
        setFile(next); operation.current = ""; setError("");
      }} /></WorkbenchField>
    <WorkbenchField label="Source title"><input value={title} required maxLength={300} disabled={saving}
      onChange={event => { setTitle(event.target.value); operation.current = ""; setError(""); }} /></WorkbenchField>
    {error && <p role="alert">{error}</p>}
    <div className={styles.actions}>
      <WorkbenchButton type="submit" variant="primary" disabled={saving || !file || !title.trim()}>{saving ? "Uploading…" : replaces ? "Submit replacement" : "Upload PDF"}</WorkbenchButton>
      <WorkbenchButton disabled={saving} onClick={back}>Cancel</WorkbenchButton>
    </div>
  </form>;
}

type Choice = (item: SourceAttachment) => void;

function Receipt({ id, replace, back, reload, choose, library }: {
  choose?: Choice; library: boolean;
  id: string; replace(item: SourceAttachment): void; back(): void; reload(): void;
}) {
  const load = useCallback((signal: AbortSignal) => readAttachment(id, signal), [id]);
  const { value, error } = useSourceRead(load, pending);
  const [reading, setReading] = useState(false);
  const opener = useRef<HTMLButtonElement | null>(null);
  const readError = useRef<HTMLDivElement>(null);
  const showReader = reading && Boolean(value);
  useEffect(() => {
    if (!showReader && opener.current) (opener.current.isConnected ? opener.current : readError.current)?.focus();
  }, [showReader]);
  const edition = value?.content_sha256;
  const document = useCallback((signal: AbortSignal) => loadAttachmentDocument(id, edition!, signal), [id, edition]);
  const [retrying, setRetrying] = useState(false);
  const [failure, setFailure] = useState("");
  async function retry() {
    setRetrying(true); setFailure("");
    try { await retryAttachment(id); reload(); }
    catch (cause) { setFailure(message(cause)); }
    finally { setRetrying(false); }
  }
  return <>
    {showReader && value && <PdfEditionReader title={value.title} start={value.pages_without_text?.[0] ?? 1}
    startLabel="Starting page" load={document} back={() => setReading(false)} />}
    <section className={styles.receipt} hidden={showReader}>
    <WorkbenchButton variant="subtle" onClick={back}>Back to saved sources</WorkbenchButton>
    {error ? <div role="alert" tabIndex={-1} ref={readError}><p>{error}</p><WorkbenchButton onClick={reload}>Refresh source</WorkbenchButton></div>
      : !value ? <p role="status">Loading source…</p> : <>
      <h3>{value.title}</h3>
      <p role="status"><Status item={value} /></p>
      {value.status === "indexed" && value.is_current && value.source_id &&
        <p>This edition is indexed for source searches. Open the original to inspect the text and page coverage.</p>}
      {value.failure_message && <p>{value.failure_message}</p>}
      {value.status === "indexed" && (value.pages_without_text == null
        ? <p>Page-level text extraction could not be verified for this edition.</p>
        : value.pages_without_text.length > 0 && <p>PDF pages with no extractable text: {value.pages_without_text.join(", ")}.</p>)}
      {value.status === "indexed" && value.source_id && (library
        ? <a href={`/signals?attachment_id=${encodeURIComponent(value.attachment_id)}`}>Ask about this document</a>
        : choose && <WorkbenchButton variant="primary" onClick={() => choose(value)}>Use this edition</WorkbenchButton>)}
      <WorkbenchButton onClick={event => { opener.current = event.currentTarget; setReading(true); }}>Open original PDF</WorkbenchButton>
      <dl className={styles.identity}><dt>Attachment ID</dt><dd>{value.attachment_id}</dd>
        <dt>Edition SHA-256</dt><dd>{value.content_sha256}</dd>
        {value.source_id && <><dt>Indexed source ID</dt><dd>{value.source_id}</dd></>}
      </dl>
      {value.status !== "indexed" && <WorkbenchButton disabled={retrying} onClick={() => void retry()}>
        {retrying ? "Retrying…" : pending(value) ? "Resume interrupted indexing" : "Retry indexing"}
      </WorkbenchButton>}
      {value.status === "indexed" && value.is_current && <WorkbenchButton onClick={() => replace(value)}>Replace edition</WorkbenchButton>}
      {failure && <p role="alert">{failure}</p>}
    </>}
  </section></>;
}

function SavedSources({ query, offset, previous, next, open, reload }: {
  query: string; offset: number; previous(): void; next(offset: number): void; open(id: string): void; reload(): void;
}) {
  const load = useCallback((signal: AbortSignal) => listAttachments(query, offset, signal), [query, offset]);
  const { value, error } = useSourceRead(load, pagePending);
  if (error) return <div role="alert"><p>{error}</p><WorkbenchButton onClick={reload}>Refresh sources</WorkbenchButton></div>;
  if (!value) return <p role="status">Loading saved sources…</p>;
  return <>
    {!value.items.length && <p role="status">{query ? "No sources match this title." : "No saved sources."}</p>}
    <ul className={styles.sources}>{value.items.map(item => <li key={item.attachment_id}>
      <div><WorkbenchButton variant="subtle" onClick={() => open(item.attachment_id)}>{item.title}</WorkbenchButton>
        <small>Edition {item.content_sha256.slice(0, 12)}</small></div>
      <Status item={item} />
    </li>)}</ul>
    {(offset > 0 || value.next_offset != null) && <div className={styles.actions}>
      <WorkbenchButton disabled={offset === 0} onClick={previous}>Previous sources</WorkbenchButton>
      <WorkbenchButton disabled={value.next_offset == null} onClick={() => { if (value.next_offset != null) next(value.next_offset); }}>Next sources</WorkbenchButton>
    </div>}
  </>;
}

function Sources({ initial, library, choose }: { initial: View; library: boolean; choose?: Choice }) {
  const [view, setView] = useState<View>(initial);
  const [text, setText] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const reload = () => setRevision(value => value + 1);
  const open = (id: string) => setView({ kind: "receipt", id });
  const back = () => setView({ kind: "list" });
  if (view.kind === "receipt") return <Receipt library={library} choose={choose} key={view.id + revision} id={view.id} reload={reload} back={back}
    replace={replaces => setView({ kind: "upload", replaces })} />;
  if (view.kind === "upload") return <Upload replaces={view.replaces} done={item => choose ? choose(item) : open(item.attachment_id)} back={() => view.replaces ? open(view.replaces.attachment_id) : back()} />;
  return <section className={styles.saved}>
    <div className={styles.heading}><h3>Saved sources</h3><WorkbenchButton onClick={() => setView({ kind: "upload" })}>Attach a PDF</WorkbenchButton></div>
    <form className={styles.search} onSubmit={event => { event.preventDefault(); setQuery(text.trim()); setOffset(0); reload(); }}>
      <WorkbenchField label="Search by title"><input type="search" value={text} onChange={event => setText(event.target.value)} /></WorkbenchField>
      <WorkbenchButton type="submit">Search sources</WorkbenchButton>
    </form>
    <SavedSources key={JSON.stringify([query, offset, revision])} query={query} offset={offset} previous={() => setOffset(Math.max(0, offset - 10))}
      next={setOffset} open={open} reload={reload} />
  </section>;
}

export function SourceAttachments({ library = false, choose, disabled }: {
  library?: boolean; choose?: Choice; disabled?: boolean;
}) {
  const [initial, setInitial] = useState<View | null>(null);
  const title = library ? "Library sources" : "Source attachments";
  return <>
    {(library || choose) && <WorkbenchButton disabled={disabled} aria-haspopup="dialog" onClick={() => setInitial({ kind: "upload" })}>Add document</WorkbenchButton>}
    <WorkbenchButton disabled={disabled} variant="subtle" aria-haspopup="dialog" onClick={() => setInitial({ kind: "list" })}>{choose ? "Choose from Library" : title}</WorkbenchButton>
    {initial && createPortal(<JourneyDialog open title={title} onClose={() => setInitial(null)}>
      <div onSubmit={event => event.stopPropagation()}>
        <Sources initial={initial} library={library} choose={choose && (item => { setInitial(null); choose(item); })} />
      </div>
    </JourneyDialog>, document.body)}
  </>;
}
