"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useId, useState, type ReactNode } from "react";
import type { Conversation, DefinitionDetail } from "./client";
import { hasSelectedCalculation, SignalDraft, type DraftContext } from "./signal-draft";
import styles from "./research-authoring.module.css";

const paths = {
  review: "M12 6C9 4 5 4 2 5v14c3-1 7-1 10 1 3-2 7-2 10-1V5c-3-1-7-1-10 1Zm0 0v14",
  code: "m7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16",
  draft: "m4 15 12-12 5 5L9 20l-6 1 1-6Zm9-9 5 5",
  saved: "M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3m-4 5v2",
  chevron: "m6 9 6 6 6-6",
  external: "M14 4h6v6m0-6-9 9M10 5H4v15h15v-6",
  reload: "M20 5v6h-6m6 0a8 8 0 1 0-2 7",
};

function Icon({ name }: { name: keyof typeof paths }) {
  return <svg aria-hidden="true" viewBox="0 0 24 24" width="18" height="18"
    fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
    <path d={paths[name]} />
  </svg>;
}

function EditorOptions({ href, reload }: { href: string; reload(): void }) {
  const id = useId();
  return <>
    <button type="button" className={styles.editorMore} aria-label="Editor options" title="Editor options"
      popoverTarget={id}>
      <svg aria-hidden="true" viewBox="0 0 24 24" width="20" height="20" fill="currentColor">
        <circle cx="5" cy="12" r="1.7"/><circle cx="12" cy="12" r="1.7"/><circle cx="19" cy="12" r="1.7"/>
      </svg>
    </button>
    <div id={id} popover="auto" className={styles.editorMenu}>
      <a href={href} target="_blank" rel="noreferrer" onClick={event => event.currentTarget.parentElement?.hidePopover()}>
        <Icon name="external" />Open in new tab
      </a>
      <button type="button" popoverTarget={id} popoverTargetAction="hide" onClick={reload}>
        <Icon name="reload" />Reload editor
      </button>
    </div>
  </>;
}

/** The API selects the conversation's port after ownership checks. The Console opens its isolated native session. */
export function InvestigationEditor({ conversation, children, review, detail, numericalRevision, engineeringAuthorized = false, engineeringStatus, draft }: {
  detail?: DefinitionDetail;
  draft?: DraftContext;
  conversation: (Pick<Conversation, "editor_port"> & Partial<Pick<Conversation, "conversation_id">>) | null;
  children: ReactNode;
  numericalRevision?: string;
  review?: ReactNode;
  engineeringAuthorized?: boolean;
  engineeringStatus?: ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const search = useSearchParams();
  const [revision, setRevision] = useState(0);
  const [folder, setFolder] = useState<string>();
  const [version, setVersion] = useState<"saved" | "draft">();
  if (!conversation && !detail) return <>{children}{review}</>;

  const port = conversation?.editor_port;
  const location = typeof window === "undefined" ? null : window.location;
  const editor = port && location && conversation?.conversation_id ? new URL("/api/investigation-editor", location.origin) : null;
  if (editor && conversation?.conversation_id) {
    editor.searchParams.set("conversation", conversation.conversation_id);
    editor.searchParams.set("folder", "/workspace");
  }
  const editorOrigin = `http://ide-${port}.localhost:${port}`;
  const localEditor = editor && location?.protocol === "http:" && ["127.0.0.1", "localhost"].includes(editor.hostname);
  const opened = Boolean(localEditor && search?.get("view") === "code");
  const editable = localEditor && draft && hasSelectedCalculation(draft.detail);
  const checked = detail?.originating_conversation_id && detail.originating_conversation_id === conversation?.conversation_id
    ? detail.checked_workspace_id : null;
  const adopted = detail?.item.human === "adopted" || !!draft?.working.adoption_receipt_id;
  const engineering = (engineeringAuthorized || !!checked) && !adopted;
  const hasImplementation = adopted || !!detail?.item.implementation_ref;
  const selected = version ?? (engineering || hasImplementation ? "saved" : "draft");
  const showVersion = editable && (opened || version !== undefined);
  const drafting = showVersion && selected === "draft";
  const unmatched = !drafting && !checked && hasImplementation;
  const editorReady = !unmatched && (!drafting || !!folder);
  const directory = drafting && folder ? `/workspace/${folder}`
    : checked && detail ? `/workspace/authored/${detail.item.definition_id}` : undefined;
  const file = drafting ? "definition.py" : `${checked}/candidate/implementation.py`;
  if (directory && editor) {
    editor.searchParams.set("folder", directory);
    editor.searchParams.set("file", file);
  }

  function selectView(code: boolean) {
    if (editable && opened && !code) setVersion(selected);
    const params = new URLSearchParams(search?.toString());
    if (code) params.set("view", "code");
    else params.delete("view");
    const query = params.toString();
    router.replace(query ? `${pathname}?${query}` : pathname, { scroll: false });
  }

  return <>
    <div className={styles.investigationBar}>
      <div className={styles.views} role="group" aria-label="Investigation view">
        <button type="button" aria-pressed={!opened} onClick={() => selectView(false)}>
          <Icon name="review" />Research review
        </button>
        <button type="button" aria-pressed={opened} disabled={!localEditor} onClick={() => selectView(true)}>
          <Icon name="code" />Code workspace
        </button>
      </div>
      {(showVersion || opened) && <div className={styles.editorTools}>
        {showVersion && <label className={styles.versionSelector}>
          <Icon name={selected} />
          <select aria-label="Version" value={selected} disabled={draft.busy} onChange={event => {
            setFolder(undefined);
            setVersion(event.target.value === "draft" ? "draft" : "saved");
          }}>
            <option value="draft">Working draft</option>
            <option value="saved">{engineering ? "Engineering revision" : "Saved version"}</option>
          </select>
          <Icon name="chevron" />
        </label>}
        {opened && editorReady && editor && <EditorOptions href={editor.href} reload={() => setRevision(value => value + 1)} />}
      </div>}
      {engineeringStatus}
    </div>
    {!localEditor && <p className={styles.notice}>{port
      ? "This editor requires a separate port on the local Console."
      : detail && !detail.item.implementation_ref && !adopted ? "This definition has no checked Python implementation yet."
      : "No code workspace is connected to this conversation."}</p>}
    {opened && unmatched && <p role="status">This workspace has no unique file matching the selected implementation. Check the original investigation’s connected folder.</p>}
    {drafting && <SignalDraft context={draft} code={opened} selectFolder={setFolder} />}
    <div hidden={opened || Boolean(drafting)}>{children}</div>
    {!drafting && (!opened || (numericalRevision && !checked && !unmatched && !engineeringAuthorized)) && review}
    {!drafting && <>
    {opened && numericalRevision && !checked && !unmatched && !engineeringAuthorized && <p role="status">Engineering is waiting for permission on this revision. Its source will appear here after you authorize and start it.</p>}
    {opened && numericalRevision && !unmatched && (checked || engineeringAuthorized) && <section aria-label="Selected Engineering revision">
      <details className={styles.replay} open={engineering}>
        <summary>Implementation and test command</summary>
        {checked ? <p>{detail?.item.name} · <code>{directory}/{file}</code></p>
          : <p>Under <code>authored/{numericalRevision}/</code>, open the candidate folder to see <code>implementation.py</code>.</p>}
        <p>Rerun the independent cases in the editor terminal with <code>python /workspace/authored/{numericalRevision}/rerun.py{checked && ` --workspace ${checked}`}</code>.</p>
      </details>
    </section>}
    </>}
    {editorReady && (opened || drafting) && editor && <div hidden={!opened}><iframe key={revision} title="Investigation code workspace" className={styles.editor}
      src={editor.href} allow={`clipboard-read ${editorOrigin}; clipboard-write ${editorOrigin}`} referrerPolicy="no-referrer" /></div>}
  </>;
}
