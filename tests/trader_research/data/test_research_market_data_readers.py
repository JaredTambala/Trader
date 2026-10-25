"""Reusable Python research data readers.

Subject: Read-only connection policy, adapter lifetime and calendar rehydration.
Level: Unit contracts over real value types and stubbed database boundaries.
Collaborators: Real core calendars/query types, temporary JSON, mocked connections.
Guarantees: Caller scope is preserved, connection contexts close on failures, no
    schema installation or hidden dataset selection is introduced.
Non-goals: PostgreSQL driver behavior, covered by the notebook's guarded DB test.
"""

from datetime import date, datetime, timezone
import json
from unittest.mock import MagicMock

from psycopg.conninfo import conninfo_to_dict
import pytest

from trader.market_data.equity.sessions import ExchangeCalendar
from trader.market_data.queries.stored import BarSymbolDiscoveryQuery
from trader_research.infrastructure.market_data import load_exchange_calendar
from trader_research.infrastructure.postgres import inspect_stored_bars, load_equity_snapshot, read_only_research_dsn
from trader_research.infrastructure.postgres import market_data_reader as readers


def test_read_only_options_preserve_schema_and_override_write_setting():
    """Explicit schema survives while read-only and timeouts override caller settings."""
    dsn = read_only_research_dsn("dbname=research options='-c search_path=chosen -c default_transaction_read_only=off'")
    config = conninfo_to_dict(dsn)
    assert config['connect_timeout'] == '5'
    assert config['options'].endswith('-c default_transaction_read_only=on -c statement_timeout=30000')
    assert '-c search_path=chosen' in config['options']
    with pytest.raises(ValueError, match='DSN'):
        read_only_research_dsn(' ')


@pytest.mark.parametrize('operation', ['inventory', 'snapshot'])
@pytest.mark.parametrize('fails', [False, True])
def test_readers_close_connections_and_preserve_explicit_scope(monkeypatch, operation, fails):
    """Readers pass exact scopes to core and exit connection contexts even on failure."""
    connect = MagicMock()
    connection = connect.return_value.__enter__.return_value
    monkeypatch.setattr(readers.psycopg, 'connect', connect)
    expected = object()
    if operation == 'inventory':
        query = BarSymbolDiscoveryQuery(asset_class='crypto', symbols=('BTC/USD',), timeframe='1Hour')
        delegate = MagicMock(return_value=expected)
        monkeypatch.setattr(readers, 'discover_bar_symbols', delegate)
        def invoke():
            return inspect_stored_bars('dbname=research', query)
    else:
        store = MagicMock()
        monkeypatch.setattr(readers, 'PostgresEquitySnapshotStore', store)
        delegate = store.return_value.load
        delegate.return_value = expected
        def invoke():
            return load_equity_snapshot('dbname=research', 'explicit-snapshot')
    if fails:
        delegate.side_effect = ValueError('invalid retained evidence')
        with pytest.raises(ValueError, match='invalid retained evidence'):
            invoke()
    else:
        assert invoke() is expected
    connect.return_value.__exit__.assert_called_once()
    assert 'default_transaction_read_only=on' in connect.call_args.args[0]
    if operation == 'inventory':
        reader, passed_query = delegate.call_args.args
        assert reader.connection() is connection
        assert passed_query is query
        with pytest.raises(RuntimeError, match='cannot write'):
            reader.record_event('test', {})
    else:
        delegate.assert_called_once_with('explicit-snapshot')
        store.return_value.install_schema.assert_not_called()


def test_missing_snapshot_fails_before_connecting(monkeypatch):
    """An empty ID never selects a dataset or opens a database connection."""
    connect = MagicMock()
    monkeypatch.setattr(readers.psycopg, 'connect', connect)
    with pytest.raises(ValueError, match='snapshot_id'):
        load_equity_snapshot('dbname=research', ' ')
    connect.assert_not_called()


def test_calendar_roundtrip_and_missing_file_are_explicit(tmp_path):
    """Local calendar evidence retains early-close clocks and fails for missing input."""
    calendar = ExchangeCalendar.from_local_records(
        [{'date': '2024-11-29', 'open': '09:30', 'close': '13:00'}],
        source='controlled calendar', extracted_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
        start_date=date(2024, 11, 29), end_date=date(2024, 11, 29),
    )
    path = tmp_path / 'calendar.json'
    path.write_text(json.dumps(calendar.to_dict()))
    assert load_exchange_calendar(path) == calendar
    path.unlink()
    with pytest.raises(FileNotFoundError):
        load_exchange_calendar(path)
