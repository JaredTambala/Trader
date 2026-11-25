# `trader`

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

A Trader run turns market observations into a record of decisions and account changes. The `trader` package owns that sequence. In a replay, a Python application supplies a strategy, a risk manager, a broker and an event store. At each eligible decision time, the host prepares the inputs, evaluates the strategy and passes its proposed orders through risk. A fill changes the account. A decision that proposes nothing still leaves evidence you can inspect.

The same contracts serve a paper-trading service. The external broker then owns the live account state, and recovery must reconcile that state with the local record. PostgreSQL is the durable runtime store. Tests and deliberately bounded examples can use in-memory or no-op implementations.

## Learning path

Start with the replay if you want to run Trader. Use the other chapters to follow a decision further or to answer a question about an existing run.

| Chapter | Question to answer |
| --- | --- |
| [1. Run and explain a local replay](docs/tutorial.md) | Why did twelve stored bars produce a completed run with an empty trades export? Follow the fixture from [configuration](docs/configuration.md) to its stored decisions. |
| [2. Follow one decision cycle](docs/architecture.md) | Which bars were visible, what did the strategy propose, and who could change or reject it? Trace [market data](docs/market_data.md), [strategy and risk](docs/strategy_and_risk.md) and [execution](docs/execution.md) through a [worked case](docs/behavior_atlas.md). |
| [3. Explain the account result](docs/broker_and_portfolio.md) | When did a proposal reserve funds, when did cash or holdings change, and how did that become a return? Read [replay assumptions](docs/backtesting.md), [results and metrics](docs/results_and_metrics.md) and try the [offline arithmetic](docs/backtesting_tutorial.ipynb). |
| [4. Reopen the evidence](docs/data_model.md) | How do you trace a decision by run and cycle, and when is the record durable? Follow the [event store](docs/event_store.md) to the [schema](docs/schema.md). |
| [5. Investigate an interrupted run](docs/runtime.md) | What does the last committed record tell you, and what else must you inspect before recovery? Follow the [hot path and reconciliation](docs/runtime_hot_path_and_reconciliation.md) into the [operator guide](docs/operations.md). |
| [6. Integrate or extend core](docs/usage.md) | How do you inject a component and demonstrate that its output works in a real host? Start at the public imports and find the matching [test](docs/testing.md). |

Market-data acquisition, research scope selection and Alpaca order entry support equities. The SPY Bollinger example follows the same instrument from data selection to backtest. Maintained strategies belong to `trader_standard`, research workflows and knowledge schemas to `trader_research`, MCP transport to `trader_mcp`, agent policy to `trader_agents`, and MLflow loading to `trader_mlflow`.

## Public surface

The package root exposes the stable, commonly composed contracts:

- configuration: `Config`, `load_yaml_config`, and `build_config`
- event stores: `EventStore`, `PostgresEventStore`, and `NoOpEventStore`
- deployment tooling: the explicit `trader-console-read-contract` installer/verifier for the versioned, read-only
  Console database boundary, plus its non-mutating `status --offline` impact report and connected status check
- strategies and risk: the package-root `Strategy` and `trader.strategies.Strategy` expose the same closed-input contract. Implement `evaluate(context)` with `StrategyContext` and `StrategyOutput`. The host owns the call and routes proposed orders to `RiskManager` or `RiskPipeline` with a `RiskContext`.
- market data: shared bar/source contracts and focused `ingestion`, `queries`, `quality`, and `equity` subpackages
  for provider loading, stored reads, coverage checks and retained session-aware inputs
- execution state: `Broker`, portfolio value objects, and deterministic identifiers
- backtesting: `BacktestRunner`, execution assumptions, results, serialization, aggregate metrics persistence, and exports
- prediction integration: provider-neutral feature, predictor, model-identity, adapter-profile, and mapping contracts
  under `trader.predictions`
- reusable research components: closed session inputs and complete signed scores under `trader.predictions`, plus
  pure desired-weight allocation values under `trader.portfolio`; see [usage](docs/usage.md#pure-score-and-allocation-values)
- live paper runtime: `TraderService` and explicit operator primitives

Concrete first-party indicators, signals, strategies, and risk managers belong to
[`trader_standard`](../trader_standard/README.md). Research agents must reach these capabilities through
[`trader_mcp`](../trader_mcp/README.md), rather than importing core internals.

## Status and safety boundary

Core backtesting and paper-trading primitives are implemented. Live operation is restricted to Alpaca paper trading;
the research and agent packages cannot place orders or clear operational halts. A backtest is evidence about the
declared data and simulation assumptions, not evidence of live profitability.

These primitives do not yet qualify the accepted E1–E8 equity research programme. Completed-information replay, explicit delayed recorded-open execution, split/dividend account actions,
net target composition and long-only cash financing are implemented. Complete-basket simulation is available as an explicit policy. Conditional short economics is also explicit; full programme
qualification remains a separate requirement. The current boundaries are
documented in [market data](docs/market_data.md), [backtesting](docs/backtesting.md),
[broker and portfolio](docs/broker_and_portfolio.md), and [results and metrics](docs/results_and_metrics.md).
Research models should consume these public interfaces; programme qualification is recorded in the repository's
[product state](../../docs/product_state.md#equity-programme-qualification-boundary).

## Focused reference map
The repository-wide environment, product state, and cross-package flows are indexed in the
[root documentation](../../docs/README.md). Package pages are shipped with the wheel and are the canonical source for
`trader` internals.

### Decision inputs and admission

Scalar signals use `Signal.evaluate(bars) -> SignalEvaluation` from `trader.signals`. The returned `.value` and
`.observations` share one calculation; see the [maintained signal tutorial](../trader_standard/docs/tutorial.md#evaluate-a-signal-once).

Use `trader.risk.history` for [bounded host-owned risk history](docs/strategy_and_risk.md#bounded-risk-history-values),
with explicit manager requirements, capacity failures and detached immutable views. Backtests maintain it from the
actual order/fill lifecycle, avoiding historical order scans as repeated E1–E8 trials accumulate in PostgreSQL.

`trader.portfolio.targets` composes signed target contributions into one shared-account delta per security, with
retained desired/netted attribution. See [Strategy and Risk](docs/strategy_and_risk.md#shared-account-target-composition).


`trader.portfolio.reservations` provides [pure account commitment transitions](docs/strategy_and_risk.md#pure-account-reservation-transitions)
for funded/credit cash, fees, quantities, exposure and conditional short collateral. The replay coordinator now [gathers complete proposals](docs/strategy_and_risk.md#gathered-strategy-admission-in-actual-replay), validates individual managers and applies these commitments across the run. Paper reservation/reconciliation qualification remains separate. See the [executable usage example](docs/usage.md#reserve-account-capacity-without-filling-orders).

Backtests and services reuse a [run-owned cycle coordinator](docs/execution.md#coordinator-ownership-and-complete-compute)
to gather custom async strategy output before ordered risk and broker/account transitions. Advanced standalone cycle
callers can explicitly own the same [resource scope](docs/usage.md#explicit-cycle-resource-ownership).

### Funded replay and account evidence

Equity replay can bind raw captures to explicit split/dividend account policies; complete identified account snapshots
recover cash and holdings together, including liquidated accounts. See [account actions and recovery](docs/broker_and_portfolio.md).

For economic research, select an explicit [recorded-open execution policy](docs/backtesting.md#execute-pending-orders-at-recorded-opens)
to measure the actual price consequence of waiting; the default immediate-close simulation does not establish that delay.

Use [complete research baskets](docs/backtesting.md#complete-research-rebalance-baskets) to preserve accepted multi-leg
targets through exact-open admission and atomic local account publication.

Explicit [conditional short policies](docs/broker_and_portfolio.md#conditional-stock-borrowing-and-collateral) add
source-labelled borrowing, cash collateral and stock-loan costs without treating sale proceeds as free buying power.

Explicit `portfolio.financing` rate schedules can accrue interest and negative-cash financing in chronological research
accounts. See [cash economics](docs/broker_and_portfolio.md#explicit-cash-interest-and-financing).

For funded returns, declare a [terminal position policy](docs/backtesting.md#funded-capital-and-declared-terminal-positions)
to retain pre-entry capital and include actual scheduled liquidation costs without charging already-flat accounts again.

`backtest.accounts` publishes [same-clock exchange-session NAV and net returns](docs/results_and_metrics.md#common-exchange-session-account-observations)
from successful funded/financed replay evidence, with explicit exclusions and inception/terminal stubs.

[Matched economic counterfactuals](docs/backtesting.md#matched-economic-counterfactuals) execute cash, passive and
supplied-exposure policies through the same funded-account runner and constraints, retaining actual costs and outcomes.


The [qualified E1–E8 extension profiles](docs/backtesting.md#qualified-e1e8-public-extension-profiles) show verified
public starting points, known-answer results, negative cases and the research/data work still required. The examples
prove platform mechanics through real PostgreSQL replay; they do not claim fitted experiments or a complete Console journey.

### Durable completion and paper recovery

The [asynchronous durability contract](docs/event_store.md#asynchronous-durability-contract) explains the
working-state, crash and completion tradeoff for deferred evidence. It is accepted; the [ordered evidence writer](docs/event_store.md#ordered-evidence-writer) now provides atomic groups
and commit receipts, bounded builder/queue capacity, stall detection and explicit failed-drain outcomes. See
[budgets](docs/configuration.md#evidence-writer-budgets) and [failure response](docs/operations.md#evidence-writer-failure-response).
The sink also [pipelines ordered SQL inside real transactions](docs/event_store.md#postgresql-statement-batching),
with optional bounded gathering and unchanged receipt semantics. Fresh backtests now
[advance working state after atomic admission](docs/backtesting.md#deferred-evidence-and-successful-results), avoiding
cycle-entry flushes and stale evidence reads. Final accounting and successful return still wait for committed evidence.
Run-bound completion receipts now gate core metrics, research artifacts and account-report publication;
[progress and readback](docs/backtesting.md#deferred-evidence-and-successful-results) distinguish computation from saving.
Paper submission and release-scale qualification remain separate work.

Trading uses [fresh host-owned control](docs/operations.md#freshness-and-failure-behavior): the service refreshes a
read-only global snapshot independently of strategy work, and stale/unavailable authority blocks submission.
Backtests use explicit local control and perform no halt queries in their cycle/risk loop.

External Alpaca services now use [bounded account recovery](docs/runtime_hot_path_and_reconciliation.md#bounded-external-paper-account-recovery)
before strategy execution. Configure actual account identity and complete history coverage, then inspect readiness,
retained risk counts and outstanding reservations. See [settings](docs/configuration.md#paper-account-recovery) and
[paper account recovery guide](docs/configuration.md#paper-account-recovery). Recovered paper sessions apply
confirmed cumulative execution updates to the single account owner through synchronous submission responses or
`TraderService.apply_paper_execution_update`. See [broker and portfolio](docs/broker_and_portfolio.md#live-operation).
