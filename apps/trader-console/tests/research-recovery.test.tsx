/**
 * Recoverable browser command lane with authenticated typed read collaborators.
 * Covers double submission, lost response and remount recovery without claiming DB durability;
 * the real API/browser scenario exercises the same command against PostgreSQL.
 */
import { fireEvent, render, renderHook, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { ResearchAuthoringWorkspace } from "../src/features/research-authoring/research-authoring-workspace";
import { useResearchWorkspace } from "../src/features/research-authoring/use-research-workspace";
import { executeCommand, loadConversation, loadDefinition, loadWorking, loadHistory, type CommandResult } from "../src/features/research-authoring/client";

vi.mock("next/navigation", () => ({
  usePathname: () => "/signals", useSearchParams: () => new URLSearchParams(window.location.search),
  useRouter: () => ({ replace: (href: string) => window.history.replaceState(null, "", href) }),
}));
vi.mock("../src/features/connection/client", () => ({ loadAuthentication: async () => ({ authenticated: true, principal_id: "human:ui-test", scope_id: "research" }) }));
vi.mock("../src/features/research-authoring/client", async importOriginal => ({
  ...await importOriginal<object>(), executeCommand: vi.fn(), loadConversation: vi.fn(), loadDefinition: vi.fn(), loadWorking: vi.fn(), loadHistory: vi.fn(),
}));
const result: CommandResult = { kind: "conversation", value: {
  receipt: { disposition: "ready", operation_key: "retained", request_sha256: "a".repeat(64), revision: 1, turn_id: "turn-one" },
  conversation: { conversation_id: "conversation_one", revision: 1, context: { selected_ref: null }, active_attempt: null, agent_activities: [],
    snapshot: { revision: 1, selected: { selected_ref: null }, active_attempt_id: null, attempt_status: null, last_turn_sequence: 1 } },
} };

beforeEach(() => {
  vi.clearAllMocks();
  sessionStorage.clear();
  window.history.replaceState(null, "", "/signals");
  vi.mocked(loadConversation).mockResolvedValue(result.value.conversation);
  vi.mocked(loadHistory).mockResolvedValue({ items: [], next_after_sequence: null });
});

it("admits only one command while a double click is still awaiting its receipt", async () => {
  let release!: (value: CommandResult) => void;
  vi.mocked(executeCommand).mockReturnValue(new Promise(resolve => { release = resolve; }));
  render(<ResearchAuthoringWorkspace kind="signal" title="Signal research" />);
  await screen.findByText("Start with a research idea");
  fireEvent.change(screen.getByLabelText("Message"), { target: { value: "Investigate momentum." } });
  const send = screen.getByRole("button", { name: "Send" });
  fireEvent.click(send); fireEvent.click(send);
  expect(executeCommand).toHaveBeenCalledTimes(1);
  expect(sessionStorage.length).toBe(1);
  release(result);
  await waitFor(() => expect(sessionStorage.length).toBe(0));
  expect(window.location.search).toBe("?conversation_id=conversation_one");
});

it("reopens an uncertain command and retries its identical body without duplicating the human turn", async () => {
  vi.mocked(executeCommand).mockRejectedValueOnce(new TypeError("Network response lost"));
  const first = render(<ResearchAuthoringWorkspace kind="signal" title="Signal research" />);
  await screen.findByText("Start with a research idea");
  fireEvent.change(screen.getByLabelText("Message"), { target: { value: "Investigate momentum and reversal." } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  await screen.findByRole("button", { name: "Retry saved command" });
  const original = vi.mocked(executeCommand).mock.calls[0]![0];
  first.unmount();
  vi.mocked(executeCommand).mockResolvedValue(result);
  render(<ResearchAuthoringWorkspace kind="signal" title="Signal research" />);
  fireEvent.click(await screen.findByRole("button", { name: "Retry saved command" }));
  await waitFor(() => expect(executeCommand).toHaveBeenCalledTimes(2));
  expect(vi.mocked(executeCommand).mock.calls[1]![0]).toEqual(original);
  await waitFor(() => expect(sessionStorage.length).toBe(0));
  expect(screen.queryByText("Research in progress")).not.toBeInTheDocument();
});


it("restores the authoring conversation on an older definition link and preserves the editor view", async () => {
  const id = "component_1111111111111111";
  const uri = "research://postgres/component_definition/" + id;
  vi.mocked(loadDefinition).mockResolvedValue({
    item: { definition_id: id, lineage_root_id: id, definition_ref: { artifact_type: "component_definition", uri },
      name: "EMA crossover", purpose: "Review a draft", kind: "signal", created_at: "2026-12-07T00:00:00Z",
      formal: "passed", technical: "unchecked", human: "undecided", has_successor: false, scientific_status: "unassessed" },
    definition: {}, formal_blockers: [], technical_blockers: [], independent_numerical_cases: true, originating_conversation_id: "conversation_one",
  });
  vi.mocked(loadWorking).mockResolvedValue(null);
  window.history.replaceState(null, "", "/signals?definition_id=" + id + "&view=code");
  renderHook(useResearchWorkspace);
  await waitFor(() => expect(new URLSearchParams(window.location.search).get("conversation_id")).toBe("conversation_one"));
  expect(new URLSearchParams(window.location.search).get("view")).toBe("code");
  expect(executeCommand).not.toHaveBeenCalled();
});
