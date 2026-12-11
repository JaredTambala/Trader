export const WORKSPACES = [
  { key: "data", href: "/data", label: "Data" },
  { key: "signals", href: "/signals", label: "Signal research" },
  { key: "allocation", href: "/allocation", label: "Capital allocation" },
  { key: "composition", href: "/backtests/new", label: "Strategy composition" },
  { key: "backtesting", href: "/backtests", label: "Backtesting" },
  { key: "comparison", href: "/comparisons", label: "Compare" },
  { key: "library", href: "/library", label: "Library" },
] as const;

export type Workspace = typeof WORKSPACES[number]["key"];

/** URL selection only. Scoped service reads resolve names, digests and command authority. */
export type WorkspaceContext = {
  conversationId: string | null;
  definitionId: string | null;
  savedScopeId: string | null;
  experimentId: string | null;
  executionId: string | null;
  runId: string | null;
  comparisonViewId: string | null;
};

const CONTEXT_KEYS = [
  ["conversationId", "conversation_id"],
  ["definitionId", "definition_id"],
  ["savedScopeId", "saved_scope_id"],
  ["experimentId", "experiment_id"],
  ["executionId", "execution_id"],
  ["runId", "run_id"],
  ["comparisonViewId", "view_id"],
] as const;

function value(params: URLSearchParams, key: string): string | null {
  const candidates = params.getAll(key);
  // Ambiguous selection must not silently target the first of two different records.
  if (candidates.length !== 1) return null;
  const candidate = candidates[0]!.trim();
  return candidate && candidate.length <= 256 && !/[\u0000-\u001f\u007f]/.test(candidate) ? candidate : null;
}

/** Each route has one workspace; submitting a run does not create a second navigation entry. */
export function workspaceForPathname(pathname: string): Workspace | null {
  if (pathname === "/experiments" || pathname.startsWith("/experiments/")) return "composition";
  return WORKSPACES.find(({ href }) => pathname === href || pathname.startsWith(`${href}/`))?.key ?? null;
}

export function parseWorkspaceContext(search: string): WorkspaceContext {
  const params = new URLSearchParams(search);
  return Object.fromEntries(CONTEXT_KEYS.map(([property, key]) => [property, value(params, key)])) as WorkspaceContext;
}

/** Carry canonical selection across workspaces without copying names, authority or local filters. */
export function contextSearch(context: Partial<WorkspaceContext>): string {
  const params = new URLSearchParams();
  for (const [property, key] of CONTEXT_KEYS) {
    const current = context[property];
    if (current) params.set(key, current);
  }
  const query = params.toString();
  return query ? `?${query}` : "";
}

export function workspaceHref(workspace: Workspace, context: Partial<WorkspaceContext>): string {
  return `${WORKSPACES.find(({ key }) => key === workspace)!.href}${contextSearch(context)}`;
}

export function hasContext(context: WorkspaceContext): boolean {
  return CONTEXT_KEYS.some(([property]) => Boolean(context[property]));
}

/** A study handoff identifies the specific human decision as well as its signal revision. */
export function studyHandoffHref(definitionId: string, receiptId: string): string {
  return `/library?${new URLSearchParams({ definition_id: definitionId, adoption: receiptId })}`;
}
