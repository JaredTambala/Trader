"use client";

import { useEffect, useState } from "react";
import { CollectionTable } from "../workbench/collection-table";
import { WorkbenchButton, WorkbenchField } from "../workbench/workbench";
import { loadLibrary, type LibraryPage } from "../component-library/client";
import { sameReference, type ExactReference } from "../research-authoring/client";
import styles from "./domain.module.css";

/** Choose exact owned signal versions through the server-paged Library. */
export function ChildPicker({ selected, add, disabled }: { selected: ExactReference[]; add(reference: ExactReference, name: string): void; disabled: boolean }) {
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState("signal");
  const [cursor, setCursor] = useState<string | null>(null);
  const [page, setPage] = useState<LibraryPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadedKey, setLoadedKey] = useState("");
  const key = `${kind}:${query}:${cursor}`;
  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({ search: query, kind, sort: "name" });
    if (cursor) params.set("cursor", cursor);
    void loadLibrary(params, controller.signal).then(value => { if (!controller.signal.aborted) { setPage(value); setLoadedKey(key); setError(null); } })
      .catch(cause => { if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : "Signal definitions are unavailable."); });
    return () => controller.abort();
  }, [kind, query, cursor, key]);
  const current = loadedKey === key ? page : null;
  return <section className={styles.chooser} aria-label="Choose constituent signal">
    <div className={styles.chooserControls}>
      <WorkbenchField label="Find signal"><input value={search} onChange={event => setSearch(event.target.value)} maxLength={200} /></WorkbenchField>
      <WorkbenchField label="Component kind"><select value={kind} onChange={event => { setKind(event.target.value); setCursor(null); }}><option value="signal">Signal</option><option value="composite">Composite signal</option></select></WorkbenchField>
      <WorkbenchButton onClick={() => { setQuery(search); setCursor(null); }}>Search signals</WorkbenchButton>
    </div>
    <CollectionTable label="Constituent candidates" columns={[{ key: "name", label: "Signal" }, { key: "check", label: "Definition check" }, { key: "select", label: "Selection" }]} rowCount={current?.items.length ?? 0} loading={!current && !error} error={error ?? undefined} empty="No matching signal definitions.">
      <tbody>{current?.items.map(item => <tr key={item.definition_id}><th scope="row">{item.name}</th><td>{item.formal}</td><td><WorkbenchButton disabled={disabled || selected.length >= 32 || selected.some(ref => sameReference(ref, item.definition_ref))} onClick={() => add(item.definition_ref, item.name)}>Use {item.name}</WorkbenchButton></td></tr>)}</tbody>
    </CollectionTable>
    <div className={styles.paging}><WorkbenchButton disabled={!cursor || disabled} onClick={() => setCursor(null)}>First page</WorkbenchButton><WorkbenchButton disabled={!current?.next_cursor || disabled} onClick={() => setCursor(current!.next_cursor)}>Next signals</WorkbenchButton></div>
  </section>;
}
