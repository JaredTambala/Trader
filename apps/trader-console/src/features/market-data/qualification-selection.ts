import type { FrozenEquitySnapshot, MarketDataset } from "./client";

export type QualificationSource = { key: string; label: string; provider: string; source: string | null; snapshot: FrozenEquitySnapshot | null; start: string; end: string };

/** Resolve one exact source without combining distinct captures or dataset slices. */
export function qualificationSources(snapshots: FrozenEquitySnapshot[], datasets: MarketDataset[], symbols: string[], assetClass: "stock" | "crypto", timeframe: string): QualificationSource[] {
  if (!symbols.length) return [];
  const captures = assetClass === "stock" ? snapshots.filter((item) => item.timeframe === timeframe && symbols.every((symbol) => item.symbols.includes(symbol))).map((item) => ({
    key: `capture:${item.snapshot_id}`, label: `${String(item.source.provider ?? "Unknown provider")} / ${String(item.source.feed ?? "Unspecified feed")} · ${item.start} → ${item.end} · ${item.row_count.toLocaleString("en-US")} retained rows · ${item.snapshot_id}`,
    provider: typeof item.source.provider === "string" ? item.source.provider : "", source: typeof item.source.provider === "string" ? item.source.provider : null,
    snapshot: item, start: item.start, end: item.end,
  })) : [];
  if (symbols.length !== 1) return captures;
  return [...captures, ...datasets.filter((item) => item.asset_class === assetClass && item.symbol === symbols[0] && item.timeframe === timeframe).map((item) => ({ key: `dataset:${item.asset_class}:${item.symbol}:${item.timeframe}:${item.source ?? ""}`, label: `${item.source ?? "Unspecified source"} · ${item.first_ts} → ${item.last_ts}`, provider: item.source ?? "", source: item.source ?? null, snapshot: null, start: item.first_ts ?? "", end: item.last_ts ?? "" }))];
}

/** Count possible weekday sessions conservatively before optional bounded study assessment. */
export function possibleSymbolSessions(start: string, end: string, symbols: number): number {
  const from = new Date(start); const to = new Date(end);
  if (!Number.isFinite(from.valueOf()) || !Number.isFinite(to.valueOf()) || from >= to) return 0;
  let days = 0;
  for (let day = Date.UTC(from.getUTCFullYear(), from.getUTCMonth(), from.getUTCDate()); day < to.valueOf(); day += 86_400_000) {
    const weekday = new Date(day).getUTCDay();
    if (weekday !== 0 && weekday !== 6) days++;
  }
  return days * symbols;
}
