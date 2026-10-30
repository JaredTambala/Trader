"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useSyncExternalStore, type ReactNode } from "react";
import styles from "./console-shell.module.css";
import { contextSearch, hasContext, parseWorkspaceContext, type WorkspaceStage } from "./workspace-context";
import { IdentityInspector } from "./identity-inspector";

const navigation = [
  { stage: "data", href: "/data", label: "Data", hint: "Explore and qualify" },
  { stage: "build", href: "/backtests/new", label: "Build", hint: "Configure a run" },
  { stage: "run", href: "/backtests/new", label: "Run", hint: "Submit and monitor" },
  { stage: "review", href: "/backtests", label: "Review", hint: "Inspect evidence" },
  { stage: "compare", href: "/comparisons", label: "Compare", hint: "Compare runs" },
] as const;

const supportingNavigation = [
  { href: "/", label: "Connection", hint: "Environment status" },
  { href: "/research", label: "Formal research", hint: "Hypotheses and approvals" },
  { href: "/agents", label: "Agent sessions", hint: "Research control" },
  { href: "/paper", label: "Paper operations", hint: "Runtime evidence" },
] as const;

function isActive(pathname: string, href: string) {
  if (href === "/") return pathname === href;
  if (href === "/backtests") return pathname === href;
  return pathname.startsWith(href);
}

function contextPath(stage: WorkspaceStage) {
  if (stage === "data") return "/data";
  if (stage === "build" || stage === "run") return "/backtests/new";
  if (stage === "review") return "/backtests";
  return "/comparisons";
}

export function ConsoleShell({ children }: { children: ReactNode }) {
  const pathname = usePathname() ?? "/";
  const search = useSyncExternalStore(
    (onChange) => {
      window.addEventListener("popstate", onChange);
      return () => window.removeEventListener("popstate", onChange);
    },
    () => window.location.search,
    () => "",
  );
  const context = parseWorkspaceContext(search, pathname);
  const stageHref = (href: string) => `${href}${contextSearch(context)}`;
  const workflowPath = pathname === "/data" || pathname.startsWith("/data/") || pathname === "/experiments" || pathname.startsWith("/experiments/") || pathname.startsWith("/backtests") || pathname.startsWith("/comparisons");

  return (
    <div className={styles.shell}>
      <aside className={styles.sidebar} aria-label="Trader Console navigation">
        <Link className={styles.brand} href="/" aria-label="Trader Console home">
          <span className={styles.mark} aria-hidden="true">T</span>
          <span>TRADER <span className={styles.brandSub}>/ Console</span></span>
        </Link>
        <nav className={styles.nav} aria-label="Primary">
          {navigation.map((item) => {
            const active = workflowPath && context.stage === item.stage;
            return (
              <Link className={`${styles.link} ${active ? styles.active : ""}`} href={stageHref(item.href)} aria-current={active ? "page" : undefined} key={item.stage}>
                <span className={styles.linkLabel}>{item.label}</span>
                <span className={styles.hint}>{item.hint}</span>
              </Link>
            );
          })}
        </nav>
        <div className={styles.supportingNav}>
          <span className={styles.sectionLabel}>Supporting</span>
          {supportingNavigation.map((item) => (
            <Link className={`${styles.supportingLink} ${isActive(pathname, item.href) ? styles.active : ""}`} href={item.href} aria-current={isActive(pathname, item.href) ? "page" : undefined} key={item.href}>
              <span className={styles.linkLabel}>{item.label}</span>
              <span className={styles.hint}>{item.hint}</span>
            </Link>
          ))}
        </div>
        <section className={styles.context} aria-label="Current work">
          <span className={styles.sectionLabel}>Current work</span>
          <span className={styles.contextItem}>{context.savedScopeId ? "Data scope selected" : "Choose data"}</span>
          <span className={styles.contextItem}>{context.experimentId ? "Experiment selected" : "Choose experiment"}</span>
          <span className={styles.contextItem}>{context.runId ? "Run available" : context.executionId ? "Run submitted" : "No run submitted"}</span>
          <IdentityInspector entries={[
            { label: "Saved data scope", value: context.savedScopeId ?? "" },
            { label: "Experiment", value: context.experimentId ?? "" },
            { label: "Execution", value: context.executionId ?? "" },
            { label: "Run", value: context.runId ?? "" },
            { label: "Comparison view", value: context.comparisonViewId ?? "" },
          ]} />
          {hasContext(context) && <Link className={styles.contextLink} href={`${contextPath(context.stage)}${contextSearch(context)}`}>Open current context</Link>}
        </section>
        <span className={styles.readOnly}>LOCAL SCOPE</span>
      </aside>
      <div className={styles.content}>{children}</div>
    </div>
  );
}
