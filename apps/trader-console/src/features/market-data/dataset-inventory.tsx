"use client";

import { useState } from "react";
import { datasetKey, type MarketDataset } from "./client";
import styles from "./market-data-workspace.module.css";

type Props = {
  datasets: MarketDataset[];
  complete: boolean;
  onExplore: (datasets: MarketDataset[], start: string, end: string) => void;
};

const instrumentKey = (dataset: MarketDataset) => `${dataset.asset_class}:${dataset.symbol}`;
const seriesKey = (dataset: MarketDataset) => JSON.stringify([dataset.asset_class, dataset.timeframe, dataset.source]);
const utc = (value: string | null | undefined) => value && Number.isFinite(Date.parse(value)) ? new Date(value).toISOString().replace("T", " ").replace(/\.000Z$/, " UTC") : "Unknown";

/** Browse published metadata and hand an explicit common series to the existing preview. */
export function DatasetInventory({ datasets, complete, onExplore }: Props) {
  const [query, setQuery] = useState("");
  const [assetClass, setAssetClass] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [series, setSeries] = useState("");
  const [page, setPage] = useState(0);
  const instruments = [...new Set(datasets.map(instrumentKey))].sort();
  const terms = query.trim().toUpperCase().split(/[\s,\/]+/).filter(Boolean);
  const filtered = instruments.filter((key) => datasets.some((item) => instrumentKey(item) === key && (!assetClass || item.asset_class === assetClass) && (!terms.length || terms.some((term) => item.symbol.toUpperCase().includes(term)))));
  const selectedRows = datasets.filter((item) => selected.includes(instrumentKey(item)));
  // Match the full series identity; different providers or asset classes cannot form one scope.
  const sharedSeries = [...new Map(selectedRows.filter((item) => selected.every((key) => datasets.some((other) => instrumentKey(other) === key && seriesKey(other) === seriesKey(item)))).map((item) => [seriesKey(item), item])).values()];
  const activeSeries = sharedSeries.find((item) => seriesKey(item) === series) ?? (sharedSeries.length === 1 ? sharedSeries[0] : null);
  const cohort = activeSeries ? selectedRows.filter((item) => seriesKey(item) === seriesKey(activeSeries)) : [];
  const knownBounds = cohort.length > 0 && cohort.every((item) => item.first_ts && item.last_ts && Number.isFinite(Date.parse(item.first_ts)) && Number.isFinite(Date.parse(item.last_ts)));
  const start = knownBounds ? new Date(Math.max(...cohort.map((item) => Date.parse(item.first_ts!)))).toISOString() : "";
  const end = knownBounds ? new Date(Math.min(...cohort.map((item) => Date.parse(item.last_ts!)))).toISOString() : "";
  const overlap = Boolean(start && end && start < end);
  const visible = filtered.slice(page * 12, (page + 1) * 12);

  function toggle(key: string) {
    setSelected((previous) => previous.includes(key) ? previous.filter((item) => item !== key) : [...previous, key]);
    setSeries("");
  }

  return <div>
    <div className={styles.rangeRow}>
      <label className={styles.field}><span>Search symbols</span><input type="search" placeholder="SPY, QQQ…" value={query} onChange={(event) => { setQuery(event.target.value); setPage(0); }} /></label>
      <label className={styles.field}><span>Asset class</span><select value={assetClass} onChange={(event) => { setAssetClass(event.target.value); setPage(0); }}><option value="">All assets</option><option value="stock">Stocks</option><option value="crypto">Crypto</option></select></label>
    </div>
    <p className={styles.status}>{instruments.length} symbols in {datasets.length} loaded dataset slices. {complete ? "All inventory pages loaded." : "Inventory is incomplete. Load more datasets below to include them in search and selection."}</p>
    <p className={styles.status}>Coverage shows the first and last recorded timestamps. Gaps and session coverage are checked when you qualify the selected window.</p>
    <div className={styles.tableScroll}>
      <table className={styles.inventoryTable} aria-label="Available market data">
        <thead><tr><th scope="col">Symbol</th><th scope="col">Timeframe</th><th scope="col">Source</th><th scope="col">Coverage (UTC)</th><th scope="col">Bars</th></tr></thead>
        {visible.map((key) => {
          const rows = datasets.filter((item) => instrumentKey(item) === key);
          return <tbody key={key}>{rows.map((item, index) => <tr key={datasetKey(item)}>
            {index === 0 && <th scope="rowgroup" rowSpan={rows.length}><label className={styles.inventorySymbol}><input type="checkbox" aria-label={`Select ${item.symbol} (${item.asset_class})`} checked={selected.includes(key)} disabled={!selected.includes(key) && selected.length >= 20} onChange={() => toggle(key)} /><span>{item.symbol}<small>{item.asset_class}</small></span></label></th>}
            <td>{item.timeframe}</td><td>{item.source || "Unspecified source"}</td><td><span>From {utc(item.first_ts)}</span><br /><span>to {utc(item.last_ts)}</span></td><td>{item.bar_count.toLocaleString("en-US")}</td>
          </tr>)}</tbody>;
        })}
      </table>
    </div>
    {!filtered.length && <p className={styles.empty}>No symbols match the loaded inventory. Change your search{complete ? "." : " or load more datasets."}</p>}
    {filtered.length > 12 && <div className={styles.pagination}><span>Symbols {page * 12 + 1}–{Math.min((page + 1) * 12, filtered.length)} of {filtered.length}</span><div><button type="button" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous symbols</button><button type="button" disabled={(page + 1) * 12 >= filtered.length} onClick={() => setPage(page + 1)}>Next symbols</button></div></div>}
    {selected.length > 0 && <div className={styles.inventorySelection}>
      <h3>Selected symbols ({selected.length}/20)</h3>
      <div className={styles.presetRow}>{selected.map((key) => <button type="button" key={key} aria-label={`Remove ${key.split(":")[1]}`} onClick={() => toggle(key)}>{key.split(":")[1]} ×</button>)}<button type="button" onClick={() => { setSelected([]); setSeries(""); }}>Clear selection</button></div>
      {sharedSeries.length > 0 ? <label className={styles.field}><span>Shared timeframe and source</span><select value={activeSeries ? seriesKey(activeSeries) : ""} onChange={(event) => setSeries(event.target.value)}><option value="">Choose a shared series</option>{sharedSeries.map((item) => <option key={seriesKey(item)} value={seriesKey(item)}>{item.timeframe} · {item.source || "Unspecified source"} · {item.asset_class}</option>)}</select></label> : <p role="status">No shared timeframe and source in the loaded inventory. Select symbols with a matching series.</p>}
      {activeSeries && <p role="status">{!knownBounds ? "Coverage bounds are unknown for part of this selection." : overlap ? `Overlapping coverage: ${utc(start)} → ${utc(end)}` : "These symbols have no overlapping date window."}</p>}
      <p className={styles.status}>Explore the common window, adjust the dates below, then check and save the dataset. Multi-symbol qualification requires one retained capture covering the selection.</p>
      <button className={styles.button} type="button" disabled={!overlap} onClick={() => onExplore(cohort, start, end)}>Explore selected data</button>
    </div>}
  </div>;
}
