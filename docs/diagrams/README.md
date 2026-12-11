# Trader architecture diagrams

Use these diagrams with the [system architecture](../system_architecture.md) to trace ownership and failure behavior across a run.

| Question | Diagram |
| --- | --- |
| Which package owns each decision and which way do dependencies run? | [Component boundaries](components_boundaries.mmd) |
| When do strategy evaluation, risk checks and evidence recording happen in a cycle? | [Runtime sequence](sequence_runtime_cycle.mmd) |
| Which durable result can the Console show after a worker claims a run? | [Console execution states](state_console_execution.mmd) |
| How does an approved research input become evidence a reviewer can reopen? | [Research evidence flow](flow_research_evidence.mmd) |
