"use client";

import { useEffect, useState } from "react";
import { loadSavedDataScopes, type SavedDataScope } from "../market-data/client";
import styles from "../backtest-authoring/backtest-authoring-workspace.module.css";

export function SavedScopePicker({ experimentId, sourceExecutionId }: { experimentId: string; sourceExecutionId?: string }) {
  const [items, setItems] = useState<SavedDataScope[]>([]);
  const [error, setError] = useState("");
  const [offset, setOffset] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    void loadSavedDataScopes(AbortSignal.any([controller.signal, AbortSignal.timeout(15_000)]), offset).then((response) => {
      if (active) { setItems(response.items); setHasMore(response.page.has_more); setError(""); }
    }).catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : "Saved scopes unavailable."); });
    return () => { active = false; controller.abort(); };
  }, [offset]);
  return <section aria-label="Choose a saved Data scope"><p>Choose a retained scope or <a href="/data">explore and qualify data</a>.</p>
    {error && <p role="alert">{error}</p>}
    {items.map((item) => <p key={item.saved_scope_id}><a href={`/backtests/new?${new URLSearchParams({ saved_scope_id: item.saved_scope_id, ...(experimentId ? { experiment_id: experimentId } : {}), ...(sourceExecutionId ? { source_execution_id: sourceExecutionId } : {}) })}`}>{item.name} · {item.symbols.join(", ")} · {item.timeframe} · {item.evidence_status}</a></p>)}
    {(offset > 0 || hasMore) && <div className={styles.actions}><button className={styles.secondaryButton} type="button" disabled={!offset} onClick={() => setOffset((current) => Math.max(0, current - 20))}>Previous scopes</button><button className={styles.secondaryButton} type="button" disabled={!hasMore} onClick={() => setOffset((current) => current + 20)}>Next scopes</button></div>}
  </section>;
}
