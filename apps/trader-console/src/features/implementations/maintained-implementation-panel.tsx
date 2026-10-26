"use client";

import { useEffect, useRef, useState } from "react";
import type { components } from "../../generated/api";
import { admissionRequest, admitImplementation, ImplementationRequestError, loadMaintainedImplementations, type ImplementationKind, type MaintainedImplementation } from "./client";
import styles from "../candidates/candidate-workspace.module.css";

type Lineage = components["schemas"]["ImplementationLineage"];
export function MaintainedImplementationPanel({ kind, profileId, onLineage, onAdmitted, disabled = false }: {
  kind: ImplementationKind;
  profileId?: string;
  onLineage?: (lineage: Lineage | null) => void;
  onAdmitted?: (profile: MaintainedImplementation) => void;
  disabled?: boolean;
}) {
  const [items, setItems] = useState<MaintainedImplementation[]>([]);
  const [selectedId, setSelectedId] = useState(profileId ?? "");
  const [report, setReport] = useState<MaintainedImplementation | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const active = useRef<AbortController | null>(null);
  const [pending, setPending] = useState<ReturnType<typeof admissionRequest> | null>(null);
  const callbacks = useRef({ onLineage, onAdmitted });
  useEffect(() => { callbacks.current = { onLineage, onAdmitted }; }, [onLineage, onAdmitted]);
  const label = kind === "strategy" ? "Strategy" : "Risk manager";
  const selected = items.find((item) => item.profile_id === selectedId);

  useEffect(() => {
    const controller = new AbortController(); active.current = controller;
    void loadMaintainedImplementations(AbortSignal.any([controller.signal, AbortSignal.timeout(10_000)]))
      .then((response) => { if (!controller.signal.aborted) setItems(response.items.filter((item) => item.implementation_kind === kind)); })
      .catch((failure) => { if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : "Maintained choices unavailable."); })
      .finally(() => { if (!controller.signal.aborted) setBusy(false); });
    return () => { controller.abort(); active.current?.abort(); };
  }, [kind, attempt]);

  function invalidate() {
    active.current?.abort(); setPending(null); setReport(null); setError(""); setBusy(false); callbacks.current.onLineage?.(null);
  }
  async function validate() {
    if (!selected) return;
    const controller = new AbortController(); active.current?.abort(); active.current = controller;
    const body = pending ?? admissionRequest(selected, crypto.randomUUID()); setPending(body);
    setBusy(true); setError(""); setReport(null); callbacks.current.onLineage?.(null);
    try {
      const result = await admitImplementation(AbortSignal.any([controller.signal, AbortSignal.timeout(30_000)]), kind, selected.profile_id, body);
      if (controller.signal.aborted) return;
      setPending(null); setReport(result.profile);
      if (result.status === "admitted" && result.profile.lineage) { callbacks.current.onLineage?.(result.profile.lineage); callbacks.current.onAdmitted?.(result.profile); }
    } catch (failure) {
      if (!controller.signal.aborted) {
        if (failure instanceof ImplementationRequestError && failure.status < 500) setPending(null);
        setError(failure instanceof Error ? failure.message : "Validation was interrupted. Retry the same request.");
      }
    } finally { if (!controller.signal.aborted) setBusy(false); }
  }
  return <section className={styles.choice} aria-label={`${label} implementation validation`}>
    <h3>{label} implementation</h3>
    {profileId === undefined && <label className={styles.field}>Maintained {label.toLowerCase()}<select value={selectedId} disabled={busy || disabled} onChange={(event) => { invalidate(); setSelectedId(event.target.value); }}><option value="">Choose maintained implementation</option>{items.map((item) => <option key={item.profile_id} value={item.profile_id}>{item.name} · {item.implementation_version}</option>)}</select></label>}
    {selected && <><p>{selected.name} · {selected.implementation_version}</p><p className={styles.identity}>Source: {selected.source_hash}</p><button className={styles.link} type="button" disabled={busy || disabled} onClick={() => void validate()}>{busy ? "Validating…" : pending ? `Retry ${label.toLowerCase()} validation` : `Validate and admit ${label.toLowerCase()}`}</button><p className={styles.muted}>Checks the current server-owned source. Exact references are retained automatically.</p></>}
    {busy && <p role="status">Loading or validating {label.toLowerCase()} evidence…</p>}
    {!busy && !selected && profileId !== undefined && !error && <p role="alert">This profile has no maintained admission action. Choose another profile.</p>}
    {error && <div role="alert" className={styles.error}>{error}<p>Reload choices after source or version changes, then validate again.</p></div>}
    <button className={styles.link} type="button" disabled={busy || disabled} onClick={() => { invalidate(); setBusy(true); setAttempt((value) => value + 1); }}>Reload {label.toLowerCase()} choices</button>
    {report && <div role="status"><p className={report.status === "admitted" ? styles.success : styles.error}>{report.status === "admitted" ? `${label} admitted` : `${label} admission blocked`}</p><ul>{report.blockers.map((blocker) => <li key={blocker}>{blocker}</li>)}{(Array.isArray(report.validation_report?.warnings) ? report.validation_report.warnings : []).filter((warning): warning is string => typeof warning === "string").map((warning) => <li key={warning}>{warning}</li>)}</ul><p>Validator result: {String(report.validation_report?.status ?? "Not available")}</p>{report.validation_report?.fixture && typeof report.validation_report.fixture === "object" ? <p>Bounded fixture: {String((report.validation_report.fixture as Record<string, unknown>).status ?? "Not recorded")}</p> : null}<p className={styles.identity}>Exact version: {report.implementation_version_id}<br />Validation: {report.lineage?.implementation_validation_id ?? "Not admitted"}</p><details><summary>Inspect actual validation and exact references</summary><pre className={styles.identity}>{JSON.stringify({ lineage: report.lineage, validation_report: report.validation_report }, null, 2)}</pre></details></div>}
  </section>;
}
