# `trader_agents`

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

Trader’s research Supervisor turns an operator’s brief into bounded work for Data, Quantitative Methods or Strategy Engineering. For example, an operator can ask whether there are enough usable bars for a strategy. The Supervisor can delegate that question to Data. The host limits the scope of the read; the specialist returns evidence; the Supervisor reopens it before answering the operator. A different brief, such as defining a momentum signal, can raise a mathematical choice that only the operator can settle.

Install `uv sync --extra agents` in the checkout, or use the `full` development environment. The agent extra includes the numerical packages that Engineering records with each Python implementation.
The first lesson inspects the local installation before introducing a provider, MCP server or database.

## Learning path

| Chapter | What you should be able to explain |
| --- | --- |
| 1. [Inspect a session and its participants](docs/tutorial.md) | Identify the session purpose, selected programme, eligible specialists and what discovery actually offered. Use the [glossary](docs/glossary.md) and [architecture](docs/architecture.md) for domain terms and control flow. |
| 2. [Decide who may act](docs/roles_and_authority.md) | Trace one bounded request from the [Supervisor](docs/coordinator.md) to a [specialist](docs/specialists.md), then identify the evidence and any human decision needed to continue. |
| 3. [Follow a proposal through dispatch](docs/model_runtime.md#multiple-tool-proposals-in-one-response) | Predict which of two proposed writes could receive a grant. Find the last [SDK authority check](docs/mcp_integration.md#model-choice-to-real-mcp-execution) before a write can reach its owner. |
| 4. [Recover from an uncertain outcome](docs/checkpointing_and_recovery.md#after-a-candidate-write-loses-its-reply) | Connect the retained [public contract](docs/contracts.md) to the right owner’s journal and current workspace bytes. Decide whether to resume, inspect or stop. |
| 5. [Embed and evaluate the runtime](docs/usage.md) | Drive the Python or CLI lifecycle, interpret an operator decision, and judge what a [qualification result](docs/qualification.md) establishes for one frozen programme and profile. |

## Boundaries

In a strategy session, the model-backed Coordinator agenda records which questions to delegate. The structured
specialist returns carry the findings and exact evidence references. The Supervisor uses canonical artifact reads
and digest checks before recording its decision. A proposed inventory read alone cannot settle the operator’s
question about coverage.

Models interpret briefs, propose actions, select specialists and review returned evidence. The host validates the public decisions, supplies the executable identity, accounts for the grant and checks current authority. LangGraph retains bounded state between those steps. Research services reached through MCP own the records and checks. Only the Supervisor addresses the user. This separation keeps agents outside live trading, broker control and direct platform access.

In a component conversation Methods can return an attributed question or a proposition with formal checks. The selected definition carries the Supervisor’s evidence notes. An answer stays linked to its original question and revision. The operator can continue a failed answer with **Propose a change**, or recover a failed final review by selecting the saved proposal and choosing **Explain this**. Explanations use their own operational writer and saved snapshot. A fresh proposal can start in the same conversation. A stopped attempt stays attributable.

Accepting an exact meaning, authorising work and adopting a checked implementation are separate human commands. With an implementation grant, Engineering can compare a sole catalogue match, then reuse, adapt or author as the evidence permits. A verified blocker goes back to the Supervisor for explanation. The programme and tool registration describe what is installed. The [role policy](docs/roles_and_authority.md) gives the actual decision boundary for a turn.

For an operating session, a PostgreSQL writer fences mutations. A competing process sees a busy session. After losing its connection the former writer can no longer issue tools or save checkpoints. An external operation may already have committed; the [recovery procedure](docs/checkpointing_and_recovery.md) identifies the evidence required to proceed. CLI results go to stdout. Operator events go to stderr, with INFO for public progress and DEBUG for accounting and checkpoint detail. MCP child stdout belongs to JSON-RPC. Human and JSON-lines logs share the same bounded public fields and redaction.

The retained UJ-09 review graph can be cited by a human decision using its graph digest and exact review revisions; an isolated PostgreSQL verifier reopens that decision in another process. For a different kind of evidence, the [qualification history](docs/qualification.md#current-status) explains the bounded source24 GPT‑5.5 Methods read and four Supervisor cases, the source25 continuation that retained a momentum definition and independently checked cases, the failed and superseded attempts, and what remains open for hosted judgement and the Console journey.

## Source layout

The package tree expresses durable control responsibilities rather than development phases:

- `application/` composes the runtime and owns the CLI lifecycle boundary.
- `contracts/` defines public state, decisions, evidence references, and normalized session inputs.
- `coordination/` owns the Coordinator graph and dependency-aware scheduler.
- `specialists/` contains the Data Research, Strategy Engineering and Quantitative Methods model/tool loops.
- `model_runtime/` owns provider clients, admitted profiles, agent programs, and strict structured output.
- `mcp/` owns the code-side catalogue, authorization policy, role-scoped execution, and transport client.
- `checkpointing/` owns bounded LangGraph state plus the PostgreSQL saver adapter.
- `observability/` owns semantic events, public projections, emission, retained qualification trajectories, common backend console
  projection, and trace sinks.

Only `trader_agents.__init__` is a public convenience facade. The responsibility packages are canonical internal
locations; the removed flat module paths are not compatibility entry points.

The [programme instructions](docs/model_runtime.md#reading-and-maintaining-agent-instructions) share canonical glossary paragraphs selected for each role and operation. Changing a prompt changes the programme a future run must qualify. The target charters live in the design records. This manual describes the implemented boundary and its observed limits.
