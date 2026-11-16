import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { ProtocolReviewWorkspace } from "../src/features/protocol-review/protocol-review-workspace";
import { decideProtocol, loadProtocolReview, ProtocolReviewError, type ProtocolReceipt, type ProtocolReview } from "../src/features/protocol-review/client";

vi.mock("next/navigation", () => ({ usePathname: () => "/research/protocols/proposal-1", useSearchParams: () => new URLSearchParams() }));
vi.mock("../src/features/protocol-review/client", async (original) => ({
  ...await original<typeof import("../src/features/protocol-review/client")>(), decideProtocol: vi.fn(), loadProtocolReview: vi.fn(),
}));
const pins = { proposal_sha256: "a".repeat(64), design_digest: "b".repeat(64), session_id: "session-1", session_digest: "c".repeat(64) };
const review: ProtocolReview = { proposal_id: "proposal-1", protocol_id: "protocol-1", objective_id: "objective-1", owner_id: "operator:jared",
  pins, decision: null, permitted_decisions: ["approve", "deny", "revise"],
  design: { evaluation_questions: ["Does the reversal survive costs?"], falsification_criteria: ["Reject when net return is below the floor."],
    datasets: [{ role: "confirmation", requirement: { symbols: ["ALPHA"], start: "2026-01-01", end: "2026-02-01" } }],
    costs: [{ name: "commission", value: 1, unit: "USD" }], max_runs: 3, deterministic_seed: 7,
    material_assumptions: [{ statement: "Use a fixed one-dollar fee." }], runtime_limits: { max_bars: 1000 } },
  limitations: ["Approval does not execute an experiment or establish scientific validity."],
};
const receipt: ProtocolReceipt = { decision_id: "receipt-1", proposal_id: "proposal-1", pins, decision: "approve", rationale: "Bounded test is useful.",
  operator_id: "operator:jared", decided_at: "2026-10-14T12:00:00Z", protocol_id: "protocol-1", protocol_sha256: "d".repeat(64) };
beforeEach(() => { vi.clearAllMocks(); vi.mocked(loadProtocolReview).mockResolvedValue(review); vi.mocked(decideProtocol).mockResolvedValue(receipt); });
async function start() {
  render(<ProtocolReviewWorkspace proposalId="proposal-1" />);
  await screen.findByText("Does the reversal survive costs?");
  fireEvent.change(screen.getByLabelText("Decision rationale"), { target: { value: "Bounded test is useful." } });
}

it("shows the scientific question and submits exactly the displayed prospective pins", async () => {
  await start();
  expect(screen.getByText("Reject when net return is below the floor.")).toBeVisible();
  expect(screen.getByText("ALPHA")).toBeVisible();
  expect(screen.getByText(review.limitations![0]!)).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Approve exact proposal" }));
  await screen.findByText("Receipt: receipt-1");
  expect(decideProtocol).toHaveBeenCalledWith("proposal-1", expect.objectContaining({ ...pins, decision: "approve", rationale: "Bounded test is useful." }), expect.any(AbortSignal));
  expect(screen.queryByRole("button", { name: "Approve exact proposal" })).not.toBeInTheDocument();
});
it("reopens a revision request without inherited approval or additional decisions", async () => {
  vi.mocked(loadProtocolReview).mockResolvedValue({ ...review, decision: { ...receipt, decision: "revise", protocol_id: null, protocol_sha256: null }, permitted_decisions: [] });
  render(<ProtocolReviewWorkspace proposalId="proposal-1" />);
  await screen.findByText("A replacement proposal needs a separate review and approval. This request authorizes no experiment.");
  expect(screen.queryByLabelText("Decision rationale")).not.toBeInTheDocument();
  expect(decideProtocol).not.toHaveBeenCalled();
});
it("blocks stale decisions until an explicit proposal refresh", async () => {
  vi.mocked(decideProtocol).mockRejectedValue(new ProtocolReviewError("Proposal digest changed", 409));
  await start();
  fireEvent.click(screen.getByRole("button", { name: "Approve exact proposal" }));
  await screen.findByRole("alert");
  expect(screen.getByRole("button", { name: "Approve exact proposal" })).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "Refresh proposal" }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Approve exact proposal" })).toBeEnabled());
  expect(decideProtocol).toHaveBeenCalledTimes(1);
});
it("retries an ambiguous write with the same key and immutable request", async () => {
  vi.mocked(decideProtocol).mockRejectedValueOnce(new TypeError("Network interrupted")).mockResolvedValueOnce(receipt);
  await start();
  fireEvent.click(screen.getByRole("button", { name: "Approve exact proposal" }));
  await screen.findByRole("button", { name: "Retry exact decision" });
  expect(screen.getByRole("button", { name: "Deny proposal" })).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "Retry exact decision" }));
  await screen.findByText("Receipt: receipt-1");
  expect(vi.mocked(decideProtocol).mock.calls[1]?.[1]).toEqual(vi.mocked(decideProtocol).mock.calls[0]?.[1]);
});
it("refreshes an ambiguous retained receipt without resubmitting", async () => {
  vi.mocked(decideProtocol).mockRejectedValue(new TypeError("Response lost"));
  await start();
  fireEvent.click(screen.getByRole("button", { name: "Approve exact proposal" }));
  await screen.findByRole("alert");
  vi.mocked(loadProtocolReview).mockResolvedValue({ ...review, decision: receipt, permitted_decisions: [] });
  fireEvent.click(screen.getByRole("button", { name: "Refresh proposal" }));
  await screen.findByText("Receipt: receipt-1");
  expect(decideProtocol).toHaveBeenCalledTimes(1);
});
