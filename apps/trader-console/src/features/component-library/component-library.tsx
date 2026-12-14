"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState, type FormEvent } from "react";
import { AuthoringWorkspaceFrame } from "../shell/authoring-workspace-frame";
import { IdentityInspector } from "../shell/identity-inspector";
import { studyHandoffHref, workspaceHref } from "../shell/workspace-context";
import { CollectionTable } from "../workbench/collection-table";
import { WorkbenchButton, WorkbenchStatus } from "../workbench/workbench";
import { SourceAttachments } from "../research-authoring/source-attachments";
import { CheckEvidence } from "../research-authoring/check-evidence";
import { loadDefinition, type DefinitionDetail } from "../research-authoring/client";
import { loadLibrary, type LibraryItem, type LibraryPage } from "./client";
import { StudyHandoff } from "./study-handoff";
import styles from "./component-library.module.css";

const columns = [
  { key: "name", label: "Name" }, { key: "kind", label: "Type" },
  { key: "formal", label: "Meaning" }, { key: "technical", label: "Implementation" },
  { key: "human", label: "Decision" }, { key: "date", label: "Saved" },
];
const kindNames = { signal: "Signal", composite: "Composite signal", allocation: "Allocator" };
const checkNames = { unchecked: "Not checked", passed: "Passed", blocked: "Blocked" };
const decisionNames = { undecided: "Awaiting decision", adopted: "Adopted", rejected: "Rejected" };

function CheckState({ value }: { value: LibraryItem["formal"] }) {
  return <WorkbenchStatus tone={value === "passed" ? "success" : value === "blocked" ? "warning" : "neutral"}>{checkNames[value]}</WorkbenchStatus>;
}

function Filters({ search, apply }: { search: string; apply: (values: Record<string, string>) => void }) {
  const params = new URLSearchParams(search);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    apply(Object.fromEntries(Array.from(new FormData(event.currentTarget), ([key, value]) => [key, String(value)])));
  }
  return <form className={styles.filters} onSubmit={submit}>
    <label>Search<input name="search" defaultValue={params.get("search") ?? ""} maxLength={200} placeholder="Name or purpose" /></label>
    <label>Type<select name="kind" aria-label="Type" defaultValue={params.get("kind") ?? ""}><option value="">All types</option><option value="signal">Signals</option><option value="composite">Composite signals</option><option value="allocation">Allocators</option></select></label>
    {(["formal", "technical"] as const).map(key => <label key={key}>{key === "formal" ? "Meaning" : "Implementation"}<select name={key} aria-label={key === "formal" ? "Meaning" : "Implementation"} defaultValue={params.get(key) ?? ""}><option value="">All checks</option><option value="unchecked">Not checked</option><option value="passed">Passed</option><option value="blocked">Blocked</option></select></label>)}
    <label>Decision<select name="human" aria-label="Decision" defaultValue={params.get("human") ?? ""}><option value="">All decisions</option><option value="undecided">Awaiting decision</option><option value="adopted">Adopted</option><option value="rejected">Rejected</option></select></label>
    <label>Sort<select name="sort" aria-label="Sort" defaultValue={params.get("sort") ?? "newest"}><option value="newest">Newest first</option><option value="name">Name A–Z</option></select></label>
    <WorkbenchButton type="submit">Apply filters</WorkbenchButton>
  </form>;
}

function Library() {
  const router = useRouter();
  const search = useSearchParams().toString();
  const params = new URLSearchParams(search);
  const selected = params.get("definition_id");
  const history = params.get("history");
  const adoption = params.get("adoption");
  const [page, setPage] = useState<LibraryPage | null>(null);
  const [loaded, setDetail] = useState<{ search: string; value: DefinitionDetail } | null>(null);
  const detail = loaded?.search === search ? loaded.value : null;
  const [error, setError] = useState<string | undefined>();
  const [detailError, setDetailError] = useState<string | undefined>();
  const [loading, setLoading] = useState(true);
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    async function read() {
      setLoading(true); setError(undefined); setDetailError(undefined); setPage(null); setDetail(null);
      const values = new URLSearchParams(search);
      await Promise.all([
        loadLibrary(values, controller.signal).then(value => { if (!controller.signal.aborted) setPage(value); })
          .catch(cause => { if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : "The Library could not be opened."); }),
        values.get("definition_id") ? loadDefinition(values.get("definition_id")!, controller.signal, values.get("adoption"))
          .then(value => { if (!controller.signal.aborted) setDetail({ search, value }); })
          .catch(cause => { if (!controller.signal.aborted) setDetailError(cause instanceof Error ? cause.message : "This version is unavailable."); }) : Promise.resolve(),
      ]);
      if (!controller.signal.aborted) setLoading(false);
    }
    void read();
    return () => controller.abort();
  }, [search, refresh]);
  function navigate(values: Record<string, string | null>, resetPage = false) {
    const next = new URLSearchParams(search);
    if (resetPage) next.delete("cursor");
    if ("definition_id" in values) next.delete("adoption");
    for (const [key, value] of Object.entries(values)) { if (value) next.set(key, value); else next.delete(key); }
    router.push(`/library${next.size ? `?${next}` : ""}`, { scroll: false });
  }
  const item = detail?.item;
  return <AuthoringWorkspaceFrame title="Library" selection={item ? { definition: { definitionId: item.definition_id, name: item.name, kind: item.kind } } : undefined}
    actions={<><SourceAttachments library /><WorkbenchButton onClick={() => { if (params.has("cursor")) navigate({ cursor: null }); else setRefresh(value => value + 1); }} disabled={loading}>Refresh</WorkbenchButton></>}>
    <div className={styles.workspace}>
      <div className={styles.collection}>
        {history && <div className={styles.history}><strong>Version history</strong><WorkbenchButton onClick={() => navigate({ history: null }, true)}>All components</WorkbenchButton></div>}
        <CollectionTable label={history ? "Component version history" : "Research components"} columns={columns} rowCount={page?.items.length ?? 0} loading={loading} error={error}
          empty="No components match these filters." filters={<Filters key={search} search={search} apply={values => navigate(values, true)} />}>
          <tbody>{page?.items.map(row => <tr key={row.definition_id} data-selected={row.definition_id === selected || undefined}>
            <th scope="row"><button className={styles.name} onClick={() => navigate({ definition_id: row.definition_id })}>{row.name}</button></th>
            <td>{kindNames[row.kind]}</td><td><CheckState value={row.formal} /></td><td><CheckState value={row.technical} /></td>
            <td><WorkbenchStatus tone={row.human === "adopted" ? "success" : row.human === "rejected" ? "danger" : "neutral"}>{decisionNames[row.human]}</WorkbenchStatus></td>
            <td><time dateTime={row.created_at}>{new Date(row.created_at).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" })} UTC</time></td>
          </tr>)}</tbody>
        </CollectionTable>
        <footer className={styles.paging}>
          <WorkbenchButton disabled={loading || !params.get("cursor")} onClick={() => navigate({ cursor: null })}>First page</WorkbenchButton>
          <span role="status">{loading ? "Loading…" : page ? `${page.items.length} versions on this page` : "Collection unavailable"}</span>
          <WorkbenchButton disabled={loading || !page?.next_cursor} onClick={() => navigate({ cursor: page!.next_cursor! })}>Next page</WorkbenchButton>
        </footer>
        {error && <WorkbenchButton onClick={() => navigate({ search: null, kind: null, formal: null, technical: null, human: null, sort: null, cursor: null, history: null })}>Clear filters</WorkbenchButton>}
      </div>
      {selected && <aside className={styles.detail} aria-label="Selected component">
        <div className={styles.detailActions}><WorkbenchButton onClick={() => navigate({ definition_id: null })}>Close details</WorkbenchButton></div>
        {detailError && <p role="alert">{detailError}</p>}
        {loading && !detail && <p role="status">Opening selected version…</p>}
        {detail && item && adoption && (item.kind === "allocation"
          ? <p role="status">Study handoffs are available for adopted signals.</p>
          : <StudyHandoff key={adoption} detail={detail} />)}
        {detail && item && !adoption && <>
          <h2>{item.name}</h2><p>{item.purpose}</p>
          <dl className={styles.facts}><dt>Type</dt><dd>{kindNames[item.kind]}</dd><dt>Meaning</dt><dd>{checkNames[item.formal]}</dd><dt>Implementation</dt><dd>{checkNames[item.technical]}</dd><dt>Decision</dt><dd>{decisionNames[item.human]}</dd><dt>Research evidence</dt><dd>Not assessed</dd></dl>
          {item.has_successor && <p>A later version exists. This view retains the selected version.</p>}
          {item.human === "adopted" && item.human_implementation_ref?.uri !== item.implementation_ref?.uri && <p>The adoption applies to an earlier checked implementation.</p>}
          <div className={styles.detailActions}>
            <Link className={styles.open} href={workspaceHref(item.kind === "allocation" ? "allocation" : "signals", {
              definitionId: item.definition_id, conversationId: detail.originating_conversation_id,
              savedScopeId: params.get("saved_scope_id"),
            }) + (item.kind !== "allocation" && detail.checked_workspace_id ? "&view=code" : "")}>
              Open in {item.kind === "allocation" ? "Capital allocation" : "Signal research"}
            </Link>
            {item.kind !== "allocation" && item.human === "adopted" && item.human_receipt_id &&
              <Link className={styles.open} href={studyHandoffHref(item.definition_id, item.human_receipt_id)}>Next-study handoff</Link>}
            <WorkbenchButton onClick={() => navigate({ history: item.definition_id }, true)}>Version history</WorkbenchButton>
          </div>
          {!!detail.formal_blockers.length && <ul>{detail.formal_blockers.map((text, i) => <li key={i}>{text}</li>)}</ul>}
          {!!detail.technical_blockers.length && <ul>{detail.technical_blockers.map((text, i) => <li key={i}>{text}</li>)}</ul>}
          <CheckEvidence key={item.definition_id} detail={detail} />
          <IdentityInspector entries={[{ label: "Exact meaning", value: item.definition_ref.uri ?? "" }, { label: "Content digest", value: String(item.definition_ref.metadata?.payload_sha256 ?? "") }]} />
        </>}
      </aside>}
    </div>
  </AuthoringWorkspaceFrame>;
}

/** URL-bound server paging and exact reopen share the authoring workbench's review language. */
export function ComponentLibrary() {
  return <Suspense fallback={<p role="status">Opening Library…</p>}><Library /></Suspense>;
}
