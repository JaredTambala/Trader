import createClient from "openapi-fetch";
import type { paths } from "../../generated/api";

const client = createClient<paths>({ baseUrl: typeof window === "undefined" ? "" : window.location.origin, cache: "no-store" });
export type ImplementationKind = "strategy" | "risk_manager";
export class ImplementationRequestError extends Error {
  constructor(message: string, readonly status: number) { super(message); this.name = "ImplementationRequestError"; }
}
function failure(result: { response: Response; error?: unknown }) {
  const error = result.error as { message?: string } | undefined;
  return new ImplementationRequestError(error?.message ?? "Implementation evidence is unavailable. Reload choices and try again.", result.response.status);
}
export async function loadMaintainedImplementations(signal: AbortSignal) {
  const result = await client.GET("/api/backtests/maintained-implementations", { signal });
  if (!result.response.ok || !result.data) throw failure(result);
  return result.data;
}
export type MaintainedImplementation = Awaited<ReturnType<typeof loadMaintainedImplementations>>["items"][number];
export function admissionRequest(profile: MaintainedImplementation, idempotencyKey: string) {
  return { idempotency_key: idempotencyKey, catalogue_version: profile.catalogue_version, expected_implementation_version_id: profile.implementation_version_id, expected_source_hash: profile.source_hash };
}
export async function admitImplementation(signal: AbortSignal, kind: ImplementationKind, profileId: string, body: ReturnType<typeof admissionRequest>) {
  const result = await client.POST("/api/backtests/maintained-implementations/{kind}/{profile_id}/admissions", { signal, params: { path: { kind, profile_id: profileId } }, body });
  if (!result.response.ok || !result.data) throw failure(result);
  return result.data;
}
