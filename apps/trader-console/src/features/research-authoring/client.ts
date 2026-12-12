import { client } from "../connection/client";
import type { components } from "../../generated/api";

export type Schema = components["schemas"];
export type ExactReference = Schema["ArtifactReference"];
export type DefinitionDetail = Schema["ComponentLibraryDetail"];
export type Working = Omit<Schema["ComponentWorkingView"], "definition_ref"> & { definition_ref: ExactReference };
export type Conversation = Schema["ConversationView"];
export type History = Schema["ConversationHistoryPage"];

export class ResearchRequestError extends Error {
  constructor(message: string, readonly status?: number) { super(message); }
}

/** Preserve transport uncertainty: a missing reply is not a rejected command. */
export function result<T>(response: { data?: T; error?: unknown; response: Response }): T {
  if (response.data !== undefined) return response.data;
  const error = response.error;
  const message = error && typeof error === "object" && "message" in error && typeof error.message === "string"
    ? error.message : response.response.status === 401 ? "Sign in through Connection to continue." : "Research could not be loaded. Refresh to try again.";
  throw new ResearchRequestError(message, response.response.status);
}

export async function loadDefinition(definitionId: string, signal?: AbortSignal, adoption?: string | null): Promise<DefinitionDetail> {
  if (adoption != null) {
    const detail = result(await client.GET("/api/library/components/{definition_id}/adoptions/{receipt_id}", {
      params: { path: { definition_id: definitionId, receipt_id: adoption } }, signal,
    }));
    if (detail.item.definition_id !== definitionId || detail.item.human !== "adopted" || detail.item.human_receipt_id !== adoption) {
      throw new Error("The returned adoption does not match this handoff.");
    }
    return detail;
  }
  return result(await client.GET("/api/library/components/{definition_id}", { params: { path: { definition_id: definitionId } }, signal }));
}
/** Read the recorded origins for a saved revision without changing its meaning or approvals. */
export async function loadSourceCheck(definitionId: string, signal: AbortSignal) {
  const check = result(await client.GET("/api/library/components/{definition_id}/sources", {
    params: { path: { definition_id: definitionId } }, signal,
  }));
  if (check.definition_id !== definitionId) throw new Error("These sources belong to a different revision.");
  return check;
}

/** Ask the scoped API for one verified page or passage, never a client-selected file. */
export async function loadSourcePassage(definitionId: string, citationId: string, signal: AbortSignal) {
  const page = result(await client.GET("/api/library/components/{definition_id}/sources/{citation_id}", {
    params: { path: { definition_id: definitionId, citation_id: citationId } }, signal,
  }));
  if (page.definition_id !== definitionId || page.citation_id !== citationId)
    throw new Error("This passage does not match the selected citation.");
  if (page.format === "pdf" && !page.image_base64) throw new Error("The original PDF page is unavailable.");
  return page;
}

/** Transfer one full PDF and bind the bytes to the edition selected in Source check. */
export async function loadSourceDocument(definitionId: string, citation: Schema["SourceCitation"], signal: AbortSignal) {
  const data = result(await client.GET("/api/library/components/{definition_id}/sources/{citation_id}/document", {
    params: { path: { definition_id: definitionId, citation_id: citation.citation_id } },
    parseAs: "arrayBuffer", signal,
  }));
  return verifiedPdf(data, citation.edition);
}

/** Verify the retained bytes before passing the edition to the PDF renderer. */
export async function verifiedPdf(data: ArrayBuffer, edition: string | null) {
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", data));
  const hash = Array.from(digest, byte => byte.toString(16).padStart(2, "0")).join("");
  if (hash !== edition) throw new Error("The document does not match the cited edition.");
  return new Uint8Array(data);
}

export async function localDraft(conversationId: string, body: Schema["SignalDraftRequest"], signal?: AbortSignal) {
  return result(await client.POST("/api/research/conversations/{conversation_id}/signal-draft", {
    params: { path: { conversation_id: conversationId } }, body, signal,
  }));
}
export async function loadWorking(workingId: string, signal?: AbortSignal): Promise<Working | null> {
  const response = await client.GET("/api/research/components/{working_id}", { params: { path: { working_id: workingId } }, signal });
  if (response.response.status === 404) return null;
  return working(result(response));
}
export async function loadConversation(conversationId: string, signal?: AbortSignal): Promise<Conversation> {
  return result(await client.GET("/api/research/conversations/{conversation_id}", { params: { path: { conversation_id: conversationId } }, signal }));
}
export async function loadHistory(conversationId: string, after: number, signal?: AbortSignal): Promise<History> {
  return result(await client.GET("/api/research/conversations/{conversation_id}/turns", { params: { path: { conversation_id: conversationId }, query: { after_sequence: after, limit: 20 } }, signal }));
}

/** Locate the latest request for this grant and definition, independently of chat pagination. */
export async function engineeringRequest(conversation: Conversation, working: Working, signal?: AbortSignal) {
  const base = "implement-" + working.authorization_receipt_id;
  let end = conversation.snapshot.last_turn_sequence;
  let newer: History["items"] = [];
  while (end > 0) {
    const after = Math.max(0, end - 20);
    const page = await loadHistory(conversation.conversation_id, after, signal);
    const previous = [...page.items].reverse().find(({ turn }) =>
      turn.sequence <= end && ["execute", "check_retained"].includes(turn.intent ?? "")
      && sameReference(exactReference(turn.context.selected_ref), working.definition_ref)
      && (turn.operation_key === base || turn.operation_key.startsWith(base + "-retry-")));
    if (previous) {
      const reply = [...page.items, ...newer].reverse().find(item => item.turn.in_reply_to_turn_id === previous.turn.turn_id);
      return { ...previous, reply: reply?.turn.text };
    }
    newer = page.items;
    end = after;
  }
  return null;
}

/** A correction consumes another check under the same grant. Unknown outcomes cannot be retried. */
export function repairableCheck(working: Working, request: Awaited<ReturnType<typeof engineeringRequest>>) {
  const check = working.latest_attempt;
  return request?.attempt_status === "failed" && !working.adoption_receipt_id
    && (working.remaining_checks ?? 0) > 0 && check?.status === "failed"
    && working.authorization_receipt_id === check.authorization_receipt_id
    && sameReference(exactReference(check.pins.definition_ref), working.definition_ref)
    && exactReference(check.implementation_ref) && exactReference(check.report_ref) ? check : null;
}

/** Re-read the dispatch and require a separate explicit choice to spend a repair check. */
export async function engineeringStartKey(conversation: Conversation, working: Working, repair?: string): Promise<string | null> {
  if (!working.authorization_receipt_id || working.adoption_receipt_id || conversation.active_attempt) return null;
  if (working.latest_attempt && !repair) return null;
  const base = "implement-" + working.authorization_receipt_id;
  const previous = await engineeringRequest(conversation, working);
  if (repair && repairableCheck(working, previous)?.reservation_id !== repair) return null;
  if (!previous) return base;
  return previous.attempt_status === "failed" ? base + "-retry-" + previous.turn.turn_id : null;
}

export async function loadCheckEvidence(definitionId: string, reference: ExactReference, offset = 0, signal?: AbortSignal): Promise<Schema["ComponentEvidencePage"]> {
  const kind = reference.artifact_type;
  if (kind !== "component_formal_report" && kind !== "component_reference_cases" && kind !== "implementation_validation_report") throw new Error("This reference is not a component check.");
  const page = result(await client.GET("/api/library/components/{definition_id}/evidence/{artifact_id}", { params: {
    path: { definition_id: definitionId, artifact_id: referenceId(reference) }, query: { artifact_type: kind, offset, limit: 10 },
  }, signal }));
  if (!sameReference(page.artifact_ref, reference)) throw new Error("The returned check does not match the selected exact evidence.");
  return page;
}

/** Resolve an immutable report from a conversation even if its definition has since been checked again. */
export async function loadFormalReport(reference: ExactReference, signal?: AbortSignal): Promise<Schema["ComponentEvidencePage"]> {
  const page = result(await client.GET("/api/library/components/formal-reports/{artifact_id}", {
    params: { path: { artifact_id: referenceId(reference) } }, signal,
  }));
  if (!sameReference(page.artifact_ref, reference)) throw new Error("The saved report does not match this conversation.");
  return page;
}

export type ResearchCommand =
  | { kind: "conversation"; conversationId: string | null; body: Schema["TurnCommand"] }
  | { kind: "create"; body: Schema["ComponentCreateRequest"] }
  | { kind: "open"; body: Schema["ComponentOpenRequest"] }
  | { kind: "revision"; workingId: string; body: Schema["ComponentRevisionRequest"] }
  | { kind: "check"; workingId: string; body: Schema["ComponentCheckRequest"] }
  | { kind: "decision"; workingId: string; body: Schema["ComponentDecisionCommand-Input"] };

export type CommandResult =
  | { kind: "conversation"; value: Schema["ConversationCommandResponse"] }
  | { kind: "component"; value: Working };

/** Each command is constructed once, then retried with the identical key and body. */
export async function executeCommand(command: ResearchCommand): Promise<CommandResult> {
  switch (command.kind) {
    case "conversation": {
      const value = command.conversationId
        ? result(await client.POST("/api/research/conversations/{conversation_id}/turns", { params: { path: { conversation_id: command.conversationId } }, body: command.body }))
        : result(await client.POST("/api/research/conversations", { body: command.body }));
      return { kind: "conversation", value };
    }
    case "create": return { kind: "component", value: working(result(await client.POST("/api/research/components", { body: command.body }))) };
    case "open": return { kind: "component", value: working(result(await client.POST("/api/research/components/open", { body: command.body }))) };
    case "revision": return { kind: "component", value: working(result(await client.POST("/api/research/components/{working_id}/revisions", { params: { path: { working_id: command.workingId } }, body: command.body })).working) };
    case "check": return { kind: "component", value: working(result(await client.POST("/api/research/components/{working_id}/formal-checks", { params: { path: { working_id: command.workingId } }, body: command.body })).working) };
    case "decision": return { kind: "component", value: working(result(await client.POST("/api/research/components/{working_id}/decisions", { params: { path: { working_id: command.workingId } }, body: command.body })).working) };
  }
}

export function referenceId(reference: ExactReference): string {
  return reference.uri?.split("/").at(-1) ?? "";
}
export function sameReference(left?: ExactReference | null, right?: ExactReference | null): boolean {
  return Boolean(left && right && left.uri === right.uri && left.metadata?.payload_sha256 === right.metadata?.payload_sha256);
}

/** A signal coding grant is tied to the formal report the researcher actually reviewed. */
export function acceptedCurrentMeaning(detail: DefinitionDetail, working?: Working | null): boolean {
  if (!working?.meaning_receipt_id || !sameReference(working.definition_ref, detail.item.definition_ref)) return false;
  if (!["numerical_signal_v1", "bar_signal_v1"].includes(String(detail.definition.operation))) return true;
  return Boolean(working.accepted_formal_report_sha256
    && working.accepted_formal_report_sha256 === detail.item.formal_report_ref?.metadata?.payload_sha256);
}

/** Output schemas intentionally use plain dictionaries; validate the canonical pin at this boundary. */
export function exactReference(value: unknown): ExactReference | null {
  if (!value || typeof value !== "object") return null;
  const ref = value as Record<string, unknown>;
  const metadata = ref.metadata as Record<string, unknown> | undefined;
  if (typeof ref.artifact_type !== "string" || typeof ref.uri !== "string" || ref.path != null
    || !ref.uri.startsWith(`research://postgres/${ref.artifact_type}/`) || typeof metadata?.payload_sha256 !== "string"
    || !/^[a-f0-9]{64}$/.test(metadata.payload_sha256)) return null;
  return { artifact_type: ref.artifact_type, path: null, uri: ref.uri, metadata: { payload_sha256: metadata.payload_sha256 } };
}

function working(value: Schema["ComponentWorkingView"]): Working {
  const reference = exactReference(value.definition_ref);
  if (!reference) throw new Error("The saved definition did not include an exact reference.");
  return { ...value, definition_ref: reference };
}
