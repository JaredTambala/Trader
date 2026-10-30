import { renderToString } from "react-dom/server";
/** Component contract with bounded API doubles: experiment/view URL reuse, canonical eligibility
 * and exact configuration differences. Actual worker, ownership and saved persistence are verified
 * by the guarded experiment-variations PostgreSQL test, not by these doubles.
 */
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { loadExperiment as loadNamedExperiment } from "../src/features/experiments/client";
import { ComparisonWorkspace } from "../src/features/comparisons/workspace";
import { ConfigurationDifferences } from "../src/features/comparisons/configuration-differences";
import { loadEvidence, loadExperiments, loadRuns, loadView, loadViews, previewView, saveView, type ComparisonEvidence, type Definition } from "../src/features/comparisons/client";
import { newDefinition } from "../src/features/comparisons/model";

vi.mock("../src/features/experiments/client", () => ({ loadExperiment: vi.fn() }));
vi.mock("../src/features/comparisons/client", () => ({ loadEvidence: vi.fn(), loadExperiments: vi.fn(), loadRuns: vi.fn(), loadView: vi.fn(), loadViews: vi.fn(), previewView: vi.fn(), saveView: vi.fn() }));
vi.mock("../src/features/comparisons/chart", () => ({ ComparisonChart: () => <div role="img" aria-label="Comparison curves" /> }));
const page = { limit: 50, offset: 0, total: 2, has_more: false };
const runs = ["run-a", "run-b"].map((runId) => ({ experiment_run_id: `exp:${runId}`, experiment_id: "experiment-b", run_id: runId, status: "completed", strategy_name: runId, symbols: ["BTC/USD"], scope_fingerprint: "same-scope" }));
const selection: Definition = { ...newDefinition(), run_ids: ["run-a", "run-b"], reference_run_id: "run-a" };
const evaluation = { state: "ready", eligible_run_ids: selection.run_ids, runs: runs.map((run) => ({ run_id: run.run_id, eligible: true, exclusion_reason: null, scope_fingerprint: "same-scope" })) };
const savedView = { view_id: "view-1", scope_id: "scope-1", experiment_id: "experiment-b", revision: 1, definition: selection, definition_version: 1, created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z" };
function evidence(index: number): ComparisonEvidence {
  const run = runs[index]!;
  return { run, scope: { scope_fingerprint: "same-scope" }, comparison_summary: { run_id: run.run_id, scope_fingerprint: "same-scope", strategy_total_return: 0.01 }, chart: { run_id: run.run_id, points: [] }, review_evidence: [], configuration: { definition_id: `definition-${index}`, revision: 1, fingerprint: "a".repeat(64), definition: { strategy_profile_id: "bollinger_band", strategy_catalogue_version: "standard-1", strategy_parameters: { period: 20, stddev_multiplier: index ? 1.5 : 1 }, risk_profile_id: "max_orders_per_run", risk_catalogue_version: "standard-1", risk_parameters: { limit: 100 }, symbols: ["BTC/USD"], asset_class: "crypto", timeframe: "1Min", start: "2026-01-01T00:00:00Z", end: "2026-01-02T00:00:00Z", initial_cash: 1000, benchmark_id: "buy_hold", data_scope: { saved_scope_id: "saved-scope-1", fingerprint: "b".repeat(64), source_policy: { provider: "fixture" }, manifest_artifact_id: "manifest-1", quality_artifact_id: "quality-1" }, assumptions: { fee_bps: 0 }, resource_limits: { max_bars: 1000 } } } } as unknown as ComparisonEvidence;
}

beforeEach(() => {
  vi.mocked(loadExperiments).mockResolvedValue({ items: [{ experiment_id: "experiment-a", run_count: 1 }, { experiment_id: "experiment-b", run_count: 2 }], page } as never);
  vi.mocked(loadRuns).mockResolvedValue({ items: runs, page } as never);
  vi.mocked(loadViews).mockResolvedValue({ items: [], page } as never);
  vi.mocked(loadView).mockResolvedValue({ view: savedView, evaluation } as never);
  vi.mocked(previewView).mockResolvedValue(evaluation as never);
  vi.mocked(saveView).mockResolvedValue({ view: savedView, evaluation } as never);
  vi.mocked(loadEvidence).mockResolvedValue([0, 1].map((index) => ({ runId: runs[index]!.run_id, detail: evidence(index) })));
});
afterEach(() => window.history.replaceState(null, "", "/comparisons"));

it("opens the requested experiment instead of silently adopting the first catalogue entry", async () => {
  window.history.replaceState(null, "", "/comparisons?experiment_id=experiment-b");
  render(<ComparisonWorkspace />);
  expect(await screen.findByRole("combobox", { name: "Experiment" })).toHaveValue("experiment-b");
  await waitFor(() => expect(loadRuns).toHaveBeenCalledWith(expect.anything(), "experiment-b"));
  expect(loadRuns).not.toHaveBeenCalledWith(expect.anything(), "experiment-a");
});

it("saves selection to the existing view and reopens the same selection through its URL", async () => {
  window.history.replaceState(null, "", "/comparisons?experiment_id=experiment-b");
  const first = render(<ComparisonWorkspace />);
  await screen.findByRole("checkbox", { name: /run-a/ });
  await waitFor(() => expect(screen.getByRole("button", { name: "Preview eligibility" })).toBeEnabled());
  fireEvent.click(screen.getByRole("checkbox", { name: /run-a/ }));
  fireEvent.click(screen.getByRole("checkbox", { name: /run-b/ }));
  fireEvent.click(screen.getByRole("button", { name: "Preview eligibility" }));
  await screen.findByRole("img", { name: "Comparison curves" });
  expect(screen.getAllByRole("link", { name: /run-a|run-b/ }).some((link) => link.getAttribute("href") === "/backtests?experiment_id=experiment-b&run_id=run-a")).toBe(true);
  const changes = screen.getByRole("table", { name: "Changed settings" });
  expect(within(changes).getByText("Strategy parameter · stddev_multiplier")).toBeVisible();
  expect(within(changes).queryByText("Strategy parameter · period")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Save view" }));
  await screen.findByText("Saved comparison view.");
  expect(window.location.search).toBe("?experiment_id=experiment-b&view_id=view-1");
  first.unmount();
  render(<ComparisonWorkspace />);
  await screen.findByRole("img", { name: "Comparison curves" });
  expect(loadView).toHaveBeenLastCalledWith(expect.anything(), "experiment-b", "view-1");
  expect(screen.getByRole("checkbox", { name: /run-a/ })).toBeChecked();
  expect(screen.getByRole("checkbox", { name: /run-b/ })).toBeChecked();
});

it("shows actual changed settings for an excluded run while keeping it out of result charts", async () => {
  window.history.replaceState(null, "", "/comparisons?experiment_id=experiment-b&view_id=view-1");
  vi.mocked(loadView).mockResolvedValue({ view: savedView, evaluation: { ...evaluation, state: "one_run", eligible_run_ids: ["run-a"], runs: [evaluation.runs[0], { ...evaluation.runs[1], eligible: false, exclusion_reason: "scope_mismatch" }] } } as never);
  const changed = evidence(1);
  changed.configuration!.definition.assumptions = { ...changed.configuration!.definition.assumptions!, fee_bps: 7 };
  vi.mocked(loadEvidence).mockResolvedValue([{ runId: "run-a", detail: evidence(0) }, { runId: "run-b", detail: changed }]);
  render(<ComparisonWorkspace />);
  const changes = await screen.findByRole("table", { name: "Changed settings" });
  expect(within(changes).getByText("Execution · fee_bps")).toBeVisible();
  expect(screen.getAllByText(/Scope differs from the reference run/).length).toBeGreaterThan(0);
  expect(screen.queryByRole("img", { name: "Comparison curves" })).not.toBeInTheDocument();
  expect(screen.getByRole("checkbox", { name: /run-b/ })).toBeChecked();
});

it("keeps historical missing exact configuration explicit without inventing settings", () => {
  render(<ConfigurationDifferences selection={selection} details={[{ ...evidence(0), configuration: null }, { ...evidence(1), configuration: null }]} />);
  expect(screen.getAllByText(/Historical provenance is not inferred/)).toHaveLength(2);
  expect(screen.getByText(/At least two exact retained configurations/)).toBeVisible();
  expect(screen.queryByRole("table", { name: "Changed settings" })).not.toBeInTheDocument();
});


it("keeps initial query-link markup identical on the server and browser before mount", () => {
  const browserWindow = window;
  window.history.replaceState(null, "", "/comparisons?experiment_id=experiment-b&view_id=view-1");
  try {
    vi.stubGlobal("window", undefined);
    const serverMarkup = renderToString(<ComparisonWorkspace />);
    vi.stubGlobal("window", browserWindow);
    expect(renderToString(<ComparisonWorkspace />)).toBe(serverMarkup);
  } finally {
    vi.unstubAllGlobals();
    window.history.replaceState(null, "", "/comparisons");
  }
});


it("retains the selected named experiment's name without depending on aggregate metadata", async () => {
  const experimentId = "b2bc3a28-4078-4d66-a738-b85cfcec070e";
  window.history.replaceState(null, "", `/comparisons?experiment_id=${experimentId}`);
  vi.mocked(loadNamedExperiment).mockResolvedValue({ experiment_id: experimentId, name: "SPY multiplier study" } as never);
  render(<ComparisonWorkspace />);
  expect(await screen.findByText("Experiment: SPY multiplier study")).toBeVisible();
  expect(screen.getByRole("option", { name: "SPY multiplier study · requested experiment" })).toHaveProperty("selected", true);
  expect(loadRuns).toHaveBeenCalledWith(expect.anything(), experimentId);
});

it("keeps run selection usable when optional named metadata cannot be read", async () => {
  const experimentId = "b2bc3a28-4078-4d66-a738-b85cfcec070e";
  window.history.replaceState(null, "", `/comparisons?experiment_id=${experimentId}`);
  vi.mocked(loadNamedExperiment).mockRejectedValue(new Error("Optional named metadata unavailable"));
  render(<ComparisonWorkspace />);
  await screen.findByRole("checkbox", { name: /run-a/ });
  await waitFor(() => expect(screen.getByRole("button", { name: "Preview eligibility" })).toBeEnabled());
  expect(screen.getByRole("combobox", { name: "Experiment" })).toHaveValue(experimentId);
  expect(screen.queryByText("Optional named metadata unavailable")).not.toBeInTheDocument();
});
