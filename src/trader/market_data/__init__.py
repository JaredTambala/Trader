"""Shared market-input contracts; implementations live in ingestion, queries, quality and equity."""

from .domain import (
    CryptoBarEvent,
    MarketDataEvent,
    MarketDataIngestor,
    MarketDataSource,
    NoOpMarketDataSource,
    StaticMarketDataSource,
    StockBarEvent,
)
from .recent_bars import RecentBarReader, RecentBarRequest, StoredRecentBarReader, normalize_asset_class

__all__ = [
    "CryptoBarEvent",
    "MarketDataEvent",
    "MarketDataIngestor",
    "MarketDataSource",
    "NoOpMarketDataSource",
    "StaticMarketDataSource",
    "StockBarEvent",
    "RecentBarReader",
    "RecentBarRequest",
    "StoredRecentBarReader",
    "normalize_asset_class",
]
