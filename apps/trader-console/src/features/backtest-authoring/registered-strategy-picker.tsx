"use client";

import { useEffect, useState } from "react";
import { loadRegisteredStrategies, registeredStrategyPatch, type RegisteredStrategyOption, type RegisteredStrategyPatch } from "./registered-strategies-client";
import styles from "./backtest-authoring-workspace.module.css";
import { IdentityInspector } from "../shell/identity-inspector";

type Parameter = { type?: string; default?: unknown; enum?: unknown[]; minimum?: number; maximum?: number; description?: string };

export function RegisteredStrategyPicker({ profileId, parameters, onChange }: {
  profileId: string;
  parameters: Record<string, unknown>;
  onChange: (patch: RegisteredStrategyPatch) => void;
}) {
  const [page, setPage] = useState<Awaited<ReturnType<typeof loadRegisteredStrategies>> | null>(null);
  const [offset, setOffset] = useState(0);
  const [retry, setRetry] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [retained, setRetained] = useState<RegisteredStrategyOption | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    loadRegisteredStrategies(controller.signal, offset).then((value) => {
      if (!controller.signal.aborted) { setPage(value); setError(null); }
    }).catch((reason: unknown) => {
      if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Registered strategies are unavailable.");
    });
    return () => controller.abort();
  }, [offset, retry]);

  const selected = page?.items.find((item) => item.lineage?.profile_id === profileId) ?? (retained?.lineage?.profile_id === profileId ? retained : null);
  const properties = (selected?.parameter_schema?.properties ?? {}) as Record<string, Parameter>;
  const bounds = selected?.resource_bounds ?? {};
  const required = (selected?.parameter_schema?.required ?? []) as string[];
  const updateParameter = (name: string, value: unknown) => {
    if (selected) onChange(registeredStrategyPatch(selected, { ...parameters, [name]: value }));
  };

  return <div aria-label="Registered Python strategies">
    <h3>Registered Python strategy</h3>
    <p className={styles.muted}>Choose a version registered from your repository or notebook. Its exact source, admission and isolated worker limits stay pinned to this run.</p>
    {error && <p role="alert">{error} <button type="button" className={styles.secondaryButton} onClick={() => setRetry((value) => value + 1)}>Retry registered strategies</button></p>}
    {!page && !error && <p role="status">Loading registered strategies…</p>}
    {page && <>
      <label>Registered strategy version<select aria-label="Registered strategy version" value={selected?.implementation_version_id ?? ""} onChange={(event) => {
        const option = page.items.find((item) => item.implementation_version_id === event.target.value);
        if (option) { setRetained(option); onChange(registeredStrategyPatch(option)); }
      }}><option value="">Choose a registered version</option>{page.items.map((option) => <option key={option.implementation_version_id} value={option.implementation_version_id} disabled={!option.lineage || option.execution_profile !== "linux_bwrap" || option.status !== "admitted"}>
        {option.name}{option.lineage ? ` · ${option.lineage.implementation_version}` : ""}{!option.lineage || option.execution_profile !== "linux_bwrap" ? " · unavailable for isolated execution" : ""}
      </option>)}</select></label>
      {page.items.length === 0 && <p>No registered Python strategy versions are available. Register and validate one from Python, then retry.</p>}
      <div className={styles.actions}><button type="button" className={styles.secondaryButton} disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 20))}>Previous strategies</button><button type="button" className={styles.secondaryButton} disabled={!page.page.has_more} onClick={() => setOffset(offset + 20)}>More strategies</button></div>
      {page.items.filter((option) => option.blockers.length).map((option) => <p key={option.implementation_version_id}>{option.name}: {option.blockers.join("; ")}</p>)}
    </>}
    {profileId.startsWith("registered:") && !selected && <p role="status">The saved exact registered selection is retained. Find its version in these pages to edit parameters; preflight rechecks its current admission before saving.</p>}
    {selected?.lineage && <>
      <p>Version {selected.lineage.implementation_version} · admission {selected.lineage.validation_report.status}. Lookback and per-symbol or whole-universe scope are verified by the isolated factory during preflight.</p>
      <p className={styles.datasetMeta}>Source and validation evidence recorded</p>
      <IdentityInspector entries={[{ label: "Implementation version", value: selected.implementation_version_id }, { label: "Source hash", value: selected.lineage.source_hash }, { label: "Validation", value: selected.lineage.implementation_validation_id }]} />
      {selected.lineage.validation_report.warnings.map((warning) => <p key={warning}>{warning}</p>)}
      <div className={styles.parameterGrid}>{Object.entries(properties).map(([name, spec]) => {
        const value = parameters[name] ?? spec.default ?? "";
        return <label className={styles.parameter} key={name}><span>{name}{required.includes(name) ? " (required)" : ""}</span>
          {spec.enum ? <select aria-label={`Registered parameter ${name}`} value={String(spec.enum.findIndex((option) => option === value))} onChange={(event) => updateParameter(name, spec.enum?.[Number(event.target.value)])}><option value="-1">Choose a value</option>{spec.enum.map((option, index) => <option value={String(index)} key={index}>{String(option)}</option>)}</select>
            : spec.type === "boolean" ? <input aria-label={`Registered parameter ${name}`} type="checkbox" checked={value === true} onChange={(event) => updateParameter(name, event.target.checked)} />
            : <input aria-label={`Registered parameter ${name}`} type={spec.type === "number" || spec.type === "integer" ? "number" : "text"} step={spec.type === "integer" ? 1 : "any"} min={spec.minimum} max={spec.maximum} value={String(value)} onChange={(event) => updateParameter(name, spec.type === "number" || spec.type === "integer" ? event.target.value === "" ? "" : Number(event.target.value) : event.target.value)} />}
          {spec.description && <small>{spec.description}</small>}
        </label>;
      })}</div>
      <p className={styles.muted}>Isolated execution · request deadline {String(bounds.request_timeout_seconds ?? "default")} seconds · total runtime {String(bounds.wall_time_seconds ?? "default")} seconds · memory limit {typeof bounds.memory_bytes === "number" ? `${bounds.memory_bytes / 1024 / 1024} MiB` : "pinned default"}.</p>
    </>}
  </div>;
}
