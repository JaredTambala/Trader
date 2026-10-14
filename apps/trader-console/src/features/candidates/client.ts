import createClient from "openapi-fetch";
import type { components, paths } from "../../generated/api";

const client = createClient<paths>({ baseUrl: typeof window === "undefined" ? "" : window.location.origin, cache: "no-store" });
export type Candidate = components["schemas"]["StrategyCandidateResponse"];
export type ImplementationOption = components["schemas"]["CandidateImplementationOption"];
export type ComparisonRequest = components["schemas"]["CandidateComparisonRequest-Input"];
export type Comparison = components["schemas"]["CandidateComparisonResponse"];
export type CandidateCreate = components["schemas"]["CandidateCreateRequest"];
export type CandidateCreated = components["schemas"]["CandidateCreateResponse"];
export class CandidateRequestError extends Error {
  constructor(message: string, readonly status: number) { super(message); this.name = "CandidateRequestError"; }
}
function failure(result: { response: Response; error?: unknown }) {
  const value = result.error as { message?: string; detail?: string | { loc?: string[]; msg?: string }[] } | undefined;
  const detail = Array.isArray(value?.detail) ? value.detail.map((x) => `${x.loc?.slice(1).join(".")}: ${x.msg}`).join("; ") : value?.detail;
  return new CandidateRequestError(value?.message ?? detail ?? "The candidate request could not be completed.", result.response.status);
}
export async function loadImplementations(signal: AbortSignal, kind: "strategy" | "risk_manager", offset = 0) {
  const result = await client.GET("/api/strategy-candidates/implementations", { signal, params: { query: { kind, limit: 20, offset } } });
  if (!result.response.ok || !result.data) throw failure(result);
  return result.data;
}
export async function compareCandidate(signal: AbortSignal, body: ComparisonRequest): Promise<Comparison> {
  const result = await client.POST("/api/strategy-candidates/comparisons", { signal, body });
  if (!result.response.ok || !result.data) throw failure(result);
  return result.data;
}
export async function loadComparison(signal: AbortSignal, comparisonId: string): Promise<Comparison> {
  const result = await client.GET("/api/strategy-candidates/comparisons/{comparison_id}", { signal, params: { path: { comparison_id: comparisonId } } });
  if (!result.response.ok || !result.data) throw failure(result);
  return result.data;
}
export async function createCandidate(signal: AbortSignal, body: CandidateCreate): Promise<CandidateCreated> {
  const result = await client.POST("/api/strategy-candidates", { signal, body });
  if (!result.response.ok || !result.data) throw failure(result);
  return result.data;
}
export async function loadCandidate(signal: AbortSignal, candidateId: string): Promise<Candidate> {
  const result = await client.GET("/api/strategy-candidates/{candidate_id}", { signal, params: { path: { candidate_id: candidateId } } });
  if (!result.response.ok || !result.data) throw failure(result);
  return result.data;
}
export type ProposalRequest = components["schemas"]["HumanProtocolProposalRequest"];
export type ProposalResponse = components["schemas"]["HumanProtocolProposalResponse"];
export type ExecutionRequest = components["schemas"]["CandidateExecutionRequest"];
export type Execution = components["schemas"]["CandidateExecutionResponse"];
export async function proposeExperiment(signal: AbortSignal, candidateId: string, body: ProposalRequest): Promise<ProposalResponse> {
  const result = await client.POST("/api/strategy-candidates/{candidate_id}/protocol-proposals", { signal, params: { path: { candidate_id: candidateId } }, body });
  if (!result.response.ok || !result.data) throw failure(result);
  return result.data;
}
export async function executeCandidate(signal: AbortSignal, candidateId: string, body: ExecutionRequest): Promise<Execution> {
  const result = await client.POST("/api/strategy-candidates/{candidate_id}/executions", { signal, params: { path: { candidate_id: candidateId } }, body });
  if (!result.response.ok || !result.data) throw failure(result);
  return result.data;
}
export async function loadCandidateExecution(signal: AbortSignal, candidateId: string, jobId: string): Promise<Execution> {
  const result = await client.GET("/api/strategy-candidates/{candidate_id}/executions/{job_id}", { signal, params: { path: { candidate_id: candidateId, job_id: jobId } } });
  if (!result.response.ok || !result.data) throw failure(result);
  return result.data;
}
