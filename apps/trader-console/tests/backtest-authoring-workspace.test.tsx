/** Component contract: authoring with mocked API/admission collaborators.
 * Guarantees typed requests, readiness invalidation, compatibility guidance and command states.
 * Does not qualify real market data, implementation admission, persistence or worker execution.
 */
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BacktestAuthoringWorkspace } from "../src/features/backtest-authoring/backtest-authoring-workspace";
import { createDefinition, loadCatalogue, loadDefinition, loadExecution, loadSavedDataScope, preflight, submitExecution } from "../src/features/backtest-authoring/client";

import { loadAuthentication } from "../src/features/connection/client";
import { loadExperiments, loadExperiment } from "../src/features/experiments/client";
import { loadSavedDataScopes } from "../src/features/market-data/client";
import { draftStorageKey } from "../src/features/backtest-authoring/draft-storage";
vi.mock("../src/features/backtest-authoring/registered-strategy-picker", () => ({ RegisteredStrategyPicker: () => null }));
vi.mock("../src/features/connection/workflow-gate", () => ({ WorkflowGate: ({ children }: { children: React.ReactNode }) => children }));
vi.mock("../src/features/connection/client", async (importOriginal) => ({ ...await importOriginal<object>(), loadAuthentication: vi.fn() }));
vi.mock("../src/features/experiments/client", () => ({ loadExperiments: vi.fn(), loadExperiment: vi.fn(), createExperiment: vi.fn() }));
vi.mock("../src/features/market-data/client", () => ({ loadSavedDataScopes: vi.fn() }));

import { admitImplementation, loadMaintainedImplementations } from "../src/features/implementations/client";
import { admittedProfile, maintainedProfiles } from "./support/maintained-implementations";
vi.mock("../src/features/implementations/client", async (importOriginal) => ({ ...await importOriginal<object>(), loadMaintainedImplementations: vi.fn(), admitImplementation: vi.fn() }));
async function validateImplementations() {
  fireEvent.click(await screen.findByRole("button", { name: "Validate and admit strategy" }));
  await screen.findByText("Strategy admitted");
  fireEvent.click(await screen.findByRole("button", { name: "Validate and admit risk manager" }));
  await screen.findByText("Risk manager admitted");
}
vi.mock("../src/features/backtest-authoring/client", () => ({
  createDefinition: vi.fn(),
  loadCatalogue: vi.fn(),
  loadDefinition: vi.fn(),
  loadSavedDataScope: vi.fn(),
  loadExecution: vi.fn(),
  preflight: vi.fn(),
  submitExecution: vi.fn(),
}));

const catalogue = {
  catalogue_version: "standard-1",
  strategy_profiles: [{
    kind: "strategy", profile_id: "bollinger_band", version: "standard-1", name: "Bollinger Band re-entry", description: "Maintained strategy.",
    parameters: [{ name: "period", type: "integer", default: 20, required: false, minimum: 2, maximum: 500, description: "Window." }],
    supported_asset_classes: ["crypto"], supported_timeframes: ["1Min"], lookback_bars: 21, evidence_requirements: ["signals"], manager_ids: [], reason_codes: [],
  }],
  risk_profiles: [{
    kind: "risk", profile_id: "max_orders_per_run", version: "standard-1", name: "Maximum orders", description: "Blocks after a limit.",
    parameters: [{ name: "limit", type: "integer", default: 100, required: false, minimum: 0, maximum: 1000, description: "Order limit." }],
    supported_asset_classes: ["crypto"], supported_timeframes: ["1Min"], lookback_bars: 0, evidence_requirements: ["risk_decisions"], manager_ids: ["max_orders_per_run"], reason_codes: ["approved", "max_orders_per_run"],
  }],
};

const preflightResponse = {
  valid: true,
  catalogue_version: "standard-1",
  definition_fingerprint: "a".repeat(64),
  normalized_definition: { symbols: ["BTC/USD"], start: "2026-06-21T00:00:00Z", end: "2026-06-21T00:30:00Z", strategy_profile_id: "bollinger_band", strategy_catalogue_version: "standard-1", strategy_parameters: { period: 20 }, risk_profile_id: "max_orders_per_run", risk_catalogue_version: "standard-1", risk_parameters: { limit: 100 }, asset_class: "crypto", timeframe: "1Min", display_name: "Local backtest", initial_cash: 100000, initial_positions: [], assumptions: { fill_model: "full_fill", latency_ms: 0, fee_fixed_per_order: 0, fee_bps: 0, fee_minimum: 0, slippage_bps: 0, allow_latest_prior_bar: true, allow_price_carry_forward: true }, resource_limits: { max_cycles: 1000000, max_bars: 5000000, timeout_seconds: 3600 }, benchmark_id: "buy_hold" },
  coverage: [{ symbol: "BTC/USD", asset_class: "crypto", timeframe: "1Min", first_ts: "2026-06-21T00:00:00Z", last_ts: "2026-06-21T00:30:00Z", bar_count: 31, required_start: "2026-06-20T23:39:00Z", requested_end: "2026-06-21T00:30:00Z", warmup_bars: 21, available: true, warmup_satisfied: true }],
  issues: [],
};
const savedScope = { saved_scope_id: "scope-1", scope_id: "console-local", revision: 1, fingerprint: "a".repeat(64), name: "Fixture scope", asset_class: "crypto", symbols: ["BTC/USD"], universe: null, timeframe: "1Min", interval: "1Min", start: "2026-06-21T00:00:00Z", end: "2026-06-21T00:30:00Z", source_policy: { provider: "fixture", source: "fixture", allow_fallback: false }, research_role: "backtest_authoring", manifest_artifact_id: "manifest-1", quality_artifact_id: "quality-1", evidence_status: "active", evidence_reason: null, created_by: "fixture", idempotency_key: "fixture", created_at: "2026-06-21T00:00:00Z", updated_at: "2026-06-21T00:00:00Z" };

const definition = { definition_id: "definition-1", scope_id: "console-local", definition_version: 1, revision: 1, fingerprint: "a".repeat(64), definition: {}, created_at: "2026-06-21T00:00:00Z", updated_at: "2026-06-21T00:00:00Z" };
const queued = { execution_id: "execution-1", experiment_id: "experiment-1", scope_id: "console-local", definition_id: "definition-1", definition_revision: 1, definition_fingerprint: "a".repeat(64), idempotency_key: "key", status: "queued", attempt: 0, worker_id: null, run_id: null, processed_cycles: 0, total_cycles: 31, last_decision_at: null, heartbeat_at: null, lease_expires_at: null, created_at: "2026-06-21T00:00:00Z", started_at: null, finished_at: null, warning_summary: [], terminal_error_code: null, terminal_error_message: null };
const completed = { ...queued, status: "completed", run_id: "run-1", processed_cycles: 31, heartbeat_at: "2026-06-21T00:01:00Z", finished_at: "2026-06-21T00:02:00Z" };

beforeEach(() => {
  localStorage.clear();
  vi.mocked(loadAuthentication).mockResolvedValue({ authenticated: true, principal_id: "human:jared", scope_id: "console-local" });
  const experiment = { experiment_id: "experiment-1", scope_id: "console-local", owner: "human:jared", name: "Mean reversion", question: null, revision: 1, idempotency_key: "create", created_at: "2026-06-21T00:00:00Z", updated_at: "2026-06-21T00:00:00Z" };
  vi.mocked(loadExperiments).mockResolvedValue({ items: [experiment], page: { limit: 20, offset: 0, total: 1, has_more: false } });
  vi.mocked(loadExperiment).mockResolvedValue(experiment);
  vi.mocked(loadSavedDataScopes).mockResolvedValue({ items: [savedScope], page: { limit: 20, offset: 0, total: 1, has_more: false } } as never);
  vi.mocked(loadMaintainedImplementations).mockResolvedValue({ items: maintainedProfiles } as never);
  vi.mocked(admitImplementation).mockImplementation(async (_signal, kind) => ({ status: "admitted", profile: admittedProfile(maintainedProfiles.find((profile) => profile.implementation_kind === kind)) }) as never);
  vi.mocked(loadCatalogue).mockResolvedValue(catalogue as never);
  vi.mocked(loadSavedDataScope).mockResolvedValue(savedScope as never);
  vi.mocked(preflight).mockResolvedValue(preflightResponse as never);
  vi.mocked(createDefinition).mockResolvedValue(definition as never);
  vi.mocked(loadDefinition).mockResolvedValue(definition as never);
  vi.mocked(submitExecution).mockResolvedValue(queued as never);
  vi.mocked(loadExecution).mockResolvedValue(completed as never);
});

afterEach(() => {
  window.history.replaceState(null, "", "/backtests/new");
});

describe("backtest authoring workflow", () => {
  it("preflights, saves, submits and observes terminal execution state", async () => {
    window.history.replaceState(null, "", "/backtests/new?saved_scope_id=scope-1&experiment_id=experiment-1");
    render(<BacktestAuthoringWorkspace />);
    expect(await screen.findByRole("heading", { name: "Define and run a local backtest" })).toBeVisible();
    expect(screen.getByRole("navigation", { name: "Build steps" })).toBeVisible();
    expect(screen.getByRole("button", { name: /Scope/ })).toHaveAttribute("aria-current", "step");
    expect(screen.getAllByText("Fixture scope").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole("combobox", { name: "Strategy profile" })).toBeVisible();
    expect(screen.getByText("Execution price: completed-bar close, with no execution delay.")).toBeVisible();
    expect(screen.queryByRole("combobox", { name: "Fill model" })).not.toBeInTheDocument();
    expect(screen.queryByRole("spinbutton", { name: "Latency milliseconds" })).not.toBeInTheDocument();
    expect(screen.getByRole("spinbutton", { name: "period" })).toHaveValue(20);
    expect(screen.queryByRole("textbox", { name: "Strategy implementation lineage JSON" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run preflight" })).toBeDisabled();

    await validateImplementations();
    fireEvent.click(screen.getByRole("button", { name: "Run preflight" }));
    expect(await screen.findByText("Preflight passed. The definition is ready to save.")).toBeVisible();
    expect(vi.mocked(preflight).mock.calls[0]![1]).toEqual(expect.objectContaining({ strategy_implementation_lineage: admittedProfile(maintainedProfiles[0]!).lineage, risk_implementation_lineage: admittedProfile(maintainedProfiles[1]!).lineage }));
    expect(screen.getAllByText("a".repeat(64)).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole("heading", { name: "Normalized definition" })).toBeVisible();
    expect(screen.getByText("Risk composition")).toBeVisible();

    fireEvent.click(screen.getByRole("button", { name: "Save immutable definition" }));
    await waitFor(() => expect(createDefinition).toHaveBeenCalled());
    expect(screen.getByRole("button", { name: "Saved revision 1" })).toBeVisible();

    fireEvent.click(screen.getByRole("button", { name: "Queue backtest" }));
    expect(await screen.findByRole("heading", { name: "Completed" })).toBeVisible();
    expect(screen.getByRole("link", { name: "Open run review" })).toHaveAttribute("href", "/backtests?saved_scope_id=scope-1&experiment_id=experiment-1&execution_id=execution-1&run_id=run-1");
    expect(loadExecution).toHaveBeenCalledWith(expect.anything(), "execution-1");
  });

  it("keeps invalid preflight explicit and does not enable persistence", async () => {
    window.history.replaceState(null, "", "/backtests/new?saved_scope_id=scope-1&experiment_id=experiment-1");
    vi.mocked(preflight).mockResolvedValue({ ...preflightResponse, valid: false, definition_fingerprint: null, issues: [{ severity: "error", code: "invalid_window", path: "end", message: "end must be after start" }], coverage: [] } as never);
    render(<BacktestAuthoringWorkspace />);
    await screen.findByRole("heading", { name: "Define and run a local backtest" });
    await validateImplementations();
    fireEvent.click(screen.getByRole("button", { name: "Run preflight" }));
    expect(await screen.findByText("Error: end")).toBeVisible();
    expect(screen.getByRole("button", { name: "Save immutable definition" })).toBeDisabled();
    expect(createDefinition).not.toHaveBeenCalled();
  });

  it("retries a catalogue outage without a full page reload", async () => {
    vi.mocked(loadCatalogue).mockRejectedValueOnce(new Error("catalogue unavailable"));
    render(<BacktestAuthoringWorkspace />);
    expect(await screen.findByText("catalogue unavailable")).toBeVisible();

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByRole("heading", { name: "Define and run a local backtest" })).toBeVisible();
    expect(loadCatalogue).toHaveBeenCalledTimes(2);
  });

  it("pauses polling while keeping a queued execution manually refreshable", async () => {
    window.history.replaceState(null, "", "/backtests/new?execution_id=execution-1");
    vi.mocked(loadExecution).mockResolvedValue(queued as never);
    render(<BacktestAuthoringWorkspace />);

    expect(await screen.findByRole("heading", { name: "Queued" })).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Stop polling" }));
    expect(screen.getByRole("button", { name: "Resume polling" })).toBeVisible();
    expect(screen.getByText("Polling is paused. Refresh manually or resume polling.")).toBeVisible();
  });
});

// A changed draft cannot inherit a late preflight result for an earlier parameter selection.
it("discards preflight when parameters change before the response arrives", async () => {
  window.history.replaceState(null, "", "/backtests/new?saved_scope_id=scope-1&experiment_id=experiment-1");
  let resolve!: (value: never) => void;
  vi.mocked(preflight).mockImplementation(() => new Promise((done) => { resolve = done; }));
  render(<BacktestAuthoringWorkspace />);
  await validateImplementations();
  fireEvent.click(screen.getByRole("button", { name: "Run preflight" }));
  fireEvent.change(screen.getByRole("spinbutton", { name: "period" }), { target: { value: "25" } });
  resolve(preflightResponse as never);
  await waitFor(() => expect(screen.getByRole("button", { name: "Run preflight" })).toBeEnabled());
  expect(screen.queryByText("Preflight passed. The definition is ready to save.")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Save immutable definition" })).toBeDisabled();
});

it("starts with maintained executable profiles when no-op entries appear first", async () => {
  const noop = { ...catalogue.strategy_profiles[0]!, profile_id: "noop", name: "No-op", parameters: [] };
  vi.mocked(loadCatalogue).mockResolvedValue({ ...catalogue, strategy_profiles: [noop, ...catalogue.strategy_profiles], risk_profiles: [{ ...noop, kind: "risk" }, ...catalogue.risk_profiles] } as never);
  render(<BacktestAuthoringWorkspace />);
  expect(await screen.findByRole("combobox", { name: "Strategy profile" })).toHaveValue("bollinger_band");
  expect(screen.getByRole("combobox", { name: "Risk profile" })).toHaveValue("max_orders_per_run");
  expect(screen.getAllByRole("option", { name: /No-op.*unavailable: no maintained admission/ })).toHaveLength(2);
  screen.getAllByRole("option", { name: /No-op.*unavailable/ }).forEach((option) => expect(option).toBeDisabled());
});

it("explains incompatible saved asset and timeframe before admission or preflight", async () => {
  window.history.replaceState(null, "", "/backtests/new?saved_scope_id=scope-1&experiment_id=experiment-1");
  vi.mocked(loadSavedDataScope).mockResolvedValue({ ...savedScope, asset_class: "stock", symbols: ["AAPL"], timeframe: "1Day" } as never);
  render(<BacktestAuthoringWorkspace />);
  expect(await screen.findByText(/Bollinger Band re-entry does not support stock/)).toBeVisible();
  expect(screen.getByText(/Maximum orders does not support 1Day/)).toBeVisible();
  await validateImplementations();
  expect(screen.getByRole("button", { name: "Run preflight" })).toBeDisabled();
  expect(preflight).not.toHaveBeenCalled();
});

it("retains fractional integer edits so native catalogue constraints block preflight", async () => {
  window.history.replaceState(null, "", "/backtests/new?saved_scope_id=scope-1&experiment_id=experiment-1");
  render(<BacktestAuthoringWorkspace />);
  await validateImplementations();
  const period = screen.getByRole("spinbutton", { name: "period" });
  fireEvent.change(period, { target: { value: "2.5" } });
  expect(period).toHaveValue(2.5);
  expect(period).toBeInvalid();
  fireEvent.click(screen.getByRole("button", { name: "Run preflight" }));
  expect(preflight).not.toHaveBeenCalled();
  fireEvent.change(period, { target: { value: "25" } });
  fireEvent.click(screen.getByRole("button", { name: "Run preflight" }));
  await waitFor(() => expect(preflight).toHaveBeenCalled());
  expect(vi.mocked(preflight).mock.calls[0]![1].strategy_parameters).toEqual({ period: 25 });
});

it("carries typed positions and all fee assumptions and invalidates preflight on edits", async () => {
  window.history.replaceState(null, "", "/backtests/new?saved_scope_id=scope-1&experiment_id=experiment-1");
  render(<BacktestAuthoringWorkspace />);
  await validateImplementations();
  fireEvent.click(screen.getByRole("button", { name: "Add initial position" }));
  fireEvent.change(screen.getByRole("spinbutton", { name: "Position 1 quantity" }), { target: { value: "1.5" } });
  fireEvent.change(screen.getByRole("spinbutton", { name: "Position 1 average price" }), { target: { value: "65000" } });
  fireEvent.change(screen.getByRole("spinbutton", { name: "Fixed fee per order" }), { target: { value: "2" } });
  fireEvent.change(screen.getByRole("spinbutton", { name: "Minimum fee" }), { target: { value: "3" } });
  fireEvent.click(screen.getByRole("button", { name: "Run preflight" }));
  await screen.findByText("Preflight passed. The definition is ready to save.");
  expect(vi.mocked(preflight).mock.calls[0]![1]).toEqual(expect.objectContaining({ initial_positions: [{ symbol: "BTC/USD", qty: 1.5, avg_price: 65000 }], assumptions: expect.objectContaining({ fee_fixed_per_order: 2, fee_minimum: 3 }) }));
  fireEvent.change(screen.getByRole("spinbutton", { name: "period" }), { target: { value: "30" } });
  expect(screen.getByRole("button", { name: "Save immutable definition" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Run preflight" })).toBeEnabled();
  expect(screen.getByText("Strategy admitted")).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Remove position 1" }));
  expect(screen.queryByRole("spinbutton", { name: "Position 1 quantity" })).not.toBeInTheDocument();
});

it("pairs producer warmup failure with a corrective action without changing the scope", async () => {
  window.history.replaceState(null, "", "/backtests/new?saved_scope_id=scope-1&experiment_id=experiment-1");
  vi.mocked(preflight).mockResolvedValue({ ...preflightResponse, valid: false, issues: [{ severity: "error", code: "warmup_unavailable", path: "coverage.BTC/USD", message: "At least 21 warmup bars are required" }] } as never);
  render(<BacktestAuthoringWorkspace />);
  await validateImplementations();
  fireEvent.click(screen.getByRole("button", { name: "Run preflight" }));
  expect(await screen.findByText(/Return to Market data and qualify a scope with sufficient retained history/)).toBeVisible();
  expect(screen.getByRole("textbox", { name: "Symbols" })).toHaveValue("BTC/USD");
  expect(screen.getByRole("button", { name: "Save immutable definition" })).toBeDisabled();
});


describe("named experiment setup and browser resume", () => {
  it("retains typed settings and exact admission inputs across reload but requires fresh preflight", async () => {
    window.history.replaceState(null, "", "/backtests/new?saved_scope_id=scope-1&experiment_id=experiment-1");
    const first = render(<BacktestAuthoringWorkspace />);
    await screen.findByRole("heading", { name: "Define and run a local backtest" });
    fireEvent.change(screen.getByRole("spinbutton", { name: "period" }), { target: { value: "37" } });
    fireEvent.change(screen.getByRole("spinbutton", { name: "Fee basis points" }), { target: { value: "4" } });
    await validateImplementations();
    fireEvent.click(screen.getByRole("button", { name: "Run preflight" }));
    await screen.findByText("Preflight passed. The definition is ready to save.");
    fireEvent.click(screen.getByRole("button", { name: "Save immutable definition" }));
    await screen.findByRole("button", { name: "Saved revision 1" });
    first.unmount();
    render(<BacktestAuthoringWorkspace />);
    expect(await screen.findByText(/Restored your unsubmitted setup/)).toBeVisible();
    expect(screen.getByRole("spinbutton", { name: "period" })).toHaveValue(37);
    expect(screen.getByRole("spinbutton", { name: "Fee basis points" })).toHaveValue(4);
    expect(screen.getByRole("button", { name: "Save immutable definition" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Queue backtest" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Run preflight" }));
    await waitFor(() => expect(preflight).toHaveBeenCalled());
    expect(vi.mocked(preflight).mock.calls.at(-1)![1]).toEqual(expect.objectContaining({ strategy_parameters: { period: 37 }, strategy_implementation_lineage: admittedProfile(maintainedProfiles[0]!).lineage, data_scope: expect.objectContaining({ saved_scope_id: "scope-1", fingerprint: savedScope.fingerprint }) }));
    expect(loadSavedDataScope).toHaveBeenCalledTimes(2);
    fireEvent.click(screen.getByRole("button", { name: "Save immutable definition" }));
    await screen.findByRole("button", { name: "Saved revision 1" });
    expect(createDefinition).toHaveBeenCalledTimes(1);
  });

  it("separates stored setup by authenticated human and resets malformed setup explicitly", async () => {
    window.history.replaceState(null, "", "/backtests/new?saved_scope_id=scope-1&experiment_id=experiment-1");
    const first = render(<BacktestAuthoringWorkspace />);
    await screen.findByRole("heading", { name: "Define and run a local backtest" });
    fireEvent.change(screen.getByRole("spinbutton", { name: "Initial cash" }), { target: { value: "12345" } });
    first.unmount();
    vi.mocked(loadAuthentication).mockResolvedValue({ authenticated: true, principal_id: "human:other", scope_id: "console-local" });
    const other = render(<BacktestAuthoringWorkspace />);
    await screen.findByRole("heading", { name: "Define and run a local backtest" });
    expect(screen.getByRole("spinbutton", { name: "Initial cash" })).toHaveValue(100000);
    other.unmount();
    localStorage.setItem(draftStorageKey("human:other", "console-local", "experiment-1", "scope-1"), JSON.stringify({ version: 1, draft: { invalid: true } }));
    render(<BacktestAuthoringWorkspace />);
    expect(await screen.findByText(/incompatible or malformed and has been reset/)).toBeVisible();
    expect(screen.getByRole("spinbutton", { name: "Initial cash" })).toHaveValue(100000);
  });

  it("loads another experiment's saved setup before writing that workspace", async () => {
    window.history.replaceState(null, "", "/backtests/new?saved_scope_id=scope-1&experiment_id=experiment-1");
    const listed = await loadExperiments(new AbortController().signal);
    vi.mocked(loadExperiments).mockResolvedValue({ ...listed, items: [...listed.items, { ...listed.items[0]!, experiment_id: "experiment-2", name: "Other question" }] });
    render(<BacktestAuthoringWorkspace />);
    await screen.findByRole("heading", { name: "Define and run a local backtest" });
    fireEvent.change(screen.getByRole("spinbutton", { name: "Initial cash" }), { target: { value: "11111" } });
    const firstKey = draftStorageKey("human:jared", "console-local", "experiment-1", "scope-1");
    const targetKey = draftStorageKey("human:jared", "console-local", "experiment-2", "scope-1");
    const stored = JSON.parse(localStorage.getItem(firstKey)!);
    localStorage.setItem(targetKey, JSON.stringify({ ...stored, draft: { ...stored.draft, initial_cash: 22222 } }));
    await waitFor(() => expect(screen.getByRole("combobox", { name: "Selected experiment" })).not.toBeDisabled());
    fireEvent.change(screen.getByRole("combobox", { name: "Selected experiment" }), { target: { value: "experiment-2" } });
    expect(await screen.findByText(/Restored your unsubmitted setup/)).toBeVisible();
    expect(screen.getByRole("spinbutton", { name: "Initial cash" })).toHaveValue(22222);
    expect(JSON.parse(localStorage.getItem(firstKey)!).draft.initial_cash).toBe(11111);
    expect(JSON.parse(localStorage.getItem(targetKey)!).draft.initial_cash).toBe(22222);
  });

  it("submits selected membership and preserves scope and experiment links", async () => {
    window.history.replaceState(null, "", "/backtests/new?saved_scope_id=scope-1&experiment_id=experiment-1");
    render(<BacktestAuthoringWorkspace />);
    await screen.findByRole("heading", { name: "Define and run a local backtest" });
    await validateImplementations();
    fireEvent.click(screen.getByRole("button", { name: "Run preflight" }));
    await screen.findByText("Preflight passed. The definition is ready to save.");
    fireEvent.click(screen.getByRole("button", { name: "Save immutable definition" }));
    await screen.findByRole("button", { name: "Saved revision 1" });
    fireEvent.click(screen.getByRole("button", { name: "Queue backtest" }));
    await waitFor(() => expect(submitExecution).toHaveBeenCalledWith(expect.anything(), "definition-1", expect.any(String), "experiment-1", 1, undefined));
    expect(new URLSearchParams(window.location.search).get("experiment_id")).toBe("experiment-1");
    expect(new URLSearchParams(window.location.search).get("saved_scope_id")).toBe("scope-1");
  });

  it("retains the interrupted command key when setup resumes and is validated again", async () => {
    window.history.replaceState(null, "", "/backtests/new?saved_scope_id=scope-1&experiment_id=experiment-1");
    vi.mocked(submitExecution).mockRejectedValueOnce(new Error("Response interrupted"));
    const first = render(<BacktestAuthoringWorkspace />);
    await screen.findByRole("heading", { name: "Define and run a local backtest" });
    await validateImplementations();
    fireEvent.click(screen.getByRole("button", { name: "Run preflight" }));
    await screen.findByText("Preflight passed. The definition is ready to save.");
    fireEvent.click(screen.getByRole("button", { name: "Save immutable definition" }));
    await screen.findByRole("button", { name: "Saved revision 1" });
    fireEvent.click(screen.getByRole("button", { name: "Queue backtest" }));
    await screen.findByText("Response interrupted");
    const key = vi.mocked(submitExecution).mock.calls.at(-1)![2];
    first.unmount();
    window.history.replaceState(null, "", "/backtests/new?saved_scope_id=scope-1&experiment_id=experiment-1&source_execution_id=unrelated-source&copy=variation");
    render(<BacktestAuthoringWorkspace />);
    await screen.findByText(/An earlier submission has no confirmed response/);
    expect(loadDefinition).toHaveBeenCalledWith(expect.anything(), "definition-1", 1);
    expect(screen.getByRole("combobox", { name: "Selected experiment" })).toBeDisabled();
    expect(screen.getByRole("spinbutton", { name: "period" })).toBeDisabled();
    expect(createDefinition).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "Retry existing submission" }));
    await waitFor(() => expect(vi.mocked(submitExecution).mock.calls.at(-1)![2]).toBe(key));
  });
});

describe("source-linked repeated runs", () => {
  function sourceConfiguration() {
    const scope = { saved_scope_id: savedScope.saved_scope_id, fingerprint: savedScope.fingerprint, asset_class: savedScope.asset_class, symbols: savedScope.symbols, universe: savedScope.universe, timeframe: savedScope.timeframe, interval: savedScope.interval, start: savedScope.start, end: savedScope.end, source_policy: savedScope.source_policy, manifest_artifact_id: savedScope.manifest_artifact_id, quality_artifact_id: savedScope.quality_artifact_id, evidence_status: savedScope.evidence_status, evidence_reason: savedScope.evidence_reason };
    return { ...definition, definition: { ...preflightResponse.normalized_definition, data_scope: scope, strategy_implementation_lineage: admittedProfile(maintainedProfiles[0]!).lineage, risk_implementation_lineage: admittedProfile(maintainedProfiles[1]!).lineage } };
  }

  it("copies an exact source into a variation, exposes parameter changes and submits immutable lineage", async () => {
    const source = sourceConfiguration();
    window.history.replaceState(null, "", "/backtests/new?experiment_id=experiment-1&source_execution_id=source-A&copy=variation");
    vi.mocked(loadDefinition).mockResolvedValue(source as never);
    vi.mocked(loadExecution).mockImplementation(async (_signal, id) => (id === "source-A" ? { ...completed, execution_id: "source-A", experiment_id: "experiment-1" } : completed) as never);
    vi.mocked(preflight).mockResolvedValue({ ...preflightResponse, definition_fingerprint: "b".repeat(64) } as never);
    vi.mocked(createDefinition).mockResolvedValue({ ...definition, definition_id: "definition-B", fingerprint: "b".repeat(64) } as never);
    render(<BacktestAuthoringWorkspace />);
    expect(await screen.findByText(/Copied the source settings/)).toBeVisible();
    expect(loadDefinition).toHaveBeenCalledWith(expect.anything(), "definition-1", 1);
    expect(submitExecution).not.toHaveBeenCalled();
    fireEvent.change(screen.getByRole("spinbutton", { name: "period" }), { target: { value: "37" } });
    expect(screen.getByText((_content, element) => element?.tagName === "DD" && Boolean(element.textContent?.includes('This setup: {"period":37}')))).toBeVisible();
    expect(source.definition.strategy_parameters).toEqual({ period: 20 });
    fireEvent.click(screen.getByRole("button", { name: "Run preflight" }));
    await screen.findByText("Preflight passed. The definition is ready to save.");
    fireEvent.click(screen.getByRole("button", { name: "Save immutable definition" }));
    await screen.findByRole("button", { name: "Saved revision 1" });
    fireEvent.click(screen.getByRole("button", { name: "Queue backtest" }));
    await waitFor(() => expect(submitExecution).toHaveBeenCalledWith(expect.anything(), "definition-B", expect.any(String), "experiment-1", 1, "source-A"));
    expect(source.definition.strategy_parameters).toEqual({ period: 20 });
  });

  it("reuses the source definition after fresh preflight and creates a command only on explicit queue", async () => {
    const source = sourceConfiguration();
    window.history.replaceState(null, "", "/backtests/new?experiment_id=experiment-1&source_execution_id=source-A&copy=again");
    vi.mocked(loadDefinition).mockResolvedValue(source as never);
    vi.mocked(loadExecution).mockImplementation(async (_signal, id) => (id === "source-A" ? { ...completed, execution_id: "source-A", experiment_id: "experiment-1" } : completed) as never);
    render(<BacktestAuthoringWorkspace />);
    await screen.findByText(/Copied the source settings/);
    expect(screen.getByText(/No configuration changes/)).toBeVisible();
    expect(submitExecution).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Run preflight" }));
    await screen.findByText("Preflight passed. The definition is ready to save.");
    fireEvent.click(screen.getByRole("button", { name: "Save immutable definition" }));
    await screen.findByRole("button", { name: "Saved revision 1" });
    expect(createDefinition).not.toHaveBeenCalled();
    expect(submitExecution).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Queue backtest" }));
    await waitFor(() => expect(submitExecution).toHaveBeenCalledWith(expect.anything(), "definition-1", expect.any(String), "experiment-1", 1, "source-A"));
    expect(vi.mocked(submitExecution).mock.calls.at(-1)![2]).not.toBe(completed.idempotency_key);
  });
});


it("gives retained source verification a fresh 65-second budget after metadata discovery", async () => {
  vi.useFakeTimers();
  vi.spyOn(AbortSignal, "timeout").mockImplementation((milliseconds) => {
    const controller = new AbortController();
    setTimeout(() => controller.abort(new DOMException("Request timed out", "TimeoutError")), milliseconds);
    return controller.signal;
  });
  vi.mocked(loadCatalogue).mockImplementationOnce(async () => {
    await new Promise((resolve) => setTimeout(resolve, 12_000));
    return catalogue as never;
  });
  let verificationSignal: AbortSignal | undefined;
  vi.mocked(loadSavedDataScope).mockImplementationOnce((signal) => {
    verificationSignal = signal;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => resolve(savedScope as never), 39_000);
      signal.addEventListener("abort", () => { clearTimeout(timer); reject(signal.reason); }, { once: true });
    });
  });
  window.history.replaceState(null, "", "/backtests/new?saved_scope_id=scope-1&experiment_id=experiment-1");
  const view = render(<BacktestAuthoringWorkspace />);
  try {
    await act(async () => { await vi.advanceTimersByTimeAsync(12_000); });
    expect(verificationSignal).toBeDefined();
    expect(verificationSignal?.aborted).toBe(false);
    await act(async () => { await vi.advanceTimersByTimeAsync(39_000); });
    expect(verificationSignal?.aborted).toBe(false);
    expect(screen.getByRole("heading", { name: "Define and run a local backtest" })).toBeVisible();
    expect(screen.getAllByText("Fixture scope").length).toBeGreaterThanOrEqual(1);
    expect(screen.queryByText("Authoring unavailable")).not.toBeInTheDocument();
  } finally { view.unmount(); vi.useRealTimers(); }
});


it("restores the exact Run-to-Review context from an execution deep link without resubmitting", async () => {
  window.history.replaceState(null, "", "/backtests/new?execution_id=execution-1&saved_scope_id=scope-1&experiment_id=experiment-1");
  vi.mocked(submitExecution).mockClear();
  render(<BacktestAuthoringWorkspace />);
  expect(await screen.findByRole("heading", { name: "Completed" })).toBeVisible();
  expect(screen.getByRole("link", { name: "Open run review" })).toHaveAttribute("href", "/backtests?saved_scope_id=scope-1&experiment_id=experiment-1&execution_id=execution-1&run_id=run-1");
  expect(submitExecution).not.toHaveBeenCalled();
});
