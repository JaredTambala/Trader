# MCP Tutorial

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

To check a local MCP installation, ask the server one question it can answer without a database. The result you
want is `mcp_health read_only ok` from a child process you actually contacted. First inspect the small value that
makes this output meaningful. Then run the same check across an initialized SDK session.

## 1. Understand what crosses the wire

<!-- verified: doctest -->
```pycon
>>> from trader_mcp.protocol.contracts import SideEffect, success_envelope
>>> envelope = success_envelope(
...     command="mcp_health",
...     side_effect=SideEffect.READ_ONLY,
...     agent_owner="MCP Server",
...     data={"status": "ok"},
... )
>>> envelope.to_dict()["side_effect"]
'read_only'
>>> envelope.to_dict()["data"]
{'status': 'ok'}
```

The envelope you just built describes a read-only health result. It was constructed in this process. To find out whether an installed server actually offers that tool and returns the same contract, let a client open a real connection.

## 2. Configure a local read-only server

Run the following block from the repository root after installing the package's MCP dependencies (`uv sync --extra mcp`, or the existing full development environment). The SDK client starts its own child process and connects its stdin and stdout as the protocol channel. Leave stderr available for the server's lifecycle diagnostics. For concurrent workers the host can label that stream with `TRADER_MCP_SERVER_ROLE`. The label carries no execution authority.

The temporary directory holds the MCP configuration and artifact root for this call. The five required capability switches are disabled. The client supplies an explicit subprocess environment and needs no model, broker, database credentials or durable research work.

<!-- verified: integration:mcp tests/trader_mcp/runtime/test_server_lifecycle.py -->
```bash
uv run python - <<'PY'
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def inspect_health(root):
    config = root / "mcp.env"
    config.write_text(
        f"TRADER_MCP_ARTIFACT_ROOT={root}\n"
        "TRADER_MCP_ENVIRONMENT=local\nTRADER_MCP_TRANSPORT=stdio\n"
        "TRADER_MCP_ALLOW_BROKER_MUTATION=false\nTRADER_MCP_ALLOW_RAW_SQL=false\n"
        "TRADER_MCP_ALLOW_SYMBOL_PROVIDER_DISCOVERY=false\n"
        "TRADER_MCP_ALLOW_DATA_LOADING=false\nTRADER_MCP_ALLOW_BACKTESTS=false\n"
    )
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "trader_mcp.runtime.server", "--env-path", str(config)],
        env={},
    )
    async with stdio_client(server) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            tools = await session.list_tools()
            if "mcp_health" not in {tool.name for tool in tools.tools}:
                raise RuntimeError("The connected server did not register mcp_health")
            reply = await session.call_tool("mcp_health", {})
            envelope = reply.structuredContent
            assert envelope and reply.isError is False and envelope["ok"] is True
            assert envelope["command"] == "mcp_health" and envelope["schema_version"] == "1"
            assert envelope["agent_owner"] == "MCP Server" and envelope["side_effect"] == "read_only"
            assert envelope["data"]["status"] == "ok"
            print(envelope["command"], envelope["side_effect"], envelope["data"]["status"])


with TemporaryDirectory() as directory:
    anyio.run(inspect_health, Path(directory))
PY
```

## 3. Discover before calling

Expect the client to print `mcp_health read_only ok`. The first observable step was registration on the initialized session. If discovery omitted the tool, the client stopped before calling. An agent then has another decision: its role, phase, scope, budget and live approvals determine which registered operations that agent may use.

## 4. Call and validate

The printed command matches the requested operation. The declared effect and status show that the support tool answered a read-only health check. Its stewardship label identifies the registered capability. It conveys neither authenticated caller identity nor scientific validity. Each research operation has its own expected owner, effect, warnings, errors and artifact references. Validate those before using its result.

For a later mutation or scientific conclusion, re-read the canonical evidence under the applicable scope and check its identity and content. A returned reference tells you where to perform that check.

If a service rejects a request, inspect its structured `ok=false` envelope even though the outer MCP reply sets `isError=true`. If the connection closes before returning a reply, the client has no outcome to interpret. For a mutating request, use the saved operation identity to reconcile with its owner. See the [caller decision table](usage.md#server-lifecycle).

## 5. Handle unavailable capability

Discovery tells you whether a name can be requested on this session. The normal server can list the backtest runner even when backtest execution is disabled. With the providers configured, requesting that runner under the disabled flag yields a structured `backtests_not_allowed` reply. A scoped component operation can likewise be present and deny a call without trusted authoring context. Check the request’s role and grant separately. A transport failure provides no service reply.

A missing health registration stops this example before dispatch. If health succeeds and a later inventory read
reports unavailable storage, discovery and transport already worked. Read the service reason, then check the
storage configuration before trying inventory again.

## Trace a tool operation

Use the shared `TRADER_LOG_FORMAT=json` setting and follow `correlation.call_id` from the caller into
`trader.mcp.tool.started`, the research service outcome and `trader.mcp.tool.completed`. The last record includes
`is_error`; dispatch completion alone does not mean research succeeded. Standalone calls receive generated IDs.
The real stdio example is verified by `tests/cross_package/workflows/test_mcp_runtime_diagnostics.py`, including a
structured inventory failure with unavailable storage. See [contracts](contracts.md#diagnostic-request-metadata).

## Follow a component through specialist tools

Begin with a trusted Methods delegation bound to the continuing conversation. Call `research_define_component` with
the user's mathematical proposal, then retain its exact definition ref. After the runtime binds the selected proposal,
`research_validate_component` produces independent formal evidence and cases. Re-read that exact brief before
presenting its behavior for human review. These operations retain proposals; they do not accept meaning or authorize
Engineering.

The application records the human's distinct acceptance and work authorization. The trusted Engineering context then
contains that working record, exact definition and authorization receipt. `research_get_component_brief` revalidates
those facts. Create the existing coding workspace using the trusted attempt ID and definition artifact ID, write the
candidate, run available controlled checks and call `coding_package_candidate`. Pass the resulting package ID to
`research_submit_python_revision` with the exact pins, working revision, a new operation key and bounded timeout.
The transport retrieves source itself and the maintained admission service tests independent full outputs. A wrong
result remains a retained failure; a source repair receives a new key and can cite the prior implementation ref.

Inspect actual public status using `research_get_component_attempt`; a transport timeout is not proof of failure.
Exact retries return retained outcomes and do not consume another attempt. Revocation stops new work but still
permits exact cleanup and outcome inspection. The Coordinator can explain this progress using bounded conversation
history and decision reads. It has no tool to accept, authorize or adopt on the user's behalf.

The adapter walkthrough is executable in `tests/trader_mcp/tools/experiments/test_authoring_tools.py`; the actual
controlled package, managed worker and replay path is verified by `test_managed_component_admission.py` in that
same directory. These tests use explicitly synthetic operator decisions and make no claim of real human adoption.

## 6. Compose and extend the boundary

Clients should discover first, bind a request to the published schema, validate the response envelope, and carry only
canonical references into later calls. A new tool requires a deterministic research service, normalized request and
response models, ownership and side-effect metadata, a default-off gate for mutations, server registration tests, and
updates to the catalogue and contract page.

Continue with [Tool Contracts](contracts.md) and the [architecture](architecture.md), then the
[`trader_agents` tutorial](../../trader_agents/docs/tutorial.md) for model-selected tool use.

The [configuration guide](configuration.md#capability-gates) explains how to distinguish the installed catalogue from the gates checked at invocation. The [reply contract](contracts.md#envelope) follows an actual outcome through its two status fields.
