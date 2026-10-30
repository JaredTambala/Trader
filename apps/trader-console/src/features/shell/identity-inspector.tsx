"use client";

import { useState } from "react";
import styles from "./identity-inspector.module.css";

export type IdentityEntry = { label: string; value: string };

/** Shows exact audit identifiers on demand while keeping them out of the main workflow. */
export function IdentityInspector({ entries }: { entries: IdentityEntry[] }) {
  const [copied, setCopied] = useState<string | null>(null);
  const visibleEntries = entries.filter((entry) => entry.value.trim());
  if (visibleEntries.length === 0) return null;

  async function copy(entry: IdentityEntry) {
    await navigator.clipboard.writeText(entry.value);
    setCopied(entry.label);
  }

  return (
    <details className={styles.inspector}>
      <summary>Inspect exact identity</summary>
      <dl className={styles.list}>
        {visibleEntries.map((entry) => (
          <div className={styles.row} key={entry.label}>
            <dt>{entry.label}</dt>
            <dd>
              <code>{entry.value}</code>
              <button type="button" onClick={() => void copy(entry)}>{copied === entry.label ? "Copied" : "Copy"}</button>
            </dd>
          </div>
        ))}
      </dl>
    </details>
  );
}
