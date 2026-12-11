# Trader Core Usage Reference

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

Start with the host you need to extend. `BacktestRunner` owns a historical clock and a simulated account. `TraderService` owns a paper session and its recovery boundaries. Both accept caller-constructed strategy and risk instances. The local [replay lesson](tutorial.md) follows one such composition to its stored output. This reference shows how to supply a different component, how to interpret its evidence and where to test the boundary.

## Installation and imports

Trader is one Python distribution containing several packages. From a checkout:

<!-- verified: integration:repository tests/cross_package/documentation/test_package_documentation.py -->
```bash
uv sync --dev --group docs
```

Prefer stable package or subpackage exports. The root `trader` facade covers common composition; specialist value
objects remain under focused modules such as `trader.backtest` and `trader.predictions`.

## Configuration

<!-- verified: doctest -->
```pycon
>>> from trader import build_config
>>> config = build_config({"strategy": {"id": "example"}})
>>> (config.strategy_id, config.mode, config.event_store)
('example', 'once', 'postgres')
```

`load_yaml_config(path)` reads a mapping and expands environment placeholders. `build_config(mapping)` normalizes it
into `Config`. Configuration errors should be resolved before constructing adapters. The complete field map and
precedence rules are in [Configuration](configuration.md).

## Composition entry points

| Concern | Contract or entry point | Concrete choices |
| --- | --- | --- |
| Historical execution | `trader.backtest.BacktestRunner` | always uses bounded historical data and the internal simulation broker |
| Paper execution | `trader.TraderService` | `NoOpBroker`, `InternalPaperBroker`, or `AlpacaPaperBroker` according to configuration |
| Strategy | `trader.Strategy` | caller implementation or `trader_standard` |
| Risk | `trader.RiskManager`, `trader.RiskPipeline` | caller implementation or `trader_standard` |
| Persistence | `trader.EventStore` | `PostgresEventStore` or deliberate `NoOpEventStore` |
| Market data | `trader.MarketDataSource` | static/no-op sources or the Alpaca adapter |
| Replay history | `trader.market_data.RecentBarReader` | runner-owned in-memory reads for backtest strategies |
| Predictions | contracts under `trader.predictions` | feature provider, predictor, adapter profile, mapper, and prediction-driven standard strategy |

`BacktestRunner` accepts explicit strategy, risk manager, spec, universe, starting cash, configuration snapshot, and
assumptions. `TraderService` owns the live service lifecycle and must perform recovery before normal execution.
During replay, the runner supplies a bounded `RecentBarReader` over its loaded bars; ordinary runtime cycles leave the
reader unset and use the event-store history path.

For external paper execution, supply `PaperRecoverySettings` from `trader.runtime.account_recovery` through
`TraderService(..., paper_recovery=settings)`, or include `trader_service.paper_recovery` in `config_snapshot`.
The [executable configuration example](configuration.md#paper-account-recovery) names the required actual account ID,
complete-history inception and bounded evidence budgets. Recovery commits account/history before any strategy callback;
the baseline is available as `service.recovered_account`. Confirmed paper execution updates advance the separate
service-owned working account; `recovered_account.reservations` remains the last immutable recovery baseline. The broker adapter supplies the original approved current-session order and its
cumulative update; the service rejects missing or conflicting evidence for bounded recovery. Internal/no-op services
and historical execution require no remote-account configuration.

The controlled PostgreSQL example in `tests/trader/runtime/test_paper_recovered_cycle_postgres.py` calls the same
service entry after two decisions. A delivery adapter can use this narrow handoff without reading broker balances:

<!-- verified: doctest -->
```pycon
>>> from typing import Mapping
>>> from trader.runtime.service import TraderService
>>> def deliver_confirmed_paper_update(
...     service: TraderService,
...     approved_order: Mapping[str, object],
...     cumulative_broker_update: Mapping[str, object],
... ) -> bool:
...     return service.apply_paper_execution_update(
...         order=approved_order, response=cumulative_broker_update,
...     )
>>> callable(deliver_confirmed_paper_update)
True
```

The update must carry `client_order_id`, `broker_order_id`, canonical `status`, cumulative `fill_qty`, cumulative
average `fill_price` for a fill, and optionally `fill_event_id` and `cumulative_fee_amount`. Acceptance alone does
not create a holding. Duplicate and late partial updates do not charge again; uncertain states retain reservations.

## Result handling

Use `serialize_backtest_result` for plain-data transport. Use `export_backtest_result_json`,
`export_backtest_equity_curve_csv`, and `export_backtest_trades_csv` for stable review artifacts. Exports do not replace
the canonical event-store record used by research services.

## Extension rules

For a strategy, import `Strategy`, implement `evaluate(context)`, and return a complete `StrategyOutput`. Declare its evaluation scope and lookback so the host can assemble the decision inputs. The [strategy host](strategy_and_risk.md#component-responsibilities) checks the output before it forwards orders to risk. Check signature and output in isolation, then inject the instance into a runner. The [portable-strategy test](../../../tests/cross_package/workflows/test_portable_strategy_backtest.py) shows the host exercising this contract across package boundaries.


Try the checkout's [external strategy example](../../../external_strategy_demo.py). It supplies one completed AAPL bar and a flat 1,000-cash account. The host calls `ExternalDemoStrategy.evaluate` with AAPL in scope. The strategy returns one market buy for one share. The cycle uses local replay control and the no-op broker and store selected for the demonstration.

<!-- verified: integration:repository tests/trader/cycle/test_external_strategy_demo.py -->
```bash
uv run python external_strategy_demo.py
```

Find `Cycle order summary` in the diagnostic output. One order was emitted, validated and submitted to the no-op broker. The broker returned zero responses. The final `CycleResult` has status `success`, and the example created no fill or durable trade record. The [cycle test](../../../tests/trader/cycle/test_external_strategy_demo.py) exercises that same script and checks the order's symbol, side and quantity.

- Keep deterministic calculations in value transformations; isolate persistence, clocks, provider calls, and logging
  in adapters or orchestration shells.
- Normalize provider payloads at the boundary.
- Give strategies stable metadata and make state ownership explicit.
- Keep candidate-order creation in strategies and authorization in risk managers.
- Use the broker interface; do not make venue SDK calls from strategy or risk code.
- Test a new implementation directly, then test it through the runtime surface it is intended to use.

## Operational requirements

Postgres-backed paths require the database environment described in the repository
[environment guide](../../../docs/environment.md). Alpaca paths additionally require paper credentials. Core tests and
offline documentation never require live credentials. See [Operations](operations.md) for commands and recovery.

Market-data acquisition and broker order entry support equities. Console read contract 13 uses stock bars for charts, positions and backtest results. When upgrading an older installation, explicitly clear retired crypto market data first. The installer refuses to remove a table containing bars and refuses to cascade through unmanaged dependencies.

## Pure score and allocation values

`SessionCloseInput` carries a complete expected session calendar, positive total-return-index levels and explicit
availability for every declared instrument. Each `SessionClose` supplies both its session date and actual close
instant, including early closes. Missing cells are `None`; omitted instruments or short rows are malformed inputs.
The producer must qualify the calendar and statistical price meaning before constructing this value.

`SessionSignal.evaluate(SessionCloseInput)` and `CompositeSignal.evaluate(tuple[ScoreSnapshot, ...])` are the
runtime-checkable protocols for configured pure producers. Configuration belongs to the producer instance;
evaluation receives only its declared inputs. The scalar bar `Signal.evaluate` remains a separate supported contract.

`ScoreSnapshot` is a dimensionless signed preference over the exact ordered universe. It is neither an expected
return nor a target weight. `ObservationProvenance` supplies the shared decision/availability clocks and opaque input
identities; core never resolves a research artifact. This example consumes already calculated scores:

<!-- verified: doctest -->
```pycon
>>> from datetime import date, datetime, timezone
>>> from decimal import Decimal
>>> from trader.predictions import ObservationProvenance, ScoreSnapshot
>>> from trader.portfolio import AllocationInput
>>> clock = datetime(2026, 1, 2, 21, 1, tzinfo=timezone.utc)
>>> provenance = ObservationProvenance(("XLE", "XLP", "XLU"), clock, clock, ("fixture:reviewed-scores",))
>>> scores = ScoreSnapshot(provenance, date(2026, 1, 2), 21, "available",
...     {"XLE": Decimal(".2"), "XLP": Decimal("-.6"), "XLU": Decimal(".4")})
>>> inputs = AllocationInput(scores, require_full_investment=False)
>>> restored = AllocationInput.from_dict(inputs.to_dict())
>>> restored.scores.to_dict()["scores"]
{'XLE': '0.200000000000', 'XLP': '-0.600000000000', 'XLU': '0.400000000000'}
>>> restored.scores.digest == scores.digest
True
```

The JSON boundaries are closed: unknown fields, floating JSON numbers, nonfinite or oversized decimal strings,
boolean horizons and incomplete universes reject with `ValueError`. Output decimals have 12 fractional places;
inputs retain their supplied finite decimal precision. Arrays/maps are detached and immutable after construction.
Limits are 256 instruments, 4,096 session labels and 65,536 level cells per input. Calculations use an owned
34-digit half-even decimal context; target weights explicitly floor to 12 places and cash absorbs the residual.

An `available` score has a complete vector, including genuine zero scores. `unavailable` and `invalid` scores carry
reason codes and no consumable vector. Raw/ranked stage maps retain inspection values; ordered constituent digests
pin the attempted children even when a composite cannot produce scores. The full wire value determines its digest.

`AllocationPolicy.allocate(AllocationInput)` returns an `AllocationResult`. An available result includes every
instrument's desired equity fraction, cash, and one eligibility/selection/cap explanation in subject order. The
fractions plus cash equal one exactly. Unavailable or infeasible results have no target book and `cash=None`; they
cannot be interpreted as a request to liquidate. Inputs do not accept holdings, pending orders, capital, FX, risk
models or costs. Those require an explicitly extended policy contract and the strategy/account execution boundary.
The [maintained walkthrough](../../trader_standard/docs/tutorial.md#compose-momentum-and-reversal-before-allocation)
calculates these values from session levels. Executable contract checks are
`tests/trader/predictions/test_score_contracts.py` and `tests/trader/portfolio/test_allocation_contracts.py`; this
example is executed by `tests/cross_package/documentation/test_package_documentation.py`.

## Immutable equity inputs

The source facts are explicit inputs, not inferred from bar values. This small executable example creates a capture;
PostgreSQL retention and fresh-process verification are covered by
`tests/trader/market_data/test_snapshots_postgres.py`.

<!-- verified: doctest -->
```pycon
>>> from datetime import datetime, timedelta, timezone
>>> from trader.market_data.queries.domain import BarRecord
>>> from trader.market_data.equity.snapshots import EquitySnapshot, EquitySnapshotSource
>>> timestamp = datetime(2023, 1, 3, 14, 30, tzinfo=timezone.utc)
>>> provenance = EquitySnapshotSource(
...     provider="alpaca", endpoint="https://data.alpaca.markets/v2/stocks/bars",
...     feed="sip", adjustment="raw", timestamp_convention="interval_start",
...     extracted_at=timestamp, security_ids=(("SPY", "example-security-id"),),
...     identity_observed_at=timestamp, symbol_mapping_asof="2023-01-03",
...     corporate_action_policy="raw prices; actions not applied")
>>> row = BarRecord("SPY", "1Min", timestamp, 100, 101, 99, 100, 10, None, None, "alpaca")
>>> capture = EquitySnapshot(provenance, "1Min", timestamp, timestamp, (row,))
>>> capture.snapshot_id.startswith("equity-snapshot-v1:")
True
>>> capture.replay_bars(symbols=["SPY"], timeframe="1Min", start=timestamp, end=timestamp + timedelta(minutes=1))["SPY"][0].close
100.0
```

Construct `PostgresEquitySnapshotStore(connection)`, explicitly call `install_schema()`, then `save(capture)`.
After reconnecting, `load(snapshot_id)` verifies retained observations. Pass the loaded object as
`BacktestRunner(..., data_snapshot=capture)`. The connection and schema are caller-owned; retention does not grant
research agents SQL authority or place live orders.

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

## Session-aligned observations

This example deliberately has only one minute of data: it produces explicit missing observations for the rest of
the declared session. It does not label that session complete.

<!-- verified: doctest -->
```pycon
>>> from datetime import date, time, datetime, timezone
>>> from trader.market_data.queries.domain import BarRecord
>>> from trader.market_data.equity.snapshots import EquitySnapshot, EquitySnapshotSource
>>> timestamp = datetime(2023, 1, 3, 14, 30, tzinfo=timezone.utc)
>>> provenance = EquitySnapshotSource(
...     "alpaca", "https://data.alpaca.markets/v2/stocks/bars", "sip", "raw", "interval_start",
...     timestamp, (("SPY", "example-security-id"),), timestamp, "2023-01-03", "raw; no actions")
>>> row = BarRecord("SPY", "1Min", timestamp, 100, 101, 99, 100, 10, None, None, "alpaca")
>>> capture = EquitySnapshot(provenance, "1Min", timestamp, timestamp, (row,))
>>> from trader.market_data.equity.sessions import ExchangeCalendar, build_session_observation_grid, completed_price_at
>>> calendar = ExchangeCalendar.from_local_records(
...     [{"date": "2023-01-03", "open": "09:30", "close": "16:00"}],
...     source="declared example calendar", extracted_at=timestamp,
...     start_date=date(2023, 1, 3), end_date=date(2023, 1, 3))
>>> grid = build_session_observation_grid(capture, calendar, interval_minutes=1)
>>> (len(grid.observations), sum(row.complete for row in grid.observations))
(390, 1)
>>> completed_price_at(grid, symbol="SPY", session_date=date(2023, 1, 3), local_clock=time(9, 31))
100.0
>>> grid.observations[0].available_at.isoformat()
'2023-01-03T14:31:00+00:00'
```

## Statistical returns around an action

This is a two-minute synthetic session used only to expose the arithmetic, not a real exchange-calendar entry.
The raw price halves, but the supported split produces a zero statistical return.

<!-- verified: doctest -->
```pycon
>>> from datetime import date, datetime, timedelta, timezone
>>> from trader.market_data.queries.domain import BarRecord
>>> from trader.market_data.equity.snapshots import EquitySnapshot, EquitySnapshotSource
>>> from trader.market_data.equity.sessions import ExchangeCalendar, build_session_observation_grid
>>> from trader.market_data.equity.corporate_actions import EquityCorporateAction, CorporateActionEvidence, build_total_return_series
>>> start = datetime(2023, 3, 13, 13, 30, tzinfo=timezone.utc)
>>> observed = start + timedelta(days=1)
>>> source = EquitySnapshotSource("fixture", "https://example.test/bars", "fixture", "raw", "interval_start",
...     observed, (("TEST", "test-security"),), observed, "2023-03-13", "explicit fixture actions")
>>> bars = tuple(BarRecord("TEST", "1Min", start+timedelta(minutes=i), price, price, price, price, 1,
...     None, None, "fixture") for i, price in enumerate((100, 50)))
>>> snapshot = EquitySnapshot(source, "1Min", start, bars[-1].ts, bars)
>>> calendar = ExchangeCalendar.from_local_records(
...     [{"date": "2023-03-13", "open": "09:30", "close": "09:32"}], source="synthetic two-minute fixture",
...     extracted_at=observed, start_date=date(2023, 3, 13), end_date=date(2023, 3, 13))
>>> grid = build_session_observation_grid(snapshot, calendar, interval_minutes=1)
>>> split = EquityCorporateAction("split-1", "test-security", "split", start+timedelta(minutes=1), 2, start)
>>> actions = CorporateActionEvidence("fixture", "fixture-v1", observed, start, start+timedelta(minutes=2),
...     ("test-security",), True, (split,))
>>> result = build_total_return_series(snapshot=snapshot, grid=grid, actions=actions)
>>> [(row["raw_close"], row["total_return_index"]) for row in result["observations"]]
[(100.0, 100.0), (50.0, 100.0)]
```

## Inspect candidate quality before retention

This one-minute fixture has adequate history for the explicitly requested 09:31 one-minute decision window,
but not for a whole-session research sample. It demonstrates why those findings are separate.

<!-- verified: doctest -->
```pycon
>>> from datetime import date, datetime, time, timedelta, timezone
>>> from trader.market_data.queries.domain import BarRecord
>>> from trader.market_data.equity.snapshots import EquitySnapshotSource
>>> from trader.market_data.equity.sessions import ExchangeCalendar
>>> from trader.market_data.equity.quality import EquityQualityPolicy, assess_equity_observations
>>> start = datetime(2023, 3, 13, 13, 30, tzinfo=timezone.utc)
>>> observed = start + timedelta(days=1)
>>> source = EquitySnapshotSource("fixture", "https://example.test/bars", "fixture", "raw", "interval_start",
...     observed, (("TEST", "test-security"),), observed, "2023-03-13", "no fixture actions")
>>> row = BarRecord("TEST", "1Min", start, 100, 101, 99, 100, 10, None, None, "fixture")
>>> calendar = ExchangeCalendar.from_local_records(
...     [{"date": "2023-03-13", "open": "09:30", "close": "16:00"}], source="declared example calendar",
...     extracted_at=observed, start_date=date(2023, 3, 13), end_date=date(2023, 3, 13))
>>> report = assess_equity_observations(rows=[row], source=source, calendar=calendar,
...     policy=EquityQualityPolicy(decision_clock=time(9, 31), history_minutes=1))
>>> session = report["sessions"][0]
>>> (session["counts"]["missing"], session["research_sample_eligible"], session["decision"]["new_trade_data_eligible"])
(389, False, True)
```

## Completed-information reads

This example retains a source label at 10:00 and proves its completed close first becomes visible at 10:01.
The runner supplies this cutoff-bound reader automatically to strategy and prediction feature extensions.

<!-- verified: doctest -->
```pycon
>>> from datetime import datetime, timedelta, timezone
>>> from trader.signals import Bar
>>> from trader.backtest import InMemoryRecentBarReader
>>> from trader.market_data import RecentBarRequest
>>> start = datetime(2026, 1, 2, 15, 0, tzinfo=timezone.utc)
>>> bar = Bar(start, 100, 102, 99, 101, 10, None, None)
>>> reader = InMemoryRecentBarReader(bars_by_symbol={"SPY": [bar]}, asset_class="stocks", timeframe="1Min")
>>> request = RecentBarRequest("SPY", "stocks", "1Min", start, 1)
>>> reader.at_cutoff(start).read(request)
()
>>> end = start + timedelta(minutes=1)
>>> visible = reader.at_cutoff(end).read(RecentBarRequest("SPY", "stocks", "1Min", end, 1))
>>> (visible[0].ts == start, visible[0].timing.available_at == end, visible[0].close)
(True, True, 101)
```

## Signed corporate-action accounting

This pure example shows the arithmetic separately from source retention and execution. The complete runner example
is `tests/trader/portfolio/test_account_corporate_actions.py`; PostgreSQL restart and rollback are exercised by
`tests/trader/portfolio/test_corporate_actions_postgres.py`.

<!-- verified: doctest -->
```pycon
>>> from datetime import datetime, timezone
>>> from trader.market_data.equity.corporate_actions import EquityCorporateAction
>>> from trader.portfolio import PortfolioState, Position, apply_equity_account_action
>>> effective = datetime(2026, 1, 2, tzinfo=timezone.utc)
>>> account = PortfolioState({"SPY": Position("SPY", -10, 100)}, 3000)
>>> split = EquityCorporateAction("split-1", "security-SPY", "split", effective, 2, effective)
>>> account = apply_equity_account_action(account, symbol="SPY", action=split)
>>> (account.positions["SPY"].qty, account.positions["SPY"].avg_price)
(-20.0, 50.0)
>>> dividend = EquityCorporateAction("dividend-1", "security-SPY", "cash_dividend", effective, 1, effective)
>>> account = apply_equity_account_action(account, symbol="SPY", action=dividend)
>>> account.cash_balance
2980.0
```

For execution construct `EquityAccountActions.for_snapshot(raw_capture, action_evidence,
distribution_cash_timing="effective_at")`, then pass the policy as `account_actions` and the exact same capture as
`data_snapshot` to `BacktestRunner`. This explicit convention is not payable-date settlement. Read
[Backtesting](backtesting.md) for coverage, atomic persistence, timing and benchmark restrictions.

## Declare a recorded-open execution delay

The public policy is shared with executable label producers. The complete runner example is
`tests/trader/backtest/test_recorded_open_execution.py`; PostgreSQL retention is verified by
`tests/trader/backtest/test_recorded_open_postgres.py`.

<!-- verified: doctest -->
```pycon
>>> from datetime import datetime, timezone
>>> from trader.backtest import RecordedOpenPolicy
>>> decision = datetime(2026, 1, 2, 20, 30, tzinfo=timezone.utc)
>>> minute_policy = RecordedOpenPolicy("full_minute_delay")
>>> minute_policy.target_at(decision).isoformat()
'2026-01-02T20:31:00+00:00'
>>> RecordedOpenPolicy("full_minute_delay", 2).target_at(decision).isoformat()
'2026-01-02T20:32:00+00:00'
>>> RecordedOpenPolicy("intervening_hour_delay").target_at(decision).isoformat()
'2026-01-02T21:30:00+00:00'
>>> RecordedOpenPolicy("optimistic_next_open", 0).target_at(decision) == decision
True
```

Pass `execution_policy=minute_policy` to `BacktestRunner` with raw inputs and complete atomic order/fill/account logging. Buffered execution requires the runner-owned
working state and final barriers described in [backtesting](backtesting.md#deferred-evidence-and-successful-results).
Use `RecordedOpenIndex(bars_by_symbol).select(symbol=..., decision_at=..., policy=minute_policy)` for an offline label
reference under precisely the same convention. Missing targets return an exclusion reason; they are not shifted to a
later row. For a complete executable label, both its entry and exit windows must still pass the label producer's gates.

## Net absolute targets against actual holdings

<!-- verified: doctest -->
```pycon
>>> from datetime import datetime, timezone
>>> from trader.portfolio import Position
>>> from trader.portfolio.targets import TargetContribution, net_rebalance_targets
>>> contributions = (TargetContribution("pair-1", "security-A", 10), TargetContribution("pair-2", "security-A", -4))
>>> plan = net_rebalance_targets(decision_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
...     securities={"security-A": "A"}, contributions=contributions, positions={"A": Position("A", 2, 100)})
>>> [(target.symbol, target.desired_qty, target.delta_qty) for target in plan.targets]
[('A', 6.0, 4.0)]
>>> [(item.desired_qty, item.contributed_qty, item.netted_qty) for item in plan.contributions]
[(10.0, 6.0, 4.0), (-4.0, 0.0, -4.0)]
>>> [(order["symbol"], order["side"], order["qty"]) for order in plan.orders()]
[('A', 'buy', 4.0)]
```

For normal runtime composition use the maintained `TargetRebalanceStrategy` described in the
[standard usage reference](../../trader_standard/docs/usage.md). The planner is deterministic; execution still passes
through ordinary risk approval, broker pricing and account persistence.

## Declare cash interest and borrowing assumptions

<!-- verified: doctest -->
```pycon
>>> from datetime import datetime, timedelta, timezone
>>> from trader.portfolio.financing import CashRatePoint, CashFinancingPolicy, calculate_cash_accrual
>>> start = datetime(2026, 1, 1, tzinfo=timezone.utc)
>>> end = start + timedelta(days=365)
>>> rate = CashRatePoint(start, start, 0.10, 0.21, "scenario:annual-rate-oracle")
>>> policy = CashFinancingPolicy(start, end, (rate,), "effective_annual_actual_365", "immediate")
>>> round(calculate_cash_accrual(policy, start=start, end=end, cash_balance=1000).cash_after, 2)
1100.0
>>> round(calculate_cash_accrual(policy, start=start, end=end, cash_balance=-100).cash_after, 2)
-121.0
```

The rates above are labelled engineering assumptions, not market-rate evidence. Pass an appropriately sourced policy
as `cash_financing=policy` with explicit initial cash and recorded-open execution to the runner. See the tutorial for
the actual account/restart examples. An explicit zero rate is valid; omitting the schedule is not a financed-account
assumption. The current settlement convention is immediate, and the initial account slice permits long holdings
with positive or borrowed cash but rejects short positions.

## Assess a supplied portfolio mandate

<!-- verified: doctest -->
```pycon
>>> from datetime import datetime, timedelta, timezone
>>> from trader.portfolio import PortfolioState
>>> from trader.portfolio.targets import (TargetContribution, net_rebalance_targets, ExposureInputs,
...     ExposureRange, PortfolioMandate, assess_rebalance_mandate)
>>> now = datetime(2026, 1, 2, 15, tzinfo=timezone.utc)
>>> plan = net_rebalance_targets(decision_at=now, securities={"security-A": "A"}, positions={},
...     contributions=(TargetContribution("idea", "security-A", 6),))
>>> limits = PortfolioMandate("example:v1", 1, ExposureRange(0, 1), .5,
...     {"tech": ExposureRange(0, 1)}, ExposureRange(0, 1), timedelta(minutes=1))
>>> model = ExposureInputs(now, now, "example:declared", {"A": 100}, {"A": "tech"}, {"A": 1})
>>> assessment = assess_rebalance_mandate(plan, account=PortfolioState({}, 1000), mandate=limits, inputs=model)
>>> assessment["violations"]
['name_limit:A']
>>> assessment["measures"]["cash"]
400.0
```

The six-share target exceeds the declared 50% single-name limit. The default target-risk rule vetoes it. The
[maintained strategy example](../../trader_standard/docs/usage.md#supplied-mandate-checks) shows how to select a
per-name cap and inspect a rechecked portfolio. This example is verified by
`tests/cross_package/documentation/test_package_documentation.py`.

## Declare funded terminal handling

<!-- verified: doctest -->
```pycon
>>> from trader.backtest import TerminalPositionPolicy
>>> exit_policy = TerminalPositionPolicy("liquidate_at_end_open", "fail")
>>> exit_policy.to_dict()["timing"]
'predeclared_replay_end'
```

Inject `terminal_position_policy=exit_policy` into `BacktestRunner` with explicit initial cash and recorded-open
execution. Select `TerminalPositionPolicy("retain", "retain_all")` for a declared retained-position account.
The runnable account examples are `tests/trader/backtest/test_funded_terminal_policy.py`; this import example is
verified by `tests/cross_package/documentation/test_package_documentation.py`.

## Choose the daily account clock

<!-- verified: doctest -->
```pycon
>>> from datetime import time, timedelta
>>> from trader.backtest.accounts import DailyAccountPolicy
>>> daily_policy = DailyAccountPolicy(time(15, 30), timedelta(0), "none")
>>> daily_policy.to_dict()["early_close"]
'exclude_if_clock_outside_session'
>>> daily_policy.to_dict()["max_mark_age_seconds"]
0.0
```

After a successful funded/financed replay, call `publish_daily_account_series(event_store=store, run_id=result.run_id,
snapshot=capture, calendar=calendar, policy=daily_policy)` from `trader.backtest.accounts`. Retain its `series_id` and
reopen with `load_daily_account_series(store, series_id)`. The executable complete account examples are
`tests/trader/backtest/test_daily_account_evidence.py`; the import example runs in
`tests/cross_package/documentation/test_package_documentation.py`.

## Require complete research baskets

Pass `rebalance_execution_policy="complete_basket"` to `BacktestRunner` together with retained raw input,
`RecordedOpenPolicy` and `TargetRebalanceStrategy` configured with both mandate and exposure provider. Keep target
plan/order/fill/account logging enabled. Inspect `rebalance_executions` alongside `rebalance_plans` for changed-risk-leg,
reference or actual-price mandate rejection. The executable normal-run examples and independent accounting oracles
are `tests/trader/backtest/test_complete_baskets.py`; they include both one- and two-minute delayed baskets.

## Declare a conditional short account

<!-- verified: doctest -->
```pycon
>>> from datetime import datetime, timedelta, timezone
>>> from trader.portfolio import PortfolioState, Position
>>> from trader.portfolio.financing import BorrowRatePoint, ShortBorrowPolicy
>>> start = datetime(2026, 1, 2, 15, tzinfo=timezone.utc)
>>> loan = ShortBorrowPolicy(start, start + timedelta(days=1), (("security-A", "A"),),
...     (BorrowRatePoint("security-A", start, start, 100, .365, "scenario:declared-loan"),),
...     1.5, timedelta(days=4), "assumed_available", "simple_actual_365_continuous", "zero")
>>> account = PortfolioState({"A": Position("A", -10, 100)}, 2000)
>>> account.cash_balance - loan.validate_account(account, {"A": 100}, start)
500.0
```

Inject `short_borrow_policy=loan` together with the cash-rate policy, raw capture and funded terminal policy.
The numerical example is verified by `tests/cross_package/documentation/test_package_documentation.py`; complete
executed account examples are `tests/trader/backtest/test_short_account_execution.py`. The declared 36.5% scenario
rate on 1000 liability costs 1 per elapsed day; it is not a claim about actual historical borrowing terms.

## Matched account API

Import `MatchedAccountSetup`, `AccountPolicyCase`, `run_matched_accounts` and `load_matched_accounts` from
`trader.backtest`. Setup requires config/spec/raw snapshot, explicit initial cash/positions and assumptions, execution,
financing, terminal, calendar/daily, mandate and action policies; short borrowing is optional but required for shorts.
Each case supplies a unique name, role (`reference`, `cash`, `passive`, `exposure`) and a factory accepting the common
mandate. Pass `setup`, `cases`, `risk_factory` and `event_store` to run; reload by `comparison_id` and store. Use a fresh
strategy/risk instance per case. The complete executable example is verified by
`uv run pytest tests/trader/backtest/test_matched_accounts.py -q`; real persistence by its PostgreSQL companion.

## Choose a qualified research extension

Use the [profile matrix](backtesting.md#qualified-e1e8-public-extension-profiles) to locate a verified starting point.
The executable examples are the public-service calls in
`tests/cross_package/qualification/equity_extension_campaign.py`, checked by
`uv run pytest tests/cross_package/qualification/test_equity_programme_extension_points.py -q` with isolated PostgreSQL.
All model values are labelled engineering fixtures. Replace the supplied feature/forecast/target producer with admitted
research code; preserve the data clock, execution/account policies and evidence path. Do not transplant the test
fixtures as evidence that a strategy or full dataset is qualified.

## Run and cycle identity

Use `deterministic_session_id` for session identity and `deterministic_cycle_id` for a strategy decision cycle.
The former `deterministic_run_id` alias for cycle identity has been removed; it was not an independent run ID.
Construct snapshots with `Portfolio.snapshot` so starting cash and lineage remain explicit.

## Feature producer decision-clock integrity

`RuntimePredictionBinding` requires the returned `FeatureBatch.decision_ts` to equal the caller's requested
decision instant, before invoking the predictor. Internally consistent rows under a shifted clock are rejected,
with requested/returned timestamps in failure evidence. Existing fail-closed, skip and validated-fallback policies
still apply; the invalid batch never reaches inference. Naive request timestamps retain the existing UTC convention.
This closes a custom-provider look-ahead route for E1, but does not establish correctness of arbitrary training data.
Regression and future-bar perturbation evidence: `tests/trader/predictions/test_feature_clock.py`.

Custom research callbacks return `trader.strategies.StrategyOutput`. Import `StrategyDiagnostic` from the same facade
and `PredictionObservation`/`ObservationProvenance` from `trader.predictions` to return bounded producer evidence
independently of orders. See [closed strategy evaluations](strategy_and_risk.md#closed-custom-strategy-evaluations) and the
[executable researcher tutorial](../../trader_research/docs/tutorial.md#retain-a-forecast-even-when-the-decision-is-not-to-trade).

Backtest runtime output now follows the [live replay narrative](backtesting.md#follow-a-backtest-while-it-runs).
Use the shared INFO human/JSON sink to follow decisions, ordered risk outcomes, delayed execution and final evidence;
select DEBUG plus `log_cycle_details=True` for bounded cycle inspection. The injected example demonstrates an
application-owned sink. Other backend producer migrations remain separate.

## Ordered evidence groups

For storage contributors, `BufferedEventStore.group()` admits a whole deferred transition and exposes a `GroupTicket`
after outer exit. `wait(ticket)` returns confirmed commitment; `flush()` confirms the prefix admitted at the call.
`transaction()` waits for its complete outer group and is no longer a no-op. Writer construction requires a worker-side
factory; metadata cannot bypass that writer. See the [API, executable value example and PostgreSQL usage tests](event_store.md#ordered-evidence-writer).

The normal backtest API and default synchronous configuration are unchanged. Do not enable buffering to obtain the
full E1–E8 release qualification: fresh core replay is integrated, while outer research/Console result publication
receipts and release-scale performance remain pending.

Storage integrations can now pass `limits=WriterLimits(...)`, inspect `store.health()`, and supply a
`threading.Event` as `cancel=` to `wait`, `flush` or `close`. Catch `PersistenceFailure` as a failed/uncertain attempt,
never as permission to publish results. A timed-out close can leave the owning worker finishing an external call;
do not close its connection from the caller. See [budgets](configuration.md#evidence-writer-budgets) and
[the operator response](operations.md#evidence-writer-failure-response).


The PostgreSQL writer pipelines statements automatically without changing group APIs or ordering. Optional
`WriterLimits(batch_delay_seconds=0.002)` gathers arrivals for at most two milliseconds from the oldest admission;
default zero adds no intentional delay. `flush`, `wait`, synchronous `transaction` and `close` bypass that window.
A pipeline flush still does not certify persistence; keep using confirmed receipts. See
[batching semantics and executable tests](event_store.md#postgresql-statement-batching).


### Buffered core replay

Keep the existing strategy, risk manager, captured bars and execution policies when supplying a configured
`BufferedEventStore` to `BacktestRunner`. Only the runner creates `ReplayEventStore` and its run-owned retention facts;
do not construct this internal adapter to bypass standalone helper capability checks. Each persisted replay needs a
fresh run ID. An externally supplied store remains caller-owned; close it after use. Successful `run()` return confirms
core evidence and status, while `progress_callback` describes simulation progress and may run before final drain.

The PostgreSQL examples below exercise immediate partial/rejected fills, delayed fills, baskets, financing, actions,
held commits and failure/rollback. They require the guarded `PG_TEST_*` profile documented in [testing](testing.md).

<!-- verified: integration:postgres tests/trader/backtest/test_async_replay_postgres.py -->
```bash
uv run pytest tests/trader/backtest/test_async_replay_postgres.py -q
```

### Verify a completed replay or inspect its durable prefix

The public `trader.backtest` facade exports `BacktestCompletion`, `load_backtest_completion`,
`require_backtest_completion` and `read_backtest_persistence`. For an existing PostgreSQL store, call
`read_backtest_persistence(store, run_id)` to inspect incomplete work without draining it. After successful replay,
`require_backtest_completion(store, result.run_id, result.completion)` verifies the publication precondition.
Only the completion loader requires success; the inspector also returns started/failed attempts.
These public calls and fresh-process readback are executed by `tests/trader/backtest/test_completion_postgres.py`.


## Reserve account capacity without filling orders

In a funded replay the coordinator gathers the complete proposal, applies the configured risk managers and reserves admitted capacity against one run-owned account. A later order sees the remaining capacity even if no fill has arrived. A paper service also has to reconcile its external account and outstanding commitments. Its [startup and cumulative-fill rules](broker_and_portfolio.md#scoped-paper-recovery-and-cumulative-fills) describe that additional boundary.

Work through the account arithmetic below in isolation before changing the admission policy. The example needs no broker or SQL connection. It is exercised by
`uv run pytest tests/cross_package/documentation/test_package_documentation.py -q`.

<!-- verified: doctest -->
```pycon
>>> from datetime import UTC, datetime
>>> from trader.portfolio import PortfolioState
>>> from trader.portfolio.reservations import ReservationBook, ReservationOrder, ReservationUpdate
>>> now = datetime(2026, 1, 5, tzinfo=UTC)
>>> account = ReservationBook("account", "trial", PortfolioState({}, 1000), {"A": 1}, now, now)
>>> first = ReservationOrder(1, "first", "A", "buy", 700, 700, 1)
>>> second = ReservationOrder(2, "second", "A", "buy", 700, 700, 1)
>>> admitted = account.admit((first, second), expected_version=0)
>>> admitted.outcomes
(('first', None), ('second', 'insufficient_cash'))
>>> admitted.book.portfolio.cash_balance, admitted.book.capacity.available_cash
(1000, 300.0)
>>> fill = ReservationUpdate("account", "trial", 1, "fill-1", "first", now, "partially_filled", 200, 200)
>>> partial = admitted.book.apply(fill, expected_version=admitted.book.version)
>>> partial.portfolio.cash_balance, partial.capacity.cash_reserved, partial.capacity.available_cash
(800.0, 500.0, 300.0)
>>> partial.apply(fill, expected_version=0) is partial
True
```

A new admission must use the current version and fresh increasing ordinals. Pass original `basket_order_ids` for complete
local admission. Supply explicit `ReservationPolicy` for credit, gross limits or conditional borrowing; no pending sale
supplies cash. Retain policy/bounds in provenance when embedding this primitive. See the
[full state contract](strategy_and_risk.md#pure-account-reservation-transitions) for cancellation, reconciliation and
bounded replay/duplicate behavior.

## Select account admission explicitly

`BacktestRunner(..., reservation_policy=ReservationPolicy(capital="funded"))` reserves known cash and fees for
final approved orders before any order in that strategy decision reaches the broker. Pending sales cannot finance
pending buys. `ReservationPolicy(capital="credit", credit_limit=500)` names a finite additional cash allowance;
it does not supply interest or stock-loan assumptions. Cash-only unconstrained policy still prohibits unsupported
shorts. Omitting the parameter selects the retained research convention, explicitly recorded as unconstrained cash
with unborrowed shorts; existing financed and complete-basket execution guards remain active.

The executable [funded admission example](../../../examples/funded_admission.py) takes a caller-owned event store
and immutable five-minute snapshot, runs ordinary custom Python strategy code through delayed execution, and retains
its capital policy in `runs.config_snapshot.account_admission` and `result.review_scope.reservation_policy`.
Its documentation check is `tests/trader/backtest/test_funded_replay_admission.py`.

<!-- verified: doctest -->
```pycon
>>> from trader.portfolio.reservations import ReservationPolicy
>>> policy = ReservationPolicy(capital="funded")
>>> (policy.capital, policy.credit_limit, policy.allow_unborrowed_shorts)
('funded', 0, False)
```


## Explicit cycle resource ownership

The normal `BacktestRunner` and `TraderService` journeys manage compute resources automatically. Advanced callers
running several standalone cycles can use `with CycleCoordinator() as coordinator:` from `trader.cycle`, passing
`coordinator=coordinator` to each `run_cycle` call. Keep the strategy, risk-manager objects and their constructor
configuration stable throughout that scope. Per-cycle market-data symbols and decision inputs remain explicit.
Leaving the scope closes the async loop. Do not invoke it inside another running event loop or from another thread.
`tests/trader/cycle/test_coordinator.py` and `test_coordinator_completion.py` verify reuse, public async capability,
context isolation and failure cleanup. The ordinary researcher tutorial is unchanged.
