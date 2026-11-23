/**
 * Subject: controlled workbench collection and native-dialog interaction contracts.
 * Level: React component tests with real controls and jsdom dialog-method substitutes.
 * Guarantees: command callbacks, sort/page authority, loading/error state and focus return.
 * Non-goals: backend paging, actual native focus trapping or visual qualification (browser suite).
 */
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { CollectionTable } from "../src/features/workbench/collection-table";
import { WorkbenchButton, WorkbenchField, WorkbenchPane, WorkbenchStatus } from "../src/features/workbench/workbench";
import { JourneyDialog } from "../src/features/shell/journey-dialog";

describe("controlled workbench collections", () => {
  it("requests sorting and paging without locally inventing new rows or order", async () => {
    const user = userEvent.setup();
    const sort = vi.fn(), next = vi.fn(), previous = vi.fn();
    render(<CollectionTable label="Signals" columns={[{ key: "name", label: "Name", sortable: true }]} sort={{ key: "name", direction: "ascending" }} onSort={sort} rowCount={1} empty="Create a signal." pagination={{ offset: 0, total: 21, hasMore: true, onPrevious: previous, onNext: next }}>
      <tbody><tr><td>Momentum</td></tr></tbody>
    </CollectionTable>);
    expect(screen.getByRole("columnheader")).toHaveAttribute("aria-sort", "ascending");
    await user.click(screen.getByRole("button", { name: "Name" }));
    expect(sort).toHaveBeenCalledWith({ key: "name", direction: "descending" });
    expect(screen.getByRole("columnheader")).toHaveAttribute("aria-sort", "ascending");
    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(next).toHaveBeenCalledOnce();
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
    expect(previous).not.toHaveBeenCalled();
    expect(screen.getByRole("table")).toHaveTextContent("Momentum");
    expect(screen.getByRole("status")).toHaveTextContent("1–1 of 21");
  });

  it("disables paging while loading and never renders an error as an empty-success invitation", () => {
    const pagination = { offset: 20, total: 41, hasMore: true, onPrevious: vi.fn(), onNext: vi.fn() };
    const { rerender } = render(<CollectionTable label="Signals" columns={[{ key: "name", label: "Name" }]} rowCount={0} empty="Create a signal." pagination={pagination} loading><tbody /></CollectionTable>);
    expect(screen.getByRole("region", { name: "Signals" })).toHaveAttribute("aria-busy", "true");
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
    rerender(<CollectionTable label="Signals" columns={[{ key: "name", label: "Name" }]} rowCount={0} empty="Create a signal." pagination={pagination} error="Restore the connection and retry."><tbody /></CollectionTable>);
    expect(screen.getByRole("alert")).toHaveTextContent("Restore the connection and retry.");
    expect(screen.queryByText("Create a signal.")).not.toBeInTheDocument();
    expect(screen.getByText("0–0 of 41")).toBeVisible();
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
  });

  it("keeps field names and state meaning available without relying on colour", () => {
    render(<WorkbenchPane title="Capital allocation" inspector={<h3>Method inputs</h3>} footer={<WorkbenchButton variant="primary" disabled>Adopt method</WorkbenchButton>}>
      <WorkbenchField label="Maximum weight"><input defaultValue="40%" /></WorkbenchField><WorkbenchStatus tone="warning">Required signal unavailable</WorkbenchStatus>
    </WorkbenchPane>);
    expect(screen.getByRole("region", { name: "Capital allocation" })).toBeVisible();
    expect(screen.getByRole("complementary", { name: "Capital allocation details" })).toBeVisible();
    expect(screen.getByLabelText("Maximum weight")).toHaveValue("40%");
    expect(screen.getByText("Required signal unavailable")).toBeVisible();
    expect(screen.getByRole("button", { name: "Adopt method" })).toBeDisabled();
  });
});

describe("journey dialog focus", () => {
  it("returns focus to the opener when native cancellation closes the controlled dialog", async () => {
    function Example() {
      const [open, setOpen] = useState(false);
      return <><button onClick={() => setOpen(true)}>Review checks</button><JourneyDialog open={open} title="Component checks" onClose={() => setOpen(false)}><button>Inspect result</button></JourneyDialog></>;
    }
    const user = userEvent.setup(); render(<Example />);
    const opener = screen.getByRole("button", { name: "Review checks" });
    await user.click(opener);
    const dialog = screen.getByRole("dialog", { name: "Component checks" });
    expect(screen.getByRole("button", { name: "Close Component checks" })).toHaveFocus();
    fireEvent(dialog, new Event("cancel", { cancelable: true, bubbles: true }));
    expect(dialog).not.toBeVisible();
    expect(opener).toHaveFocus();
    expect(screen.queryByText("IN THIS JOURNEY")).not.toBeInTheDocument();
  });
});
