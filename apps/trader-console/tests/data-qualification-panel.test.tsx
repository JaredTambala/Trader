/** Component contracts for exact selection, retained producer evidence, and request recovery.
 * HTTP/storage behavior belongs to API and browser integration checks; no data-fitness claim is made by these fixtures.
 */
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { DataQualificationPanel } from "../src/features/market-data/qualification-panel";
import { loadFrozenSnapshots, loadQualificationStatus, loadQualificationJobs, qualificationRecoveryKey, loadQualification, loadSavedDataScope, qualifyData, type DataQualificationJob, type DataQualificationResponse, type FrozenEquitySnapshot } from "../src/features/market-data/client";

vi.mock("../src/features/market-data/client", () => ({ loadQualificationStatus: vi.fn(), loadQualificationJobs: vi.fn(), qualificationRecoveryKey: vi.fn(), loadFrozenSnapshots: vi.fn(), loadQualification: vi.fn(), loadSavedDataScope: vi.fn(), qualifyData: vi.fn() }));
const saved = {
  saved_scope_id: "11111111-1111-4111-8111-111111111111", qualification_id: "22222222-2222-4222-8222-222222222222", scope_id: "local", revision: 1 as const, fingerprint: "a".repeat(64),
  name: "Exact AAPL slice", asset_class: "stock" as const, symbols: ["AAPL"], universe: null, timeframe: "1Min", interval: "1Min",
  start: "2026-09-10T13:30:00Z", end: "2026-09-10T20:00:00Z",
  source_policy: { accept_extended_hours: false, provider: "alpaca", source: "alpaca", allow_fallback: false, equity_snapshot_id: "bounded-child", equity_source: { feed: "sip", adjustment: "raw", timestamp_convention: "interval_start" }, calendar_id: "exchange-v1", corporate_actions_status: "unqualified" as const },
  research_role: "backtest_authoring", manifest_artifact_id: "actual-manifest", quality_artifact_id: "actual-quality", evidence_status: "active" as const, evidence_reason: null,
  created_by: "human:jared", idempotency_key: "key", created_at: "2026-09-10T20:01:00Z", updated_at: "2026-09-10T20:01:00Z",
};
const receipt: DataQualificationResponse = {
  qualification_id: saved.qualification_id, scope_id: "local", owner: "human:jared", status: "qualified", idempotent_replay: false,
  saved_scope: saved, handoff: saved, manifest: { observations: 390 }, quality: { total_bars: 390, symbols_detail: [{ symbol: "AAPL", bar_count: 390, expected_bar_count: 390, missing_bar_count: 0, missing_gap_count: 0, zero_activity_bars: 0, action: "usable" }] },
  equity_quality: null, policy: null, warnings: ["Corporate action context not qualified."], limitations: ["Data evidence does not approve a strategy."], created_at: saved.created_at,
};
const completed = (result: DataQualificationResponse = receipt): DataQualificationJob => ({ qualification_id: result.qualification_id, scope_id: result.scope_id, owner: result.owner, status: "completed", phase: "completed", attempt: 1, created_at: result.created_at, result, idempotent_replay: result.idempotent_replay });
const snapshot: FrozenEquitySnapshot = { snapshot_id: "frozen-capture", row_count: 800, timeframe: "1Min", start: saved.start, end: saved.end, symbols: ["AAPL", "MSFT"], source: { provider: "alpaca", feed: "sip", adjustment: "raw" } };
const props = { dataset: { asset_class: "stock" as const, symbol: "AAPL", timeframe: "1Min", source: "alpaca", bar_count: 500000, first_ts: saved.start, last_ts: saved.end }, provider: "alpaca", start: saved.start, end: saved.end, savedScopes: [], onSaved: vi.fn() };

beforeEach(() => {
  vi.clearAllMocks();
  localStorage.clear();
  vi.mocked(qualificationRecoveryKey).mockResolvedValue("test-qualification-recovery");
  vi.mocked(loadQualificationJobs).mockResolvedValue({ items: [], total: 0, limit: 20, offset: 0 });
  vi.mocked(loadQualificationStatus).mockReset().mockResolvedValue(completed());
  window.history.replaceState(null, "", "/data");
  vi.mocked(loadFrozenSnapshots).mockResolvedValue({ items: [snapshot], total: 1, offset: 0, limit: 20, calendar_status: "available", calendar_id: "exchange-v1" });
  vi.mocked(qualifyData).mockReset().mockResolvedValue(completed());
  vi.mocked(loadQualification).mockReset().mockResolvedValue(receipt);
  vi.mocked(loadSavedDataScope).mockReset().mockResolvedValue(saved);
});

it("qualifies the full stored selection without artifact entry and hands off the server saved scope", async () => {
  const user = userEvent.setup();
  render(<DataQualificationPanel {...props} />);
  expect(screen.queryByLabelText("Manifest artifact reference")).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Qualify and save exact scope" }));
  await screen.findByRole("article", { name: "Retained qualification" });
  expect(qualifyData).toHaveBeenCalledWith(expect.anything(), expect.objectContaining({ symbols: ["AAPL"], start: new Date(saved.start).toISOString(), end: new Date(saved.end).toISOString(), equity_policy: null, equity_snapshot_id: snapshot.snapshot_id }));
  expect(screen.getByRole("link", { name: "Use in experiment" })).toHaveAttribute("href", `/backtests/new?saved_scope_id=${saved.saved_scope_id}`);
  expect(screen.getByText("Corporate action context not qualified.")).toBeVisible();
  expect(screen.getByRole("table")).toHaveTextContent("Observed bars");
  expect(window.location.search).toBe(`?qualification_id=${receipt.qualification_id}`);
});

it("recovers an ambiguous submission with the identical payload and idempotency key", async () => {
  vi.mocked(qualifyData).mockRejectedValueOnce(new Error("Connection lost")).mockResolvedValueOnce(completed({ ...receipt, idempotent_replay: true }));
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
  await screen.findByLabelText("MSFT");
  await user.click(screen.getByLabelText("Add explicit equity session and decision-window eligibility checks"));
  expect(screen.getByLabelText("Decision time (America/New_York)")).toHaveValue("11:30");
  await user.click(screen.getByRole("button", { name: "Qualify and save exact scope" }));
  await waitFor(() => expect(qualifyData).toHaveBeenCalled());
  expect(vi.mocked(qualifyData).mock.calls[0]?.[1]).toMatchObject({ equity_snapshot_id: snapshot.snapshot_id, symbols: ["AAPL"], provider: "alpaca", source: "alpaca", equity_policy: { decision_clock: "11:30", history_minutes: 60, maximum_age_seconds: 60, normal_sessions_only: true, require_positive_volume: true } });
});

it("keeps real exclusion reasons visible and disables blocked handoff", async () => {
  vi.mocked(qualifyData).mockResolvedValue(completed({ ...receipt, status: "blocked", saved_scope: { ...saved, evidence_status: "unavailable", evidence_reason: "Session exclusions remain." }, equity_quality: { assessment: { sessions: [{ symbol: "AAPL", session_date: "2026-09-10", research_sample_eligible: false, research_exclusions: ["missing", "zero_volume"], counts: { missing: 4, duplicate: 2, zero_volume: 3 }, decision: { exclusions: ["missing", "stale"] } }] } } }));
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
  expect(loadQualificationStatus).toHaveBeenCalledWith(expect.anything(), receipt.qualification_id);
  expect(qualifyData).not.toHaveBeenCalled();
});

it("reopens a saved-scope selection through its retained qualification and shows stale evidence", async () => {
  vi.mocked(loadQualificationStatus).mockResolvedValue(completed({ ...receipt, status: "stale", saved_scope: { ...saved, evidence_status: "stale", evidence_reason: "Content changed." } }));
  const user = userEvent.setup();
  render(<DataQualificationPanel {...props} savedScopes={[saved]} />);
  await user.selectOptions(screen.getByLabelText("Reopen saved scope"), saved.saved_scope_id);
  expect(await screen.findByText("Content changed.")).toBeVisible();
  expect(loadQualificationStatus).toHaveBeenCalledWith(expect.anything(), receipt.qualification_id);
  expect(screen.queryByRole("link", { name: "Use in experiment" })).not.toBeInTheDocument();
});

it("ignores a late result from an abandoned cohort while preserving the new selection", async () => {
  let complete: ((value: DataQualificationJob) => void) | undefined;
  vi.mocked(qualifyData).mockImplementation(() => new Promise((resolve) => { complete = resolve; }));
  const user = userEvent.setup();
  render(<DataQualificationPanel {...props} />);
  await user.click(screen.getByRole("button", { name: "Qualify and save exact scope" }));
  await screen.findByText(/Following the retained qualification command/);
  await user.click(screen.getByLabelText("MSFT"));
  expect(vi.mocked(qualifyData).mock.calls[0]?.[0].aborted).toBe(true);
  await act(async () => { complete?.(completed()); });
  await waitFor(() => expect(screen.getByLabelText("MSFT")).toBeChecked());
  expect(screen.queryByRole("article", { name: "Retained qualification" })).not.toBeInTheDocument();
  expect(window.location.search).toBe("");
});

it("uses actual calendar session coverage as primary evidence and leaves cadence gaps in optional diagnostics", async () => {
  vi.mocked(qualifyData).mockResolvedValue(completed({ ...receipt, quality: {
    ...receipt.quality,
    coverage_basis: "retained_regular_session_calendar",
    equity_session_coverage: { coverage_basis: "retained_regular_session_calendar", calendar_id: "exchange-v1", outside_session_observations: 0, sessions: [
      { symbol: "AAPL", session_date: "2026-09-10", expected_minutes: 390, observed_minutes: 390, missing_bar_count: 0, counts: { missing: 0, duplicate: 0, zero_activity: 0 }, exclusions: [] },
      { symbol: "AAPL", session_date: "2026-09-11", expected_minutes: 390, observed_minutes: 390, missing_bar_count: 0, counts: { missing: 0, duplicate: 0, zero_activity: 0 }, exclusions: [] },
    ] },
    continuous_quality_report: { missing_bar_count: 1050 },
  } }));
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
  vi.mocked(loadQualificationStatus).mockRejectedValueOnce(new Error("Another retained verification is running")).mockResolvedValueOnce(completed());
  const user = userEvent.setup();
  render(<DataQualificationPanel {...props} />);
  await screen.findByRole("alert");
  await user.click(screen.getByRole("button", { name: "Resume qualification status" }));
  await screen.findByRole("article", { name: "Retained qualification" });
  expect(vi.mocked(loadQualificationStatus).mock.calls.map((call) => call[1])).toEqual([receipt.qualification_id, receipt.qualification_id]);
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


it("preserves an explicit scope name while symbols change", async () => {
  const user = userEvent.setup();
  render(<DataQualificationPanel {...props} />);
  await screen.findByLabelText("MSFT");
  const name = screen.getByLabelText("Saved scope name");
  await user.clear(name); await user.type(name, "My exact cohort");
  await user.click(screen.getByLabelText("MSFT"));
  expect(name).toHaveValue("My exact cohort");
});

// Availability is independently exercised by workflow-gate.test.tsx.
vi.mock("../src/features/connection/workflow-gate", () => ({ WorkflowGate: ({ children }: { children: import("react").ReactNode }) => children }));


it("reopens a listed qualification in one validated request without reloading its saved scope", async () => {
  const user = userEvent.setup();
  render(<DataQualificationPanel {...props} savedScopes={[saved]} />);
  await user.selectOptions(screen.getByLabelText("Reopen saved scope"), saved.saved_scope_id);
  expect(await screen.findByRole("link", { name: "Use in experiment" })).toHaveAttribute("href", `/backtests/new?saved_scope_id=${saved.saved_scope_id}`);
  expect(loadQualificationStatus).toHaveBeenCalledTimes(1);
  expect(loadQualificationStatus).toHaveBeenCalledWith(expect.anything(), saved.qualification_id);
  expect(loadSavedDataScope).not.toHaveBeenCalled();
  expect(props.onSaved).toHaveBeenCalledWith(saved);
});

it("rejects a listed qualification that returns another saved scope identity", async () => {
  vi.mocked(loadQualificationStatus).mockResolvedValue(completed({ ...receipt, saved_scope: { ...saved, saved_scope_id: "33333333-3333-4333-8333-333333333333" } }));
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
  expect(loadQualificationStatus).toHaveBeenCalledWith(expect.anything(), saved.qualification_id);
  expect(timeout).toHaveBeenCalledWith(expect.any(Function), 120_000);
});

const researchCapture: FrozenEquitySnapshot = { ...snapshot, snapshot_id: "spy-qqq-retained", symbols: ["SPY", "QQQ"], start: "2023-01-03T00:00:00Z", end: "2025-01-01T00:00:00Z", row_count: 818417 };
const researchProps = { ...props, dataset: { ...props.dataset, symbol: "SPY", first_ts: researchCapture.start, last_ts: researchCapture.end }, start: "2024-01-01T00:00:00Z", end: "2025-01-01T00:00:00Z" };

it("resolves the unique SPY+QQQ capture for the full2024 window without technical modes or a visible page limit", async () => {
  vi.mocked(loadFrozenSnapshots).mockResolvedValue({ items: [researchCapture], total: 1, offset: 0, limit: 20, calendar_status: "available", calendar_id: "exchange-v1" });
  const user = userEvent.setup(); render(<DataQualificationPanel {...researchProps} />);
  await user.click(await screen.findByLabelText("QQQ"));
  expect(screen.queryByLabelText("Data to qualify")).not.toBeInTheDocument();
  expect(screen.getByText(/Unique compatible source selected automatically/)).toBeVisible();
  expect(screen.getByLabelText("Include retained extended-hours observations")).not.toBeChecked();
  await user.click(screen.getByLabelText("Include retained extended-hours observations"));
  await user.click(screen.getByRole("button", { name: "Qualify and save exact scope" }));
  await waitFor(() => expect(qualifyData).toHaveBeenCalledWith(expect.anything(), expect.objectContaining({ symbols: ["SPY", "QQQ"], start: "2024-01-01T00:00:00.000Z", end: "2025-01-01T00:00:00.000Z", equity_snapshot_id: researchCapture.snapshot_id, accept_extended_hours: true, equity_policy: null })));
});

it("discloses unavailable2025 dates before submitting and never shortens them", async () => {
  vi.mocked(loadFrozenSnapshots).mockResolvedValue({ items: [researchCapture], total: 1, offset: 0, limit: 20, calendar_status: "available", calendar_id: "exchange-v1" });
  render(<DataQualificationPanel {...researchProps} start="2025-01-01T00:00:00Z" end="2026-01-01T00:00:00Z" />);
  expect(await screen.findByText(/Requested dates are unavailable in a single retained source/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Qualify and save exact scope" })).toBeDisabled();
  expect(qualifyData).not.toHaveBeenCalled();
});

it("requires an explicit source when distinct compatible captures exist", async () => {
  vi.mocked(loadFrozenSnapshots).mockResolvedValue({ items: [snapshot, { ...snapshot, snapshot_id: "second-capture" }], total: 2, offset: 0, limit: 20, calendar_status: "available", calendar_id: "exchange-v1" });
  const user = userEvent.setup(); render(<DataQualificationPanel {...props} />);
  expect(await screen.findByText(/Multiple compatible retained captures exist/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Qualify and save exact scope" })).toBeDisabled();
  await user.selectOptions(screen.getByLabelText("Retained source and available dates"), "capture:second-capture");
  await user.click(screen.getByRole("button", { name: "Qualify and save exact scope" }));
  await waitFor(() => expect(qualifyData).toHaveBeenCalledWith(expect.anything(), expect.objectContaining({ equity_snapshot_id: "second-capture" })));
});

it("discloses the optional study bound before a research-sized submission", async () => {
  vi.mocked(loadFrozenSnapshots).mockResolvedValue({ items: [researchCapture], total: 1, offset: 0, limit: 20, calendar_status: "available", calendar_id: "exchange-v1" });
  const user = userEvent.setup(); render(<DataQualificationPanel {...researchProps} />);
  await user.click(await screen.findByLabelText("QQQ"));
  await user.click(screen.getByLabelText("Add explicit equity session and decision-window eligibility checks"));
  expect(screen.getByText(/The weekday estimate exceeds 32 symbol sessions/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Qualify and save exact scope" })).toBeEnabled();
  await user.click(screen.getByLabelText("Add explicit equity session and decision-window eligibility checks"));
  expect(screen.getByRole("button", { name: "Qualify and save exact scope" })).toBeEnabled();
});

it("retains the existing single-symbol crypto selection without a frozen source", async () => {
  const cryptoDataset = { ...props.dataset, asset_class: "crypto" as const, symbol: "BTC/USD" };
  const user = userEvent.setup(); render(<DataQualificationPanel {...props} dataset={cryptoDataset} />);
  await user.click(screen.getByRole("button", { name: "Qualify and save exact scope" }));
  await waitFor(() => expect(qualifyData).toHaveBeenCalledWith(expect.anything(), expect.objectContaining({ asset_class: "crypto", symbols: ["BTC/USD"], equity_snapshot_id: null })));
});

it("publishes the durable identity immediately and resumes cheap polling after refresh", async () => {
  const queued: DataQualificationJob = { ...completed(), result: null, status: "running", phase: "verifying_source", heartbeat_at: saved.created_at };
  vi.mocked(qualifyData).mockResolvedValue(queued);
  vi.mocked(loadQualificationStatus).mockResolvedValue(queued);
  const user = userEvent.setup(); const view = render(<DataQualificationPanel {...props} />);
  await user.click(screen.getByRole("button", { name: "Qualify and save exact scope" }));
  await screen.findByRole("article", { name: "Qualification command" });
  expect(window.location.search).toBe(`?qualification_id=${queued.qualification_id}`);
  expect(screen.getByText(/Item progress is unavailable/)).toBeVisible();
  expect(loadQualification).not.toHaveBeenCalled(); view.unmount();
  vi.mocked(loadQualificationStatus).mockResolvedValue(completed());
  render(<DataQualificationPanel {...props} />);
  await screen.findByRole("link", { name: "Use in experiment" });
  expect(loadQualificationStatus).toHaveBeenCalledWith(expect.anything(), queued.qualification_id);
  expect(qualifyData).toHaveBeenCalledTimes(1); expect(loadQualification).not.toHaveBeenCalled();
  await user.click(screen.getByRole("button", { name: "Revalidate retained source now" }));
  await waitFor(() => expect(loadQualification).toHaveBeenCalledWith(expect.anything(), queued.qualification_id));
});

it("recovers an interrupted response after reload with the same complete request including acknowledgement", async () => {
  vi.mocked(qualifyData).mockRejectedValueOnce(new Error("Connection lost"));
  const user = userEvent.setup(); const view = render(<DataQualificationPanel {...props} />);
  await user.click(await screen.findByLabelText("Include retained extended-hours observations"));
  await user.click(screen.getByRole("button", { name: "Qualify and save exact scope" })); await screen.findByRole("alert");
  const original = vi.mocked(qualifyData).mock.calls[0]![1]; view.unmount();
  render(<DataQualificationPanel {...props} />);
  await user.click(await screen.findByRole("button", { name: "Recover interrupted submission" }));
  await screen.findByRole("article", { name: "Retained qualification" });
  expect(vi.mocked(qualifyData).mock.calls[1]![1]).toEqual(original);
});

it("keeps failed worker outcome distinct from a blocked data receipt", async () => {
  vi.mocked(qualifyData).mockResolvedValue({ ...completed(), result: null, status: "failed", phase: "failed", error: { code: "source_changed", message: "Retained source changed", retryable: false } });
  const user = userEvent.setup(); render(<DataQualificationPanel {...props} />);
  await user.click(screen.getByRole("button", { name: "Qualify and save exact scope" }));
  expect(await screen.findByRole("heading", { name: "Qualification failed" })).toBeVisible();
  expect(screen.getByRole("alert")).toHaveTextContent("Retained source changed");
  expect(screen.queryByRole("link", { name: "Use in experiment" })).not.toBeInTheDocument();
});

it("restores the exact completed equity selection on a receipt URL while the chart browses crypto", async () => {
  const result: DataQualificationResponse = { ...receipt, saved_scope: { ...saved, name: "SPY and QQQ full 2024", symbols: ["QQQ", "SPY"], start: researchProps.start, end: researchProps.end, source_policy: { ...saved.source_policy, equity_snapshot_id: researchCapture.snapshot_id, accept_extended_hours: true } }, policy: { decision_clock: "10:30", history_minutes: 45, maximum_age_seconds: 120, normal_sessions_only: false, require_positive_volume: false } };
  vi.mocked(loadQualificationStatus).mockResolvedValue(completed(result));
  vi.mocked(loadFrozenSnapshots).mockResolvedValue({ items: [researchCapture], total: 1, offset: 0, limit: 20, calendar_status: "available", calendar_id: "exchange-v1" });
  window.history.replaceState(null, "", `/data?qualification_id=${result.qualification_id}`);
  const cryptoDataset = { ...props.dataset, asset_class: "crypto" as const, symbol: "AAVE/USD" };
  render(<DataQualificationPanel {...props} dataset={cryptoDataset} />);
  await screen.findByRole("link", { name: "Use in experiment" });
  expect(screen.getByLabelText("Asset class")).toHaveValue("stock");
  expect(screen.getByLabelText("QQQ")).toBeChecked();
  expect(screen.getByLabelText("SPY")).toBeChecked();
  expect(screen.getByLabelText("Qualification timeframe")).toHaveValue("1Min");
  expect(screen.getByLabelText("Qualification from UTC")).toHaveValue("2024-01-01T00:00");
  expect(screen.getByLabelText("Qualification to UTC")).toHaveValue("2025-01-01T00:00");
  expect(screen.getByLabelText("Saved scope name")).toHaveValue(result.saved_scope.name);
  expect(screen.getByLabelText("Retained source and available dates")).toHaveValue(`capture:${researchCapture.snapshot_id}`);
  expect(screen.getByLabelText("Include retained extended-hours observations")).toBeChecked();
  expect(screen.getByLabelText("Add explicit equity session and decision-window eligibility checks")).toBeChecked();
  expect(screen.getByLabelText("Decision time (America/New_York)")).toHaveValue("10:30");
  expect(screen.getByLabelText("Trailing history (minutes)")).toHaveValue(45);
  expect(screen.getByLabelText("Maximum observation age (seconds)")).toHaveValue(120);
  expect(screen.getByLabelText("Require normal sessions")).not.toBeChecked();
  expect(screen.getByLabelText("Require positive volume")).not.toBeChecked();
  const to = screen.getByLabelText("Qualification to UTC");
  // Native date input changes are exercised in the coordinator's actual browser as well.
  fireEvent.change(to, { target: { value: "2026-01-01T00:00" } });
  expect(await screen.findByText(/Requested dates are unavailable in a single retained source/)).toBeVisible();
  expect(screen.queryByRole("link", { name: "Use in experiment" })).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Qualify and save exact scope" })).toBeDisabled();
  expect(loadQualification).not.toHaveBeenCalled();
  expect(qualifyData).not.toHaveBeenCalled();
});

it("does not substitute a different provider for a multi-symbol inventory selection", async () => {
  vi.mocked(loadFrozenSnapshots).mockResolvedValue({ items: [{ ...snapshot, source: { provider: "other" } }], total: 1, offset: 0, limit: 20, calendar_status: "available", calendar_id: "exchange-v1" });
  render(<DataQualificationPanel {...props} initialSymbols={["AAPL", "MSFT"]} />);
  expect(await screen.findByText(/No single retained source supports/)).toBeVisible();
  expect(screen.getByText(/Inventory source: alpaca/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Qualify and save exact scope" })).toBeDisabled();
  expect(qualifyData).not.toHaveBeenCalled();
});
