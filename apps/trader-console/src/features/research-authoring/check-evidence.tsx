"use client";

import { useEffect, useState } from "react";
import { CollectionTable } from "../workbench/collection-table";
import { WorkbenchButton } from "../workbench/workbench";
import { IdentityInspector } from "../shell/identity-inspector";
import { exactReference, loadCheckEvidence, type DefinitionDetail, type ExactReference, type Schema } from "./client";
import styles from "./research-authoring.module.css";

type Page = Schema["ComponentEvidencePage"];

/** Read immutable, bounded evidence only when requested; reopening never executes a check. */
export function CheckEvidence({ detail, fromAdoption = false }: { detail: DefinitionDetail; fromAdoption?: boolean }) {
  const [opened, setOpened] = useState(false);
  const [mode, setMode] = useState<"expected" | "actual">(fromAdoption ? "actual" : "expected");
  const [formal, setFormal] = useState<Page | null>(null);
  const [page, setPage] = useState<Page | null>(null);
  const [offset, setOffset] = useState(0);
  const [previous, setPrevious] = useState<number[]>([]);
  const [error, setError] = useState<string | undefined>();
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const basisRef = fromAdoption ? detail.item.technical_report_ref : detail.item.formal_report_ref;
  const technicalRef = detail.item.technical_report_ref;
  const definitionId = detail.item.definition_id;
  const expectedDescription = detail.definition.operation === "numerical_signal_v1" && !detail.independent_numerical_cases
    ? "Worked examples calculated from this exact formula."
    : "Independent expected behavior for this exact meaning.";
  const basisUri = basisRef?.uri;
  const technicalUri = technicalRef?.uri;

  useEffect(() => {
    if (!opened || !basisRef) return;
    const controller = new AbortController();
    async function read() {
      setLoading(true);
      try {
        const basis = await loadCheckEvidence(definitionId, basisRef!, fromAdoption && mode === "actual" ? offset : 0, controller.signal);
        const reference = mode === "actual" ? technicalRef : exactReference(basis.metadata.reference_cases);
        let value: Page | null = null;
        if (fromAdoption && mode === "actual") value = basis;
        else if (reference) value = await loadCheckEvidence(definitionId, reference, offset, controller.signal);
        if (!controller.signal.aborted) { setFormal(basis); setPage(value); setError(undefined); }
      } catch (cause) {
        if (!controller.signal.aborted) { setPage(null); setError(cause instanceof Error ? cause.message : "Check details are unavailable."); }
      } finally { if (!controller.signal.aborted) setLoading(false); }
    }
    void read();
    return () => controller.abort();
    // Exact immutable identities drive this read, not incidental response-object allocation.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [opened, basisUri, technicalUri, definitionId, fromAdoption, mode, offset, refresh]);

  const rows = page?.cases.filter(row => String(row.name ?? "").toLowerCase().includes(query.trim().toLowerCase())) ?? [];
  function select(next: "expected" | "actual") { setMode(next); setOffset(0); setPrevious([]); setQuery(""); }
  const reference = page?.artifact_ref as ExactReference | undefined;
  const provenance = page?.metadata.provenance;
  const comparison = provenance && typeof provenance === "object" && "comparison" in provenance
    && typeof provenance.comparison === "string" ? provenance.comparison : undefined;
  return <details className={styles.evidence} onToggle={event => setOpened(event.currentTarget.open)}>
    <summary>Inspect checks and reference cases</summary>
    {opened && <div className={styles.evidenceBody}>
      <div className={styles.evidenceTabs} role="group" aria-label="Check evidence">
        <WorkbenchButton aria-pressed={mode === "expected"} onClick={() => select("expected")}>Reference cases</WorkbenchButton>
        <WorkbenchButton aria-pressed={mode === "actual"} disabled={!technicalRef} onClick={() => select("actual")}>Actual outputs</WorkbenchButton>
      </div>
      {!basisRef ? <p>No retained check is available.</p> : <>
        {formal && <p>{mode === "expected" ? (comparison ?? expectedDescription) : "Whole outputs from the retained implementation check."}</p>}
        {error && <div role="alert"><p>{error}</p><WorkbenchButton onClick={() => setRefresh(value => value + 1)}>Retry evidence read</WorkbenchButton></div>}
        <CollectionTable label={mode === "expected" ? "Reference cases" : "Actual check outputs"}
          columns={[{ key: "case", label: "Case" }, { key: "result", label: mode === "expected" ? "Expected behavior" : "Result" }, { key: "details", label: "Details" }]}
          rowCount={rows.length} loading={loading} error={error} empty={fromAdoption && mode === "expected" && !page ? "The adopted report has no linked reference-case set." : "No cases on this page."}
          filters={<label className={styles.caseFilter}>Filter this page<input value={query} onChange={event => setQuery(event.target.value)} /></label>}>
          <tbody>{rows.map((row, index) => <tr key={String(row.name ?? index)}>
            <th scope="row">{String(row.name ?? `Case ${offset + index + 1}`).replaceAll("_", " ")}</th>
            <td>{mode === "actual" ? String(row.status ?? "Not recorded") : typeof row.purpose === "string" ? row.purpose : row.expected_error ? "Reject invalid input" : "Return the declared result"}</td>
            <td><details><summary>Inspect case</summary><div className={styles.caseDetails}>
              {Object.entries(row).filter(([key]) => !["name", "purpose", "status"].includes(key)).map(([key, value]) => <section key={key}><h3>{key.replaceAll("_", " ")}</h3><pre>{JSON.stringify(value, null, 2)}</pre></section>)}
            </div></details></td>
          </tr>)}</tbody>
        </CollectionTable>
        {page && <div className={styles.historyPaging}>
          <WorkbenchButton disabled={loading || previous.length === 0} onClick={() => { setOffset(previous.at(-1)!); setPrevious(value => value.slice(0, -1)); }}>Previous cases</WorkbenchButton>
          <span>{page.cases.length ? page.page.offset + 1 : 0}–{page.page.offset + page.cases.length} of {page.page.total} cases{query ? ` · ${rows.length} match on this page` : ""}</span>
          <WorkbenchButton disabled={loading || !page.page.has_more} onClick={() => { setPrevious(value => [...value, offset]); setOffset(page.page.offset + page.cases.length); }}>Next cases</WorkbenchButton>
        </div>}
        {reference && <IdentityInspector entries={[{ label: "Exact check", value: reference.uri ?? "" }, { label: "Content digest", value: String(reference.metadata?.payload_sha256 ?? "") }]} />}
      </>}
    </div>}
  </details>;
}
