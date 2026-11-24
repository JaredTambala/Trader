# `trader_agents`

Trader's agent runtime turns a research session or a component-authoring brief into decisions by the Supervisor and bounded work by its specialists.

An engineer investigating an agent run usually knows what the model requested and what the operator saw. To find out what changed, follow one candidate-file write. Start with [who can authorise the work](docs/roles_and_authority.md#accepted-retrieval-target-and-current-boundary), predict [which proposal can become a command](docs/model_runtime.md#multiple-tool-proposals-in-one-response), then locate [the point the SDK can send it](docs/mcp_integration.md#model-choice-to-real-mcp-execution). If the reply went missing, the [owner's journal and the bytes in the workspace](docs/checkpointing_and_recovery.md#after-a-candidate-write-loses-its-reply) determine whether the next worker can continue.

Install the `agents` extra for this integration (`uv sync --extra agents`), or `full` for the complete development/runtime toolset.

Console component conversations and strategy-research briefs share a restricted Deep Agents Supervisor.
The same programme selects each specialist, and Trader supplies that specialist's identity, authority and budget.
See the [Supervisor runtime](docs/architecture.md#supervisor-runtime) for what each entry point exposes.

`trader_agents` is Trader's model-backed multi-agent coordination package. It forms a Research Coordinator and
role-specific specialists as LangGraph state machines over role-scoped MCP tools. Models interpret briefs, select
relevant specialists, propose tool calls, review evidence, and choose bounded next actions; deterministic code validates
every public model output, enforces authority and budgets, executes tools, owns checkpoint transitions, and fails closed.

The implemented loops include the Research Coordinator, Data Research, Strategy Engineering and Quantitative Methods.
Methods turns original signal/composite/allocation ideas into attributed questions or independently checked proposals;
its host must supply current conversation authority, and human acceptance remains separate.
The definition inherits the evidence notes attached to the assignment. If Trader rejects the proposal,
the Supervisor reviews the reason and the researcher can resume the idea in a later turn.
For signal and allocator authoring, Engineering hands its written candidate to Trader for automated checks, packaging
and independent admission. The Supervisor reviews the specialist’s evidence before reporting its outcome.

Researchers can answer successive clarification questions about one idea. They can also reopen the exact proposal and use **Explain this** if the final Supervisor review failed. The Supervisor and Methods retain the
opening idea and earlier answers for that discussion. If processing an answer fails, choose **Propose a change** in the same conversation and continue from the saved answer. A separate proposal can start in the same conversation.

The continuing-conversation worker consumes saved human turns through that same Coordinator identity. Methods
questions, formal proposals and Engineering results retain their actual delegation and evidence. Human meaning
acceptance, work authorization and Library adoption remain separate commands. Explanations use their saved snapshot
and a separate operational writer, so they can run while research continues.
GPT‑5.5 medium through the pinned OpenRouter OpenAI route passed one real Methods MCP read and all four
Supervisor planning cases on source24. The runtime supplies the read as a matched native tool call and result.
Earlier repeated-read trials omitted that pairing, which complicates comparisons across model candidates. An
independent review confirmed that source25's Data-only observation change leaves these prerequisites applicable.

On source25, a GPT‑5.5 conversation saved an attributed Methods clarification and, after the human answered, a
momentum definition, valid formal report and independent reference cases. A fresh process reopened the same public
conversation without inference. The Supervisor's summary needs a correction to distinguish invalid inputs from
unavailable observations. Full authoring and Console qualification remain open. Prior Direct OpenAI and HY4 runs
retain their original scope and identities. See the
[qualification record](docs/qualification.md#current-status).

At the public boundary this means a model-backed Coordinator agenda, structured specialist returns, and canonical
artifact reads and digest checks before an accepted coordinator decision. The Research Coordinator is the only
user-facing model; specialists are invoked behind its evidence-review boundary.

When building a component, Engineering compares any sole catalogue match with the accepted definition before choosing how to build. If the assignment ends with a verified blocker, the Supervisor reports its cause in the Console.

## Boundaries

This package owns agent programs, model profiles, strict public contracts, role/tool policy, scheduling, LangGraph
wiring, checkpoint projections, the MCP client/runtime, the sink-neutral observability event contract, tracing, and the
user-facing session lifecycle. It does not own research artifacts or tools, direct platform access, provider
credentials, code execution, live trading, or scientific truth.
Its retained UJ-09 review graph can now be cited by a human next-decision artifact through an exact graph digest and
named review revisions; an isolated PostgreSQL verifier reopens that decision in a fresh process.

Mutating lifecycle calls use one PostgreSQL writer connection per session invocation. Competing processes fail busy;
backend loss fences subsequent tools and checkpoint writes. See [recovery](docs/checkpointing_and_recovery.md) for
operator handling and the limits around already dispatched external mutations.

The runtime emits a versioned public event stream to `stderr`. INFO gives an operator-readable narrative of sessions,
model calls, tool execution, delegations, evidence review, decisions, and terminal outcomes; DEBUG adds schema,
scheduling, checkpoint, and budget detail. Human-readable and JSON-lines formats use the same safe projections and
recursive redaction rules. Final CLI results remain JSON on `stdout`, and the child MCP processes reserve `stdout`
exclusively for JSON-RPC.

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

## Learning path

Read the [research glossary](docs/glossary.md) for the vocabulary used by every agent: signals, observations,
allocation methods, strategies, data timing, evidence and human decisions. System instructions include complete
canonical paragraphs selected for the role and operation. Component authoring receives its required vocabulary
without unrelated execution terminology; the complete glossary remains the common authority.

1. Follow the [tutorial](docs/tutorial.md) for an offline inspection and the guarded runtime entrypoint.
2. Read [architecture](docs/architecture.md) for the complete multi-agent topology.
3. Read [roles and authority](docs/roles_and_authority.md), [coordinator](docs/coordinator.md), and
   [specialists](docs/specialists.md) to understand who may decide what.
4. Read [contracts](docs/contracts.md), [MCP integration](docs/mcp_integration.md), and
   [model runtime](docs/model_runtime.md) to understand the trust transitions.
5. Read [checkpointing and recovery](docs/checkpointing_and_recovery.md) and
   [qualification](docs/qualification.md) before operating or extending the system.
6. Use [usage](docs/usage.md) for CLI and Python lifecycle calls.

The target designs remain in the repository planning records. This package documentation describes implemented code,
including its current limits, and never treats a delivery checkpoint label as an architectural component.

Every active agent receives an explanation of Trader's systematic-trading research purpose before its own role.
Supervisor planning discovers specialist capabilities through MCP; specialist actions execute through the MCP server
and return observations to the LangGraph loop. See the
[model-choice-to-execution walkthrough](docs/mcp_integration.md#model-choice-to-real-mcp-execution).

To understand or change an agent's working instructions, follow
[reading and maintaining agent instructions](docs/model_runtime.md#reading-and-maintaining-agent-instructions).
All four system prompts use that single glossary alongside their versioned role and operation instructions; a clearer prompt
still needs its own model-behaviour evidence before a profile is qualified.
