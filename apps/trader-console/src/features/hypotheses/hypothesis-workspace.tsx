"use client";

import { WorkflowGate } from "../connection/workflow-gate";
import Link from "next/link";

import { ConsoleShell } from "../shell/console-shell";

import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  BriefRequestError, getBrief, listBriefs, saveBrief,
  type BriefList, type BriefRequest, type BriefResponse,
} from "./client";
import styles from "./hypothesis-workspace.module.css";

const requirement = (): BriefRequest["data_requirements"][number] => ({
  symbols: [], asset_class: "", timeframe: "", start: "", end: "", source: null,
});
const blank = (): BriefRequest => ({
  brief_id: crypto.randomUUID(), revision: 1, status: "proposed", supersedes_id: null,
  question: "", mechanism: "", falsifier: "",
  scope: { universe: "", timeframe: "", start: "", end: "", asset_class: null, source_policy: null, symbols: [], excluded_symbols: [] },
  data_requirements: [requirement()], strategy_intent: "", risk_intent: "",
  expected_evidence: [], assumptions: [],
  decision_rules: { supports: "", falsified: "", inconclusive: "" },
});
const lines = (value: string) => value.split("\n");
const symbols = (value: string) => value.split(",").map((item) => item.trim());
const requestFrom = (record: BriefResponse): BriefRequest => {
  const value = record.hypothesis_brief;
  return {
    brief_id: value.brief_id, revision: value.revision, question: value.question,
    mechanism: value.mechanism, falsifier: value.falsifier, scope: value.scope,
    data_requirements: value.data_requirements, strategy_intent: value.strategy_intent,
    risk_intent: value.risk_intent, expected_evidence: value.expected_evidence,
    assumptions: value.assumptions, decision_rules: value.decision_rules,
    supersedes_id: value.supersedes_id, status: value.status,
  };
};

function Field({ label, value, onChange, multiline = false, required = true, hint }: {
  label: string; value: string; onChange: (value: string) => void; multiline?: boolean; required?: boolean; hint?: string;
}) {
  return <label className={styles.field}>
    <span>{label}</span>
    {multiline
      ? <textarea required={required} value={value} onChange={(event) => onChange(event.target.value)} />
      : <input required={required} value={value} onChange={(event) => onChange(event.target.value)} />}
    {hint && <small>{hint}</small>}
  </label>;
}

export function HypothesisWorkspace() {
  const [draft, setDraft] = useState<BriefRequest>(blank);
  const [record, setRecord] = useState<BriefResponse | null>(null);
  const [latestRevision, setLatestRevision] = useState(0);
  const [listing, setListing] = useState<BriefList | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [pending, setPending] = useState<BriefRequest | null>(null);
  const active = useRef<AbortController | null>(null);
  const dirty = record !== null && JSON.stringify(draft) !== JSON.stringify(requestFrom(record));
  const historical = record !== null && record.hypothesis_brief.revision < latestRevision;

  function begin() {
    active.current?.abort();
    const controller = new AbortController();
    active.current = controller;
    setBusy(true); setError(null); setNotice(null);
    return { controller, signal: AbortSignal.any([controller.signal, AbortSignal.timeout(10_000)]) };
  }
  function show(result: BriefResponse, latest: number) {
    setRecord(result); setDraft(requestFrom(result)); setLatestRevision(latest); setPending(null);
    const query = new URLSearchParams({ brief_id: result.hypothesis_brief.brief_id, revision: String(result.hypothesis_brief.revision) });
    window.history.replaceState(null, "", `/research?${query}`);
  }
  async function refreshList(offset = 0) {
    const { controller, signal } = begin();
    try { const response = await listBriefs(signal, offset); if (!controller.signal.aborted) setListing(response); }
    catch (failure) { if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : "Could not load hypotheses."); }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  async function open(briefId: string, revision?: number) {
    const { controller, signal } = begin();
    try {
      const response = await getBrief(signal, briefId, revision);
      const latest = revision === undefined ? response : await getBrief(signal, briefId);
      if (!controller.signal.aborted) show(response, latest.hypothesis_brief.revision);
    } catch (failure) { if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : "Could not reopen this revision."); }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  useEffect(() => {
    const controller = new AbortController();
    active.current = controller;
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(10_000)]);
    const query = new URLSearchParams(window.location.search);
    const briefId = query.get("brief_id");
    const revision = query.get("revision");
    async function load() {
      try {
        if (briefId) {
          const response = await getBrief(signal, briefId, revision ? Number(revision) : undefined);
          const latest = revision ? await getBrief(signal, briefId) : response;
          if (!controller.signal.aborted) show(response, latest.hypothesis_brief.revision);
        } else {
          const response = await listBriefs(signal);
          if (!controller.signal.aborted) setListing(response);
        }
      } catch (failure) {
        if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : "Could not load hypotheses.");
      } finally { if (!controller.signal.aborted) setBusy(false); }
    }
    void load();
    return () => active.current?.abort();
    // Mount reads the exact shareable revision once; later navigation is explicit.
  }, []);

  function edit<K extends keyof BriefRequest>(key: K, value: BriefRequest[K]) {
    setDraft((current) => ({ ...current, [key]: value })); setNotice(null);
  }
  async function persist(payload: BriefRequest) {
    const { controller, signal } = begin();
    setPending(payload);
    try {
      const response = await saveBrief(signal, payload);
      if (!controller.signal.aborted) {
        show(response, response.hypothesis_brief.revision);
        setNotice(response.hypothesis_brief.status === "accepted"
          ? "Hypothesis accepted. Its exact revision is ready for a candidate handoff."
          : "Hypothesis saved. Review the question and decision rules before accepting it.");
      }
    } catch (failure) {
      if (!controller.signal.aborted) {
        if (failure instanceof BriefRequestError && failure.status < 500) setPending(null);
        setError(failure instanceof Error ? failure.message : "The save outcome is unknown. Retry the same request to recover it.");
      }
    } finally { if (!controller.signal.aborted) setBusy(false); }
  }
  function revisionPayload(status: BriefRequest["status"]): BriefRequest {
    const current = record?.hypothesis_brief;
    return {
      ...draft, revision: current ? current.revision + 1 : 1, supersedes_id: current?.artifact_id ?? null, status,
      scope: { ...draft.scope, symbols: draft.scope.symbols?.filter(Boolean), excluded_symbols: draft.scope.excluded_symbols?.filter(Boolean) },
      data_requirements: draft.data_requirements.map((item) => ({ ...item, symbols: item.symbols.filter(Boolean) })),
      expected_evidence: draft.expected_evidence.map((item) => item.trim()).filter(Boolean),
      assumptions: draft.assumptions.map((item) => item.trim()).filter(Boolean),
    };
  }
  function submit(event: FormEvent) { event.preventDefault(); void persist(revisionPayload("proposed")); }
  function startNew() {
    active.current?.abort(); setBusy(false); setRecord(null); setDraft(blank());
    setLatestRevision(0); setPending(null); setError(null); setNotice(null);
    window.history.replaceState(null, "", "/research");
  }

  return <ConsoleShell><main className={styles.main}>
    <header className={styles.header}>
      <p className={styles.eyebrow}>FORMAL RESEARCH / HYPOTHESIS</p>
      <h1>Formal research hypotheses</h1>
      <p className={styles.muted}>Record a hypothesis, accept its exact revision, then prepare a protocol for explicit approval before execution. For a direct backtest, open Experiments, select data and configure a run.</p>
      <Link href="/experiments">Open experiments</Link>
      <p className={styles.muted}>The Console protocol workflow supports one data requirement containing one symbol. Broader hypotheses can be saved and revised here; their candidate execution is unavailable in this workflow.</p>
    </header>
    <section className={styles.panel} aria-label="Saved hypotheses">
      <h2>Your hypotheses</h2>
      <div className={styles.actions}>
        <button disabled={busy || pending !== null} onClick={() => void refreshList()}>Refresh hypotheses</button>
        <button disabled={busy || pending !== null} onClick={startNew}>New hypothesis</button>
      </div>
      {listing?.items.length === 0 && <p className={styles.muted}>No saved hypotheses yet. Start with your question below.</p>}
      <ul className={styles.saved}>{listing?.items.map((item) => <li key={item.hypothesis_brief.brief_id}>
        <span>{item.hypothesis_brief.question}<br /><small className={styles.muted}>Revision {item.hypothesis_brief.revision} · {item.hypothesis_brief.status}</small></span>
        <button disabled={busy || pending !== null} onClick={() => void open(item.hypothesis_brief.brief_id)}>Open hypothesis</button>
      </li>)}</ul>
      {listing && <div className={styles.actions}>
        <button disabled={busy || pending !== null || listing.page.offset === 0} onClick={() => void refreshList(Math.max(0, listing.page.offset - 20))}>Previous page</button>
        <button disabled={busy || pending !== null || !listing.page.has_more} onClick={() => void refreshList(listing.page.offset + 20)}>Next page</button>
      </div>}
    </section>
    {busy && <p role="status">Loading or saving your hypothesis…</p>}
    {error && <p role="alert" className={styles.error}>{error}</p>}
    {notice && <p role="status" className={styles.success}>{notice}</p>}
    {pending && !busy && <section className={styles.panel}>
      <h2>Confirm the save outcome</h2>
      <p>The response was interrupted. Keep this exact request until the saved revision is recovered.</p>
      <button onClick={() => void persist(pending)}>Retry same save</button>
    </section>}
    {record && <section className={styles.panel}>
      <h2>Revision {record.hypothesis_brief.revision} · {record.hypothesis_brief.status}</h2>
      <p className={styles.identity}>Owned by {record.hypothesis_brief.requested_by}<br />Reference: {record.downstream_handoff.brief_ref.artifact_id}</p>
      <p className={styles.muted}>{historical ? "You are viewing an immutable historical revision. Open the latest revision to make a new decision." : "Edits create a new revision. Previously saved research intent remains unchanged."}</p>
      <div className={styles.actions}>
        <button disabled={busy || pending !== null || record.hypothesis_brief.revision === 1} onClick={() => void open(record.hypothesis_brief.brief_id, record.hypothesis_brief.revision - 1)}>Previous revision</button>
        <button disabled={busy || pending !== null} onClick={() => void open(record.hypothesis_brief.brief_id)}>Open latest revision</button>
        <a className={styles.link} href={`/research?brief_id=${encodeURIComponent(record.hypothesis_brief.brief_id)}&revision=${record.hypothesis_brief.revision}`}>Link to this revision</a>
      </div>
    </section>}
    <WorkflowGate required={["hypotheses"]}><form onSubmit={submit}>
      <fieldset disabled={busy || pending !== null || historical}>
        <section className={styles.panel}>
          <h2>Question and falsifier</h2>
          <Field label="Research question" value={draft.question} onChange={(value) => edit("question", value)} multiline />
          <Field label="Expected mechanism" value={draft.mechanism} onChange={(value) => edit("mechanism", value)} multiline />
          <Field label="What would falsify the hypothesis?" value={draft.falsifier} onChange={(value) => edit("falsifier", value)} multiline />
        </section>
        <section className={styles.panel}>
          <h2>Intended scope</h2>
          <p className={styles.muted}>This records the intended data requirements. Data fitness and availability are checked separately.</p>
          <div className={styles.grid}>
            {([['universe', 'Universe'], ['timeframe', 'Timeframe'], ['start', 'Scope start (UTC ISO 8601)'], ['end', 'Scope end (UTC ISO 8601)'], ['asset_class', 'Asset class (optional)'], ['source_policy', 'Source policy (optional)']] as const).map(([key, label]) => <Field key={key} label={label} value={draft.scope[key] ?? ""} required={key !== "asset_class" && key !== "source_policy"} onChange={(value) => edit("scope", { ...draft.scope, [key]: value || (key === "asset_class" || key === "source_policy" ? null : "") })} />)}
            <Field label="Included symbols (optional, comma separated)" required={false} value={draft.scope.symbols?.join(", ") ?? ""} onChange={(value) => edit("scope", { ...draft.scope, symbols: symbols(value) })} />
            <Field label="Excluded symbols (optional, comma separated)" required={false} value={draft.scope.excluded_symbols?.join(", ") ?? ""} onChange={(value) => edit("scope", { ...draft.scope, excluded_symbols: symbols(value) })} />
          </div>
          {draft.data_requirements.map((item, index) => <div className={styles.requirements} key={index}>
            <h3>Data requirement {index + 1}</h3>
            <div className={styles.grid}>
              <Field label={`Symbols ${index + 1} (comma separated)`} value={item.symbols.join(", ")} onChange={(value) => edit("data_requirements", draft.data_requirements.map((row, i) => i === index ? { ...row, symbols: symbols(value) } : row))} />
              {([['asset_class', 'Asset class'], ['timeframe', 'Timeframe'], ['start', 'Start (UTC ISO 8601)'], ['end', 'End (UTC ISO 8601)'], ['source', 'Source (optional)']] as const).map(([key, label]) => <Field key={key} label={`${label} ${index + 1}`} required={key !== "source"} value={item[key] ?? ""} onChange={(value) => edit("data_requirements", draft.data_requirements.map((row, i) => i === index ? { ...row, [key]: value || (key === "source" ? null : "") } : row))} />)}
            </div>
            <button type="button" disabled={draft.data_requirements.length === 1} onClick={() => edit("data_requirements", draft.data_requirements.filter((_, i) => i !== index))}>Remove requirement {index + 1}</button>
          </div>)}
          <div className={styles.actions}><button type="button" disabled={draft.data_requirements.length >= 20} onClick={() => edit("data_requirements", [...draft.data_requirements, requirement()])}>Add data requirement</button></div>
        </section>
        <section className={styles.panel}>
          <h2>Implementation intent and evidence</h2>
          <Field label="Strategy intent" value={draft.strategy_intent} onChange={(value) => edit("strategy_intent", value)} multiline />
          <Field label="Risk controls intent" value={draft.risk_intent} onChange={(value) => edit("risk_intent", value)} multiline />
          <Field label="Expected evidence (one item per line)" value={draft.expected_evidence.join("\n")} onChange={(value) => edit("expected_evidence", lines(value))} multiline />
          <Field label="Assumptions (one item per line)" value={draft.assumptions.join("\n")} onChange={(value) => edit("assumptions", lines(value))} multiline />
        </section>
        <section className={styles.panel}>
          <h2>Decide before seeing results</h2>
          {Object.entries(draft.decision_rules).map(([key, value]) => <Field key={key} label={`Next action if ${key}`} value={value} onChange={(text) => edit("decision_rules", { ...draft.decision_rules, [key]: text })} multiline />)}
          <div className={styles.actions}>
            <button className={styles.primary} type="submit">Save proposed revision</button>
            <button type="button" disabled={!record || dirty || record.hypothesis_brief.status === "accepted"} onClick={() => void persist(revisionPayload("accepted"))}>Accept saved hypothesis</button>
          </div>
          {dirty && <p className={styles.muted}>Save your changes before accepting the hypothesis.</p>}
        </section>
      </fieldset>
    </form></WorkflowGate>
    {record?.hypothesis_brief.status === "accepted" && !dirty && !pending && <section className={styles.panel}>
      <h2>Choose what to test</h2>
      <p className={styles.muted}>Use this exact accepted revision to select Data and independently admitted strategy and risk implementations.</p>
      {record.hypothesis_brief.data_requirements.length === 1 && record.hypothesis_brief.data_requirements[0]?.symbols.length === 1
        ? <a className={styles.link} href={`/research/candidates/new?brief_id=${encodeURIComponent(record.hypothesis_brief.brief_id)}&revision=${record.hypothesis_brief.revision}`}>Create candidate from this revision</a>
        : <p role="status">Candidate execution requires one data requirement with one symbol. Save a revised hypothesis to use this protocol workflow.</p>}
    </section>}
  </main></ConsoleShell>;
}
