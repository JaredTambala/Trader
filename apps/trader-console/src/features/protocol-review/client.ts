import createClient from "openapi-fetch";
import type { components, paths } from "../../generated/api";

const client = createClient<paths>({ baseUrl: typeof window === "undefined" ? "" : window.location.origin, cache: "no-store" });
export type ProtocolReview = components["schemas"]["ProtocolReviewResponse"];
export type ProtocolDecision = components["schemas"]["ProtocolDecisionRequest"];
export type ProtocolReceipt = components["schemas"]["ProtocolDecisionReceipt"];

export class ProtocolReviewError extends Error {
  constructor(message: string, readonly status: number) { super(message); }
}

function deadline(signal?: AbortSignal) {
  const timeout = AbortSignal.timeout(10_000);
  return signal ? AbortSignal.any([signal, timeout]) : timeout;
}

export async function loadProtocolReview(proposalId: string, signal?: AbortSignal): Promise<ProtocolReview> {
  const result = await client.GET("/api/protocol-proposals/{proposal_id}", {
    params: { path: { proposal_id: proposalId } }, signal: deadline(signal),
  });
  if (!result.response.ok || !result.data) {
    throw new ProtocolReviewError(result.error?.message ?? "The exact proposal could not be opened. Refresh to check its current evidence.", result.response.status);
  }
  return result.data;
}

export async function decideProtocol(proposalId: string, request: ProtocolDecision, signal?: AbortSignal): Promise<ProtocolReceipt> {
  const result = await client.POST("/api/protocol-proposals/{proposal_id}/decisions", {
    params: { path: { proposal_id: proposalId } }, body: request, signal: deadline(signal),
  });
  if (!result.response.ok || !result.data) {
    throw new ProtocolReviewError(result.error?.message ?? "The decision could not be confirmed. Reopen the proposal before making another decision.", result.response.status);
  }
  return result.data;
}
