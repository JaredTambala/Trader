# Behavioural diagram conventions

Diagrams are reviewable source files, not exported screenshots. Each `.mmd` file is included into the published site
with a Mermaid fence and starts with comments naming the implementation source and the scope shown. Keep the source
beside the owning documentation under `docs/diagrams/`; update it in the same change as the code or contract it explains.

## Choose a diagram by the question

| Diagram | Use it when the reader needs to understand | Example |
| --- | --- | --- |
| Sequence | Call order, participants, waits, and failure returns across one scenario | [`sequence_runtime_cycle.mmd`](sequence_runtime_cycle.mmd) follows a runtime decision cycle from market data to evidence. |
| State | Allowed lifecycle states and the events that move an object between them | [`state_console_execution.mmd`](state_console_execution.mmd) names the durable Console execution outcomes. |
| Flow or data lineage | Transformation, validation, ownership, and blocked or discarded outputs | [`flow_research_evidence.mmd`](flow_research_evidence.mmd) follows an approved input into deterministic evidence. |
| Component | Package or service boundaries and dependency direction | [`components_boundaries.mmd`](components_boundaries.mmd) reflects the dependency map in [`system_architecture.md`](../system_architecture.md). |

Use a diagram only when it explains a real implementation or contract. Do not add a diagram for decoration, and do not
show speculative future paths as implemented behavior. Keep node labels concrete, preserve source ownership, and show
failure or blocked outcomes when they change what a caller can trust. A useful diagram must let a reader answer four
questions without opening another architecture page: which function or worker acts, what data crosses the boundary, what
state or evidence changes, and what happens when the boundary rejects or loses ownership.

## Create and review one

1. Identify the owning source and the reader's question. Write `%% Source:` and `Scope:` comments in the `.mmd` file.
2. Name the implementation function, worker, or contract at each meaningful step. Label messages with the real payload,
   event, lock, lease, or state transition rather than generic verbs such as “process” or “handle”.
3. Model the bounded behavior: sequence participants and returns, state transitions and triggers, flow outputs and
   blockers, or components and dependency arrows. Include the normal path and every failure path that changes evidence,
   authority, persistence, or retry behavior.
4. Include the source with `--8<-- "diagrams/name.mmd"` in the owning Markdown page. The included file contains the
   complete fenced Mermaid block so it remains editable outside the rendered site.
5. Run `uv run python tests/cross_package/documentation/support/validate_mermaid.py` and the strict MkDocs build. Review
   the rendered page and compare every arrow or transition with the named source before merging.

The validator checks every Mermaid source and fenced block for a supported declaration, balanced delimiters, unique node
identifiers, and malformed arrows. It is a structural gate; semantic accuracy remains a code-review responsibility.
