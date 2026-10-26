import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { HypothesisWorkspace } from "../src/features/hypotheses/hypothesis-workspace";
import { getBrief, listBriefs, saveBrief, type BriefRequest, type BriefResponse } from "../src/features/hypotheses/client";

vi.mock("../src/features/hypotheses/client", async (importOriginal) => ({
  ...await importOriginal<typeof import("../src/features/hypotheses/client")>(),
  getBrief: vi.fn(), listBriefs: vi.fn(), saveBrief: vi.fn(),
}));

const proposed: BriefRequest = {
  brief_id: "question-1", revision: 1, status: "proposed", supersedes_id: null,
  question: "Does continuation persist after costs?", mechanism: "Delayed response to information.",
  falsifier: "Reject when the net effect is non-positive.",
  scope: { universe: "Liquid equities", timeframe: "1D", start: "2024-01-01T00:00:00Z", end: "2024-06-30T00:00:00Z", symbols: [], excluded_symbols: [] },
  data_requirements: [{ symbols: ["AAPL", "MSFT"], asset_class: "equity", timeframe: "1D", start: "2024-01-01T00:00:00Z", end: "2024-06-30T00:00:00Z", source: "approved" }],
  strategy_intent: "A versioned momentum strategy", risk_intent: "Bound position size", expected_evidence: ["Net return", "Drawdown"],
  assumptions: ["Point-in-time data"], decision_rules: { supports: "Seek independent review", falsified: "Reject", inconclusive: "Refine" },
};
function response(body: BriefRequest): BriefResponse {
  return {
    hypothesis_brief: { ...body, artifact_type: "hypothesis_card", artifact_id: `brief-revision-${body.revision}`, actor: "human:researcher", requested_by: "human:researcher" },
    downstream_handoff: { brief_id: body.brief_id, revision: body.revision, target_roles: ["Data Agent", "Strategy Engineering Agent", "Evaluation Agent"], decision_rules: body.decision_rules,
      brief_ref: { artifact_type: "hypothesis_card", artifact_id: `brief-revision-${body.revision}`, domain_owner: "Hypothesis Agent", uri: `research://postgres/hypothesis_card/brief-revision-${body.revision}`, metadata: { payload_sha256: "a".repeat(64) } } },
    idempotent_replay: false,
  };
}

beforeEach(() => {
  window.history.replaceState(null, "", "/research");
  vi.mocked(listBriefs).mockResolvedValue({ items: [], page: { limit: 20, offset: 0, total: 0, has_more: false } });
  vi.mocked(getBrief).mockResolvedValue(response(proposed));
  vi.mocked(saveBrief).mockImplementation(async (_signal, body) => response(body));
});
afterEach(() => { window.history.replaceState(null, "", "/research"); });

function fillQuestion() {
  const fields: Record<string, string> = {
    "Research question": proposed.question, "Expected mechanism": proposed.mechanism,
    "What would falsify the hypothesis?": proposed.falsifier, Universe: proposed.scope.universe, Timeframe: "1D",
    "Scope start (UTC ISO 8601)": proposed.scope.start, "Scope end (UTC ISO 8601)": proposed.scope.end,
    "Symbols 1 (comma separated)": "AAPL, MSFT", "Asset class 1": "equity", "Timeframe 1": "1D",
    "Start (UTC ISO 8601) 1": proposed.scope.start, "End (UTC ISO 8601) 1": proposed.scope.end,
    "Strategy intent": proposed.strategy_intent, "Risk controls intent": proposed.risk_intent,
    "Expected evidence (one item per line)": proposed.expected_evidence.join("\n"), "Assumptions (one item per line)": "Point-in-time data",
    "Next action if supports": "Seek independent review", "Next action if falsified": "Reject", "Next action if inconclusive": "Refine",
  };
  for (const [label, value] of Object.entries(fields)) fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

describe("Human hypothesis authoring", () => {
  it("saves the question before an explicit acceptance creates a separate immutable revision", async () => {
    render(<HypothesisWorkspace />);
    await screen.findByText(/No saved hypotheses yet/);
    fillQuestion();
    expect(screen.getByRole("button", { name: "Accept saved hypothesis" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Save proposed revision" }));
    await screen.findByText(/Hypothesis saved/);
    expect(saveBrief).toHaveBeenCalledWith(expect.anything(), expect.objectContaining({ question: proposed.question, falsifier: proposed.falsifier, revision: 1, status: "proposed" }));
    fireEvent.click(screen.getByRole("button", { name: "Accept saved hypothesis" }));
    await screen.findByText(/Hypothesis accepted/);
    expect(screen.queryByRole("link", { name: "Create candidate from this revision" })).not.toBeInTheDocument();
    expect(screen.getByText(/Candidate execution requires one data requirement/)).toBeVisible();
    expect(screen.getByRole("link", { name: "Open experiments" })).toHaveAttribute("href", "/experiments");
    expect(vi.mocked(saveBrief).mock.calls[1]![1]).toMatchObject({ revision: 2, status: "accepted", supersedes_id: "brief-revision-1" });
    expect(screen.getByRole("link", { name: "Link to this revision" })).toHaveAttribute("href", expect.stringContaining("revision=2"));
  });

  it("preserves every data requirement and custom decision rule when revising accepted intent", async () => {
    const accepted = response({ ...proposed, revision: 2, status: "accepted", supersedes_id: "brief-revision-1", data_requirements: [...proposed.data_requirements, { ...proposed.data_requirements[0]!, symbols: ["NVDA"] }], decision_rules: { ...proposed.decision_rules, unavailable: "Obtain qualified data" } });
    window.history.replaceState(null, "", "/research?brief_id=question-1&revision=2");
    vi.mocked(getBrief).mockResolvedValue(accepted);
    render(<HypothesisWorkspace />);
    await screen.findByRole("heading", { name: "Revision 2 · accepted" });
    fireEvent.change(screen.getByLabelText("Research question"), { target: { value: "A refined question" } });
    fireEvent.click(screen.getByRole("button", { name: "Save proposed revision" }));
    await screen.findByText(/Hypothesis saved/);
    expect(vi.mocked(saveBrief).mock.calls[0]![1]).toMatchObject({ revision: 3, status: "proposed", supersedes_id: "brief-revision-2", data_requirements: accepted.hypothesis_brief.data_requirements, decision_rules: accepted.hypothesis_brief.decision_rules });
  });

  it("retries an interrupted save with the same identity and payload before allowing edits", async () => {
    vi.mocked(saveBrief).mockRejectedValueOnce(new Error("Response lost"));
    render(<HypothesisWorkspace />);
    await screen.findByText(/No saved hypotheses yet/);
    fillQuestion();
    fireEvent.click(screen.getByRole("button", { name: "Save proposed revision" }));
    await screen.findByRole("heading", { name: "Confirm the save outcome" });
    expect(screen.getByLabelText("Research question")).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Retry same save" }));
    await screen.findByText(/Hypothesis saved/);
    expect(vi.mocked(saveBrief).mock.calls[1]![1]).toEqual(vi.mocked(saveBrief).mock.calls[0]![1]);
  });

  it("opens an exact historical revision without permitting stale acceptance or editing", async () => {
    window.history.replaceState(null, "", "/research?brief_id=question-1&revision=1");
    vi.mocked(getBrief).mockImplementation(async (_signal, _id, revision) => response({ ...proposed, revision: revision ?? 3, supersedes_id: revision ? null : "brief-revision-2" }));
    render(<HypothesisWorkspace />);
    await screen.findByText(/immutable historical revision/);
    expect(screen.getByLabelText("Research question")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Accept saved hypothesis" })).toBeDisabled();
    expect(getBrief).toHaveBeenCalledWith(expect.anything(), "question-1", 1);
    expect(saveBrief).not.toHaveBeenCalled();
  });

  it("keeps an unavailable authenticated list explicit and supports a deliberate retry", async () => {
    vi.mocked(listBriefs).mockRejectedValueOnce(new Error("Operator authentication is required"));
    render(<HypothesisWorkspace />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Operator authentication is required");
    expect(screen.queryByText(/No saved hypotheses yet/)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Refresh hypotheses" }));
    await waitFor(() => expect(screen.getByText(/No saved hypotheses yet/)).toBeVisible());
  });
});

// Availability is independently exercised by workflow-gate.test.tsx.
vi.mock("../src/features/connection/workflow-gate", () => ({ WorkflowGate: ({ children }: { children: import("react").ReactNode }) => children }));
