# Architecture

**Reader question:** how do components exchange data and authority across a path?

- [Cross-package system architecture](system_architecture.md)
- [Runtime and full-cycle behavior](../src/trader/docs/runtime.md)
- [Hot path and reconciliation](../src/trader/docs/runtime_hot_path_and_reconciliation.md)
- [Backtest scheduling and timing](../src/trader/docs/backtesting.md)
- [Event persistence](../src/trader/docs/event_store.md)
- [Managed research architecture](../src/trader_research/docs/architecture.md)
- [Agent and MCP boundaries](../src/trader_agents/docs/architecture.md)

Architecture pages must show ownership, state changes, persistence, waits,
failure paths, restart behavior, and the source implementing each boundary.

