# Architecture

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

**Reader question:** how do components exchange data and authority across a path?

Trader has two cooperating systems with a hard authority boundary. The `trader` package owns the trading runtime and
its audit history. `trader_research` owns deterministic research services and canonical research artifacts. `trader_mcp`,
`trader_agents`, and `trader_console_api` are adapters around those owners; they do not acquire a second broker, SQL, or
research-write authority.

## Ownership and authority

| Boundary | Owns | May not do |
| --- | --- | --- |
| `trader` | market data, bounded strategy context, risk admission, broker calls, portfolio state, runtime events, backtest timing | import research services, MCP, or agents |
| `trader_standard` | maintained signals, strategies, and risk managers injected into core | own experiment orchestration or agent tooling |
| `trader_research` | data manifests and quality, method validation, specifications, experiments, comparisons, review reports, and durable research artifacts | clear a halt, mutate a broker, or turn a result into an order |
| `trader_mcp` | transport envelopes, tool metadata, and side-effect declarations | reinterpret a service result or bypass its validation |
| `trader_agents` | identity, policy routing, bounded tool calls, and graph state | call platform internals when an MCP tool exists or persist hidden reasoning |
| `trader_console_api` | HTTP contracts, authorization, repositories, and worker lifecycle | become a second execution engine or write core tables directly |

The dependency direction is visible in the source-backed component diagram below. The complete package map and import
rules are in [system architecture](system_architecture.md) and the package ownership pages for
[core](_packages/trader/architecture.md) and [research](_packages/trader_research/architecture.md).

--8<-- "diagrams/components_boundaries.mmd"

The arrows mean data or a bounded call crosses the edge. `StrategyHost` turns a cutoff-bound `StrategyContext` into a
validated `StrategyOutput`; the cycle then sends candidate orders through risk and the broker. The event store records
runtime evidence, while research artifacts are written by the owning research store. A research service may call core's
backtest invocation after it has re-read and validated the pinned specification, but core never calls back into research.

## One decision and its waits

A decision is complete only after the whole strategy output has been gathered. Risk and account mutation are ordered on a
single account owner, even if strategy code awaits I/O. The evidence writer can overlap later computation, but a result
is not publishable until its required evidence receipt and lifecycle completion are durable.

--8<-- "diagrams/sequence_runtime_cycle.mmd"

The sequence is sourced from `src/trader/cycle/stream_pipeline.py`, `src/trader/strategies/host.py`, and the risk and
broker adapters named in the diagram. The important blocking points are:

- bounded bar/context materialization and complete async strategy collection;
- account/control version checks before risk and again before broker mutation;
- ordered risk and reservation admission on the account owner;
- broker submission and fill application in proposal order;
- evidence queue admission, writer commit, and the final lifecycle barrier.

A stale bar, incomplete universe snapshot, stale control version, rejected risk result, or broker reconciliation need
stops the path before broker mutation. A strategy exception leaves any earlier private strategy state to the caller and
persists no partial decision. A writer or close failure leaves a failed or incomplete run; queue counters never certify
success. See the [hot-path walkthrough](_packages/trader/runtime_hot_path_and_reconciliation.md) for the code-order
excerpts and [deferred evidence contract](_packages/trader/event_store.md#asynchronous-durability-contract) for
receipt semantics.

## State, persistence, and recovery

There are three distinct sources of truth:

1. **Event-store history** is authoritative for what the engine accepted and recorded: bars, runs, cycles, signals,
   risk decisions, orders, fills, positions, and metrics.
2. **Broker state** is authoritative for the current Alpaca paper account: positions, cash, and open orders. Local
   intent is retained as history and reconciled against broker reality.
3. **Research artifacts** are authoritative for a method, specification, run result, comparison, or review. A
   `research://postgres/...` reference is usable only after the consumer re-reads and validates its identity, owner,
   scope, status, and digest.

Persistence is append-only. Recovery appends reconciliation and failure evidence rather than rewriting the event that
recorded the earlier belief. On restart, core performs bounded startup recovery and rejects an existing SQL-backed
backtest run ID instead of guessing which Python state can resume. Research jobs use lease and transition records;
expired leases become `reconciliation_required`, not an automatic replay. A lost mutation response is reconciled by its
stable operation or artifact identity before any retry.

The core walkthrough documents the concrete `CycleCoordinator`, `ReservationBook`, `RiskHistory`, buffered writer,
and account-recovery owners. The research architecture documents `ResearchJobLifecycleService`,
`PostgresResearchJobStore`, and the separate publication barrier between a committed core backtest and a saved
research artifact.

## Timing and information boundaries

Backtest and paper hosts share the same Strategy → StrategyHost → risk → broker → portfolio sequence but supply different
inputs. Backtest replay exposes only bars whose availability is at or before `StrategyContext.as_of_ts`; persisted cycle,
order, fill, and audit records use `decision_ts`. `evaluation_scope` controls whether one symbol or a synchronized
universe is evaluated, while the account remains shared across symbols. Recorded-open execution, delayed labels, fees,
corporate actions, and financing are explicit policies owned by core; research binds qualified inputs to those policies.

This timing boundary is why a research label cannot silently become an executable return and why a present-selected cohort
cannot be presented as market-wide historical membership. See [backtest timing](_packages/trader/backtesting.md),
[data timing](_packages/trader_research/data.md), and [research demonstrations](research.md#e1e8-examples-and-e9-validation-boundary).

## Canonical implementation pages

- [Core architecture](_packages/trader/architecture.md) — component responsibilities, source-of-truth rules, and
  runtime ownership.
- [Runtime hot path and reconciliation](_packages/trader/runtime_hot_path_and_reconciliation.md) — code-order control
  flow, locks, waits, failure paths, and restart behavior.
- [Research capability architecture](_packages/trader_research/architecture.md) — context ownership, durable jobs,
  isolation, artifact publication, and review boundaries.
- [Agent and MCP architecture](_packages/trader_agents/architecture.md) — model identity, tool policy, and bounded
  graph state.
