import createClient from "openapi-fetch";
import type { components, paths } from "../../generated/api";

const client = createClient<paths>({
  baseUrl: typeof window === "undefined" ? "" : window.location.origin,
  cache: "no-store",
});

export type BriefRequest = components["schemas"]["HypothesisBriefRequest"];
export type BriefResponse = components["schemas"]["HypothesisBriefResponse"];
export type BriefList = components["schemas"]["HypothesisBriefListResponse"];

export class BriefRequestError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
    this.name = "BriefRequestError";
  }
}

function failure(response: Response, error: unknown): BriefRequestError {
  const body = error as { message?: string; detail?: string | { loc?: string[]; msg?: string }[] } | undefined;
  const detail = Array.isArray(body?.detail)
    ? body.detail.map((issue) => `${issue.loc?.slice(1).join(".")}: ${issue.msg}`).join("; ")
    : body?.detail;
  return new BriefRequestError(body?.message ?? detail ?? "The hypothesis request could not be completed.", response.status);
}

export async function listBriefs(signal: AbortSignal, offset = 0): Promise<BriefList> {
  const result = await client.GET("/api/hypothesis-briefs", { signal, params: { query: { limit: 20, offset } } });
  if (!result.response.ok || !result.data) throw failure(result.response, result.error);
  return result.data;
}

export async function getBrief(signal: AbortSignal, briefId: string, revision?: number): Promise<BriefResponse> {
  const result = await client.GET("/api/hypothesis-briefs/{brief_id}", {
    signal, params: { path: { brief_id: briefId }, query: { revision } },
  });
  if (!result.response.ok || !result.data) throw failure(result.response, result.error);
  return result.data;
}

export async function saveBrief(signal: AbortSignal, body: BriefRequest): Promise<BriefResponse> {
  const result = await client.POST("/api/hypothesis-briefs", { signal, body });
  if (!result.response.ok || !result.data) throw failure(result.response, result.error);
  return result.data;
}
