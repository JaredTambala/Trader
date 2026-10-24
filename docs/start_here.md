# Start here

## What Trader is

Trader is a Python and PostgreSQL platform for running trading strategies
against market data and inspecting the resulting decisions. A run can use
historical data with a deterministic backtest broker, or current data with a
paper or live broker adapter. The platform records the inputs, strategy output,
risk decisions, orders, fills, portfolio changes, and summary metrics so that a
run can be inspected after it finishes.

The product supplies execution and evidence infrastructure. A researcher still
defines the strategy, the risk rules, the data scope, and the assumptions used
to interpret the result. A completed run is evidence about those definitions;
it is not a promise of returns or a substitute for research judgement.

## The small set of terms used here

- A **strategy** receives a time-bounded view of data and account state and
  returns candidate orders and optional signal evidence.
- **Risk** checks or changes those candidates against configured rules before a
  broker can receive them.
- A **broker** represents the execution venue. The backtest broker is
  deterministic; paper and live adapters communicate with a venue.
- A **run** is one configured lifecycle. Its cycles, orders, fills, portfolio
  snapshots, and diagnostics form the evidence for that lifecycle.

These terms are expanded with source excerpts in [Trader concepts](concepts.md).

## Select a purpose

There is no required reading order. Use the route that matches the result you
need from this repository:

| Purpose | Begin with | Result |
| --- | --- | --- |
| Learn the platform vocabulary and boundaries | [Trader concepts](concepts.md) | A description of the data, strategy, risk, broker, portfolio, and evidence flow |
| Run a local example | [Environment and local services](environment.md), then [Getting started](workflows/getting_started.md) | A reproducible local run and the records it produces |
| Learn the smallest core implementation | [Core tutorial](_packages/trader/tutorial.md) | A strategy, risk configuration, broker, and result path you can trace in code |
| Write or adapt a maintained strategy | [Strategy authoring](_packages/trader_standard/strategy_authoring.md) | The authoring contract, validation rules, and supported examples |
| Inspect research capabilities | [Research methods and examples](research.md) | The research workflows and the E1–E8 demonstrations they exercise |
| Check whether a capability is ready to rely on | [Product state](product_state.md) | Its implementation state, evidence level, availability, and open limitations |

E1–E8 are demonstrations of platform capability. They are examples and do not
form a required learning sequence.

