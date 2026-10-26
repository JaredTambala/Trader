/** Candidate component contract over mocked producers: maintained admission reopens
 * exact admitted discovery and preserves explicit hypothesis requirements. No protocol authority is exercised.
 */
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { CandidateWorkspace } from "../src/features/candidates/candidate-workspace";
import { compareCandidate, loadImplementations } from "../src/features/candidates/client";
import { getBrief } from "../src/features/hypotheses/client";
import { loadSavedDataScopes } from "../src/features/market-data/client";
import { admitImplementation, loadMaintainedImplementations } from "../src/features/implementations/client";
import { admittedProfile, maintainedProfiles } from "./support/maintained-implementations";
vi.mock("../src/features/candidates/client", async (original) => ({ ...await original<object>(), loadImplementations: vi.fn(), compareCandidate: vi.fn() }));
vi.mock("../src/features/hypotheses/client", () => ({ getBrief: vi.fn() }));
vi.mock("../src/features/market-data/client", () => ({ loadSavedDataScopes: vi.fn() }));
vi.mock("../src/features/implementations/client", async (original) => ({ ...await original<object>(), loadMaintainedImplementations: vi.fn(), admitImplementation: vi.fn() }));
afterEach(() => window.history.replaceState(null, "", "/"));
it("carries exact maintained admissions into candidate comparison without inventing requirements", async () => {
  window.history.replaceState(null, "", "/research/candidates/new?brief_id=brief-1&revision=1");
  vi.mocked(getBrief).mockResolvedValue({ hypothesis_brief: { status: "accepted", question: "Does this signal recur?", data_requirements: [{ symbols: ["SPY"] }] }, downstream_handoff: { brief_id: "brief-1" } } as never);
  vi.mocked(loadSavedDataScopes).mockResolvedValue({ items: [{ saved_scope_id: "scope-1", name: "Exact SPY", symbols: ["SPY"], timeframe: "1Min", evidence_status: "active", source_policy: { provider: "alpaca" } }], page: { has_more: false } } as never);
  vi.mocked(loadMaintainedImplementations).mockResolvedValue({ items: maintainedProfiles } as never);
  const options = maintainedProfiles.map((profile) => ({ ...profile, status: "admitted", parameter_schema: { properties: profile.implementation_kind === "strategy" ? { period: { type: "integer", default: 20 } } : { limit: { type: "integer", default: 10 } } }, capabilities: ["backtest_only"], portfolio_mode: "per_symbol_independent", selection: { implementation_version_id: profile.implementation_version_id, implementation_validation_id: `${profile.profile_id}-validation`, source_hash: profile.source_hash, implementation_payload_sha256: "d".repeat(64), validation_payload_sha256: "e".repeat(64), parameters: {} } }));
  const admittedKinds = new Set<string>();
  vi.mocked(loadImplementations).mockImplementation(async (_signal, kind) => ({ items: admittedKinds.has(kind) ? options.filter((item) => item.implementation_kind === kind) : [], page: { has_more: false } }) as never);
  vi.mocked(admitImplementation).mockImplementation(async (_signal, kind) => { admittedKinds.add(kind); return { status: "admitted", profile: admittedProfile(maintainedProfiles.find((profile) => profile.implementation_kind === kind)) } as never; });
  vi.mocked(compareCandidate).mockRejectedValue(new Error("Comparison captured for assertion"));
  render(<CandidateWorkspace />);
  await screen.findByRole("heading", { name: "Accepted intent" });
  await screen.findByRole("option", { name: "Maintained Bollinger · standard-1" });
  fireEvent.change(screen.getByRole("combobox", { name: "Maintained strategy" }), { target: { value: "bollinger_band" } });
  fireEvent.click(await screen.findByRole("button", { name: "Validate and admit strategy" }));
  await waitFor(() => expect(screen.getByRole("combobox", { name: "Strategy" })).toHaveValue("bollinger_band-v1"));
  fireEvent.change(screen.getByLabelText("Strategy required portfolio mode"), { target: { value: "per_symbol_independent" } });
  fireEvent.change(screen.getByLabelText(/^Strategy required capabilities/), { target: { value: "backtest_only" } });
  fireEvent.change(screen.getByRole("combobox", { name: "Maintained risk manager" }), { target: { value: "max_orders_per_run" } });
  fireEvent.click(screen.getByRole("button", { name: "Validate and admit risk manager" }));
  await waitFor(() => expect(screen.getByRole("combobox", { name: "Risk manager 1" })).toHaveValue("max_orders_per_run-v1"));
  expect(screen.getByLabelText(/^Strategy required capabilities/)).toHaveValue("backtest_only");
  fireEvent.change(screen.getByLabelText("Risk manager 1 required portfolio mode"), { target: { value: "per_symbol_independent" } });
  fireEvent.change(screen.getByLabelText(/^Risk manager 1 required capabilities/), { target: { value: "backtest_only" } });
  fireEvent.change(screen.getByRole("combobox", { name: "Saved Data scope" }), { target: { value: "scope-1" } });
  fireEvent.click(screen.getByRole("button", { name: "Compare exact selections" }));
  await waitFor(() => expect(compareCandidate).toHaveBeenCalledWith(expect.anything(), expect.objectContaining({ strategy: expect.objectContaining({ ...options[0]!.selection, parameters: { period: 20 } }), risk_managers: [expect.objectContaining({ ...options[1]!.selection, parameters: { limit: 10 } })], requirements: { portfolio_mode: "per_symbol_independent", required_capabilities: ["backtest_only"] } })));
});

it("blocks unsupported hypothesis scope before requesting implementation choices", async () => {
  window.history.replaceState(null, "", "/research/candidates/new?brief_id=brief-1&revision=1");
  vi.mocked(getBrief).mockResolvedValue({ hypothesis_brief: { status: "accepted", data_requirements: [{ symbols: ["SPY", "QQQ"] }] } } as never);
  vi.mocked(loadImplementations).mockClear();
  render(<CandidateWorkspace />);
  await screen.findByText(/This protocol workflow requires one data requirement with one symbol/);
  expect(loadImplementations).not.toHaveBeenCalled();
  expect(screen.queryByRole("button", { name: "Compare exact selections" })).not.toBeInTheDocument();
});

// Availability is independently exercised by workflow-gate.test.tsx.
vi.mock("../src/features/connection/workflow-gate", () => ({ WorkflowGate: ({ children }: { children: import("react").ReactNode }) => children }));
