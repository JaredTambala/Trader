"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useId, useState, type ReactNode } from "react";
import type { Conversation } from "./client";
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

/** The API selects the conversation's port after ownership checks. The editor handles its own login. */
export function InvestigationEditor({ conversation, children, review, numericalRevision, engineeringAuthorized = false, engineeringStatus, draft }: {
  draft?: DraftContext;
  conversation: Pick<Conversation, "editor_port"> | null;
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
  if (!conversation) return <>{children}{review}</>;

  const port = conversation.editor_port;
  const location = typeof window === "undefined" ? null : window.location;
  const editor = port && location ? new URL(`${location.protocol}//${location.hostname}:${port}/?folder=/workspace`) : null;
  const localEditor = editor && ["127.0.0.1", "localhost"].includes(editor.hostname) && editor.origin !== location?.origin;
  const opened = Boolean(localEditor && search?.get("view") === "code");
  const editable = localEditor && draft && hasSelectedCalculation(draft.detail);
  const engineering = engineeringAuthorized && !draft?.working.adoption_receipt_id;
  const selected = version ?? (engineering ? "saved" : "draft");
  const showVersion = editable && (opened || version !== undefined);
  const drafting = showVersion && selected === "draft";
  const editorReady = !drafting || folder !== undefined;
  if (drafting && folder && editor) editor.searchParams.set("folder", "/workspace/" + folder);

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
      : "No code workspace is connected to this conversation."}</p>}
    {drafting && <SignalDraft context={draft} code={opened} selectFolder={setFolder} />}
    <div hidden={opened || Boolean(drafting)}>{children}</div>
    {!drafting && (!opened || (numericalRevision && !engineeringAuthorized)) && review}
    {!drafting && <>
    {opened && numericalRevision && !engineeringAuthorized && <p role="status">Engineering is waiting for permission on this revision. Its source will appear here after you authorize and start it.</p>}
    {opened && numericalRevision && engineeringAuthorized && <section aria-label="Selected Engineering revision">
      <details className={styles.replay} open={engineering}>
        <summary>Implementation and test command</summary>
        <p>Under <code>authored/{numericalRevision}/</code>, open the candidate folder to see <code>implementation.py</code>.</p>
        <p>Rerun the independent cases in the editor terminal with <code>python /workspace/authored/{numericalRevision}/rerun.py</code>.</p>
      </details>
    </section>}
    </>}
    {editorReady && (opened || drafting) && editor && <div hidden={!opened}><iframe key={revision} title="Investigation code workspace" className={styles.editor}
      src={editor.href} allow={`clipboard-read ${editor.origin}; clipboard-write ${editor.origin}`} referrerPolicy="no-referrer" /></div>}
  </>;
}
