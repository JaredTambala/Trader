# MCP Architecture

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

## Position in the system

```text
model-backed role -> role-scoped MCP client -> stdio FastMCP server
                    -> transport validation and policy
                    -> trader_research public service
                    -> canonical store / bounded provider adapter / trader core
```

The stdio process is a separate trust boundary. Agent code sends only tool name plus JSON-safe arguments and receives a
public tool envelope. It cannot import an event store, provider adapter, or research service to bypass this boundary.
Human or JSON lifecycle records are written only to `stderr`, labelled with the assigned agent role and a unique server
process identity. Nothing diagnostic is written to protocol `stdout`.

Take the same session from the tutorial. A successful health check exercised the support envelope and SDK
exchange. To understand a research call, follow one operation with a domain owner: `research_get_agent_session`
reads the immutable session that the application wants to inspect. The agent and store can change processes
independently because the request names the record by reference.

## Call lifecycle

One tool call crosses these stages:

1. The client initializes the stdio session and discovers the currently registered tools.
2. The client validates its JSON arguments against the published schema and the agent's role policy.
3. FastMCP dispatches to the capability adapter; the adapter normalizes boundary values and selects the declared
   service operation.
4. The deterministic service validates scope, authority, and injected dependencies, then returns an
   `ApplicationResult`.
5. The adapter maps the result to a `ToolEnvelope` and MCP `CallToolResult`, preserving data, artifacts, warnings, and
   structured errors.
6. The client checks both the MCP `isError` flag and envelope `ok`, then re-reads canonical artifact references before
   using them for a later mutation or conclusion.

Discovery is part of the contract. A tool absent from this process's catalogue is unavailable; a tool present in the
server catalogue may still be outside the caller's role or current approval envelope.

### Trace an exact session read

The registered adapter accepts one reference and gives it to Governance with the composed artifact store. Compare
this small call with the much larger configuration needed to start a deployment:

<!-- verified: source-excerpt ../tools/coordination.py -->
```python
    def research_get_agent_session(session_ref: str) -> CallToolResult:
        """Resolve one exact immutable research session."""
        return _result(get_agent_session(session_ref, artifact_store=_store()))
```

The store provider is resolved at the boundary. Governance validates the reference and determines the outcome.
`_result` converts that outcome through the common adapter. The client compares the returned command, ownership
and evidence to its original request. A rejected lookup and an interrupted connection give different recovery
evidence. See [Read the reply](contracts.md#envelope).

## Envelope

Every research result is wrapped as `ToolEnvelope` with `ok`, command, agent owner, side-effect classification, schema
version, generated timestamp, data, artifact references, warnings, and structured errors. The adapter does not reinterpret
the application result. Model-facing clients must treat `ok=false`, unknown fields, and schema mismatch explicitly.

## Side effects

Operations are classified as read-only, local mutating, external research mutating, broker read, or broker mutating.
The active research server registers no live broker mutation surface. Environment flags gate optional mutation, but a
flag alone does not grant an agent access: the agent package independently narrows the discovered catalogue by role,
session authority, budgets, and current state.

Discovery reports the tool names that this server registered. For example, the experiment adapter registers its backtest runner and checks the environment at invocation. With the providers present and backtests disabled, a call returns `backtests_not_allowed`. Without the required providers the earlier runtime check returns `tool_runtime_configuration_error`. Enabling backtests does not approve a
data scope, enabling data loading does not approve an arbitrary provider request, and enabling coding workspace does
not permit filesystem escape or unbounded execution.

## Recovery

Read-only calls can be retried within deadlines. Mutating services own stable operation identities and canonical
prepared/terminal evidence. If transport ends after dispatch, the agent reconciles through a read capability; it does
not assume failure and does not automatically repeat the mutation.

The transport process itself is replaceable. A restarted server reconstructs its runtime dependencies from the same
environment and the caller re-discovers the catalogue. Durable truth remains in the research artifact or service store;
stderr logs and MCP envelopes are observations of a call, not the canonical research record.

## Purpose and system principles

The MCP package is an adapter boundary, not a second research application. Its job is to make a bounded research
operation discoverable and callable over MCP while preserving the owning service's meaning and evidence rules.

The boundary follows four principles:

- **Transport neutrality:** application services return `ApplicationResult`; only the adapter adds MCP metadata.
- **Authority at each boundary:** discovery describes actual registration, the agent narrows its menu by role and session, and the server checks operation-specific configuration and authority when invoked.
- **Explicit side effects:** each operation declares read-only, local-mutating, external-research-mutating, broker-read,
  or broker-mutating behavior. A successful response never hides that classification.
- **Protocol hygiene:** JSON-RPC owns `stdout`; bounded lifecycle records use diagnostic `stderr` and contain no
  prompts, hidden reasoning, credentials, source text, or raw payloads.

MCP registration does not authenticate a caller or grant approval. A role-scoped agent must still satisfy its own
allowlist, session, scope, budget, and state policy before dispatch.

## Composition

`create_server` receives a resolved `McpEnvironment` and optional dependency overrides for tests or controlled
embedding. It asks `trader_mcp.runtime.composition.compose_runtime_dependencies` for one typed `McpRuntimeDependencies` bundle,
then protocol registration passes those resolved ports, policies, registries, and factories to capability adapters.

`trader_mcp.runtime.composition` is the sole trusted composition module. It may import concrete Postgres stores, provider
adapters, the optional MLflow package, the maintained prediction-mapper catalogue, the Docker-backed Coding Workspace,
and core event-store/configuration builders. These imports select process dependencies; they do not grant a tool new
authority. `server.py`, protocol adapters, and capability modules must not import those concrete surfaces. In
particular, optimization tools receive an injected trial-executor factory rather than constructing the Postgres
executor themselves.

The package may depend on `trader_research` application ports and selected `trader` runtime interfaces, but it must
never import `trader_agents`. MCP adapters do not construct model clients or prompts; model-controlled planning and tool
selection belong to the calling agent process.
The parent agent runtime supplies `TRADER_LOG_LEVEL`, `TRADER_LOG_FORMAT`, and
`TRADER_MCP_SERVER_ROLE` independently to each role-scoped child process.

The dependency bundle is lazy where possible. An absent trader config, provider, or optional runtime becomes an explicit
unavailable capability; the adapter does not silently substitute an in-memory success. Test and controlled-embedding
callers can inject providers through `create_server`, while production composition remains centralized in the runtime
composition module.

## Trusted component authoring composition

The authoring transport has two injected ports: an active `AuthoringContextProvider` and an
`AuthoringServiceProvider`. `runtime.composition.build_authoring_service_provider` binds actual artifact,
component-decision and conversation stores to the authenticated owner/scope and actual actor. A production embedding
host supplies explicitly provisioned Postgres adapters. The factory does no DDL and never substitutes an in-memory
store. The ordinary stdio entrypoint has no authenticated authoring context and therefore cannot use the new tools.
The continuing Coordinator host must supply that context through trusted composition.

The context uses exact Governance identity keys: `research_coordinator`, `quant_methods_agent` and
`strategy_engineering_agent`. The agent runtime maps its own model role explicitly; MCP imports no agent package and
accepts no role aliases. Delegation capabilities and effects can only narrow the server's role policy. Diagnostic
request metadata remains untrusted labeling and is not consulted for authority.

The actual access gate in `protocol/authoring.py` runs before service selection:

<!-- verified: source-excerpt ../protocol/authoring.py -->
```python
    context.authorize(command)
    services = service_provider(context)
    if not isinstance(services, AuthoringServices):
        raise AuthoringToolDenied("authoring provider returned no bounded services")
    services.assert_binding(context)
    return context, services
```

A context is resolved afresh for each call, so a revoked capability does not remain cached on the server. Service
binding additionally checks the owner, scope, actual actor and canonical artifact-store identity. The thin
`tools/components.py` adapter then calls Methodology, Governance or the existing Experiments authoring service.
Concrete evidence resolution and operational-store construction stay in `runtime.composition` to preserve package
boundaries; Governance itself uses its evidence port rather than depending on Methodology or Experiments.

Read operations never dispatch recovery. Lost semantic replies can be reconciled by content-addressed refs; lost code
submission replies use the real reservation and operation key. Restarting the MCP process does not reauthorize work,
refund a failed attempt, rewrite acceptance or clear an ambiguous outcome. Human commands remain in the application
boundary. Existing coding/catalogue operations share this trusted context on an authoring server, including exact
workspace custody; the supported strategy-only workflow remains independently configured.

Verification lives in `tests/trader_mcp/tools/experiments/test_authoring_tools.py` for direct-call authority, schemas,
context isolation and bounded reads, and `test_managed_component_admission.py` for real package-to-worker admission,
scoped catalogue reads and no-relaunch replay after revocation.

## Diagnostic request metadata

`trader/correlation` in MCP request `_meta` carries only bounded operation, call, session, branch, delegation and
attempt IDs. Both agent stdio clients attach the current per-call snapshot. The server validates the entire map,
replaces inherited context for dispatch, and restores it afterward. Unknown keys, non-token values and IDs longer
than 128 characters discard the map; standalone calls receive host-generated operation/call IDs. Metadata is
untrusted diagnostic labeling, never authentication, approval, idempotency or tool arguments. Tool schemas and public
result envelopes are unchanged. No cross-process total order is asserted.

`ObservedFastMCP` delegates to the SDK dispatcher inside shared research/data logging scopes. Research threads inherit
request context through the existing SDK execution path. The process entrypoint owns common configuration and safe
SDK failure projection; protocol stdout stays JSON-RPC-only. Embedded hosts must configure SDK logging explicitly
with `configure_sdk_logging` if they want the same suppression of SDK raw text. No agent authority is expanded.
Verification: `tests/trader_mcp/observability/test_dispatch_diagnostics.py` and
`tests/cross_package/workflows/test_mcp_runtime_diagnostics.py`.

## Source responsibilities

| Area | Owned modules | Responsibility |
| --- | --- | --- |
| `protocol` | `contracts`, `adapters` | Stable public envelopes and MCP result conversion |
| `catalogue` | `definitions`, `policy` | Tool names/descriptions and environment-derived capability policy |
| `tools` | `coordination`, `coding`, `methodology`, `experiments`, `experiment_design`, `ml`, `evaluation`, `adversarial` | Capability-owned request normalization and tool registration |
| `runtime` | `composition`, `server` | Concrete dependency selection, complete registration, and stdio lifecycle |
| `observability` | `console` | Bounded human/JSON lifecycle records on diagnostic `stderr` |

Only `trader_mcp.__init__` remains at the package root. It is the intentional public result-conversion facade, not a
compatibility path for the removed flat modules. Responsibility packages do not re-export those former module paths.

## Extension process

To add a capability, first implement and test the deterministic behavior in the owning `trader_research` context. Then
define the tool name, description, input normalization, owner, side effect, and capability flag in `catalogue`, add a
thin adapter under `tools`, register it from the runtime, and update [Tools](tools.md) and [Contracts](contracts.md).
Exercise direct service behavior, envelope mapping, registration policy, stdio transport, and role allowlists where the
tool is exposed to an agent. Keep composition-only imports in `runtime.composition`; protocol and capability modules
must not manufacture concrete providers.

## Verification ownership

Package tests mirror those same responsibilities:

- `tests/trader_mcp/protocol/` owns envelope and MCP-result conversion contracts;
- `tests/trader_mcp/catalogue_policy/` owns environment defaults, registration metadata, and safety gates;
- `tests/trader_mcp/runtime/` owns lazy dependency composition and real stdio process lifecycle;
- `tests/trader_mcp/observability/` owns bounded, labelled, protocol-safe diagnostic output; and
- `tests/trader_mcp/tools/<capability>/` owns request normalization and service-envelope behavior for that capability.

A generic historical filename does not determine ownership. In particular, Data inventory, provider-policy, and
sample-result tests belong to `tools/data`, even when they reach the adapter through a fully composed FastMCP server.
Conversely, a test that calls MCP is not automatically MCP-owned. Evidence graphs spanning optimization, Evaluation,
Adversarial review, or prediction-driven backtesting belong under `tests/cross_package/workflows/`; their asserted
subject is multi-package composition rather than one transport adapter.

When extending this path, exercise the research service directly, then repeat the same observation through an
initialized SDK session. If the client can still discover the command when its required collaborator is
unavailable, verify the returned failure and evidence on that path as well.
