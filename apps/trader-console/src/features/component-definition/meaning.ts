import { exactReference, type ExactReference } from "../research-authoring/client";

/** Normalize source-free semantic/evidence dictionaries at the presentation boundary. */
export function record(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : {};
}
export function text(value: unknown): string { return typeof value === "string" ? value : ""; }
export function strings(value: unknown): string[] { return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : []; }
export function pins(value: unknown): ExactReference[] { return Array.isArray(value) ? value.map(exactReference).filter((item): item is ExactReference => Boolean(item)) : []; }
export function decimal(value: unknown): string {
  if (typeof value !== "string" && typeof value !== "number") return "—";
  const number = String(value);
  return /^-?\d+\.\d+$/.test(number) ? number.replace(/0+$/, "").replace(/\.$/, "") : number;
}

/** Shift a retained decimal fraction for display without recomputing allocation arithmetic. */
export function percent(value: unknown): string {
  if (typeof value !== "string" || !/^\d+(\.\d+)?$/.test(value)) return "—";
  const [whole, fraction = ""] = value.split(".");
  const integer = `${whole}${fraction.padEnd(2, "0").slice(0, 2)}`.replace(/^0+(?=\d)/, "");
  const remainder = fraction.slice(2).replace(/0+$/, "");
  return `${integer}${remainder ? `.${remainder}` : ""}%`;
}

export const materialFields = ["operation", "parameters", "input_contract", "output_contract", "numeric_policy", "missing_policy", "children"] as const;

/** Strip retained identity fields rather than translating or preserving obsolete request shapes. */
export function editableMeaning(definition: Record<string, unknown>): Record<string, unknown> {
  const fields = ["name", "purpose", "kind", ...materialFields, "field_origins", "unresolved_fields", "evidence_notes"];
  return Object.fromEntries(Object.entries(definition).filter(([key]) => fields.includes(key)));
}

function equalField(left: unknown, right: unknown): boolean {
  if (Object.is(left, right)) return true;
  if (Array.isArray(left) || Array.isArray(right)) {
    return Array.isArray(left) && Array.isArray(right) && left.length === right.length
      && left.every((value, index) => equalField(value, right[index]));
  }
  if (!left || !right || typeof left !== "object" || typeof right !== "object") return false;
  const entries = Object.entries(left);
  return entries.length === Object.keys(right).length
    && entries.every(([key, value]) => Object.hasOwn(right, key) && equalField(value, record(right)[key]));
}

export function revisedMeaning(original: Record<string, unknown>, changes: Record<string, unknown>, rationale: string): Record<string, unknown> {
  const result = { ...editableMeaning(original), ...changes };
  const origins = { ...record(original.field_origins) };
  for (const key of materialFields) {
    if (!origins[key] || !equalField(original[key], result[key])) {
      origins[key] = { origin: "operator_specified", reference: rationale };
    }
  }
  result.field_origins = origins;
  result.unresolved_fields = strings(original.unresolved_fields).filter(field => {
    const parts = field.split(".");
    const atField = (data: Record<string, unknown>) => parts.reduce<unknown>((value, part) => record(value)[part], data);
    return equalField(atField(original), atField(result));
  });
  return result;
}
