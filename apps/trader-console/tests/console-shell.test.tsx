/**
 * Component contract for canonical navigation and resolved current-object display.
 * Router values are controlled; API resolution, browser history and responsive layout have separate checks.
 */
import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { usePathname } from "next/navigation";
import { ConsoleShell } from "../src/features/shell/console-shell";
import { AuthoringWorkspaceFrame } from "../src/features/shell/authoring-workspace-frame";

vi.mock("next/navigation", () => ({
  usePathname: vi.fn(),
  useSearchParams: () => new URLSearchParams(window.location.search),
}));

const mockedUsePathname = vi.mocked(usePathname);

describe("Console workbench shell", () => {
  beforeEach(() => {
    mockedUsePathname.mockReturnValue("/backtests");
    window.history.replaceState(null, "", "/backtests");
  });

  it("offers one entry per journey and keeps supported tools discoverable", () => {
    render(<ConsoleShell><main>Review content</main></ConsoleShell>);
    const nav = screen.getByRole("navigation", { name: "Primary" });
    expect(within(nav).getByRole("link", { name: "Backtesting" })).toHaveAttribute("aria-current", "page");
    expect(within(nav).getAllByRole("link")).toHaveLength(7);
    expect(within(nav).queryByRole("link", { name: /^(Build|Run|Review)$/ })).not.toBeInTheDocument();
    fireEvent.click(screen.getByText("Tools and operations", { selector: "summary" }));
    expect(screen.getByRole("link", { name: "Connection" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: "Formal research" })).toHaveAttribute("href", "/research");
    expect(screen.getByRole("link", { name: "Agent sessions" })).toHaveAttribute("href", "/agents");
    expect(screen.getByRole("link", { name: "Paper operations" })).toHaveAttribute("href", "/paper");
  });

  it("keeps composition active for an execution without duplicating the Run link", () => {
    mockedUsePathname.mockReturnValue("/backtests/new");
    window.history.replaceState(null, "", "/backtests/new?execution_id=execution-1");
    render(<ConsoleShell><main>Execution content</main></ConsoleShell>);
    expect(screen.getByRole("link", { name: "Strategy composition" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Backtesting" })).not.toHaveAttribute("aria-current");
    expect(screen.getByText("Execution selected")).toBeVisible();
  });

  it("retains investigation and exact version across Signal, allocation and Library", () => {
    mockedUsePathname.mockReturnValue("/signals");
    window.history.replaceState(null, "", "/signals?conversation_id=c1&definition_id=component_1&saved_scope_id=s1&name=Forged");
    render(<ConsoleShell><main>Signal content</main></ConsoleShell>);
    expect(screen.getByRole("link", { name: "Capital allocation" })).toHaveAttribute("href", "/allocation?conversation_id=c1&definition_id=component_1&saved_scope_id=s1");
    expect(screen.getByRole("link", { name: "Library" })).toHaveAttribute("href", "/library?conversation_id=c1&definition_id=component_1&saved_scope_id=s1");
    expect(screen.getByText("Details not loaded")).toBeVisible();
    expect(screen.queryByText("Forged")).not.toBeInTheDocument();
    expect(screen.queryByText("component_1")).not.toBeVisible();
  });

  it("displays names and kind only for the exact resolved selection", () => {
    mockedUsePathname.mockReturnValue("/allocation");
    window.history.replaceState(null, "", "/allocation?conversation_id=c1&definition_id=component_1");
    const selection = {
      conversation: { conversationId: "c1", title: "Momentum and reversal" },
      definition: { definitionId: "component_1", name: "Balanced momentum", kind: "composite" as const },
    };
    const { rerender } = render(<ConsoleShell selection={selection}><main>Allocation content</main></ConsoleShell>);
    expect(screen.getByText("Momentum and reversal")).toBeVisible();
    expect(screen.getByText("Balanced momentum")).toBeVisible();
    expect(screen.getByText("Composite signal · Exact version")).toBeVisible();
    window.history.replaceState(null, "", "/allocation?conversation_id=c2&definition_id=component_2");
    rerender(<ConsoleShell selection={selection}><main>Allocation content</main></ConsoleShell>);
    expect(screen.queryByText("Balanced momentum")).not.toBeInTheDocument();
    expect(screen.queryByText("Momentum and reversal")).not.toBeInTheDocument();
    expect(screen.getByText("Definition selected")).toBeVisible();
    expect(screen.getByRole("link", { name: "Signal research" })).toHaveAttribute("href", "/signals?conversation_id=c2&definition_id=component_2");
  });

  it("renders no static strategy tag or current-work panel when nothing is selected", () => {
    render(<ConsoleShell><main>Data content</main></ConsoleShell>);
    expect(screen.queryByRole("region", { name: "Current work" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Skip to workspace" })).toHaveAttribute("href", "#workspace-content");
  });

  it("offers independent working and collapsible conversation slots", () => {
    mockedUsePathname.mockReturnValue("/signals");
    render(<AuthoringWorkspaceFrame title="Signal research" actions={<button>Check definition</button>} conversation={<p>Public conversation</p>}><p>Definition content</p></AuthoringWorkspaceFrame>);
    expect(screen.getByRole("heading", { name: "Signal research" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Check definition" })).toBeVisible();
    expect(screen.getByText("Public conversation")).toBeVisible();
    fireEvent.click(screen.getByText("Research conversation", { selector: "summary" }));
    expect(screen.getByText("Public conversation")).not.toBeVisible();
    expect(screen.getByText("Definition content")).toBeVisible();
  });
});
