import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ExperimentPanel } from "../src/features/candidates/experiment-panel";
import { executeCandidate, loadCandidateExecution, proposeExperiment, type Candidate, type Comparison, type Execution } from "../src/features/candidates/client";
import { loadProtocolReview, type ProtocolReview } from "../src/features/protocol-review/client";

vi.mock("../src/features/candidates/client", async (original) => ({ ...await original<typeof import("../src/features/candidates/client")>(), executeCandidate: vi.fn(), loadCandidateExecution: vi.fn(), proposeExperiment: vi.fn() }));
vi.mock("../src/features/protocol-review/client", () => ({ loadProtocolReview: vi.fn() }));
const digest = "a".repeat(64);
const candidate = { candidate_id: "candidate-1", candidate: { payload_sha256: digest }, brief: { payload_sha256: "b".repeat(64) }, blockers: [] } as unknown as Candidate;
const comparison = { eligible: true, inputs: { data_scope: { saved_scope_id: "scope-1", fingerprint: digest, manifest_artifact_id: "manifest-1", quality_artifact_id: "quality-1" } } } as unknown as Comparison;
const review: ProtocolReview = { proposal_id: "proposal-1", objective_id: "objective-1", owner_id: "human:researcher", pins: { proposal_sha256: "c".repeat(64), design_digest: "d".repeat(64) }, protocol_id: "protocol-1", design: {}, permitted_decisions: ["approve", "deny", "revise"], limitations: [] };
const approved: ProtocolReview = { ...review, permitted_decisions: [], decision: { decision_id: "decision-1", proposal_id: "proposal-1", pins: review.pins, decision: "approve", rationale: "Test this exact exploratory design", operator_id: "human:researcher", decided_at: "2026-10-14T10:00:00Z", protocol_id: "protocol-1", protocol_sha256: "e".repeat(64) } };
const execution: Execution = { candidate_id: "candidate-1", candidate_sha256: digest, proposal_id: "proposal-1", job_id: "job-1", request_ref: "request-1", request_digest: "f".repeat(64), status: "queued", attempt: 0, requested_by: "human:researcher", actor: "human:researcher", code_identity: "source-1", environment_identity: "environment-1", produced_artifact_refs: [], warnings: [], blockers: [], retryable: false, idempotent_replay: false };

beforeEach(() => {
  vi.resetAllMocks(); window.history.replaceState(null, "", "/research/candidates/candidate-1");
  vi.mocked(loadProtocolReview).mockResolvedValue(review);
  vi.mocked(proposeExperiment).mockResolvedValue({ candidate_id: "candidate-1", proposal_id: "proposal-1", objective_id: "objective-1", proposal_sha256: "c".repeat(64), design_digest: "d".repeat(64), proposed_by: "human:researcher", status: "proposed", review_path: "/research/protocols/proposal-1", idempotent_replay: false, limitations: [] });
  vi.mocked(executeCandidate).mockResolvedValue(execution);
});
function openProposal() { window.history.replaceState(null, "", "/research/candidates/candidate-1?proposal_id=proposal-1"); render(<ExperimentPanel candidate={candidate} comparison={comparison} />); }

describe("Human candidate experiment authority", () => {
  it("creates a prospective pinned proposal only after explicit costs and exploratory acknowledgement", async () => {
    render(<ExperimentPanel candidate={candidate} comparison={comparison} />);
    await waitFor(() => expect(screen.queryByText("Checking experiment evidence…")).not.toBeInTheDocument());
    expect(screen.getByRole("button", { name: "Create prospective proposal" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Commission per order (USD)"), { target: { value: "1.25" } });
    fireEvent.change(screen.getByLabelText("Slippage (basis points)"), { target: { value: "3" } });
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: "Create prospective proposal" }));
    await screen.findByRole("link", { name: "Review and decide on this proposal" });
    expect(proposeExperiment).toHaveBeenCalledWith(expect.anything(), "candidate-1", expect.objectContaining({ candidate_payload_sha256: digest, brief_payload_sha256: "b".repeat(64), data_scope: comparison.inputs.data_scope, commission_per_order: 1.25, slippage_bps: 3, max_runs: 1, claim_scope: "exploratory_single_backtest" }));
    expect(executeCandidate).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Run this approved candidate" })).toBeDisabled();
  });
  it("requires a fresh explicit approval before submission and pins the displayed candidate and protocol", async () => {
    openProposal();
    const button = await screen.findByRole("button", { name: "Run this approved candidate" });
    expect(button).toBeDisabled();
    vi.mocked(loadProtocolReview).mockResolvedValue(approved);
    fireEvent.click(screen.getByRole("button", { name: "Refresh approval and execution" }));
    await waitFor(() => expect(button).toBeEnabled());
    expect(executeCandidate).not.toHaveBeenCalled();
    fireEvent.click(button);
    await screen.findByRole("heading", { name: "Execution: queued" });
    expect(executeCandidate).toHaveBeenCalledWith(expect.anything(), "candidate-1", { candidate_sha256: digest, proposal_id: "proposal-1", proposal_sha256: "c".repeat(64), approved_protocol_id: "protocol-1", approved_protocol_sha256: "e".repeat(64) });
    expect(window.location.search).toContain("job_id=job-1");
  });
  it("retries an uncertain submission with exactly the original pins", async () => {
    vi.mocked(loadProtocolReview).mockResolvedValue(approved);
    vi.mocked(executeCandidate).mockRejectedValueOnce(new Error("Response lost"));
    openProposal();
    fireEvent.click(await screen.findByRole("button", { name: "Run this approved candidate" }));
    fireEvent.click(await screen.findByRole("button", { name: "Retry exact submission" }));
    await screen.findByRole("heading", { name: "Execution: queued" });
    expect(vi.mocked(executeCandidate).mock.calls[1]![2]).toEqual(vi.mocked(executeCandidate).mock.calls[0]![2]);
  });
  it("reopens a failed exact job without suggesting it completed or linking an unrelated run", async () => {
    window.history.replaceState(null, "", "/research/candidates/candidate-1?proposal_id=proposal-1&job_id=job-1");
    vi.mocked(loadProtocolReview).mockResolvedValue(approved);
    vi.mocked(loadCandidateExecution).mockResolvedValue({ ...execution, status: "failed", attempt: 1, blockers: [{ code: "input_changed", message: "Pinned Data changed", details: {} }] });
    render(<ExperimentPanel candidate={candidate} comparison={comparison} />);
    await screen.findByRole("heading", { name: "Execution: failed" });
    expect(screen.getByText("input_changed: Pinned Data changed")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Review this exact backtest run" })).not.toBeInTheDocument();
    expect(executeCandidate).not.toHaveBeenCalled();
  });
  it("clears executable approval when refreshing detects stale evidence", async () => {
    vi.mocked(loadProtocolReview).mockResolvedValueOnce(approved).mockRejectedValueOnce(new Error("Proposal evidence changed"));
    openProposal(); await waitFor(() => expect(screen.getByRole("button", { name: "Run this approved candidate" })).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "Refresh approval and execution" }));
    await screen.findByRole("alert");
    expect(screen.getByRole("button", { name: "Run this approved candidate" })).toBeDisabled();
  });
});

// Availability is independently exercised by workflow-gate.test.tsx.
vi.mock("../src/features/connection/workflow-gate", () => ({ WorkflowGate: ({ children }: { children: import("react").ReactNode }) => children }));
