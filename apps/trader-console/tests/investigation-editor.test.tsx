import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { InvestigationEditor } from "../src/features/research-authoring/investigation-editor";

describe("investigation editor", () => {
  it("opens the bound workspace on a separate loopback origin and returns to review", () => {
    render(<InvestigationEditor port={18843}>Definition</InvestigationEditor>);
    expect(screen.queryByTitle("Investigation code workspace")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Code workspace" }));
    const frame = screen.getByTitle("Investigation code workspace") as HTMLIFrameElement;
    expect(frame.src).toBe(`http://${window.location.hostname}:18843/?folder=/workspace`);
    fireEvent.click(screen.getByRole("button", { name: "Research review" }));
    expect(screen.getByText("Definition")).toBeVisible();
    expect(screen.queryByTitle("Investigation code workspace")).toBeNull();
  });

  it("removes the frame when another investigation has no editor binding", () => {
    const view = render(<InvestigationEditor port={18843}>First</InvestigationEditor>);
    fireEvent.click(screen.getByRole("button", { name: "Code workspace" }));
    view.rerender(<InvestigationEditor port={null}>Second</InvestigationEditor>);
    expect(screen.queryByTitle("Investigation code workspace")).toBeNull();
    expect(screen.queryByRole("button", { name: "Code workspace" })).toBeNull();
  });
});
