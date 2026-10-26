import type { NextConfig } from "next";

const origin = new URL(process.env.TRADER_CONSOLE_API_ORIGIN ?? "http://127.0.0.1:8001");
if (!['http:', 'https:'].includes(origin.protocol) || origin.username || origin.password ||
    origin.pathname !== '/' || origin.search || origin.hash) {
  throw new Error('TRADER_CONSOLE_API_ORIGIN must be an HTTP(S) origin without credentials or a path');
}

const config: NextConfig = {
  poweredByHeader: false,
  // Source verification can use the API’s sixty-second workflow budget.
  experimental: { proxyTimeout: 70_000 },
  async rewrites() {
    return [
      "/api/context",
      "/api/authentication",
      "/api/hypothesis-briefs",
      "/api/hypothesis-briefs/:brief_id",
      "/api/strategy-candidates",
      "/api/strategy-candidates/implementations",
      "/api/strategy-candidates/comparisons",
      "/api/strategy-candidates/comparisons/:comparison_id",
      "/api/strategy-candidates/:candidate_id",
      "/api/strategy-candidates/:candidate_id/protocol-proposals",
      "/api/strategy-candidates/:candidate_id/executions",
      "/api/strategy-candidates/:candidate_id/executions/:job_id",
      "/api/protocol-proposals/:proposal_id",
      "/api/protocol-proposals/:proposal_id/decisions",
      "/api/market-data/datasets",
      "/api/market-data/bars",
      "/api/market-data/evidence",
      "/api/market-data/snapshots",
      "/api/market-data/qualifications",
      "/api/market-data/qualifications/:qualification_id",
      "/api/market-data/qualifications/:qualification_id/status",
      "/api/data-scopes",
      "/api/data-scopes/:saved_scope_id",
      "/api/data-scopes/:saved_scope_id/revalidate",
      "/api/data-scope-comparisons",
      "/api/named-experiments",
      "/api/named-experiments/:experiment_id",
      "/api/experiments",
      "/api/experiments/:experiment_id/runs",
      "/api/experiments/:experiment_id/comparison-views",
      "/api/experiments/:experiment_id/comparison-views/:view_id",
      "/api/experiments/:experiment_id/comparison-views/preview",
      "/api/agent-sessions/:session_id",
      "/api/agent-sessions/:session_id/commands",
      "/api/backtests/catalogue",
      "/api/backtests/maintained-implementations",
      "/api/backtests/maintained-implementations/:kind/:profile_id/admissions",
      "/api/backtests/implementation-admissions/:admission_id",
      "/api/backtests/preflight",
      "/api/backtests/definitions",
      "/api/backtests/definitions/:definition_id",
      "/api/backtests/definitions/:definition_id/revisions",
      "/api/backtests/executions",
      "/api/backtests/executions/:execution_id",
      "/api/paper/runtime",
      "/api/paper/commands",
      "/api/paper/commands/:command_id",
      "/api/named-experiments/:experiment_id/executions/:execution_id/observations",
      "/api/runs/:run_id/observations",
      "/api/runs/:run_id",
      "/api/runs/:run_id/comparison-evidence",
      "/api/runs/:run_id/chart",
      "/api/runs/:run_id/trades",
      "/api/runs/:run_id/risk-decisions",
      "/api/runs/:run_id/decision-basis",
      "/api/runs/:run_id/next-decisions",
      "/api/runs/:run_id/next-decisions/:decision_id",
      "/health/live",
      "/health/ready",
      "/health/workflows",
    ].map((path) => ({
      source: path,
      destination: `${origin.origin}${path}`,
    }));
  },
};
export default config;
