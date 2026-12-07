"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, type ReactNode } from "react";
import styles from "./console-shell.module.css";
import { hasContext, parseWorkspaceContext, WORKSPACES, workspaceForPathname, workspaceHref, type WorkspaceContext } from "./workspace-context";
import { IdentityInspector } from "./identity-inspector";

/** Display projection supplied by the owning workspace after a scoped canonical detail read. */
export type ResolvedWorkspaceSelection = {
  conversation?: { conversationId: string; title: string };
  definition?: { definitionId: string; name: string; kind: "signal" | "composite" | "allocation" };
};

const supportingNavigation = [
  { href: "/", label: "Connection" },
  { href: "/research", label: "Formal research" },
  { href: "/agents", label: "Agent sessions" },
  { href: "/paper", label: "Paper operations" },
] as const;

const definitionKinds = { signal: "Signal", composite: "Composite signal", allocation: "Allocation method" };

export function useWorkspaceContext(): WorkspaceContext {
  return parseWorkspaceContext(useSearchParams()?.toString() ?? "");
}

function CurrentWork({ context, selection }: { context: WorkspaceContext; selection?: ResolvedWorkspaceSelection }) {
  const conversation = selection?.conversation?.conversationId === context.conversationId ? selection.conversation : undefined;
  const definition = selection?.definition?.definitionId === context.definitionId ? selection.definition : undefined;
  if (!hasContext(context)) return null;
  return <section className={styles.context} aria-label="Current work">
    <div className={styles.contextNames}>
      {context.conversationId && <span className={styles.contextItem}>{conversation?.title ?? "Investigation selected"}</span>}
      {context.definitionId && <span className={styles.contextObject}>
        <strong>{definition?.name ?? "Definition selected"}</strong>
        <span>{definition ? `${definitionKinds[definition.kind]} · Exact version` : "Details not loaded"}</span>
      </span>}
      {context.savedScopeId && <span className={styles.contextItem}>Data scope selected</span>}
      {context.experimentId && <span className={styles.contextItem}>Experiment selected</span>}
      {(context.runId || context.executionId) && <span className={styles.contextItem}>{context.runId ? "Run selected" : "Execution selected"}</span>}
      {context.comparisonViewId && <span className={styles.contextItem}>Comparison selected</span>}
    </div>
    <IdentityInspector entries={[
      { label: "Conversation", value: context.conversationId ?? "" },
      { label: "Exact definition", value: context.definitionId ?? "" },
      { label: "Saved data scope", value: context.savedScopeId ?? "" },
      { label: "Experiment", value: context.experimentId ?? "" },
      { label: "Execution", value: context.executionId ?? "" },
      { label: "Run", value: context.runId ?? "" },
      { label: "Comparison view", value: context.comparisonViewId ?? "" },
    ]} />
  </section>;
}

function ShellContent({ children, selection, bounded }: { children: ReactNode; selection?: ResolvedWorkspaceSelection | null; bounded: boolean }) {
  const pathname = usePathname() ?? "/";
  const context = useWorkspaceContext();
  const workspace = workspaceForPathname(pathname);
  const navigation = useRef<HTMLElement>(null);
  useEffect(() => {
    const nav = navigation.current;
    const active = nav?.querySelector<HTMLElement>('[aria-current="page"]');
    if (nav && active && nav.scrollWidth > nav.clientWidth) {
      nav.scrollTo({ left: active.offsetLeft - nav.offsetLeft, behavior: "instant" });
    }
  }, [workspace]);
  const inTools = supportingNavigation.some(item => pathname === item.href || (item.href !== "/" && pathname.startsWith(`${item.href}/`)));
  return <div className={`${styles.shell} ${bounded ? styles.bounded : ""}`}>
    <a className={styles.skipLink} href="#workspace-content">Skip to workspace</a>
    <aside className={styles.sidebar} aria-label="Trader Console navigation">
      <Link className={styles.brand} href="/" aria-label="Trader Console home">
        <span className={styles.mark} aria-hidden="true">T</span>
        <span>Trader <span className={styles.brandSub}>/ Research</span></span>
      </Link>
      <nav className={styles.nav} aria-label="Primary" ref={navigation}>
        {WORKSPACES.map(item => <Link className={`${styles.link} ${workspace === item.key ? styles.active : ""}`} href={workspaceHref(item.key, context)} aria-current={workspace === item.key ? "page" : undefined} key={item.key}>
          {item.label}
        </Link>)}
      </nav>
      <details className={styles.supportingNav} open={inTools}>
        <summary>Tools and operations</summary>
        <nav aria-label="Tools and operations">{supportingNavigation.map(item => {
          const active = pathname === item.href || (item.href !== "/" && pathname.startsWith(`${item.href}/`));
          return <Link className={`${styles.link} ${active ? styles.active : ""}`} href={item.href} aria-current={active ? "page" : undefined} key={item.href}>{item.label}</Link>;
        })}</nav>
      </details>
    </aside>
    <div className={styles.content} id="workspace-content" tabIndex={-1}>
      {selection !== null && <CurrentWork context={context} selection={selection} />}
      <div className={styles.workspace}>{children}</div>
    </div>
  </div>;
}

/** One shell and URL subscription for both supported workspaces and the replacement authoring panes. */
export function ConsoleShell({ children, selection, bounded = false }: { children: ReactNode; selection?: ResolvedWorkspaceSelection | null; bounded?: boolean }) {
  return <Suspense fallback={<div role="status" className={styles.loading}>Opening workspace…</div>}>
    <ShellContent selection={selection} bounded={bounded}>{children}</ShellContent>
  </Suspense>;
}
