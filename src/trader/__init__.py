"""Stable public surface for the core trading engine.

The package root re-exports the contracts most external strategies, examples,
and operator scripts use directly. Implementation modules are grouped by
responsibility under subpackages such as ``broker``, ``event_store``,
``market_data``, ``runtime``, and ``tools``.
"""

from .broker import AlpacaPaperBroker, Broker, InternalPaperBroker, NoOpBroker
from .config import Config, build_config, load_yaml_config, resolve_log_level
from trader.market_data.ingestion.alpaca import AlpacaMarketDataSource
from .event_store import EventStore, NoOpEventStore, PostgresEventStore
from .identifiers import (
    deterministic_client_order_id,
    deterministic_cycle_id,
    deterministic_run_id,
    deterministic_run_session_id,
)
from .market_data import (
    CryptoBarEvent,
    MarketDataEvent,
    MarketDataIngestor,
    MarketDataSource,
    NoOpMarketDataSource,
    StockBarEvent,
    StaticMarketDataSource,
)
from trader.market_data.ingestion.backfill import MarketDataBackfillRunner
from .backtest import (
    BacktestAssumptions,
    BacktestResult,
    BacktestRunner,
    DataAssumptions,
    FeeAssumptions,
    PositionSummary,
    SlippageAssumptions,
    TradeRecord,
    build_backtest_assumptions,
    export_backtest_equity_curve_csv,
    export_backtest_result_json,
    export_backtest_trades_csv,
    serialize_backtest_result,
)
from .indicators import Indicator, IndicatorObservation
from .portfolio import Portfolio, PortfolioSnapshot, Position
from .risk import RiskContext, RiskManager, RiskPipeline
from trader.market_data.ingestion.sample import load_sample_market_data_csv
from .signal_generators import SignalGenerator
from .signals import Bar, Signal
from .strategies import Strategy
from .strategy_metadata import StrategyInfo, resolve_strategy_info
from .runtime.service import TraderService

__all__ = [
    "Broker",
    "AlpacaPaperBroker",
    "InternalPaperBroker",
    "NoOpBroker",
    "Config",
    "build_config",
    "load_yaml_config",
    "resolve_log_level",
    "EventStore",
    "NoOpEventStore",
    "PostgresEventStore",
    "deterministic_client_order_id",
    "deterministic_cycle_id",
    "deterministic_run_id",
    "deterministic_run_session_id",
    "CryptoBarEvent",
    "MarketDataEvent",
    "MarketDataSource",
    "NoOpMarketDataSource",
    "StaticMarketDataSource",
    "MarketDataStreamRunner",
    "MarketDataBackfillRunner",
    "BacktestResult",
    "BacktestAssumptions",
    "PositionSummary",
    "BacktestRunner",
    "FeeAssumptions",
    "SlippageAssumptions",
    "DataAssumptions",
    "TradeRecord",
    "build_backtest_assumptions",
    "serialize_backtest_result",
    "export_backtest_result_json",
    "export_backtest_equity_curve_csv",
    "export_backtest_trades_csv",
    "Indicator",
    "IndicatorObservation",
    "Portfolio",
    "PortfolioSnapshot",
    "Position",
    "StockBarEvent",
    "AlpacaMarketDataSource",
    "MarketDataIngestor",
    "Bar",
    "Signal",
    "SignalGenerator",
    "RiskContext",
    "RiskManager",
    "RiskPipeline",
    "Strategy",
    "StrategyInfo",
    "resolve_strategy_info",
    "TraderService",
    "load_sample_market_data_csv",
]


def __getattr__(name: str) -> object:
    """Load the optional live-stream adapter only when explicitly requested."""
    if name == "MarketDataStreamRunner":
        from trader.market_data.ingestion.stream import MarketDataStreamRunner

        return MarketDataStreamRunner
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
