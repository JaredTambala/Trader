import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { InvestigationEditor } from "../src/features/research-authoring/investigation-editor";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(window.location.search),
  usePathname: () => window.location.pathname,
  useRouter: () => ({ replace: (url: string) => window.history.replaceState(null, "", url) }),
}));

const bound = { editor_port: 18843, conversation_id: "pilot" };

describe("investigation editor", () => {
  beforeEach(() => window.history.replaceState(null, "", "/signals?conversation_id=pilot"));

  it("preserves the selected conversation when sharing or leaving the editor view", () => {
    const view = render(<InvestigationEditor conversation={bound}>Definition</InvestigationEditor>);
    expect(screen.queryByTitle("Investigation code workspace")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Code workspace" }));
    expect(window.location.search).toBe("?conversation_id=pilot&view=code");
    view.rerender(<InvestigationEditor conversation={bound}>Definition</InvestigationEditor>);
    const frame = screen.getByTitle("Investigation code workspace") as HTMLIFrameElement;
    expect(frame.getAttribute("allow")).toBe("clipboard-read http://ide-18843.localhost:18843; clipboard-write http://ide-18843.localhost:18843");
    expect(screen.getByRole("button", { name: "Code workspace", pressed: true })).toBeVisible();
    const options = screen.getByRole("button", { name: "Editor options" });
    const menu = document.getElementById(options.getAttribute("popovertarget")!);
    expect(menu).toHaveAttribute("popover", "auto");
    expect(menu).toContainElement(screen.getByText("Open in new tab"));
    expect(screen.getByText("Open in new tab")).toHaveAttribute("href", frame.src);
    expect(menu).toContainElement(screen.getByText("Reload editor"));
    expect(frame.src).toBe(`${window.location.origin}/api/investigation-editor?conversation=pilot&folder=%2Fworkspace`);
    fireEvent.click(screen.getByRole("button", { name: "Research review" }));
    expect(window.location.search).toBe("?conversation_id=pilot");
    view.rerender(<InvestigationEditor conversation={bound}>Definition</InvestigationEditor>);
    expect(screen.getByText("Definition")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Editor options" })).toBeNull();
    expect(screen.queryByTitle("Investigation code workspace")).toBeNull();
  });

  it("shows the replay command for the selected numerical revision", () => {
    window.history.replaceState(null, "", "/signals?conversation_id=pilot&definition_id=component_turnover&view=code");
    const view = render(<InvestigationEditor conversation={bound} numericalRevision="component_turnover" review={<button>Authorize Engineering</button>}>Definition</InvestigationEditor>);
    expect(screen.getByRole("button", { name: "Authorize Engineering" })).toBeVisible();
    expect(screen.queryByText(/rerun\.py/)).toBeNull();
    view.rerender(<InvestigationEditor conversation={bound} numericalRevision="component_turnover" engineeringAuthorized>Definition</InvestigationEditor>);
    expect(screen.getByText("python /workspace/authored/component_turnover/rerun.py")).toBeVisible();
    expect(screen.getByText("authored/component_turnover/")).toBeVisible();
  });

  it("opens a direct link and explains an unbound selection without exposing the prior editor", () => {
    window.history.replaceState(null, "", "/allocation?conversation_id=pilot&view=code");
    const view = render(<InvestigationEditor conversation={bound}>First</InvestigationEditor>);
    expect(screen.getByTitle("Investigation code workspace")).toBeVisible();
    view.rerender(<InvestigationEditor conversation={{ editor_port: null }}>Second</InvestigationEditor>);
    expect(screen.queryByTitle("Investigation code workspace")).toBeNull();
    expect(screen.getByRole("button", { name: "Code workspace" })).toBeDisabled();
    expect(screen.getByText("No code workspace is connected to this conversation.")).toBeVisible();
    expect(screen.getByText("Second")).toBeVisible();
  });

  it("leaves the initial research page available before a conversation exists", () => {
    render(<InvestigationEditor conversation={null}>Start an investigation</InvestigationEditor>);
    expect(screen.queryByRole("group", { name: "Investigation view" })).toBeNull();
    expect(screen.getByText("Start an investigation")).toBeVisible();
  });
});
