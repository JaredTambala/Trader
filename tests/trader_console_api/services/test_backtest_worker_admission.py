"""Worker admission revalidation contracts.

Subject: Canonical Research admission before executable catalogue construction.
Level: Adapter unit tests.
Collaborators: Real worker executor and config; fake canonical resolver/store.
Guarantees: Both implementation pins are re-read through bounded read-only storage,
source drift stops before producer invocation, and connections close on rejection.
Non-goals: Research validation rules, SQL integration, replay or worker leases.
"""

import asyncio
import threading
from unittest.mock import Mock

from psycopg.conninfo import conninfo_to_dict
import pytest

from trader.config import build_config
from trader_console_api.backtest_executor import (
    BacktestDefinitionExecutor,
    _revalidate_implementation_admission,
)
from trader_standard.catalogue import maintained_catalogue
from tests.trader_console_api.services.test_backtest_executor import _definition


@pytest.mark.parametrize("reject", [False, True])
def test_canonical_admission_reads_both_pins_and_closes_read_only_store(monkeypatch, reject):
    """Both canonical pins govern execution and rejection still closes storage."""
    definition = _definition()
    store = Mock()
    factory = Mock(return_value=store)
    resolver = Mock()
    resolver.resolve.side_effect = lambda lineage, **kwargs: lineage
    if reject:
        resolver.resolve.side_effect = ValueError("source drift")
    monkeypatch.setattr("trader_research.infrastructure.postgres.PostgresResearchArtifactStore", factory)
    monkeypatch.setattr("trader_console_api.services.implementation_lineage.MaintainedResearchArtifactLineageResolver",
                        Mock(return_value=resolver))
    config = build_config({"database": {"pg": {"host": "localhost", "db": "test", "user": "test"}}})
    if reject:
        with pytest.raises(ValueError, match="source drift"):
            _revalidate_implementation_admission(config, definition)
    else:
        _revalidate_implementation_admission(config, definition)
        assert resolver.resolve.call_count == 2
        assert resolver.resolve.call_args_list[0].kwargs == {"profile_id": "noop", "expected_kind": "strategy"}
        assert resolver.resolve.call_args_list[1].kwargs == {"profile_id": "noop", "expected_kind": "risk_manager"}
    options = conninfo_to_dict(factory.call_args.kwargs["dsn"])
    assert options["dbname"] == "test"
    assert options["connect_timeout"] == "5"
    assert "default_transaction_read_only=on" in options["options"]
    assert "statement_timeout=10000" in options["options"]
    assert factory.call_args.kwargs["ensure_schema"] is False
    store.close.assert_called_once()


def test_source_drift_stops_before_catalogue_or_producer_off_event_loop(monkeypatch):
    """Rejected canonical evidence prevents executable construction off the event loop."""
    caller_thread = threading.get_ident()
    def reject(config, definition):
        assert threading.get_ident() != caller_thread
        raise ValueError("source drift")
    monkeypatch.setattr("trader_console_api.backtest_executor._revalidate_implementation_admission", reject)
    catalogue = Mock(wraps=maintained_catalogue())
    producer = Mock(side_effect=AssertionError("Producer started"))
    monkeypatch.setattr("trader_console_api.backtest_executor.execute_resolved_backtest", producer)
    executor = BacktestDefinitionExecutor(build_config({}), catalogue)
    async def progress(*args):
        pass
    with pytest.raises(ValueError, match="source drift"):
        asyncio.run(executor.execute(_definition(), run_id="blocked", progress=progress))
    catalogue.build_strategy.assert_not_called()
    producer.assert_not_called()


@pytest.mark.parametrize("kind", ["strategy", "risk_manager"])
def test_changed_canonical_report_blocks_profile_construction(monkeypatch, kind):
    """A still-passed report with changed warnings cannot replace frozen evidence."""
    store = Mock()
    resolver = Mock()
    def resolve(lineage, **kwargs):
        if kwargs["expected_kind"] != kind:
            return lineage
        report = lineage.validation_report.model_copy(update={"warnings": ("changed",)})
        return lineage.model_copy(update={"validation_report": report})
    resolver.resolve.side_effect = resolve
    monkeypatch.setattr("trader_research.infrastructure.postgres.PostgresResearchArtifactStore",
                        Mock(return_value=store))
    monkeypatch.setattr("trader_console_api.services.implementation_lineage.MaintainedResearchArtifactLineageResolver",
                        Mock(return_value=resolver))
    catalogue = Mock(wraps=maintained_catalogue())
    producer = Mock(side_effect=AssertionError("Producer started"))
    monkeypatch.setattr("trader_console_api.backtest_executor.execute_resolved_backtest", producer)
    executor = BacktestDefinitionExecutor(build_config({}), catalogue)
    async def progress(*args):
        pass
    with pytest.raises(ValueError, match="differs from current canonical admission"):
        asyncio.run(executor.execute(_definition(), run_id="blocked-report", progress=progress))
    catalogue.build_strategy.assert_not_called()
    producer.assert_not_called()
    store.close.assert_called_once()
