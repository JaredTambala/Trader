# Concepts

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

**Primary reader:** a researcher or contributor who needs to predict what a Trader run will do.

**Reader question:** how do bounded information, strategy intent, risk, execution, account state, and evidence become one reproducible run?

**Canonical owner:** this page owns the cross-package vocabulary and relationships. The package-owned pages linked below own the detailed contracts and implementation excerpts.

**Status:** current platform behaviour is described here. Qualification and product readiness are separate claims; see [product state](https://app.notion.com/p/3d0e5fade831812ab92cf6bfa1675418) for the evidence level and remaining limits.

Trader turns a declared information cutoff, strategy code, account state, risk policy, and execution adapter into an inspectable run. The same shape is used for a historical backtest and for paper operation, while the data source, clock, broker, and persistence policy differ. A run is evidence about those declared inputs and assumptions; it is not a claim that a strategy will be profitable in a venue.

For the research journey before execution, use the [research glossary](_packages/trader_agents/glossary.md).
It defines the vocabulary supplied to every research agent, including signal rules versus their observed values,
composite signals versus capital allocation, strategy composition and the separate evidence needed at each step.
Its research meanings preserve the core execution interfaces described on this page; a reusable signal is not the
core `SignalObservation` record, and an allocation target is not a submitted order.

## The mental model

The normal path is a sequence of owned state transitions. A strategy receives a bounded, immutable context and returns a bounded value. The host validates that value before risk or persistence can use it. Risk may approve, transform, or reject candidate orders. Only approved orders reach a broker. Fills update the host-owned portfolio, and the event store records the lineage needed to inspect or reproduce the run.

```mermaid
flowchart LR
    %% Source: docs/concepts.md; Scope: cross-package run data and authority flow
    A["Market data and account snapshot"] --> B["StrategyContext"]
    S["Strategy code"] --> H["StrategyHost"]
    B --> H
    H --> O["StrategyOutput and candidate orders"]
    O --> R["Risk admission"]
    R --> Q["Accepted orders"]
    Q --> X["Broker or deterministic simulator"]
    X --> F["Fills and order status"]
    F --> P["Portfolio state"]
    H --> E["Signal and input evidence"]
    R --> D["Risk decision evidence"]
    X --> T["Order and fill evidence"]
    P --> M["Run result and metrics"]
    E --> M
    D --> M
    T --> M
```

The arrows carry data, not authority. Strategy code cannot call the event store, broker, mutable portfolio, SQL connection, or an unbounded replay reader. The host owns context materialization and output validation; risk owns admission; broker and portfolio adapters own execution and accounting; the event store owns durable lineage. The detailed owners are [strategy and risk](_packages/trader/strategy_and_risk.md), [market data](_packages/trader/market_data.md), [broker and portfolio](_packages/trader/broker_and_portfolio.md), and [event evidence](_packages/trader/event_store.md).

## Where market data comes from

Market data is an input that must be supplied to a run. Trader does not contain an invisible universal market database. A source or loader provides observations, an ingestion boundary normalizes them, and the event store retains the normalized rows that later reads can inspect.

Trader currently obtains external market data from Alpaca's Data API. The adapter requests historical bars through its REST client and receives current bars through its websocket client. It converts each provider response into Trader's normalized OHLCV event shape. Trader also uses Alpaca's Broker API for paper-trading execution; that account and order path is described in [broker and portfolio](_packages/trader/broker_and_portfolio.md). Sample files and static in-memory sources produce the same local event shape with deterministic values for examples and tests.

The lifecycle is:

--8<-- "diagrams/market_data_lifecycle.mmd"

The normalized bar has an observation timestamp, OHLCV values, and optional provider fields. In the runtime contract, `ts` labels the source observation, while `BarTiming.available_at` records the earliest time at which a completed interval may be used. These are separate because a bar labelled `10:00` can describe an interval that is not complete until `10:01`. The host applies that availability boundary before constructing the strategy's `StrategyContext`; a strategy cannot request future or incomplete bars through that context.

The two main paths differ in when the rows arrive:

| Path | How rows arrive | What the run reads |
| --- | --- | --- |
| Backtest | A sample loader, historical backfill, or another source writes the selected historical window before replay. | `BacktestRunner` loads the bounded rows once into an in-memory reader, then replays them without contacting Alpaca or changing bar tables. |
| Paper or live operation | The Alpaca stream persists each completed bar and sends a Postgres notification after persistence. | `TraderService` treats the notification as a wake-up, reads recent rows from Postgres, applies staleness and availability checks, then starts a cycle. |

A notification wakes the service to read the stored row. A failed write leaves no new observation to read. If the same bar arrives twice, the event-store key and ingestion path preserve a single observation.

Trader keeps raw execution bars separate from research-derived inputs. Coverage and gap reports inspect stored bars. An optional `EquitySnapshot` retains source-aware observations for research; session grids, corporate-action transformations, and total-return series are derived artifacts with their own lineage. Those derived series do not replace the raw OHLCV rows used to model execution.

Follow the minute labelled `10:00` into a decision. If its `available_at` is `10:01`, a decision at `10:00:30` can use earlier completed bars only. At `10:01` the new bar can enter the window if its symbol and timeframe match the requested scope. The [market data guide](_packages/trader/market_data.md) explains how the host obtains these clocks.

## What a strategy can see

`StrategyContext` is the input boundary for one evaluation. It carries the UTC `as_of_ts` cutoff, the declared symbols, asset class and timeframe, an immutable account snapshot, finite windows, the declared lookback, mature training labels, and provider inputs. `StrategyContext.read` can move backwards inside that materialized window, but it rejects a future cutoff, a symbol or timeframe outside scope, and a request larger than the declared lookback.

A strategy evaluating that minute receives the window the host already selected. Asking for a longer history inside the strategy cannot restore an excluded row. The [strategy and risk guide](_packages/trader/strategy_and_risk.md) explains the host’s contract.

<!-- verified: source-excerpt ../src/trader/strategies/decision.py -->
```python
@dataclass(frozen=True)
class StrategyContext:
    """Immutable information cutoff, scope, account and historical windows.

    Historical requests may move backwards within the materialized window; they
    cannot expand its declared scope, lookback or information cutoff. Training code
    must also check label outcome maturity with ``require_available``.
    """
```

`Bar.ts` identifies the source observation; availability and interval timing determine whether it is visible at the cutoff. This prevents an unfinished interval or an immature label from silently becoming an input. It does not certify that arbitrary user-provided training data or SQL outside this boundary is honest; those claims need their own research validation.

## What the host does with a strategy

`StrategyHost` is a run-scoped authority boundary. It materializes the context, adds configured provider inputs, calls `Strategy.evaluate`, revalidates the returned `StrategyOutput`, persists strategy evidence, and returns candidate orders to the cycle coordinator. `StrategyOutput` may contain orders, signals, typed prediction observations, and bounded diagnostics, including a valid no-trade result. It contains no broker operation or hidden object state.

This is the production call sequence (the excerpt is checked against [`StrategyHost._evaluate`](https://github.com/JaredTambala/Trader/blob/main/src/trader/strategies/host.py)):

<!-- verified: source-excerpt ../src/trader/strategies/host.py -->
```python
context = materialize_strategy_context(
    decision_ts=decision_ts,
    symbols=symbols,
    asset_class=self._asset_class,
    timeframe=self._timeframe,
    lookback=self.required_lookback,
    reader=reader or StoredRecentBarReader(event_store),
    account=PortfolioState(portfolio.positions, portfolio.cash_balance),
)
context = self._with_provider_inputs(context)
result = validate_strategy_output(
    self._strategy.evaluate(context), context,
    evaluation_scope=self._evaluation_scope,
)
```

The host rejects an invalid output before recording signals or handing orders to risk. A host instance is bound to one run; crossing run IDs is an error, so restart means constructing a fresh strategy instance and replaying from retained inputs rather than deserializing arbitrary Python state.

## How execution and evidence relate

The cycle coordinator keeps the stages ordered:

1. Establish the run and cycle identity and the control authority.
2. Load or ingest the selected market data and the current account view.
3. Evaluate the strategy through `StrategyHost` and retain signal/input evidence.
4. Run the ordered risk pipeline. Rejected candidates remain risk evidence and never reach the broker.
5. Submit approved orders to the deterministic internal broker in a backtest or to the configured paper broker in operation.
6. Apply confirmed fills, fees, and modeled slippage to portfolio state.
7. Persist run, order, fill, position, and metric evidence and record the terminal cycle outcome.

The [execution reference](_packages/trader/execution.md) describes the call order. The [event-store concept](_packages/trader/event_store.md) explains which records make the lineage inspectable. A missing bar, stale control snapshot, invalid output, risk rejection, broker error, or failed evidence write is a meaningful run outcome; it must remain visible as a failure or limitation rather than being represented as a successful trade.

## What a run means

A **run** is one configured execution lifecycle with stable strategy, risk, broker, data-scope, and assumption identities. A **cycle** is one timestamped evaluation inside that run. Deterministic run, cycle, and client-order identifiers make retries and comparisons addressable. Reproducibility requires the same retained data scope, cutoff rules, strategy and risk implementation references, broker assumptions, initial account, and persisted evidence. Postgres is the durable runtime source of truth; an in-memory backtest account is working state that becomes auditable through its snapshots and events.

Backtests use preloaded historical bars and an internal broker, so they do not contact a venue or mutate bar tables during replay. Paper operation uses broker responses as current account truth and appends reconciliation facts to local history. Live venue fill quality, provider corrections that are not retained, and arbitrary external data preparation are outside what a run can prove.

## Trust and ownership

The trusted local host is an in-process execution boundary, not an operating-system sandbox. Managed Python workers add explicit resource and serialization boundaries for admitted code, but they do not grant broker mutation or direct SQL authority. Research, MCP, and agent packages consume these platform contracts through their own adapters; they do not replace the core strategy, risk, broker, portfolio, or event concepts. No research agent may place live orders, clear a halt, reconcile broker state, or write raw SQL.

## How to read capability status

A stored run tells a reviewer what happened with particular inputs. To judge what a platform or research claim covers, look for the stated scope and evidence. The [capability status guide](https://app.notion.com/p/3d0e5fade831812ab92cf6bfa1675418) uses these terms.

| Label | Meaning in this documentation |
| --- | --- |
| **Current** | Implemented behavior described by the present source and tests. |
| **Qualified** | Current behavior with the stated focused, integration, or controlled evidence level. |
| **Partial** | A usable slice exists, but a named dependency, scope, or evidence boundary is still open. |
| **Proposed** | A design or future capability; it is not available to a normal run. |
| **Historical** | A retired name or path kept only to explain migration or prior evidence. |

## E1–E8 examples and E9 validation

The E1–E8 labels are illustrative research demonstrations. E9 describes the reusable validation process around them.
Together they consume the platform capabilities above. Product concepts remain defined by the runtime contracts, and
scientific qualification requires the evidence described in the profiles. The runtime mechanics are documented in the
[extension profile matrix](_packages/trader/backtesting.md#qualified-e1e8-public-extension-profiles); the protocol and
review path are documented in the [research workflow](workflows/research.md).

| Demonstration | Platform capability it exercises |
| --- | --- |
| E1 session momentum | cutoff-bound history, executable labels, and delayed recorded-open fills |
| E2 continuation | target rebalancing, funded cash accounting, and daily account evidence |
| E3 shock response | session grids, action-aware return inputs, and descriptive no-trade replay |
| E4 pairs | shared-account target netting, mandates, complete baskets, and conditional short accounting |
| E5 residual forecasts | supplied prediction observations and constrained target composition |
| E6 allocation | frozen forecast replay, account constraints, and cost-aware comparisons |
| E7 cross-sectional momentum | retained total returns, scheduled targets, and corporate-action-aware accounts |
| E8 dynamic allocation | stateful target production and deterministic first-action consumption |
| E9 protocol-driven validation | immutable protocol compilation, child-run lineage, holdout protection, trial budgets, and review artifacts |

The platform qualification fixtures prove bounded mechanics and known answers. They do not prove that the proposed models, datasets, estimators, or live deployment are ready; the current boundary is recorded in [product state](https://app.notion.com/p/3d0e5fade831812ab92cf6bfa1675418).

## Failure and limitation boundaries

- A future or out-of-scope context request fails before strategy code can use it.
- An invalid or oversized strategy output fails before risk or broker submission.
- Risk rejection is distinct from broker rejection and from an absent fill; each has its own evidence.
- A stale or unavailable live control authority blocks submission and records the reason.
- A broker response with an uncertain outcome requires reconciliation; it is not silently treated as canceled or filled.
- Deferred evidence can leave working state ahead of durable reads until the run-bound completion receipt is committed; a successful result waits for that receipt.
- A passing fixture or backtest is evidence about declared assumptions, not a profitability, deployability, or full E1–E8 qualification claim.

Continue with the [strategy journey](_packages/trader/tutorial.md), then use the focused concept pages for exact fields, persistence details, and implementation-owned limits.
