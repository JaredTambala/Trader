"use client";

import { useEffect, useState } from "react";
import { WorkbenchButton } from "../workbench/workbench";
import { IdentityInspector } from "../shell/identity-inspector";
import { loadFormalReport, type ExactReference, type Schema } from "./client";

/** Open the report cited on this turn, independently of later checks on the same definition. */
export function TurnFormalReport({ reference, onRevise, disabled }: {
  reference: ExactReference;
  onRevise?: (definition: ExactReference) => void;
  disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [page, setPage] = useState<Schema["ComponentEvidencePage"] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const uri = reference.uri;
  const digest = String(reference.metadata?.payload_sha256);

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    loadFormalReport(reference, controller.signal).then(value => {
      if (!controller.signal.aborted) { setPage(value); setError(null); }
    }).catch(cause => {
      if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : "The saved report is unavailable.");
    });
    return () => controller.abort();
    // The URI and content digest identify this immutable report across conversation refreshes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, uri, digest]);

  const blockers = page?.metadata.blockers;
  return <details onToggle={event => setOpen(event.currentTarget.open)}>
    <summary>View formal report</summary>
    {error ? <p role="alert">{error}</p> : !page ? <p role="status">Loading saved report…</p> : <>
      <p>{String(page.metadata.status) === "passed" ? "Formal check passed." : String(page.metadata.status) === "blocked" ? "Formal check blocked." : "Formal outcome unavailable."}</p>
      {Array.isArray(blockers) && blockers.length > 0 && <ul>
        {blockers.map((reason, index) => <li key={index}>{String(reason)}</li>)}
      </ul>}
      {page.metadata.status === "blocked" && onRevise && (
        <WorkbenchButton variant="subtle" disabled={disabled} onClick={() => onRevise(page.definition_ref)}>
          Revise from this report
        </WorkbenchButton>
      )}
      <IdentityInspector entries={[
        { label: "Formal report", value: uri ?? "" },
        { label: "Content digest", value: digest },
        { label: "Checked definition", value: page.definition_ref.uri ?? "" },
      ]} />
    </>}
  </details>;
}
