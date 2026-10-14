"""Real maintained implementations and producer Data for the manual journey.

Only pre-existing ingredients are prepared here. Human intent, candidate,
proposal, approval, execution and decision must be created through the browser.
"""

from datetime import UTC, datetime, timedelta

import psycopg

from trader.event_store.postgres import PostgresEventStore
from trader_research.data import DataInventoryRequest, DataQualityRequest, create_data_research_snapshot
from trader_research.experiments import (
    register_risk_manager_implementation, register_strategy_implementation,
    validate_risk_manager_implementation, validate_strategy_implementation,
)
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore

START = datetime(2026, 6, 21, tzinfo=UTC)
END = START + timedelta(minutes=7)
SYMBOL = "MANUAL/USD"
SOURCE = "manual_journey_fixture"
HUMAN = "human:manual-research"
STRATEGY_SOURCE = '''from trader_standard.strategies import build_bollinger_band_strategy
def build_strategy(symbols, asset_class, timeframe, period=3, stddev_multiplier=1.0, target_qty_when_long=1.0):
    return build_bollinger_band_strategy(symbols=symbols, asset_class=asset_class, timeframe=timeframe,
        period=period, stddev_multiplier=stddev_multiplier, target_qty_when_long=target_qty_when_long)
'''
RISK_SOURCE = '''from trader_standard.risk import MaxOrdersPerRunRiskManager
def build_risk_manager(limit=2):
    return MaxOrdersPerRunRiskManager(limit=limit)
'''


def seed_ingredients(dsn: str) -> dict:
    """Admit maintained factories and snapshot actual ordered PostgreSQL bars."""
    events = PostgresEventStore(dsn=dsn)
    artifacts = PostgresResearchArtifactStore(dsn=dsn)
    try:
        with psycopg.connect(dsn) as connection:
            connection.execute("DELETE FROM crypto_bar_events WHERE symbol=%s AND source=%s", [SYMBOL, SOURCE])
            prices = [100.0] * 10 + [80.0, 90.0, 100.0, 102.0, 101.0, 99.0, 104.0, 103.0]
            for index, price in enumerate(prices):
                timestamp = START + timedelta(minutes=index - 10)
                connection.execute(
                    "INSERT INTO crypto_bar_events (symbol,timeframe,ts,ingested_at,open,high,low,close,volume,source) "
                    "VALUES (%s,'1Min',%s,%s,%s,%s,%s,%s,%s,%s)",
                    [SYMBOL, timestamp, timestamp, price, price + 1, price - 1, price, 1000 + index, SOURCE],
                )
        definitions = (
            ("Maintained Bollinger Band", register_strategy_implementation, validate_strategy_implementation,
             STRATEGY_SOURCE, "build_strategy", ["bollinger_band"],
             {"period": {"type": "integer", "minimum": 1, "default": 3},
              "stddev_multiplier": {"type": "number", "minimum": 0, "default": 1.0},
              "target_qty_when_long": {"type": "number", "minimum": 0, "default": 1.0}}),
            ("Maintained maximum orders", register_risk_manager_implementation, validate_risk_manager_implementation,
             RISK_SOURCE, "build_risk_manager", ["order_count_limit"],
             {"limit": {"type": "integer", "minimum": 0, "default": 2}}),
        )
        versions = []
        for name, register, validate, source, factory, capabilities, properties in definitions:
            result = register(name=name, version="manual-1", source_code=source, factory_name=factory,
                              parameter_schema={"type": "object", "properties": properties, "required": list(properties)},
                              capabilities=capabilities, metadata={"portfolio_mode": "per_symbol_independent"},
                              authoring_origin="maintained_factory_qualification", artifact_store=artifacts)
            assert result.ok, result.errors
            identity = result.data["implementation_version"]["implementation_version_id"]
            admitted = validate(implementation_version_id=identity,
                                fixture_parameters={key: value["default"] for key, value in properties.items()},
                                artifact_store=artifacts)
            assert admitted.ok, admitted.errors
            assert admitted.data["implementation_validation_report"]["status"] == "passed"
            versions.append(identity)
        scope = dict(symbols=(SYMBOL,), asset_class="crypto", timeframe="1Min", start=START, end=END, source=None)
        snapshot = create_data_research_snapshot(event_store=events, inventory_request=DataInventoryRequest(**scope),
                                                quality_request=DataQualityRequest(**scope), requested_by="manual-browser-ingredients",
                                                actor="Data Agent", artifact_store=artifacts)
        assert snapshot.ok, snapshot.errors
        manifest = snapshot.artifacts["dataset_manifest"]["metadata"]["id"]
        quality = snapshot.artifacts["data_quality_report"]["metadata"]["id"]
        provider = artifacts.load_artifact_record("dataset_manifest", manifest).payload["resolved_provider"]
        return {"strategy_id": versions[0], "risk_id": versions[1], "start": START.isoformat(), "end": END.isoformat(),
                "symbol": SYMBOL, "source": "", "scope_request": {
                    "name": "Maintained Bollinger exploratory replay", "asset_class": "crypto", "symbols": [SYMBOL],
                    "timeframe": "1Min", "interval": "1Min", "start": START.isoformat(), "end": END.isoformat(),
                    "source_policy": {"provider": provider, "source": None, "allow_fallback": False},
                    "research_role": "exploratory_baseline", "manifest_artifact_id": manifest, "quality_artifact_id": quality,
                    "evidence_status": "active", "created_by": HUMAN, "idempotency_key": "manual-browser-ingredients",
                }}
    finally:
        events.close()
        artifacts.close()
