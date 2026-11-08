"use client";

import { WorkflowGate } from "../connection/workflow-gate";

import { useEffect, useRef, useState } from "react";
import { loadFrozenSnapshots, loadQualificationStatus, loadQualificationJobs, qualificationRecoveryKey, loadQualification, loadSavedDataScope, qualifyData, type DataQualificationJob, type DataQualificationRequest, type DataQualificationResponse, type FrozenEquitySnapshot, type FrozenEquitySnapshotsResponse, type MarketDataset, type SavedDataScope } from "./client";
import { qualificationSources, possibleSymbolSessions } from "./qualification-selection";
import styles from "./market-data-workspace.module.css";
import { IdentityInspector } from "../shell/identity-inspector";

type Props = { initialSymbols?: string[]; dataset: MarketDataset | null; datasets?: MarketDataset[]; discoveryComplete?: boolean; provider: string; start: string; end: string; savedScopes: SavedDataScope[]; onSaved: (scope: SavedDataScope) => void };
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

function validPending(value: unknown): value is DataQualificationRequest {
  const body = record(value);
  return ["name", "timeframe", "provider", "idempotency_key", "start", "end"].every((key) => typeof body[key] === "string") && ["stock", "crypto"].includes(String(body.asset_class)) && Array.isArray(body.symbols) && body.symbols.length > 0 && body.symbols.length <= 20 && body.symbols.every((item) => typeof item === "string") && (body.source == null || typeof body.source === "string") && (body.equity_snapshot_id == null || typeof body.equity_snapshot_id === "string") && (body.equity_policy == null || validPendingPolicy(body.equity_policy)) && typeof body.accept_extended_hours === "boolean";
}

function validPendingPolicy(value: unknown): boolean {
  const policy = record(value);
  return typeof policy.decision_clock === "string" && ["history_minutes", "maximum_age_seconds"].every((key) => typeof policy[key] === "number" && Number.isFinite(policy[key])) && ["normal_sessions_only", "require_positive_volume"].every((key) => typeof policy[key] === "boolean");
}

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

export function DataQualificationPanel({ initialSymbols, dataset, datasets, discoveryComplete = true, provider, start, end, savedScopes, onSaved }: Props) {
  const [scopeSearch, setScopeSearch] = useState("");
  const [assetClass, setAssetClass] = useState<"stock" | "crypto">(dataset?.asset_class ?? "stock");
  const [timeframe, setTimeframe] = useState(dataset?.timeframe ?? "1Min");
  const [snapshots, setSnapshots] = useState<FrozenEquitySnapshot[]>([]);
  const [snapshotPage, setSnapshotPage] = useState<FrozenEquitySnapshotsResponse | null>(null);
  const [snapshotRequest, setSnapshotRequest] = useState({ offset: 0, attempt: 0 });
  const [snapshotLoading, setSnapshotLoading] = useState(true);
  const [snapshotError, setSnapshotError] = useState<string | null>(null);
  const [snapshotId, setSnapshotId] = useState("");
  const [symbols, setSymbols] = useState<string[]>(initialSymbols ?? (dataset ? [dataset.symbol] : []));
  const [windowStart, setWindowStart] = useState(inputDate(start));
  const [windowEnd, setWindowEnd] = useState(inputDate(end));
  const [customName, setCustomName] = useState<string | null>(null);
  const [acceptExtendedHours, setAcceptExtendedHours] = useState(false);
  const [usePolicy, setUsePolicy] = useState(false);
  const [decisionClock, setDecisionClock] = useState("11:30");
  const [history, setHistory] = useState(60);
  const [maximumAge, setMaximumAge] = useState(60);
  const [normalSessions, setNormalSessions] = useState(true);
  const [positiveVolume, setPositiveVolume] = useState(true);
  const [receipt, setReceipt] = useState<DataQualificationResponse | null>(null);
  const [showReports, setShowReports] = useState(false);
  const [legacyScope, setLegacyScope] = useState<SavedDataScope | null>(null);
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [job, setJob] = useState<DataQualificationJob | null>(null);
  const [jobs, setJobs] = useState<DataQualificationJob[]>([]);
  const [jobsTotal, setJobsTotal] = useState(0);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [recoverable, setRecoverable] = useState(false);
  const recoveryKey = useRef<string | null>(null);
  const pollTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [busy, setBusy] = useState(false);
  const [reopenTarget, setReopenTarget] = useState<{ id: string; qualificationId: boolean } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const operation = useRef<AbortController | null>(null);
  const pending = useRef<DataQualificationRequest | null>(null);
  const onSavedRef = useRef(onSaved);
  useEffect(() => { onSavedRef.current = onSaved; }, [onSaved]);
  const availableDatasets = datasets ?? (dataset ? [dataset] : []);
  const availableSymbols = [...new Set([...availableDatasets.filter((item) => item.asset_class === assetClass).map((item) => item.symbol), ...(assetClass === "stock" ? snapshots.flatMap((item) => item.symbols) : [])])].sort();
  const timeframes = [...new Set([...availableDatasets.filter((item) => item.asset_class === assetClass).map((item) => item.timeframe), ...(assetClass === "stock" ? snapshots.map((item) => item.timeframe) : [])])];
  const inventorySelection = !receipt && !legacyScope && !reopenTarget && !activeJobId && initialSymbols && dataset && assetClass === dataset.asset_class && timeframe === dataset.timeframe && symbols.length === initialSymbols.length && symbols.every((symbol) => initialSymbols.includes(symbol));
  const sources = qualificationSources(snapshots, availableDatasets, symbols, assetClass, timeframe).filter((item) => !inventorySelection || item.source === (dataset.source ?? null));
  const discoveryReady = (sources.some((item) => item.snapshot) || discoveryComplete) && (assetClass === "crypto" || (!snapshotLoading && !snapshotError && (!snapshotPage || snapshots.length >= snapshotPage.total)));
  const from = utcDate(windowStart); const to = utcDate(windowEnd);
  const available = sources.filter((item) => from && to && Date.parse(from) >= Date.parse(item.start) && Date.parse(to) <= Date.parse(item.end));
  const compatible = available.some((item) => item.snapshot) ? available.filter((item) => item.snapshot) : available;
  const selectedSource = sources.find((item) => item.key === snapshotId) ?? (discoveryReady && compatible.length === 1 ? compatible[0] : undefined);
  const snapshot = selectedSource?.snapshot;
  const studySessions = possibleSymbolSessions(from, to, symbols.length);
  const selectionProblem = !symbols.length || symbols.length > 20 ? "Select 1–20 symbols." : !from || !to || from >= to ? "Choose an increasing UTC window." : !discoveryReady ? "Finish source discovery before resolving the exact selection." : !sources.length ? "No single retained source supports these symbols and timeframe. Mixed sources and timeframes cannot be combined." : !compatible.length ? "Requested dates are unavailable in a single retained source. Review available dates below; the selection will not be shortened." : !selectedSource ? "Multiple compatible retained captures exist. Choose the source explicitly." : Date.parse(from) < Date.parse(selectedSource.start) || Date.parse(to) > Date.parse(selectedSource.end) ? "Requested dates exceed the chosen source availability." : (!selectedSource.provider && !provider) ? "The retained source has no known provider. Choose a source with declared identity." : null;
  const name = customName ?? suggestedName(symbols, timeframe, windowStart, windowEnd);

  const invalidate = () => {
    const url = new URL(window.location.href);
    url.searchParams.delete("qualification_id");
    url.searchParams.delete("saved_scope_id");
    window.history.replaceState(null, "", url);
    operation.current?.abort();
    operation.current = null;
    pending.current = null;
    if (recoveryKey.current) { try { localStorage.removeItem(recoveryKey.current); } catch { /* Browser persistence can be disabled. */ } }
    if (pollTimer.current) clearTimeout(pollTimer.current);
    setRecoverable(false);
    setJob(null); setActiveJobId(null);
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

  const restoreSelection = (scope: SavedDataScope, policy: DataQualificationResponse["policy"] = null) => {
    setAssetClass(scope.asset_class);
    setSymbols([...scope.symbols]);
    setTimeframe(scope.timeframe);
    setWindowStart(inputDate(scope.start));
    setWindowEnd(inputDate(scope.end));
    setCustomName(scope.name);
    setSnapshotId(scope.source_policy.equity_snapshot_id ? `capture:${scope.source_policy.equity_snapshot_id}` : `dataset:${scope.asset_class}:${scope.symbols[0]}:${scope.timeframe}:${scope.source_policy.source ?? ""}`);
    setAcceptExtendedHours(scope.source_policy.accept_extended_hours);
    setUsePolicy(Boolean(policy));
    setDecisionClock(policy?.decision_clock ?? "11:30");
    setHistory(policy?.history_minutes ?? 60);
    setMaximumAge(policy?.maximum_age_seconds ?? 60);
    setNormalSessions(policy?.normal_sessions_only ?? true);
    setPositiveVolume(policy?.require_positive_volume ?? true);
  };

  const acceptReceipt = (response: DataQualificationResponse) => {
    restoreSelection(response.saved_scope, response.policy);
    setReceipt(response);
    setRecoverable(false);
    if (recoveryKey.current) { try { localStorage.removeItem(recoveryKey.current); } catch { /* Browser persistence can be disabled. */ } }
    setLegacyScope(null);
    onSavedRef.current(response.saved_scope);
    setNotice(`${response.idempotent_replay ? "Recovered retained" : "Saved exact"} qualification · ${response.status}.`);
    const url = new URL(window.location.href);
    url.searchParams.delete("saved_scope_id");
    url.searchParams.set("qualification_id", response.qualification_id);
    window.history.replaceState(null, "", url);
  };

  const followJob = async (id: string, controller: AbortController, initial?: DataQualificationJob) => {
    try {
      const response = initial ?? await loadQualificationStatus(AbortSignal.any([controller.signal, AbortSignal.timeout(10_000)]), id);
      if (controller.signal.aborted || operation.current !== controller) return;
      if (response.qualification_id !== id) throw new Error("Qualification status identity does not match the requested command.");
      setJob(response);
      setJobs((previous) => previous.map((item) => item.qualification_id === id ? response : item));
      if (response.status === "completed") {
        if (!response.result || response.result.qualification_id !== id) throw new Error("Completed qualification has no matching retained receipt.");
        acceptReceipt(response.result); setBusy(false); return;
      }
      if (response.status === "failed") { setError(response.error?.message ?? "Qualification failed. Inspect the retained command before starting a new selection."); setBusy(false); return; }
      pollTimer.current = setTimeout(() => { void followJob(id, controller); }, 2_000);
    } catch (failure: unknown) {
      if (!controller.signal.aborted && operation.current === controller) { setError(`${message(failure)} The retained command continues independently. Resume status to recover it.`); setBusy(false); }
    }
  };

  const resumeJob = (id: string) => {
    operation.current?.abort(); if (pollTimer.current) clearTimeout(pollTimer.current);
    const controller = new AbortController(); operation.current = controller;
    setActiveJobId(id); setJob(null); setReceipt(null); setLegacyScope(null); setError(null); setBusy(true); setReopenTarget(null);
    const url = new URL(window.location.href); url.searchParams.delete("saved_scope_id"); url.searchParams.set("qualification_id", id); window.history.replaceState(null, "", url);
    void followJob(id, controller);
  };

  const reopen = async (id: string, qualificationId = false) => {
    if (!id) return;
    setReopenTarget({ id, qualificationId });
    setJob(null); setActiveJobId(null); if (pollTimer.current) clearTimeout(pollTimer.current);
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
        const status = await loadQualificationStatus(requestSignal(), receiptId);
        if (status.qualification_id !== receiptId) throw new Error("Qualification status identity does not match the selected saved scope.");
        if (status.status !== "completed") { resumeJob(receiptId); return; }
        const response = status.result;
        if (!response) throw new Error("Completed qualification has no retained receipt.");
        if (response.qualification_id !== receiptId || (!qualificationId && response.saved_scope.saved_scope_id !== id)) throw new Error("Reopened qualification does not match the selected saved scope. Retry the retained selection.");
        if (!controller.signal.aborted) acceptReceipt(response);
      } else if (saved && !controller.signal.aborted) {
        restoreSelection(saved);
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
  const revalidate = async (id: string) => {
    operation.current?.abort(); const controller = new AbortController(); operation.current = controller;
    setBusy(true); setError(null); setNotice("Revalidating the retained source explicitly; this may take longer than status retrieval.");
    try {
      const result = await loadQualification(AbortSignal.any([controller.signal, AbortSignal.timeout(60_000)]), id);
      if (result.qualification_id !== id) throw new Error("Revalidation returned another qualification identity.");
      if (!controller.signal.aborted) acceptReceipt(result);
    } catch (failure: unknown) { if (!controller.signal.aborted) setError(message(failure)); }
    finally { if (operation.current === controller) setBusy(false); }
  };

  const resumeRef = useRef(resumeJob);
  const reopenRef = useRef(reopen);
  useEffect(() => {
    const controller = new AbortController();
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(10_000)]);
    void qualificationRecoveryKey(signal).then((key) => {
      if (controller.signal.aborted) return;
      recoveryKey.current = key;
      if (!key || new URLSearchParams(window.location.search).has("qualification_id") || new URLSearchParams(window.location.search).has("saved_scope_id")) return;
      try {
        const raw = localStorage.getItem(key);
        const body: unknown = raw ? JSON.parse(raw) : null;
        if (validPending(body)) { pending.current = body; setRecoverable(true); setNotice("An interrupted submission is available. Recover the unchanged request before starting another selection."); }
        else if (raw) { localStorage.removeItem(key); setNotice("The stored submission is malformed or incompatible. Configure the selection again before qualification."); }
      } catch { setNotice("Browser recovery storage is unavailable. Retained commands remain in qualification history."); }
    }).catch(() => { /* Authentication failure is surfaced by the command boundary. */ });
    void loadQualificationJobs(signal).then((response) => { if (!controller.signal.aborted) { setJobs(response.items); setJobsTotal(response.total); } }).catch((failure: unknown) => { if (!controller.signal.aborted) setHistoryError(message(failure)); });
    const query = new URLSearchParams(window.location.search);
    const id = query.get("qualification_id");
    if (id) resumeRef.current(id);
    else if (query.get("saved_scope_id")) void reopenRef.current(query.get("saved_scope_id")!);
    return () => { controller.abort(); operation.current?.abort(); if (pollTimer.current) clearTimeout(pollTimer.current); };
  }, []);

  const submit = async () => {
    setReopenTarget(null);
    if (!pending.current && (selectionProblem || !selectedSource || !name.trim())) { setError(selectionProblem ?? "Name this exact scope before qualification."); return; }
    const body: DataQualificationRequest = pending.current ?? {
      name: name.trim(), asset_class: assetClass, symbols, timeframe,
      start: from, end: to, provider: selectedSource!.provider || provider,
      source: selectedSource!.source, equity_snapshot_id: snapshot?.snapshot_id ?? null,
      accept_extended_hours: acceptExtendedHours,
      equity_policy: snapshot && usePolicy ? { decision_clock: decisionClock, history_minutes: history, maximum_age_seconds: maximumAge, normal_sessions_only: normalSessions, require_positive_volume: positiveVolume } : null,
      idempotency_key: crypto.randomUUID(),
    };
    pending.current = body;
    if (recoveryKey.current) { try { localStorage.setItem(recoveryKey.current, JSON.stringify(body)); } catch { setNotice("Browser recovery storage is unavailable. Keep this page open until the command identity is returned."); } }
    const controller = new AbortController();
    operation.current?.abort();
    operation.current = controller;
    setBusy(true); setError(null); setNotice(null); setReceipt(null); setLegacyScope(null);
    const timeout = window.setTimeout(() => controller.abort(), 10_000);
    let accepted = false;
    try {
      const response = await qualifyData(controller.signal, body);
      if (!controller.signal.aborted) {
        accepted = true; setActiveJobId(response.qualification_id);
        const url = new URL(window.location.href); url.searchParams.delete("saved_scope_id"); url.searchParams.set("qualification_id", response.qualification_id); window.history.replaceState(null, "", url);
        setNotice("Qualification accepted. This retained command continues after navigation or refresh.");
        await followJob(response.qualification_id, controller, response);
      }
    } catch (failure: unknown) {
      if (operation.current === controller) setError(controller.signal.aborted ? "Qualification timed out. The server may have retained the result. Retry the unchanged selection with the same request identity." : `${message(failure)} Retry uses the same request identity.`);
    } finally {
      window.clearTimeout(timeout);
      if (operation.current === controller && !accepted) setBusy(false);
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
    {inventorySelection && <p className={styles.status}>Inventory source: {dataset.source || "Unspecified source"}. Capture choices below retain this source for the selected symbols and timeframe.</p>}
    <div className={styles.rangeRow}>
      <label className={styles.field}><span>Asset class</span><select value={assetClass} onChange={(event) => { invalidate(); setAssetClass(event.target.value as "stock" | "crypto"); setAcceptExtendedHours(false); setUsePolicy(false); setSymbols([]); setSnapshotId(""); }}><option value="stock">Stocks</option><option value="crypto">Crypto</option></select></label>
      <label className={styles.field}><span>Qualification timeframe</span><select value={timeframe} onChange={(event) => { invalidate(); setTimeframe(event.target.value); setSnapshotId(""); }}>{[...new Set([timeframe, ...timeframes])].map((item) => <option key={item}>{item}</option>)}</select></label>
      <label className={styles.field}><span>Saved scope name</span><input value={name} maxLength={120} onChange={(event) => { invalidate(); setCustomName(event.target.value); }} /></label>
    </div>
    <fieldset className={styles.scopeChoices}><legend>Symbols ({symbols.length} selected; maximum 20)</legend>{availableSymbols.map((symbol) => <label className={styles.scopeChoice} key={symbol}><input type="checkbox" checked={symbols.includes(symbol)} onChange={() => { invalidate(); setSnapshotId(""); setSymbols((previous) => previous.includes(symbol) ? previous.filter((item) => item !== symbol) : [...previous, symbol]); }} />{symbol}</label>)}</fieldset>
    <div className={styles.rangeRow}><label className={styles.field}><span>Qualification from UTC</span><input type="datetime-local" step="0.001" value={windowStart} onChange={(event) => { invalidate(); setSnapshotId(""); setWindowStart(event.target.value); }} /></label><label className={styles.field}><span>Qualification to UTC</span><input type="datetime-local" step="0.001" value={windowEnd} onChange={(event) => { invalidate(); setSnapshotId(""); setWindowEnd(event.target.value); }} /></label></div>
    {snapshotLoading && <p role="status">Discovering retained source metadata…</p>}
    {snapshotError && <p role="alert">{snapshotError} <button type="button" onClick={() => { setSnapshotLoading(true); setSnapshotRequest({ offset: 0, attempt: Date.now() }); }}>Retry source discovery</button></p>}
    {snapshotPage && snapshots.length < snapshotPage.total && <button className={styles.secondaryButton} type="button" disabled={snapshotLoading} onClick={() => { setSnapshotLoading(true); setSnapshotRequest({ offset: snapshotPage.offset + snapshotPage.items.length, attempt: 0 }); }}>Load more source captures</button>}
    {sources.length > 0 && <label className={styles.field}><span>Retained source and available dates</span><select value={selectedSource?.key ?? ""} onChange={(event) => { invalidate(); setSnapshotId(event.target.value); }}><option value="">{compatible.length > 1 ? "Choose among compatible sources" : "Choose a retained source"}</option>{sources.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}</select></label>}
    {selectedSource && <p role="status">{snapshotId ? "Explicit source selection" : "Unique compatible source selected automatically"}. Available UTC dates: {selectedSource.start} → {selectedSource.end}. Captures remain separate; qualification retains all selected observations.</p>}
    {selectionProblem && <p role="status" className={styles.fieldError}>{selectionProblem}</p>}
    {snapshot && <>
      <SourceSummary source={record(snapshot.source)} calendar={snapshotPage?.calendar_id} />
      <label className={styles.scopeChoice}><input type="checkbox" checked={acceptExtendedHours} onChange={(event) => { invalidate(); setAcceptExtendedHours(event.target.checked); }} />Include retained extended-hours observations</label>
      <p className={styles.status}>This acknowledgement retains every selected bar, including extended hours. It does not filter observations or waive missing regular-session data, duplicates or other quality findings.</p>
      <label className={styles.scopeChoice}><input type="checkbox" checked={usePolicy} onChange={(event) => { invalidate(); setUsePolicy(event.target.checked); }} />Add explicit equity session and decision-window eligibility checks</label>
      <p className={styles.status}>Regular-session coverage uses the retained exchange calendar. Extended-hours observations remain in the exact scope and are reported separately. Continuous-cadence diagnostics include closures. Optional study eligibility is limited to 32 symbol sessions; the current weekday estimate is {studySessions} before exchange holidays.</p>
      {usePolicy && studySessions > 32 && <p role="status" className={styles.fieldError}>The weekday estimate exceeds 32 symbol sessions. The server checks the exact retained-calendar bound and may reject this optional study request. Shorten the study window or turn off optional eligibility to qualify full-scope regular-session coverage.</p>}
      {usePolicy && <div className={styles.rangeRow}>
        <label className={styles.field}><span>Decision time (America/New_York)</span><input type="time" value={decisionClock} onChange={(event) => { invalidate(); setDecisionClock(event.target.value); }} /></label>
        <label className={styles.field}><span>Trailing history (minutes)</span><input type="number" min="1" max="390" value={history} onChange={(event) => { invalidate(); setHistory(Number(event.target.value)); }} /></label>
        <label className={styles.field}><span>Maximum observation age (seconds)</span><input type="number" min="0" max="86400" value={maximumAge} onChange={(event) => { invalidate(); setMaximumAge(Number(event.target.value)); }} /></label>
        <label><input type="checkbox" checked={normalSessions} onChange={(event) => { invalidate(); setNormalSessions(event.target.checked); }} />Require normal sessions</label>
        <label><input type="checkbox" checked={positiveVolume} onChange={(event) => { invalidate(); setPositiveVolume(event.target.checked); }} />Require positive volume</label>
      </div>}
    </>}
    <WorkflowGate required={["data_qualification", "data_qualification_jobs", "saved_scopes"]}><div className={styles.presetRow}>
      <button className={styles.secondaryButton} type="button" disabled={busy || (!recoverable && Boolean(selectionProblem))} onClick={() => void submit()}>{busy ? "Qualifying or reopening…" : recoverable ? "Recover interrupted submission" : error && !reopenTarget && !job ? "Retry qualification" : "Qualify and save exact scope"}</button>
    </div>
    </WorkflowGate>
    <h3>Find and reopen a saved scope</h3>
    <p className={styles.status}>Search the loaded scopes by name, symbol, timeframe, source, UTC window or evidence status. Reopening restores the exact retained selection below; the chart continues to show the browsing dataset above.</p>
    <label className={styles.field}><span>Search saved scopes</span><input type="search" value={scopeSearch} onChange={(event) => setScopeSearch(event.target.value)} /></label>
    {savedScopes.length > 0 && matchingScopes.length === 0 && <p role="status">No loaded saved scopes match this search.</p>}
    <div className={styles.presetRow}>
      <label className={`${styles.field} ${styles.scopePicker}`}><span>Reopen saved scope</span><select aria-label="Reopen saved scope" value={saved?.saved_scope_id ?? ""} disabled={busy} onChange={(event) => void reopen(event.target.value)}><option value="">Choose a saved scope</option>{visibleScopes.map((item) => <option value={item.saved_scope_id} key={item.saved_scope_id}>{scopeDescription(item)}</option>)}</select></label>
      {receipt && <button className={styles.secondaryButton} type="button" disabled={busy} onClick={() => void revalidate(receipt.qualification_id)}>Revalidate retained source now</button>}
    </div>
    {job && <article className={styles.qualificationReceipt} aria-label="Qualification command"><h3>Qualification {job.status}</h3><p>Phase: {job.phase.replaceAll("_", " ")} · attempt {job.attempt}</p><p>Created {job.created_at} · started {job.started_at ?? "Not started"} · heartbeat {job.heartbeat_at ?? "Not reported"} · finished {job.finished_at ?? "Not finished"}</p><p>{job.processed_items == null || job.total_items == null ? "Item progress is unavailable; no percentage is inferred." : `${job.processed_items} / ${job.total_items} items`}</p><p className={styles.provenance}>Qualification command status</p><IdentityInspector entries={[{ label: "Qualification", value: job.qualification_id }]} /><a href={`/data?qualification_id=${encodeURIComponent(job.qualification_id)}`}>Reopen command status</a>{!busy && job.status !== "completed" && <button type="button" className={styles.secondaryButton} onClick={() => resumeJob(job.qualification_id)}>Resume qualification status</button>}{job.error && <p>{job.error.code}: {job.error.message}</p>}</article>}
    {busy && <p role="status">Following the retained qualification command. Source checks run independently; this page can be refreshed or reopened using its command URL.</p>}
    <details><summary>Qualification history ({jobsTotal})</summary><button type="button" className={styles.secondaryButton} onClick={() => { void loadQualificationJobs(AbortSignal.timeout(10_000)).then((response) => { setJobs(response.items); setJobsTotal(response.total); setHistoryError(null); }).catch((failure: unknown) => setHistoryError(message(failure))); }}>Refresh qualification history</button>{historyError && <p role="alert">{historyError}</p>}{jobs.map((item) => <p key={item.qualification_id}><button type="button" className={styles.secondaryButton} onClick={() => resumeJob(item.qualification_id)}>{item.created_at} · {item.status}</button></p>)}{jobs.length < jobsTotal && <button type="button" className={styles.secondaryButton} onClick={() => { void loadQualificationJobs(AbortSignal.timeout(10_000), jobs.length).then((response) => { setJobs((previous) => [...previous, ...response.items]); setJobsTotal(response.total); setHistoryError(null); }).catch((failure: unknown) => setHistoryError(message(failure))); }}>Load more qualification commands</button>}</details>
    {error && activeJobId && !job && !busy && <button type="button" className={styles.secondaryButton} onClick={() => resumeJob(activeJobId)}>Resume qualification status</button>}
    {error && <p role="alert" className={styles.fieldError}>{error}</p>}
    {error && reopenTarget && <button className={styles.secondaryButton} type="button" disabled={busy} onClick={() => void reopen(reopenTarget.id, reopenTarget.qualificationId)}>Retry reopening retained scope</button>}
    {notice && <p role="status">{notice}</p>}
    {saved && <article className={styles.qualificationReceipt} aria-label="Retained qualification">
      <h3>{saved.name} · {receipt?.status ?? saved.evidence_status}</h3>
      <p><strong>Exact retained scope:</strong> {saved.symbols.join(", ")} · {saved.asset_class} · {saved.timeframe} · {saved.start} → {saved.end}</p>
      <p>{saved.evidence_reason}</p>
      <p>Retained extended-hours acknowledgement: {saved.source_policy.accept_extended_hours ? "Included explicitly; all selected observations retained" : "Not requested"}.</p>
      <p><strong>Retained source:</strong> {saved.source_policy.provider} / {saved.source_policy.source ?? "Unspecified source"}; fallback {saved.source_policy.allow_fallback ? "allowed" : "disabled"}.</p>
      <p className={styles.provenance}>Saved scope: {saved.name} · {saved.symbols.join(", ")} · {saved.timeframe} · evidence {saved.evidence_status}</p>
      <IdentityInspector entries={[{ label: "Saved data scope", value: saved.saved_scope_id }, { label: "Scope fingerprint", value: saved.fingerprint }, { label: "Qualification", value: receipt?.qualification_id ?? "" }]} />
      <p className={styles.status}>This is the retained result; status retrieval does not rescan source content. Explicit revalidation and authoring checks retain their own source-integrity requirements.</p>
      <p className={styles.status}>The retained scope above is the handoff selection. The chart remains a separate paged browsing view.</p>
      <SourceSummary source={{ provider: saved.source_policy.provider, ...source }} calendar={saved.source_policy.calendar_id} actions={saved.source_policy.corporate_actions_status} />
      {receipt && <>
        <QualitySummary key={receipt.qualification_id} receipt={receipt} />
        {(receipt.warnings ?? []).length > 0 && <div className={styles.evidenceWarnings}><strong>Warnings</strong><ul>{(receipt.warnings ?? []).map((item) => <li key={item}>{item}</li>)}</ul></div>}
        {(receipt.limitations ?? []).length > 0 && <div className={styles.evidenceWarnings}><strong>Limitations</strong><ul>{(receipt.limitations ?? []).map((item) => <li key={item}>{item}</li>)}</ul></div>}
        <a href={`/data?qualification_id=${encodeURIComponent(receipt.qualification_id)}`}>Reopen this qualification</a>
        <IdentityInspector entries={[{ label: "Manifest artifact", value: saved.manifest_artifact_id }, { label: "Quality artifact", value: saved.quality_artifact_id }]} />
        <details onToggle={(event) => setShowReports(event.currentTarget.open)}><summary>Full producer reports</summary>{showReports && <pre className={styles.evidenceCode}>{JSON.stringify({ manifest: receipt.manifest, quality: receipt.quality, equity_quality: receipt.equity_quality }, null, 2)}</pre>}</details>
      </>}
      {canHandoff ? <a className={styles.button} href={`/backtests/new?saved_scope_id=${encodeURIComponent(saved.saved_scope_id)}`}>Use in experiment</a> : <p>Backtest handoff blocked: qualification is {receipt?.status ?? saved.evidence_status}. Review the evidence and qualify a valid selection.</p>}
      <p className={styles.status}>Backtest authoring also requires independent implementation lineage and a passing preflight. Data qualification supplies the data scope only.</p>
    </article>}
  </section>;
}
