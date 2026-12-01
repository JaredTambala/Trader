import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { InvestigationEditor } from "../src/features/research-authoring/investigation-editor";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(window.location.search),
  usePathname: () => window.location.pathname,
  useRouter: () => ({ replace: (url: string) => window.history.replaceState(null, "", url) }),
}));

const bound = { editor_port: 18843 };

describe("investigation editor", () => {
  beforeEach(() => window.history.replaceState(null, "", "/signals?conversation_id=pilot"));

  it("preserves the selected conversation when sharing or leaving the editor view", () => {
    const view = render(<InvestigationEditor conversation={bound}>Definition</InvestigationEditor>);
    expect(screen.queryByTitle("Investigation code workspace")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Code workspace" }));
    expect(window.location.search).toBe("?conversation_id=pilot&view=code");
    view.rerender(<InvestigationEditor conversation={bound}>Definition</InvestigationEditor>);
    const frame = screen.getByTitle("Investigation code workspace") as HTMLIFrameElement;
    expect(frame.src).toBe(`http://${window.location.hostname}:18843/?folder=/workspace`);
    fireEvent.click(screen.getByRole("button", { name: "Research review" }));
    expect(window.location.search).toBe("?conversation_id=pilot");
    view.rerender(<InvestigationEditor conversation={bound}>Definition</InvestigationEditor>);
    expect(screen.getByText("Definition")).toBeVisible();
    expect(screen.queryByTitle("Investigation code workspace")).toBeNull();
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
