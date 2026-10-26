/** Component contracts over mocked HTTP: exact selection, genuine-result presentation,
 * retry identity, drift and late-response isolation. Does not prove canonical admission.
 */
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { MaintainedImplementationPanel } from "../src/features/implementations/maintained-implementation-panel";
import { admitImplementation, ImplementationRequestError, loadMaintainedImplementations } from "../src/features/implementations/client";
import { admittedProfile, maintainedProfiles } from "./support/maintained-implementations";
vi.mock("../src/features/implementations/client", async (importOriginal) => ({ ...await importOriginal<object>(), loadMaintainedImplementations: vi.fn(), admitImplementation: vi.fn() }));
beforeEach(() => { vi.mocked(loadMaintainedImplementations).mockResolvedValue({ items: maintainedProfiles } as never); });
it("retains only the exact lineage returned by explicit successful admission", async () => {
  const lineage = vi.fn(); const profile = admittedProfile();
  vi.mocked(admitImplementation).mockResolvedValue({ status: "admitted", profile } as never);
  render(<MaintainedImplementationPanel kind="strategy" profileId="bollinger_band" onLineage={lineage} />);
  fireEvent.click(await screen.findByRole("button", { name: "Validate and admit strategy" }));
  expect(await screen.findByText("Strategy admitted")).toBeVisible();
  expect(screen.getByText("Bounded fixture: passed")).toBeVisible();
  expect(lineage).toHaveBeenLastCalledWith(profile.lineage);
  expect(admitImplementation).toHaveBeenCalledWith(expect.anything(), "strategy", "bollinger_band", expect.objectContaining({ expected_source_hash: maintainedProfiles[0]!.source_hash, expected_implementation_version_id: maintainedProfiles[0]!.implementation_version_id }));
});
it("retries an interrupted command with the same request identity", async () => {
  vi.mocked(admitImplementation).mockRejectedValueOnce(new Error("Network interrupted")).mockResolvedValue({ status: "admitted", profile: admittedProfile() } as never);
  render(<MaintainedImplementationPanel kind="strategy" profileId="bollinger_band" />);
  fireEvent.click(await screen.findByRole("button", { name: "Validate and admit strategy" }));
  fireEvent.click(await screen.findByRole("button", { name: "Retry strategy validation" }));
  await screen.findByText("Strategy admitted");
  expect(vi.mocked(admitImplementation).mock.calls[0]![3]).toEqual(vi.mocked(admitImplementation).mock.calls[1]![3]);
});
it("clears retained lineage after drift and requires refreshed choices", async () => {
  const lineage = vi.fn();
  vi.mocked(admitImplementation).mockRejectedValue(new ImplementationRequestError("Installed source changed", 409));
  render(<MaintainedImplementationPanel kind="strategy" profileId="bollinger_band" onLineage={lineage} />);
  fireEvent.click(await screen.findByRole("button", { name: "Validate and admit strategy" }));
  expect(await screen.findByText("Installed source changed")).toBeVisible();
  expect(lineage).toHaveBeenLastCalledWith(null);
  expect(screen.queryByText("Strategy admitted")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Reload strategy choices" }));
  await waitFor(() => expect(loadMaintainedImplementations).toHaveBeenCalledTimes(2));
});
it("does not admit a late response after changing the selected source", async () => {
  let resolve!: (value: never) => void;
  vi.mocked(admitImplementation).mockImplementation(() => new Promise((done) => { resolve = done; }));
  const lineage = vi.fn();
  const view = render(<MaintainedImplementationPanel kind="strategy" profileId="bollinger_band" onLineage={lineage} />);
  fireEvent.click(await screen.findByRole("button", { name: "Validate and admit strategy" }));
  view.unmount(); resolve({ status: "admitted", profile: admittedProfile() } as never);
  await Promise.resolve();
  expect(lineage).toHaveBeenLastCalledWith(null);
});
it("renders real blocked findings without retaining executable lineage", async () => {
  const lineage = vi.fn();
  vi.mocked(admitImplementation).mockResolvedValue({ status: "blocked", profile: { ...maintainedProfiles[0]!, status: "blocked", blockers: ["Smoke fixture failed"], validation_report: { status: "blocked", fixture: { status: "failed" }, warnings: ["Bounded check only"] } } } as never);
  render(<MaintainedImplementationPanel kind="strategy" profileId="bollinger_band" onLineage={lineage} />);
  fireEvent.click(await screen.findByRole("button", { name: "Validate and admit strategy" }));
  expect(await screen.findByText("Strategy admission blocked")).toBeVisible();
  expect(screen.getByText("Smoke fixture failed")).toBeVisible();
  expect(screen.getByText("Bounded check only")).toBeVisible();
  expect(lineage).toHaveBeenLastCalledWith(null);
});
