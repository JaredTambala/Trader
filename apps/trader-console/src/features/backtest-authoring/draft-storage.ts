import type { Draft } from "./backtest-authoring-workspace";

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function lineage(value: unknown): boolean {
  return value === null || (record(value) && ["profile_id", "implementation_version_id", "source_hash", "implementation_validation_id"].every((key) => typeof value[key] === "string") && record(value.validation_report));
}

function validDraft(value: unknown): value is Draft {
  if (!record(value) || !record(value.data_scope) || typeof value.data_scope.saved_scope_id !== "string" || typeof value.data_scope.fingerprint !== "string") return false;
  if (!["display_name", "strategy_profile_id", "strategy_catalogue_version", "risk_profile_id", "risk_catalogue_version", "symbols", "timeframe", "start", "end"].every((key) => typeof value[key] === "string")) return false;
  if (!["stock", "crypto"].includes(String(value.asset_class)) || !["buy_hold", "none"].includes(String(value.benchmark_id)) || typeof value.initial_cash !== "number" || !Number.isFinite(value.initial_cash)) return false;
  if (!record(value.strategy_parameters) || !record(value.risk_parameters) || !lineage(value.strategy_implementation_lineage) || !lineage(value.risk_implementation_lineage)) return false;
  const positions = value.initial_positions;
  if (!Array.isArray(positions) || !positions.every((position) => record(position) && typeof position.symbol === "string" && typeof position.qty === "number" && Number.isFinite(position.qty) && (position.avg_price == null || typeof position.avg_price === "number" && Number.isFinite(position.avg_price)))) return false;
  const assumptions = value.assumptions;
  if (!record(assumptions) || assumptions.fill_model !== "full_fill" || assumptions.latency_ms !== 0 || !["allow_latest_prior_bar", "allow_price_carry_forward"].every((key) => typeof assumptions[key] === "boolean") || !["fee_fixed_per_order", "fee_bps", "fee_minimum", "slippage_bps"].every((key) => typeof assumptions[key] === "number" && Number.isFinite(assumptions[key]))) return false;
  const limits = value.resource_limits;
  return record(limits) && ["max_cycles", "max_bars", "timeout_seconds"].every((key) => typeof limits[key] === "number" && Number.isFinite(limits[key]));
}

export function draftStorageKey(principal: string, scope: string, experimentId: string, savedScopeId: string | null) {
  return `trader-console:run-draft:v1:${JSON.stringify([principal, scope, experimentId || "standalone", experimentId ? null : savedScopeId])}`;
}

export type PendingSubmission = { definitionId: string; key: string; revision?: number };
export type DraftReferences = { pendingSubmission?: PendingSubmission | null; definitionId?: string; definitionRevision?: number; sourceExecutionId?: string };

export function readDraft(key: string): DraftReferences & { draft: Draft | null; notice: string } {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return { draft: null, notice: "" };
    const stored: unknown = JSON.parse(raw);
    if (!record(stored) || stored.version !== 1 || !validDraft(stored.draft)) {
      localStorage.removeItem(key);
      return { draft: null, notice: "The saved setup was incompatible or malformed and has been reset. Configure it again before preflight." };
    }
    const pending = stored.pendingSubmission;
    const pendingSubmission = record(pending) && typeof pending.definitionId === "string" && typeof pending.key === "string" ? { definitionId: pending.definitionId, key: pending.key, revision: typeof pending.revision === "number" && Number.isInteger(pending.revision) && pending.revision > 0 ? pending.revision : undefined } : undefined;
    return { draft: stored.draft, pendingSubmission, definitionId: typeof stored.definitionId === "string" ? stored.definitionId : undefined, definitionRevision: typeof stored.definitionRevision === "number" && Number.isInteger(stored.definitionRevision) && stored.definitionRevision > 0 ? stored.definitionRevision : undefined, sourceExecutionId: typeof stored.sourceExecutionId === "string" ? stored.sourceExecutionId : undefined, notice: "Restored your unsubmitted setup. Run fresh preflight before saving or submitting." };
  } catch {
    return { draft: null, notice: "Browser draft storage is unavailable or unreadable. Configure this setup again; it cannot be resumed here." };
  }
}

export function writeDraft(key: string, draft: Draft, references: DraftReferences = {}) {
  try {
    localStorage.setItem(key, JSON.stringify({ version: 1, draft, ...references }));
    return true;
  } catch { return false; }
}
