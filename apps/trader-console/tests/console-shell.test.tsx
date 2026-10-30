import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { usePathname } from "next/navigation";
import { ConsoleShell } from "../src/features/shell/console-shell";

vi.mock("next/navigation", () => ({ usePathname: vi.fn() }));

const mockedUsePathname = vi.mocked(usePathname);

describe("Console sidebar navigation", () => {
  beforeEach(() => {
    mockedUsePathname.mockReturnValue("/backtests");
    window.history.replaceState(null, "", "/backtests");
  });

  it("marks the current workflow and keeps every Console route keyboard-addressable", () => {
    render(<ConsoleShell><main>Review content</main></ConsoleShell>);

    expect(screen.getByRole("navigation", { name: "Primary" })).toBeVisible();
    expect(screen.getByRole("link", { name: /^Review/ })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: /^Data/ })).not.toHaveAttribute("aria-current");
    expect(screen.getByRole("link", { name: /Connection/ })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: /^Compare/ })).toHaveAttribute("href", "/comparisons");
    expect(screen.getByRole("link", { name: /Formal research/ })).toHaveAttribute("href", "/research");
  });

  it("marks authoring separately from published run review", () => {
    mockedUsePathname.mockReturnValue("/backtests/new");
    window.history.replaceState(null, "", "/backtests/new");
    render(<ConsoleShell><main>Authoring content</main></ConsoleShell>);

    expect(screen.getByRole("link", { name: /^Build/ })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: /^Review/ })).not.toHaveAttribute("aria-current");
  });

  it("preserves existing work context when moving between workflow stages", () => {
    mockedUsePathname.mockReturnValue("/backtests/new");
    window.history.replaceState(null, "", "/backtests/new?saved_scope_id=scope-1&experiment_id=experiment-1&execution_id=execution-1");
    render(<ConsoleShell><main>Authoring content</main></ConsoleShell>);

    expect(screen.getByRole("link", { name: /^Review/ })).toHaveAttribute("href", "/backtests?saved_scope_id=scope-1&experiment_id=experiment-1&execution_id=execution-1");
    expect(screen.getByText("Data scope selected")).toBeVisible();
    expect(screen.getByText("Experiment selected")).toBeVisible();
    expect(screen.getByText("Run submitted")).toBeVisible();
    expect(screen.getByText("Inspect exact identity")).toBeVisible();
  });

  it("opens the current context in the route for its active stage", () => {
    mockedUsePathname.mockReturnValue("/comparisons");
    window.history.replaceState(null, "", "/comparisons?experiment_id=experiment-1&view_id=view-1");
    render(<ConsoleShell><main>Compare content</main></ConsoleShell>);

    expect(screen.getByRole("link", { name: "Open current context" })).toHaveAttribute(
      "href",
      "/comparisons?experiment_id=experiment-1&view_id=view-1",
    );
  });

  it("treats an execution deep link as the Run stage while preserving its identifiers", () => {
    mockedUsePathname.mockReturnValue("/backtests/new");
    window.history.replaceState(null, "", "/backtests/new?experiment_id=experiment-1&execution_id=execution-1");
    render(<ConsoleShell><main>Run content</main></ConsoleShell>);

    expect(screen.getByRole("link", { name: /^Run/ })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(screen.getByRole("link", { name: "Open current context" })).toHaveAttribute(
      "href",
      "/backtests/new?experiment_id=experiment-1&execution_id=execution-1",
    );
  });
});
