import createClient from "openapi-fetch";
import type { components, paths } from "../../generated/api";

const client = createClient<paths>({
  baseUrl: typeof window === "undefined" ? "" : window.location.origin,
  cache: "no-store",
});

export type ExperimentSummary = components["schemas"]["ExperimentSummary"];
export type ExperimentRunSummary = components["schemas"]["ExperimentRunSummary"];
export type RunDetail = components["schemas"]["RunDetail"];
export type ResourceRecord = components["schemas"]["ResourceRecord"];
export type RiskDecisionsResponse = components["schemas"]["RiskDecisionsResponse"];
export type RiskDecisionOutcome = components["schemas"]["RiskDecision"]["outcome"];
export type DecisionBasisResponse = components["schemas"]["DecisionBasisResponse"];
export type NextResearchDecisionRecord = components["schemas"]["NextResearchDecisionRecord"];
export type NextResearchDecisionRequest = components["schemas"]["NextResearchDecisionRequest"];

export class BacktestReviewRequestError extends Error {
  readonly status?: number;
  readonly code?: string;

  constructor(message: string, status?: number, code?: string) {
    super(message);
    this.name = "BacktestReviewRequestError";
    this.status = status;
    this.code = code;
  }
}

function errorFrom(result: { response: Response; error?: unknown }, resource: string): BacktestReviewRequestError {
  const detail = result.error && typeof result.error === "object"
    ? result.error as { code?: unknown; message?: unknown }
    : undefined;
  const message = typeof detail?.message === "string" ? detail.message : `${resource} could not be loaded.`;
  const code = typeof detail?.code === "string" ? detail.code : undefined;
  return new BacktestReviewRequestError(message, result.response.status, code);
}

export async function loadExperiments(signal: AbortSignal) {
  const result = await client.GET("/api/experiments", {
    params: { query: { limit: 100, offset: 0 } },
    signal,
  });
  if (!result.response.ok || !result.data) throw errorFrom(result, "Experiments");
  return result.data;
}

export async function loadExperimentRuns(signal: AbortSignal, experimentId: string) {
  const result = await client.GET("/api/experiments/{experiment_id}/runs", {
    params: { path: { experiment_id: experimentId }, query: { limit: 100, offset: 0 } },
    signal,
  });
  if (!result.response.ok || !result.data) throw errorFrom(result, "Experiment runs");
  return result.data;
}

export async function loadRunDetail(signal: AbortSignal, runId: string) {
  const result = await client.GET("/api/runs/{run_id}", {
    params: { path: { run_id: runId }, query: { section_limit: 100 } },
    signal,
  });
  if (!result.response.ok || !result.data) throw errorFrom(result, "Backtest run");
  return result.data;
}

export async function loadRiskDecisions(
  signal: AbortSignal,
  runId: string,
  filters: {
    manager_id?: string;
    outcome?: RiskDecisionOutcome;
    cycle_id?: string;
    client_order_id?: string;
    limit?: number;
    offset?: number;
  } = {},
) {
  const result = await client.GET("/api/runs/{run_id}/risk-decisions", {
    params: {
      path: { run_id: runId },
      query: { limit: 100, offset: 0, ...filters },
    },
    signal,
  });
  if (!result.response.ok || !result.data) throw errorFrom(result, "Risk decisions");
  return result.data;
}

export async function loadNextResearchDecisions(signal: AbortSignal, runId: string) {
  const result = await client.GET("/api/runs/{run_id}/next-decisions", {
    params: { path: { run_id: runId }, query: { limit: 20, offset: 0 } },
    signal,
  });
  if (!result.response.ok || !result.data) throw errorFrom(result, "Research decisions");
  return result.data;
}

export async function createNextResearchDecision(
  signal: AbortSignal,
  runId: string,
  request: NextResearchDecisionRequest,
) {
  const result = await client.POST("/api/runs/{run_id}/next-decisions", {
    params: { path: { run_id: runId } },
    body: request,
    signal,
  });
  if (!result.response.ok || !result.data) throw errorFrom(result, "Research decision");
  return result.data;
}

export async function loadNextResearchDecision(
  signal: AbortSignal,
  runId: string,
  decisionId: string,
) {
  const result = await client.GET("/api/runs/{run_id}/next-decisions/{decision_id}", {
    params: { path: { run_id: runId, decision_id: decisionId } },
    signal,
  });
  if (!result.response.ok || !result.data) throw errorFrom(result, "Research decision");
  return result.data;
}

export async function loadDecisionBasis(signal: AbortSignal, runId: string) {
  const result = await client.GET("/api/runs/{run_id}/decision-basis", {
    params: { path: { run_id: runId } }, signal,
  });
  if (!result.response.ok || !result.data) throw errorFrom(result, "Decision evidence");
  return result.data;
}

export type RunChartResponse = components["schemas"]["RunChartResponse"];
export type RunChartPoint = RunChartResponse["points"][number];
export type ChartRange = { start?: string; end?: string };
export async function loadRunChart(signal: AbortSignal, runId: string, range: ChartRange = {}) {
  const result = await client.GET("/api/runs/{run_id}/chart", {
    params: { path: { run_id: runId }, query: { max_points: 1000, ...range } }, signal,
  });
  if (!result.response.ok || !result.data) throw errorFrom(result, "Run chart");
  if (result.data.run_id !== runId || result.data.points.some((point) => point.run_id !== runId)) throw new BacktestReviewRequestError("Chart identity differs from the selected run.");
  return result.data;
}
export async function loadRunTrades(signal: AbortSignal, runId: string, offset = 0) {
  const result = await client.GET("/api/runs/{run_id}/trades", {
    params: { path: { run_id: runId }, query: { limit: 50, offset } }, signal,
  });
  if (!result.response.ok || !result.data) throw errorFrom(result, "Run trades");
  if (result.data.run_id !== runId) throw new BacktestReviewRequestError("Trade identity differs from the selected run.");
  return result.data;
}

export type ObservationTarget = { runId: string } | { experimentId: string; executionId: string; runId?: string };
export type RunObservationCreate = components["schemas"]["RunObservationCreate"];
export type RunObservationsResponse = components["schemas"]["RunObservationsResponse"];

export async function loadRunObservations(signal: AbortSignal, target: ObservationTarget, offset = 0) {
  const result = "executionId" in target
    ? await client.GET("/api/named-experiments/{experiment_id}/executions/{execution_id}/observations", {
      params: { path: { experiment_id: target.experimentId, execution_id: target.executionId }, query: { limit: 20, offset } }, signal,
    })
    : await client.GET("/api/runs/{run_id}/observations", {
      params: { path: { run_id: target.runId }, query: { limit: 20, offset } }, signal,
    });
  if (!result.response.ok || !result.data) throw errorFrom(result, "Human observations");
  const command = result.data.execution;
  if (("executionId" in target && (command.execution_id !== target.executionId || command.experiment_id !== target.experimentId))
      || (target.runId !== undefined && command.run_id !== target.runId)) throw new BacktestReviewRequestError("Observation command identity differs from the selected execution/run. Reopen the exact execution.");
  return result.data;
}

export async function createRunObservation(signal: AbortSignal, target: ObservationTarget, body: RunObservationCreate) {
  const result = "executionId" in target
    ? await client.POST("/api/named-experiments/{experiment_id}/executions/{execution_id}/observations", {
      params: { path: { experiment_id: target.experimentId, execution_id: target.executionId } }, body, signal,
    })
    : await client.POST("/api/runs/{run_id}/observations", { params: { path: { run_id: target.runId } }, body, signal });
  if (!result.response.ok || !result.data) throw errorFrom(result, "Human observation");
  return result.data;
}
