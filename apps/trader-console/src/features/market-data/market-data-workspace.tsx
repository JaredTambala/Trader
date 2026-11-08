"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { compareSavedDataScopes, datasetKey, loadMarketBars, loadMarketDataEvidence, loadMarketDatasets, loadSavedDataScopes, type BarPoint, type BarsResponse, type DataScopeComparisonResponse, type MarketDataDiscovery, type MarketDataset, type MarketDataEvidenceResponse, type SavedDataScope } from "./client";
import { DatasetInventory } from "./dataset-inventory";
import { MarketChart } from "./chart";
import { DataQualificationPanel } from "./qualification-panel";
import { ConsoleShell } from "../shell/console-shell";
import { JourneyDialog } from "../shell/journey-dialog";
import { IdentityInspector } from "../shell/identity-inspector";
import styles from "./market-data-workspace.module.css";

const REQUEST_TIMEOUT = 10_000;

type Range = { start: string; end: string };
type RequestState = "idle" | "loading" | "ready" | "error";

function formatInputDate(value: string | null | undefined) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.valueOf())) return "";
  return date.toISOString().slice(0, 16);
}

function inputToIso(value: string) {
  if (!value) return undefined;
  const date = new Date(`${value}:00Z`);
  return Number.isNaN(date.valueOf()) ? undefined : date.toISOString();
}

function formatUtc(value: string) {
  return new Date(value).toISOString().replace("T", " ").replace(".000Z", " UTC");
}

function formatNumber(value: number | null | undefined) {
  return value == null ? "—" : value.toLocaleString("en-US", { maximumFractionDigits: 6 });
}

function errorMessage(error: unknown, resource: string) {
  if (error instanceof Error && error.name === "AbortError") return `${resource} request cancelled.`;
  if (error instanceof Error && error.message) return error.message;
  return `${resource} could not be loaded.`;
}

function sourceLabel(source: string | null | undefined) {
  return source || "Unspecified source";
}

function describeDataset(dataset: MarketDataset) {
  return `${dataset.symbol} · ${dataset.timeframe} · ${sourceLabel(dataset.source)} · ${dataset.asset_class}`;
}

function datasetRange(dataset: MarketDataset): Range {
  return { start: formatInputDate(dataset.first_ts), end: formatInputDate(dataset.last_ts) };
}

function useDeadline() {
  return useCallback((signal: AbortSignal) => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT);
    const relay = () => controller.abort();
    signal.addEventListener("abort", relay, { once: true });
    return {
      signal: controller.signal,
      clear: () => {
        window.clearTimeout(timer);
        signal.removeEventListener("abort", relay);
      },
    };
  }, []);
}

export function MarketDataWorkspace() {
  const deadline = useDeadline();
  const [datasets, setDatasets] = useState<MarketDataset[]>([]);
  const [datasetPage, setDatasetPage] = useState<{ has_more: boolean; offset: number; total: number; limit: number } | null>(null);
  const [datasetState, setDatasetState] = useState<RequestState>("loading");
  const [datasetError, setDatasetError] = useState<string | null>(null);
  const [datasetRequest, setDatasetRequest] = useState({ offset: 0, append: false, nonce: 0 });
  const [responseDiscovery, setResponseDiscovery] = useState<MarketDataDiscovery | null>(null);
  const [selectionRevision, setSelectionRevision] = useState(0);
  const [scopeSymbols, setScopeSymbols] = useState<string[]>([]);
  const [selectedKey, setSelectedKey] = useState("");
  const selectedKeyRef = useRef("");
  const [draftRange, setDraftRange] = useState<Range>({ start: "", end: "" });
  const [appliedRange, setAppliedRange] = useState<Range>({ start: "", end: "" });
  const [rangeError, setRangeError] = useState<string | null>(null);
  const [bars, setBars] = useState<BarsResponse | null>(null);
  const [barsState, setBarsState] = useState<RequestState>("idle");
  const [barsError, setBarsError] = useState<string | null>(null);
  const [barsOffset, setBarsOffset] = useState(0);
  const [barsRevision, setBarsRevision] = useState(0);
  const [savedScopes, setSavedScopes] = useState<SavedDataScope[]>([]);
  const [savedScopeOffset, setSavedScopeOffset] = useState(0);
  const [savedScopePage, setSavedScopePage] = useState<{ has_more: boolean; offset: number; limit: number; total: number } | null>(null);
  const [savedScopeState, setSavedScopeState] = useState<RequestState>("loading");
  const [savedScopeError, setSavedScopeError] = useState<string | null>(null);
  const [evidence, setEvidence] = useState<MarketDataEvidenceResponse | null>(null);
  const [evidenceState, setEvidenceState] = useState<RequestState>("idle");
  const [evidenceError, setEvidenceError] = useState<string | null>(null);
  const [comparisonScopeIds, setComparisonScopeIds] = useState<string[]>([]);
  const [comparison, setComparison] = useState<DataScopeComparisonResponse | null>(null);
  const [comparisonState, setComparisonState] = useState<RequestState>("idle");
  const [comparisonError, setComparisonError] = useState<string | null>(null);
  const [qualificationOpen, setQualificationOpen] = useState(() => {
    if (typeof window === "undefined") return false;
    const params = new URLSearchParams(window.location.search);
    return params.has("qualification_id") || params.has("saved_scope_id");
  });

  useEffect(() => {
    const source = new AbortController();
    const timed = deadline(source.signal);
    async function requestDatasets() {
      setDatasetState("loading");
      setDatasetError(null);
      try {
        const response = await loadMarketDatasets(timed.signal, datasetRequest.offset);
        setDatasets((previous) => datasetRequest.append ? [...previous, ...response.items] : [...response.items]);
        setDatasetPage(response.page);
        setResponseDiscovery(response.discovery ?? null);
        if (!selectedKeyRef.current && response.items[0]) {
          const firstKey = datasetKey(response.items[0]);
          selectedKeyRef.current = firstKey;
          setSelectedKey(firstKey);
          const range = datasetRange(response.items[0]);
          setDraftRange(range);
          setAppliedRange(range);
        }
        setDatasetState("ready");
      } catch (error: unknown) {
        if (error instanceof DOMException && error.name === "AbortError") return;
        setDatasetState("error");
        setDatasetError(errorMessage(error, "Market datasets"));
      } finally {
        timed.clear();
      }
    }
    void requestDatasets();
    return () => {
      source.abort();
      timed.clear();
    };
  }, [deadline, datasetRequest]);

  useEffect(() => {
    const source = new AbortController();
    async function requestSavedScopes() {
      setSavedScopeState("loading");
      setSavedScopeError(null);
      try {
        const response = await loadSavedDataScopes(source.signal, savedScopeOffset);
        setSavedScopes((previous) => savedScopeOffset === 0 ? response.items : [...previous, ...response.items.filter((item) => !previous.some((existing) => existing.saved_scope_id === item.saved_scope_id))]);
        setSavedScopePage(response.page);
        setComparisonScopeIds((previous) => {
          if (savedScopeOffset > 0) return previous;
          const available = new Set(response.items.map((item) => item.saved_scope_id));
          const retained = previous.filter((id) => available.has(id));
          return retained.length > 0 ? retained : response.items.slice(0, 2).map((item) => item.saved_scope_id);
        });
        setSavedScopeState("ready");
      } catch (error: unknown) {
        if (error instanceof DOMException && error.name === "AbortError") return;
        setSavedScopeState("error");
        setSavedScopeError(errorMessage(error, "Saved data scopes"));
      }
    }
    void requestSavedScopes();
    return () => source.abort();
  }, [savedScopeOffset]);

  const selectedDataset = useMemo(
    () => datasets.find((dataset) => datasetKey(dataset) === selectedKey) ?? null,
    [datasets, selectedKey],
  );

  useEffect(() => {
    if (!selectedDataset) return;
    const dataset = selectedDataset;
    const source = new AbortController();
    const timed = deadline(source.signal);
    async function requestBars() {
      setBarsState("loading");
      setBarsError(null);
      try {
        const response = await loadMarketBars(timed.signal, {
          asset_class: dataset.asset_class,
          symbol: dataset.symbol,
          timeframe: dataset.timeframe,
          source: dataset.source ?? undefined,
          start: inputToIso(appliedRange.start),
          end: inputToIso(appliedRange.end),
          offset: barsOffset,
        });
        setBars(response);
        setBarsState("ready");
      } catch (error: unknown) {
        if (error instanceof DOMException && error.name === "AbortError") return;
        setBarsState("error");
        setBarsError(errorMessage(error, "Market bars"));
      } finally {
        timed.clear();
      }
    }
    void requestBars();
    return () => {
      source.abort();
      timed.clear();
    };
  }, [appliedRange, barsOffset, barsRevision, deadline, selectedDataset]);

  useEffect(() => {
    if (!selectedDataset || !appliedRange.start || !appliedRange.end) return;
    const dataset = selectedDataset;
    const source = new AbortController();
    const timed = deadline(source.signal);
    async function requestEvidence() {
      setEvidenceState("loading");
      setEvidenceError(null);
      try {
        const response = await loadMarketDataEvidence(timed.signal, {
          asset_class: dataset.asset_class,
          symbols: [dataset.symbol],
          timeframe: dataset.timeframe,
          interval: dataset.timeframe,
          bar_type: "trade_bar",
          provider: dataset.source ?? undefined,
          source_policy: dataset.source ?? undefined,
          start: inputToIso(appliedRange.start) ?? appliedRange.start,
          end: inputToIso(appliedRange.end) ?? appliedRange.end,
        });
        setEvidence(response);
        setEvidenceState("ready");
      } catch (error: unknown) {
        if (error instanceof DOMException && error.name === "AbortError") return;
        setEvidenceState("error");
        setEvidenceError(errorMessage(error, "Market data evidence"));
      } finally {
        timed.clear();
      }
    }
    void requestEvidence();
    return () => {
      source.abort();
      timed.clear();
    };
  }, [appliedRange, deadline, selectedDataset]);

  const selectDataset = (key: string) => {
    const dataset = datasets.find((candidate) => datasetKey(candidate) === key);
    if (!dataset) return;
    const sameCohort = scopeSymbols.includes(dataset.symbol) && dataset.asset_class === selectedDataset?.asset_class && dataset.timeframe === selectedDataset.timeframe && dataset.source === selectedDataset.source;
    if (!sameCohort) setScopeSymbols([]);
    selectedKeyRef.current = key;
    setSelectedKey(key);
    if (!sameCohort) {
      const range = datasetRange(dataset);
      setDraftRange(range);
      setAppliedRange(range);
    }
    setBarsOffset(0);
  };

  const exploreSelection = (cohort: MarketDataset[], start: string, end: string) => {
    const first = cohort[0];
    if (!first) return;
    const key = datasetKey(first);
    selectedKeyRef.current = key;
    setSelectedKey(key);
    setScopeSymbols(cohort.map((item) => item.symbol));
    setSelectionRevision((value) => value + 1);
    const range = { start: formatInputDate(start), end: formatInputDate(end) };
    setDraftRange(range);
    setAppliedRange(range);
    setBarsOffset(0);
    setRangeError(null);
    // Explicit exploration starts a new selection; an old receipt must not restore over it.
    const url = new URL(window.location.href);
    url.searchParams.delete("qualification_id");
    url.searchParams.delete("saved_scope_id");
    window.history.replaceState(null, "", url);
  };

  const applyRange = () => {
    if (draftRange.start && draftRange.end && draftRange.end < draftRange.start) {
      setRangeError("The UTC end must not precede the UTC start.");
      return;
    }
    setRangeError(null);
    setBarsOffset(0);
    setAppliedRange(draftRange);
  };

  const choosePreset = (days: number | null) => {
    setRangeError(null);
    if (days === null) {
      const empty = { start: "", end: "" };
      setDraftRange(empty);
      setAppliedRange(empty);
      setBarsOffset(0);
      return;
    }
    const anchor = selectedDataset?.last_ts ? new Date(selectedDataset.last_ts) : new Date();
    const start = new Date(anchor.valueOf() - days * 86_400_000);
    const nextRange = { start: formatInputDate(start.toISOString()), end: formatInputDate(anchor.toISOString()) };
    setDraftRange(nextRange);
    setAppliedRange(nextRange);
    setBarsOffset(0);
  };

  const retainSavedScope = useCallback((saved: SavedDataScope) => {
    setSavedScopes((previous) => [saved, ...previous.filter((item) => item.saved_scope_id !== saved.saved_scope_id)]);
  }, []);

  const toggleComparisonScope = (id: string) => {
    setComparisonScopeIds((previous) => previous.includes(id) ? previous.filter((item) => item !== id) : [...previous, id]);
    setComparison(null);
    setComparisonError(null);
  };

  const compareScopes = async () => {
    if (comparisonScopeIds.length < 2) {
      setComparisonError("Select at least two saved scopes to compare.");
      return;
    }
    const source = new AbortController();
    setComparisonState("loading");
    setComparisonError(null);
    try {
      const result = await compareSavedDataScopes(source.signal, {
        saved_scope_ids: comparisonScopeIds,
        comparison_dimensions: ["source", "window"],
      });
      setComparison(result);
      setComparisonState("ready");
    } catch (error: unknown) {
      setComparisonState("error");
      setComparisonError(errorMessage(error, "Data scope comparison"));
    } finally {
      source.abort();
    }
  };

  const refreshBars = () => setBarsRevision((revision) => revision + 1);
  const hasMoreDatasets = datasetPage?.has_more ?? false;
  const hasMoreBars = bars?.page.has_more ?? false;
  const sample = bars?.items.slice(0, 25) ?? [];
  const loading = datasetState === "loading" || barsState === "loading";

  return (
    <ConsoleShell>
    <div className={styles.shell}>
      <main className={styles.main}>
        <div className={styles.heading}>
          <div><p className={styles.eyebrow}>DATA WORKSPACE</p><h1>Market data</h1><p className={styles.subtitle}>Explore stocks and crypto in OHLCV format with a full candlestick and volume view.</p></div>
          <button className={styles.button} type="button" onClick={refreshBars} disabled={loading || !selectedDataset}>{barsState === "loading" ? "Loading…" : "Refresh"}<span aria-hidden="true">↻</span></button>
        </div>

        <section className={styles.controls} aria-labelledby="controls-heading">
          <div className={styles.sectionHeading}><div><p className={styles.eyebrow}>QUERY</p><h2 id="controls-heading">Available data</h2></div><span className={styles.utc}>All times UTC</span></div>
          <p className={styles.status}>Find symbols in the inventory, select a shared timeframe and source, then explore and qualify your window.</p>
          {datasetState === "loading" && <p role="status">Discovering available datasets…</p>}
          {datasetState === "error" && <div className={styles.errorBox} role="alert"><p>{datasetError}</p><button className={styles.secondaryButton} type="button" onClick={() => setDatasetRequest({ offset: 0, append: false, nonce: Date.now() })}>Retry datasets</button></div>}
          {datasetState === "ready" && datasets.length === 0 && <p className={styles.empty}>No market datasets are available in this database.</p>}
          {datasetState === "ready" && responseDiscovery && <div className={styles.datasetCapability} role="status">
            <strong>Catalogue: {responseDiscovery.catalogue_completeness}</strong>
            <span>Freshness: {responseDiscovery.catalogue_freshness}</span>
            <span>Discovery: {responseDiscovery.can_discover ? "available" : "unavailable"}</span>
            <span>Loading: {responseDiscovery.load_capability === "load_capable" ? "capable" : responseDiscovery.load_capability.replace("_", " ")}</span>
            <small>{responseDiscovery.reason}</small>
          </div>}
          {datasets.length > 0 && <>
            <DatasetInventory datasets={datasets} complete={!datasetPage?.has_more && datasetState === "ready"} onExplore={exploreSelection} />
            {hasMoreDatasets && <button className={styles.textButton} type="button" onClick={() => setDatasetRequest({ offset: datasets.length, append: true, nonce: Date.now() })} disabled={datasetState === "loading"}>Load more datasets</button>}
            <h3>Preview and research window</h3>
            {scopeSymbols.length > 0 && <p className={styles.status}>Scope selection: {scopeSymbols.join(", ")} · {selectedDataset?.timeframe}. The chart previews {selectedDataset?.symbol}; qualification receives all selected symbols.</p>}
            <label className={styles.field}><span>Dataset</span><select aria-label="Market dataset" value={selectedKey} onChange={(event) => selectDataset(event.target.value)}>{datasets.map((dataset) => <option value={datasetKey(dataset)} key={datasetKey(dataset)}>{describeDataset(dataset)}</option>)}</select></label>
            {selectedDataset && <div className={styles.datasetMeta}><span><strong>{selectedDataset.symbol}</strong> / {selectedDataset.timeframe}</span><span>{sourceLabel(selectedDataset.source)}</span><span>{selectedDataset.bar_count.toLocaleString("en-US")} bars available</span></div>}
            <div className={styles.rangeRow}>
              <label className={styles.field}><span>From (UTC)</span><input aria-label="From UTC" type="datetime-local" value={draftRange.start} onChange={(event) => { setDraftRange((range) => ({ ...range, start: event.target.value })); }} /></label>
              <label className={styles.field}><span>To (UTC)</span><input aria-label="To UTC" type="datetime-local" value={draftRange.end} onChange={(event) => { setDraftRange((range) => ({ ...range, end: event.target.value })); }} /></label>
              <button className={styles.secondaryButton} type="button" onClick={applyRange}>Apply range</button>
            </div>
            <div className={styles.presetRow} aria-label="Range presets"><span>Quick range</span><button type="button" onClick={() => choosePreset(null)}>All available</button><button type="button" onClick={() => choosePreset(1)}>1 day</button><button type="button" onClick={() => choosePreset(5)}>5 days</button><button type="button" onClick={() => choosePreset(30)}>30 days</button></div>
            {rangeError && <p className={styles.fieldError} role="alert">{rangeError}</p>}
          </>}
        </section>

        <section className={styles.evidencePanel} aria-labelledby="evidence-heading">
          <div className={styles.sectionHeading}><div><p className={styles.eyebrow}>QUALIFICATION</p><h2 id="evidence-heading">Data evidence</h2></div>{evidence && <span className={styles.evidenceState}>{evidence.state}</span>}</div>
          {evidenceState === "loading" && <p role="status">Resolving manifest and quality evidence…</p>}
          {evidenceState === "error" && <p className={styles.fieldError} role="alert">{evidenceError}</p>}
          {evidenceState === "ready" && evidence && <>
            <p className={styles.evidenceReason}>{evidence.evidence_reason}</p>
            <div className={styles.evidenceMeta}>
              <span><strong>Provider</strong> {evidence.provider ?? "Unspecified"}</span>
              <span><strong>Source policy</strong> {evidence.source_policy ?? "Unspecified"}</span>
              <span><strong>Manifest</strong> {evidence.manifest ? "Recorded" : "Unavailable"}</span>
              <span><strong>Quality</strong> {evidence.quality ? "Recorded" : "Unavailable"}</span>
            </div>
            <IdentityInspector entries={[{ label: "Manifest artifact", value: evidence.manifest?.artifact_id ?? "" }, { label: "Quality artifact", value: evidence.quality?.artifact_id ?? "" }]} />
            {Object.keys(evidence.coverage ?? {}).length > 0 && <pre className={styles.evidenceCode}>{JSON.stringify(evidence.coverage ?? {}, null, 2)}</pre>}
            {(evidence.warnings ?? []).length > 0 && <div className={styles.evidenceWarnings} role="status"><strong>Warnings</strong><ul>{(evidence.warnings ?? []).map((warning) => <li key={warning}>{warning}</li>)}</ul></div>}
            {(evidence.provenance ?? []).length > 0 && <p className={styles.provenance}>Provenance: {(evidence.provenance ?? []).join(" · ")}</p>}
          </>}
        </section>

        {(datasetState !== "loading" || datasets.length > 0) && <>
          <section className={styles.controls} aria-labelledby="scope-action-heading">
            <div className={styles.sectionHeading}>
              <div><p className={styles.eyebrow}>NEXT STEP</p><h2 id="scope-action-heading">Qualify a research scope</h2></div>
            </div>
            <p className={styles.status}>Keep this page for exploration. Open the qualification wizard when you are ready to preserve an exact window or reopen one you saved earlier.</p>
            <button className={styles.button} type="button" onClick={() => setQualificationOpen(true)}>Open qualification wizard</button>
          </section>
          <JourneyDialog
            open={qualificationOpen}
            title="Qualify or reopen a data scope"
            description="Your chart selection stays anchored behind this wizard. Qualification preserves the exact symbols, source and UTC window for downstream experiments."
            onClose={() => setQualificationOpen(false)}
          >
            <DataQualificationPanel
              key={JSON.stringify([selectionRevision, selectedKey, scopeSymbols, appliedRange])}
              initialSymbols={scopeSymbols.length ? scopeSymbols : undefined}
              datasets={datasets}
              discoveryComplete={!datasetPage?.has_more && datasetState === "ready"}
              dataset={selectedDataset}
              provider={responseDiscovery?.provider ?? selectedDataset?.source ?? ""}
              start={inputToIso(appliedRange.start) ?? selectedDataset?.first_ts ?? ""}
              end={inputToIso(appliedRange.end) ?? selectedDataset?.last_ts ?? ""}
              savedScopes={savedScopes}
              onSaved={retainSavedScope}
            />
          </JourneyDialog>
        </>}
        {savedScopeState === "error" && <p role="alert" className={styles.fieldError}>{savedScopeError}</p>}
        {savedScopePage?.has_more && <button className={styles.secondaryButton} type="button" disabled={savedScopeState === "loading"} onClick={() => setSavedScopeOffset(savedScopePage.offset + savedScopePage.limit)}>Load more saved scopes</button>}

        <section className={styles.controls} aria-labelledby="comparison-heading">
          <div className={styles.sectionHeading}><div><p className={styles.eyebrow}>ALTERNATIVES</p><h2 id="comparison-heading">Compare saved data scopes</h2></div><span className={styles.utc}>No preferred source</span></div>
          <p className={styles.status}>Select two or more exact scopes. Each source, window, quality report, and provenance trail remains separate.</p>
          {savedScopes.length < 2 && <p className={styles.empty}>Save at least two exact scopes to compare alternatives.</p>}
          {savedScopes.length >= 2 && <>
            <fieldset className={styles.scopeChoices}>
              <legend className={styles.srOnly}>Saved scopes to compare</legend>
              {savedScopes.map((scope) => <label className={styles.scopeChoice} key={scope.saved_scope_id}><input type="checkbox" checked={comparisonScopeIds.includes(scope.saved_scope_id)} onChange={() => toggleComparisonScope(scope.saved_scope_id)} /><span><strong>{scope.name}</strong><small>{scope.source_policy.provider} · {scope.timeframe} · {scope.evidence_status}</small></span></label>)}
            </fieldset>
            <button className={styles.secondaryButton} type="button" onClick={() => void compareScopes()} disabled={comparisonState === "loading" || comparisonScopeIds.length < 2}>{comparisonState === "loading" ? "Comparing…" : "Compare selected scopes"}</button>
          </>}
          {comparisonError && <p className={styles.fieldError} role="alert">{comparisonError}</p>}
          {comparisonState === "ready" && comparison && <div className={styles.comparisonResult} role="status">
            <p><strong>Comparison state:</strong> {comparison.state} · {comparison.comparable_pair_count} comparable pair(s) · {comparison.excluded_pair_count} excluded pair(s)</p>
            <div className={styles.comparisonAlternatives}>{comparison.alternatives.map((alternative) => <article key={alternative.scope.saved_scope_id}><h3>{alternative.scope.name}</h3><p>{alternative.evidence.state}: {alternative.evidence.evidence_reason}</p><p className={styles.provenance}>Provider {alternative.scope.source_policy.provider} · {alternative.scope.source_policy.source ?? "unspecified source"} · {alternative.scope.start} → {alternative.scope.end}</p>{alternative.exclusion_reasons.length > 0 && <ul>{alternative.exclusion_reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>}</article>)}</div>
            {comparison.pairs.map((pair) => <article className={styles.comparisonPair} key={`${pair.left_scope_id}-${pair.right_scope_id}`}><strong>{pair.eligible ? "Comparable alternatives" : "Excluded comparison"}</strong>{pair.exclusion_reasons.length > 0 && <ul>{pair.exclusion_reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>}{pair.eligible && <pre className={styles.evidenceCode}>{JSON.stringify(pair.differences, null, 2)}</pre>}</article>)}
          </div>}
        </section>

        <section className={styles.chartPanel} aria-labelledby="chart-heading">
          <div className={styles.sectionHeading}><div><p className={styles.eyebrow}>PRICE + VOLUME</p><h2 id="chart-heading">{selectedDataset ? `${selectedDataset.symbol} · ${selectedDataset.timeframe}` : "Market chart"}</h2></div>{bars && <span className={styles.resultCount}>{bars.page.total.toLocaleString("en-US")} matching bars</span>}</div>
          {barsState === "loading" && <div className={styles.loadingChart} role="status">Loading OHLCV bars…</div>}
          {barsState === "error" && <div className={styles.errorBox} role="alert"><p>{barsError}</p><button className={styles.secondaryButton} type="button" onClick={refreshBars}>Retry bars</button></div>}
          {barsState === "ready" && bars?.items.length === 0 && <p className={styles.empty}>No bars match this symbol and UTC range. Choose a wider range or another dataset.</p>}
          {barsState === "ready" && bars && bars.items.length > 0 && <MarketChart bars={bars.items} />}
          {barsState === "ready" && bars && <div className={styles.pagination}><span>{bars.items.length === 0 ? "0" : `${bars.page.offset + 1}–${bars.page.offset + bars.items.length}`} of {bars.page.total.toLocaleString("en-US")} bars loaded</span><div><button type="button" className={styles.secondaryButton} disabled={bars.page.offset === 0} onClick={() => setBarsOffset(Math.max(0, bars.page.offset - bars.page.limit))}>Previous window</button><button type="button" className={styles.secondaryButton} disabled={!hasMoreBars} onClick={() => setBarsOffset(bars.page.offset + bars.page.limit)}>Next window</button></div></div>}
          <p className={styles.chartHint}>Drag the lower navigator or scroll over the plot to pan and zoom. Candles use producer OHLC values; no trading signal is inferred.</p>
        </section>

        {barsState === "ready" && bars && bars.items.length > 0 && <section className={styles.tablePanel} aria-labelledby="sample-heading">
          <div className={styles.sectionHeading}><div><p className={styles.eyebrow}>SOURCE ROWS</p><h2 id="sample-heading">Loaded bar sample</h2></div><span className={styles.resultCount}>First {sample.length} rows in this window</span></div>
          <div className={styles.tableWrap}><table><caption className={styles.srOnly}>First loaded OHLCV rows for {selectedDataset?.symbol}</caption><thead><tr><th scope="col">Timestamp (UTC)</th><th scope="col">Open</th><th scope="col">High</th><th scope="col">Low</th><th scope="col">Close</th><th scope="col">Volume</th></tr></thead><tbody>{sample.map((bar: BarPoint) => <tr key={`${bar.ts}-${bar.symbol}`}><td>{formatUtc(bar.ts)}</td><td>{formatNumber(bar.open)}</td><td>{formatNumber(bar.high)}</td><td>{formatNumber(bar.low)}</td><td>{formatNumber(bar.close)}</td><td>{formatNumber(bar.volume)}</td></tr>)}</tbody></table></div>
        </section>}
        <p className={styles.status} role="status" aria-live="polite">{loading ? "Loading market data…" : barsState === "error" || datasetState === "error" ? "Market data needs attention. Retry the failed request." : selectedDataset ? `Showing ${selectedDataset.symbol} ${selectedDataset.timeframe} from the configured database.` : "Choose a dataset to begin."}</p>
      </main>
      <footer className={styles.footer}>Trader Console<span>Market data exploration</span></footer>
    </div>
    </ConsoleShell>
  );
}
