export type WorkspaceStage = "data" | "build" | "run" | "review" | "compare";

/**
 * The identifiers that let the Console move between panes without losing the
 * current work. These are the existing URL identifiers; the shell does not
 * fetch or reinterpret their domain records.
 */
export type WorkspaceContext = {
  savedScopeId: string | null;
  experimentId: string | null;
  executionId: string | null;
  runId: string | null;
  comparisonViewId: string | null;
  stage: WorkspaceStage;
};

const CONTEXT_KEYS = [
  ["savedScopeId", "saved_scope_id"],
  ["experimentId", "experiment_id"],
  ["executionId", "execution_id"],
  ["runId", "run_id"],
  ["comparisonViewId", "view_id"],
] as const;

function value(params: URLSearchParams, key: string): string | null {
  const candidate = params.get(key)?.trim();
  return candidate ? candidate : null;
}

export function stageForPathname(pathname: string): WorkspaceStage {
  if (pathname === "/data" || pathname.startsWith("/data/")) return "data";
  if (pathname === "/comparisons" || pathname.startsWith("/comparisons/")) return "compare";
  if (pathname === "/backtests" || pathname.startsWith("/backtests/")) {
    return pathname.startsWith("/backtests/new") ? "build" : "review";
  }
  if (pathname === "/experiments" || pathname.startsWith("/experiments/")) return "build";
  return "data";
}

export function parseWorkspaceContext(search: string, pathname: string): WorkspaceContext {
  const params = new URLSearchParams(search);
  const executionId = value(params, "execution_id");
  return {
    savedScopeId: value(params, "saved_scope_id"),
    experimentId: value(params, "experiment_id"),
    executionId,
    runId: value(params, "run_id"),
    comparisonViewId: value(params, "view_id"),
    stage: stageForPathname(pathname) === "build" && executionId ? "run" : stageForPathname(pathname),
  };
}

/** Return only context parameters understood by the existing Console routes. */
export function contextSearch(context: WorkspaceContext): string {
  const params = new URLSearchParams();
  for (const [property, key] of CONTEXT_KEYS) {
    const current = context[property];
    if (current) params.set(key, current);
  }
  const query = params.toString();
  return query ? `?${query}` : "";
}

export function hasContext(context: WorkspaceContext): boolean {
  return CONTEXT_KEYS.some(([property]) => Boolean(context[property]));
}
