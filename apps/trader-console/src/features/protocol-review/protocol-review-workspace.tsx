"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ConsoleShell } from "../shell/console-shell";
import { decideProtocol, loadProtocolReview, ProtocolReviewError, type ProtocolDecision, type ProtocolReview } from "./client";
import styles from "./protocol-review-workspace.module.css";

function label(value: string) { return value.replaceAll("_", " ").replace(/^./, (letter) => letter.toUpperCase()); }

function DesignValue({ value }: { value: unknown }) {
  if (value === null || value === undefined) return <span>Not specified</span>;
  if (Array.isArray(value)) return value.length ? <ul className={styles.items}>{value.map((item, index) => <li key={index}><DesignValue value={item} /></li>)}</ul> : <span>None specified</span>;
  if (typeof value === "object") return <dl className={styles.facts}>{Object.entries(value).map(([key, item]) => <div key={key}><dt>{label(key)}</dt><dd><DesignValue value={item} /></dd></div>)}</dl>;
  return <span>{typeof value === "boolean" ? (value ? "Yes" : "No") : String(value)}</span>;
}

const sections = [
  ["evaluation_questions", "Research questions"], ["falsification_criteria", "What would falsify this idea?"],
  ["strategy", "Exact strategy and parameters"], ["risk_managers", "Risk controls"],
  ["datasets", "Data scope and evidence roles"], ["costs", "Cost assumptions"],
  ["initial_portfolio", "Starting portfolio"], ["optimization", "Search and selection plan"],
  ["robustness_requirements", "Required robustness evidence"], ["material_assumptions", "Material assumptions"],
] as const;

export function ProtocolReviewWorkspace({ proposalId, returnCandidateId }: { proposalId: string; returnCandidateId?: string }) {
  const [review, setReview] = useState<ProtocolReview | null>(null);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [rationale, setRationale] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [blocked, setBlocked] = useState(false);
  const [pending, setPending] = useState<ProtocolDecision | null>(null);
  const controller = useRef<AbortController | null>(null);
  const generation = useRef(0);

  const refresh = useCallback(async () => {
    controller.current?.abort();
    const current = new AbortController();
    controller.current = current;
    const token = ++generation.current;
    setLoading(true);
    setError(null);
    try {
      const next = await loadProtocolReview(proposalId, current.signal);
      if (token !== generation.current) return;
      setReview(next);
      setBlocked(false);
      if (next.decision) setPending(null);
    } catch (cause) {
      if (token !== generation.current) return;
      setReview(null);
      setBlocked(true);
      setError(cause instanceof Error ? cause.message : "Proposal evidence is unavailable.");
    } finally { if (token === generation.current) setLoading(false); }
  }, [proposalId]);

  const cancelRequest = useCallback(() => {
    ++generation.current;
    controller.current?.abort();
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => { void refresh(); }, 0);
    return () => { window.clearTimeout(timer); cancelRequest(); };
  }, [refresh, cancelRequest]);

  async function submit(request: ProtocolDecision) {
    controller.current?.abort();
    const current = new AbortController();
    controller.current = current;
    const token = ++generation.current;
    setPending(request);
    setSending(true);
    setError(null);
    try {
      const receipt = await decideProtocol(proposalId, request, current.signal);
      if (token !== generation.current) return;
      setReview((previous) => previous ? { ...previous, decision: receipt, permitted_decisions: [] } : previous);
      setPending(null);
    } catch (cause) {
      if (token !== generation.current) return;
      const changed = cause instanceof ProtocolReviewError && cause.status < 500;
      if (changed) { setBlocked(true); setPending(null); }
      setError(changed ? `${cause.message} Refresh the proposal and review it again before deciding.` :
        "The decision outcome is not confirmed. Refresh to inspect the retained receipt, or retry the exact same request.");
    } finally { if (token === generation.current) setSending(false); }
  }

  function choose(decision: ProtocolDecision["decision"]) {
    if (!review || !rationale.trim() || pending || blocked) return;
    void submit({ ...review.pins, decision, rationale: rationale.trim(), idempotency_key: crypto.randomUUID() });
  }

  return <ConsoleShell><main className={styles.main}>
    <header className={styles.heading}><div><p>EXPERIMENT REVIEW</p><h1>Decide before the experiment runs</h1><p>Review the exact inputs, assumptions and evidence plan. Your decision applies only to this proposal.</p></div>
      <button className={styles.button} disabled={loading || sending} onClick={() => { void refresh(); }}>Refresh proposal</button></header>
    {returnCandidateId && <a href={`/research/candidates/${encodeURIComponent(returnCandidateId)}?proposal_id=${encodeURIComponent(proposalId)}`}>Return to candidate and execution</a>}
    {loading && <p role="status">Loading prospective experiment…</p>}
    {error && <p className={styles.error} role="alert">{error}</p>}
    {review && <div className={styles.grid}>
      <section className={`${styles.card} ${styles.wide}`}><h2>{review.decision ? "Recorded decision" : "Awaiting your decision"}</h2>
        {review.decision ? <><p role="status">Decision: <strong>{label(review.decision.decision)}</strong></p><p>{review.decision.rationale}</p><p>Recorded by {review.decision.operator_id} at {review.decision.decided_at}.</p><p className={styles.identity}>Receipt: {review.decision.decision_id}</p>{review.decision.decision === "revise" && <p>A replacement proposal needs a separate review and approval. This request authorizes no experiment.</p>}</> : <p>No decision is retained for this exact proposal.</p>}
        {(review.limitations ?? []).map((limit) => <p className={styles.notice} key={limit}>{limit}</p>)}
      </section>
      {sections.map(([key, title]) => <section className={styles.card} key={key}><h2>{title}</h2><DesignValue value={review.design[key]} /></section>)}
      <section className={styles.card}><h2>Execution budget and reproducibility</h2><dl className={styles.facts}><dt>Maximum runs</dt><dd><DesignValue value={review.design.max_runs} /></dd><dt>Random seed</dt><dd><DesignValue value={review.design.deterministic_seed} /></dd><dt>Runtime limits</dt><dd><DesignValue value={review.design.runtime_limits} /></dd><dt>Optimizer</dt><dd><DesignValue value={review.design.optimizer_profile} /></dd><dt>Cycle details</dt><dd><DesignValue value={review.design.log_cycle_details} /></dd></dl></section>
      <section className={styles.card}><h2>Exact review identity</h2><dl className={`${styles.facts} ${styles.identity}`}><dt>Owner</dt><dd>{review.owner_id}</dd><dt>Proposal</dt><dd>{review.proposal_id}</dd><dt>Objective</dt><dd>{review.objective_id}</dd><dt>Protocol</dt><dd>{review.protocol_id}</dd><dt>Proposal hash</dt><dd>{review.pins.proposal_sha256}</dd><dt>Design digest</dt><dd>{review.pins.design_digest}</dd><dt>Session</dt><dd>{review.pins.session_id ?? "No session association"}</dd><dt>Session digest</dt><dd>{review.pins.session_digest ?? "Not applicable"}</dd></dl></section>
      {!review.decision && <section className={`${styles.card} ${styles.wide}`}><h2>Your decision</h2><p>Approve these assumptions, deny the proposal, or ask for a revised proposal. Approval records your permission; execution is a separate step.</p>
        <label className={styles.label}>Decision rationale<textarea className={styles.input} value={rationale} onChange={(event) => setRationale(event.target.value)} maxLength={4000} disabled={sending || !!pending} /></label>
        <div className={styles.controls}>{(["approve", "deny", "revise"] as const).map((decision) => <button className={styles.button} key={decision} disabled={loading || sending || blocked || !!pending || !rationale.trim() || !review.permitted_decisions?.includes(decision)} onClick={() => choose(decision)}>{decision === "approve" ? "Approve exact proposal" : decision === "deny" ? "Deny proposal" : "Request revision"}</button>)}</div>
        {pending && !sending && <button className={styles.button} onClick={() => void submit(pending)}>Retry exact decision</button>}
      </section>}
    </div>}
  </main></ConsoleShell>;
}
