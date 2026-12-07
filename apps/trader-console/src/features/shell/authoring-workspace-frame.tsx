import type { ReactNode } from "react";
import { ConsoleShell, type ResolvedWorkspaceSelection } from "./console-shell";
import styles from "./authoring-workspace-frame.module.css";

/** Shared slots; feature owners provide actual definition, conversation and command state. */
export function AuthoringWorkspaceFrame({ title, selection, actions, children, conversation }: {
  title: string;
  selection?: ResolvedWorkspaceSelection | null;
  actions?: ReactNode;
  children: ReactNode;
  conversation?: ReactNode;
}) {
  return <ConsoleShell selection={selection} bounded>
    <main className={styles.frame}>
      <header className={styles.header}><h1>{title}</h1><div>{actions}</div></header>
      <div className={styles.panes}>
        <div className={styles.working}>{children}</div>
        {conversation && <details className={styles.conversation} open>
          <summary>Research conversation</summary>
          <div className={styles.conversationBody}>{conversation}</div>
        </details>}
      </div>
    </main>
  </ConsoleShell>;
}
