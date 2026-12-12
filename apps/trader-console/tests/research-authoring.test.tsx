/**
 * Shared human review and public dialogue interaction contracts.
 * Typed retained-service fixtures isolate UI decisions; real API/browser checks cover persistence.
 * These fixtures are not model outcomes, scientific evidence or production acceptance.
 */
import { createRef } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ComponentReview } from "../src/features/research-authoring/component-review";
import { InvestigationEditor } from "../src/features/research-authoring/investigation-editor";
import { EngineeringStatus } from "../src/features/research-authoring/engineering-status";
import { localDraft, type Schema } from "../src/features/research-authoring/client";
import { ConversationPane } from "../src/features/research-authoring/conversation-pane";
import { client } from "../src/features/connection/client";
import { engineeringStartKey, loadHistory, type Conversation, type DefinitionDetail, type ExactReference, type History, type Working } from "../src/features/research-authoring/client";
import { loadLibrary, type LibraryPage } from "../src/features/component-library/client";
import { recoveryKey, restoreCommand, retainCommand } from "../src/features/research-authoring/recovery";

vi.mock("../src/features/research-authoring/client", async importOriginal => ({ ...await importOriginal<object>(), loadHistory: vi.fn(), loadDefinition: vi.fn(), localDraft: vi.fn() }));
vi.mock("../src/features/component-library/client", () => ({ loadLibrary: vi.fn() }));
vi.mock("next/navigation", () => ({
  usePathname: () => window.location.pathname,
  useSearchParams: () => new URLSearchParams(window.location.search),
  useRouter: () => ({ replace: (url: string) => window.history.replaceState(null, "", url) }),
}));
const pin = (type: string, name: string): ExactReference => ({ artifact_type: type, path: null, uri: `research://postgres/${type}/${name}`, metadata: { payload_sha256: "a".repeat(64) } });
const definition = pin("component_definition", "component_one");
const formal = pin("component_formal_report", "formal_one");
const implementation = pin("implementation_version", "implementation_one");
const report = pin("implementation_validation_report", "validation_one");
const detail: DefinitionDetail = { definition: { name: "Composite momentum" }, formal_blockers: [], independent_numerical_cases: false, technical_blockers: [], item: {
  definition_id: "component_one", lineage_root_id: "component_one", definition_ref: definition,
  name: "Composite momentum", purpose: "Combine sector momentum and reversal", kind: "composite", created_at: "2026-11-15T10:00:00Z",
  formal: "passed", formal_report_ref: formal, technical: "unchecked", human: "undecided", has_successor: false, scientific_status: "unassessed",
} };
const working: Working = { working_id: "component_one", revision: 2, definition_ref: definition, definition: detail.definition,
  meaning_receipt_id: null, authorization_receipt_id: null, adoption_receipt_id: null, latest_attempt: null };

it("opens the adopted file first, keeps the chosen draft in review and invalidates stale checks", async () => {
  window.history.replaceState(null, "", "/signals?conversation_id=conversation_one");
  const meaning = { parameters: { selected: "ema", variants: [{ key: "ema", raw: "close", score: "raw" }] } };
  const expected = { raw: "102", score: "8" };
  const preview: Schema["SignalDraftView"] = {
    definition: meaning, fingerprint: "first", folder: "draft_one", source_sha256: "source",
    changed: true, edited_code: false, examples: [{ name: "rising", inputs: {close: "110"}, ...expected }],
  };
  let saved = preview;
  vi.mocked(localDraft).mockImplementation(async (_, request) => request.action === "check"
    ? {...saved, comparisons: [{name: "rising", example: true, passed: false, expected, actual: {raw: "103", score: "7"}}]}
    : saved);
  const context = { detail: {...detail, definition: meaning}, working: {...working, adoption_receipt_id: "adopted"}, busy: false,
    conversationId: "conversation_one", saveDefinition: vi.fn() };
  const savedDetail = {...context.detail, originating_conversation_id: "conversation_one", checked_workspace_id: "coding_workspace_exact"};
  const editor = () => <InvestigationEditor detail={savedDetail} draft={context} engineeringAuthorized conversation={{editor_port: 18843, conversation_id: "conversation_one"}}>
    Adopted definition
  </InvestigationEditor>;
  const view = render(editor());
  expect(screen.getByText("Adopted definition")).toBeVisible();
  expect(screen.getAllByRole("button", {name: /code workspace/i})).toHaveLength(1);
  fireEvent.click(screen.getByText("Code workspace"));
  view.rerender(editor());
  const url = new URL((screen.getByTitle("Investigation code workspace") as HTMLIFrameElement).src);
  expect(url.searchParams.get("folder")).toBe("/workspace/authored/component_one");
  expect(url.searchParams.get("file")).toBe("coding_workspace_exact/candidate/implementation.py");
  fireEvent.change(screen.getByRole("combobox", {name: "Version"}), {target: {value: "draft"}});
  fireEvent.click(await screen.findByText("Run checks"));
  const frame = screen.getByTitle("Investigation code workspace") as HTMLIFrameElement;
  expect(new URL(frame.src).searchParams.get("folder")).toBe("/workspace/draft_one");
  expect(new URL(frame.src).searchParams.get("file")).toBe("definition.py");
  fireEvent.click(screen.getByText("Research review"));
  view.rerender(editor());
  expect(screen.getByTitle("Investigation code workspace")).toBe(frame);
  expect(await screen.findByText("Mismatch")).toBeTruthy();
  saved = {...preview, fingerprint: "second", edited_code: true};
  await waitFor(() => expect(screen.getByText("Previous check is out of date.")).toBeTruthy(), {timeout: 4000});
  expect(screen.queryByText("Mismatch")).toBeNull();
  fireEvent.change(screen.getByRole("combobox", {name: "Version"}), {target: {value: "saved"}});
  expect(screen.getByText("Adopted definition")).toBeVisible();
  expect(context.saveDefinition).not.toHaveBeenCalled();
});

it("never opens a saved candidate in another investigation's editor", () => {
  window.history.replaceState(null, "", "/signals?view=code");
  render(<InvestigationEditor conversation={{editor_port: 18843, conversation_id: "other"}}
    detail={{...detail, item: {...detail.item, implementation_ref: implementation},
      originating_conversation_id: "original", checked_workspace_id: "coding_workspace_checked"}}>
    Definition
  </InvestigationEditor>);
  expect(screen.getByText(/no unique file matching/)).toBeVisible();
  expect(screen.queryByTitle("Investigation code workspace")).toBeNull();
  window.history.replaceState(null, "", "/");
});

it("keeps the authorized Engineering revision visible on direct entry until the user chooses a draft", () => {
  window.history.replaceState(null, "", "/signals?view=code");
  vi.mocked(localDraft).mockClear();
  const meaning = { parameters: { selected: "ema", variants: [{key: "ema"}] } };
  const context = { detail: {...detail, definition: meaning}, working, busy: false,
    conversationId: "conversation_one", saveDefinition: vi.fn() };
  render(<InvestigationEditor draft={context} numericalRevision="component_one" engineeringAuthorized
    conversation={{editor_port: 18843, conversation_id: "conversation_one"}}>Definition</InvestigationEditor>);
  expect(screen.getByRole("combobox", {name: "Version"})).toHaveDisplayValue("Engineering revision");
  expect(screen.getByText("authored/component_one/")).toBeVisible();
  expect(localDraft).not.toHaveBeenCalled();
  window.history.replaceState(null, "", "/");
});
const conversation: Conversation = { agent_activities: [], conversation_id: "conversation_one", revision: 3,
  context: { selected_ref: definition }, snapshot: { revision: 3, active_attempt_id: null, attempt_status: null, selected: { selected_ref: definition }, last_turn_sequence: 2 }, active_attempt: null };
const history: History = { next_after_sequence: null, items: [{ question_status: null, dispatch: { turn_id: "one", status: "ready" }, turn: {
  turn_id: "one", sequence: 1, revision: 1, actor: "human:fixture", role: "human", text: "Investigate momentum and reversal.",
  operation_key: "one", created_at: "2026-11-15T10:00:00Z", intent: "propose", context: { selected_ref: definition },
} }, { question_status: "open", dispatch: null, turn: {
  turn_id: "two", sequence: 2, revision: 3, actor: "fixture:methods", role: "quant_methods_agent", text: "How should a missing signal be handled?",
  operation_key: "two", created_at: "2026-11-15T10:01:00Z", intent: null, context: { selected_ref: definition },
  question: { question_id: "question_one", owner_role: "quant_methods_agent", delegation_id: "delegation_one", asked_against_revision: 2, unresolved_field: "missing_policy", alternatives: ["Abstain", "Renormalize available weights"] },
} }] };

describe("Shared exact component review", () => {
  it("preserves the historical EMA decision while explaining the incorrect session label", () => {
    const past: DefinitionDetail = {...detail, definition: {operation: "numerical_signal_v1"},
      independent_numerical_cases: true,
      item: {...detail.item, human: "adopted", human_implementation_ref: implementation},
      signal_caller: {required: "trader_research.methodology.signal_interfaces.NamedObservationSignal",
        recorded: "trader.predictions.SessionSignal", check: null}};
    render(<ComponentReview detail={past} working={null} busy={false} run={vi.fn()} />);
    expect(screen.getByText("Adoption retained")).toBeVisible();
    expect(screen.getByText("NamedObservationSignal")).toBeVisible();
    expect(screen.getByText(/saved implementation records SessionSignal/)).toBeVisible();
    expect(screen.queryByText("Adopt checked version")).toBeNull();
  });

  it("shows the caller verdict for a scored session separately from the implementation outcome", () => {
    const contract = "trader.predictions.SessionSignal";
    render(<ComponentReview detail={{...detail, item: {...detail.item, technical: "blocked", implementation_ref: implementation},
      signal_caller: {required: contract, recorded: contract, check: "passed"}}}
      working={null} busy={false} run={vi.fn()} />);
    expect(screen.getByText("SessionSignal")).toBeVisible();
    expect(screen.getByText(/Caller check passed/)).toBeVisible();
  });

  it("explains an unavailable origin before offering a new conversation", () => {
    render(<ConversationPane input={createRef()} conversation={null} selection={definition} originUnavailable
      busy={false} refresh={vi.fn()} run={vi.fn()} reviewDefinition={vi.fn()} />);
    expect(screen.getByText(/does not identify an authoring conversation/)).toBeVisible();
    expect(screen.queryByText("Describe what you want to investigate.")).not.toBeInTheDocument();
  });

  it("accepts meaning using the exact formal pin and observed revision, without adopting an implementation", async () => {
    const run = vi.fn().mockResolvedValue(true);
    render(<ComponentReview detail={detail} working={working} busy={false} run={run} />);
    expect(screen.queryByRole("button", { name: "Adopt checked version" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Accept meaning" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Decision note"), { target: { value: "The missing-signal behavior matches my intent." } });
    fireEvent.click(screen.getByRole("button", { name: "Accept meaning" }));
    expect(run).toHaveBeenCalledWith({ kind: "decision", workingId: working.working_id, body: expect.objectContaining({
      action: "accept_meaning", definition_ref: definition, formal_report_ref: formal, expected_revision: 2,
    }) });
    await waitFor(() => expect(screen.getByLabelText("Decision note")).toHaveValue(""));
  });

  it("bounds authoring permission and describes execution as a subsequent request", () => {
    const run = vi.fn();
    render(<ComponentReview detail={detail} working={{ ...working, meaning_receipt_id: "meaning" }} busy={false} run={run} />);
    fireEvent.change(screen.getByLabelText("Decision note"), { target: { value: "Check this rule." } });
    fireEvent.change(screen.getByLabelText("Maximum attempts"), { target: { value: "33" } });
    expect(screen.getByRole("button", { name: "Authorize checks" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Maximum attempts"), { target: { value: "2" } });
    fireEvent.change(screen.getByLabelText("Seconds per attempt"), { target: { value: "120" } });
    run.mockResolvedValue(true);
    fireEvent.click(screen.getByRole("button", { name: "Authorize checks" }));
    expect(run.mock.calls[0]![0].body.budget).toEqual({ max_attempts: 2, max_wall_time_seconds: 120 });
  });

  it("starts Engineering only after the grant is saved for the accepted bar signal revision", async () => {
    const numerical = { ...detail, independent_numerical_cases: true, definition: { operation: "bar_signal_v1" } };
    const run = vi.fn().mockResolvedValue(true);
    const start = vi.fn().mockResolvedValue(true);
    const view = render(<ComponentReview detail={numerical} working={working} busy={false} run={run} startEngineering={start} />);
    const note = () => fireEvent.change(screen.getByLabelText("Decision note"), { target: { value: "Use the selected turnover definition." } });
    note();
    fireEvent.click(screen.getByRole("button", { name: "Accept meaning" }));
    expect(run.mock.calls[0]![0].body).toMatchObject({ action: "accept_meaning", definition_ref: definition, formal_report_ref: formal });
    await waitFor(() => expect(screen.getByLabelText("Decision note")).toHaveValue(""));
    expect(start).not.toHaveBeenCalled();
    view.rerender(<ComponentReview detail={numerical} working={{ ...working, meaning_receipt_id: "earlier", accepted_formal_report_sha256: "b".repeat(64) }} busy={false} run={run} startEngineering={start} />);
    expect(screen.getByRole("button", { name: "Accept meaning" })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Authorize Engineering and start" })).toBeNull();
    view.rerender(<ComponentReview detail={numerical} working={{ ...working, revision: 3, meaning_receipt_id: "meaning", accepted_formal_report_sha256: "a".repeat(64) }} busy={false} run={run} startEngineering={start} />);
    run.mockResolvedValueOnce(false);
    expect(screen.getByLabelText("Coding authorization note")).toHaveValue("Implement the accepted Composite momentum revision and run its independent checks.");
    const authorize = screen.getByRole("button", { name: "Authorize Engineering and start" });
    expect(authorize).toBeEnabled();
    fireEvent.click(authorize);
    await waitFor(() => expect(run).toHaveBeenCalledTimes(2));
    expect(start).not.toHaveBeenCalled();
    fireEvent.click(authorize);
    await waitFor(() => expect(start).toHaveBeenCalledTimes(1));
    expect(run.mock.calls[2]![0].body).toMatchObject({ action: "authorize_work", definition_ref: definition, expected_revision: 3, rationale: "Implement the accepted Composite momentum revision and run its independent checks.", budget: { max_attempts: 2, max_wall_time_seconds: 120 } });
  });

  it("keeps a named-input calculation visible and directs the researcher to a bar revision", () => {
    render(<ComponentReview detail={{ ...detail, item: { ...detail.item, kind: "signal" }, definition: { operation: "numerical_signal_v1" } }}
      working={{ ...working, meaning_receipt_id: "meaning", accepted_formal_report_sha256: "a".repeat(64) }}
      busy={false} run={vi.fn()} startEngineering={vi.fn()} />);
    expect(screen.getByText(/ask Methods for a bar-based revision/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "Authorize Engineering and start" })).toBeNull();
  });

  it("shows success only for a matching grant, implementation and passing report", () => {
    const checked = (grant: string, technical: "passed" | "blocked", evidence = report) =>
      <EngineeringStatus conversation={conversation} submitting={false} busy={false} start={vi.fn()}
        working={{...working, authorization_receipt_id: "grant", latest_attempt: {
          authorization_receipt_id: grant, status: "completed", implementation_ref: implementation, report_ref: report,
          reservation_id: "check", working_id: working.working_id, revision: 3, operation_key: "check-one",
          actor: "strategy_engineering", requested_by: "researcher", scope_id: "lab", timeout_seconds: 120,
          command_digest: "a".repeat(64), request_digest: "b".repeat(64), created_at: detail.item.created_at,
          pins: {definition_ref: definition, formal_report_ref: formal, case_set_ref: pin("case_set", "one")},
        }}}
        detail={{...detail, item: {...detail.item, technical, implementation_ref: implementation, technical_report_ref: evidence}}} />;
    const view = render(checked("earlier", "passed"));
    expect(screen.getByText("Engineering outcome unconfirmed")).toBeVisible();
    view.rerender(checked("grant", "passed", pin("implementation_validation_report", "other")));
    expect(screen.getByText("Check outcome pending")).toBeVisible();
    view.rerender(checked("grant", "blocked"));
    expect(screen.getByText("Engineering check failed")).toBeVisible();
    view.rerender(checked("grant", "passed"));
    expect(screen.getByText("Engineering checks passed")).toBeVisible();
  });

  it("shows queued work and retains a failed start in both views without resubmitting", async () => {
    const granted = { ...working, authorization_receipt_id: "grant" };
    const prior = { ...history.items[0]!, attempt_status: "reserved" as const,
      turn: { ...history.items[0]!.turn, intent: "execute" as const, operation_key: "implement-grant" } };
    const start = vi.fn();
    const get = vi.spyOn(client, "GET");
    const page = (items: History["items"]) => ({ data: {items, next_after_sequence: null}, response: new Response() });
    const editor = (c: Conversation) => <InvestigationEditor conversation={{ editor_port: 18843, conversation_id: c.conversation_id }}
      engineeringStatus={<EngineeringStatus conversation={c} working={granted} detail={detail} submitting={false} busy={false} start={start} />}>
      Definition
    </InvestigationEditor>;
    window.history.replaceState(null, "", "/signals");
    try {
      get.mockResolvedValue(page([prior]));
      const view = render(editor(conversation));
      expect(await screen.findByText("Engineering queued")).toBeVisible();
      expect(screen.queryByText("Start authorized Engineering")).toBeNull();
      view.rerender(editor({...conversation,
        active_attempt: { attempt_id: "attempt", turn_id: prior.turn.turn_id, writer_id: "worker", context: {}, job_ids: [], status: "running", stop_requested: false },
        activity: { role: "strategy_engineering", stage: "tool_started", tool_name: "research_search_implementations" },
      }));
      expect(await screen.findByText("Engineering request running")).toBeVisible();
      expect(screen.getByText(/Search implementations in progress/)).toBeVisible();
      get.mockResolvedValue(page([{...prior, attempt_status: "failed"}]));
      const stopped = {...conversation, revision: 4};
      view.rerender(editor(stopped));
      expect(await screen.findByText("Engineering stopped")).toBeVisible();
      fireEvent.click(screen.getByText("Code workspace"));
      view.rerender(editor(stopped));
      expect(screen.getByText("Engineering stopped")).toBeVisible();
      expect(start).not.toHaveBeenCalled();
      fireEvent.click(screen.getByText("Retry Engineering"));
      expect(start).toHaveBeenCalledOnce();
      const failed: Working = {...granted, remaining_checks: 1, latest_attempt: {
        status: "failed", authorization_receipt_id: "grant", reservation_id: "failed-check",
        implementation_ref: implementation, report_ref: report, revision: 3, working_id: working.working_id,
        operation_key: "check", actor: "strategy_engineering", requested_by: "researcher", scope_id: "lab",
        command_digest: "a".repeat(64), request_digest: "b".repeat(64), created_at: detail.item.created_at,
        timeout_seconds: 120, pins: {definition_ref: definition, formal_report_ref: formal, case_set_ref: pin("case_set", "one")},
      }};
      view.rerender(<EngineeringStatus conversation={stopped} detail={detail} working={failed}
        submitting={false} busy={false} start={start} />);
      fireEvent.click(await screen.findByText("Correct and recheck"));
      expect(start).toHaveBeenLastCalledWith("failed-check", undefined);
      expect(await engineeringStartKey(stopped, failed, "failed-check")).toContain("-retry-");
      expect(await engineeringStartKey(stopped, failed)).toBeNull();
      expect(await engineeringStartKey(stopped, failed, "stale")).toBeNull();
      for (const remaining_checks of [null, 0])
        expect(await engineeringStartKey(stopped, {...failed, remaining_checks}, "failed-check")).toBeNull();
      expect(await engineeringStartKey(stopped, {...failed, latest_attempt: {...failed.latest_attempt!, status: "ambiguous"}}, "failed-check")).toBeNull();
      get.mockResolvedValue(page([
        {...prior, attempt_status: "failed", turn: {...prior.turn, created_at: "2026-12-01T00:00:00Z"}},
        {...prior, turn: {...history.items[0]!.turn, in_reply_to_turn_id: prior.turn.turn_id, text: "model_call_failed"}},
      ]));
      view.rerender(<EngineeringStatus conversation={{...stopped, revision: 5}} detail={detail} working={failed}
        submitting={false} busy={false} start={start} />);
      fireEvent.click(await screen.findByText("Check saved candidate"));
      expect(start).toHaveBeenLastCalledWith("failed-check", true);
    } finally {
      get.mockRestore();
      window.history.replaceState(null, "", "/");
    }
  });

  it("retries a failed pre-check turn once per predecessor and respects a pending dispatch", async () => {
    const granted = { ...working, authorization_receipt_id: "grant" };
    const base = "implement-grant";
    const prior = { ...history.items[0]!, attempt_status: "failed" as const,
      turn: { ...history.items[0]!.turn, intent: "execute" as const, operation_key: base } };
    const retry = base + "-retry-" + prior.turn.turn_id;
    const get = vi.spyOn(client, "GET");
    try {
      const reply = (items: History["items"]) => ({ data: { items, next_after_sequence: null }, response: new Response() });
      get.mockResolvedValue(reply([prior]));
      expect(await engineeringStartKey(conversation, granted)).toBe(retry);
      expect(await engineeringStartKey(conversation, granted)).toBe(retry);
      get.mockResolvedValue(reply([prior, { ...prior, attempt_status: null, turn: { ...prior.turn, sequence: 2, turn_id: "retry", operation_key: retry } }]));
      expect(await engineeringStartKey(conversation, granted)).toBeNull();
      get.mockResolvedValue(reply([{ ...prior, attempt_status: "succeeded" }]));
      expect(await engineeringStartKey(conversation, granted)).toBeNull();
    } finally {
      get.mockRestore();
    }
  });

  it("joins adoption and rejection to the actual checked implementation rather than only a green status", () => {
    const run = vi.fn().mockResolvedValue(false);
    const checked = { ...detail, item: { ...detail.item, technical: "passed" as const, implementation_ref: implementation, technical_report_ref: report } };
    render(<ComponentReview detail={checked} working={{ ...working, meaning_receipt_id: "meaning", authorization_receipt_id: "grant" }} busy={false} run={run} />);
    fireEvent.change(screen.getByLabelText("Decision note"), { target: { value: "The actual outputs meet the agreed cases." } });
    fireEvent.click(screen.getByRole("button", { name: "Adopt checked version" }));
    expect(run.mock.calls[0]![0].body).toMatchObject({ action: "adopt", implementation_ref: implementation, report_ref: report });
    fireEvent.click(screen.getByRole("button", { name: "Reject implementation" }));
    expect(run.mock.calls[1]![0].body).toMatchObject({ action: "reject", implementation_ref: implementation, report_ref: report });
  });

  it("never carries current acceptance or edit authority onto a historical selection", () => {
    render(<ComponentReview detail={detail} working={{ ...working, definition_ref: pin("component_definition", "successor"), meaning_receipt_id: "new-meaning" }} busy={false} run={vi.fn()} edit={vi.fn()} />);
    expect(screen.getByText("Not accepted for current work")).toBeVisible();
    expect(screen.getByRole("button", { name: "Make this version current" })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Edit definition" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Accept meaning" })).not.toBeInTheDocument();
  });

  it("shows blockers and forbids adoption of a failed check", () => {
    render(<ComponentReview detail={{ ...detail, technical_blockers: ["Expected capped weights differ from actual outputs."], item: { ...detail.item, technical: "blocked", implementation_ref: implementation, technical_report_ref: report } }} working={{ ...working, meaning_receipt_id: "meaning", authorization_receipt_id: "grant" }} busy={false} run={vi.fn()} />);
    expect(screen.getByText("Expected capped weights differ from actual outputs.")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Adopt checked version" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reject implementation" })).toBeVisible();
  });
});

describe("Actual public dialogue projections", () => {
  beforeEach(() => vi.mocked(loadHistory).mockResolvedValue(history));

  it("opens an exact Methods proposal from reply evidence while the conversation selection remains empty", async () => {
    const reviewDefinition = vi.fn();
    const run = vi.fn();
    const proposed = pin("component_definition", "component_0123456789abcdef");
    vi.mocked(loadHistory).mockResolvedValue({ next_after_sequence: null, items: [{
      question_status: null, dispatch: null,
      turn: { ...history.items[1]!.turn, question: null, text: "A retained definition is ready for your review.",
        context: { selected_ref: null, evidence_refs: [proposed, formal] } },
    }] });
    render(<ConversationPane input={createRef<HTMLTextAreaElement>()} conversation={{ ...conversation, context: { selected_ref: null },
      snapshot: { ...conversation.snapshot, selected: { selected_ref: null } } }} selection={null}
      busy={false} refresh={vi.fn()} run={run} reviewDefinition={reviewDefinition} />);
    expect(await screen.findByText("Quantitative Methods", { exact: true })).toBeVisible();
    const open = screen.getByRole("button", { name: "Review definition" });
    fireEvent.click(open);
    expect(reviewDefinition).toHaveBeenCalledExactlyOnceWith("component_0123456789abcdef");
    expect(run).not.toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: "Review definition 2" })).not.toBeInTheDocument();
    const read = vi.spyOn(client, "GET").mockResolvedValueOnce({
      data: { artifact_ref: formal, definition_ref: proposed, metadata: { status: "blocked", blockers: ["Insufficient close history"] },
        cases: [], page: { total: 0, offset: 0, limit: 1, has_more: false } }, response: new Response(),
    } as never);
    fireEvent.click(screen.getByText("View formal report"));
    expect(await screen.findByText("Insufficient close history")).toBeVisible();
    expect(read).toHaveBeenCalledWith("/api/library/components/formal-reports/{artifact_id}", {
      params: { path: { artifact_id: "formal_one" } }, signal: expect.any(AbortSignal),
    });
    expect(run).not.toHaveBeenCalled();
    read.mockRestore();
  });

  it("does not invent an assistant reply or claim execution for a saved intent", async () => {
    render(<ConversationPane input={createRef<HTMLTextAreaElement>()} conversation={conversation} selection={definition} busy={false} refresh={vi.fn()} run={vi.fn()} reviewDefinition={vi.fn()} />);
    expect(await screen.findByText("Saved · awaiting dispatch")).toBeVisible();
    expect(screen.getByText("How should a missing signal be handled?")).toBeVisible();
    expect(screen.queryByText("Research in progress")).not.toBeInTheDocument();
  });

  it("answers the actual attributed specialist question and returns keyboard focus to the composer", async () => {
    const run = vi.fn().mockResolvedValue(true);
    render(<ConversationPane input={createRef<HTMLTextAreaElement>()} conversation={conversation} selection={definition} busy={false} refresh={vi.fn()} run={run} reviewDefinition={vi.fn()} />);
    fireEvent.click(await screen.findByRole("button", { name: "Abstain" }));
    expect(screen.getByLabelText("Your answer")).toHaveFocus();
    fireEvent.keyDown(screen.getByLabelText("Your answer"), { key: "Enter", ctrlKey: true });
    expect(run.mock.calls[0]![0].body).toMatchObject({ intent: "answer", question: history.items[1]!.turn.question, context: { selected_ref: definition }, text: "Abstain", expected_revision: 3 });
    await waitFor(() => expect(screen.getByLabelText("Message")).toHaveFocus());
  });

  it("shows the last observed event for each agent, including a newly registered role", async () => {
    render(<ConversationPane input={createRef<HTMLTextAreaElement>()} conversation={{ ...conversation,
      active_attempt: { attempt_id: "attempt", turn_id: "one", writer_id: "worker", context: {}, job_ids: [], status: "running", stop_requested: false },
      agent_activities: [
        { role: "strategy_engineering", stage: "tool_started", tool_name: "research_write_candidate_file", observed_at: "2026-12-01T10:15:00Z" },
        { role: "allocation_research", stage: "returned", observed_at: "2026-12-01T10:14:00Z" },
      ],
    }} selection={null} busy={false} refresh={vi.fn()} run={vi.fn()} reviewDefinition={vi.fn()} />);
    expect(screen.getByRole("list", { name: "Latest activity by agent" }).children).toHaveLength(2);
    expect(screen.getByText(/Strategy Engineering · Write candidate file in progress/)).toBeVisible();
    expect(screen.getByText(/allocation research returned findings/)).toBeVisible();
    await screen.findByText("How should a missing signal be handled?");
  });

  it("shows bounded specialist activity, preserves the original context and reports stop as a request", async () => {
    const run = vi.fn().mockResolvedValue(true);
    render(<ConversationPane input={createRef<HTMLTextAreaElement>()} conversation={{ ...conversation,
      active_attempt: { attempt_id: "attempt", turn_id: "one", writer_id: "worker", context: { selected_ref: definition }, job_ids: [], status: "running", stop_requested: false },
      activity: { role: "quant_methods_agent", stage: "tool_started", tool_name: "research_define_component" },
    }} selection={pin("component_definition", "successor")} busy={false} refresh={vi.fn()} run={run} reviewDefinition={vi.fn()} />);
    expect(screen.getByText("Quantitative Methods · Define component in progress")).toBeInTheDocument();
    expect(screen.getByText("This attempt remains pinned to its original definition.")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    expect(run.mock.calls[0]![0].body.intent).toBe("stop");
    expect(screen.getByText("Research in progress")).toBeVisible();
    expect(await screen.findByRole("button", { name: "Answer question" })).toBeDisabled();
  });

  it("uses the server's answered status when the answer itself lies outside this bounded page", async () => {
    vi.mocked(loadHistory).mockResolvedValue({ next_after_sequence: 2, items: [{ ...history.items[1]!, question_status: "answered" }] });
    render(<ConversationPane input={createRef<HTMLTextAreaElement>()} conversation={conversation} selection={definition} busy={false} refresh={vi.fn()} run={vi.fn()} reviewDefinition={vi.fn()} />);
    expect(await screen.findByText("Answered", { exact: true })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Answer question" })).not.toBeInTheDocument();
  });

  it("can start by exploring books without proposing a definition", () => {
    const run = vi.fn().mockResolvedValue(true);
    render(<ConversationPane input={createRef<HTMLTextAreaElement>()} conversation={null} selection={null} busy={false} refresh={vi.fn()} run={run} reviewDefinition={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Intent"), { target: { value: "explore" } });
    fireEvent.change(screen.getByLabelText("Message"), { target: { value: "What should we investigate in this book?" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(run.mock.calls[0]![0]).toMatchObject({ kind: "conversation", conversationId: null, body: { intent: "explore", expected_revision: 0 } });
    expect(screen.getByRole("option", { name: "Propose a definition" })).toBeInTheDocument();
  });

  it("shows exact reading locations and submits an explicit decline", async () => {
    vi.mocked(loadHistory).mockResolvedValue({ next_after_sequence: null, items: [
      { ...history.items[0]!, turn: { ...history.items[0]!.turn, book_links: [{
        conversation_id: conversation.conversation_id, source_id: "book-one", title: "Volume one", page: 17,
        file_sha256: "a".repeat(64), generation_sha256: "b".repeat(64),
      }] } },
    ] });
    const run = vi.fn().mockResolvedValue(true);
    render(<ConversationPane input={createRef<HTMLTextAreaElement>()} conversation={conversation} selection={null} busy={false} refresh={vi.fn()} run={run} reviewDefinition={vi.fn()} />);
    expect(await screen.findByRole("list", { name: "Verified readings" })).toHaveTextContent("Volume one · PDF page 17");
    fireEvent.change(screen.getByLabelText("Intent"), { target: { value: "decline" } });
    fireEvent.change(screen.getByLabelText("Message"), { target: { value: "Decline the unrestricted momentum idea." } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(run.mock.calls[0]![0]).toMatchObject({ conversationId: conversation.conversation_id,
      body: { intent: "decline", text: "Decline the unrestricted momentum idea.", expected_revision: conversation.revision } });
  });

  it("starts with only a human idea and treats Enter as a newline", () => {
    const run = vi.fn().mockResolvedValue(true);
    render(<ConversationPane input={createRef<HTMLTextAreaElement>()} conversation={null} selection={null} busy={false} refresh={vi.fn()} run={run} reviewDefinition={vi.fn()} />);
    expect(screen.queryByText("Research Supervisor")).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Message"), { target: { value: "Investigate sector momentum." } });
    fireEvent.keyDown(screen.getByLabelText("Message"), { key: "Enter" });
    expect(run).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(run.mock.calls[0]![0]).toMatchObject({ kind: "conversation", conversationId: null, body: { intent: "propose", expected_revision: 0, context: { selected_ref: null } } });
  });
});

describe("Dialogue ingredients", () => {
  it("submits selected exact versions in order after removal and retains them on failed save", async () => {
    const momentum = pin("component_definition", "momentum");
    const reversal = { ...pin("component_definition", "reversal"), metadata: { payload_sha256: "b".repeat(64) } };
    vi.mocked(loadLibrary).mockResolvedValue({ items: [
      { ...detail.item, definition_id: "momentum", name: "Momentum", definition_ref: momentum },
      { ...detail.item, definition_id: "reversal", name: "Reversal", definition_ref: reversal },
    ], next_cursor: null } as LibraryPage);
    const run = vi.fn().mockResolvedValue(false);
    render(<ConversationPane input={createRef<HTMLTextAreaElement>()} conversation={null} selection={null} busy={false} refresh={vi.fn()} run={run} reviewDefinition={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Add signal ingredient" }));
    fireEvent.click(await screen.findByRole("button", { name: "Use Momentum" }));
    expect(screen.getByRole("button", { name: "Use Momentum" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Use Reversal" }));
    fireEvent.click(screen.getByRole("button", { name: "Remove Momentum" }));
    fireEvent.click(screen.getByRole("button", { name: "Use Momentum" }));
    fireEvent.change(screen.getByLabelText("Message"), { target: { value: "Combine these signals equally." } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(run).toHaveBeenCalled());
    expect(run.mock.calls[0]?.[0].body.context).toEqual({ selected_ref: null, evidence_refs: [reversal, momentum] });
    expect(screen.getByRole("list", { name: "Selected signal ingredients" })).toHaveTextContent("ReversalRemove ReversalMomentumRemove Momentum");
  });
});

describe("Tab-scoped command recovery", () => {
  it("retains the exact key, expected revision and content only for the authenticated owner and scope", () => {
    sessionStorage.clear();
    const command = { kind: "conversation" as const, conversationId: null, body: { operation_key: "original-key", expected_revision: 0, intent: "propose" as const, text: "An explicit public idea." } };
    retainCommand(recoveryKey("human:one", "research"), command);
    expect(restoreCommand(recoveryKey("human:one", "research"))).toEqual(command);
    expect(restoreCommand(recoveryKey("human:two", "research"))).toBeNull();
    expect(restoreCommand(recoveryKey("human:one", "another"))).toBeNull();
  });
});
