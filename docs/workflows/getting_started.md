# Getting Started

> **Work In Progress** — Earlier checkout guide. Read the [formal Trader manual](../manual/getting-started.md) for the current researcher journey.


Choose the result you want to see. Each tutorial starts from a repository checkout and walks through its own setup.

| Task | What you need | What you will be able to explain |
| --- | --- | --- |
| [Open the local Trader Console](console_connection.md) | Docker Compose, Python 3.12 with `uv`, and the frontend toolchain identified in the tutorial | How to tell that the browser reached the API and its database is ready, even when the demo has no trading records. |
| [Run and inspect a local Python replay](../_packages/trader/docs/tutorial.md) | Python 3.12 with `uv`, Docker with Compose and a POSIX shell. The lesson runs PostgreSQL and its command-line client in the container. | Which strategy ran over twelve sample bars, how to reopen its signals by run ID, and why eleven completed cycles produced no orders. |

## After your first result

From a working Console connection, [follow a submitted job into execution](managed_research_operations.md#3-let-console-and-agents-request-durable-work). From a completed replay, [follow one decision through core](../_packages/trader/README.md#learning-path) or [compose a different strategy](../_packages/trader_standard/docs/tutorial.md).

The [research tutorial](../_packages/trader_research/tutorial.md) begins with an offline result. The [MCP tutorial](../_packages/trader_mcp/tutorial.md) makes a read-only call, and the [agent manual](../_packages/trader_agents/README.md) explains who may act on the reply. For custom database settings, see the [environment guide](../environment.md#runtime-env). Paper operation has its own controls and qualification evidence in [Product State](https://app.notion.com/p/3d0e5fade831812ab92cf6bfa1675418).
