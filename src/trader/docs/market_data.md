# Market Data

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

Suppose two symbols have bars stamped with the same exchange time. Before a universe strategy can compare them, the host must know whether both observations were actually available at its decision time. A stored timestamp alone cannot answer that question. Start with the provider or fixture, identify the meaning of its timestamps, and follow the bars into the bounded window given to the strategy.

`trader.market_data` owns the trip from provider payload to stored reads, quality evidence and retained equity inputs. The [strategy host](strategy_and_risk.md) owns the context passed to user code. Provider entitlements, unretained corrections and arbitrary SQL or feature construction limit what the runtime can guarantee. Dataset qualification for an experiment requires separate evidence. See [product state](https://app.notion.com/p/3d0e5fade831812ab92cf6bfa1675418).

Use the operation you need to find its implementation.

| Subpackage | Responsibility | Starting point |
| --- | --- | --- |
| `ingestion` | Provider adapters, backfill, streaming, sample loading and replay notifications | `backfill`, `stream`, `sample`, `replay` |
| `queries` | Typed reads from mutable event-store bar tables | `domain.BarQuery`, `stored.fetch_all_bars` |
| `quality` | Stored-data coverage, gap reports and command output | `stored`, `gaps`, `reports` |
| `equity` | Retained source-aware inputs, exchange sessions, corporate-action return inputs and observation eligibility | `snapshots`, `snapshot_store`, `sessions`, `corporate_actions`, `quality` |

Shared normalized event/source contracts stay in `domain`; bounded strategy-history contracts stay in `recent_bars`.
Provider and PostgreSQL adapters own I/O. Session construction, corporate-action statistical returns and eligibility
assessment are deterministic calculations. Research persists their derived artifacts in `trader_research.data`.
Account-level corporate actions belong to the portfolio/broker boundary, not the statistical return builder.

These are the canonical import locations. The former flat implementation modules have been removed; repository
callers and executable examples use the new locations directly. The grouping changes navigation, not data identities,
provider entitlements or experiment qualification.

## Data lifecycle and the OHLCV contract

The package has five stages: obtain a provider or fixture payload, normalize it into a local event, retain it, read
that event through a bounded runtime query, and apply the availability gate. A strategy only sees the final bounded `Bar` window; it does not receive an
Alpaca client, an event-store connection, or an unfiltered response mapping.

| Stage | Current implementation | Output and responsibility |
| --- | --- | --- |
| Obtain | `AlpacaMarketDataSource`, `MarketDataBackfillRunner`, `MarketDataStreamRunner`, `StaticMarketDataSource`, or the sample loader | Provider or fixture payloads for a declared symbol, asset class, timeframe, and window |
| Normalize | `build_alpaca_bar_event` and the event constructors in `trader.market_data.domain` | `StockBarEvent` with UTC timestamp, OHLCV, optional VWAP/trade count, source, and ingestion time |
| Retain | `MarketDataIngestor` or the backfill/stream persistence path | Idempotent rows in `stock_bar_events`, plus a notification after successful writes |
| Read | `BarQuery`, `fetch_all_bars`, `StoredRecentBarReader`, or `InMemoryRecentBarReader` | Typed rows and bounded windows used by a backtest or a live cycle |
| Gate | `BarTiming`, completed-bar checks, staleness checks, and `StrategyContext` validation | Only information available at the decision cutoff enters strategy evaluation |

Trader currently obtains external market data from Alpaca's Data API. The REST and websocket clients supply provider
payloads; the normalization boundary maps those payloads into Trader's provider-neutral event and `Bar` contracts. A
backtest can then use retained rows or a deterministic static source, while production can use the Alpaca clients. The
source value currently records the generic `alpaca` provider label. It does not fully identify a stock feed, adjustment
convention, or stable security identity, so those properties require separate configuration or retained provenance.

The runtime `Bar` contract is the final strategy-facing form:

<!-- verified: source-excerpt ../signals/bar.py -->
```python
@dataclass(frozen=True)
class Bar:
    """Normalized OHLCV input consumed by indicators and strategies.

    Bars are generally passed latest-first. Optional `vwap` and `trade_count`
    fields preserve provider details when available without forcing every data
    source to supply them. ``ts`` remains the source label; ``timing`` describes
    the interval and earliest permitted use once normalized at a runtime boundary.
    """

    ts: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    vwap: float | None
    trade_count: float | None
```

Alpaca's response is mapped field by field and incomplete payloads are discarded before persistence:

<!-- verified: source-excerpt ../market_data/ingestion/alpaca_payloads.py -->
```python
def build_alpaca_bar_event(
    *,
    asset_class: str,
    symbol: str,
    bar: object,
    ingested_at: datetime,
    timeframe: str,
    source: str = "alpaca",
) -> StockBarEvent | None:
    """Convert one Alpaca bar payload into a local market-data event."""
    require_equity_asset_class(asset_class)
    ts_value = _bar_value(bar, "t", ("t", "timestamp", "time"))
    open_value = _bar_value(bar, "o", ("o", "open"))
    high_value = _bar_value(bar, "h", ("h", "high"))
    low_value = _bar_value(bar, "l", ("l", "low"))
    close_value = _bar_value(bar, "c", ("c", "close", "price"))
    volume_value = _bar_value(bar, "v", ("v", "volume"))
    if None in (ts_value, open_value, high_value, low_value, close_value, volume_value):
        return None
```

The event retains the source timestamp and adds `ingested_at`, so callers can distinguish when an observation describes
from when Trader accepted it. At the strategy boundary, `BarTiming.interval_end` and `available_at` prevent a completed
OHLCV value from being used before it is available. Mutable event tables keep the interval-start label; retained
research inputs can carry the richer timing information when the source provides it.

## Backtest operation

Backtests do not fetch live data and do not write bar data. They read historical bars that already exist in Postgres.

Flow:

1. The sample loader, backfill, or another ingestion path writes bars before the backtest starts.
2. `BacktestRunner` loads bars for the requested symbols, asset class, timeframe, and date window.
3. Lookback bars are included so indicators have enough history.
4. The in-memory bar set becomes the market-data source for `run_cycle`.
5. Missing or sparse bars can produce warnings depending on backtest data assumptions.

Reproducible sample workflow:

<!-- verified: integration:postgres/provider tests/trader/market_data/test_ingestion.py tests/trader/market_data/test_backfill.py -->
```bash
docker compose -f docker-compose.postgres.yml up -d
uv run python examples/load_sample_market_data.py
uv run python examples/run_reproducible_backtest.py
```

The checked-in sample uses synthetic `DEMO` stock bars under `examples/data/`.

Because the replayed bar set is loaded before the run, the backtest sees a stable input dataset. That makes the result
repeatable, but it also means the result is only as good as the stored bars, the selected timeframe, and the configured
fallback assumptions.

Research qualification adds a read-only `fetch_all_bars` query for one bounded scope. Data records a canonical
`sha256:bar-content-v1` identity over those rows, including source, before a research backtest is submitted. The
research execution preflight recomputes the identity and refuses to replay when rows, coverage, or source semantics
changed after inspection; ordinary chart reads remain bounded by their pagination limit.

This content check detects drift against the inspected rows; it does not retain a versioned copy from which an older
dataset can be restored. In-memory stability is likewise limited to the loaded run. Neither establishes historical
provider-correction versions, adjustment provenance or point-in-time universe membership.

## Live operation

Realtime operation normally uses a separate market-data stream process:

<!-- verified: integration:postgres/provider tests/trader/market_data/test_ingestion.py tests/trader/market_data/test_backfill.py -->
```bash
uv run python run_market_data_stream.py configs/example.yaml
```

Flow:

1. `MarketDataStreamRunner` receives bars from Alpaca websocket data.
2. Bars are inserted into `stock_bar_events`.
3. If the insert is not a duplicate, Postgres emits a `NOTIFY` payload.
4. `TraderService` receives the notification and invokes a trading cycle.
5. `run_cycle` reads recent bars from Postgres and applies staleness checks.

The inserted bar row is the durable fact. The notification is only a wake-up signal for the service. Bar tables are
idempotent on `(symbol, timeframe, ts, source)`, so retrying a loader or backfill should not create duplicate input
facts.

Stock ingestion selects a configured feed such as IEX or SIP, but the current ingestion paths persist the generic
`alpaca` source. That source value alone cannot distinguish the feed, adjustment convention or stable security
identity. Those distinctions must not be inferred from the row key or its content hash.

A configured research stock download on PostgreSQL binds its operation ID to the provider, effective feed,
symbols, timeframe, window, row limit and a digest of its prepared request lineage. Inside the bar transaction,
the stock writer counts each normalized input and sums the number actually inserted by PostgreSQL. It records
both in `stock_backfill_receipts` before commit. A failure to insert that receipt rolls back the bars.
Delivery of the same batch reopens its first counts. A conflicting binding under the same ID fails.
The research service claims the operation before fetching. Independent concurrent calls to the core runner can
both fetch before either write commits, but the writer serializes duplicate local delivery by operation ID.

`MarketDataBackfillRunner.run()` returns the accepted count. Twelve already-present keys can yield twelve
accepted and zero inserted. A completed empty batch records zero for both counts. Per-operation feed identity
describes the download request. An existing row under the generic `alpaca` key retains its original payload.
The receipt supplies no evidence of provider charges. The marked upgrade and repeat-delivery example is
`test_stock_batch_upgrade_and_repeated_delivery_keep_first_local_effect` in
`tests/trader/market_data/test_backfill.py`.

Historical backfill:

<!-- verified: integration:postgres/provider tests/trader/market_data/test_ingestion.py tests/trader/market_data/test_backfill.py -->
```bash
uv run python run_market_data_backfill.py configs/example.yaml
uv run python run_market_data_backfill.py configs/example.yaml --dry-run --json --symbols AAPL,MSFT --asset-class stocks --timeframe 1Min --since 30d
```

Replay through realtime path:

<!-- verified: integration:postgres/provider tests/trader/market_data/test_ingestion.py tests/trader/market_data/test_backfill.py -->
```bash
uv run python -m trader.market_data_replay configs/example.yaml
```

Data-quality checks:

<!-- verified: integration:postgres/provider tests/trader/market_data/test_ingestion.py tests/trader/market_data/test_backfill.py -->
```bash
uv run python run_data_quality.py configs/example.yaml
uv run python run_data_quality.py configs/example.yaml --output-json artifacts/data_quality/example.json
uv run python run_data_quality.py configs/example.yaml --output-json artifacts/data_quality/example.json --json
```

The data-quality command returns a structured report and can write JSON with a stable `report_id`, generated
timestamp, symbols, asset class, timeframe, start/end, per-symbol summaries, gap counts, and maximum gaps. Set
`data_quality.max_gap_samples` to cap detailed gap records per symbol (default `100`; `0` keeps counts only).
`gap_samples` records each symbol's `total_count`, `retained_count`, `truncated_count`, `truncated`, and first observed
`records` in timestamp order. The full missing/expected counts remain in `summaries`, even when details are truncated. The report ID
includes the sample bound and retained evidence, while generation time remains outside its identity. Research
runs can attach an existing report with `--data-quality-report` or generate one with `--run-data-quality`.
Sprint 5 discovery also runs data quality before recommendations and treats missing reports or missing gaps as
promotion blockers under the conservative profile.

## Configurability

Shared market-data config:

<!-- verified: config -->
```yaml
market_data:
  source: alpaca
  asset_class: stocks
  stock_feed: iex
  symbols:
    - SPY
  max_age_seconds: 604800
```

Backfill config:

<!-- verified: config -->
```yaml
backfill:
  since: 40d
  timeframe: 1Min
  symbols:
    - SPY
  asset_class: stocks
  limit: null
```

Stream config:

<!-- verified: config -->
```yaml
stream:
  symbols:
    - SPY
  asset_class: stocks
  timeframe: 1Min
```

Replay config:

<!-- verified: config -->
```yaml
replay:
  asset_class: stocks
  symbols:
    - SPY
  timeframe: 1Min
  start: "2026-01-20T00:00:00Z"
  end: "2026-01-21T00:00:00Z"
  cadence_seconds: 0.2
  notify_channel: market_data
  limit: null
```

When a separate stream/backfill process owns bar writes, the trader-service YAML should usually use:

<!-- verified: config -->
```yaml
market_data:
  source: noop
```

Backfill, streaming, replay, and trading can run as separate processes because Postgres is the boundary between data
and execution. Realtime notification avoids constant polling by the trading service.

## Current limits

The 15 October 2026 read-only equity access audit found 659,270 local stock bars across 69 symbols in
`trader-postgres`, but none for the frozen programme's 38 instruments. Authenticated provider requests separately
established SIP access for the 2023-01-03 through 2025-12-31 window: SPY returned 611,283 minute bars and QQQ 640,204,
covering all 752 provider-calendar sessions. Both requests exhausted pagination; neither returned nonpositive or
inconsistent OHLC or zero-volume bars. These counts include extended hours and are not counts of eligible research
observations. Session construction and full quality qualification remain necessary.

All 38 instruments returned 752 daily bars each, and a six-minute SIP access probe returned all 228 requested bars.
Raw and adjusted-price requests succeeded; the action endpoint returned 428 cash dividends, seven forward splits,
seven cash mergers and two stock mergers for the queried symbols, with pagination exhausted. Those retrospective
records do not establish when an action was historically known. Current asset UUIDs were available for all 38 names;
current shortable/easy-to-borrow flags do not establish historical borrow availability or fees.

The hourly access audit stopped at its declared 55-page limit with pagination unfinished; it is not a complete
cohort-coverage finding. Provider clock-hour bars cannot supply the missing 11:30 boundary by interpolation. The
minute-data route remains required for session-aligned inputs. The audit did not load provider bars into the runtime
tables or buy data. See the [research data guide](../../trader_research/docs/data.md#equity-feasibility-scope) for
the frozen cohort, independent study dispositions and retained evidence.

- No partitioned market-data storage.
- No retention policy.
- Explicit immutable equity captures are available; automatic versioned capture during general ingestion is not.
- No distributed data ingestion coordinator.
- Corrections create new identities when explicitly retained; mutable ingestion rows do not retain revision history.
- Exchange calendars are not universally enforced in the runtime.
- Supplied USD split/dividend evidence supports statistical returns and account actions; provider procurement and unsupported action types remain outside that contract.

The equity programme requires exchange-session boundaries, early closes, partial-hour eligibility and separately
identified raw execution and total-return modelling series. The retained equity producers below supply those derived datasets; older general gap/session checks alone do not establish them. A suitable historical cohort and feed must be verified per study; synthetic sample bars establish
engineering behaviour only. See [backtesting](backtesting.md#replay-bar-read-boundary) for the separate limitation
on when a stored bar's full OHLCV is available to a strategy.

## Immutable equity capture retention

`trader.market_data.equity.snapshots.EquitySnapshotSource` records provider, credential-free endpoint, feed, adjustment, extraction time, timestamp convention, UTC storage, stable security IDs with observation time, symbol-mapping as-of date and corporate-action policy. `EquitySnapshot` validates and freezes normalized observations. Its content-derived identity includes those source facts; a correction, new extraction or feed change creates a distinct capture. Retention does not certify session eligibility, historical universe membership, action availability or completeness.

`PostgresEquitySnapshotStore` in `trader.market_data.equity.snapshot_store` accepts a caller-owned psycopg connection. Install its schema explicitly, save a capture, then load its exact ID. Save is atomic and idempotent for an identical capture. Loading verifies row count and content digest; missing or altered data fails instead of consulting ingestion tables. The adapter exposes no update/delete operation; database administrators can still mutate storage, which read verification detects.

Pass the loaded capture as `BacktestRunner(data_snapshot=...)`. Replay and warmup use only retained observations within the declared capture; symbols/timeframes/windows outside it fail. Capture sufficient pre-window history for the strategy's warmup. This is a library capability; provider ingestion does not automatically retain captures or infer feed facts for older rows.

## Exchange-session observation grids

Once a capture can be reopened by ID, its remaining question is coverage. A timestamp present in storage can still fall outside the intended session. A scheduled session can also lack a bar. The exchange grid supplies the expected observations so those two cases can be distinguished before a signal is evaluated.

`ExchangeCalendar.from_local_records` normalizes a complete, explicitly bounded provider calendar response into New York session dates and UTC opens/closes using `zoneinfo`. The calendar identity retains source, extraction time, covered dates and every session boundary. Missing dates mean closure only inside that complete declared coverage; the producer does not guess holidays from weekdays.

`build_session_observation_grid(snapshot, calendar, interval_minutes=60)` requires retained one-minute bars. It accepts declared interval-start or interval-end labels, excludes extended hours, and aggregates bins anchored at the regular-session open. A 09:30–16:00 session yields six complete hours and a marked 30-minute final interval; a 09:30–13:00 early close yields three hours and a marked 30-minute interval. `interval_minutes=1` produces the minute grid. `available_at` is the interval end. Provider clock-hour aggregates are rejected as insufficient to reconstruct session-hour OHLC.

Every missing constituent minute is retained as exclusion evidence and the affected bin has no OHLCV values. A complete partial interval is distinct from an incomplete full interval. `completed_price_at` requires an exactly matching completed boundary: 11:30 uses information ending at 11:30, not the close of the bar beginning then. Missing/closed/out-of-session boundaries fail without stale substitution. Grids never combine close-to-open movement into an hourly observation; overnight and same-clock return construction remains separate.

## Raw prices and action-aware statistical returns

`EquityCorporateAction` records stable action/security IDs, effective time, split ratio or cash amount, currency and separately observed `known_at`. `CorporateActionEvidence` pins the source/version, extraction time, securities and complete effective-date coverage. Pagination success alone is not this coverage assertion. Duplicate action IDs, invalid amounts and inconsistent coverage are rejected.

`build_total_return_series` consumes a raw retained snapshot, its complete session grid and action evidence. It preserves `raw_close` and produces a separate forward total-return index starting at 100. Between observations, begin with one share, apply split ratios to shares, accrue dividends per then-current share, and value shares plus cash at the next observed close. The index assumes reinvestment at that observation. Simultaneous dividends use the explicitly declared post-split share basis; splits are applied first. Actions effective exactly at an interval-end boundary apply to the following observation, because the completed close precedes that boundary.

This is a statistical reinvestment convention, not a payable-date account ledger or executable adjusted price. Already-adjusted inputs are rejected to avoid double adjustment. Missing effective-date coverage, unsupported actions (including mergers/spin-offs) and currency mismatches block production. Default `point_in_time` mode also blocks unknown or late knowledge timestamps; explicit `retrospective` mode retains that limitation in the output and identity. No future action is used to back-adjust earlier index observations.

[Alpaca's action API](https://docs.alpaca.markets/us/reference/corporateactions-1) filters by processing dates and does not guarantee immediate action availability. The retained feasibility response therefore cannot automatically establish complete effective-date coverage or historical announcement knowledge. No automatic adapter silently makes those assertions.

## Equity observation exclusions and data readiness

`assess_equity_observations` assesses candidate `BarRecord` observations before strict immutable retention, because malformed/duplicate inputs cannot enter a valid capture. A supplied complete `ExchangeCalendar` defines the requested session range; `EquitySnapshotSource` defines source/security semantics. The report pins all candidate content, calendar and an explicit `EquityQualityPolicy`. It preserves per-symbol/session missing, duplicate, conflicting, invalid OHLC/volume/auxiliary, zero-volume and source-mismatch findings. Non-finite values remain explicit invalid-numeric evidence rather than JSON NaNs. Unscoped records and extended-hours/closed-date observations are reported separately. No repair, overwrite, forward fill or order submission occurs.

`research_sample_eligible` is a retrospective whole-session finding. `decision.new_trade_data_eligible` examines only the policy's completed trailing minute window at its New York clock, with explicit latest-valid age and exclusions. A later afternoon defect does not change the earlier morning window. This is data readiness, not order/risk authorization or proof that a later fill exists. Ambiguous unscoped rows block whole-sample acceptance; decision-window findings describe only the successfully scoped observations.

The default policy requests 60 completed minutes ending at 11:30, maximum age 60 seconds, normal sessions and positive volume. These are explicit configurable platform defaults, not a silent selection of every experiment's policy. Early-close or zero-volume allowances require a changed policy, remain visible in findings, and change report identity. Missing required history is never excused by a permissive staleness bound.

## Completed information at the execution boundary

Stored/provider bars use interval-start labels. Replay normalizes them into explicit interval/availability clocks;
retained equity captures supply their own start/end convention. A close is readable only at or after availability.
The [backtesting guide](backtesting.md#replay-bar-read-boundary) documents decision, history and valuation behavior.
Historical query APIs remain raw data inspection tools; they are not strategy readers. Use the runtime-injected reader
for features and decisions. Session and action producers remain offline transformations and may see later data when
constructing explicitly labelled research outputs; they do not grant runtime access to those outputs.

## Stored history ownership

`StoredRecentBarReader` in `trader.market_data` implements the same `RecentBarReader` contract as retained replay.
It accepts a normalized `RecentBarRequest` and returns latest-first bars whose intervals have completed by the
explicit decision time. Stored provider rows are interval-start labelled; retained end-labelled inputs continue
through the in-memory reader with their explicit timing. Missing stores or symbols yield an empty window;
zero-volume bars remain valid observations. Source-aware inventory and retained capture continue to use
`queries.stored`, preserving source identity rather than collapsing source records into strategy bars.

Stored inventory and quality reads report `EventStoreConnectionUnavailable` when the connection is missing or drops
during a query. A database error on an available connection, such as a cancelled query, retains its original cause
and propagates to the caller.

`queries.runtime` owns stored strategy-bar decoding, bounded recent reads, bulk replay windows with strictly
pre-window warmup, and valuation price lookups. Backtest orchestration loads the window once; it does not query
per decision. Standard strategies and prediction features request history through this core boundary.
The executable boundary checks are `tests/trader/market_data/test_stored_recent_bars.py` and
`tests/trader/backtest/test_recent_bar_reader.py`.

## Alpaca normalization ownership

Polling, historical backfill and streaming use `ingestion.alpaca_payloads.build_alpaca_bar_event` for required OHLCV
fields, object/mapping aliases, UTC timestamp conversion, optional VWAP/count and equity event construction.
Backfill still requires a declared timeframe; streaming requires a symbol on the incoming message and supplies its
receipt clock. Each adapter preserves its configured source label. Missing required fields produce no event;
malformed timestamps or numeric fields fail explicitly. Request pagination, retries, feed defaults and notifications
remain with their acquisition adapters. `tests/trader/market_data/test_alpaca_normalization.py` checks parity across
all three paths; this does not change the ingestion commands or normal user journey.

## Follow data acquisition and readiness at runtime

Data adapters now use the common `trader_logging` envelope. `data.provider.*`, `data.backfill.*`,
`data.stream.*`, `data.replay.*`, `data.query.*` and `data.quality.*` explain requests, windows,
normalization, delivery and coverage. The provider request
summary includes source, asset class, symbol count, timeframe, bounded window and optional limit; the result
separates accepted rows, excluded malformed rows and missing symbols. Backfill publishes its transaction
summary only after the transaction exits successfully. Its accepted count can include existing natural keys;
it is **not** a count of newly inserted rows.

`data_logging(logger)` from `trader.market_data.diagnostics` lets application composition supply a
`RuntimeLogger`. Nested operations inherit the sink and operation ID; an unbound operation uses common stderr
settings. The data commands (`run_market_data_backfill.py`, `run_market_data_stream.py`,
`run_data_quality.py`, and `python -m trader.market_data.ingestion.replay`) accept `--log-level` and
`--log-format`. Resolution is CLI flags, explicit YAML `logging.level`/`logging.format`, then
`TRADER_LOG_LEVEL`/`TRADER_LOG_FORMAT`, then INFO/human. These commands no longer use legacy `LOG_LEVEL`
or install global handlers. JSON command results remain on stdout. Post-configuration command failures
emit a fixed safe cause and exit nonzero without printing provider exception prose.

INFO streaming summaries are cumulative and emitted at most once per five seconds plus shutdown; counts
separate writes, malformed exclusions and persistence failures. Per-bar symbol, historical timestamp, close,
volume and notification facts remain available at DEBUG. Replay distinguishes notification attempts from
successful delivery; it does not write bars. Unexpected failures remain visible immediately. Gap details keep
the configured sample cap and suppressed count; expected exchange closures move to DEBUG. Stored coverage
summaries preserve gap counts, report identity and completeness.

Logs contain explicitly selected facts, never raw provider bars, exception strings, credentials or connection
settings. A failed sink cannot invalidate an otherwise successful data operation. The adapters do not add
retries: a failed request has a terminal failure event, and any provider-SDK internal retries remain outside
these host observations. Retrying a research load is governed by its existing evidence journal.

Executable verification: `tests/trader/market_data/test_data_diagnostics.py` exercises real adapters with
representative provider/store fakes, partial stock results, failure redaction, a thousand-bar stream,
notification failures and the standalone JSON quality command. Existing normalization, query and quality suites
continue to own the underlying data contracts. The logs explain operational outcomes; retained snapshots and
quality reports remain the evidence for research acceptance.

An `EquitySnapshot` caches its content-derived `snapshot_id` after first access because its normalized source,
security tuple and bar records are immutable. Repeated validation of the same in-memory object reuses that digest;
a fresh PostgreSQL load or corrected snapshot constructs a new instance and recomputes the complete retained identity.
`tests/trader/market_data/test_snapshots.py` verifies per-instance caching and correction identity, while the
PostgreSQL snapshot tests continue to detect altered retained rows.
