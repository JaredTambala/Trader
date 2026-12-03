# Trader Console API

A researcher who varies a trading rule needs to know which inputs changed and which account result belongs to each variation. The Console API lets a client select retained equity data, save a definition, request execution and reopen the evidence under stable identities. It is the HTTP boundary used by the [Trader Console](../trader_console/index.md). An API process serves one configured environment and scope.

## Core concepts

**A hypothesis gives the work a research question.** An authenticated owner can save an immutable brief revision, inspect a versioned component and compare admitted implementations for compatibility. Saving the resulting candidate binds those choices to evidence. A protocol proposal carries the proposed study to a human reviewer. An approval records the decision about that exact proposal. A separate command admits it for execution.

**A scope identifies the data.** A chart of recent prices can suggest a question. Reproducing the question requires the underlying capture, symbols, timeframe and UTC interval. A saved data scope records that selection and its qualification evidence. Revalidating it can expose missing or incompatible inputs before the client requests another run.

**A definition identifies the proposed test.** The catalogue supplies the strategy and risk profiles the server admits. A client submits the scope, profile parameters, starting account and execution assumptions for preflight. Preflight normalises and validates the draft. Saving it produces an identifiable revision. Changing a parameter creates work that a researcher can distinguish from repeating the same definition.

**A command identifies the request.** A named experiment can exist before any run does. Its execution command points to an immutable definition and has its own identity and state. The producer assigns the result to a run. A failure before publication can leave a command to inspect and no producer result. Keep the experiment, execution and run identifiers together when carrying a result into a comparison.

## Architecture

Follow a request for `GET /api/runs/{run_id}/comparison-evidence`. The router resolves the exact run ID and scope. The resource service asks the repository for bounded projections, then translates the rows into the response model. The repository reads the producer's published relations. A lookup can find a run even if a later review or data-scope projection is missing. The response preserves missing evidence. An unavailable metric cannot establish a zero return.

The same boundary admits commands through a different path. The execution service records a queued request using an idempotency key. A separately running worker claims it under a lease and executes the saved definition. Submitting the same request with the same identity lets the client recover its receipt after a lost response. Submitting a fresh key can create new work. The API process can remain responsive while a command waits for a worker.

In a named experiment, the executor establishes run membership before handing the definition to the producer. A later failure updating that membership can leave a committed run and a publication warning. Reopen the command and its recorded producer run before deciding to repeat the study. An unresolved producer outcome requires reconciliation. A timed-out HTTP request alone cannot settle the question.

## Functions

| Researcher question | HTTP operation | What to retain or inspect |
| --- | --- | --- |
| Which environment am I reading? | `GET /api/context`, `GET /health/live`, `GET /health/ready` | The configured context, process liveness and database admission answer separate questions. Check the relevant workflow prerequisites before queueing work. |
| Which idea and rule did I select? | `GET /api/hypothesis-briefs/{brief_id}` and `GET /api/library/components/{definition_id}` | Reopen the intended brief revision, definition, check evidence and human decision before constructing a candidate. |
| What did the reviewer authorise? | `GET /api/protocol-proposals/{proposal_id}` and `POST /api/protocol-proposals/{proposal_id}/decisions` | Inspect the exact proposal, then record approval, denial or a revision request. Execution has its own admission. |
| What inputs can I use? | `GET /api/backtests/catalogue` and `GET /api/data-scopes/{saved_scope_id}` | Reopen the actual saved scope and select compatible strategy and risk profiles. |
| Is this definition admissible? | `POST /api/backtests/preflight`, then `POST /api/backtests/definitions` | Inspect the validation result before saving a revision. Neither operation requests execution. |
| What happened to my request? | `POST /api/backtests/executions`, then `GET /api/backtests/executions/{execution_id}` | Keep the original key, execution identity, status, failure or warning, and any producer run identity. |
| Can I compare these results? | `GET /api/experiments/{experiment_id}/runs` and `GET /api/runs/{run_id}/comparison-evidence` | Check membership, eligibility, comparable inputs, completion and retained evidence before interpreting a difference. |

For an adopted component, the Library detail response can include `originating_conversation_id`. The API uses the exact definition, implementation and check named in the human adoption receipt. It returns an identity only when a single conversation in the caller’s scope contains the matching Engineering reply or the system result of an explicit saved-candidate check. A client can then reopen the component and read the public turns together. A null identity leaves the saved component available for review. Before adoption, the lookup uses the most recent check. `checked_workspace_id` identifies a unique matching candidate in the connected editor. Only the folder identity crosses the API.

A saved comparison view records selection intent. Reopening it reevaluates the selection against current evidence. A note attached to a run records the researcher's observation. Neither saving the view nor writing a note establishes that a strategy has an exploitable edge.

The [API reference](api.md) lists the HTTP operations and the Python objects responsible for composition, submission, worker execution and readback. The [Research manual](../trader_research/index.md) covers the research services and evidence returned by governed studies.
