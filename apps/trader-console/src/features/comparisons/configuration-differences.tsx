import type { ComparisonEvidence, Definition } from "./client";
import styles from "./workspace.module.css";
import { IdentityInspector } from "../shell/identity-inspector";

type Configuration = NonNullable<ComparisonEvidence["configuration"]>["definition"];
type Row = { label: string; value: (config: Configuration) => unknown };
const fields: Row[] = [
  { label: "Strategy", value: (config) => config.strategy_profile_id },
  { label: "Strategy catalogue version", value: (config) => config.strategy_catalogue_version },
  { label: "Strategy implementation", value: (config) => config.strategy_implementation_lineage?.implementation_version_id },
  { label: "Strategy source hash", value: (config) => config.strategy_implementation_lineage?.source_hash },
  { label: "Risk profile", value: (config) => config.risk_profile_id },
  { label: "Risk catalogue version", value: (config) => config.risk_catalogue_version },
  { label: "Risk implementation", value: (config) => config.risk_implementation_lineage?.implementation_version_id },
  { label: "Risk source hash", value: (config) => config.risk_implementation_lineage?.source_hash },
  { label: "Saved data scope", value: (config) => config.data_scope.saved_scope_id },
  { label: "Data scope fingerprint", value: (config) => config.data_scope.fingerprint },
  { label: "Provider policy", value: (config) => config.data_scope.source_policy },
  { label: "Data manifest", value: (config) => config.data_scope.manifest_artifact_id },
  { label: "Data quality report", value: (config) => config.data_scope.quality_artifact_id },
  { label: "Asset class", value: (config) => config.asset_class },
  { label: "Symbols", value: (config) => config.symbols },
  { label: "Timeframe", value: (config) => config.timeframe },
  { label: "Replay start (UTC)", value: (config) => config.start },
  { label: "Replay end (UTC)", value: (config) => config.end },
  { label: "Initial cash", value: (config) => config.initial_cash },
  { label: "Initial positions", value: (config) => config.initial_positions },
  { label: "Benchmark", value: (config) => config.benchmark_id },
];
function shown(value: unknown): string {
  return value === undefined || value === null ? "Unavailable" : typeof value === "object" ? JSON.stringify(value) : String(value);
}

/** Compare explicit submitted configuration fields; eligibility remains server-owned. */
export function ConfigurationDifferences({ selection, details }: { selection: Definition; details: ComparisonEvidence[] }) {
  const configurations = selection.run_ids.map((runId) => ({ runId, revision: details.find((detail) => detail.run.run_id === runId)?.configuration }));
  const known = configurations.flatMap(({ revision }) => revision ? [revision.definition] : []);
  const parameters = (kind: "strategy" | "risk"): Row[] => [...new Set(known.flatMap((config) => Object.keys((kind === "strategy" ? config.strategy_parameters : config.risk_parameters) ?? {})))].sort().map((name) => ({ label: `${kind === "strategy" ? "Strategy" : "Risk"} parameter · ${name}`, value: (config) => (kind === "strategy" ? config.strategy_parameters : config.risk_parameters)?.[name] }));
  const assumptions: Row[] = [...new Set(known.flatMap((config) => Object.keys(config.assumptions ?? {})))].sort().map((name) => ({ label: `Execution · ${name}`, value: (config) => config.assumptions?.[name as keyof NonNullable<Configuration["assumptions"]>] }));
  const limits: Row[] = [...new Set(known.flatMap((config) => Object.keys(config.resource_limits ?? {})))].sort().map((name) => ({ label: `Resource limit · ${name}`, value: (config) => config.resource_limits?.[name as keyof NonNullable<Configuration["resource_limits"]>] }));
  const rows = [...fields, ...parameters("strategy"), ...parameters("risk"), ...assumptions, ...limits];
  const changed = rows.filter((row) => new Set(known.map((config) => shown(row.value(config)))).size > 1);
  const table = (caption: string, displayed: Row[]) => <div className={styles.metricTable}><table><caption>{caption}</caption><thead><tr><th scope="col">Setting</th>{configurations.map(({ runId, revision }) => <th key={runId} scope="col">{revision?.definition.strategy_profile_id ?? "Selected run"}{runId === selection.reference_run_id ? " · reference" : ""}</th>)}</tr></thead><tbody>{displayed.map((row) => <tr key={row.label}><th scope="row">{row.label}</th>{configurations.map(({ runId, revision }) => <td key={runId}>{revision ? shown(row.value(revision.definition)) : "Unavailable: no exact retained configuration"}</td>)}</tr>)}</tbody></table></div>;
  return <section className={styles.panel} aria-labelledby="configuration-differences-title"><h2 id="configuration-differences-title">Configuration differences</h2>
    <p className={styles.subtitle}>These are the exact executed definition revisions. Changed settings do not determine eligibility; the server compares the recorded scientific and accounting scope.</p>
    {configurations.map(({ runId, revision }) => <div className={styles.contextLine} key={runId}><span>{revision?.definition.strategy_profile_id ?? "Selected run"}: {revision ? `revision ${revision.revision}` : "Exact retained configuration unavailable. Historical provenance is not inferred."}</span><IdentityInspector entries={[{ label: "Run", value: runId }, { label: "Definition", value: revision?.definition_id ?? "" }, { label: "Definition fingerprint", value: revision?.fingerprint ?? "" }]} /></div>)}
    {known.length < 2 ? <p className={styles.warning}>At least two exact retained configurations are needed to show changed settings.</p> : changed.length === 0 ? <p className={styles.message}>No changed settings in the available exact configurations.</p> : table("Changed settings", changed)}
    {known.length > 0 && <details><summary>Inspect exact configuration and unchanged settings</summary>{table("Exact submitted settings", rows)}</details>}
    <p className={styles.subtitle}>A period change can alter loaded lookback history and therefore the producer scope fingerprint. Changed window, source, benchmark or accounting basis remains excluded when the canonical scope differs. Missing scope fingerprints remain unavailable.</p>
  </section>;
}
