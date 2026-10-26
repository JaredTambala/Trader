/** Component contracts for exact selection, retained producer evidence, and request recovery.
 * HTTP/storage behavior belongs to API and browser integration checks; no data-fitness claim is made by these fixtures.
 */
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { DataQualificationPanel } from "../src/features/market-data/qualification-panel";
import { loadFrozenSnapshots, loadQualification, loadSavedDataScope, qualifyData, type DataQualificationResponse, type FrozenEquitySnapshot } from "../src/features/market-data/client";

vi.mock("../src/features/market-data/client", () => ({ loadFrozenSnapshots: vi.fn(), loadQualification: vi.fn(), loadSavedDataScope: vi.fn(), qualifyData: vi.fn() }));
const saved = {
  saved_scope_id: "11111111-1111-4111-8111-111111111111", qualification_id: "22222222-2222-4222-8222-222222222222", scope_id: "local", revision: 1 as const, fingerprint: "a".repeat(64),
  name: "Exact AAPL slice", asset_class: "stock" as const, symbols: ["AAPL"], universe: null, timeframe: "1Min", interval: "1Min",
  start: "2026-09-10T13:30:00Z", end: "2026-09-10T20:00:00Z",
  source_policy: { provider: "alpaca", source: "alpaca", allow_fallback: false, equity_snapshot_id: "bounded-child", equity_source: { feed: "sip", adjustment: "raw", timestamp_convention: "interval_start" }, calendar_id: "exchange-v1", corporate_actions_status: "unqualified" as const },
  research_role: "backtest_authoring", manifest_artifact_id: "actual-manifest", quality_artifact_id: "actual-quality", evidence_status: "active" as const, evidence_reason: null,
  created_by: "human:jared", idempotency_key: "key", created_at: "2026-09-10T20:01:00Z", updated_at: "2026-09-10T20:01:00Z",
};
const receipt: DataQualificationResponse = {
  qualification_id: saved.qualification_id, scope_id: "local", owner: "human:jared", status: "qualified", idempotent_replay: false,
  saved_scope: saved, handoff: saved, manifest: { observations: 390 }, quality: { total_bars: 390, symbols_detail: [{ symbol: "AAPL", bar_count: 390, expected_bar_count: 390, missing_bar_count: 0, missing_gap_count: 0, zero_activity_bars: 0, action: "usable" }] },
  equity_quality: null, policy: null, warnings: ["Corporate action context not qualified."], limitations: ["Data evidence does not approve a strategy."], created_at: saved.created_at,
};
const snapshot: FrozenEquitySnapshot = { snapshot_id: "frozen-capture", row_count: 800, timeframe: "1Min", start: saved.start, end: saved.end, symbols: ["AAPL", "MSFT"], source: { provider: "alpaca", feed: "sip", adjustment: "raw" } };
const props = { dataset: { asset_class: "stock" as const, symbol: "AAPL", timeframe: "1Min", source: "alpaca", bar_count: 500000, first_ts: saved.start, last_ts: saved.end }, provider: "alpaca", start: saved.start, end: saved.end, savedScopes: [], onSaved: vi.fn() };

beforeEach(() => {
  vi.clearAllMocks();
  window.history.replaceState(null, "", "/data");
  vi.mocked(loadFrozenSnapshots).mockResolvedValue({ items: [snapshot], total: 1, offset: 0, limit: 20, calendar_status: "available", calendar_id: "exchange-v1" });
  vi.mocked(qualifyData).mockReset().mockResolvedValue(receipt);
  vi.mocked(loadQualification).mockReset().mockResolvedValue(receipt);
  vi.mocked(loadSavedDataScope).mockReset().mockResolvedValue(saved);
});

it("qualifies the full stored selection without artifact entry and hands off the server saved scope", async () => {
  const user = userEvent.setup();
  render(<DataQualificationPanel {...props} />);
  expect(screen.queryByLabelText("Manifest artifact reference")).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Qualify and save exact scope" }));
  await screen.findByRole("article", { name: "Retained qualification" });
  expect(qualifyData).toHaveBeenCalledWith(expect.anything(), expect.objectContaining({ symbols: ["AAPL"], start: saved.start, end: saved.end, equity_policy: null, equity_snapshot_id: null }));
  expect(screen.getByRole("link", { name: "Use in experiment" })).toHaveAttribute("href", `/backtests/new?saved_scope_id=${saved.saved_scope_id}`);
  expect(screen.getByText("Corporate action context not qualified.")).toBeVisible();
  expect(screen.getByRole("table")).toHaveTextContent("Observed bars");
  expect(window.location.search).toBe(`?qualification_id=${receipt.qualification_id}`);
});

it("recovers an ambiguous submission with the identical payload and idempotency key", async () => {
  vi.mocked(qualifyData).mockRejectedValueOnce(new Error("Connection lost")).mockResolvedValueOnce({ ...receipt, idempotent_replay: true });
  const user = userEvent.setup();
  render(<DataQualificationPanel {...props} />);
  await user.click(screen.getByRole("button", { name: "Qualify and save exact scope" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Retry uses the same request identity");
  await user.click(screen.getByRole("button", { name: "Retry qualification" }));
  expect(await screen.findByText(/Recovered retained qualification/)).toBeVisible();
  expect(vi.mocked(qualifyData).mock.calls[0]?.[1]).toEqual(vi.mocked(qualifyData).mock.calls[1]?.[1]);
});

it("selects exact snapshot symbols/window and requests study-specific checks only when explicit", async () => {
  const user = userEvent.setup();
  render(<DataQualificationPanel {...props} />);
  await user.selectOptions(screen.getByLabelText("Data to qualify"), "snapshot");
  await user.selectOptions(await screen.findByLabelText("Frozen snapshot"), snapshot.snapshot_id);
  await user.click(screen.getByLabelText("MSFT"));
  await user.click(screen.getByLabelText("Add explicit equity session and decision-window eligibility checks"));
  expect(screen.getByLabelText("Decision time (America/New_York)")).toHaveValue("11:30");
  await user.click(screen.getByRole("button", { name: "Qualify and save exact scope" }));
  await waitFor(() => expect(qualifyData).toHaveBeenCalled());
  expect(vi.mocked(qualifyData).mock.calls[0]?.[1]).toMatchObject({ equity_snapshot_id: snapshot.snapshot_id, symbols: ["AAPL"], provider: "alpaca", source: "alpaca", equity_policy: { decision_clock: "11:30", history_minutes: 60, maximum_age_seconds: 60, normal_sessions_only: true, require_positive_volume: true } });
});

it("keeps real exclusion reasons visible and disables blocked handoff", async () => {
  vi.mocked(qualifyData).mockResolvedValue({ ...receipt, status: "blocked", saved_scope: { ...saved, evidence_status: "unavailable", evidence_reason: "Session exclusions remain." }, equity_quality: { assessment: { sessions: [{ symbol: "AAPL", session_date: "2026-09-10", research_sample_eligible: false, research_exclusions: ["missing", "zero_volume"], counts: { missing: 4, duplicate: 2, zero_volume: 3 }, decision: { exclusions: ["missing", "stale"] } }] } } });
  const user = userEvent.setup();
  render(<DataQualificationPanel {...props} />);
  await user.click(screen.getByRole("button", { name: "Qualify and save exact scope" }));
  expect(await screen.findByText(/1 symbol sessions assessed · 1 excluded/)).toBeVisible();
  expect(within(screen.getByLabelText("Session exclusion reasons")).getByText("zero volume: 1 symbol sessions")).toBeVisible();
  expect(screen.getByText(/Backtest handoff blocked/)).toBeVisible();
  expect(screen.queryByRole("link", { name: "Use in experiment" })).not.toBeInTheDocument();
});

it("invalidates a retained receipt and request identity when the selection changes", async () => {
  const user = userEvent.setup();
  render(<DataQualificationPanel {...props} />);
  await user.click(screen.getByRole("button", { name: "Qualify and save exact scope" }));
  await screen.findByRole("link", { name: "Use in experiment" });
  await user.type(screen.getByLabelText("Saved scope name"), " revised");
  expect(screen.queryByRole("article", { name: "Retained qualification" })).not.toBeInTheDocument();
  expect(window.location.search).toBe("");
  await user.click(screen.getByRole("button", { name: "Qualify and save exact scope" }));
  await waitFor(() => expect(qualifyData).toHaveBeenCalledTimes(2));
  expect(vi.mocked(qualifyData).mock.calls[0]?.[1].idempotency_key).not.toBe(vi.mocked(qualifyData).mock.calls[1]?.[1].idempotency_key);
});

it("reopens a receipt URL and revalidates its exact identity", async () => {
  window.history.replaceState(null, "", `/data?qualification_id=${receipt.qualification_id}`);
  render(<DataQualificationPanel {...props} />);
  await screen.findByRole("article", { name: "Retained qualification" });
  expect(loadQualification).toHaveBeenCalledWith(expect.anything(), receipt.qualification_id);
  expect(qualifyData).not.toHaveBeenCalled();
});

it("reopens a saved-scope selection through its retained qualification and shows stale evidence", async () => {
  vi.mocked(loadQualification).mockResolvedValue({ ...receipt, status: "stale", saved_scope: { ...saved, evidence_status: "stale", evidence_reason: "Content changed." } });
  const user = userEvent.setup();
  render(<DataQualificationPanel {...props} savedScopes={[saved]} />);
  await user.selectOptions(screen.getByLabelText("Reopen saved scope"), saved.saved_scope_id);
  expect(await screen.findByText("Content changed.")).toBeVisible();
  expect(loadQualification).toHaveBeenCalledWith(expect.anything(), receipt.qualification_id);
  expect(screen.queryByRole("link", { name: "Use in experiment" })).not.toBeInTheDocument();
});

it("ignores a late result from an abandoned cohort while preserving the new selection", async () => {
  let complete: ((value: DataQualificationResponse) => void) | undefined;
  vi.mocked(qualifyData).mockImplementation(() => new Promise((resolve) => { complete = resolve; }));
  const user = userEvent.setup();
  render(<DataQualificationPanel {...props} />);
  await user.click(screen.getByRole("button", { name: "Qualify and save exact scope" }));
  await screen.findByText(/Verifying retained source capture/);
  await user.selectOptions(screen.getByLabelText("Data to qualify"), "snapshot");
  expect(vi.mocked(qualifyData).mock.calls[0]?.[0].aborted).toBe(true);
  await act(async () => { complete?.(receipt); });
  await waitFor(() => expect(screen.getByLabelText("Data to qualify")).toHaveValue("snapshot"));
  expect(screen.queryByRole("article", { name: "Retained qualification" })).not.toBeInTheDocument();
  expect(window.location.search).toBe("");
});

it("uses actual calendar session coverage as primary evidence and leaves cadence gaps in optional diagnostics", async () => {
  vi.mocked(qualifyData).mockResolvedValue({ ...receipt, quality: {
    ...receipt.quality,
    coverage_basis: "retained_regular_session_calendar",
    equity_session_coverage: { coverage_basis: "retained_regular_session_calendar", calendar_id: "exchange-v1", outside_session_observations: 0, sessions: [
      { symbol: "AAPL", session_date: "2026-09-10", expected_minutes: 390, observed_minutes: 390, missing_bar_count: 0, counts: { missing: 0, duplicate: 0, zero_activity: 0 }, exclusions: [] },
      { symbol: "AAPL", session_date: "2026-09-11", expected_minutes: 390, observed_minutes: 390, missing_bar_count: 0, counts: { missing: 0, duplicate: 0, zero_activity: 0 }, exclusions: [] },
    ] },
    continuous_quality_report: { missing_bar_count: 1050 },
  } });
  const user = userEvent.setup();
  render(<DataQualificationPanel {...props} />);
  await user.click(screen.getByRole("button", { name: "Qualify and save exact scope" }));
  expect(await screen.findByText(/Coverage uses the retained regular-session calendar/)).toBeVisible();
  expect(screen.getByText(/2 symbol sessions intersect this UTC window/)).toBeVisible();
  expect(screen.getByText(/Research-sample eligibility and decision-time readiness were not requested/)).toBeVisible();
  expect(screen.queryByText(/1050/)).not.toBeInTheDocument();
  await user.click(screen.getByText("Continuous-cadence diagnostics (includes market closures)"));
  expect(await screen.findByText(/1050/)).toBeVisible();
});


it("retries a failed retained reopen with its original identity without submitting new data", async () => {
  window.history.replaceState(null, "", `/data?qualification_id=${receipt.qualification_id}`);
  vi.mocked(loadQualification).mockRejectedValueOnce(new Error("Another retained verification is running")).mockResolvedValueOnce(receipt);
  const user = userEvent.setup();
  render(<DataQualificationPanel {...props} />);
  await screen.findByRole("alert");
  await user.click(screen.getByRole("button", { name: "Retry reopening retained scope" }));
  await screen.findByRole("article", { name: "Retained qualification" });
  expect(vi.mocked(loadQualification).mock.calls.map((call) => call[1])).toEqual([receipt.qualification_id, receipt.qualification_id]);
  expect(qualifyData).not.toHaveBeenCalled();
});


it("finds exact scopes by symbols/source/window without changing the retained handoff", async () => {
  const other = { ...saved, saved_scope_id: "33333333-3333-4333-8333-333333333333", name: "Other window", symbols: ["MSFT"], source_policy: { ...saved.source_policy, source: "secondary" } };
  const user = userEvent.setup();
  render(<DataQualificationPanel {...props} savedScopes={[saved, other]} />);
  expect(screen.getByLabelText("Saved scope name")).toHaveValue("AAPL · 1Min · 2026-09-10 to 2026-09-10");
  const search = screen.getByLabelText("Search saved scopes");
  await user.type(search, "secondary");
  const chooser = screen.getByLabelText("Reopen saved scope");
  expect(within(chooser).getByRole("option", { name: /MSFT.*secondary.*2026-09-10T13:30:00Z/ })).toBeVisible();
  expect(within(chooser).queryByRole("option", { name: /Exact AAPL slice/ })).not.toBeInTheDocument();
  await user.clear(search);
  await user.selectOptions(chooser, saved.saved_scope_id);
  const link = await screen.findByRole("link", { name: "Use in experiment" });
  await user.type(search, "no matching scope");
  expect(screen.getByText("No loaded saved scopes match this search.")).toBeVisible();
  expect(link).toHaveAttribute("href", `/backtests/new?saved_scope_id=${saved.saved_scope_id}`);
  expect(screen.getByLabelText("Reopen saved scope")).toHaveValue(saved.saved_scope_id);
  expect(qualifyData).not.toHaveBeenCalled();
});


it("updates suggested names after discovery and selection changes while preserving an explicit name", async () => {
  const largeSnapshot = { ...snapshot, symbols: Array.from({ length: 21 }, (_, index) => `SYM${index}`) };
  vi.mocked(loadFrozenSnapshots).mockResolvedValue({ items: [largeSnapshot], total: 1, offset: 0, limit: 20, calendar_status: "available", calendar_id: "exchange-v1" });
  const user = userEvent.setup();
  const view = render(<DataQualificationPanel {...props} dataset={null} start="" end="" />);
  const name = screen.getByLabelText("Saved scope name");
  expect(name).toHaveValue("Research data scope");
  view.rerender(<DataQualificationPanel {...props} />);
  expect(name).toHaveValue("AAPL · 1Min · 2026-09-10 to 2026-09-10");
  view.rerender(<DataQualificationPanel {...props} dataset={{ ...props.dataset, symbol: "MSFT" }} end="2026-09-11T20:00:00Z" />);
  expect(name).toHaveValue("MSFT · 1Min · 2026-09-10 to 2026-09-11");
  await user.selectOptions(screen.getByLabelText("Data to qualify"), "snapshot");
  await user.selectOptions(await screen.findByLabelText("Frozen snapshot"), largeSnapshot.snapshot_id);
  expect(name).toHaveValue("Research data scope");
  await user.click(screen.getByLabelText("SYM0"));
  expect(name).toHaveValue("SYM0 · 1Min · 2026-09-10 to 2026-09-10");
  await user.clear(name);
  await user.type(name, "My exact cohort");
  await user.click(screen.getByLabelText("SYM1"));
  await user.selectOptions(screen.getByLabelText("Data to qualify"), "stored");
  await user.selectOptions(screen.getByLabelText("Data to qualify"), "snapshot");
  await user.selectOptions(screen.getByLabelText("Frozen snapshot"), largeSnapshot.snapshot_id);
  expect(name).toHaveValue("My exact cohort");
});

// Availability is independently exercised by workflow-gate.test.tsx.
vi.mock("../src/features/connection/workflow-gate", () => ({ WorkflowGate: ({ children }: { children: import("react").ReactNode }) => children }));


it("reopens a listed qualification in one validated request without reloading its saved scope", async () => {
  const user = userEvent.setup();
  render(<DataQualificationPanel {...props} savedScopes={[saved]} />);
  await user.selectOptions(screen.getByLabelText("Reopen saved scope"), saved.saved_scope_id);
  expect(await screen.findByRole("link", { name: "Use in experiment" })).toHaveAttribute("href", `/backtests/new?saved_scope_id=${saved.saved_scope_id}`);
  expect(loadQualification).toHaveBeenCalledTimes(1);
  expect(loadQualification).toHaveBeenCalledWith(expect.anything(), saved.qualification_id);
  expect(loadSavedDataScope).not.toHaveBeenCalled();
  expect(props.onSaved).toHaveBeenCalledWith(saved);
});

it("rejects a listed qualification that returns another saved scope identity", async () => {
  vi.mocked(loadQualification).mockResolvedValue({ ...receipt, saved_scope: { ...saved, saved_scope_id: "33333333-3333-4333-8333-333333333333" } });
  const user = userEvent.setup();
  render(<DataQualificationPanel {...props} savedScopes={[saved]} />);
  await user.selectOptions(screen.getByLabelText("Reopen saved scope"), saved.saved_scope_id);
  expect(await screen.findByRole("alert")).toHaveTextContent("does not match the selected saved scope");
  expect(screen.queryByRole("link", { name: "Use in experiment" })).not.toBeInTheDocument();
  expect(screen.queryByRole("article", { name: "Retained qualification" })).not.toBeInTheDocument();
  expect(props.onSaved).not.toHaveBeenCalled();
  expect(loadSavedDataScope).not.toHaveBeenCalled();
});

it("keeps an unknown saved-scope URL bounded across its two required lookups", async () => {
  const timeout = vi.spyOn(window, "setTimeout");
  window.history.replaceState(null, "", `/data?saved_scope_id=${saved.saved_scope_id}`);
  render(<DataQualificationPanel {...props} />);
  await screen.findByRole("link", { name: "Use in experiment" });
  expect(loadSavedDataScope).toHaveBeenCalledWith(expect.anything(), saved.saved_scope_id);
  expect(loadQualification).toHaveBeenCalledWith(expect.anything(), saved.qualification_id);
  expect(timeout).toHaveBeenCalledWith(expect.any(Function), 120_000);
});
