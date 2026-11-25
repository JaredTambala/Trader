# `trader_mcp`

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

`trader_mcp` is the Model Context Protocol transport and policy adapter for Trader research capabilities. It gives a
role-scoped client a discoverable, JSON-safe route into deterministic `trader_research` services:

```text
role-scoped client -> stdio FastMCP server -> catalogue and policy
                                      -> capability adapter
                                      -> trader_research facade
                                      -> canonical store or bounded provider
```

A developer can open a local server, discover `mcp_health` and read its status without choosing a model or
opening a research database. A later inventory request uses the same transport. Its result may include evidence
of incomplete coverage or an unavailable store. In both cases the client must identify the operation and
interpret the service's returned evidence.

Install the `mcp` extra for this integration (`uv sync --extra mcp`), or `full` for the complete development/runtime toolset.

## Learning path

| Chapter | Reader outcome |
| --- | --- |
| 1. [Make a first read-only call](docs/tutorial.md) | Open one stdio session, discover the health tool and inspect its result under the [local configuration](docs/configuration.md). |
| 2. [Read the reply](docs/contracts.md#envelope) | Decide whether a service returned a verdict and choose a next action from the [client observations](docs/usage.md#server-lifecycle). |
| 3. [Find a permitted operation](docs/tools.md) | Check the registered name, capability gate, effect and caller authority. Follow an artifact to its Research owner. |
| 4. [Trace or extend an adapter](docs/architecture.md#call-lifecycle) | Follow normalized inputs to the service, the reply back across the protocol and the evidence needed when a write loses its reply. |

## Product boundary

The package adds four transport concerns around a research service:

1. `catalogue` names a capability, describes its schema, records its owner, and declares its side-effect class.
2. `policy` resolves the environment flags checked by composition and by individual operations. A registered operation can return a refusal while its execution flag is disabled.
3. `tools` normalizes MCP arguments and maps service results into the public wire envelope.
4. `runtime` composes concrete dependencies and owns the stdio process lifecycle.

The adapter does not change a service's `ApplicationResult`. It adds `command`, `agent_owner`, `side_effect`, schema
version, timestamps, and MCP result conversion. The calling agent still has to narrow the discovered catalogue by
role, session authority, budgets, and current state.

The server never places live orders, grants raw SQL access, exposes credentials, persists hidden model reasoning, or
turns a disabled capability flag into authority. `trader_research` remains the source of truth for deterministic
operation behavior and canonical artifacts.

The server registers FastMCP tools, classifies side effects, attaches domain ownership, enforces environment gates,
and returns stable public envelopes. Concrete Postgres, provider, optional MLflow, optimisation, coding, and maintained
prediction dependencies are selected only by `trader_mcp.runtime.composition`; capability adapters receive the
resolved runtime bundle. Its standalone process emits common backend lifecycle and dispatch logs to `stderr`; protocol
`stdout` remains exclusively JSON-RPC.

It does not contain research decision logic, agent prompts/graphs, canonical artifact semantics, or live trading
controls. It never imports `trader_agents` or constructs a model client: model calls and code-authoring decisions stay
above the protocol boundary. A successful tool call means the declared operation succeeded; it does not mean the
research conclusion is scientifically sound.

## Public surface

- `trader_mcp.protocol`: stable envelopes, conversion to MCP results and bounded diagnostic request metadata
- `trader_mcp.catalogue`: tool definitions and environment-derived capability policy
- `trader_mcp.tools`: registration adapters grouped by research capability
- `trader_mcp.runtime`: concrete dependency composition and the stdio server
- `trader_mcp.observability`: protocol-safe lifecycle logging

The package root retains only its intentional result-conversion facade. Removed flat module paths are not aliases for
the responsibility-owned modules.

| Surface | What it answers |
| --- | --- |
| `protocol` | How is a service result represented on the wire? |
| `catalogue` | Which tools exist, who owns them, and which gates apply? |
| `tools` | How are capability-specific inputs normalized and registered? |
| `runtime` | Which concrete stores and providers are composed for this process? |
| `observability` | Which bounded lifecycle events are safe to write to diagnostic stderr? |

Scoped signal/composite/allocation authoring uses a trusted runtime context and the existing Methodology,
Governance, controlled coding and Experiments services. The tools retain proposals, formal cases and actual technical
outcomes; human acceptance, work authority and adoption remain application decisions. See
[the scoped catalogue](docs/tools.md#scoped-component-authoring-and-public-conversation),
[ingress and recovery](docs/contracts.md#component-authoring-ingress-custody-and-recovery), and
[embedding usage](docs/usage.md#embed-a-scoped-authoring-server). Registration alone does not make the ordinary
unauthenticated stdio process an authoring session.

For a service-level explanation, follow the linked [`trader_research`](../trader_research/README.md) tutorial. For
model-selected tool use, continue to [`trader_agents`](../trader_agents/README.md) only after understanding the MCP
role and policy boundary.
