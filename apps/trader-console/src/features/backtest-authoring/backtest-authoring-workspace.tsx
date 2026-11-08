"use client";

import Link from "next/link";

import { useEffect, useMemo, useRef, useState } from "react";
import type { components } from "../../generated/api";
import { ConsoleShell } from "../shell/console-shell";
import { contextSearch } from "../shell/workspace-context";
import {
  createDefinition,
  loadCatalogue,
  loadDefinition,
  loadSavedDataScope,
  loadExecution,
  preflight,
  submitExecution,
  type Catalogue,
  type CatalogueProfile,
  type DefinitionRevision,
  type ExecutionRecord,
  type PreflightRequest,
  type PreflightResponse,
  type SavedDataScope,
} from "./client";
import styles from "./backtest-authoring-workspace.module.css";
import { MaintainedImplementationPanel } from "../implementations/maintained-implementation-panel";

import { ExperimentPicker } from "../experiments/experiment-picker";
import { SavedScopePicker } from "../experiments/saved-scope-picker";
import { loadAuthentication } from "../connection/client";
import { draftStorageKey, readDraft, writeDraft, type PendingSubmission, type DraftReferences } from "./draft-storage";

import { RegisteredStrategyPicker } from "./registered-strategy-picker";
import { IdentityInspector } from "../shell/identity-inspector";
import { registeredDraftAvailable } from "./registered-strategies-client";
import { WorkflowGate } from "../connection/workflow-gate";

type PageState = "loading" | "ready" | "error";
type Assumptions = components["schemas"]["BacktestAssumptions"];
type ResourceLimits = components["schemas"]["BacktestResourceLimits"];

export type Draft = {
  data_scope: SavedDataScope | null;
  display_name: string;
  strategy_profile_id: string;
  strategy_catalogue_version: string;
  strategy_parameters: Record<string, unknown>;
  strategy_implementation_lineage: PreflightRequest["strategy_implementation_lineage"];
  risk_profile_id: string;
  risk_catalogue_version: string;
  risk_parameters: Record<string, unknown>;
  risk_implementation_lineage: PreflightRequest["risk_implementation_lineage"];
  asset_class: "stock" | "crypto";
  symbols: string;
  timeframe: string;
  start: string;
  end: string;
  initial_cash: number;
  initial_positions: PreflightRequest["initial_positions"];
  assumptions: Assumptions;
  resource_limits: ResourceLimits;
  benchmark_id: "buy_hold" | "none";
};

const TERMINAL_STATUSES = new Set<ExecutionRecord["status"]>(["completed", "partial", "failed", "reconciliation_required"]);

function parameterDefaults(profile: CatalogueProfile): Record<string, unknown> {
  return Object.fromEntries(profile.parameters.flatMap((parameter) => parameter.default === undefined || parameter.default === null ? [] : [[parameter.name, parameter.default]]));
}

function initialDraft(catalogue: Catalogue, dataScope: SavedDataScope | null): Draft {
  const strategy = catalogue.strategy_profiles.find((profile) => profile.profile_id === "bollinger_band") ?? catalogue.strategy_profiles.find((profile) => profile.profile_id !== "noop");
  const risk = catalogue.risk_profiles.find((profile) => profile.profile_id === "max_orders_per_run") ?? catalogue.risk_profiles.find((profile) => profile.profile_id !== "noop");
  return {
    data_scope: dataScope,
    display_name: "Local backtest",
    strategy_profile_id: strategy?.profile_id ?? "",
    strategy_catalogue_version: strategy?.version ?? catalogue.catalogue_version,
    strategy_parameters: strategy ? parameterDefaults(strategy) : {},
    strategy_implementation_lineage: null,
    risk_profile_id: risk?.profile_id ?? "",
    risk_catalogue_version: risk?.version ?? catalogue.catalogue_version,
    risk_parameters: risk ? parameterDefaults(risk) : {},

    risk_implementation_lineage: null,
    asset_class: dataScope?.asset_class ?? "crypto",
    symbols: dataScope?.symbols.join(", ") ?? "",
    timeframe: dataScope?.timeframe ?? "1Min",
    start: dataScope ? formatInputDate(dataScope.start) : "",
    end: dataScope ? formatInputDate(dataScope.end) : "",

    initial_cash: 100_000,
    initial_positions: [],
    assumptions: {
      fill_model: "full_fill",
      latency_ms: 0,
      fee_fixed_per_order: 0,
      fee_bps: 0,
      fee_minimum: 0,
      slippage_bps: 0,
      allow_latest_prior_bar: true,
      allow_price_carry_forward: true,
    },
    resource_limits: { max_cycles: 1_000_000, max_bars: 5_000_000, timeout_seconds: 3_600 },
    benchmark_id: "buy_hold",
  };
}

function draftFromDefinition(catalogue: Catalogue, definition: DefinitionRevision["definition"], scope: SavedDataScope | null): Draft {
  return {
    ...initialDraft(catalogue, scope),
    ...definition,
    data_scope: scope,
    symbols: scope?.symbols.join(", ") ?? definition.symbols.join(", "),
    asset_class: scope?.asset_class ?? definition.asset_class,
    timeframe: scope?.timeframe ?? definition.timeframe,
    start: formatInputDate(scope?.start ?? definition.start),
    end: formatInputDate(scope?.end ?? definition.end),
  };
}

function sourceChanges(source: DefinitionRevision["definition"], current: PreflightRequest) {
  const fields = [
    ["display_name", "Display name"], ["strategy_profile_id", "Strategy"], ["strategy_parameters", "Strategy parameters"],
    ["strategy_implementation_lineage", "Strategy source and admission"], ["risk_profile_id", "Risk manager"], ["risk_parameters", "Risk parameters"],
    ["risk_implementation_lineage", "Risk source and admission"], ["data_scope", "Data scope"], ["assumptions", "Costs and execution assumptions"],
    ["initial_cash", "Initial cash"], ["initial_positions", "Initial positions"], ["benchmark_id", "Benchmark"], ["resource_limits", "Resource limits"],
  ] as const;
  return fields.filter(([key]) => JSON.stringify(source[key]) !== JSON.stringify(current[key])).map(([key, label]) => ({ label, before: source[key], after: current[key] }));
}

function formatInputDate(value: string | null | undefined): string {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? "" : date.toISOString().slice(0, 16);
}

function asUtc(value: string): string {
  if (!value) return "";
  const parsed = new Date(value.endsWith("Z") ? value : `${value}Z`);
  return Number.isNaN(parsed.valueOf()) ? value : parsed.toISOString();
}

function buildRequest(draft: Draft): PreflightRequest {
  if (!draft.data_scope) throw new Error("Select a saved data scope from Market data before running preflight.");
  return {
    display_name: draft.display_name,
    strategy_profile_id: draft.strategy_profile_id,
    strategy_catalogue_version: draft.strategy_catalogue_version,
    strategy_parameters: draft.strategy_parameters,
    strategy_implementation_lineage: draft.strategy_implementation_lineage,
    risk_profile_id: draft.risk_profile_id,
    risk_catalogue_version: draft.risk_catalogue_version,
    risk_parameters: draft.risk_parameters,
    risk_implementation_lineage: draft.risk_implementation_lineage,
    asset_class: draft.asset_class,
    symbols: draft.symbols.split(",").map((symbol) => symbol.trim()).filter(Boolean),
    timeframe: draft.timeframe,
    start: asUtc(draft.start),
    end: asUtc(draft.end),
    initial_cash: draft.initial_cash,
    initial_positions: draft.initial_positions,
    assumptions: draft.assumptions,
    resource_limits: draft.resource_limits,
    benchmark_id: draft.benchmark_id,
    data_scope: {
      saved_scope_id: draft.data_scope.saved_scope_id,
      fingerprint: draft.data_scope.fingerprint,
      asset_class: draft.data_scope.asset_class,
      symbols: draft.data_scope.symbols,
      universe: draft.data_scope.universe,
      timeframe: draft.data_scope.timeframe,
      interval: draft.data_scope.interval,
      start: draft.data_scope.start,
      end: draft.data_scope.end,
      source_policy: draft.data_scope.source_policy,
      manifest_artifact_id: draft.data_scope.manifest_artifact_id,
      quality_artifact_id: draft.data_scope.quality_artifact_id,
      evidence_status: draft.data_scope.evidence_status,
      evidence_reason: draft.data_scope.evidence_reason,
    },
  };
}

function formatTimestamp(value: string | null | undefined): string {
  if (!value) return "Not recorded";
  const parsed = new Date(value);
  return Number.isNaN(parsed.valueOf()) ? value : parsed.toISOString().replace("T", " ").replace(".000Z", " UTC");
}

function formatJson(value: unknown): string {
  try {
    return JSON.stringify(value) ?? "Not recorded";
  } catch {
    return String(value);
  }
}

function statusLabel(status: ExecutionRecord["status"]): string {
  return status.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function ParameterEditor({ profile, values, onChange }: { profile: CatalogueProfile | undefined; values: Record<string, unknown>; onChange: (name: string, value: unknown) => void }) {
  if (!profile || profile.parameters.length === 0) return <p className={styles.muted}>This profile has no configurable parameters.</p>;
  return <div className={styles.parameterGrid}>{profile.parameters.map((parameter) => {
    const value = values[parameter.name] ?? parameter.default ?? (parameter.type === "boolean" ? false : "");
    const id = `${profile.kind}-${parameter.name}`;
    return <label className={styles.parameter} key={parameter.name} htmlFor={id}>
      <span className={styles.parameterLabel}>{parameter.name}</span>
      {parameter.type === "boolean"
        ? <input id={id} type="checkbox" checked={Boolean(value)} onChange={(event) => onChange(parameter.name, event.target.checked)} />
        : <input id={id} aria-label={parameter.name} type={parameter.type === "string" ? "text" : "number"} value={String(value)} min={parameter.minimum ?? undefined} max={parameter.maximum ?? undefined} required={parameter.required} step={parameter.type === "integer" ? 1 : "any"} onChange={(event) => onChange(parameter.name, event.target.value === "" ? "" : (parameter.type === "integer" || parameter.type === "number") ? Number(event.target.value) : event.target.value)} />}
      {parameter.description && <small>{parameter.description}</small>}
      <small>{parameter.required ? "Required" : "Optional"}{parameter.minimum !== null && parameter.minimum !== undefined ? ` · min ${parameter.minimum}` : ""}{parameter.maximum !== null && parameter.maximum !== undefined ? ` · max ${parameter.maximum}` : ""}</small>
    </label>;
  })}</div>;
}

function ProfileSummary({ profile }: { profile: CatalogueProfile | undefined }) {
  if (!profile) return null;
  return <div className={styles.profileSummary}><strong>{profile.name}</strong><span>{profile.description}</span><small>Version {profile.version} · catalogue lookback {profile.lookback_bars} bars</small><small>Supports {profile.supported_asset_classes.join(", ")} · {profile.supported_timeframes.join(", ")}</small>{profile.manager_ids.length > 0 && <small>Manager order: {profile.manager_ids.join(" → ")}</small>}</div>;
}

function IssueList({ response }: { response: PreflightResponse }) {
  if (response.issues.length === 0) return <p className={styles.success} role="status">Preflight passed. The definition is ready to save.</p>;
  return <div className={styles.issueList} role="status">{response.issues.map((issue, index) => <div className={issue.severity === "error" ? styles.issueError : styles.issueWarning} key={`${issue.path}-${index}`}><strong>{issue.severity === "error" ? "Error" : "Warning"}: {issue.path}</strong><span>{issue.message}</span>{issue.code.includes("warmup") && <span>Return to Market data and qualify a scope with sufficient retained history before the replay start, or reduce the strategy period and rerun preflight. The saved scope is never widened automatically.</span>}{(issue.code.includes("scope") || issue.code.includes("unsupported")) && <span>Choose a compatible profile or return to Market data to qualify the intended symbols, asset class, timeframe and UTC window.</span>}</div>)}</div>;
}

const BUILD_STEPS = [
  { label: "Scope", target: "definition-heading" },
  { label: "Strategy and risk", target: "profiles-heading" },
  { label: "Execution", target: "assumptions-heading" },
  { label: "Validate and save", target: "preflight-heading" },
] as const;

function BuildStepper({ activeStep, onSelect, hasScope, hasLineage, hasPreflight, hasDefinition }: {
  activeStep: number;
  onSelect: (step: number) => void;
  hasScope: boolean;
  hasLineage: boolean;
  hasPreflight: boolean;
  hasDefinition: boolean;
}) {
  const complete = [hasScope, hasLineage, hasPreflight, hasDefinition];
  return <nav className={styles.stepper} aria-label="Build steps">
    {BUILD_STEPS.map((step, index) => <button
      className={`${styles.step} ${activeStep === index ? styles.stepActive : ""}`}
      type="button"
      aria-current={activeStep === index ? "step" : undefined}
      key={step.target}
      onClick={() => onSelect(index)}
    >
      <span className={styles.stepNumber}>{complete[index] ? "✓" : index + 1}</span>
      <span>{step.label}</span>
    </button>)}
  </nav>;
}

function ExecutionStatus({ execution, savedScopeId, polling, onRefresh, onStop, onResume }: { execution: ExecutionRecord; savedScopeId: string | null; polling: boolean; onRefresh: () => void; onStop: () => void; onResume: () => void }) {
  const [observedAt] = useState(() => Date.now());
  const progress = execution.total_cycles === null || execution.total_cycles === undefined ? `${execution.processed_cycles} cycles processed` : `${execution.processed_cycles.toLocaleString()} / ${execution.total_cycles.toLocaleString()} cycles`;
  const heartbeatAge = execution.heartbeat_at ? `${Math.max(0, Math.round((observedAt - new Date(execution.heartbeat_at).valueOf()) / 1000))}s ago` : "Not recorded";
  const reviewHref = execution.run_id ? `/backtests${contextSearch({
    savedScopeId, experimentId: execution.experiment_id ?? null, executionId: execution.execution_id,
    runId: execution.run_id, comparisonViewId: null, stage: "review",
  })}` : null;
  return <section className={styles.panel} aria-labelledby="execution-heading">
    <div className={styles.sectionHeading}><div><p className={styles.eyebrow}>EXECUTION</p><h2 id="execution-heading">{statusLabel(execution.status)}</h2></div><span className={styles.statusBadge}>Durable execution</span></div>
    <dl className={styles.metricGrid}><div><dt>Progress</dt><dd>{progress}</dd></div><div><dt>Heartbeat</dt><dd>{heartbeatAge}</dd></div><div><dt>Last decision</dt><dd>{formatTimestamp(execution.last_decision_at)}</dd></div><div><dt>Attempt</dt><dd>{execution.attempt}</dd></div></dl>
    <div className={styles.contextLine}><span>Immutable definition saved</span><span>Created {formatTimestamp(execution.created_at)}</span><span>Worker {execution.worker_id ? "Claimed" : "Not claimed"}</span>{execution.source_execution_id && <a href={`/backtests/new?execution_id=${encodeURIComponent(execution.source_execution_id)}`}>Open source execution</a>}</div>
    <IdentityInspector entries={[{ label: "Execution", value: execution.execution_id }, { label: "Definition", value: execution.definition_id }, { label: "Definition fingerprint", value: execution.definition_fingerprint }, { label: "Run", value: execution.run_id ?? "" }, { label: "Source execution", value: execution.source_execution_id ?? "" }]} />
    {execution.warning_summary.length > 0 && <div className={styles.issueWarning}><strong>Warnings</strong><ul>{execution.warning_summary.map((warning) => <li key={warning}>{warning}</li>)}</ul></div>}
    {execution.terminal_error_message && <div className={styles.issueError} role="alert"><strong>{execution.terminal_error_code ?? "Execution error"}</strong><span>{execution.terminal_error_message}</span></div>}
    <div className={styles.actions}><button className={styles.secondaryButton} type="button" onClick={onRefresh}>Refresh status</button>{!TERMINAL_STATUSES.has(execution.status) && (polling ? <button className={styles.secondaryButton} type="button" onClick={onStop}>Stop polling</button> : <button className={styles.secondaryButton} type="button" onClick={onResume}>Resume polling</button>)}{reviewHref && <a className={styles.button} href={reviewHref}>Open run review</a>}</div>
    {!TERMINAL_STATUSES.has(execution.status) && <p className={styles.muted} role="status">{polling ? "Polling every 2 seconds. No ETA is inferred." : "Polling is paused. Refresh manually or resume polling."}</p>}
  </section>;
}

export function BacktestAuthoringWorkspace() {
  const draftRevision = useRef(0);
  const form = useRef<HTMLFormElement>(null);
  const retainedDefinition = useRef<DefinitionRevision | null>(null);
  const submissionKey = useRef<PendingSubmission | null>(null);
  const [catalogue, setCatalogue] = useState<Catalogue | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [catalogueAttempt, setCatalogueAttempt] = useState(0);
  const [experimentId, setExperimentId] = useState(() => typeof window === "undefined" ? "" : new URLSearchParams(window.location.search).get("experiment_id") ?? "");
  const [draftKey, setDraftKey] = useState<string | null>(null);
  const [identity, setIdentity] = useState<{ principal: string; scope: string } | null>(null);
  const [draftNotice, setDraftNotice] = useState("");
  const [sourceExecution, setSourceExecution] = useState<ExecutionRecord | null>(null);
  const [sourceDefinition, setSourceDefinition] = useState<DefinitionRevision | null>(null);
  const [sourceExecutionId, setSourceExecutionId] = useState<string | undefined>();
  const [submissionUncertain, setSubmissionUncertain] = useState(false);
  const [state, setState] = useState<PageState>("loading");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [preflightResult, setPreflightResult] = useState<PreflightResponse | null>(null);
  const [definition, setDefinition] = useState<DefinitionRevision | null>(null);
  const [execution, setExecution] = useState<ExecutionRecord | null>(null);
  const [executionId, setExecutionId] = useState<string | null>(() => typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("execution_id"));
  const [polling, setPolling] = useState(() => typeof window !== "undefined" && Boolean(new URLSearchParams(window.location.search).get("execution_id")));
  const [activeStep, setActiveStep] = useState(0);

  const strategy = useMemo(() => catalogue?.strategy_profiles.find((profile) => profile.profile_id === draft?.strategy_profile_id), [catalogue, draft?.strategy_profile_id]);
  const risk = useMemo(() => catalogue?.risk_profiles.find((profile) => profile.profile_id === draft?.risk_profile_id), [catalogue, draft?.risk_profile_id]);

  useEffect(() => {
    const controller = new AbortController();
    const requestSignal = (milliseconds = 15_000) => AbortSignal.any([controller.signal, AbortSignal.timeout(milliseconds)]);
    const parameters = new URLSearchParams(window.location.search);
    const selectedExperiment = parameters.get("experiment_id") ?? "";
    const savedScopeId = parameters.get("saved_scope_id");
    void Promise.all([loadCatalogue(requestSignal()), loadAuthentication(requestSignal()).catch(() => null)]).then(async ([response, authentication]) => {
      const owner = authentication?.authenticated && authentication.principal_id?.match(/^(human|operator):.+/) && authentication.scope_id ? { principal: authentication.principal_id, scope: authentication.scope_id } : null;
      const key = owner ? draftStorageKey(owner.principal, owner.scope, selectedExperiment, savedScopeId) : null;
      const saved: DraftReferences & { draft: Draft | null; notice: string } = key && !parameters.has("execution_id") ? readDraft(key) : { draft: null, notice: "" };
      const explicitCopy = parameters.has("copy") && !saved.pendingSubmission;
      const sourceId = saved.pendingSubmission ? saved.sourceExecutionId : parameters.get("source_execution_id") ?? saved.sourceExecutionId;
      const source = sourceId ? await loadExecution(requestSignal(), sourceId) : null;
      if (source && !source.experiment_id) throw new Error("Only an owned experiment execution can be copied into this workspace.");
      const sourceConfig = source ? await loadDefinition(requestSignal(), source.definition_id, source.definition_revision) : null;
      const definitionId = saved.pendingSubmission?.definitionId ?? (explicitCopy ? sourceConfig?.definition_id : saved.definitionId ?? sourceConfig?.definition_id);
      const definitionRevision = saved.pendingSubmission?.revision ?? (explicitCopy ? sourceConfig?.revision : saved.definitionRevision ?? sourceConfig?.revision);
      const serverDefinition = definitionId ? sourceConfig?.definition_id === definitionId && sourceConfig.revision === definitionRevision ? sourceConfig : await loadDefinition(requestSignal(), definitionId, definitionRevision) : null;
      const pendingDefinition = saved.pendingSubmission ? serverDefinition : null;
      retainedDefinition.current = serverDefinition;
      const resume = explicitCopy ? null : saved.draft;
      const scopeId = savedScopeId ?? resume?.data_scope?.saved_scope_id ?? sourceConfig?.definition.data_scope.saved_scope_id;
      const selectedScope = scopeId ? await loadSavedDataScope(requestSignal(65_000), scopeId).catch((reason: unknown) => {
        if (!pendingDefinition) throw reason;
        return null;
      }) : null;
      if (controller.signal.aborted) return;
      const defaults = initialDraft(response, selectedScope);
      let restored = sourceConfig ? draftFromDefinition(response, sourceConfig.definition, selectedScope) : defaults;
      let notice = explicitCopy ? "Copied the source settings into a new editable setup. Review changes, run fresh preflight, then explicitly queue another backtest." : saved.notice;
      if (resume) {
        const strategy = response.strategy_profiles.find((profile) => profile.profile_id === resume.strategy_profile_id);
        const risk = response.risk_profiles.find((profile) => profile.profile_id === resume.risk_profile_id);
        const registered = resume.strategy_catalogue_version === "registered-python-1" && registeredDraftAvailable(resume.strategy_profile_id, resume.strategy_implementation_lineage);
        if (!sourceConfig && (selectedScope?.saved_scope_id !== resume.data_scope?.saved_scope_id || selectedScope?.fingerprint !== resume.data_scope?.fingerprint)) notice = "A different or changed saved scope was selected. Configure this scope and run fresh preflight.";
        else if ((!registered && (!strategy || strategy.version !== resume.strategy_catalogue_version)) || !risk || risk.version !== resume.risk_catalogue_version) notice = "The strategy or risk catalogue changed. Saved settings were reset; choose and validate the current profiles.";
        else { restored = { ...resume, data_scope: selectedScope, asset_class: defaults.asset_class, symbols: defaults.symbols, timeframe: defaults.timeframe, start: defaults.start, end: defaults.end }; }
      }
      if (pendingDefinition && saved.pendingSubmission) {
        submissionKey.current = saved.pendingSubmission;
        setDefinition(pendingDefinition); setSubmissionUncertain(true);
        notice = "An earlier submission has no confirmed response. Retry that same command before changing this setup. Its existing definition was reopened from the server.";
      }
      setSourceExecutionId(sourceId); setSourceExecution(source); setSourceDefinition(sourceConfig);
      const nextParameters = new URLSearchParams(parameters);
      nextParameters.delete("copy");
      if (sourceId) nextParameters.set("source_execution_id", sourceId); else nextParameters.delete("source_execution_id");
      window.history.replaceState(null, "", `/backtests/new?${nextParameters}`);
      setIdentity(owner); setDraftKey(key); setDraftNotice(notice);
      setCatalogue(response);
      setDraft(restored);
      setState("ready");
    }).catch((reason: unknown) => {
      if (!controller.signal.aborted) { setState("error"); setError(reason instanceof Error ? reason.message : "Backtest catalogue could not be loaded."); }
    });
    return () => controller.abort();
  }, [catalogueAttempt]);

  useEffect(() => {
    if (draftKey && draft?.data_scope && !executionId && !submissionUncertain && !writeDraft(draftKey, draft, { pendingSubmission: submissionKey.current, definitionId: retainedDefinition.current?.definition_id, definitionRevision: retainedDefinition.current?.revision, sourceExecutionId })) setDraftNotice("Browser storage is unavailable. Keep this page open; this setup cannot be resumed after reload.");
  }, [draftKey, draft, executionId, submissionUncertain, sourceExecutionId]);

  const chooseExperiment = (value: string) => {
    if (submissionUncertain || execution) return;
    const targetKey = identity ? draftStorageKey(identity.principal, identity.scope, value, draft?.data_scope?.saved_scope_id ?? null) : null;
    const target = targetKey && targetKey !== draftKey ? readDraft(targetKey) : null;
    if (target?.draft) {
      setDraftKey(null); setDraft(null); setPreflightResult(null); setDefinition(null);
      retainedDefinition.current = null; submissionKey.current = null;
      setExperimentId(value); setState("loading");
      window.history.replaceState(null, "", `/backtests/new?${new URLSearchParams({ experiment_id: value })}`);
      setCatalogueAttempt((current) => current + 1);
      return;
    }
    if (target?.notice) setDraftNotice(target.notice);
    setExperimentId(value);
    submissionKey.current = null;
    if (identity) setDraftKey(draftStorageKey(identity.principal, identity.scope, value, draft?.data_scope?.saved_scope_id ?? null));
    const parameters = new URLSearchParams(window.location.search);
    if (value) parameters.set("experiment_id", value); else parameters.delete("experiment_id");
    window.history.replaceState(null, "", `/backtests/new?${parameters}`);
  };

  useEffect(() => {
    if (!executionId || !polling) return;
    const controller = new AbortController();
    let timer: number | undefined;
    const poll = async () => {
      try {
        const response = await loadExecution(controller.signal, executionId);
        setExecution(response);
        if (!TERMINAL_STATUSES.has(response.status) && !controller.signal.aborted) timer = window.setTimeout(() => { void poll(); }, 2_000);
        else if (TERMINAL_STATUSES.has(response.status)) setPolling(false);
      } catch (reason: unknown) {
        if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Execution status could not be loaded.");
      }
    };
    void poll();
    return () => { controller.abort(); if (timer !== undefined) window.clearTimeout(timer); };
  }, [executionId, polling]);

  const updateDraft = (update: Partial<Draft>) => { draftRevision.current += 1; setDraft((current) => current ? { ...current, ...update } : current); setPreflightResult(null); setDefinition(null); setMessage(""); setError(""); };
  const changeProfile = (kind: "strategy" | "risk", profileId: string) => {
    const profile = (kind === "strategy" ? catalogue?.strategy_profiles : catalogue?.risk_profiles)?.find((item) => item.profile_id === profileId);
    if (!profile) return;
    updateDraft(kind === "strategy" ? { strategy_profile_id: profile.profile_id, strategy_catalogue_version: profile.version, strategy_parameters: parameterDefaults(profile), strategy_implementation_lineage: null } : { risk_profile_id: profile.profile_id, risk_catalogue_version: profile.version, risk_parameters: parameterDefaults(profile), risk_implementation_lineage: null });
  };
  const compatibilityIssues = [strategy, risk].flatMap((profile) => {
    if (!profile || !draft?.data_scope) return [];
    const issues: string[] = [];
    if (!profile.supported_asset_classes.includes(draft.asset_class)) issues.push(`${profile.name} does not support ${draft.asset_class}. Choose a compatible profile or qualify another scope in Market data.`);
    if (!profile.supported_timeframes.includes(draft.timeframe)) issues.push(`${profile.name} does not support ${draft.timeframe}. Choose a compatible profile or qualify another timeframe in Market data.`);
    return issues;
  });
  const runPreflight = async () => {
    if (!draft || compatibilityIssues.length > 0 || !form.current?.reportValidity()) return;
    const revision = draftRevision.current;
    setBusy("Running preflight…"); setError(""); setMessage(""); setPreflightResult(null); setDefinition(null);
    try { const response = await preflight(AbortSignal.timeout(65_000), buildRequest(draft)); if (revision !== draftRevision.current) return; setPreflightResult(response); setMessage(response.valid ? "Preflight passed. Save the immutable definition to submit it." : "Preflight found issues. Fix them before saving."); }
    catch (reason) { if (revision === draftRevision.current) setError(reason instanceof Error ? reason.message : "Preflight could not be completed."); }
    finally { setBusy(""); }
  };
  const save = async () => {
    if (!draft || !preflightResult?.valid) return;
    const revision = draftRevision.current;
    setBusy("Saving immutable definition…"); setError("");
    try {
      const existing = retainedDefinition.current;
      const response = existing && existing.fingerprint === preflightResult.definition_fingerprint ? existing : await createDefinition(AbortSignal.timeout(65_000), buildRequest(draft));
      if (revision !== draftRevision.current) return;
      retainedDefinition.current = response;
      setDefinition(response);
      if (draftKey) writeDraft(draftKey, draft, { definitionId: response.definition_id, definitionRevision: response.revision, sourceExecutionId });
      setMessage(`Saved immutable definition revision ${response.revision}.`);
    }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Definition could not be saved."); }
    finally { setBusy(""); }
  };
  const submit = async () => {
    if (!definition || !experimentId) return;
    setBusy("Submitting execution…"); setError("");
    try {
      if (submissionKey.current?.definitionId !== definition.definition_id) submissionKey.current = { definitionId: definition.definition_id, revision: definition.revision, key: crypto.randomUUID() };
      const idempotencyKey = submissionKey.current.key;
      setSubmissionUncertain(true);
      if (draftKey && draft) writeDraft(draftKey, draft, { pendingSubmission: submissionKey.current, definitionId: retainedDefinition.current?.definition_id, definitionRevision: retainedDefinition.current?.revision, sourceExecutionId });
      const response = await submitExecution(AbortSignal.timeout(15_000), definition.definition_id, idempotencyKey, experimentId || undefined, submissionKey.current.revision, sourceExecutionId);
      if (draftKey && draft) writeDraft(draftKey, draft, { definitionId: definition.definition_id, definitionRevision: definition.revision, sourceExecutionId });
      submissionKey.current = null; setSubmissionUncertain(false);
      setExecution(response); setExecutionId(response.execution_id); setPolling(true); setMessage("Execution queued.");
      if (typeof window !== "undefined") window.history.replaceState(null, "", `/backtests/new?${new URLSearchParams({ execution_id: response.execution_id, ...(experimentId ? { experiment_id: experimentId } : {}), ...(draft?.data_scope ? { saved_scope_id: draft.data_scope.saved_scope_id } : {}) })}`);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Execution could not be submitted."); }
    finally { setBusy(""); }
  };
  const refreshExecution = async () => {
    if (!executionId) return;
    setBusy("Refreshing execution status…"); setError("");
    try { setExecution(await loadExecution(new AbortController().signal, executionId)); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Execution status could not be loaded."); }
    finally { setBusy(""); }
  };

  if (state === "loading") return <ConsoleShell><main className={styles.main}><p className={styles.loading} role="status">Loading backtest catalogue…</p></main></ConsoleShell>;
  if (state === "error" || !catalogue || !draft) return <ConsoleShell><main className={styles.main}><div className={styles.issueError} role="alert"><strong>Authoring unavailable</strong><span>{error || "Backtest catalogue could not be loaded."}</span><button className={styles.secondaryButton} type="button" onClick={() => { setError(""); setState("loading"); setCatalogueAttempt((attempt) => attempt + 1); }}>Retry</button></div></main></ConsoleShell>;

  const selectStep = (step: number) => {
    setActiveStep(step);
    document.getElementById(BUILD_STEPS[step]?.target ?? "definition-heading")?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return <ConsoleShell><div className={styles.shell}><main className={styles.main}>
    <div className={styles.heading}><div><p className={styles.eyebrow}>BACKTEST AUTHORING</p><h1>Define and run a local backtest</h1><p className={styles.subtitle}>Choose maintained strategy and risk profiles, validate the full replay scope, save an immutable definition, and observe its durable execution state.</p></div><a className={styles.secondaryButton} href="/backtests">Review published runs</a></div>
    {error && <div className={styles.issueError} role="alert"><strong>Request failed</strong><span>{error}</span></div>}
    <ExperimentPicker value={experimentId} onChange={chooseExperiment} disabled={Boolean(execution) || Boolean(busy) || submissionUncertain} />
    <section className={styles.panel} aria-labelledby="build-steps-heading">
      <div className={styles.sectionHeading}><div><p className={styles.eyebrow}>BUILD WIZARD</p><h2 id="build-steps-heading">Configure this experiment</h2></div><span className={styles.statusBadge}>{draft.data_scope ? draft.data_scope.name : "Choose a saved scope"}</span></div>
      <p className={styles.muted}>Work through the four decisions below. The selected experiment and saved Data scope stay attached while you configure the definition; preflight is required before an immutable revision can be saved.</p>
      <BuildStepper activeStep={activeStep} onSelect={selectStep} hasScope={Boolean(draft.data_scope)} hasLineage={Boolean(draft.strategy_implementation_lineage && draft.risk_implementation_lineage)} hasPreflight={Boolean(preflightResult?.valid)} hasDefinition={Boolean(definition)} />
    </section>
    {draftNotice && <p className={styles.issueWarning} role="status">{draftNotice}</p>}
    {identity && !executionId && <p className={styles.muted}>Unsubmitted settings are saved in this browser for {identity.principal} in {identity.scope}. Reload to resume; preflight is always checked again.</p>}
    {!identity && <p className={styles.muted}>Sign in on <Link href="/">Connection</Link> to retain a resumable setup in this browser.</p>}
    {submissionUncertain && <section className={styles.panel} aria-label="Interrupted submission"><p>Editing and experiment changes are paused until the original command receipt is recovered. Retrying uses the same definition and request key.</p><button className={styles.button} type="button" disabled={Boolean(busy) || !definition} onClick={() => void submit()}>Retry existing submission</button></section>}
    {!executionId && sourceExecution && sourceDefinition && <section className={styles.panel} aria-labelledby="source-heading"><h2 id="source-heading">New run from a retained execution</h2><p><a href={`/backtests?${new URLSearchParams({ experiment_id: sourceExecution.experiment_id ?? experimentId, execution_id: sourceExecution.execution_id, ...(sourceExecution.run_id ? { run_id: sourceExecution.run_id } : {}) })}`}>Open the retained source run</a> · definition revision {sourceExecution.definition_revision}. The source definition and results stay unchanged.</p><IdentityInspector entries={[{ label: "Source execution", value: sourceExecution.execution_id }, { label: "Source experiment", value: sourceExecution.experiment_id ?? "" }, { label: "Source run", value: sourceExecution.run_id ?? "" }]} /><h3>Changes from source</h3>{draft.data_scope && (() => { const changes = sourceChanges(sourceDefinition.definition, buildRequest(draft)); return changes.length ? <dl className={styles.normalizedGrid}>{changes.map((change) => <div key={change.label}><dt>{change.label}</dt><dd>Source: {formatJson(change.before)}<br />This setup: {formatJson(change.after)}</dd></div>)}</dl> : <p>No configuration changes. Queueing still requires fresh preflight and an explicit submission with a new request key.</p>; })()}</section>}
    {!executionId && <WorkflowGate required={["saved_scopes", "strategy_admission", "experiments", "definitions", "executions"]} worker>
    <form ref={form} onSubmit={(event) => event.preventDefault()}><fieldset disabled={submissionUncertain || Boolean(execution)} style={{ border: 0, padding: 0, margin: 0, minWidth: 0 }}>
    <section className={styles.panel} aria-labelledby="definition-heading"><div className={styles.sectionHeading}><div><p className={styles.eyebrow}>DEFINITION</p><h2 id="definition-heading">Replay scope</h2></div><span className={styles.statusBadge}>Catalogue {catalogue.catalogue_version}</span></div>
      {draft.data_scope ? <div className={styles.datasetMeta} role="status"><span><strong>Saved scope</strong> {draft.data_scope.name}</span><span>{draft.data_scope.asset_class} · {draft.data_scope.symbols.join(", ")} · {draft.data_scope.timeframe}</span><span>Evidence: {draft.data_scope.evidence_status}</span><span>Provider: {draft.data_scope.source_policy.provider}</span><IdentityInspector entries={[{ label: "Saved data scope", value: draft.data_scope.saved_scope_id }, { label: "Scope fingerprint", value: draft.data_scope.fingerprint }, { label: "Manifest artifact", value: draft.data_scope.manifest_artifact_id }, { label: "Quality artifact", value: draft.data_scope.quality_artifact_id }]} /></div> : <div className={styles.issueWarning} role="alert"><strong>No saved data scope selected</strong><span>Open <a href="/data">Market data</a>, save or reopen an exact scope, then choose “Use in experiment”.</span></div>}
      {!draft.data_scope && <SavedScopePicker experimentId={experimentId} sourceExecutionId={sourceExecutionId} />}
      {draft.data_scope && !execution && <details><summary>Choose another saved Data scope</summary><SavedScopePicker experimentId={experimentId} sourceExecutionId={sourceExecutionId} /></details>}
      <div className={styles.formGrid}><label>Display name<input aria-label="Display name" value={draft.display_name} onChange={(event) => updateDraft({ display_name: event.target.value })} /></label><label>Symbols<input aria-label="Symbols" readOnly={Boolean(draft.data_scope)} value={draft.symbols} onChange={(event) => updateDraft({ symbols: event.target.value })} /><small>Copied from the saved scope; selection is immutable during authoring.</small></label><label>Asset class<select aria-label="Asset class" disabled={Boolean(draft.data_scope)} value={draft.asset_class} onChange={(event) => updateDraft({ asset_class: event.target.value as Draft["asset_class"] })}><option value="crypto">Crypto</option><option value="stock">Stock</option></select></label><label>Timeframe<select aria-label="Timeframe" disabled={Boolean(draft.data_scope)} value={draft.timeframe} onChange={(event) => updateDraft({ timeframe: event.target.value })}><option value="1Min">1Min</option><option value="1Hour">1Hour</option><option value="1Day">1Day</option></select></label><label>Start (UTC)<input aria-label="Start UTC" readOnly={Boolean(draft.data_scope)} type="datetime-local" value={draft.start} onChange={(event) => updateDraft({ start: event.target.value })} /></label><label>End (UTC)<input aria-label="End UTC" readOnly={Boolean(draft.data_scope)} type="datetime-local" value={draft.end} onChange={(event) => updateDraft({ end: event.target.value })} /></label></div>
    </section>
    <section className={styles.panel} aria-labelledby="portfolio-heading"><h2 id="portfolio-heading">Capital, positions and benchmark</h2><p className={styles.muted}>Initial cash funds the replay. Initial positions are existing holdings within the saved symbols. The benchmark supplies a comparison basis.</p><div className={styles.formGrid}><label>Initial cash<input aria-label="Initial cash" type="number" min="0" step="any" value={draft.initial_cash} onChange={(event) => updateDraft({ initial_cash: Number(event.target.value) })} /></label><label>Benchmark<select aria-label="Benchmark" value={draft.benchmark_id} onChange={(event) => updateDraft({ benchmark_id: event.target.value as Draft["benchmark_id"] })}><option value="buy_hold">Buy and hold</option><option value="none">None</option></select></label></div>
      <h3>Initial positions</h3><p className={styles.muted}>Leave empty to start in cash. Quantities may be signed; average price is optional and records the starting cost basis.</p>
      {draft.initial_positions?.map((position, index) => <div className={styles.formGrid} key={index}>
        <label>Position symbol<select aria-label={`Position ${index + 1} symbol`} value={position.symbol} onChange={(event) => updateDraft({ initial_positions: draft.initial_positions?.map((item, itemIndex) => itemIndex === index ? { ...item, symbol: event.target.value } : item) })}>{draft.symbols.split(",").map((symbol) => symbol.trim()).filter(Boolean).map((symbol) => <option key={symbol} value={symbol}>{symbol}</option>)}</select></label>
        <label>Quantity<input aria-label={`Position ${index + 1} quantity`} type="number" step="any" required value={position.qty} onChange={(event) => updateDraft({ initial_positions: draft.initial_positions?.map((item, itemIndex) => itemIndex === index ? { ...item, qty: Number(event.target.value) } : item) })} /></label>
        <label>Average price<input aria-label={`Position ${index + 1} average price`} type="number" min="0" step="any" value={position.avg_price ?? ""} onChange={(event) => updateDraft({ initial_positions: draft.initial_positions?.map((item, itemIndex) => itemIndex === index ? { ...item, avg_price: event.target.value === "" ? null : Number(event.target.value) } : item) })} /></label>
        <button className={styles.secondaryButton} type="button" onClick={() => updateDraft({ initial_positions: draft.initial_positions?.filter((_, itemIndex) => itemIndex !== index) })}>Remove position {index + 1}</button>
      </div>)}
      <div className={styles.actions}><button className={styles.secondaryButton} type="button" disabled={!draft.symbols.trim()} onClick={() => updateDraft({ initial_positions: [...(draft.initial_positions ?? []), { symbol: draft.symbols.split(",")[0]!.trim(), qty: 0, avg_price: null }] })}>Add initial position</button></div>
    </section>
    <section className={styles.panel} aria-labelledby="profiles-heading"><div className={styles.sectionHeading}><div><p className={styles.eyebrow}>ALLOWLISTED PROFILES</p><h2 id="profiles-heading">Strategy and risk composition</h2></div></div>
      <div className={styles.profileGrid}><fieldset><legend>Strategy</legend><select aria-label="Strategy profile" value={draft.strategy_profile_id} onChange={(event) => changeProfile("strategy", event.target.value)}>{draft.strategy_profile_id.startsWith("registered:") && <option value={draft.strategy_profile_id}>Registered Python strategy</option>}{catalogue.strategy_profiles.map((profile) => <option value={profile.profile_id} key={profile.profile_id} disabled={profile.profile_id === "noop"}>{profile.name} · {profile.version}{profile.profile_id === "noop" ? " · unavailable: no maintained admission" : ""}</option>)}</select>{!draft.strategy_profile_id.startsWith("registered:") && <><ProfileSummary profile={strategy} /><ParameterEditor profile={strategy} values={draft.strategy_parameters} onChange={(name, value) => updateDraft({ strategy_parameters: { ...draft.strategy_parameters, [name]: value } })} /></>}<RegisteredStrategyPicker profileId={draft.strategy_profile_id} parameters={draft.strategy_parameters} onChange={updateDraft} /></fieldset><fieldset><legend>Risk manager</legend><select aria-label="Risk profile" value={draft.risk_profile_id} onChange={(event) => changeProfile("risk", event.target.value)}>{catalogue.risk_profiles.map((profile) => <option value={profile.profile_id} key={profile.profile_id} disabled={profile.profile_id === "noop"}>{profile.name} · {profile.version}{profile.profile_id === "noop" ? " · unavailable: no maintained admission" : ""}</option>)}</select><ProfileSummary profile={risk} /><ParameterEditor profile={risk} values={draft.risk_parameters} onChange={(name, value) => updateDraft({ risk_parameters: { ...draft.risk_parameters, [name]: value } })} /></fieldset></div>
      <p className={styles.muted}>No-op profiles have no maintained admission and cannot be executed here. Risk managers run in the displayed catalogue order; choose a published composition to change it.</p>
      {compatibilityIssues.length > 0 && <div className={styles.issueError} role="alert">{compatibilityIssues.map((issue) => <p key={issue}>{issue}</p>)}</div>}
    </section>
    <section className={styles.panel} aria-labelledby="lineage-heading"><h2 id="lineage-heading">Validate maintained implementations</h2><p className={styles.muted}>Validate the exact maintained source before preflight. Admission retains real implementation checks; it does not approve an experiment.</p><div className={styles.profileGrid}>
      {!draft.strategy_profile_id.startsWith("registered:") && <MaintainedImplementationPanel key={`strategy-${draft.strategy_profile_id}`} kind="strategy" profileId={draft.strategy_profile_id} onLineage={(lineage) => updateDraft({ strategy_implementation_lineage: lineage })} />}
      <MaintainedImplementationPanel key={`risk-${draft.risk_profile_id}`} kind="risk_manager" profileId={draft.risk_profile_id} onLineage={(lineage) => updateDraft({ risk_implementation_lineage: lineage })} />
    </div></section>
    <section className={styles.panel} aria-labelledby="assumptions-heading"><div className={styles.sectionHeading}><div><p className={styles.eyebrow}>EXECUTION BOUNDS</p><h2 id="assumptions-heading">Costs, execution and resource limits</h2></div></div>
      <div className={styles.formGrid}><p>Execution price: completed-bar close, with no execution delay.</p><label>Fixed fee per order<input aria-label="Fixed fee per order" type="number" min="0" step="any" value={draft.assumptions.fee_fixed_per_order} onChange={(event) => updateDraft({ assumptions: { ...draft.assumptions, fee_fixed_per_order: Number(event.target.value) } })} /><small>Cash charge per filled order, combined with the proportional fee.</small></label><label>Minimum fee<input aria-label="Minimum fee" type="number" min="0" step="any" value={draft.assumptions.fee_minimum} onChange={(event) => updateDraft({ assumptions: { ...draft.assumptions, fee_minimum: Number(event.target.value) } })} /><small>Floor applied to the combined order fee.</small></label><label>Fee (bps)<input aria-label="Fee basis points" type="number" min="0" step="any" value={draft.assumptions.fee_bps} onChange={(event) => updateDraft({ assumptions: { ...draft.assumptions, fee_bps: Number(event.target.value) } })} /></label><label>Slippage (bps)<input aria-label="Slippage basis points" type="number" min="0" step="any" value={draft.assumptions.slippage_bps} onChange={(event) => updateDraft({ assumptions: { ...draft.assumptions, slippage_bps: Number(event.target.value) } })} /></label><label>Max cycles<input aria-label="Maximum cycles" type="number" min="1" value={draft.resource_limits.max_cycles} onChange={(event) => updateDraft({ resource_limits: { ...draft.resource_limits, max_cycles: Number(event.target.value) } })} /></label><label>Max bars<input aria-label="Maximum bars" type="number" min="1" value={draft.resource_limits.max_bars} onChange={(event) => updateDraft({ resource_limits: { ...draft.resource_limits, max_bars: Number(event.target.value) } })} /></label><label>Timeout (seconds)<input aria-label="Timeout seconds" type="number" min="1" value={draft.resource_limits.timeout_seconds} onChange={(event) => updateDraft({ resource_limits: { ...draft.resource_limits, timeout_seconds: Number(event.target.value) } })} /></label></div><label className={styles.checkbox}><input type="checkbox" checked={draft.assumptions.allow_latest_prior_bar} onChange={(event) => updateDraft({ assumptions: { ...draft.assumptions, allow_latest_prior_bar: event.target.checked } })} /> Allow latest prior bar</label><label className={styles.checkbox}><input type="checkbox" checked={draft.assumptions.allow_price_carry_forward} onChange={(event) => updateDraft({ assumptions: { ...draft.assumptions, allow_price_carry_forward: event.target.checked } })} /> Allow price carry-forward</label>
    </section>

    <section className={styles.panel} aria-labelledby="preflight-heading"><div className={styles.sectionHeading}><div><p className={styles.eyebrow}>VALIDATE</p><h2 id="preflight-heading">Preflight and immutable save</h2></div><span className={styles.statusBadge}>{preflightResult ? (preflightResult.valid ? "Ready to save" : "Needs attention") : "Not run"}</span></div><p className={styles.muted}>Preflight preserves the selected scope, provider policy, manifest and quality evidence, then checks catalogue versions, exact implementation lineage, coverage, warmup and bounded resources before any definition or command write.</p><div className={styles.actions}><button className={styles.secondaryButton} type="button" onClick={() => void runPreflight()} disabled={Boolean(busy) || compatibilityIssues.length > 0 || !draft.data_scope || !draft.strategy_implementation_lineage || !draft.risk_implementation_lineage}>{busy === "Running preflight…" ? busy : "Run preflight"}</button><button className={styles.button} type="button" onClick={() => void save()} disabled={Boolean(busy) || !preflightResult?.valid}>{definition ? `Saved revision ${definition.revision}` : "Save immutable definition"}</button><button className={styles.button} type="button" onClick={() => void submit()} disabled={Boolean(busy) || !definition || !experimentId || Boolean(execution)}>{busy === "Submitting execution…" ? busy : execution ? "Execution submitted" : "Queue backtest"}</button></div>{preflightResult && <div className={styles.preflightResult}><IssueList response={preflightResult}/><IdentityInspector entries={[{ label: "Definition fingerprint", value: preflightResult.definition_fingerprint ?? "" }, { label: "Strategy implementation", value: preflightResult.normalized_definition?.strategy_implementation_lineage?.implementation_version_id ?? "" }, { label: "Strategy source hash", value: preflightResult.normalized_definition?.strategy_implementation_lineage?.source_hash ?? "" }, { label: "Risk implementation", value: preflightResult.normalized_definition?.risk_implementation_lineage?.implementation_version_id ?? "" }, { label: "Risk source hash", value: preflightResult.normalized_definition?.risk_implementation_lineage?.source_hash ?? "" }]}/>{preflightResult.normalized_definition && <div className={styles.normalized}><h3>Normalized definition</h3><dl className={styles.normalizedGrid}><div><dt>Symbols</dt><dd>{preflightResult.normalized_definition.symbols.join(", ")}</dd></div><div><dt>Replay window</dt><dd>{formatTimestamp(preflightResult.normalized_definition.start)} → {formatTimestamp(preflightResult.normalized_definition.end)}</dd></div><div><dt>Strategy composition</dt><dd>{preflightResult.normalized_definition.strategy_profile_id} · {preflightResult.normalized_definition.strategy_catalogue_version}</dd></div><div><dt>Strategy lineage</dt><dd>{preflightResult.normalized_definition.strategy_implementation_lineage ? "Recorded in the identity inspector" : "Not recorded"}</dd></div><div><dt>Strategy parameters</dt><dd>{formatJson(preflightResult.normalized_definition.strategy_parameters)}</dd></div><div><dt>Risk composition</dt><dd>{preflightResult.normalized_definition.risk_profile_id} · {preflightResult.normalized_definition.risk_catalogue_version}</dd></div><div><dt>Risk lineage</dt><dd>{preflightResult.normalized_definition.risk_implementation_lineage ? "Recorded in the identity inspector" : "Not recorded"}</dd></div><div><dt>Risk parameters</dt><dd>{formatJson(preflightResult.normalized_definition.risk_parameters)}</dd></div></dl></div>}{preflightResult.coverage.length > 0 && <div className={styles.coverage}><h3>Coverage</h3>{preflightResult.coverage.map((item) => <div className={styles.coverageRow} key={`${item.symbol}-${item.timeframe}`}><span>{item.symbol} · {item.timeframe}</span><span>{item.available && item.warmup_satisfied ? "Ready" : "Insufficient"}</span><small>{item.bar_count.toLocaleString()} bars · required from {formatTimestamp(item.required_start)} to {formatTimestamp(item.requested_end)}</small></div>)}</div>}</div>}{message && <p className={styles.success} role="status">{message}</p>}</section>

    </fieldset></form>
    </WorkflowGate>}
    {execution && experimentId && <p><a className={styles.secondaryButton} href={`/backtests/new?${new URLSearchParams({ experiment_id: experimentId, ...(draft.data_scope ? { saved_scope_id: draft.data_scope.saved_scope_id } : {}) })}`}>Configure another run in this experiment</a></p>}
    {execution && <ExecutionStatus execution={execution} savedScopeId={draft.data_scope?.saved_scope_id ?? null} polling={polling} onRefresh={() => void refreshExecution()} onStop={() => setPolling(false)} onResume={() => setPolling(true)} />}
  </main><footer className={styles.footer}><span>Console / local backtest scope</span><span>Durable command state</span></footer></div></ConsoleShell>;
}
