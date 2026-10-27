/** Component contract: named experiment metadata, creation retry and scoped execution navigation.
 * Uses mocked API responses; does not qualify PostgreSQL persistence or producer execution.
 */
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ExperimentWorkspace } from "../src/features/experiments/experiment-workspace";
import { ExperimentPicker } from "../src/features/experiments/experiment-picker";
import { createExperiment, loadExperiment, loadExperimentExecutions, loadExperiments } from "../src/features/experiments/client";
import { loadExecution } from "../src/features/backtest-authoring/client";

vi.mock("../src/features/connection/workflow-gate", () => ({ WorkflowGate: ({ children }: { children: React.ReactNode }) => children }));
vi.mock("../src/features/experiments/client", () => ({ createExperiment: vi.fn(), loadExperiment: vi.fn(), loadExperimentExecutions: vi.fn(), loadExperiments: vi.fn() }));
vi.mock("../src/features/backtest-authoring/client", () => ({ loadExecution: vi.fn() }));
const experiment = { experiment_id: "experiment-1", scope_id: "local", owner: "human:jared", name: "Opening range", question: null, revision: 1, idempotency_key: "new", created_at: "2026-10-26T00:00:00Z", updated_at: "2026-10-26T00:00:00Z" };
const page = { limit: 20, offset: 0, total: 0, has_more: false };
beforeEach(() => {
  window.history.replaceState(null, "", "/experiments");
  vi.mocked(loadExperiments).mockResolvedValue({ items: [], page });
  vi.mocked(loadExperiment).mockResolvedValue(experiment);
  vi.mocked(loadExperimentExecutions).mockResolvedValue({ items: [], page });
});

describe("named experiment workspace", () => {
  it("offers an empty workspace and retains create input/key after an interrupted response", async () => {
    const onChange = vi.fn();
    vi.mocked(createExperiment).mockRejectedValueOnce(new Error("Connection interrupted")).mockResolvedValueOnce(experiment);
    render(<ExperimentPicker value="" onChange={onChange} />);
    fireEvent.click(screen.getByText("Create a new experiment"));
    fireEvent.change(screen.getByRole("textbox", { name: "Experiment name" }), { target: { value: "Opening range" } });
    fireEvent.click(screen.getByRole("button", { name: "Create experiment" }));
    expect(await screen.findByText("Connection interrupted")).toBeVisible();
    expect(screen.getByRole("textbox", { name: "Experiment name" })).toHaveValue("Opening range");
    const key = vi.mocked(createExperiment).mock.calls[0]![1].idempotency_key;
    fireEvent.click(screen.getByRole("button", { name: "Create experiment" }));
    await waitFor(() => expect(onChange).toHaveBeenCalledWith("experiment-1"));
    expect(vi.mocked(createExperiment).mock.calls[1]![1]).toEqual({ name: "Opening range", question: null, idempotency_key: key });
  });

  it("shows empty experiments and carries a retained scope into the run setup", async () => {
    window.history.replaceState(null, "", "/experiments?saved_scope_id=scope-1");
    vi.mocked(loadExperiments).mockResolvedValue({ items: [experiment], page: { ...page, total: 1 } });
    render(<ExperimentWorkspace />);
    expect(await screen.findByRole("link", { name: "Opening range" })).toHaveAttribute("href", "/experiments/experiment-1");
    expect(screen.getByRole("link", { name: "Configure a run" })).toHaveAttribute("href", "/backtests/new?experiment_id=experiment-1&saved_scope_id=scope-1");
    expect(screen.queryByRole("textbox", { name: /ID/ })).not.toBeInTheDocument();
  });

  it("scopes pending/completed/failed cards and keeps exact execution links for review", async () => {
    vi.mocked(loadExperimentExecutions).mockResolvedValue({ items: [
      { execution_id: "pending", status: "queued", definition_revision: 1, processed_cycles: 0, created_at: experiment.created_at },
      { execution_id: "complete", status: "completed", definition_revision: 1, processed_cycles: 30, run_id: "producer-run", created_at: experiment.created_at },
      { execution_id: "failure", status: "failed", definition_revision: 2, processed_cycles: 0, terminal_error_message: "Exact scope unavailable", created_at: experiment.created_at },
    ], page: { ...page, total: 3 } } as never);
    render(<ExperimentWorkspace experimentId="experiment-1" />);
    expect(await screen.findByRole("heading", { name: "Opening range" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "queued" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "completed" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "failed" })).toBeVisible();
    expect(screen.getByText("Exact scope unavailable")).toBeVisible();
    expect(loadExperimentExecutions).toHaveBeenCalledWith(expect.anything(), "experiment-1", 0);
    expect(screen.getAllByRole("link", { name: "Create variation" })[1]).toHaveAttribute("href", "/backtests/new?experiment_id=experiment-1&source_execution_id=complete&copy=variation");
    expect(screen.getByRole("link", { name: "Compare runs" })).toHaveAttribute("href", "/comparisons?experiment_id=experiment-1");
    const reviewLinks = screen.getAllByRole("link", { name: "Review execution" });
    expect(reviewLinks[1]).toHaveAttribute("href", "/backtests?experiment_id=experiment-1&execution_id=complete&run_id=producer-run");
    expect(reviewLinks[2]).toHaveAttribute("href", "/backtests?experiment_id=experiment-1&execution_id=failure");
    expect(screen.getByRole("link", { name: "Configure or resume a run" })).toHaveAttribute("href", "/backtests/new?experiment_id=experiment-1");
  });

  it("reopens the durable Run stage from an execution deep link and resumes progress", async () => {
    window.history.replaceState(null, "", "/experiments/experiment-1?execution_id=pending");
    vi.mocked(loadExperimentExecutions).mockResolvedValue({ items: [{ execution_id: "pending", status: "running", definition_revision: 2, processed_cycles: 4, total_cycles: 10, created_at: experiment.created_at }], page: { ...page, total: 1 } } as never);
    vi.mocked(loadExecution).mockResolvedValue({ execution_id: "pending", experiment_id: "experiment-1", status: "running", definition_id: "definition-1", definition_revision: 2, definition_fingerprint: "fingerprint", processed_cycles: 4, total_cycles: 10, attempt: 1, created_at: experiment.created_at, warning_summary: [] } as never);
    render(<ExperimentWorkspace experimentId="experiment-1" />);
    expect(await screen.findByRole("heading", { name: "Running" })).toBeVisible();
    expect(screen.getByText("4 / 10 cycles")).toBeVisible();
    expect(screen.getByText(/This Run stage reads the retained command receipt/)).toBeVisible();
    expect(screen.getByRole("button", { name: "Stop polling" })).toBeVisible();
    expect(loadExecution).toHaveBeenCalledWith(expect.anything(), "pending");
  });
});
