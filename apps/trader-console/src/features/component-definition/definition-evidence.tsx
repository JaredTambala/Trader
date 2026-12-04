"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { loadSourceCheck, loadSourcePassage, type DefinitionDetail, type Schema } from "../research-authoring/client";
import { JourneyDialog } from "../shell/journey-dialog";
import { WorkbenchButton } from "../workbench/workbench";
import styles from "./source-check.module.css";

type Citation = Schema["SourceCitation"];
type Rule = Schema["SourceRule"];
const origins: Record<Rule["origin"], string> = {
  operator_specified: "Researcher choice",
  trader_proposed: "Trader proposal",
  source_supported: "Document cited",
  unknown: "Origin unrecorded",
};
const fields = new Map([
  ["operation", "Calculation"], ["parameters", "Parameters"], ["parameters.selected", "Selected calculation"],
  ["input_contract", "Inputs"], ["output_contract", "Outputs"], ["numeric_policy", "Numerical precision"],
  ["missing_policy", "Missing observations"], ["children", "Constituents"],
]);

function recordedValue(value: unknown) {
  if (value === null) return <span>No saved value</span>;
  if (Array.isArray(value) && !value.length) return <span>None</span>;
  if (typeof value !== "object") return <code>{String(value)}</code>;
  return <details><summary>Saved value</summary><pre>{JSON.stringify(value, null, 2)}</pre></details>;
}

function Edition({ edition }: { edition: string | null }) {
  if (!edition) return null;
  return <details><summary>Edition</summary><code>{edition}</code></details>;
}

function Passage({ id, citation, back }: { id: string; citation: Citation; back(): void }) {
  const [page, setPage] = useState<Schema["SourcePassage"]>();
  const [error, setError] = useState("");
  const [zoom, setZoom] = useState(false);
  const start = citation.document_start ?? undefined;
  const [number, navigate] = useState(start);
  const heading = useRef<HTMLHeadingElement>(null);
  function go(target: number) {
    if (target === number) return;
    setError("");
    navigate(target);
  }
  const loading = !page || (number !== undefined && page.page_number !== number);
  useEffect(() => {
    heading.current?.focus();
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    loadSourcePassage(id, citation.citation_id, controller.signal, number).then(data => {
      if (!controller.signal.aborted) setPage(data);
    }).catch(reason => {
      if (!controller.signal.aborted) { setPage(undefined); setError(reason.message); }
    });
    return () => controller.abort();
  }, [id, citation, number]);
  return <section>
    <WorkbenchButton onClick={back}>Back to sources</WorkbenchButton>
    <h3 tabIndex={-1} ref={heading}>{citation.title}</h3>
    <p>{start ? "Cited location · " : ""}{citation.location}</p>
    <Edition edition={citation.edition} />
    {page?.format === "pdf" && <div className={styles.readerControls}>
      {start && number && page.page_count && <>
        <WorkbenchButton disabled={number === 1} onClick={() => go(number - 1)}>Previous</WorkbenchButton>
        <form onSubmit={event => {
          event.preventDefault();
          go(Number(new FormData(event.currentTarget).get("page")));
        }}>
          <label>Page <input key={number} name="page" type="number" required min={1} max={page.page_count}
            defaultValue={number} /></label> of {page.page_count}
          <WorkbenchButton type="submit">Go</WorkbenchButton>
        </form>
        <WorkbenchButton disabled={number === page.page_count} onClick={() => go(number + 1)}>Next</WorkbenchButton>
        <WorkbenchButton disabled={number === start} onClick={() => go(start)}>Cited page</WorkbenchButton>
      </>}
      <WorkbenchButton aria-pressed={zoom} onClick={() => setZoom(!zoom)}>{zoom ? "Fit to width" : "Enlarge page"}</WorkbenchButton>
    </div>}
    {error ? <p role="alert">{error}</p> : loading || !page ? <p role="status">{number ? `Opening page ${number}…` : "Opening passage…"}</p>
      : page.format === "pdf" && page.image_base64 ? <>
        <div className={styles.paper} tabIndex={0} role="region" aria-label="PDF page">
          {/* The verified page stays local. A Next image proxy cannot serve this in-memory PNG. */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img alt={number ? `PDF page ${number}` : citation.location} data-zoom={zoom} src={`data:image/png;base64,${page.image_base64}`} />
        </div>
        {page.text && <details><summary>Extracted text</summary><p>{page.text}</p></details>}
      </> : <blockquote>{page.text}</blockquote>}
  </section>;
}

function Sources({ id }: { id: string }) {
  const [check, setCheck] = useState<Schema["ComponentSourceCheck"]>();
  const [error, setError] = useState("");
  const [selected, select] = useState<Citation>();
  const last = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const controller = new AbortController();
    loadSourceCheck(id, controller.signal).then(data => {
      if (!controller.signal.aborted) setCheck(data);
    }).catch(reason => {
      if (!controller.signal.aborted) setError(reason.message);
    });
    return () => controller.abort();
  }, [id]);
  useEffect(() => { if (!selected) last.current?.focus(); }, [selected]);

  function citation(c: Citation) {
    return <div className={styles.citation} key={c.citation_id}>
      <div><strong>{c.title}</strong> <span>{c.location}</span><Edition edition={c.edition} /></div>
      {c.status === "available"
        ? <WorkbenchButton aria-label={`Open ${c.title}, ${c.location}`} onClick={event => {
          last.current = event.currentTarget;
          select(c);
        }}>{c.document_start ? "Open document" : "Open passage"}</WorkbenchButton>
        : <p className={styles.warning}>{c.status === "unverified" ? "Unverified citation" : "Original unavailable"}. {c.reason}</p>}
    </div>;
  }

  if (error) return <p role="alert">{error}</p>;
  if (!check) return <p role="status">Reading the saved definition…</p>;
  const cited = check.rules.some(rule => rule.origin === "source_supported" || rule.citations.length);
  return <div className={styles.sources}>
    {selected && <Passage id={id} citation={selected} back={() => select(undefined)} />}
    <div hidden={Boolean(selected)}>
      {!cited && !check.context.length && <p>No external document is linked to this revision.</p>}
      {(check.context.length > 0 || check.notes.length > 0) && <section>
        <h3>Research context</h3>
        <p className={styles.hint}>These notes and readings explain the idea. Check individual rules below for documentary support.</p>
        {check.notes.map((note, index) => <div key={index}>
          <p>{note}</p>{check.context.filter(c => c.note_index === index).map(citation)}
        </div>)}
        {check.context.filter(c => c.note_index == null).map(citation)}
      </section>}
      <h3>Where each rule came from</h3>
      {check.rules.map(rule => <section key={rule.field} className={styles.rule}>
        <div><strong>{fields.get(rule.field) ?? rule.field.replaceAll("_", " ")}</strong>
          <span>{origins[rule.origin]}</span></div>
        {rule.reference && <p>{rule.reference}</p>}
        {recordedValue(rule.value)}
        {rule.citations.map(citation)}
        {rule.origin === "source_supported" && !rule.citations.length && <p className={styles.warning}>The citation is missing.</p>}
      </section>)}
    </div>
  </div>;
}

/** Open exact retained evidence without changing the route, calculation preview or working revision. */
export function DefinitionEvidence({ item }: { item: DefinitionDetail["item"] }) {
  const [open, setOpen] = useState(false);
  return <>
    <WorkbenchButton aria-haspopup="dialog" onClick={() => setOpen(true)}>Source check</WorkbenchButton>
    {open && createPortal(
      <JourneyDialog open title="Source check" description={`${item.name} · Saved revision ${item.definition_id.slice(-8)}`} onClose={() => setOpen(false)}>
        <Sources key={item.definition_id} id={item.definition_id} />
      </JourneyDialog>, document.body,
    )}
  </>;
}
