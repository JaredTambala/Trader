# Trader Core Architecture

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

A replay and a paper service ask the same question at a decision time. Given the observations already available and the account as it stands, what would this strategy propose? The host gathers the whole proposal before risk sees it. The broker handles an admitted order, the account owner applies any fill, and the store records the decision and its outcome. The [behaviour atlas](behavior_atlas.md#the-invariants-a-cycle-must-preserve) walks that sequence with a missing observation, a rejected order and an interrupted run.

## Purpose and Product Boundary

Core owns market-data ingestion, event persistence, strategy evaluation, risk filtering, broker execution, backtesting, Alpaca paper execution, observability and operator recovery. A Python application can compose those primitives directly. The Console is a separate client boundary with its own API and deployment.

PostgreSQL owns durable runtime evidence. Research knowledge sources, evidence units, embeddings, ingestion reports and method cards belong to `trader_research.infrastructure`. That division matters when a reader follows a research result back to core: the research service identifies the run and core defines the evidence available for it.

Core does own the versioned `console_read` projections over its runtime evidence. Their stable names and compatibility
metadata are installed explicitly rather than constructed by the runtime. The migration does not provision roles or
credentials; the separate Console API and deployment layer own connection, transaction, and future IAM policy.
Backtest reconstruction enters through a selected-run lateral boundary before materializing its account evidence;
comparison performance is correlated to that same selection. Narrow identity/cash rows and one parsed indicator
document per event keep large result payloads out of repeated work. See the
[query flow and preservation contract](event_store.md#console-read-contract). No read cache or additional product state
is introduced, and deploying revised SQL remains an explicit producer installation.

## System Principles

### Safety First

The system defaults to not trading when runtime truth is ambiguous. This is visible in several design choices:

- stale or missing market data causes cycle skip
- broker/account mismatches cause fail-closed startup or cycle abort
- uncertain broker outcomes remain explicit `error` states
- startup recovery repairs local state before the service begins normal execution

### Explicit State Transitions

The [asynchronous durability boundary](event_store.md#asynchronous-durability-contract) separates
research working state from confirmed PostgreSQL evidence. It is accepted by the PO; the ordered storage primitive
and fresh replay integration are implemented. Core owns ordered groups/receipts; research and Console must
confirm their own publication after core completion.
Fresh replay now uses the qualified admission cutover described below; ordinary transactions and external
broker/research publication retain their separate durability boundaries.

The engine does not treat trading as an opaque side effect. Order, fill, run, cycle, and position state are
persisted as explicit, append-only event records. This supports reconstruction, audit, and post-hoc diagnosis.

### Injection-First Composition

Strategies and risk managers are constructed in user code and injected into the runtime. The engine does not own
user-code loading as a primary concern. This keeps the platform behaving like a normal Python library rather than
like a plugin host.

### Core / Standard Boundary

The codebase now enforces a strict package boundary:

- `trader` contains immutable contracts, orchestration, state models, and runtime primitives
- `trader_standard` contains the project-maintained concrete indicators, signals, strategies, and risk managers

Dependency direction is one-way. `trader_standard` depends on `trader`; core runtime code does not import
`trader_standard`.

### Portable Strategy Boundary

`trader.strategies.Strategy` is the only strategy contract supplied by user or maintained code:

<!-- verified: doctest -->
```pycon
>>> from trader.strategies import Strategy
>>> Strategy.__name__
'Strategy'
```

`StrategyHost` is the execution boundary around one run-scoped instance. It materializes bounded bars and account
facts, runs input providers, calls `evaluate`, validates the complete output, records signal/indicator evidence, and
then exposes candidate orders to the existing risk and broker pipeline. The lifecycle methods used by batch, replay,
and streaming orchestration belong to `StrategyHost`; they are not inherited by or available to strategy authors.
This keeps the same source portable between backtest, paper, live, streaming, and console hosts while preserving
the persisted `decision_ts` audit clock and the researcher-facing `as_of_ts` information cutoff.

### Broker-Truth for Live Portfolio State

For Alpaca-backed live trading, the broker account is the source of truth for:

- current positions
- cash balance
- open orders

Local state is preserved as an audit trail and for runtime reasoning, but it is reconciled against the broker rather
than treated as authoritative for live account state.

### Append-Only Auditability

The runtime repairs history by appending new events, not by mutating earlier records in place. Reconciliation,
recovery, and cleanup therefore preserve operator visibility into what the system previously believed and how that
belief changed.

## Logical Components

### 1. Market-Data Ingestion and Replay

This subsystem supplies inspectable market inputs for runtime and research. `market_data.ingestion` owns provider
adapters and replay triggers; `market_data.queries` owns stored-bar reads, including runtime windows and bulk backtest loading;
`StoredRecentBarReader` applies completed-information cutoffs while replay remains in memory; `market_data.quality` owns coverage reports;
`market_data.equity` owns retained equity snapshots and deterministic session/action/eligibility transformations.
Shared source/event and recent-bar contracts remain at the package boundary. PostgreSQL snapshot storage is an
explicit adapter; pure transformations do not depend on providers, research artifacts, MCP or agents.
See [market data](market_data.md) for the responsibility map and public import locations.

Primary responsibilities:

- subscribe to Alpaca websocket feeds
- backfill historical bars
- persist normalized bar events
- emit Postgres notifications for newly persisted bars
- replay stored bars back into the realtime path for deterministic testing or operational workflows

Representative runtime objects:

- `MarketDataStreamRunner`
- `MarketDataIngestor`
- `AlpacaMarketDataSource`
- replay and backfill runners

Backtest replay constructs a typed `RecentBarReader` over the runner's loaded bars and passes it through the strategy
cycle boundary. The reader carries symbol, asset class, timeframe, as-of timestamp, and lookback limit, and returns
latest-first windows without database access. Each replay call receives a cutoff-bound reader over completed intervals. Source labels remain separate from
interval completion and information availability. The valuation cursor also indexes availability, but its carry policy
does not synthesize decision inputs. Ordinary maintained event-store history reads enforce completion by bounding
interval-start labels before the decision cutoff. Streaming and batch admission exclude future information.

Backtest cycle identifiers include the run session and the configured decision symbol subset. This prevents two
overlapping replays from updating one another's lifecycle rows while keeping retries within a run deterministic.

### 2. Event Store and Schema Layer

The event store provides the runtime’s persistence, transaction boundary, and queryable audit trail.

Primary responsibilities:

- bootstrap schema
- persist append-only market, prediction, signal, order, fill, run, session, metrics, and portfolio events
- preserve bounded prediction-to-signal/order lineage
- expose transactional writes and query access
- support filtered writes based on runtime logging configuration
- publish and migrate allowlisted, versioned Console read views outside runtime startup

Representative runtime objects:

- `EventStore`
- `FilteredEventStore`

`PostgresEventStore` remains a writer/bootstrap adapter. The `trader-console-read-contract` command is a separate shell
over producer-owned view definitions; Console application startup verifies and consumes the installed contract through
its own pool and read-only transaction boundary.

### 3. Strategy Layer

The strategy layer consumes market-data context and emits candidate orders. It is intentionally narrow: it should
not own broker-side recovery, portfolio reconciliation, or runtime orchestration.

Primary responsibilities:

- transform market information into trading intent
- encapsulate strategy-specific signal usage
- preserve any necessary strategy-local state across cycles via long-lived injected objects

Representative runtime objects:

- `Strategy`

Representative standard implementations outside core:

- `trader_standard.ToggleUnitStrategy`
- `trader_standard.LongFlatSignalStrategy`
- `trader_standard.build_trend_following_strategy(...)`
- `trader_standard.build_mean_reversion_strategy(...)`
- `trader_standard.build_bollinger_band_strategy(...)`
- `trader_standard.PredictionDrivenStrategy`

Strategies declare an `evaluation_scope`. `per_symbol` strategies run independently for each symbol callback.
`universe_snapshot` strategies run once only after the complete configured universe is synchronized at one decision
timestamp. This distinction is used by cross-sectional and portfolio predictors and is enforced in both backtest and
stream cycle paths.

Core model inference lives in `trader.predictions` as provider-neutral contracts. A `FeatureProvider` produces a
point-in-time, content-hashed `FeatureBatch`; a `Predictor` produces typed raw `PredictionObservation` records under an
immutable `ModelIdentity`; and a strategy-owned `PredictionMapper` converts those outputs into strategy inputs. The
model cannot emit orders directly. `InferenceAdapterProfile` supplies the credential-free provider, version,
configuration-digest, capability, and availability contract used to select an adapter without importing it. Optional
MLflow loading and maintained feature/mapper/strategy implementations live outside core in `trader_mlflow` and
`trader_standard` respectively.

#### Pure component values before execution

Core owns `predictions.scoring` for `SessionCloseInput`, `SessionClose`, `ScoreSnapshot` and the configured
`SessionSignal`/`CompositeSignal` evaluation protocols, and
`portfolio.allocation` for `AllocationInput`, `AllocationDecision`, `AllocationResult` and the `AllocationPolicy`
protocol. They reuse `ObservationProvenance` for ordered subject, decision/availability instants and source identities.
These frozen values have no Research artifact dependency, store, clock service, network client or broker authority.
Research can bind them to retained definitions and validations without making those records part of core arithmetic.

The allocation input intentionally exposes only these calculation dependencies:

<!-- verified: source-excerpt ../portfolio/allocation.py -->
```python
    scores: ScoreSnapshot
    require_full_investment: bool = False
```

The caller supplies an entire score snapshot; the policy returns desired equity fractions and explicit cash.
An unavailable/infeasible result contains no weights, so missing input cannot become a flatten instruction.
Conversion into quantities, holdings deltas, reservations, risk admission and order execution remains owned by the
existing strategy/account boundary. No implicit adapter to the scalar bar `Signal.evaluate` hot path is added:
that supported capability and a complete cross-sectional score have different input and output meanings.

Core validates closed wire shapes, finite Decimal values, complete universes, immutable copies and result
conservation. The maintained package owns return/rank/blend/cap algorithms. No mutable process state is retained:
repeating the exact input and configuration is the recovery mechanism. The
[usage reference](usage.md#pure-score-and-allocation-values) describes clocks, missingness, bounds and numeric
precision; focused core checks live under `tests/trader/predictions/test_score_contracts.py` and
`tests/trader/portfolio/test_allocation_contracts.py`.

### 4. Risk Layer

The risk layer filters candidate orders before broker submission. It exists as a separate composition layer so that
order-generation logic and order-authorization logic remain distinct.

Primary responsibilities:

- inspect candidate orders against runtime context
- reject unsafe or inconsistent orders
- provide explicit rejection reasons
- support composition through ordered pipelines

Representative runtime objects:

- `RiskManager`
- `RiskPipeline`
- `RiskContext`

Representative standard implementations outside core:

- `trader_standard.OpenBuyOrderLimitRiskManager`

Protective exits such as fixed stop-loss and trailing-stop behavior are intentionally implemented in strategy-space
for the standard policy-driven strategies, so the risk layer remains an order-validation layer rather than an
order-generation layer.

### 5. Broker Layer

The broker layer translates engine order intents into venue-specific submission and state lookup behavior.

Primary responsibilities:

- submit orders
- normalize venue-specific status and symbol formats
- normalize fill payloads into audit/accounting fields
- expose positions, account, and order state
- reconcile local audit state against broker reality

Representative runtime objects:

- `Broker`
- `AlpacaPaperBroker`
- `InternalPaperBroker`
- `NoOpBroker`

Broker adapters also follow the functional-core/imperative-shell boundary used by the runtime. `broker.core` and
`broker.internal` own provider calls, clocks, UUIDs, sleeps, logging, and persistence handoff. Deterministic broker
payload shaping lives in `broker.alpaca_domain` and `broker.internal_execution`: request-field normalization,
reconciliation plans, lookup queries, fee math, slippage math, and canonical broker response payloads are pure value
transforms before the adapter shells apply side effects.

### 6. Runtime Orchestration

`TraderService` owns long-lived runtime behavior. It is responsible for starting a trading run, performing startup
recovery, selecting loop vs realtime execution, and ensuring the cycle engine is invoked with stable runtime objects.

Primary responsibilities:

- own injected strategy and risk manager instances
- own a persistent broker instance
- run startup recovery before trading
- reset local Alpaca portfolio snapshots from broker state
- listen for market-data notifications in realtime mode
- avoid overlapping execution through a coalesced single-flight loop

Representative runtime object:

- `TraderService`

The runtime package follows a functional-core/imperative-shell split. `TraderService` remains the orchestration shell:
it owns network listeners, event-store reads and writes, broker calls, logging, metrics worker lifetimes, and cycle
execution. Pure or mostly pure decisions are kept in focused runtime modules:

- `runtime.service_config` normalizes service configuration, Postgres notification payloads, execution-mode choices,
  reconciliation timing, metrics worker settings, and startup seed inputs.
- `runtime.broker_factory` constructs the configured runtime broker so CLI tools and the service use the same broker
  selection path without importing private service helpers.
- `runtime.portfolio_sync` normalizes broker account and position payloads into startup snapshot and fail-closed
  portfolio-mismatch decisions.
- `runtime.order_recovery` shapes local and broker order-recovery values before the `runtime.orders` shell persists
  repair events.
- `runtime.status_payloads` and `runtime.health` convert status query rows into operator-facing payloads and health
  assessments while `runtime.status` owns event-store queries and halt-state writes.

The cycle package follows the same split. `cycle.pipeline`, `cycle.recording`, and `cycle.stream_pipeline` own
event-store access, ordered broker calls, logging, and state mutation. `cycle.orders`, `cycle.broker_state`, and
`cycle.stream` hold the focused decision helpers for recording broker responses, interpreting broker-response side
effects, and planning per-event realtime stream processing.

### 7. Portfolio, Metrics, and Sessions

This subsystem turns event history and broker state into operational state and review artifacts.

Primary responsibilities:

- represent current portfolio state
- persist portfolio snapshots
- record metrics samples and trading-session metadata
- provide the audit trail for later analysis

Representative runtime objects:

- `Portfolio`
- `MetricsWorker`
- run/session event recording in the event store

### 8. Operator Recovery Tooling

Recovery tooling is intentionally separate from the trading entrypoint. Its purpose is to repair or inspect local
runtime state, not to act as another execution modality.

Primary responsibilities:

- inspect local and broker open-order state
- reconcile local order history from broker reality
- perform local-only cleanup of open order state before a fresh run

Representative runtime surface:

- `run_order_recovery.py`
- startup recovery helpers in `order_recovery.py`

## Key Classes and Responsibilities

| Class / Function | Responsibility |
| --- | --- |
| `TraderService` | Owns long-lived runtime execution, startup recovery, broker reuse, and loop/realtime orchestration |
| `run_cycle(...)` | Executes one decision cycle from data availability through persistence and broker interaction |
| `Strategy` | Produces candidate orders from market context |
| `RiskManager` / `RiskPipeline` / `RiskContext` | Filters candidate orders using portfolio, order, price, and runtime metadata |
| `Broker` / `AlpacaPaperBroker` / `InternalPaperBroker` | Executes or simulates order submission and exposes broker state |
| `MarketDataIngestor` / `MarketDataStreamRunner` | Persist bar events and emit runtime triggers |
| `Portfolio` | Represents current positions and cash and persists snapshots |
| `EventStore` | Persists and queries the append-only runtime record |

## Component Diagram

```mermaid
    %% Source: src/trader/docs/architecture.md; Scope: Trader runtime component dependencies
flowchart LR
    Streamer[MarketData Stream / Backfill / Replay] -->|persist bars + NOTIFY| PG[(Postgres Event Store)]
    PG -->|LISTEN/NOTIFY + queries| Service[TraderService]
    Service -->|run_cycle| Cycle[Cycle Engine]
    Cycle --> Strategy[Injected Strategy]
    Cycle --> Risk[Injected RiskPipeline]
    Cycle --> Broker[Broker Adapter]
    Broker --> Alpaca[Alpaca Paper API]
    Broker --> PG
    Cycle --> PG
    Service --> Recovery[Startup Recovery / Order Recovery]
    Recovery --> PG
    Recovery --> Broker
    Service --> Metrics[Metrics Worker]
    Metrics --> Broker
    Metrics --> PG
```

## State Model and Source of Truth

### Event-Store Truth

The event store is the source of truth for the engine’s **audit history**:

- market bars
- run and cycle lifecycle
- signal emissions
- order lifecycle events
- fill records
- position snapshots
- metrics snapshots
- session tagging

This is the record used to explain what the engine believed and did.

### Broker Truth

For live Alpaca trading, the broker is the source of truth for **current account state**:

- current open positions
- cash balance
- live open-order state

This distinction is deliberate. The engine does not assume that its own prior intent history is sufficient to infer
the current broker account state safely.

### Reconciled Truth

The runtime’s stable operational model is therefore:

- local state is authoritative for history
- broker state is authoritative for live account status
- reconciliation joins those two worlds without overwriting the audit trail

## Architectural Rationale

### Why runtime objects are injected rather than config-loaded

The engine’s extension points are strategies and risk managers. Those are user code, not platform-owned configuration.
Direct injection keeps the system simple, Python-native, and externally extensible without central registration.

### Why live portfolio state is broker-sourced

Local intent is not enough to represent live truth. Orders can remain open, fill partially, or be affected by broker
state the engine did not create during the current process lifetime. Pulling portfolio truth from Alpaca is therefore
safer than deriving it solely from local order intent.

### Why recovery is local-state reconciliation, not broker execution

Recovery exists to repair or align the engine’s internal view of the world. It is intentionally separated from trade
execution so operators can reason about state repair without implicitly sending broker-side actions.

### Why UI and client concerns are out of phase

The engine can replay and recover without a client. A Console reader consumes the explicitly installed read projections. Its transport, connection policy and authorisation live in the Console API, so adding a client operation need not give the runtime or the client a new execution capability.

## Retained research inputs

Core market data owns immutable equity capture validation and its PostgreSQL adapter. Backtesting consumes an injected capture and continues to own scheduling and runtime execution. Research services bind qualified manifests to capture IDs; core has no dependency on research. Capture storage is separate from mutable ingestion tables and from research artifact persistence.

## Prediction features during retained replay

`FeatureProvider.build(context=...)` consumes a closed `StrategyContext`. The host-owned
`RuntimePredictionBinding.build_strategy_inputs` consumes the host-materialized lookback before calling feature and
prediction code. The context contains immutable bounded windows, not an event store or a reference
to the full replay history. `BarFeatureProvider` uses `context.read(RecentBarRequest(...))`; requests cannot expand the
symbol scope, window limit or decision cutoff. Returned feature batches must retain the exact requested decision
instant. Custom providers must migrate to this signature; there is no fallback to raw-store callbacks.

The executable workflow check is `tests/cross_package/workflows/test_model_backtest_integration.py`: its retained
PostgreSQL variant deletes mutable input bars before running the qualified specification and still verifies prediction,
signal, order and trade evidence. The fixture is synthetic and does not establish a profitable or qualified E1–E8 model.

## Calendar and derived observation ownership

Core market data owns pure calendar normalization, source-minute aggregation and completed-boundary lookup. Callers supply complete provider calendar evidence; the core performs no hidden calendar network request. Research Data persists the actual derived grid and calendar evidence through its existing artifact store, pinning the source snapshot identity. No interval crosses a regular-session boundary.

## Statistical action treatment

Core market data owns deterministic split/dividend transformations over retained raw observations. Research Data owns durable derived-series artifacts and input lineage. Neither producer mutates runtime positions or cash; payable-date distributions, share-ledger adjustments and financing remain portfolio-accounting concerns. Point-in-time versus retrospective knowledge is an explicit calculation input, not an inferred property of historical retrieval.

## Pre-retention assessment

Core equity quality assesses raw candidate records independently of strict capture construction, preserving evidence that would otherwise be rejected by retention. Research Data persists this assessment as a typed `data_quality_report` variant. The report does not modify bars or runtime authorization. Calendar coverage and the policy are explicit inputs; no source query or policy relaxation occurs inside the deterministic assessment.

## Equity account state and persistence

Core `portfolio.corporate_actions` owns pure signed share/cash transformations and the raw-source action policy.
`portfolio.action_persistence` owns atomic action journal plus complete account snapshots; `backtest.account_actions`
owns effective-time scheduling and post-action price eligibility. Market-data action evidence remains independent of
account mutation. Research and transports consume the core contract rather than reimplementing dividend arithmetic.
Snapshots have completion headers, position counts and database sequence ordering. All recovery consumers replace
whole accounts; unidentified historical rows cannot be inferred into a valid account. See [Broker and Portfolio](broker_and_portfolio.md).

## Research execution policy boundary

`backtest.execution.policy` owns exact recorded-open selection and exclusion semantics shared by execution and offline
labels. `backtest.execution.pending` owns approved-intent queuing and atomic fill/account publication. The runner
owns the merged chronological timeline and bounded strategy context. The pending broker does not generate strategy
signals, bypass risk approval, interpolate missing prices, or call an external broker. This boundary lets E1–E8
consumers test a declared execution delay without embedding future-price lookup in their strategies. Standard
immediate paper-broker behavior remains a different explicit simulation convention.

## Target book composition boundary

`portfolio.targets.models` owns pure netting, actual-holding deltas and contributor attribution. Its persistence module
owns retained decision writes and current-run outstanding-order reads. The maintained `TargetRebalanceStrategy` in
`trader_standard` implements the portable `Strategy.evaluate` contract: its producer receives bounded windows and an
immutable account snapshot, while the core `StrategyHost` supplies pending symbols and persists the plan after output
validation. Core never imports the maintained adapter; the existing risk/broker/account path handles its net orders.
Target generation and numerical optimisation remain research/application responsibilities. There is one account, not a
separate synthetic account for each contributing pair or forecast.

## Cash financing chronology

`portfolio.financing.models` owns pure covered-rate integration and account admissibility; its persistence module
owns immutable policy retention and atomic charge/account publication. `backtest.cash_financing` owns the replay
clock and idle daily boundaries. The runner advances financing before actions and fills, while the pending broker
checks resulting account admissibility before committing execution. This makes cash economics depend on actual
holding time rather than strategy evaluation frequency. No provider calls, broker mutations or research dependencies
enter the deterministic core.


Core `portfolio.targets.mandate` checks the complete book and owns the selectable per-name cap. A change to the book
requires a second whole-account assessment at the same cutoff. The maintained strategy hands the decision to the
host with the original plan. At a recorded open the basket reader reconstructs the permitted holdings and verifies
their feasibility against actual prices and costs. [Target-risk decisions](strategy_and_risk.md#validate-the-aggregate-mandate)
describe the recorded quantities and failure outcomes.

`backtest.execution.terminal` owns the predeclared end-of-run position policy and funded boundary evidence. It reuses
the recorded-open index and pending broker's fee/fill/account publication, enclosing terminal closures and outcome
in one transaction. The runner captures capital before the first cycle and places actual terminal cash after the
last cycle in the result. Ordinary rebalance basket admission remains a separate execution responsibility.

`backtest.accounts` separates pure same-clock mark/NAV/return calculation (`daily`) from bounded ledger reads and
artifact publication (`persistence`). It consumes core retained raw captures and calendar contracts; it does not call
research, agents, MCP or brokers. It reads complete run-specific account snapshots and declared financing, while the
execution runner remains the only owner of fills and posted charges. Research statistics consume its eligible
observation outputs and retain their own methodology.

`backtest.execution.baskets` owns complete research group admission and transaction publication; the pending broker
routes queued run/cycle groups through it under an explicit policy. Core `portfolio.targets` remains the sole mandate
arithmetic owner. The cycle's ordinary risk stage is unchanged; complete execution checks its surviving legs against
the retained original plan. Account guards evaluate the proposed final state, not intermediate leg order.

`portfolio.financing.shorts` owns pure loan/collateral/continuous-fee arithmetic; `short_persistence` atomically posts
interest, stock-loan charges and complete accounts. `backtest.short_financing` advances known marks/rates independently
of strategy dispatch and supplies admission checks to the pending broker. Complete baskets and terminal closures
check the final account rather than intermediate leg order. Source-known split ratios only reconcile mark/share units;
provider acquisition, broker margin and forced liquidation remain outside this research-account boundary.

## Matched account composition

`backtest.comparisons.models` owns common replay configuration and policy-case factories. Its service constructs
independent canonical runners, verifies retained scope/mandate/risk/model equality, composes daily evidence and
persists one content-addressed comparison. It imports only core interfaces. Maintained cash/passive target producers
live in `trader_standard`; callers compose those with the normal target strategy. No alternate executor or benchmark
cash arithmetic exists. Individual runs persist before comparison admission, so a mismatch never conceals their audit.


The E1–E8 qualification campaign crosses these existing public boundaries: retained equity data → cutoff-bound
features/executable labels → supplied core prediction values or target contributions → maintained strategy adapter →
ordinary risk/complete-basket broker → one funded account → daily/matched evidence. Stateful application producers may
consume successive completed contexts and select the first supplied planned action. The platform supplies no hidden
optimizer, training loop or agent authority. The campaign adds no production execution layer.

## Feature producer decision-clock integrity

`RuntimePredictionBinding` requires the returned `FeatureBatch.decision_ts` to equal the caller's requested
decision instant, before invoking the predictor. Internally consistent rows under a shifted clock are rejected,
with requested/returned timestamps in failure evidence. Existing fail-closed, skip and validated-fallback policies
still apply; the invalid batch never reaches inference. Naive request timestamps retain the existing UTC convention.
This closes a custom-provider look-ahead route for E1, but does not establish correctness of arbitrary training data.
Regression and future-bar perturbation evidence: `tests/trader/predictions/test_feature_clock.py`.

Core prediction values own observation meaning and `ObservationProvenance`; core strategy values own the bounded
`StrategyOutput` return contract. The research host adapter materializes inputs and persists producer evidence, while
maintained mappers validate consumer meaning and carry raw lineage forward. No research import enters core, and custom
callbacks never receive an event writer. See [strategy and risk](strategy_and_risk.md#closed-custom-strategy-evaluations).

## Replay diagnostic ownership

`trader.diagnostics` is an imperative-shell adapter over distribution-level `trader_logging`. It scopes a sink,
verbosity and progress counters using ContextVar. The run-owned cycle loop copies the current context for every decision; broker calls remain on the same account-owning thread.
Runner lifecycle, cycle recording and execution adapters publish safe projections of existing outcomes; pure risk and
account calculations do not log. Ordinary module INFO logs stay available outside replay. Inside replay their
replaced detail is counted rather than duplicated; no global logger levels or handlers are changed.

Pending fills publish after the outer transition succeeds: synchronous commit or explicit replay admission. Complete
baskets suppress inner leg publication until that scope exits; rejected admission emits no filled-leg claim. Immediate
replay response/fill/account evidence shares one transition. Diagnostic persistence fields identify admission versus
commit; buffered baskets use `execution.basket_admitted`. Runner errors emit a safe code
without raw exception text, and restore the diagnostic context before propagating the original failure.


Resolved backtest invocation can receive an application-owned `RuntimeLogger`; the runner preserves an existing
operation ID while binding its own run ID. Research can therefore correlate admission and persistence with core
replay without introducing an inward dependency on research. Progress includes elapsed monotonic seconds alongside
historical decision time; it remains bounded at replay boundaries.

Data operational observations are owned by `market_data.diagnostics`, an imperative adapter over `trader_logging`.
Polling, backfill, streaming, replay, stored-query and quality adapters emit explicit bounded facts. Research Data
services can compose the same scoped sink without introducing a core-to-research dependency. Pure calendar,
normalization and eligibility calculations remain independent of logging; their service adapters publish derived
summaries after successful retention. Neither the emitter nor its context owns data persistence or retry policy.

## Operational diagnostic composition

The imperative shell uses `trader.operational` over dependency-free `trader_logging`. Service/cycle scopes own
correlation, metrics threads capture it explicitly, and buffered write batches own their write-scope observation.
The replay diagnostic context retains precedence during backtests and suppresses duplicate routine adapter narration.
No global stdlib handlers or module-level logger mutation are installed. Persistence, control and calculation contracts
are unchanged; see [operations](operations.md#operational-services-storage-and-optional-inference) for outcome semantics.

Core's scalar signal port is `Signal.evaluate(bars) -> SignalEvaluation`: one value plus typed observations from
the same finite window. Maintained implementations and their persistence orchestration belong to `trader_standard`;
core has no dependency on them. Full `Strategy` universe decisions remain a separate research interface.
The runner measures elapsed time with a monotonic stopwatch independently of its reproducible historical run identity.


The [execution walkthrough](runtime_hot_path_and_reconciliation.md#hot-path-overview) connects these components in
code order and identifies which operations block, mutate state, read SQL or cross a process boundary.

## Host-owned bounded risk history

`risk.history` separates validated lifecycle/requirement/view values from the deterministic mutable owner and its
closed serialization boundary. The owner keeps active obligations plus declared terminal summaries, with a scalar
sequence watermark instead of lifetime event-ID retention. Updates and decisions move forward in the host domain
clock; audit row offsets are adapter concerns. A view has no persistence, broker or mutation authority. Manager
composition unions declarations and selects a separate terminal subset per child. `RiskContext` detaches its nested
input containers. Research owns worker transport over these core values; core does not import research.

History is working state, not a reservation ledger or durable checkpoint. Account admission, paper recovery and
asynchronous evidence commitment remain separate boundaries described in the accepted
[risk decision](strategy_and_risk.md#account-snapshot-and-risk-admission-contract).

`BacktestRunner` creates the run-local owner and passes it into both cycle scheduling scopes.
`cycle.risk_history.RiskHistoryEventStore` observes order/fill facts outside the evidence filter and delegates existing
store lifecycle/upsert methods. Pending recorded-open execution uses another observer over the same owner.
Copy-on-write state checkpoints restore history on transaction or admission failure, including nested basket writes.
The observer owns no database recovery or separate cash ledger; it feeds the supplied admission owner. External
Alpaca service cycles receive account-scoped history from bounded recovery, not the old global SQL history reader.


## Host-owned control authority

`control.state` owns immutable `ControlSnapshot` values and a thread-safe `ControlState`. `control.refresh` owns the
strict authoritative reader, its dedicated PostgreSQL connection and a service-owned periodic worker. `TraderService`
starts and closes that worker and passes the owner through cycle orchestration. The reader uses the same existing
global database/schema control scope; it does not install schema, consume operator commands or mutate broker state.

The cycle reads memory at entry, risk construction, proposal admission and immediately before broker invocation,
including after submitted-intent persistence. A failed/stale snapshot blocks independently of manager behavior. No strategy or isolated worker receives
control mutation authority. Late reads cannot reauthorize a retired owner. Local backtest control neither expires on
wall time nor consumes the paper halt. A standalone trading cycle loads once; continued refresh requires the owning
service. Control refresh is independent of pending account-state/reservation and asynchronous evidence work.

## Ordered storage ownership

`event_store.evidence.models` owns immutable serialized operations and ticket/receipt values; `writer` owns queue
coordination, builder reservations, the worker and an independent watchdog; `postgres` owns transactional group
identity, ownership and retry. `policy` validates resource/deadline values and exposes detached health; `encoding`
freezes bounded canonical payloads without a duplicate object tree. The existing
buffered facade owns lifecycle translation and producer-local grouping, while its read-side store remains separate.
The factory creates the write connection on the worker, which also closes it. Metadata writes share this sequence.
The sink pipelines ordered domain statements inside the locked stream transaction, then inserts the new
per-group ledger identities together. Same-batch duplicate digests are checked locally; already-committed
identities are checked against PostgreSQL. The batch map retains references only for the bounded batch. The store reuses one write cursor
within that scope and restores the ordinary write target on every exit; read helpers retain independent cursors.
Only outer COMMIT acknowledgment
advances a receipt. The writer can optionally coalesce pending groups until an oldest-admission deadline, but
capacity pressure, receipt requests and shutdown dispatch immediately. Transport synchronization never owns
research completion authority.

This replaces the old buffer's no-op transaction and caller-side flushing. Fresh replay account mutation now follows
explicit admission, while research artifact publication and paper submission retain separate integration boundaries. The worker retains connection ownership
even when a caller deadline expires; the watchdog wakes callers without closing that connection. Resource/failure
policy and remaining paper integration limits remain explicit in the [durability contract](event_store.md#asynchronous-durability-contract).


`backtest.evidence.ReplayEventStore` owns the opt-in replay admission boundary. Its bounded
`event_store.evidence.retention.ReplayRetention` stores policy identities, accrual cursors, current-clock deduplication
facts and active basket plans. Active order exposure comes from the existing `RiskHistory`, not another order cache.
The cycle history adapter coordinates history rollback; portfolio helpers publish after admission or restore on failed
outer admission. `ReversibleSubmission` is a broker capability implemented only by the local pending simulation.
No strategy or broker callback runs inside an open group. Unconditional cycle-entry flush and account retention reads
are removed only when this run-owned state is present. Final SQL reads, status completion and owned-store teardown
remain barriers. Run-bound receipts and committed progress are implemented; research publication checks them before
saving canonical results, and Console reads the explicit persistence projection. See the [replay contract](backtesting.md#deferred-evidence-and-successful-results).

### Completed evidence and downstream publishers

The runner owns initial stream binding and final `BacktestCompletion`; the event store atomically updates completion
metadata with terminal status. Progress samples writer memory without per-cycle SQL. The core publication validator
reads successful lifecycle and required commitment before metrics, account-derived reports or research publication.
Research and Console retain separate application publication boundaries. An independent PostgreSQL inspector reads
incomplete status plus the durable stream prefix in one statement. See [backtesting](backtesting.md#deferred-evidence-and-successful-results).


## Account commitment state

`portfolio.reservations` owns a pure `ReservationBook`, separating confirmed `PortfolioState` from outstanding
commitments. `models` defines normalized host inputs and explicit policies, `capacity` assesses cash/exposure/quantity
and conditional short constraints, and `state` returns immutable admission/lifecycle/revaluation transitions. It reuses
existing portfolio fill arithmetic and short-policy evidence. It has no I/O or authority to submit orders.
`risk.history` remains the distinct bounded manager-history owner. `cycle.admission.AccountAdmissionState` serializes
publication of the book and the host admission count; `cycle.proposals` owns complete decision gathering, authority
checks and strict ordered manager results. A run-owned lifecycle adapter mirrors actual fills and coordinates history/
reservation rollback with evidence admission. It never applies those fills twice to the execution portfolio. The book's
prior immutable value supports rollback on failed admission. No runtime fallback,
dual write or compatibility path is introduced. See [reservation semantics](strategy_and_risk.md#pure-account-reservation-transitions).

The account-refresh transition validates changed account inputs through the normal constructor with empty
commitment tuples, then privately reinstalls the existing immutable tuples. Identity, policy, capacities and
watermarks cannot change through this transition, and the clock cannot move backward. Public construction
and arbitrary dataclass replacement still validate all retained rows. This avoids a public validation bypass
while making refresh cost independent of completed-order retention.


## Paper startup ownership

`runtime.account_recovery` owns the bounded broker/PostgreSQL recovery adapter, settings and recovered account result.
Its repository reads only at startup or reconciliation boundaries under explicit row/time budgets. It initializes the
existing `risk.history.RiskHistory` and `portfolio.reservations.ReservationBook`; it does not duplicate their domain
rules. `TraderService` publishes the recovered history/current portfolio before cycle dispatch and invalidates both
when reconciliation fails. The broker adapter owns actual account identity and complete bounded remote listing;
`runtime.operator_control` accepts the service-owned recovery callback for human reconciliation. Atomic local
publication does not imply atomic provider snapshots or external fills. `cycle.paper_events` converts confirmed
cumulative executions to unseen deltas; the service supplies one `AccountAdmissionState` to every cycle and delivered
update. Its lock protects capture, admission and account publication. The working book advances beyond the immutable
recovery baseline, without broad cycle-entry or per-fill balance polling. Unknown evidence or exhausted execution-ID
budgets block for recovery. Periodic refresh policy, event subscription and durable pre-submit intent remain separate.


## Run-owned cycle coordination

`cycle.coordinator.CycleCoordinator` owns one lazy `asyncio.Runner` for a backtest/service run. `run_cycle` accepts
an optional explicit coordinator; standalone calls own and close one. Backtest and service owners reuse it across
cycles and close it before successful terminal publication. Its prepared execution plan, strategy identities and
ordered risk composition are built once. The composition deeply detaches/fixes nested descriptor parameters under
the existing stable-constructor-configuration contract. A different strategy/manager object or execution configuration
requires a new coordinator. Per-cycle symbols, timestamps, account/control/history and diagnostic context stay fresh.

The cycle shell gathers the complete async strategy stream, validates/reserves in proposal order, then submits and
applies responses serially on the account owner. There are no internal producer/risk/submission queues, acknowledgement
futures or per-order executor hops. Async source/strategy contracts remain supported; source acquisition and strategy
compute may await their own work, but risk and broker mutation cannot overlap account decisions. Foreign-thread,
nested-loop, overlapping and closed coordinator use fails before execution. Async generators and child compute tasks
are closed/cancelled on completion or failure; cleanup failure prevents successful terminal publication and cannot
replace an original strategy error. Network streaming/reconciliation retain their existing service owners.

No portfolio snapshot or lifecycle evidence cadence is removed. Composition hashing is hoisted, while idempotent
composition-record attempts remain at the existing cycle cadence. This simplifies the shared E1–E8 execution path;
performance evidence is bounded separately in [testing](testing.md#cycle-coordinator-qualification).
