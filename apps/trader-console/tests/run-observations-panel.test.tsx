/** Component contract with API doubles: exact command/run notes, failure truth and retry identity.
 * Real ownership, persistence and scientific authority are covered by the guarded API/PostgreSQL check.
 */
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { RunObservationsPanel } from "../src/features/backtest-review/run-observations-panel";
import { createRunObservation, loadRunObservations, type RunObservationsResponse } from "../src/features/backtest-review/client";

vi.mock("../src/features/backtest-review/client", () => ({ createRunObservation: vi.fn(), loadRunObservations: vi.fn() }));
const target = { experimentId: "experiment-1", executionId: "execution-1" };
const execution = { execution_id: "execution-1", experiment_id: "experiment-1", scope_id: "scope-1", definition_id: "definition-1", definition_revision: 1, definition_fingerprint: "a".repeat(64), idempotency_key: "command-1", status: "failed", attempt: 1, processed_cycles: 0, warning_summary: [], terminal_error_message: "Source coverage unavailable", run_id: null, created_at: "2026-10-26T00:00:00Z" } satisfies RunObservationsResponse["execution"];
const note = { observation_id: "observation-1", scope_id: "scope-1", owner: "human:jared", experiment_id: "experiment-1", execution_id: "execution-1", run_id: null, observation: "Check the missing history", next_action: "Qualify the intended window", idempotency_key: "note-1", created_at: "2026-10-26T01:00:00Z" };
const response: RunObservationsResponse = { execution, items: [], page: { limit: 20, offset: 0, total: 0, has_more: false } };

beforeEach(() => {
  vi.mocked(loadRunObservations).mockResolvedValue(response);
  vi.mocked(createRunObservation).mockResolvedValue(note);
});

it("reopens failure observations without requiring a producer result or research artifacts", async () => {
  vi.mocked(loadRunObservations).mockResolvedValue({ ...response, items: [note], page: { ...response.page, total: 1 } });
  render(<RunObservationsPanel target={target} />);
  expect(await screen.findByText("Check the missing history")).toBeVisible();
  expect(screen.getByText("Outcome: failed")).toBeVisible();
  expect(screen.getByText("No producer run recorded")).toBeVisible();
  expect(screen.getByText("Source coverage unavailable")).toBeVisible();
  expect(screen.getByText(/independent assessment and governed research decisions remain separate/)).toBeVisible();
  expect(screen.queryByText("Completed")).not.toBeInTheDocument();
});

it("writes prose with the displayed nullable run identity and retries the same interrupted request", async () => {
  vi.mocked(createRunObservation).mockRejectedValueOnce(new Error("Network interrupted"));
  render(<RunObservationsPanel target={target} />);
  await screen.findByText("No producer run recorded");
  fireEvent.change(screen.getByRole("textbox", { name: "Human observation" }), { target: { value: "Check the missing history" } });
  fireEvent.change(screen.getByRole("textbox", { name: "Observation next action" }), { target: { value: "Qualify the intended window" } });
  fireEvent.click(screen.getByRole("button", { name: "Save observation" }));
  await screen.findByText("Network interrupted");
  const firstBody = vi.mocked(createRunObservation).mock.calls[0]![2];
  expect(firstBody).toEqual(expect.objectContaining({ observation: note.observation, next_action: note.next_action, expected_run_id: null, idempotency_key: expect.any(String) }));
  fireEvent.click(screen.getByRole("button", { name: "Retry same observation" }));
  await screen.findByText("Observation saved.");
  expect(vi.mocked(createRunObservation).mock.calls[1]![2]).toEqual(firstBody);
  expect(screen.getByRole("textbox", { name: "Human observation" })).toHaveValue("");
});

it("retains unsaved prose while explicit refresh adopts a changed actual run identity", async () => {
  vi.mocked(createRunObservation).mockRejectedValueOnce(new Error("Execution run identity changed"));
  render(<RunObservationsPanel target={target} />);
  await screen.findByText("No producer run recorded");
  fireEvent.change(screen.getByRole("textbox", { name: "Human observation" }), { target: { value: "Inspect partial execution" } });
  fireEvent.click(screen.getByRole("button", { name: "Save observation" }));
  await screen.findByText("Execution run identity changed");
  vi.mocked(loadRunObservations).mockResolvedValue({ ...response, execution: { ...execution, run_id: "run-1", status: "partial" } });
  fireEvent.click(screen.getByRole("button", { name: "Refresh observation context" }));
  await screen.findByText("Published run recorded");
  fireEvent.click(screen.getByText("Inspect exact identity"));
  expect(screen.getByText("run-1")).toBeVisible();
  expect(screen.getByRole("textbox", { name: "Human observation" })).toHaveValue("Inspect partial execution");
  fireEvent.click(screen.getByRole("button", { name: "Save observation" }));
  await waitFor(() => expect(createRunObservation).toHaveBeenCalledTimes(2));
  const requests = vi.mocked(createRunObservation).mock.calls;
  expect(requests[1]![2].expected_run_id).toBe("run-1");
  expect(requests[1]![2].idempotency_key).not.toBe(requests[0]![2].idempotency_key);
});

it("does not carry another execution's prose or usable form while a new context loads", async () => {
  const { rerender } = render(<RunObservationsPanel target={target} />);
  await screen.findByText("No producer run recorded");
  fireEvent.change(screen.getByRole("textbox", { name: "Human observation" }), { target: { value: "Old execution note" } });
  vi.mocked(loadRunObservations).mockImplementation(() => new Promise(() => {}));
  rerender(<RunObservationsPanel target={{ ...target, executionId: "execution-2" }} />);
  expect(screen.queryByRole("textbox", { name: "Human observation" })).not.toBeInTheDocument();
  expect(screen.queryByText("Old execution note")).not.toBeInTheDocument();
});
