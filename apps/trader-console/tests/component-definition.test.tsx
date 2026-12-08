/**
 * Domain presentation of independently frozen complete score/allocation outcomes.
 * Pure rendering and structured manual-edit tests use canonical engineering fixtures;
 * no financial calculation or generated implementation is performed by the browser.
 */
import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import frozen from "../../../tests/trader_research/experiments/fixtures/component_reference_v1.json";
import { NumericalSignalReview } from "../src/features/component-definition/numerical-signal-review";
import { SignalDefinition, SignalScores } from "../src/features/component-definition/signal-workspace";
import { AllocationTargets } from "../src/features/component-definition/allocation-workspace";
import { DefinitionEditor } from "../src/features/component-definition/definition-editor";
import { percent, revisedMeaning } from "../src/features/component-definition/meaning";
import type { BehaviorCase } from "../src/features/component-definition/reference-behavior";
import type { DefinitionWorkspaceContext } from "../src/features/research-authoring/research-authoring-workspace";

vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams(), usePathname: () => "/signals", useRouter: () => ({ replace: vi.fn() }) }));
type Profile = keyof typeof frozen.components;
function example(profile: Profile, name: string): BehaviorCase {
  const item = frozen.components[profile].reference_cases.cases.find(row => row.name === name)!;
  return { name, outcome: item.expected, input: item.input, checked: false, rejection: false };
}
function context(profile: Profile): DefinitionWorkspaceContext {
  const definition = frozen.components[profile].definition;
  return { detail: { definition, formal_blockers: [], independent_numerical_cases: false, technical_blockers: [], item: {
    definition_id: definition.definition_id, lineage_root_id: definition.definition_id,
    definition_ref: { artifact_type: "component_definition", uri: `research://postgres/component_definition/${definition.definition_id}`, path: null, metadata: { payload_sha256: "a".repeat(64) } },
    name: definition.name, purpose: definition.purpose, kind: definition.kind as "signal" | "composite" | "allocation",
    created_at: "2026-11-15T10:00:00Z", formal: "passed", technical: "unchecked", human: "undecided", has_successor: false, scientific_status: "unassessed",
  } }, working: null, editing: true, busy: false, saveDefinition: vi.fn().mockResolvedValue(undefined), cancelEdit: vi.fn() };
}

describe("Signal meaning and whole outcomes", () => {
  it("shows the prospective horizon and short-history rule before the bar meaning is accepted", () => {
    const ctx = context("momentum");
    const view = (horizon: number) => <SignalDefinition context={{ ...ctx, editing: false, detail: {
      ...ctx.detail!, definition: { operation: "bar_signal_v1", input_contract: { history_sessions: 31, horizon_sessions: horizon },
        output_contract: { units: "dimensionless" }, parameters: { calculation: "Compare the two averages", score_comparison: "exact" } },
    } }} />;
    const page = render(view(1));
    expect(screen.getByText("1 session ahead")).toBeVisible();
    expect(screen.getByText("No score until the full window is available.")).toBeVisible();
    expect(screen.getByText("Exact match")).toBeVisible();
    page.rerender(view(5));
    expect(screen.getByText("5 sessions ahead")).toBeVisible();
    expect(screen.queryByText("1 session ahead")).toBeNull();
  });

  it("pages growing retained score vectors and resets the page when filtering instruments", () => {
    const value = example("composite", "normal");
    const scores = Object.fromEntries(Array.from({ length: 25 }, (_, index) => [`Asset ${String(index).padStart(2, "0")}`, "0"]));
    render(<SignalScores value={{ ...value, outcome: { ...value.outcome, scores, raw_values: {}, ranked_values: {} } }} names={[]} />);
    expect(screen.getByText("1–12 of 25")).toBeVisible();
    expect(screen.queryByRole("row", { name: "Asset 24 0" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Next instruments" }));
    expect(screen.getByText("13–24 of 25")).toBeVisible();
    fireEvent.change(screen.getByLabelText("Filter instruments"), { target: { value: "Asset 24" } });
    expect(screen.getByText("1–1 of 1")).toBeVisible();
    expect(screen.getByRole("row", { name: "Asset 24 0" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Previous instruments" })).toBeDisabled();
  });

  it("shows retained raw, ranked and combined contributions without recomputing the composite", () => {
    render(<SignalScores value={example("composite", "normal")} names={["Momentum", "Reversal"]} />);
    const row = screen.getByRole("row", { name: "XLE 0.2 1 -0.2 -1 0.2" });
    expect(within(row).getAllByRole("cell").map(cell => cell.textContent)).toEqual(["0.2", "1", "-0.2", "-1", "0.2"]);
    expect(screen.getByRole("row", { name: "XLP -0.1 -1 0 0 -0.6" })).toBeVisible();
    expect(screen.getByRole("row", { name: "XLU 0.1 0 0.12 1 0.4" })).toBeVisible();
  });

  it("keeps neutral zero available and missing input unavailable without a score table", () => {
    const { rerender } = render(<SignalScores value={example("momentum", "ties")} names={["Momentum"]} />);
    expect(screen.getByText("Available score snapshot")).toBeVisible();
    expect(screen.getByRole("table", { name: "Signal scores" })).toBeVisible();
    rerender(<SignalScores value={example("composite", "missing")} names={["Momentum", "Reversal"]} />);
    expect(screen.getByText("Signal unavailable")).toBeVisible();
    expect(screen.queryByRole("table", { name: "Signal scores" })).not.toBeInTheDocument();
  });

  it("preserves the source binding and limitations through reorder-only edits", () => {
    const parameters = { negate: false, lookback_sessions: 63 };
    const origin = { origin: "source_supported", reference: JSON.stringify({ source_id: "approved", chunk_id: "passage" }) };
    const definition = { parameters, field_origins: { parameters: origin }, evidence_notes: ["Performance remains untested."],
      unresolved_fields: ["input_contract.universe"] };
    const revision = revisedMeaning(definition, { parameters: { lookback_sessions: 63, negate: false } }, "Rename");
    expect(revision).toMatchObject(definition);
  });

  it("submits a structured return-window successor with matching history and explicit field origins", () => {
    const props = context("momentum");
    render(<DefinitionEditor context={props} />);
    fireEvent.change(screen.getByLabelText("Return lookback (sessions)"), { target: { value: "31" } });
    fireEvent.change(screen.getByLabelText("Reason for this revision"), { target: { value: "Investigate a shorter window." } });
    fireEvent.click(screen.getByRole("button", { name: "Save new version" }));
    expect(props.saveDefinition).toHaveBeenCalledWith(expect.objectContaining({
      parameters: { lookback_sessions: 31, negate: false }, input_contract: expect.objectContaining({ history_sessions: 32 }),
      field_origins: expect.objectContaining({ parameters: { origin: "operator_specified", reference: "Investigate a shorter window." } }),
    }), "Investigate a shorter window.");
    const request = vi.mocked(props.saveDefinition).mock.calls[0]![0];
    expect(request).not.toHaveProperty("definition_id");
    expect(request).not.toHaveProperty("requested_by");
    expect(request).not.toHaveProperty("predecessor");
  });
});

describe("Capital allocation outcomes", () => {
  it("shows exact proportional weights, per-asset cap reductions and the retained cash remainder", () => {
    render(<AllocationTargets value={example("proportional", "normal")} />);
    expect(screen.getByText("Cash 26.6666666667%")).toBeVisible();
    expect(screen.getByRole("row", { name: /XLE 0.2 Yes Yes 0.333333333333 0 0.333333333333/ })).toBeVisible();
    expect(screen.getByRole("row", { name: /XLU 0.4 Yes Yes 0.666666666667 0.266666666667 0.4/ })).toBeVisible();
  });

  it("keeps valid all-cash separate from missing or infeasible input, which has no target book", () => {
    const { rerender } = render(<AllocationTargets value={example("equal", "no_positive")} />);
    expect(screen.getByText("Cash 100%")).toBeVisible();
    expect(screen.getByRole("table", { name: "Allocation targets" })).toBeVisible();
    rerender(<AllocationTargets value={example("equal", "missing")} />);
    expect(screen.getByText("Allocation unavailable")).toBeVisible();
    expect(screen.queryByRole("table", { name: "Allocation targets" })).not.toBeInTheDocument();
    expect(screen.queryByText("Cash 100%")).not.toBeInTheDocument();
    rerender(<AllocationTargets value={example("equal", "full_investment")} />);
    expect(screen.getByText("Allocation infeasible")).toBeVisible();
  });

  it("changes only the declared sizing proposal while retaining caps, cash policy and origin history", () => {
    const props = context("equal");
    render(<DefinitionEditor context={props} />);
    fireEvent.change(screen.getByLabelText("Sizing"), { target: { value: "proportional" } });
    fireEvent.change(screen.getByLabelText("Reason for this revision"), { target: { value: "Compare proportional sizing later." } });
    fireEvent.click(screen.getByRole("button", { name: "Save new version" }));
    expect(props.saveDefinition).toHaveBeenCalledWith(expect.objectContaining({
      parameters: { sizing: "proportional", max_positions: 2, cap: "0.4", redistribute: false },
      children: [], field_origins: expect.objectContaining({ parameters: { origin: "operator_specified", reference: "Compare proportional sizing later." } }),
    }), "Compare proportional sizing later.");
  });

  it("previews the same worked inputs under another formula and saves only the selected variant", () => {
    const props = context("momentum");
    const detail = props.detail!;
    detail.definition = { name: "Volume response", kind: "signal", operation: "numerical_signal_v1",
      evidence_notes: ["Textbook section 5.10, PDF page 207. The score is proposed."],
      input_contract: { history_sessions: 2, horizon_sessions: 1 },
      parameters: { observations: { activity: "Observed activity" }, selected: "turnover", variants: [
        { key: "turnover", label: "Turnover", raw: "activity", score: "-sign(raw)" },
        { key: "volume", label: "Share volume", raw: "activity", score: "sign(raw)" }] } };
    const row = { name: "Rising activity", inputs: { activity: "1" }, raw: "1", status: "available" as const };
    detail.numerical_examples = { turnover: [{ ...row, score: "-1" }], volume: [{ ...row, score: "1" }] };
    render(<NumericalSignalReview context={props} />);
    expect(screen.getByText(/Textbook section 5.10/)).toBeVisible();
    expect(screen.getByRole("cell", { name: "-1" })).toBeVisible();
    fireEvent.change(screen.getByLabelText("Calculation for the new revision"), { target: { value: "volume" } });
    expect(screen.queryByRole("cell", { name: "-1" })).toBeNull();
    expect(props.saveDefinition).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("Reason for this revision"), { target: { value: "Compare share volume" } });
    fireEvent.click(screen.getByRole("button", { name: "Save new version" }));
    expect(props.saveDefinition).toHaveBeenCalledWith(expect.objectContaining({ operation: "numerical_signal_v1",
      parameters: expect.objectContaining({ selected: "volume" }), field_origins: { "parameters.selected": {
        origin: "operator_specified", reference: "Compare share volume" } } }), "Compare share volume");
  });

  it("formats retained fractions exactly without binary floating-point rounding", () => {
    expect(percent("0.266666666667")).toBe("26.6666666667%");
    expect(percent("1.000000000000")).toBe("100%");
    expect(percent(null)).toBe("—");
  });
});
