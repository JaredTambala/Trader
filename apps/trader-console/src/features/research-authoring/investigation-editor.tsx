"use client";

import { useState, type ReactNode } from "react";
import { WorkbenchButton } from "../workbench/workbench";
import styles from "./research-authoring.module.css";

/** The API selects the conversation's port after ownership checks. The editor handles its own login. */
export function InvestigationEditor({ port, children }: { port?: number | null; children: ReactNode }) {
  const [opened, setOpened] = useState(false);
  const [revision, setRevision] = useState(0);
  if (!port || typeof window === "undefined") return children;
  const { hostname, origin, protocol } = window.location;
  const editor = new URL(`${protocol}//${hostname}:${port}/?folder=/workspace`);
  if (!["127.0.0.1", "localhost"].includes(hostname) || editor.origin === origin) return children;
  return <>
    <div className={styles.editorActions} role="group" aria-label="Investigation view">
      <WorkbenchButton aria-pressed={!opened} onClick={() => setOpened(false)}>Research review</WorkbenchButton>
      <WorkbenchButton aria-pressed={opened} onClick={() => setOpened(true)}>Code workspace</WorkbenchButton>
      {opened && <WorkbenchButton variant="subtle" onClick={() => setRevision(value => value + 1)}>Reload editor</WorkbenchButton>}
    </div>
    <div hidden={opened}>{children}</div>
    {opened && <iframe key={revision} title="Investigation code workspace" className={styles.editor}
      src={editor.href} referrerPolicy="no-referrer" />}
  </>;
}
