# MCP Configuration

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

For the [first health call](tutorial.md#2-configure-a-local-read-only-server), the environment file tells the
child process where its artifact root lives, which transport to open and which capabilities it can execute. Keep
the provider and mutation switches disabled for that example. A successful health reply establishes that this
process can answer the support call. It leaves the state of optional providers and research storage open.

`load_local_environment` requires an environment file and lets process variables override file values. It accepts only
stdio transport. Required values identify the local environment, artifact root, and the baseline safety flags; optional
values configure providers and gated capabilities.

Configuration has two stages:

1. `load_local_environment` parses the dotenv file, applies process-variable overrides, normalizes booleans and paths,
   and rejects unsupported transport or malformed values.
2. `runtime.composition` turns that policy into lazy providers and registries. A valid environment file does not prove
   that Postgres, a provider, Docker, MLflow, or an embedding endpoint is reachable.

Keep the environment file outside tool arguments and never copy credentials into an envelope, trace, checkpoint, or
documentation example.

For a first local inspection, keep provider and mutation gates disabled and use the read-only `mcp_health`,
`mcp_get_config`, and catalogue discovery path. Discovery shows which names this version registered. Inspect the safety flags and side-effect metadata before interpreting what the server will allow. Enabling execution can change a reply while discovery lists the same names.

## Capability gates

The principal flags cover symbol-provider discovery, data loading, backtests, optimisation, external research writes,
Optuna writes, experiment-tracking writes, ML runtime, and the coding workspace. Broker mutation and raw SQL remain
disabled for research agents. Start from all mutation flags false and enable only the operation family being tested.

| Gate family | Enables | Additional requirement |
| --- | --- | --- |
| symbol discovery | provider catalogue reads | provider policy and network availability |
| data loading | bounded backfill mutation | approved scope, loading policy, and cost envelope |
| backtests | core-backed historical execution | Trader config and event-store access |
| optimisation | parameter trial execution | admitted engine and explicit trial budget |
| external research writes | tracking or external projections | the corresponding sink and write policy |
| ML runtime | model adapter loading/inference | adapter profile and model identity |
| coding workspace | isolated candidate writes/checks | dedicated roots, pinned revision, and image |

The experiment adapter registers the backtest execution tool under the default disabled setting. With the required providers configured, a call returns `backtests_not_allowed` before it reads the specification or starts a backtest. Missing execution providers can yield `tool_runtime_configuration_error` earlier. A trusted role still needs the appropriate session scope and grant after the service is enabled. An absent registration is a different observation: this connection offered no such tool to call.

For example, a researcher can learn which symbols a provider reports while still lacking authority to acquire
bars. Before calling `data_ensure_loaded`, inspect the tool’s [catalogue entry](tools.md#data-agent-tools), the
prior dry run and the approved scope and cost. Reading cached inventory and persisting a new research snapshot
also have different effects.

## Coding workspace

Enabling coding requires a dedicated workspace root, a pinned read-only repository root and revision, and a
digest-pinned container image. Missing or inconsistent values fail composition; the server does not fall back to host
execution.

## Providers

Embedding provider/model/base URL and knowledge-store selection configure source ingestion and retrieval. Optuna and
MLflow settings configure optional optimisation/tracking/inference adapters. Credentials remain process-local and must
not appear in tool results, agent checkpoints, traces, or documentation examples.

The root [environment guide](../../../docs/environment.md) contains the repository-level variable inventory and local
service setup. Exact tool-to-flag mappings are in [Tools](tools.md).

## Backend diagnostics

MCP uses `TRADER_LOG_LEVEL` and `TRADER_LOG_FORMAT`, resolved by `trader_logging`, plus the existing
`TRADER_MCP_SERVER_ROLE` process label. Agent composition forwards its resolved settings. The former MCP-specific
level/format settings are removed. See [usage](usage.md) for stderr/protocol separation.
