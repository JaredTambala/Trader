/**
 * Library query and navigation contracts over typed service responses.
 * The browser qualification separately uses real owner-scoped HTTP/Postgres.
 * These tests prove exact selection, URL state and failures, not agent outcomes.
 */
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ComponentLibrary } from "../src/features/component-library/component-library";
import { libraryQuery, loadLibrary, type LibraryItem } from "../src/features/component-library/client";
import { loadDefinition } from "../src/features/research-authoring/client";

const { push } = vi.hoisted(() => ({ push: vi.fn() }));
vi.mock("next/navigation", () => ({ usePathname: () => "/library", useSearchParams: () => new URLSearchParams(window.location.search), useRouter: () => ({ push }) }));
vi.mock("../src/features/component-library/client", async original => ({ ...await original<object>(), loadLibrary: vi.fn() }));
vi.mock("../src/features/research-authoring/client", async original => ({ ...await original<object>(), loadDefinition: vi.fn() }));
const id = "component_1111111111111111";
const item: LibraryItem = { definition_id: id, lineage_root_id: id,
  definition_ref: { artifact_type: "component_definition", path: null, uri: `research://postgres/component_definition/${id}`, metadata: { payload_sha256: "a".repeat(64) } },
  name: "Capped allocation", purpose: "Leave capped excess in cash.", kind: "allocation", created_at: "2026-11-15T10:00:00Z",
  formal: "passed", technical: "blocked", human: "rejected", has_successor: true, scientific_status: "unassessed" };

describe("Component Library", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.history.replaceState(null, "", "/library");
    vi.mocked(loadLibrary).mockResolvedValue({ items: [item], next_cursor: "exact-snapshot-cursor" });
    vi.mocked(loadDefinition).mockResolvedValue({ item, definition: {}, formal_blockers: [], independent_numerical_cases: false, technical_blockers: ["Full output differs from the expected cash amount."] });
  });

  it("sends typed server filters without accepting ambiguous or invented status values", () => {
    expect(libraryQuery(new URLSearchParams("kind=allocation&human=rejected&sort=name&search=cash&cursor=pin"))).toMatchObject({ kind: "allocation", human: "rejected", sort: "name", search: "cash", cursor: "pin", limit: 30 });
    expect(() => libraryQuery(new URLSearchParams("kind=signal&kind=allocation"))).toThrow("Invalid kind");
    expect(() => libraryQuery(new URLSearchParams("human=profitable"))).toThrow("Invalid human");
  });

  it("keeps failed and rejected versions visible and advances only with the server cursor", async () => {
    render(<ComponentLibrary />);
    await screen.findByRole("button", { name: item.name });
    const table = screen.getByRole("table", { name: "Research components" });
    expect(within(table).getByText("Blocked")).toBeVisible();
    expect(within(table).getByText("Rejected")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    expect(push).toHaveBeenCalledWith("/library?cursor=exact-snapshot-cursor", { scroll: false });
    expect(screen.getByText("1 versions on this page")).toBeVisible();
    expect(screen.queryByText(id)).not.toBeInTheDocument();
  });

  it("resets paging when filters change while keeping the exact selection in the URL", async () => {
    window.history.replaceState(null, "", `/library?cursor=previous&definition_id=${id}`);
    render(<ComponentLibrary />);
    await screen.findByRole("table", { name: "Research components" });
    fireEvent.change(screen.getByLabelText("Decision", { selector: "select" }), { target: { value: "rejected" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply filters" }));
    const url = new URL(push.mock.calls[0]![0], "http://test");
    expect(url.searchParams.get("human")).toBe("rejected");
    expect(url.searchParams.has("cursor")).toBe(false);
    expect(url.searchParams.get("definition_id")).toBe(id);
  });

  it("reopens a historical exact version in its correct authoring journey without carrying another conversation", async () => {
    window.history.replaceState(null, "", `/library?definition_id=${id}&conversation_id=unrelated&saved_scope_id=data-one`);
    render(<ComponentLibrary />);
    const open = await screen.findByRole("link", { name: "Open in Capital allocation" });
    expect(open).toHaveAttribute("href", `/allocation?definition_id=${id}&saved_scope_id=data-one`);
    expect(screen.getByText("A later version exists. This view retains the selected version.")).toBeVisible();
    expect(screen.getByText("Full output differs from the expected cash amount.")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Version history" }));
    expect(new URL(push.mock.calls[0]![0], "http://test").searchParams.get("history")).toBe(id);
  });

  it("opens the adopted version with its verified conversation even from a fresh Library visit", async () => {
    window.history.replaceState(null, "", `/library?definition_id=${id}`);
    vi.mocked(loadDefinition).mockResolvedValue({
      item: { ...item, human: "adopted" }, definition: {}, formal_blockers: [], independent_numerical_cases: false, technical_blockers: [],
      originating_conversation_id: "conversation_original",
    });
    render(<ComponentLibrary />);
    expect(await screen.findByRole("link", { name: "Open in Capital allocation" }))
      .toHaveAttribute("href", `/allocation?conversation_id=conversation_original&definition_id=${id}`);
  });

  it("drills directly into the matching local editor from a signal version", async () => {
    window.history.replaceState(null, "", `/library?definition_id=${id}`);
    vi.mocked(loadDefinition).mockResolvedValue({
      item: { ...item, kind: "signal", human: "adopted" }, definition: {}, formal_blockers: [],
      independent_numerical_cases: true, technical_blockers: [],
      originating_conversation_id: "conversation_original", checked_workspace_id: "coding_workspace_checked",
    });
    render(<ComponentLibrary />);
    expect(await screen.findByRole("link", { name: "Open in Signal research" }))
      .toHaveAttribute("href", `/signals?conversation_id=conversation_original&definition_id=${id}&view=code`);
  });

  it("reopens a bookmarked adoption with its study question and an explicit missing code location", async () => {
    window.history.replaceState(null, "", `/library?definition_id=${id}&adoption=original`);
    vi.mocked(loadDefinition).mockResolvedValue({
      item: { ...item, kind: "signal", human: "adopted", human_receipt_id: "original" },
      definition: { input_contract: { history_sessions: 6, horizon_sessions: 1 } },
      formal_blockers: [], independent_numerical_cases: true, technical_blockers: [],
    });
    render(<ComponentLibrary />);
    const handoff = await screen.findByRole("region", { name: "Next-study handoff" });
    expect(loadDefinition).toHaveBeenCalledWith(id, expect.any(AbortSignal), "original");
    expect(within(handoff).getByText("6 completed sessions")).toBeVisible();
    expect(within(handoff).getByText(/predict subsequent returns over the next 1 trading session/)).toBeVisible();
    expect(within(handoff).queryByRole("link", { name: "Open adopted implementation" })).toBeNull();
    expect(within(handoff).getByText(/does not identify a unique originating conversation/)).toBeVisible();
  });

  it("clears stale rows on an owner denial and disables continuation until a successful refresh", async () => {
    vi.mocked(loadLibrary).mockRejectedValue(new Error("Sign in through Connection to open your Library."));
    render(<ComponentLibrary />);
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Sign in through Connection"));
    expect(screen.queryByRole("button", { name: item.name })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Next page" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Refresh" })).toBeEnabled();
  });
});
