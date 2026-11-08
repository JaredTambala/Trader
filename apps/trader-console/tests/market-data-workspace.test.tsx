/** Data journey component contracts: real workspace/panel, mocked HTTP and chart renderer.
 * Proves selection, disclosure, recovery and exact handoff; real API/browser checks own persistence.
 */
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { BarsResponse, MarketDataset, SavedDataScope } from "../src/features/market-data/client";
import { MarketDataWorkspace } from "../src/features/market-data/market-data-workspace";
import { compareSavedDataScopes, loadQualificationStatus, loadQualification, loadFrozenSnapshots, loadMarketBars, loadMarketDataEvidence, loadMarketDatasets, loadSavedDataScope, loadSavedDataScopes, revalidateSavedDataScope, saveDataScope } from "../src/features/market-data/client";

vi.mock("../src/features/market-data/chart", () => ({
  MarketChart: ({ bars }: { bars: unknown[] }) => <div data-testid="market-chart">chart ({bars.length} bars)</div>,
}));
vi.mock("../src/features/market-data/client", () => ({
  loadQualificationStatus: vi.fn(),
  loadQualificationJobs: vi.fn().mockResolvedValue({ items: [], total: 0, limit: 20, offset: 0 }),
  qualificationRecoveryKey: vi.fn().mockResolvedValue(null),
  loadFrozenSnapshots: vi.fn(),
  loadQualification: vi.fn(),
  qualifyData: vi.fn(),
  loadMarketDatasets: vi.fn(),
  loadMarketBars: vi.fn(),
  loadMarketDataEvidence: vi.fn(),
  loadSavedDataScope: vi.fn(),
  loadSavedDataScopes: vi.fn(),
  compareSavedDataScopes: vi.fn(),
  revalidateSavedDataScope: vi.fn(),
  saveDataScope: vi.fn(),
  datasetKey: (dataset: MarketDataset) => [dataset.asset_class, dataset.symbol, dataset.timeframe, dataset.source ?? ""].join("|"),
}));

const dataset: MarketDataset = {
  asset_class: "stock", symbol: "AAPL", timeframe: "1Min", source: "alpaca",
  first_ts: "2026-09-10T09:30:00Z", last_ts: "2026-09-10T16:00:00Z", bar_count: 2,
};
const bars: BarsResponse = {
  items: [
    { symbol: "AAPL", timeframe: "1Min", ts: "2026-09-10T09:30:00Z", open: 100, high: 102, low: 99, close: 101, volume: 500, source: "alpaca" },
    { symbol: "AAPL", timeframe: "1Min", ts: "2026-09-10T09:31:00Z", open: 101, high: 103, low: 100, close: 102, volume: 600, source: "alpaca" },
  ],
  page: { limit: 50000, offset: 0, total: 2, has_more: false },
};

const saved: SavedDataScope = {
      saved_scope_id: "11111111-1111-4111-8111-111111111111",
      scope_id: "paper-primary",
      revision: 1,
      fingerprint: "a".repeat(64),
      name: "AAPL research slice",
      asset_class: "stock",
      symbols: ["AAPL"],
      universe: null,
      timeframe: "1Min",
      interval: "1Min",
      start: "2026-09-10T09:30:00Z",
      end: "2026-09-10T16:00:00Z",
      source_policy: { accept_extended_hours: false, provider: "alpaca", source: "alpaca", allow_fallback: false },
      research_role: "backtest_authoring",
      manifest_artifact_id: "manifest-1",
      quality_artifact_id: "quality-1",
      evidence_status: "active",
      evidence_reason: null,
      created_by: "console-operator",
      idempotency_key: "key-1",
      created_at: "2026-09-10T16:01:00Z",
      updated_at: "2026-09-10T16:01:00Z",
    };

beforeEach(() => {
  window.history.replaceState(null, "", "/data");
  vi.mocked(loadQualification).mockReset();
  vi.mocked(loadFrozenSnapshots).mockReset().mockResolvedValue({ items: [], total: 0, offset: 0, limit: 20, calendar_status: "unavailable", calendar_id: null });
  vi.mocked(loadMarketDatasets).mockReset().mockResolvedValue({ items: [dataset], page: { limit: 500, offset: 0, total: 1, has_more: false } });
  vi.mocked(loadMarketBars).mockReset().mockResolvedValue(bars);
  vi.mocked(loadMarketDataEvidence).mockReset().mockResolvedValue({ state: "complete", evidence_reason: "Evidence matches.", scope: { asset_class: "stock", symbols: ["AAPL"], timeframe: "1Min", interval: "1Min", bar_type: "trade_bar", start: "2026-09-10T09:30:00Z", end: "2026-09-10T16:00:00Z" }, warnings: [], findings: [], provenance: [], coverage: {}, manifest: null, quality: null, provider: "alpaca", source_policy: "alpaca" });
  vi.mocked(loadSavedDataScope).mockReset();
  vi.mocked(loadSavedDataScopes).mockReset().mockResolvedValue({ items: [], page: { limit: 100, offset: 0, total: 0, has_more: false } });
  vi.mocked(revalidateSavedDataScope).mockReset();
  vi.mocked(saveDataScope).mockReset();
  vi.mocked(compareSavedDataScopes).mockReset().mockResolvedValue({ state: "ready", comparison_dimensions: ["source", "window"], comparable_pair_count: 1, excluded_pair_count: 0, alternatives: [], pairs: [] });
});

describe("market data exploration workflow", () => {
  it("discovers a dataset, requests its UTC range, and exposes chart plus source rows", async () => {
    const user = userEvent.setup();
    render(<MarketDataWorkspace />);
    expect(screen.getByRole("heading", { name: "Market data" })).toBeVisible();
    expect(screen.getByText(/Choose symbols and a timeframe/)).toBeVisible();
    expect(await screen.findByRole("heading", { name: "AAPL · 1Min" })).toBeVisible();
    expect(await screen.findByTestId("market-chart")).toHaveTextContent("2 bars");
    const choose = screen.getByRole("heading", { name: "Choose data" });
    const explore = screen.getByRole("heading", { name: "Explore it" });
    const check = screen.getByRole("heading", { name: "Check and save" });
    expect(choose.compareDocumentPosition(explore) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(explore.compareDocumentPosition(check) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getByText("2026-09-10 09:30:00 UTC")).not.toBeVisible();
    expect(screen.getByText("Evidence matches.")).not.toBeVisible();
    await user.click(screen.getByText("Inspect bar rows"));
    expect(screen.getByText("2026-09-10 09:30:00 UTC")).toBeVisible();
    await user.click(screen.getByText("Source evidence for the preview"));
    expect(screen.getByText("Evidence matches.")).toBeVisible();
    expect(screen.getByText("500")).toBeVisible();
    expect(vi.mocked(loadMarketBars).mock.calls[0]?.[1]).toMatchObject({ asset_class: "stock", symbol: "AAPL", timeframe: "1Min", source: "alpaca" });
    await user.click(screen.getByRole("button", { name: "Check and save dataset" }));
    expect(screen.getByRole("dialog", { name: "Check and save dataset" })).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Close Check and save dataset" }));
    expect(screen.queryByRole("dialog", { name: "Check and save dataset" })).not.toBeInTheDocument();
  });

  it("shows a truthful empty result when the selected range has no rows", async () => {
    vi.mocked(loadMarketBars).mockResolvedValue({ items: [], page: { limit: 50000, offset: 0, total: 0, has_more: false } });
    render(<MarketDataWorkspace />);
    expect(await screen.findByText(/No bars match this symbol/)).toBeVisible();
    expect(screen.queryByTestId("market-chart")).not.toBeInTheDocument();
  });

  it("shows unavailable discovery evidence when the database has no datasets", async () => {
    vi.mocked(loadMarketDatasets).mockResolvedValue({
      items: [],
      page: { limit: 500, offset: 0, total: 0, has_more: false },
      discovery: {
        provider: "alpaca",
        catalogue_completeness: "unavailable",
        catalogue_freshness: "unknown",
        can_discover: false,
        can_load: false,
        load_capability: "unavailable",
        reason: "No stored dataset slices are available for this Console scope.",
      },
    });

    render(<MarketDataWorkspace />);

    await userEvent.click(await screen.findByText("Inventory status"));
    expect(screen.getByText("Catalogue: unavailable")).toBeVisible();
    expect(screen.getByText("Discovery: unavailable")).toBeVisible();
    expect(screen.getByText("Loading: unavailable")).toBeVisible();
    expect(screen.getByText("No stored dataset slices are available for this Console scope.")).toBeVisible();
  });

  it("keeps complete catalogue and load capability as separate visible states", async () => {
    vi.mocked(loadMarketDatasets).mockResolvedValue({
      items: [dataset],
      page: { limit: 500, offset: 0, total: 1, has_more: false },
      discovery: {
        provider: "alpaca",
        catalogue_completeness: "complete",
        catalogue_freshness: "fresh",
        can_discover: true,
        can_load: true,
        load_capability: "load_capable",
        reason: "Provider receipt covers the requested scope.",
      },
    });

    render(<MarketDataWorkspace />);

    await userEvent.click(await screen.findByText("Inventory status"));
    expect(screen.getByText("Catalogue: complete")).toBeVisible();
    expect(screen.getByText("Freshness: fresh")).toBeVisible();
    expect(screen.getByText("Discovery: available")).toBeVisible();
    expect(screen.getByText("Loading: capable")).toBeVisible();
    expect(screen.getByText("Provider receipt covers the requested scope.")).toBeVisible();
  });

  it("applies a range and retries a failed bars request", async () => {
    vi.mocked(loadMarketBars).mockRejectedValueOnce(new Error("Console database is unavailable")).mockResolvedValueOnce(bars);
    const user = userEvent.setup();
    render(<MarketDataWorkspace />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Console database is unavailable");
    await user.click(screen.getByRole("button", { name: "Retry bars" }));
    expect(await screen.findByTestId("market-chart")).toBeVisible();
    const from = screen.getByLabelText("From UTC");
    await user.clear(from);
    await user.type(from, "2026-09-10T10:00");
    await user.click(screen.getByRole("button", { name: "Apply range" }));
    await waitFor(() => expect(vi.mocked(loadMarketBars).mock.calls.at(-1)?.[1]).toMatchObject({ start: "2026-09-10T10:00:00.000Z" }));
  });

  it("cancels discovery when the workspace unmounts", async () => {
    let signal: AbortSignal | undefined;
    vi.mocked(loadMarketDatasets).mockImplementation((_requestSignal) => {
      signal = _requestSignal;
      return new Promise<never>(() => {});
    });
    const view = render(<MarketDataWorkspace />);
    await waitFor(() => expect(loadMarketDatasets).toHaveBeenCalled());
    view.unmount();
    expect(signal?.aborted).toBe(true);
  });

  it("reopens a previously saved scope without asking for evidence references", async () => {
    vi.mocked(loadSavedDataScopes).mockResolvedValue({ items: [saved], page: { limit: 100, offset: 0, total: 1, has_more: false } });
    vi.mocked(loadSavedDataScope).mockResolvedValue(saved);
    vi.mocked(loadMarketBars).mockResolvedValue({ ...bars, page: { ...bars.page, total: 60000, has_more: true } });
    const user = userEvent.setup();
    render(<MarketDataWorkspace />);
    await screen.findByRole("heading", { name: "AAPL · 1Min" });
    await user.click(screen.getByRole("button", { name: "Saved datasets" }));
    expect(screen.queryByTestId("market-chart")).not.toBeVisible();
    await user.type(screen.getByLabelText("Search saved datasets"), "AAPL");
    await user.click(screen.getByRole("button", { name: `Open ${saved.name}` }));
    expect(await screen.findByText("Reopened exact scope (active). This scope has no qualification receipt.")).toBeVisible();
    expect(vi.mocked(loadSavedDataScope)).toHaveBeenCalledWith(expect.anything(), saved.saved_scope_id);
    expect(screen.getByRole("link", { name: "Use in experiment" })).toBeVisible();
    expect(window.location.search).toBe(`?saved_scope_id=${saved.saved_scope_id}`);
    await user.click(screen.getByRole("button", { name: "Close Check and save dataset" }));
    await user.click(screen.getByRole("button", { name: "Create dataset" }));
    await user.click(screen.getByRole("button", { name: "Next window" }));
    await waitFor(() => expect(loadMarketBars).toHaveBeenLastCalledWith(expect.anything(), expect.objectContaining({ offset: 50000 })));
    expect(window.location.search).toBe(`?saved_scope_id=${saved.saved_scope_id}`);
    await user.click(screen.getByRole("button", { name: "Saved datasets" }));
    await user.click(screen.getByRole("button", { name: `Open ${saved.name}` }));
    expect(await screen.findByRole("link", { name: "Use in experiment" })).toHaveAttribute("href", `/backtests/new?saved_scope_id=${saved.saved_scope_id}`);
  });
});


it("starts a retained receipt URL once after initial catalogue selection settles", async () => {
  window.history.replaceState(null, "", "/data?qualification_id=retained-receipt");
  vi.mocked(loadQualificationStatus).mockImplementation(() => new Promise<never>(() => {}));
  let finishDiscovery: (() => void) | undefined;
  vi.mocked(loadMarketDatasets).mockImplementation(() => new Promise((resolve) => {
    finishDiscovery = () => resolve({ items: [dataset], page: { limit: 500, offset: 0, total: 1, has_more: false } });
  }));
  render(<MarketDataWorkspace />);
  await waitFor(() => expect(loadMarketDatasets).toHaveBeenCalledTimes(1));
  expect(loadQualificationStatus).not.toHaveBeenCalled();
  await act(async () => { finishDiscovery?.(); });
  await screen.findByRole("heading", { name: "AAPL · 1Min" });
  await waitFor(() => expect(loadQualificationStatus).toHaveBeenCalledTimes(1));
  expect(vi.mocked(loadQualificationStatus).mock.calls[0]?.[0].aborted).toBe(false);
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: "Close Check and save dataset" }));
  await user.click(screen.getByRole("button", { name: "Check and save dataset" }));
  expect(window.location.search).toBe("");
  expect(vi.mocked(loadQualificationStatus).mock.calls[0]?.[0].aborted).toBe(true);
  expect(loadQualificationStatus).toHaveBeenCalledTimes(1);
  expect(screen.getByRole("button", { name: "Run checks and save" })).toBeVisible();
});


it("extends saved-scope discovery through the existing offset query", async () => {
  vi.mocked(loadSavedDataScopes).mockResolvedValueOnce({ items: [], page: { limit: 100, offset: 0, total: 101, has_more: true } }).mockResolvedValueOnce({ items: [], page: { limit: 100, offset: 100, total: 101, has_more: false } });
  const user = userEvent.setup();
  render(<MarketDataWorkspace />);
  await user.click(screen.getByRole("button", { name: "Saved datasets" }));
  await user.click(await screen.findByRole("button", { name: "Load more saved datasets" }));
  await waitFor(() => expect(loadSavedDataScopes).toHaveBeenLastCalledWith(expect.anything(), 100));
  await waitFor(() => expect(screen.queryByRole("button", { name: "Load more saved datasets" })).not.toBeInTheDocument());
});

// Availability is independently exercised by workflow-gate.test.tsx.
vi.mock("../src/features/connection/workflow-gate", () => ({ WorkflowGate: ({ children }: { children: import("react").ReactNode }) => children }));


it("carries the selected SPY/QQQ series and edited dates into qualification while preserving preview changes", async () => {
  const user = userEvent.setup();
  const items = ["SPY", "QQQ"].map((symbol) => ({ ...dataset, symbol, timeframe: "1Hour", first_ts: "2023-12-01T00:00:00Z", last_ts: "2025-01-01T00:00:00Z" }));
  vi.mocked(loadMarketDatasets).mockResolvedValue({ items, page: { limit: 500, offset: 0, total: 2, has_more: false } });
  render(<MarketDataWorkspace />);
  await user.click(await screen.findByLabelText("Select SPY (stock)"));
  await user.click(screen.getByLabelText("Select QQQ (stock)"));
  await user.click(screen.getByRole("button", { name: "Explore selected data" }));
  expect(screen.getByRole("heading", { name: "Explore it" })).toHaveFocus();
  await user.clear(screen.getByLabelText("From UTC"));
  await user.type(screen.getByLabelText("From UTC"), "2024-01-01T00:00");
  expect(screen.getByRole("button", { name: "Check and save dataset" })).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "Apply range" }));
  await user.click(screen.getByRole("button", { name: "Saved datasets" }));
  expect(screen.getByRole("heading", { name: "Saved datasets" })).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Create dataset" }));
  expect(screen.getByLabelText("From UTC")).toHaveValue("2024-01-01T00:00");
  await user.selectOptions(screen.getByLabelText("Preview symbol"), "stock|QQQ|1Hour|alpaca");
  await waitFor(() => expect(loadMarketBars).toHaveBeenLastCalledWith(expect.any(AbortSignal), expect.objectContaining({ symbol: "QQQ", timeframe: "1Hour", start: "2024-01-01T00:00:00.000Z", end: "2025-01-01T00:00:00.000Z" })));
  await user.click(screen.getByRole("button", { name: "Check and save dataset" }));
  const dialog = within(screen.getByRole("dialog"));
  await user.click(dialog.getByText("Edit symbols and dates", { exact: true }));
  expect(dialog.getByRole("checkbox", { name: "SPY" })).toBeChecked();
  expect(dialog.getByRole("checkbox", { name: "QQQ" })).toBeChecked();
  expect(dialog.getByLabelText("Qualification from UTC")).toHaveValue("2024-01-01T00:00");
  expect(dialog.getByText(/No single retained source supports/)).toBeVisible();
});


it("searches saved datasets separately and preserves explicit comparison selections", async () => {
  const other = { ...saved, saved_scope_id: "other-scope", name: "QQQ hourly", symbols: ["QQQ"], timeframe: "1Hour", source_policy: { ...saved.source_policy, source: "secondary" } };
  vi.mocked(loadSavedDataScopes).mockResolvedValue({ items: [saved, other], page: { limit: 100, offset: 0, total: 2, has_more: false } });
  const user = userEvent.setup();
  render(<MarketDataWorkspace />);
  await screen.findByTestId("market-chart");
  expect(screen.queryByRole("button", { name: `Open ${saved.name}` })).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Saved datasets" }));
  await user.type(screen.getByLabelText("Search saved datasets"), "secondary");
  expect(screen.getByRole("button", { name: "Open QQQ hourly" })).toBeVisible();
  expect(screen.queryByRole("button", { name: `Open ${saved.name}` })).not.toBeInTheDocument();
  await user.click(screen.getByText("Compare saved datasets", { exact: true }));
  await user.click(screen.getByRole("button", { name: "Compare selected datasets" }));
  await waitFor(() => expect(compareSavedDataScopes).toHaveBeenCalledWith(expect.any(AbortSignal), { saved_scope_ids: [saved.saved_scope_id, other.saved_scope_id], comparison_dimensions: ["source", "window"] }));
  expect(await screen.findByText(/1 comparable pair/)).toBeVisible();
  await user.clear(screen.getByLabelText("Search saved datasets"));
  await user.type(screen.getByLabelText("Search saved datasets"), "nonexistent");
  expect(screen.getByText("No loaded saved datasets match this search.")).toBeVisible();
});

it("starts a fresh check of the browsing selection after reopening a saved dataset", async () => {
  vi.mocked(loadSavedDataScopes).mockResolvedValue({ items: [saved], page: { limit: 100, offset: 0, total: 1, has_more: false } });
  vi.mocked(loadSavedDataScope).mockResolvedValue(saved);
  const user = userEvent.setup();
  render(<MarketDataWorkspace />);
  await screen.findByTestId("market-chart");
  await user.click(screen.getByRole("button", { name: "Saved datasets" }));
  await user.click(screen.getByRole("button", { name: `Open ${saved.name}` }));
  await screen.findByRole("link", { name: "Use in experiment" });
  await user.click(screen.getByRole("button", { name: "Close Check and save dataset" }));
  await user.click(screen.getByRole("button", { name: "Create dataset" }));
  await user.click(screen.getByRole("button", { name: "Check and save dataset" }));
  expect(screen.queryByRole("link", { name: "Use in experiment" })).not.toBeInTheDocument();
  expect(window.location.search).toBe("");
  expect(screen.getByRole("button", { name: "Run checks and save" })).toBeVisible();
});


it("keeps range presets inside common cohort coverage after changing the preview symbol", async () => {
  const items = [
    { ...dataset, symbol: "SPY", first_ts: "2023-01-01T00:00:00Z", last_ts: "2025-01-01T00:00:00Z" },
    { ...dataset, symbol: "QQQ", first_ts: "2024-01-01T00:00:00Z", last_ts: "2024-12-31T00:00:00Z" },
  ];
  vi.mocked(loadMarketDatasets).mockResolvedValue({ items, page: { limit: 500, offset: 0, total: 2, has_more: false } });
  const user = userEvent.setup();
  render(<MarketDataWorkspace />);
  await user.click(await screen.findByLabelText("Select SPY (stock)"));
  await user.click(screen.getByLabelText("Select QQQ (stock)"));
  await user.click(screen.getByRole("button", { name: "Explore selected data" }));
  await user.selectOptions(screen.getByLabelText("Preview symbol"), "stock|SPY|1Min|alpaca");
  await user.click(screen.getByRole("button", { name: "1 day" }));
  await user.click(screen.getByRole("button", { name: "All available" }));
  expect(screen.getByLabelText("From UTC")).toHaveValue("2024-01-01T00:00");
  expect(screen.getByLabelText("To UTC")).toHaveValue("2024-12-31T00:00");
  await waitFor(() => expect(loadMarketBars).toHaveBeenLastCalledWith(expect.any(AbortSignal), expect.objectContaining({ symbol: "SPY", start: "2024-01-01T00:00:00.000Z", end: "2024-12-31T00:00:00.000Z" })));
});
