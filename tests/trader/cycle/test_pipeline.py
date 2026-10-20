"""Exercise the complete isolated trading-cycle pipeline.

Subject: Cycle success, identity, market-data fallback, risk rejection, global halt, and portfolio-source behavior.
Level: DuckDB-backed in-process integration contracts.
Collaborators: Real cycle code with temporary DuckDB, static market data, standard policies, and bounded fakes.
Guarantees: The pipeline respects deterministic identity and fail-closed control decisions while recording outcomes.
Non-goals: Postgres behavior, live provider calls, service-loop scheduling, reconciliation, or strategy quality.
"""

from datetime import datetime, timedelta, timezone

import pytest

from trader.cycle import run_cycle
from trader.cycle.admission import AccountAdmissionState
from trader.config import Config
from trader.event_store import NoOpEventStore
from trader.identifiers import deterministic_cycle_id
from trader.market_data import StaticMarketDataSource, StockBarEvent
from trader.portfolio import Portfolio
from trader.runtime.status import set_halt_state
from tests.support.duckdb_store import DuckDBEventStore
from trader.strategies.base import RuntimeStrategy
from trader_standard.risk import NoOpRiskManager, OpenBuyOrderLimitRiskManager
from trader_standard.strategies.noop import NoOpRuntimeStrategy


def test_run_cycle_returns_success(tmp_path, monkeypatch):
    """Complete an isolated no-op cycle with identified persisted execution state."""
    store = DuckDBEventStore(str(tmp_path / "events.duckdb"))
    strategy = NoOpRuntimeStrategy()
    result = run_cycle(
        event_store=store,
        strategy=strategy,
        risk_manager=NoOpRiskManager(),
        config=Config(
            mode="once",
            strategy_type="noop",
            strategy_id="noop",
            strategy_timeframe="1Min",
            sma_short_window=2,
            sma_long_window=3,
            db_path=str(tmp_path / "events.duckdb"),
            event_store="postgres",
            market_data_source="noop",
            market_data_asset_class="stocks",
            market_data_stock_feed="iex",
            market_data_symbols=(),
            market_data_max_age_seconds=60,
            alpaca_api_key="",
            alpaca_secret_key="",
            alpaca_data_base_url="https://data.alpaca.markets",
            alpaca_base_url="https://paper-api.alpaca.markets",
            pg_dsn="",
            pg_host="",
            pg_port=5432,
            pg_db="",
            pg_user="",
            pg_password="",
            buffered_event_store=False,
            buffer_flush_interval_ms=250,
            buffer_max_batch_size=500,
            buffer_max_queue_size=10000,
            buffer_block_on_full=True,
            log_signal_events=True,
            log_indicator_events=True,
            log_order_events=True,
            log_fill_events=True,
            log_position_snapshots=True,
            broker_type="noop",
        ),
    )
    assert result.status == "success"
    assert result.run_id
    assert result.cycle_id
    assert (tmp_path / "events.duckdb").exists()


def test_run_cycle_uses_deterministic_cycle_id(tmp_path, monkeypatch):
    """Derive the cycle identifier from strategy identity and fixed decision time."""
    decision_ts = datetime(2024, 1, 1, tzinfo=timezone.utc)
    strategy = NoOpRuntimeStrategy()
    result = run_cycle(
        event_store=NoOpEventStore(),
        strategy=strategy,
        risk_manager=NoOpRiskManager(),
        config=Config(
            mode="once",
            strategy_type="noop",
            strategy_id="demo",
            strategy_timeframe="1Min",
            sma_short_window=2,
            sma_long_window=3,
            db_path=str(tmp_path / "events.duckdb"),
            event_store="postgres",
            market_data_source="noop",
            market_data_asset_class="stocks",
            market_data_stock_feed="iex",
            market_data_symbols=(),
            market_data_max_age_seconds=60,
            alpaca_api_key="",
            alpaca_secret_key="",
            alpaca_data_base_url="https://data.alpaca.markets",
            alpaca_base_url="https://paper-api.alpaca.markets",
            pg_dsn="",
            pg_host="",
            pg_port=5432,
            pg_db="",
            pg_user="",
            pg_password="",
            buffered_event_store=False,
            buffer_flush_interval_ms=250,
            buffer_max_batch_size=500,
            buffer_max_queue_size=10000,
            buffer_block_on_full=True,
            log_signal_events=True,
            log_indicator_events=True,
            log_order_events=True,
            log_fill_events=True,
            log_position_snapshots=True,
            broker_type="noop",
        ),
        decision_ts=decision_ts,
    )
    assert result.cycle_id == deterministic_cycle_id(strategy.strategy_id, decision_ts)


class ProbeRuntimeStrategy(RuntimeStrategy):
    def __init__(self) -> None:
        self.calls = 0

    @property
    def strategy_id(self) -> str:
        return "probe"

    def generate_orders(self, *, run_id, cycle_id, decision_ts, event_store, portfolio):
        self.calls += 1
        return []


def test_run_cycle_uses_event_store_market_data(tmp_path) -> None:
    """Invoke strategy from stored bars when ingestion yields no new market data."""
    store = DuckDBEventStore(str(tmp_path / "events.duckdb"))
    now = datetime.now(timezone.utc)
    store.record_event(
        "stock_bar_events",
        {
            "symbol": "AAPL",
            "timeframe": "1Min",
            "ts": now - timedelta(minutes=1),
            "ingested_at": now,
            "open": 100.0,
            "high": 101.0,
            "low": 99.0,
            "close": 100.5,
            "volume": 10.0,
            "trade_count": None,
            "vwap": None,
            "source": "test",
        },
    )

    strategy = ProbeRuntimeStrategy()
    run_cycle(
        event_store=store,
        strategy=strategy,
        risk_manager=NoOpRiskManager(),
        market_data_source=StaticMarketDataSource([]),
        config=Config(
            mode="once",
            strategy_type="noop",
            strategy_id="probe",
            strategy_timeframe="1Min",
            sma_short_window=2,
            sma_long_window=3,
            db_path=str(tmp_path / "events.duckdb"),
            event_store="postgres",
            market_data_source="noop",
            market_data_asset_class="stocks",
            market_data_stock_feed="iex",
            market_data_symbols=("AAPL",),
            market_data_max_age_seconds=60,
            alpaca_api_key="",
            alpaca_secret_key="",
            alpaca_data_base_url="https://data.alpaca.markets",
            alpaca_base_url="https://paper-api.alpaca.markets",
            pg_dsn="",
            pg_host="",
            pg_port=5432,
            pg_db="",
            pg_user="",
            pg_password="",
            buffered_event_store=False,
            buffer_flush_interval_ms=250,
            buffer_max_batch_size=500,
            buffer_max_queue_size=10000,
            buffer_block_on_full=True,
            log_signal_events=True,
            log_indicator_events=True,
            log_order_events=True,
            log_fill_events=True,
            log_position_snapshots=True,
            broker_type="noop",
        ),
        decision_ts=now,
        portfolio=Portfolio.from_event_store(store, asof_ts=now),
    )
    assert strategy.calls == 1


class BuyRuntimeStrategy(RuntimeStrategy):
    @property
    def strategy_id(self) -> str:
        return "buy-probe"

    def generate_orders(self, *, run_id, cycle_id, decision_ts, event_store, portfolio):
        return [{"symbol": "AAPL", "side": "buy", "qty": 1.0, "order_type": "market"}]


class CountingBroker:
    def __init__(self) -> None:
        self.submit_calls = 0
        self.account_calls = 0
        self.position_calls = 0

    def submit_orders(self, orders):
        self.submit_calls += 1
        return []

    def get_account(self):
        self.account_calls += 1
        return {"cash": 1000.0}

    def get_positions(self):
        self.position_calls += 1
        return []


def test_run_cycle_logs_risk_rejections(tmp_path, capsys, monkeypatch) -> None:
    """Attribute a rejected order to its risk manager and explicit reason."""
    store = DuckDBEventStore(str(tmp_path / "events.duckdb"))
    now = datetime.now(timezone.utc)
    store.record_event(
        "order_events",
        {
            "order_event_id": "order_evt_existing",
            "client_order_id": "cid_existing",
            "run_id": "run_existing",
            "cycle_id": "cycle_existing",
            "symbol": "AAPL",
            "side": "buy",
            "qty": 1.0,
            "order_type": "market",
            "status": "submitted",
            "broker_order_id": None,
            "rejection_reason": None,
            "created_at": now,
        },
    )
    monkeypatch.setenv("TRADER_LOG_FORMAT", "json")

    from trader.risk.history import RiskHistory, OrderHistoryUpdate
    history = RiskHistory(account_id="paper", run_id="run-current", inception=now)
    history.apply(OrderHistoryUpdate("paper", "run-current", 1, "existing", now,
        "cid_existing", "buy-probe", "AAPL", "buy", 1, 0, "submitted"))
    run_cycle(
        risk_history=history, run_id="run-current",
        event_store=store,
        strategy=BuyRuntimeStrategy(),
        risk_manager=OpenBuyOrderLimitRiskManager(max_open_buy_orders_per_symbol=1),
        market_data_source=StaticMarketDataSource(
            [
                StockBarEvent(
                    symbol="AAPL",
                    timeframe="1Min",
                    ts=now - timedelta(minutes=1),
                    ingested_at=now,
                    open=100.0,
                    high=101.0,
                    low=99.0,
                    close=100.5,
                    volume=10.0,
                    trade_count=None,
                    vwap=None,
                    source="test",
                )
            ]
        ),
        config=Config(
            mode="once",
            strategy_type="buy-probe",
            strategy_id="buy-probe",
            strategy_timeframe="1Min",
            sma_short_window=2,
            sma_long_window=3,
            db_path=str(tmp_path / "events.duckdb"),
            event_store="postgres",
            market_data_source="noop",
            market_data_asset_class="stocks",
            market_data_stock_feed="iex",
            market_data_symbols=("AAPL",),
            market_data_max_age_seconds=60,
            alpaca_api_key="",
            alpaca_secret_key="",
            alpaca_data_base_url="https://data.alpaca.markets",
            alpaca_base_url="https://paper-api.alpaca.markets",
            pg_dsn="",
            pg_host="",
            pg_port=5432,
            pg_db="",
            pg_user="",
            pg_password="",
            buffered_event_store=False,
            buffer_flush_interval_ms=250,
            buffer_max_batch_size=500,
            buffer_max_queue_size=10000,
            buffer_block_on_full=True,
            log_signal_events=True,
            log_indicator_events=True,
            log_order_events=True,
            log_fill_events=True,
            log_position_snapshots=True,
            broker_type="noop",
        ),
        decision_ts=now,
        portfolio=Portfolio.from_event_store(store, asof_ts=now),
    )

    import json
    events = [json.loads(line) for line in capsys.readouterr().err.splitlines()]
    rejected = [event for event in events if event['fields'].get('status') == 'rejected']
    assert any(event['fields'].get('reason') == 'open_buy_order_exists'
               and event['fields'].get('manager') == 'OpenBuyOrderLimitRiskManager'
               for event in rejected)


def test_run_cycle_global_halt_skips_strategy_and_broker(tmp_path) -> None:
    """Record a halted cycle without calling strategy generation or broker submission."""
    store = DuckDBEventStore(str(tmp_path / "events.duckdb"))
    now = datetime.now(timezone.utc)
    set_halt_state(store, halted=True, reason="test", now=now)
    strategy = ProbeRuntimeStrategy()
    broker = CountingBroker()

    result = run_cycle(
        event_store=store,
        strategy=strategy,
        risk_manager=NoOpRiskManager(),
        broker=broker,
        market_data_source=StaticMarketDataSource(
            [
                StockBarEvent(
                    symbol="AAPL",
                    timeframe="1Min",
                    ts=now - timedelta(minutes=1),
                    ingested_at=now,
                    open=100.0,
                    high=101.0,
                    low=99.0,
                    close=100.5,
                    volume=10.0,
                    trade_count=None,
                    vwap=None,
                    source="test",
                )
            ]
        ),
        config=Config(
            mode="once",
            strategy_type="probe",
            strategy_id="probe",
            strategy_timeframe="1Min",
            sma_short_window=2,
            sma_long_window=3,
            db_path=str(tmp_path / "events.duckdb"),
            event_store="postgres",
            market_data_source="noop",
            market_data_asset_class="stocks",
            market_data_stock_feed="iex",
            market_data_symbols=("AAPL",),
            market_data_max_age_seconds=60,
            alpaca_api_key="",
            alpaca_secret_key="",
            alpaca_data_base_url="https://data.alpaca.markets",
            alpaca_base_url="https://paper-api.alpaca.markets",
            pg_dsn="",
            pg_host="",
            pg_port=5432,
            pg_db="",
            pg_user="",
            pg_password="",
            buffered_event_store=False,
            buffer_flush_interval_ms=250,
            buffer_max_batch_size=500,
            buffer_max_queue_size=10000,
            buffer_block_on_full=True,
            log_signal_events=True,
            log_indicator_events=True,
            log_order_events=True,
            log_fill_events=True,
            log_position_snapshots=True,
            broker_type="noop",
        ),
        decision_ts=now,
        portfolio=Portfolio.from_event_store(store, asof_ts=now),
    )

    assert result.status == "halted"
    assert strategy.calls == 0
    assert broker.submit_calls == 0
    row = (
        store.connection()
        .execute(
            "SELECT status, error_message FROM run_events WHERE cycle_id = ?",
            [result.cycle_id],
        )
        .fetchone()
    )
    assert row == ("halted", "global_halt")


@pytest.mark.parametrize("portfolio_source", ["db", "alpaca"])
def test_recovered_cycle_uses_account_owner_without_balance_refresh(
    tmp_path, portfolio_source,
) -> None:
    """Both source settings consume the supplied recovered account without broad broker reads."""
    store = DuckDBEventStore(str(tmp_path / "events.duckdb"))
    now = datetime.now(timezone.utc)
    broker = CountingBroker()

    from trader.risk.history import RiskHistory
    history = RiskHistory(account_id="paper-account", run_id="paper-session", inception=now)
    portfolio = Portfolio.empty(cash_balance=1000)
    owner = AccountAdmissionState.start(portfolio=portfolio, run_id="paper-session",
                                        account_id="paper-account", timestamp=now)
    owner.paper_execution = True
    run_cycle(
        run_id="paper-session", risk_history=history,
        admission_state=owner, portfolio=portfolio,
        event_store=store,
        strategy=NoOpRuntimeStrategy(),
        risk_manager=NoOpRiskManager(),
        broker=broker,
        market_data_source=StaticMarketDataSource([]),
        config=Config(
            mode="once",
            strategy_type="noop",
            strategy_id="noop",
            strategy_timeframe="1Min",
            sma_short_window=2,
            sma_long_window=3,
            db_path=str(tmp_path / "events.duckdb"),
            event_store="postgres",
            market_data_source="noop",
            market_data_asset_class="stocks",
            market_data_stock_feed="iex",
            market_data_symbols=("AAPL",),
            market_data_max_age_seconds=60,
            alpaca_api_key="",
            alpaca_secret_key="",
            alpaca_data_base_url="https://data.alpaca.markets",
            alpaca_base_url="https://paper-api.alpaca.markets",
            pg_dsn="",
            pg_host="",
            pg_port=5432,
            pg_db="",
            pg_user="",
            pg_password="",
            buffered_event_store=False,
            buffer_flush_interval_ms=250,
            buffer_max_batch_size=500,
            buffer_max_queue_size=10000,
            buffer_block_on_full=True,
            log_signal_events=True,
            log_indicator_events=True,
            log_order_events=True,
            log_fill_events=True,
            log_position_snapshots=True,
            broker_type="alpaca",
            trader_service_portfolio_source=portfolio_source,
        ),
        decision_ts=now,
    )

    assert broker.account_calls == 0
    assert broker.position_calls == 0
