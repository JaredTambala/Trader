"use client";

import { WorkflowGate } from "../connection/workflow-gate";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { loadProtocolReview, type ProtocolReview } from "../protocol-review/client";
import { CandidateRequestError, executeCandidate, loadCandidateExecution, proposeExperiment, type Candidate, type Comparison, type Execution, type ExecutionRequest, type ProposalRequest } from "./client";
import styles from "./candidate-workspace.module.css";

function retainLocation(candidateId: string, proposalId: string, jobId?: string) {
  const query = new URLSearchParams({ proposal_id: proposalId });
  if (jobId) query.set("job_id", jobId);
  window.history.replaceState(null, "", `/research/candidates/${encodeURIComponent(candidateId)}?${query}`);
}
export function ExperimentPanel({ candidate, comparison }: { candidate: Candidate; comparison: Comparison }) {
  const [proposalId, setProposalId] = useState("");
  const [review, setReview] = useState<ProtocolReview | null>(null);
  const [execution, setExecution] = useState<Execution | null>(null);
  const [pendingProposal, setPendingProposal] = useState<ProposalRequest | null>(null);
  const [pendingExecution, setPendingExecution] = useState<ExecutionRequest | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [assumptions, setAssumptions] = useState({ initial_cash: "10000", commission_per_order: "", slippage_bps: "", max_bars: "10000", deterministic_seed: "0" });
  const [acknowledged, setAcknowledged] = useState(false);
  const active = useRef<AbortController | null>(null);
  function begin() { active.current?.abort(); const controller = new AbortController(); active.current = controller; setBusy(true); setError(null); return { controller, signal: AbortSignal.any([controller.signal, AbortSignal.timeout(15_000)]) }; }
  useEffect(() => {
    const controller = new AbortController(); active.current = controller;
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(15_000)]);
    async function restore() {
      try {
        const query = new URLSearchParams(window.location.search); const id = query.get("proposal_id"); const jobId = query.get("job_id");
        if (id) {
          const result = await loadProtocolReview(id, signal);
          const job = jobId ? await loadCandidateExecution(signal, candidate.candidate_id, jobId) : null;
          if (!controller.signal.aborted) { setProposalId(id); setReview(result); setExecution(job); }
        }
      } catch (failure) { if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : "Could not reopen exact experiment evidence."); }
      finally { if (!controller.signal.aborted) setBusy(false); }
    }
    void restore(); return () => controller.abort();
  }, [candidate.candidate_id]);
  async function propose(event?: FormEvent) {
    event?.preventDefault(); const { controller, signal } = begin();
    const body: ProposalRequest = pendingProposal ?? { idempotency_key: crypto.randomUUID(), candidate_payload_sha256: candidate.candidate.payload_sha256, brief_payload_sha256: candidate.brief.payload_sha256, data_scope: comparison.inputs.data_scope, initial_cash: Number(assumptions.initial_cash), currency: "USD", commission_per_order: Number(assumptions.commission_per_order), slippage_bps: Number(assumptions.slippage_bps), max_bars: Number(assumptions.max_bars), deterministic_seed: Number(assumptions.deterministic_seed), max_runs: 1, claim_scope: "exploratory_single_backtest" };
    setPendingProposal(body);
    try {
      const result = await proposeExperiment(signal, candidate.candidate_id, body);
      if (controller.signal.aborted) return;
      // Retain the successful command before a separate read can fail.
      setProposalId(result.proposal_id); setPendingProposal(null); retainLocation(candidate.candidate_id, result.proposal_id);
      const current = await loadProtocolReview(result.proposal_id, signal); if (!controller.signal.aborted) setReview(current);
    } catch (failure) { if (!controller.signal.aborted) { if (failure instanceof CandidateRequestError && failure.status < 500) setPendingProposal(null); setError(failure instanceof Error ? failure.message : "Proposal outcome is uncertain. Retry the same request."); } }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  async function refresh() {
    const { controller, signal } = begin();
    try {
      const current = await loadProtocolReview(proposalId, signal);
      const job = execution ? await loadCandidateExecution(signal, candidate.candidate_id, execution.job_id) : null;
      if (!controller.signal.aborted) { setReview(current); if (job) setExecution(job); }
    } catch (failure) { if (!controller.signal.aborted) { setReview(null); setError(failure instanceof Error ? failure.message : "Could not refresh exact evidence."); } }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  async function execute() {
    if (!review?.decision || review.decision.decision !== "approve" || !review.decision.protocol_id || !review.decision.protocol_sha256) return;
    const body = pendingExecution ?? { candidate_sha256: candidate.candidate.payload_sha256, proposal_id: review.proposal_id, proposal_sha256: review.pins.proposal_sha256, approved_protocol_id: review.decision.protocol_id, approved_protocol_sha256: review.decision.protocol_sha256 };
    const { controller, signal } = begin(); setPendingExecution(body);
    try { const result = await executeCandidate(signal, candidate.candidate_id, body); if (!controller.signal.aborted) { setExecution(result); setPendingExecution(null); retainLocation(candidate.candidate_id, proposalId, result.job_id); } }
    catch (failure) { if (!controller.signal.aborted) { if (failure instanceof CandidateRequestError && failure.status < 500) setPendingExecution(null); setError(failure instanceof Error ? failure.message : "Submission outcome is uncertain. Retry the same submission."); } }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  const runRef = execution?.produced_artifact_refs.find((item) => item.artifact_type === "backtest_run");
  return <section className={styles.panel} aria-label="Prospective experiment"><h2>Design the experiment before running it</h2>
    <p className={styles.muted}>One exploratory backtest using this candidate’s exact parameters and Data. This does not test generalization, reserve a holdout, or establish statistical significance.</p>
    {error && <p role="alert" className={styles.error}>{error}</p>}
    {busy && <p role="status">Checking experiment evidence…</p>}
    <WorkflowGate required={["proposals", "protocol_reviews", "research_commands"]}>
    {!proposalId && <form onSubmit={propose}><fieldset disabled={busy || Boolean(pendingProposal)}><div className={styles.grid}>
      {([['initial_cash', 'Initial cash (USD)', '0.01'], ['commission_per_order', 'Commission per order (USD)', '0'], ['slippage_bps', 'Slippage (basis points)', '0'], ['max_bars', 'Maximum bars', '1'], ['deterministic_seed', 'Deterministic seed', '0']] as const).map(([key, label, minimum]) => <label key={key} className={styles.field}>{label}<input required type="number" min={minimum} max={key === "max_bars" ? 1000000 : key === "deterministic_seed" ? 2147483647 : undefined} step={key === "max_bars" || key === "deterministic_seed" ? 1 : "any"} value={assumptions[key]} onChange={(event) => setAssumptions({ ...assumptions, [key]: event.target.value })} /></label>)}
    </div><label><input type="checkbox" checked={acknowledged} onChange={(event) => setAcknowledged(event.target.checked)} /> I intend one exploratory backtest, with no confirmatory claim.</label><div className={styles.actions}><button className={styles.primary} disabled={!acknowledged || !comparison.eligible}>Create prospective proposal</button></div></fieldset></form>}
    {pendingProposal && !busy && <button type="button" onClick={() => void propose()}>Retry exact proposal</button>}
    {proposalId && <><p className={styles.identity}>Proposal: {proposalId}</p><p>Human decision: <strong>{review?.decision?.decision ?? "Awaiting approval"}</strong></p><div className={styles.actions}>
      <a className={styles.link} href={`/research/protocols/${encodeURIComponent(proposalId)}?candidate_id=${encodeURIComponent(candidate.candidate_id)}`}>Review and decide on this proposal</a>
      {!execution && <button type="button" className={styles.primary} disabled={busy || !comparison.eligible || candidate.blockers.length > 0 || review?.decision?.decision !== "approve"} onClick={() => void execute()}>{pendingExecution ? "Retry exact submission" : "Run this approved candidate"}</button>}
    </div></>}
    </WorkflowGate>
    {proposalId && <button type="button" disabled={busy} onClick={() => void refresh()}>Refresh approval and execution</button>}
    {execution && <div aria-label="Candidate execution receipt"><h3>Execution: {execution.status}</h3><p className={styles.identity}>Job: {execution.job_id}<br />Request: {execution.request_ref}<br />Digest: {execution.request_digest}</p><p>Attempt {execution.attempt} · Requested by {execution.requested_by}</p>
      {execution.status === "queued" && <p>A separately configured Research worker must claim this job. Refresh to inspect progress.</p>}
      {execution.status === "running" && <p>The worker is executing the pinned request. Refresh to inspect progress.</p>}
      {[...execution.blockers, ...execution.warnings].map((issue, index) => <p key={index} className={styles.error}>{issue.code}: {issue.message}</p>)}
      {runRef && <a className={styles.link} href={`/backtests?run_id=${encodeURIComponent(runRef.artifact_id)}`}>Review this exact backtest run</a>}
    </div>}
  </section>;
}
