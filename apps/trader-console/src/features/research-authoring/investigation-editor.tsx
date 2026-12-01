"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState, type ReactNode } from "react";
import { WorkbenchButton } from "../workbench/workbench";
import type { Conversation } from "./client";
import styles from "./research-authoring.module.css";

/** The API selects the conversation's port after ownership checks. The editor handles its own login. */
export function InvestigationEditor({ conversation, children }: {
  conversation: Pick<Conversation, "editor_port"> | null;
  children: ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const search = useSearchParams();
  const [revision, setRevision] = useState(0);
  if (!conversation) return children;

  const port = conversation.editor_port;
  const location = typeof window === "undefined" ? null : window.location;
  const editor = port && location ? new URL(`${location.protocol}//${location.hostname}:${port}/?folder=/workspace`) : null;
  const localEditor = editor && ["127.0.0.1", "localhost"].includes(editor.hostname) && editor.origin !== location?.origin;
  const opened = Boolean(localEditor && search?.get("view") === "code");

  function selectView(code: boolean) {
    const params = new URLSearchParams(search?.toString());
    if (code) params.set("view", "code");
    else params.delete("view");
    const query = params.toString();
    router.replace(query ? `${pathname}?${query}` : pathname, { scroll: false });
  }

  return <>
    <div className={styles.editorActions} role="group" aria-label="Investigation view">
      <WorkbenchButton aria-pressed={!opened} onClick={() => selectView(false)}>Research review</WorkbenchButton>
      <WorkbenchButton aria-pressed={opened} disabled={!localEditor} onClick={() => selectView(true)}>Code workspace</WorkbenchButton>
      {opened && <WorkbenchButton variant="subtle" onClick={() => setRevision(value => value + 1)}>Reload editor</WorkbenchButton>}
    </div>
    {!localEditor && <p className={styles.notice}>{port
      ? "This editor requires a separate port on the local Console."
      : "No code workspace is connected to this conversation."}</p>}
    <div hidden={opened}>{children}</div>
    {opened && editor && <iframe key={revision} title="Investigation code workspace" className={styles.editor}
      src={editor.href} referrerPolicy="no-referrer" />}
  </>;
}
