import createClient from "openapi-fetch";
import type { components, paths } from "../../generated/api";

const client = createClient<paths>({ baseUrl: typeof window === "undefined" ? "" : window.location.origin, cache: "no-store" });
export type NamedExperiment = components["schemas"]["NamedExperiment"];
export type ExperimentCreate = components["schemas"]["NamedExperimentCreate"];

function failure(result: { response: Response; error?: unknown }) {
  const error = result.error as { message?: string } | undefined;
  return new Error(result.response.status === 401 ? "Sign in on Connection to open your experiments." : error?.message ?? "Experiments are unavailable. Check your connection and retry.");
}

export async function loadExperiments(signal: AbortSignal, offset = 0) {
  const result = await client.GET("/api/named-experiments", { signal, params: { query: { limit: 20, offset } } });
  if (!result.response.ok || !result.data) throw failure(result);
  return result.data;
}

export async function loadExperiment(signal: AbortSignal, experimentId: string) {
  const result = await client.GET("/api/named-experiments/{experiment_id}", { signal, params: { path: { experiment_id: experimentId } } });
  if (!result.response.ok || !result.data) throw failure(result);
  return result.data;
}

export async function createExperiment(signal: AbortSignal, body: ExperimentCreate) {
  const result = await client.POST("/api/named-experiments", { signal, body });
  if (!result.response.ok || !result.data) throw failure(result);
  return result.data;
}

export async function loadExperimentExecutions(signal: AbortSignal, experimentId: string, offset = 0) {
  const result = await client.GET("/api/backtests/executions", { signal, params: { query: { experiment_id: experimentId, limit: 20, offset } } });
  if (!result.response.ok || !result.data) throw failure(result);
  return result.data;
}
