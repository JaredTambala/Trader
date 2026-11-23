import { Fragment } from "react";
import { record, strings, text } from "./meaning";
import styles from "./domain.module.css";

function sourceLabel(reference: string) {
  try {
    const binding = record(JSON.parse(reference));
    if (typeof binding.source_id === "string" && typeof binding.chunk_id === "string") {
      return `${binding.source_id} · ${binding.chunk_id}`;
    }
  } catch {
    // An unverified proposal can carry a malformed source reference.
  }
  return "Unresolved source reference";
}

export function DefinitionEvidence({ definition }: { definition: Record<string, unknown> }) {
  const notes = strings(definition.evidence_notes);
  const origins = Object.entries(record(definition.field_origins));
  if (!origins.length && !notes.length) return null;
  return <details className={styles.interface}><summary>Field origins and evidence</summary>
    <dl className={styles.rules}>{origins.map(([field, raw]) => {
      const { origin, reference } = record(raw);
      return <Fragment key={field}><dt>{field.replaceAll("_", " ")}</dt>
        <dd>{origin === "source_supported" ? `Cited source · ${sourceLabel(text(reference))}`
          : origin === "operator_specified" ? "Operator specified" : origin === "trader_proposed" ? "Trader proposed" : "Unresolved origin"}</dd>
      </Fragment>;
    })}</dl>
    {notes.map((note, index) => <p key={index}>{note}</p>)}
  </details>;
}
