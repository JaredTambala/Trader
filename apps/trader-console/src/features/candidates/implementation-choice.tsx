import type { ImplementationOption, ComparisonRequest } from "./client";
import styles from "./candidate-workspace.module.css";

type SchemaField = { type?: string; title?: string; description?: string; default?: unknown; enum?: unknown[]; minimum?: number; maximum?: number; items?: { type?: string } };
export type Choice = { identity: string; parameters: Record<string, unknown>; portfolioMode: string; capabilities: string };
export const emptyChoice = (): Choice => ({ identity: "", parameters: {}, portfolioMode: "", capabilities: "" });
function schema(option: ImplementationOption): { properties: Record<string, SchemaField>; required: string[] } {
  const value = option.parameter_schema as { properties?: Record<string, SchemaField>; required?: string[] };
  return { properties: value.properties ?? {}, required: value.required ?? [] };
}
export function selectedChoice(option: ImplementationOption): Choice {
  const parameters: Record<string, unknown> = {};
  for (const [key, field] of Object.entries(schema(option).properties)) if (field.default !== undefined) parameters[key] = field.default;
  return { ...emptyChoice(), identity: option.implementation_version_id, parameters };
}
export function selection(options: ImplementationOption[], choice: Choice): ComparisonRequest["strategy"] {
  const item = options.find((option) => option.implementation_version_id === choice.identity);
  if (!item?.selection || item.status !== "admitted") throw new Error("Choose an independently admitted exact implementation.");
  return { ...item.selection, parameters: choice.parameters };
}
export function requirements(choice: Choice): ComparisonRequest["requirements"] {
  return { portfolio_mode: choice.portfolioMode.trim() || null, required_capabilities: choice.capabilities.split(",").map((x) => x.trim()).filter(Boolean) };
}
export function ImplementationChoice({ label, options, value, onChange }: { label: string; options: ImplementationOption[]; value: Choice; onChange: (value: Choice) => void }) {
  const selected = options.find((option) => option.implementation_version_id === value.identity);
  function parameter(key: string, next: unknown) { onChange({ ...value, parameters: { ...value.parameters, [key]: next } }); }
  return <section className={styles.choice}>
    <label className={styles.field}>{label}<select required value={value.identity} onChange={(event) => { const item = options.find((x) => x.implementation_version_id === event.target.value); onChange(item ? selectedChoice(item) : emptyChoice()); }}>
      <option value="">Choose an admitted version</option>
      {options.map((item) => <option key={item.implementation_version_id} value={item.implementation_version_id} disabled={item.status !== "admitted"}>{item.name} · {item.implementation_version_id}{item.status !== "admitted" ? " · unavailable" : ""}</option>)}
    </select></label>
    {options.filter((x) => x.status !== "admitted").map((x) => <p key={x.implementation_version_id} className={styles.muted}>{x.name}: {x.blockers.join("; ")}</p>)}
    {selected && <>
      <p className={styles.identity}>Source: {selected.selection?.source_hash}<br />Admission: {selected.selection?.implementation_validation_id}</p>
      <p className={styles.muted}>Declared portfolio mode: {selected.portfolio_mode ?? "Unknown"}. Capabilities: {selected.capabilities.join(", ") || "None declared"}.</p>
      <div className={styles.grid}>
        <label className={styles.field}>{label} required portfolio mode<input required value={value.portfolioMode} placeholder="e.g. single_asset" onChange={(event) => onChange({ ...value, portfolioMode: event.target.value })} /></label>
        <label className={styles.field}>{label} required capabilities<input required value={value.capabilities} placeholder="Comma-separated requirements" onChange={(event) => onChange({ ...value, capabilities: event.target.value })} /><small>Declare what this hypothesis requires. Unknown requirements cannot pass comparison.</small></label>
        {Object.entries(schema(selected).properties).map(([key, field]) => {
          const fieldLabel = `${label}: ${field.title ?? key}`;
          const required = schema(selected).required.includes(key);
          if (field.enum) return <label className={styles.field} key={key}>{fieldLabel}<select required={required} value={String(value.parameters[key] ?? "")} onChange={(event) => parameter(key, field.enum?.find((x) => String(x) === event.target.value))}><option value="">Choose</option>{field.enum.map((x) => <option key={String(x)} value={String(x)}>{String(x)}</option>)}</select><small>{field.description}</small></label>;
          if (field.type === "boolean") return <label className={styles.field} key={key}>{fieldLabel}<select required={required} value={value.parameters[key] === undefined ? "" : String(value.parameters[key])} onChange={(event) => parameter(key, event.target.value === "" ? undefined : event.target.value === "true")}><option value="">Choose</option><option value="true">True</option><option value="false">False</option></select><small>{field.description}</small></label>;
          if (!["string", "number", "integer"].includes(field.type ?? "")) return <p key={key} role="alert">{fieldLabel}: this parameter type is not supported by this form. Choose another admitted implementation.</p>;
          const numeric = field.type !== "string";
          return <label className={styles.field} key={key}>{fieldLabel}<input required={required} type={numeric ? "number" : "text"} step={field.type === "integer" ? "1" : "any"} min={field.minimum} max={field.maximum} value={String(value.parameters[key] ?? "")} onChange={(event) => parameter(key, event.target.value === "" ? undefined : numeric ? Number(event.target.value) : event.target.value)} /><small>{field.description}</small></label>;
        })}
      </div>
    </>}
  </section>;
}
