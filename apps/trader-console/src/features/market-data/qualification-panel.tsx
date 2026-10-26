"use client";

import { WorkflowGate } from "../connection/workflow-gate";

import { useEffect, useRef, useState } from "react";
import { loadFrozenSnapshots, loadQualification, loadSavedDataScope, qualifyData, type DataQualificationRequest, type DataQualificationResponse, type FrozenEquitySnapshot, type FrozenEquitySnapshotsResponse, type MarketDataset, type SavedDataScope } from "./client";
import styles from "./market-data-workspace.module.css";

type Props = { dataset: MarketDataset | null; provider: string; start: string; end: string; savedScopes: SavedDataScope[]; onSaved: (scope: SavedDataScope) => void };
type JsonRecord = Record<string, unknown>;
const record = (value: unknown): JsonRecord => value !== null && typeof value === "object" && !Array.isArray(value) ? value as JsonRecord : {};
const records = (value: unknown): JsonRecord[] => Array.isArray(value) ? value.map(record) : [];
const display = (value: unknown): string => value == null ? "Not assessed" : typeof value === "object" ? JSON.stringify(value) : String(value);
const inputDate = (value: string) => value ? new Date(value).toISOString().slice(0, 23) : "";
const utcDate = (value: string) => value ? new Date(`${value}Z`).toISOString() : "";
const scopeDescription = (scope: SavedDataScope) => `${scope.name} · ${scope.symbols.join(", ")} · ${scope.timeframe} · ${scope.source_policy.provider} / ${scope.source_policy.source ?? "Unspecified source"} · ${scope.start} → ${scope.end} · ${scope.evidence_status}`;
const suggestedName = (symbols: string[], timeframe: string, start: string, end: string) => {
  if (!symbols.length || !timeframe || !start || !end) return "Research data scope";
  const cohort = symbols.length <= 3 ? symbols.join(", ") : `${symbols.length} symbols`;
  return `${cohort} · ${timeframe} · ${start.slice(0, 10)} to ${end.slice(0, 10)}`;
};
const message = (error: unknown) => error instanceof Error ? error.message : "Qualification request failed. Retry the same selection.";

function SourceSummary({ source, calendar, actions }: { source: JsonRecord; calendar?: string | null; actions?: string | null }) {
  const facts: [string, unknown][] = [
    ["Provider", source.provider], ["Feed", source.feed], ["Adjustment", source.adjustment],
    ["Endpoint", source.endpoint], ["Security identities", Array.isArray(source.security_ids) ? source.security_ids.map((entry: unknown) => Array.isArray(entry) ? entry.join(": ") : display(entry)).join("; ") : source.security_ids],
    ["Timestamp convention", source.timestamp_convention], ["Identity observed at", source.identity_observed_at],
    ["Symbol mapping as of", source.symbol_mapping_asof], ["Calendar", calendar],
    ["Corporate actions", actions ?? source.corporate_action_policy],
  ];
  return <dl className={styles.qualificationFacts}>{facts.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{display(value)}</dd></div>)}</dl>;
}

function QualitySummary({ receipt }: { receipt: DataQualificationResponse }) {
  const [sessionOffset, setSessionOffset] = useState(0);
  const quality = record(receipt.quality);
  const summaries = records(quality.symbols_detail);
  const coverage = record(quality.equity_session_coverage);
  const calendarCoverage = quality.coverage_basis === "retained_regular_session_calendar" || coverage.coverage_basis === "retained_regular_session_calendar";
  const coverageSessions = records(coverage.sessions);
  const [showCadence, setShowCadence] = useState(false);
  const coverageCounts: Record<string, number> = {};
  coverageSessions.forEach((session) => Object.entries(record(session.counts)).forEach(([name, count]) => {
    if (typeof count === "number") coverageCounts[name] = (coverageCounts[name] ?? 0) + count;
  }));
  const assessment = record(record(receipt.equity_quality).assessment);
  const sessions = records(assessment.sessions);
  const excluded = sessions.filter((session) => session.research_sample_eligible === false);
  const decisionExcluded = sessions.filter((session) => record(session.decision).new_trade_data_eligible === false);
  const counts: Record<string, number> = {};
  sessions.forEach((session) => Object.entries(record(session.counts)).forEach(([key, value]) => {
    if (typeof value === "number") counts[key] = (counts[key] ?? 0) + value;
  }));
  const reasons: Record<string, number> = {};
  excluded.forEach((session) => {
    if (Array.isArray(session.research_exclusions)) session.research_exclusions.forEach((reason) => {
      if (typeof reason === "string") reasons[reason] = (reasons[reason] ?? 0) + 1;
    });
  });
  return <>
    <h3>Coverage and quality</h3>
    {calendarCoverage && <p>Coverage uses the retained regular-session calendar. Exchange closures are excluded from expected observations; actual missing intervals remain findings.</p>}
    {calendarCoverage && <p>Calendar: {display(coverage.calendar_id ?? quality.calendar_id)} · {coverageSessions.length} symbol sessions intersect this UTC window · outside-session observations: {display(coverage.outside_session_observations ?? quality.outside_session_observations)}.</p>}
    {calendarCoverage && Object.keys(coverageCounts).length > 0 && <dl className={styles.qualificationFacts}>{Object.entries(coverageCounts).map(([name, count]) => <div key={name}><dt>Session {name.replaceAll("_", " ")}</dt><dd>{count}</dd></div>)}</dl>}
    {summaries.length > 0 ? <div className={styles.tableWrap}><table><caption>{calendarCoverage ? "Regular-session coverage by symbol; expected observations exclude exchange closures." : "Stored observations by symbol; missing counts follow the producer’s stated interval model."}</caption><thead><tr><th>Symbol</th><th>Observed bars</th><th>Expected bars</th><th>Missing bars</th><th>Gaps</th><th>Zero activity</th><th>Producer action</th></tr></thead><tbody>{summaries.map((row, index) => <tr key={`${row.symbol}-${index}`}><td>{display(row.symbol)}</td><td>{display(row.bar_count)}</td><td>{display(row.expected_bar_count)}</td><td>{display(row.missing_bar_count)}</td><td>{display(row.missing_gap_count)}</td><td>{display(row.zero_activity_bars)}</td><td>{display(row.action).replaceAll("_", " ")}</td></tr>)}</tbody></table></div> : <p>Per-symbol coverage is not published in this receipt. Inspect the retained evidence details below.</p>}
    {sessions.length > 0 && <>
      <p>{sessions.length} symbol sessions assessed · {excluded.length} excluded from the research sample. Decision readiness and whole-session eligibility are separate checks.</p>
      <p>{decisionExcluded.length} symbol sessions excluded at the declared decision time. Defect totals below count affected minute intervals.</p>
      {Array.isArray(assessment.unscoped_findings) && <p>Unscoped findings: {assessment.unscoped_findings.length}.</p>}
      {Array.isArray(assessment.outside_session_observations) && <p>Outside-session observations: {assessment.outside_session_observations.length}.</p>}
      <dl className={styles.qualificationFacts}>{Object.entries(counts).map(([name, count]) => <div key={name}><dt>{name.replaceAll("_", " ")}</dt><dd>{count}</dd></div>)}</dl>
      {Object.keys(reasons).length > 0 && <ul aria-label="Session exclusion reasons">{Object.entries(reasons).map(([reason, count]) => <li key={reason}>{reason.replaceAll("_", " ")}: {count} symbol sessions</li>)}</ul>}
      <details><summary>Session coverage and exclusion decisions ({sessions.length})</summary><div className={styles.tableWrap}><table><thead><tr><th>Symbol</th><th>Session</th><th>Observed / expected minutes</th><th>Research exclusions</th><th>Decision exclusions</th></tr></thead><tbody>{sessions.slice(sessionOffset, sessionOffset + 50).map((session, index) => <tr key={index}><td>{display(session.symbol)}</td><td>{display(session.session_date)}</td><td>{display(session.observed_minutes)} / {display(session.expected_minutes)}</td><td>{Array.isArray(session.research_exclusions) ? session.research_exclusions.join(", ") || "None reported" : "Not assessed"}</td><td>{Array.isArray(record(session.decision).exclusions) ? (record(session.decision).exclusions as unknown[]).join(", ") || "None reported" : "Not assessed"}</td></tr>)}</tbody></table></div><div className={styles.pagination}><span>Symbol sessions {sessionOffset + 1}–{Math.min(sessionOffset + 50, sessions.length)} of {sessions.length}</span><div><button type="button" className={styles.secondaryButton} disabled={sessionOffset === 0} onClick={() => setSessionOffset((offset) => Math.max(0, offset - 50))}>Previous sessions</button><button type="button" className={styles.secondaryButton} disabled={sessionOffset + 50 >= sessions.length} onClick={() => setSessionOffset((offset) => offset + 50)}>Next sessions</button></div></div></details>
    </>}
    {coverageSessions.length > 0 && <details><summary>Calendar session coverage ({coverageSessions.length})</summary><div className={styles.tableWrap}><table><thead><tr><th>Symbol</th><th>Session</th><th>Observed / expected minutes</th><th>Missing bars</th><th>Coverage exclusions</th></tr></thead><tbody>{coverageSessions.slice(sessionOffset, sessionOffset + 50).map((session, index) => <tr key={index}><td>{display(session.symbol)}</td><td>{display(session.session_date)}</td><td>{display(session.observed_minutes)} / {display(session.expected_minutes)}</td><td>{display(session.missing_bar_count)}</td><td>{Array.isArray(session.exclusions) ? session.exclusions.join(", ") || "None reported" : "Not assessed"}</td></tr>)}</tbody></table></div><div className={styles.pagination}><span>Symbol sessions {sessionOffset + 1}–{Math.min(sessionOffset + 50, coverageSessions.length)} of {coverageSessions.length}</span><div><button type="button" className={styles.secondaryButton} disabled={sessionOffset === 0} onClick={() => setSessionOffset((offset) => Math.max(0, offset - 50))}>Previous coverage sessions</button><button type="button" className={styles.secondaryButton} disabled={sessionOffset + 50 >= coverageSessions.length} onClick={() => setSessionOffset((offset) => offset + 50)}>Next coverage sessions</button></div></div></details>}
    {!receipt.policy && <p>{calendarCoverage ? "Regular-session coverage was assessed. " : "Generic stored-data checks only. "}Research-sample eligibility and decision-time readiness were not requested.</p>}
    {quality.continuous_quality_report != null && <details onToggle={(event) => setShowCadence(event.currentTarget.open)}><summary>Continuous-cadence diagnostics (includes market closures)</summary><p>These original fixed-interval diagnostics do not replace the retained-calendar coverage above.</p>{showCadence && <pre className={styles.evidenceCode}>{JSON.stringify(quality.continuous_quality_report, null, 2)}</pre>}</details>}
    {receipt.policy && <p>Requested equity policy: decision {receipt.policy.decision_clock} America/New_York; trailing history {receipt.policy.history_minutes} minutes; maximum age {receipt.policy.maximum_age_seconds} seconds; normal sessions {receipt.policy.normal_sessions_only ? "required" : "not required"}; positive volume {receipt.policy.require_positive_volume ? "required" : "not required"}.</p>}
  </>;
}

export function DataQualificationPanel({ dataset, provider, start, end, savedScopes, onSaved }: Props) {
  const [scopeSearch, setScopeSearch] = useState("");
  const [mode, setMode] = useState<"stored" | "snapshot">("stored");
  const [snapshots, setSnapshots] = useState<FrozenEquitySnapshot[]>([]);
  const [snapshotPage, setSnapshotPage] = useState<FrozenEquitySnapshotsResponse | null>(null);
  const [snapshotRequest, setSnapshotRequest] = useState({ offset: 0, attempt: 0 });
  const [snapshotLoading, setSnapshotLoading] = useState(true);
  const [snapshotError, setSnapshotError] = useState<string | null>(null);
  const [snapshotId, setSnapshotId] = useState("");
  const [symbols, setSymbols] = useState<string[]>([]);
  const [windowStart, setWindowStart] = useState("");
  const [windowEnd, setWindowEnd] = useState("");
  const [customName, setCustomName] = useState<string | null>(null);
  const [usePolicy, setUsePolicy] = useState(false);
  const [decisionClock, setDecisionClock] = useState("11:30");
  const [history, setHistory] = useState(60);
  const [maximumAge, setMaximumAge] = useState(60);
  const [normalSessions, setNormalSessions] = useState(true);
  const [positiveVolume, setPositiveVolume] = useState(true);
  const [receipt, setReceipt] = useState<DataQualificationResponse | null>(null);
  const [showReports, setShowReports] = useState(false);
  const [legacyScope, setLegacyScope] = useState<SavedDataScope | null>(null);
  const [busy, setBusy] = useState(false);
  const [reopenTarget, setReopenTarget] = useState<{ id: string; qualificationId: boolean } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const operation = useRef<AbortController | null>(null);
  const pending = useRef<DataQualificationRequest | null>(null);
  const onSavedRef = useRef(onSaved);
  useEffect(() => { onSavedRef.current = onSaved; }, [onSaved]);
  const snapshot = snapshots.find((item) => item.snapshot_id === snapshotId);
  const name = customName ?? (mode === "snapshot"
    ? suggestedName(symbols, snapshot?.timeframe ?? "", windowStart, windowEnd)
    : suggestedName(dataset ? [dataset.symbol] : [], dataset?.timeframe ?? "", start, end));

  const invalidate = () => {
    const url = new URL(window.location.href);
    url.searchParams.delete("qualification_id");
    url.searchParams.delete("saved_scope_id");
    window.history.replaceState(null, "", url);
    operation.current?.abort();
    operation.current = null;
    pending.current = null;
    setReopenTarget(null);
    setReceipt(null);
    setShowReports(false);
    setLegacyScope(null);
    setBusy(false);
    setError(null);
    setNotice("Selection changed. Qualify this exact selection before using its handoff.");
  };

  useEffect(() => {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 10_000);
    loadFrozenSnapshots(controller.signal, snapshotRequest.offset).then((response) => {
      if (controller.signal.aborted) return;
      setSnapshots((previous) => snapshotRequest.offset ? [...previous, ...response.items] : response.items);
      setSnapshotPage(response);
      setSnapshotError(null);
      setSnapshotLoading(false);
    }).catch((failure: unknown) => {
      setSnapshotError(controller.signal.aborted ? "Snapshot discovery timed out or was cancelled. Retry discovery." : message(failure));
      setSnapshotLoading(false);
    }).finally(() => window.clearTimeout(timeout));
    return () => { controller.abort(); window.clearTimeout(timeout); };
  }, [snapshotRequest]);

  const acceptReceipt = (response: DataQualificationResponse) => {
    setReceipt(response);
    setLegacyScope(null);
    onSavedRef.current(response.saved_scope);
    setNotice(`${response.idempotent_replay ? "Recovered retained" : "Saved exact"} qualification · ${response.status}.`);
    const url = new URL(window.location.href);
    url.searchParams.delete("saved_scope_id");
    url.searchParams.set("qualification_id", response.qualification_id);
    window.history.replaceState(null, "", url);
  };

  const reopen = async (id: string, qualificationId = false) => {
    if (!id) return;
    setReopenTarget({ id, qualificationId });
    pending.current = null;
    operation.current?.abort();
    const controller = new AbortController();
    operation.current = controller;
    setReceipt(null);
    setShowReports(false);
    setLegacyScope(null);
    setBusy(true);
    setError(null);
    setNotice(null);
    const timeout = window.setTimeout(() => controller.abort(), 120_000);
    const requestSignal = () => AbortSignal.any([controller.signal, AbortSignal.timeout(60_000)]);
    try {
      const listed = qualificationId ? null : savedScopes.find((scope) => scope.saved_scope_id === id);
      const saved = qualificationId || listed?.qualification_id ? null : await loadSavedDataScope(requestSignal(), id);
      if (saved && saved.saved_scope_id !== id) throw new Error("Reopened scope identity does not match the selected saved scope. Retry the retained selection.");
      const receiptId = qualificationId ? id : listed?.qualification_id ?? saved?.qualification_id;
      if (receiptId) {
        const response = await loadQualification(requestSignal(), receiptId);
        if (response.qualification_id !== receiptId || (!qualificationId && response.saved_scope.saved_scope_id !== id)) throw new Error("Reopened qualification does not match the selected saved scope. Retry the retained selection.");
        if (!controller.signal.aborted) acceptReceipt(response);
      } else if (saved && !controller.signal.aborted) {
        setLegacyScope(saved);
        const url = new URL(window.location.href);
        url.searchParams.delete("qualification_id");
        url.searchParams.set("saved_scope_id", saved.saved_scope_id);
        window.history.replaceState(null, "", url);
        onSavedRef.current(saved);
        setNotice(`Reopened exact scope (${saved.evidence_status}). This scope has no qualification receipt.`);
      }
    } catch (failure: unknown) {
      if (operation.current === controller) setError(controller.signal.aborted ? "Reopening timed out. Retry reopening the retained qualification." : message(failure));
    } finally {
      window.clearTimeout(timeout);
      if (operation.current === controller) setBusy(false);
    }
  };
  const reopenRef = useRef(reopen);
  useEffect(() => {
    const query = new URLSearchParams(window.location.search);
    const id = query.get("qualification_id") ?? query.get("saved_scope_id");
    if (id) void reopenRef.current(id, query.has("qualification_id"));
    return () => operation.current?.abort();
  }, []);

  const submit = async () => {
    setReopenTarget(null);
    const selectedSymbols = mode === "snapshot" ? symbols : dataset ? [dataset.symbol] : [];
    const from = mode === "snapshot" ? utcDate(windowStart) : start;
    const to = mode === "snapshot" ? utcDate(windowEnd) : end;
    const selectedProvider = mode === "snapshot" ? snapshot?.source.provider : provider;
    if (!selectedSymbols.length || selectedSymbols.length > 20 || !from || !to || from >= to || typeof selectedProvider !== "string" || !selectedProvider || !name.trim()) {
      setError("Select 1–20 symbols, a named scope, a known provider and an increasing UTC window before qualification.");
      return;
    }
    if (mode === "snapshot" && !snapshot) { setError("Choose an available frozen snapshot."); return; }
    const body: DataQualificationRequest = pending.current ?? {
      name: name.trim(), asset_class: mode === "snapshot" ? "stock" : dataset!.asset_class,
      symbols: selectedSymbols, timeframe: mode === "snapshot" ? snapshot!.timeframe : dataset!.timeframe,
      start: from, end: to, provider: selectedProvider,
      source: mode === "snapshot" ? selectedProvider : dataset?.source ?? null,
      equity_snapshot_id: mode === "snapshot" ? snapshotId : null,
      equity_policy: mode === "snapshot" && usePolicy ? { decision_clock: decisionClock, history_minutes: history, maximum_age_seconds: maximumAge, normal_sessions_only: normalSessions, require_positive_volume: positiveVolume } : null,
      idempotency_key: crypto.randomUUID(),
    };
    pending.current = body;
    const controller = new AbortController();
    operation.current?.abort();
    operation.current = controller;
    setBusy(true); setError(null); setNotice(null); setReceipt(null); setLegacyScope(null);
    const timeout = window.setTimeout(() => controller.abort(), 120_000);
    try {
      const response = await qualifyData(controller.signal, body);
      if (!controller.signal.aborted) acceptReceipt(response);
    } catch (failure: unknown) {
      if (operation.current === controller) setError(controller.signal.aborted ? "Qualification timed out. The server may have retained the result. Retry the unchanged selection with the same request identity." : `${message(failure)} Retry uses the same request identity.`);
    } finally {
      window.clearTimeout(timeout);
      if (operation.current === controller) setBusy(false);
    }
  };
  const saved = receipt?.saved_scope ?? legacyScope;
  const source = record(saved?.source_policy.equity_source);
  const matchingScopes = savedScopes.filter((item) => scopeDescription(item).toLowerCase().includes(scopeSearch.trim().toLowerCase()));
  const visibleScopes = saved && !matchingScopes.some((item) => item.saved_scope_id === saved.saved_scope_id) ? [saved, ...matchingScopes] : matchingScopes;
  const canHandoff = saved?.evidence_status === "active" && (!receipt || receipt.status === "qualified");
  return <section className={styles.controls} aria-labelledby="qualification-heading">
    <div className={styles.sectionHeading}><div><p className={styles.eyebrow}>QUALIFY AND RETAIN</p><h2 id="qualification-heading">Qualify an exact data scope</h2></div><span className={styles.utc}>Uses existing data only</span></div>
    <p className={styles.status}>Qualification creates real Data evidence and saves its exact scope. The chart’s visible page does not limit the selected window. Qualification does not approve a strategy or prove trading fitness.</p>
    <div className={styles.rangeRow}>
      <label className={styles.field}><span>Data to qualify</span><select aria-label="Data to qualify" value={mode} onChange={(event) => { invalidate(); setMode(event.target.value as "stored" | "snapshot"); }}><option value="stored">Selected stored dataset</option><option value="snapshot">Frozen equity snapshot</option></select></label>
      <label className={styles.field}><span>Saved scope name</span><input value={name} maxLength={120} onChange={(event) => { invalidate(); setCustomName(event.target.value); }} /></label>
    </div>
    {mode === "stored" && <p>{dataset ? `${dataset.symbol} · ${dataset.timeframe} · ${provider || "Provider unavailable"} / ${dataset.source ?? "Unspecified source"} · ${start} → ${end}` : "Choose a stored dataset above."} Select and apply the full UTC window above before qualification. Stored dataset selection supports one symbol; use a frozen equity snapshot for an exact cohort of 1–20 symbols. Mixed sources and mixed timeframes cannot be combined into one scope.</p>}
    {mode === "snapshot" && <>
      {snapshotLoading && <p role="status">Discovering frozen snapshot metadata…</p>}
      {snapshotError && <p role="alert">{snapshotError} <button type="button" onClick={() => { setSnapshotLoading(true); setSnapshotRequest({ offset: 0, attempt: Date.now() }); }}>Retry snapshot discovery</button></p>}
      <label className={styles.field}><span>Frozen snapshot</span><select aria-label="Frozen snapshot" value={snapshotId} onChange={(event) => {
        invalidate(); setSnapshotId(event.target.value);
        const next = snapshots.find((item) => item.snapshot_id === event.target.value);
        setSymbols(next && next.symbols.length <= 20 ? [...next.symbols] : []);
        setWindowStart(next ? inputDate(next.start) : ""); setWindowEnd(next ? inputDate(next.end) : "");
      }}><option value="">Choose a frozen snapshot</option>{snapshots.map((item) => <option key={item.snapshot_id} value={item.snapshot_id}>{item.symbols.join(", ")} · {display(item.source.feed)} · {item.row_count} observations · {item.snapshot_id}</option>)}</select></label>
      {snapshotPage && <p>{snapshots.length} of {snapshotPage.total} captures discovered. Calendar {snapshotPage.calendar_status}: {snapshotPage.calendar_id ?? "not configured"}.</p>}
      {snapshotPage && snapshotPage.offset + snapshotPage.items.length < snapshotPage.total && <button className={styles.secondaryButton} type="button" disabled={snapshotLoading} onClick={() => { setSnapshotLoading(true); setSnapshotRequest({ offset: snapshotPage.offset + snapshotPage.items.length, attempt: 0 }); }}>Load more snapshots</button>}
      {!snapshotLoading && !snapshotError && snapshots.length === 0 && <p>No frozen equity snapshots are available. Stored dataset qualification remains available.</p>}
      {snapshot && <>
        <SourceSummary source={record(snapshot.source)} calendar={snapshotPage?.calendar_id} />
        <fieldset className={styles.scopeChoices}><legend>Exact cohort ({symbols.length} selected; maximum 20)</legend>{snapshot.symbols.map((symbol) => <label className={styles.scopeChoice} key={symbol}><input type="checkbox" checked={symbols.includes(symbol)} onChange={() => { invalidate(); setSymbols((previous) => previous.includes(symbol) ? previous.filter((item) => item !== symbol) : [...previous, symbol]); }} />{symbol}</label>)}</fieldset>
        <div className={styles.rangeRow}><label className={styles.field}><span>Qualification from UTC</span><input type="datetime-local" step="0.001" value={windowStart} onChange={(event) => { invalidate(); setWindowStart(event.target.value); }} /></label><label className={styles.field}><span>Qualification to UTC</span><input type="datetime-local" step="0.001" value={windowEnd} onChange={(event) => { invalidate(); setWindowEnd(event.target.value); }} /></label></div>
        <label className={styles.scopeChoice}><input type="checkbox" checked={usePolicy} onChange={(event) => { invalidate(); setUsePolicy(event.target.checked); }} />Add explicit equity session and decision-window eligibility checks</label>
        {usePolicy && <div className={styles.rangeRow}>
          <label className={styles.field}><span>Decision time (America/New_York)</span><input type="time" value={decisionClock} onChange={(event) => { invalidate(); setDecisionClock(event.target.value); }} /></label>
          <label className={styles.field}><span>Trailing history (minutes)</span><input type="number" min="1" max="390" value={history} onChange={(event) => { invalidate(); setHistory(Number(event.target.value)); }} /></label>
          <label className={styles.field}><span>Maximum observation age (seconds)</span><input type="number" min="0" max="86400" value={maximumAge} onChange={(event) => { invalidate(); setMaximumAge(Number(event.target.value)); }} /></label>
          <label><input type="checkbox" checked={normalSessions} onChange={(event) => { invalidate(); setNormalSessions(event.target.checked); }} />Require normal sessions</label>
          <label><input type="checkbox" checked={positiveVolume} onChange={(event) => { invalidate(); setPositiveVolume(event.target.checked); }} />Require positive volume</label>
        </div>}
      </>}
    </>}
    <WorkflowGate required={["data_qualification", "saved_scopes"]}><div className={styles.presetRow}>
      <button className={styles.secondaryButton} type="button" disabled={busy || (mode === "stored" ? !dataset : !snapshot)} onClick={() => void submit()}>{busy ? "Qualifying or reopening…" : error && !reopenTarget ? "Retry qualification" : "Qualify and save exact scope"}</button>
    </div>
    </WorkflowGate>
    <h3>Find and reopen a saved scope</h3>
    <p className={styles.status}>Search the loaded scopes by name, symbol, timeframe, source, UTC window or evidence status. Reopening restores the exact retained selection below; the chart continues to show the browsing dataset above.</p>
    <label className={styles.field}><span>Search saved scopes</span><input type="search" value={scopeSearch} onChange={(event) => setScopeSearch(event.target.value)} /></label>
    {savedScopes.length > 0 && matchingScopes.length === 0 && <p role="status">No loaded saved scopes match this search.</p>}
    <div className={styles.presetRow}>
      <label className={`${styles.field} ${styles.scopePicker}`}><span>Reopen saved scope</span><select aria-label="Reopen saved scope" value={saved?.saved_scope_id ?? ""} disabled={busy} onChange={(event) => void reopen(event.target.value)}><option value="">Choose a saved scope</option>{visibleScopes.map((item) => <option value={item.saved_scope_id} key={item.saved_scope_id}>{scopeDescription(item)}</option>)}</select></label>
      {receipt && <button className={styles.secondaryButton} type="button" disabled={busy} onClick={() => void reopen(receipt.qualification_id, true)}>Reopen and revalidate qualification</button>}
    </div>
    {busy && <p role="status">Verifying retained source capture and producing or revalidating exact evidence. Keep this selection unchanged to recover the same request if interrupted.</p>}
    {error && <p role="alert" className={styles.fieldError}>{error}</p>}
    {error && reopenTarget && <button className={styles.secondaryButton} type="button" disabled={busy} onClick={() => void reopen(reopenTarget.id, reopenTarget.qualificationId)}>Retry reopening retained scope</button>}
    {notice && <p role="status">{notice}</p>}
    {saved && <article className={styles.qualificationReceipt} aria-label="Retained qualification">
      <h3>{saved.name} · {receipt?.status ?? saved.evidence_status}</h3>
      <p><strong>Exact retained scope:</strong> {saved.symbols.join(", ")} · {saved.asset_class} · {saved.timeframe} · {saved.start} → {saved.end}</p>
      <p>{saved.evidence_reason}</p>
      <p><strong>Retained source:</strong> {saved.source_policy.provider} / {saved.source_policy.source ?? "Unspecified source"}; fallback {saved.source_policy.allow_fallback ? "allowed" : "disabled"}.</p>
      <p className={styles.provenance}>Saved scope {saved.saved_scope_id} · fingerprint {saved.fingerprint}</p>
      <p className={styles.status}>The retained scope above is the handoff selection. The chart remains a separate paged browsing view.</p>
      <SourceSummary source={{ provider: saved.source_policy.provider, ...source }} calendar={saved.source_policy.calendar_id} actions={saved.source_policy.corporate_actions_status} />
      {receipt && <>
        <QualitySummary key={receipt.qualification_id} receipt={receipt} />
        {(receipt.warnings ?? []).length > 0 && <div className={styles.evidenceWarnings}><strong>Warnings</strong><ul>{(receipt.warnings ?? []).map((item) => <li key={item}>{item}</li>)}</ul></div>}
        {(receipt.limitations ?? []).length > 0 && <div className={styles.evidenceWarnings}><strong>Limitations</strong><ul>{(receipt.limitations ?? []).map((item) => <li key={item}>{item}</li>)}</ul></div>}
        <a href={`/data?qualification_id=${encodeURIComponent(receipt.qualification_id)}`}>Reopen this qualification</a>
        <details onToggle={(event) => setShowReports(event.currentTarget.open)}><summary>Retained evidence identity and full producer reports</summary><p>Manifest {saved.manifest_artifact_id} · quality {saved.quality_artifact_id}</p>{showReports && <pre className={styles.evidenceCode}>{JSON.stringify({ manifest: receipt.manifest, quality: receipt.quality, equity_quality: receipt.equity_quality }, null, 2)}</pre>}</details>
      </>}
      {canHandoff ? <a className={styles.button} href={`/backtests/new?saved_scope_id=${encodeURIComponent(saved.saved_scope_id)}`}>Use in experiment</a> : <p>Backtest handoff blocked: qualification is {receipt?.status ?? saved.evidence_status}. Review the evidence and qualify a valid selection.</p>}
      <p className={styles.status}>Backtest authoring also requires independent implementation lineage and a passing preflight. Data qualification supplies the data scope only.</p>
    </article>}
  </section>;
}
