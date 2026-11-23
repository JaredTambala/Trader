import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { IdentityInspector } from "../src/features/shell/identity-inspector";

describe("identity inspector", () => {
  it("keeps exact identifiers behind one explicit disclosure", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    render(<IdentityInspector entries={[{ label: "Run", value: "run-1" }, { label: "Empty", value: "" }]} />);

    expect(screen.getByText("run-1")).not.toBeVisible();
    fireEvent.click(screen.getByText("Inspect exact identity"));
    expect(screen.getByText("run-1")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Copy" }));
    expect(writeText).toHaveBeenCalledWith("run-1");
    expect(await screen.findByRole("button", { name: "Copied" })).toBeVisible();
  });

  it("keeps the exact value selectable when clipboard access is refused", async () => {
    Object.assign(navigator, { clipboard: { writeText: vi.fn().mockRejectedValue(new Error("denied")) } });
    render(<IdentityInspector entries={[{ label: "Run", value: "run-1" }]} />);
    fireEvent.click(screen.getByText("Inspect exact identity"));
    fireEvent.click(screen.getByRole("button", { name: "Copy" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not copy run");
    expect(screen.getByText("run-1")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Copied" })).not.toBeInTheDocument();
  });
});
