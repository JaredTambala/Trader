/** Source-free registered selection and scalar editing with HTTP doubles.
 * Real registration, canonical admission, isolation and execution belong to the guarded API test.
 */
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { RegisteredStrategyPicker } from "../src/features/backtest-authoring/registered-strategy-picker";
import { loadRegisteredStrategies, registeredDraftAvailable, registeredStrategyPatch, type RegisteredStrategyOption } from "../src/features/backtest-authoring/registered-strategies-client";
import { admittedProfile } from "./support/maintained-implementations";

vi.mock("../src/features/backtest-authoring/registered-strategies-client", async (original) => ({ ...await original<object>(), loadRegisteredStrategies: vi.fn() }));
const base = admittedProfile().lineage!;
const lineage: NonNullable<RegisteredStrategyOption["lineage"]> = { ...base, decision: "exact_reuse", implementation_kind: "strategy", profile_id: "registered:implementation-custom", implementation_version_id: "implementation-custom", implementation_name: "Repository idea", implementation_version: "2", validation_report: { ...base.validation_report, implementation_kind: "strategy", status: "passed", implementation_version_id: "implementation-custom" } };
const option: RegisteredStrategyOption = {
  implementation_version_id: "implementation-custom", name: "Repository idea", implementation_kind: "strategy",
  status: "admitted", selection: null, lineage, execution_profile: "linux_bwrap",
  parameter_schema: { type: "object", properties: { qty: { type: "number", default: 4, minimum: 0.01, maximum: 1000 } }, required: ["qty"] },
  capabilities: [], blockers: [], resource_bounds: { request_timeout_seconds: 30, wall_time_seconds: 300, memory_bytes: 2147483648 },
};
const response = { items: [option], page: { limit: 20, offset: 0, total: 1, has_more: false } };

beforeEach(() => { vi.mocked(loadRegisteredStrategies).mockResolvedValue(response); });

it("selects only the exact server lineage and canonical defaults without browser source authority", async () => {
  const onChange = vi.fn();
  render(<RegisteredStrategyPicker profileId="bollinger_band" parameters={{}} onChange={onChange} />);
  fireEvent.change(await screen.findByRole("combobox", { name: "Registered strategy version" }), { target: { value: option.implementation_version_id } });
  expect(onChange).toHaveBeenCalledWith({ strategy_profile_id: lineage.profile_id, strategy_catalogue_version: "registered-python-1", strategy_parameters: { qty: 4 }, strategy_implementation_lineage: lineage });
  expect(JSON.stringify(onChange.mock.calls)).not.toContain("source_code");
});

it("edits a registered scalar while preserving the selected exact version and admission", async () => {
  const onChange = vi.fn();
  render(<RegisteredStrategyPicker profileId={lineage.profile_id} parameters={{ qty: 4 }} onChange={onChange} />);
  const quantity = await screen.findByRole("spinbutton", { name: "Registered parameter qty" });
  fireEvent.change(quantity, { target: { value: "2" } });
  expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ strategy_parameters: { qty: 2 }, strategy_implementation_lineage: lineage }));
  expect(screen.getByText(/Lookback and per-symbol or whole-universe scope/)).toBeVisible();
  expect(screen.getByText(/request deadline 30 seconds/)).toBeVisible();
});

it("rejects trusted local or blocked options instead of relabelling them as isolated", async () => {
  const trusted = { ...option, execution_profile: "trusted_local", lineage: null };
  vi.mocked(loadRegisteredStrategies).mockResolvedValue({ ...response, items: [trusted] });
  render(<RegisteredStrategyPicker profileId="bollinger_band" parameters={{}} onChange={vi.fn()} />);
  const choice = await screen.findByRole("option", { name: /unavailable for isolated execution/ });
  expect(choice).toBeDisabled();
  expect(() => registeredStrategyPatch(trusted)).toThrow("admitted isolated Python");
});

it("shows registration absence and retries an unavailable discovery without inventing validation", async () => {
  vi.mocked(loadRegisteredStrategies).mockRejectedValueOnce(new Error("Sign in and retry.")).mockResolvedValue({ ...response, items: [] });
  render(<RegisteredStrategyPicker profileId="bollinger_band" parameters={{}} onChange={vi.fn()} />);
  await screen.findByRole("alert");
  fireEvent.click(screen.getByRole("button", { name: "Retry registered strategies" }));
  expect(await screen.findByText(/No registered Python strategy versions are available/)).toBeVisible();
  await waitFor(() => expect(loadRegisteredStrategies).toHaveBeenCalledTimes(2));
});

it("keeps saved registered selections structurally bound to the original exact implementation", () => {
  expect(registeredDraftAvailable(lineage.profile_id, lineage)).toBe(true);
  expect(registeredDraftAvailable("registered:different", lineage)).toBe(false);
  expect(registeredDraftAvailable(lineage.profile_id, null)).toBe(false);
});
