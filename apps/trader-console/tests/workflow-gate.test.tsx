/** Availability UI with mocked HTTP: missing storage disables commands, unknown worker permits queueing.
 * Real deployment checks validate actual storage; this suite makes no worker liveness claim.
 */
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { WorkflowGate } from "../src/features/connection/workflow-gate";
import { client } from "../src/features/connection/client";
vi.mock("../src/features/connection/client", () => ({ client: { GET: vi.fn() } }));

it("blocks a missing prerequisite and recovers after an explicit refresh", async () => {
  vi.mocked(client.GET).mockResolvedValueOnce({ data: [{ key: "executions", label: "Queue", status: "unavailable", detail: "Install queue storage explicitly." }] } as never)
    .mockResolvedValueOnce({ data: [{ key: "executions", label: "Queue", status: "available", detail: "Installed" }] } as never);
  render(<WorkflowGate required={["executions"]}><button>Queue backtest</button></WorkflowGate>);
  expect(screen.getByRole("button", { name: "Queue backtest" })).toBeDisabled();
  await screen.findByText("Install queue storage explicitly.");
  fireEvent.click(screen.getByRole("button", { name: "Refresh availability" }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Queue backtest" })).toBeEnabled());
});

it("explains unknown worker activity without treating it as a failed queue", async () => {
  vi.mocked(client.GET).mockResolvedValue({ data: [{ key: "executions", label: "Queue", status: "available", detail: "Installed" }, { key: "backtest_worker", label: "Worker", status: "unknown", detail: "Idle or absent cannot be distinguished." }] } as never);
  render(<WorkflowGate required={["executions"]} worker><button>Queue backtest</button></WorkflowGate>);
  await screen.findByText(/Idle or absent/);
  expect(screen.getByRole("button", { name: "Queue backtest" })).toBeEnabled();
});

it("fails closed when the check cannot be fetched", async () => {
  vi.mocked(client.GET).mockRejectedValue(new Error("Offline"));
  render(<WorkflowGate required={["experiments"]}><button>Create experiment</button></WorkflowGate>);
  await screen.findByText(/Availability checks failed/);
  expect(screen.getByRole("button", { name: "Create experiment" })).toBeDisabled();
});
