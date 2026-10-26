"use client";

import { WorkflowGate } from "../connection/workflow-gate";
import Link from "next/link";

import { ConsoleShell } from "../shell/console-shell";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { getBrief, type BriefResponse } from "../hypotheses/client";
import { loadSavedDataScopes, type SavedDataScope } from "../market-data/client";
import { CandidateRequestError, compareCandidate, createCandidate, loadCandidate, loadComparison, loadImplementations, type Candidate, type CandidateCreate, type Comparison, type ComparisonRequest, type ImplementationOption } from "./client";
import { emptyChoice, ImplementationChoice, requirements, selection, type Choice } from "./implementation-choice";
import { MaintainedImplementationPanel } from "../implementations/maintained-implementation-panel";
import type { MaintainedImplementation } from "../implementations/client";
import { selectedChoice } from "./implementation-choice";
import { ExperimentPanel } from "./experiment-panel";
import styles from "./candidate-workspace.module.css";

export function dataHandoff(scope: SavedDataScope): ComparisonRequest["data_scope"] {
  return { saved_scope_id: scope.saved_scope_id, fingerprint: scope.fingerprint, asset_class: scope.asset_class, symbols: scope.symbols, universe: scope.universe, timeframe: scope.timeframe, interval: scope.interval, start: scope.start, end: scope.end, source_policy: scope.source_policy, manifest_artifact_id: scope.manifest_artifact_id, quality_artifact_id: scope.quality_artifact_id, evidence_status: scope.evidence_status, evidence_reason: scope.evidence_reason };
}
function stringValue(value: unknown): string { return typeof value === "string" ? value : "Not recorded"; }
export function CandidateEvidence({ candidate }: { candidate: Candidate }) {
  const artifacts = [candidate.brief, ...candidate.data_evidence, candidate.strategy_specification, candidate.strategy_validation, candidate.risk_stack_specification, candidate.risk_validation, ...candidate.implementations, ...candidate.implementation_validations];
  return <section className={styles.panel} aria-label="Candidate evidence">
    <h2>Exact candidate</h2><p className={styles.identity}>{candidate.candidate_id}</p>
    <p><strong>{candidate.construction_decision.replaceAll("_", " ")}</strong> · Admission {candidate.status}</p>
    <p>Next decision: {candidate.next_decision}</p>
    <p className={styles.muted}>Admission confirms implementation checks. A separate human-approved protocol is required before execution.</p>
    <details><summary>Inspect pinned intent, Data and implementation lineage</summary><dl className={styles.lineage}>{artifacts.map((item) => <div key={`${item.artifact_type}:${item.artifact_id}`}><dt>{item.artifact_type.replaceAll("_", " ")}</dt><dd>{item.artifact_id}<br />Digest: {item.payload_sha256}{item.source_hash && <><br />Source: {item.source_hash}</>}</dd></div>)}</dl></details>
    {candidate.blockers.map((blocker) => <p key={blocker} role="alert" className={styles.error}>{blocker}</p>)}
    <ul className={styles.muted}>{candidate.limitations.map((item) => <li key={item}>{item}</li>)}</ul>
  </section>;
}
function ComparisonEvidence({ comparison }: { comparison: Comparison }) {
  const records = [comparison.comparison, ...comparison.risk_comparisons];
  return <section className={styles.panel} aria-label="Compatibility review"><h2>Review compatibility</h2><p className={comparison.eligible ? styles.success : styles.error}>{comparison.eligible ? "Declared requirements match the admitted implementations." : "Candidate creation is blocked."}</p>
    {records.map((item, index) => <div key={index}><h3>{index === 0 ? "Strategy" : `Risk manager ${index}`}</h3><ul>{(Array.isArray(item.fields) ? item.fields : []).map((value: Record<string, unknown>, i: number) => <li key={i}>{stringValue(value.field)}: <strong>{stringValue(value.status)}</strong>{typeof value.reason === "string" && ` — ${value.reason}`}</li>)}</ul></div>)}
    <ul>{comparison.blockers.map((item) => <li key={item}>{item}</li>)}</ul><p className={styles.identity}>Retained comparison: {comparison.comparison_id}<br />Digest: {comparison.payload_sha256}</p><ul className={styles.muted}>{comparison.limitations.map((item) => <li key={item}>{item}</li>)}</ul>
  </section>;
}
export function CandidateWorkspace({ candidateId }: { candidateId?: string }) {
  const [brief, setBrief] = useState<BriefResponse | null>(null);
  const [candidate, setCandidate] = useState<Candidate | null>(null);
  const [comparison, setComparison] = useState<Comparison | null>(null);
  const [scopes, setScopes] = useState<SavedDataScope[]>([]);
  const [scopeId, setScopeId] = useState("");
  const [strategies, setStrategies] = useState<ImplementationOption[]>([]);
  const [risks, setRisks] = useState<ImplementationOption[]>([]);
  const [more, setMore] = useState({ scopes: false, strategy: false, risk_manager: false });
  const [strategy, setStrategy] = useState<Choice>(emptyChoice);
  const [riskChoices, setRiskChoices] = useState<Choice[]>([emptyChoice()]);
  const [nextDecision, setNextDecision] = useState("");
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<CandidateCreate | null>(null);
  const [reload, setReload] = useState(0);
  const active = useRef<AbortController | null>(null);
  function begin() { active.current?.abort(); const controller = new AbortController(); active.current = controller; setBusy(true); setError(null); return { controller, signal: AbortSignal.any([controller.signal, AbortSignal.timeout(15_000)]) }; }
  useEffect(() => {
    const controller = new AbortController(); active.current = controller;
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(15_000)]);
    async function initialize() {
      try {
        await Promise.resolve(); if (controller.signal.aborted) return; setBusy(true); setError(null);
        if (candidateId) {
          const result = await loadCandidate(signal, candidateId);
          const retained = result.catalogue_comparison.human_review as { comparison_id?: string } | undefined;
          const reviewed = retained?.comparison_id ? await loadComparison(signal, retained.comparison_id) : null;
          if (!controller.signal.aborted) { setCandidate(result); setComparison(reviewed); }
        } else {
          const query = new URLSearchParams(window.location.search);
          const briefId = query.get("brief_id"); const revision = Number(query.get("revision"));
          if (!briefId || !Number.isInteger(revision) || revision < 1) throw new Error("Open an accepted hypothesis revision and choose Create candidate.");
          const intent = await getBrief(signal, briefId, revision);
          if (intent.hypothesis_brief.status !== "accepted") throw new Error("Explicitly accept the hypothesis before selecting a candidate.");
          if (intent.hypothesis_brief.data_requirements.length !== 1 || intent.hypothesis_brief.data_requirements[0]?.symbols.length !== 1) throw new Error("This protocol workflow requires one data requirement with one symbol. Revise the hypothesis before creating a candidate.");
          const [data, strategyPage, riskPage] = await Promise.all([loadSavedDataScopes(signal), loadImplementations(signal, "strategy"), loadImplementations(signal, "risk_manager")]);
          if (!controller.signal.aborted) { setBrief(intent); setScopes(data.items); setStrategies(strategyPage.items); setRisks(riskPage.items); setMore({ scopes: data.page.has_more, strategy: strategyPage.page.has_more, risk_manager: riskPage.page.has_more }); }
        }
      } catch (failure) { if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : "Could not load candidate evidence."); }
      finally { if (!controller.signal.aborted) setBusy(false); }
    }
    void initialize(); return () => controller.abort();
  }, [candidateId, reload]);
  async function loadMore(kind: "strategy" | "risk_manager" | "scopes") {
    const { controller, signal } = begin();
    try {
      if (kind === "scopes") { const result = await loadSavedDataScopes(signal, scopes.length); if (!controller.signal.aborted) { setScopes([...scopes, ...result.items]); setMore({ ...more, scopes: result.page.has_more }); } }
      else { const current = kind === "strategy" ? strategies : risks; const result = await loadImplementations(signal, kind, current.length); if (!controller.signal.aborted) { if (kind === "strategy") setStrategies([...current, ...result.items]); else setRisks([...current, ...result.items]); setMore({ ...more, [kind]: result.page.has_more }); } }
    } catch (failure) { if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : "Could not load more choices."); }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  async function adoptAdmission(profile: MaintainedImplementation) {
    const { controller, signal } = begin(); setComparison(null); setPending(null);
    try {
      const page = await loadImplementations(signal, profile.implementation_kind);
      if (controller.signal.aborted) return;
      const option = page.items.find((item) => item.implementation_version_id === profile.implementation_version_id);
      if (!option || option.status !== "admitted") throw new Error("The admitted version is unavailable in candidate discovery. Reload evidence and validate again.");
      if (profile.implementation_kind === "strategy") { setStrategies(page.items); setStrategy({ ...selectedChoice(option), portfolioMode: strategy.portfolioMode, capabilities: strategy.capabilities }); }
      else { setRisks(page.items); setRiskChoices([{ ...selectedChoice(option), portfolioMode: riskChoices[0]?.portfolioMode ?? "", capabilities: riskChoices[0]?.capabilities ?? "" }, ...riskChoices.slice(1)]); }
      setMore((current) => ({ ...current, [profile.implementation_kind]: page.page.has_more }));
    } catch (failure) { if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : "Could not reopen admitted implementation."); }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  async function compare(event: FormEvent) {
    event.preventDefault(); const { controller, signal } = begin(); setComparison(null);
    try {
      const scope = scopes.find((item) => item.saved_scope_id === scopeId);
      if (!brief || !scope) throw new Error("Select an exact active saved Data scope.");
      const body: ComparisonRequest = { brief_handoff: brief.downstream_handoff, data_scope: dataHandoff(scope), strategy: selection(strategies, strategy), risk_managers: riskChoices.map((choice) => selection(risks, choice)), requirements: requirements(strategy), risk_requirements: riskChoices.map(requirements) };
      const result = await compareCandidate(signal, body); if (!controller.signal.aborted) setComparison(result);
    } catch (failure) { if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : "Could not compare selections."); }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  async function create() {
    if (!comparison) return;
    const body = pending ?? { comparison_id: comparison.comparison_id, comparison_payload_sha256: comparison.payload_sha256, next_decision: nextDecision.trim() };
    const { controller, signal } = begin(); setPending(body);
    try { const result = await createCandidate(signal, body); if (!controller.signal.aborted) { setCandidate(result.candidate); setPending(null); window.history.replaceState(null, "", `/research/candidates/${encodeURIComponent(result.candidate.candidate_id)}`); } }
    catch (failure) { if (!controller.signal.aborted) { if (failure instanceof CandidateRequestError && failure.status < 500) setPending(null); setError(failure instanceof Error ? failure.message : "Creation was interrupted. Retry the same request."); } }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  return <ConsoleShell><main className={styles.main}><header className={styles.header}><span className={styles.eyebrow}>FORMAL RESEARCH / CANDIDATE</span><h1>{candidate ? "Review candidate" : "Choose what to test"}</h1><p className={styles.muted}>Select data and validated implementations for an accepted hypothesis. A separate protocol approval is required before this workflow can execute.</p><a href="/research">Hypotheses</a> · <Link href="/experiments">Open experiments for a direct backtest</Link></header>
    {busy && <p role="status">Loading or validating exact evidence…</p>}
    {error && <div role="alert" className={styles.error}>{error}{!pending && <button type="button" disabled={busy} onClick={() => setReload((value) => value + 1)}>Reload evidence</button>}</div>}
    {candidate ? <CandidateEvidence candidate={candidate} /> : brief && <WorkflowGate required={["hypotheses", "candidates", "strategy_admission", "proposals", "protocol_reviews", "research_commands"]}>
      <section className={styles.panel}><h2>Accepted intent</h2><p>{brief.hypothesis_brief.question}</p><p>Falsifier: {brief.hypothesis_brief.falsifier}</p><a href={`/research?brief_id=${encodeURIComponent(brief.hypothesis_brief.brief_id)}&revision=${brief.hypothesis_brief.revision}`}>Review accepted revision {brief.hypothesis_brief.revision}</a></section>
      <section className={styles.panel}><h2>Validate maintained implementations</h2><p className={styles.muted}>Choose and validate maintained source to make its exact admitted version available below. Accepted intent and separate protocol approval retain their existing requirements.</p><div className={styles.grid}>
        <MaintainedImplementationPanel kind="strategy" disabled={busy || Boolean(pending)} onLineage={() => { setComparison(null); setStrategy(emptyChoice()); }} onAdmitted={(profile) => void adoptAdmission(profile)} />
        <MaintainedImplementationPanel kind="risk_manager" disabled={busy || Boolean(pending)} onLineage={() => { setComparison(null); setRiskChoices([emptyChoice()]); }} onAdmitted={(profile) => void adoptAdmission(profile)} />
      </div></section>
      <form onSubmit={compare}><fieldset disabled={busy || Boolean(pending)} onChange={() => setComparison(null)}>
        <section className={styles.panel}><h2>Exact Data scope</h2><p className={styles.muted}>This experiment path supports one symbol in one Data requirement. Save matching producer evidence in <a href="/data">Market data</a> first.</p>
          <label className={styles.field}>Saved Data scope<select required value={scopeId} onChange={(event) => setScopeId(event.target.value)}><option value="">Choose saved evidence</option>{scopes.map((scope) => <option key={scope.saved_scope_id} value={scope.saved_scope_id} disabled={scope.evidence_status !== "active" || scope.symbols.length !== 1}>{scope.name} · {scope.symbols.join(", ")} · {scope.timeframe} · {scope.evidence_status}</option>)}</select></label>
          {scopeId && scopes.filter((scope) => scope.saved_scope_id === scopeId).map((scope) => <p key={scopeId} className={styles.identity}>{scope.start} → {scope.end}<br />Provider: {scope.source_policy.provider} · source: {scope.source_policy.source ?? "Unspecified"}<br />Manifest: {scope.manifest_artifact_id} · quality: {scope.quality_artifact_id}</p>)}
          {more.scopes && <button type="button" onClick={() => void loadMore("scopes")}>More saved scopes</button>}
        </section>
        <section className={styles.panel}><h2>Implementation choices</h2><ImplementationChoice label="Strategy" options={strategies} value={strategy} onChange={setStrategy} />{more.strategy && <button type="button" onClick={() => void loadMore("strategy")}>More strategies</button>}
          {riskChoices.map((choice, index) => <div key={index}><ImplementationChoice label={`Risk manager ${index + 1}`} options={risks} value={choice} onChange={(value) => setRiskChoices(riskChoices.map((item, i) => i === index ? value : item))} />{riskChoices.length > 1 && <button type="button" onClick={() => { setRiskChoices(riskChoices.filter((_, i) => i !== index)); setComparison(null); }}>Remove risk manager {index + 1}</button>}</div>)}
          <div className={styles.actions}><button type="button" disabled={riskChoices.length >= 32} onClick={() => { setRiskChoices([...riskChoices, emptyChoice()]); setComparison(null); }}>Add risk manager</button>{more.risk_manager && <button type="button" onClick={() => void loadMore("risk_manager")}>More risk managers</button>}</div>
        </section><button className={styles.primary} disabled={brief.hypothesis_brief.data_requirements.length !== 1}>Compare exact selections</button>
      </fieldset></form>
      {comparison && <><ComparisonEvidence comparison={comparison} /><section className={styles.panel}><label className={styles.field}>What decision should the experiment inform?<textarea required disabled={busy || Boolean(pending)} value={nextDecision} onChange={(event) => setNextDecision(event.target.value)} /></label><button type="button" className={styles.primary} disabled={busy || !comparison.eligible || (!pending && !nextDecision.trim())} onClick={() => void create()}>{pending ? "Retry same candidate creation" : "Create reviewed candidate"}</button></section></>}
    </WorkflowGate>}
    {candidate && comparison && <ExperimentPanel candidate={candidate} comparison={comparison} />}
  </main></ConsoleShell>;
}
