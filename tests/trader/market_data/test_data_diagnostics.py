"""Contracts for bounded, safe adapter diagnostics.

Subject: Provider, backfill, stream and replay runtime narratives.
Level: In-process adapter integration and subprocess CLI checks.
Collaborators: Real adapters/emitter, provider-shaped fakes and recording stores.
Guarantees: Counts reflect actual outcomes, secrets stay out, INFO volume is bounded.
Non-goals: Provider network entitlement, reconnect internals or PostgreSQL durability.
"""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import asyncio
from io import StringIO
import json
import subprocess
import sys
from types import SimpleNamespace

import pytest
from alpaca.data.timeframe import TimeFrame

from trader.config import build_config
from trader.event_store import NoOpEventStore
from trader.market_data.diagnostics import data_logging
from trader.market_data.ingestion.alpaca import AlpacaMarketDataSource
from trader.market_data.ingestion import backfill, replay, stream
from trader_logging import LogConfig, RuntimeLogger, bind_context

TS = datetime(2026, 1, 20, 12, tzinfo=timezone.utc)
SECRET = 'password=do-not-print-provider-exception'


def bar(symbol='DEMO'):
    return {'symbol': symbol, 't': TS, 'o': 1, 'h': 2, 'l': 0.5, 'c': 1.5, 'v': 10}


class Provider:
    def __init__(self, result=None, fail=False):
        self.result = result
        self.fail = fail

    def get_stock_bars(self, request):
        if self.fail:
            raise RuntimeError(SECRET)
        return self.result

    get_crypto_bars = get_stock_bars
    get_stock_latest_bar = get_stock_bars
    get_crypto_latest_bar = get_stock_bars


class Store(NoOpEventStore):
    def __init__(self, fail=False):
        self.rows = []
        self.fail = fail

    def record_event(self, table, payload):
        if self.fail:
            raise RuntimeError(SECRET)
        self.rows.append((table, payload))

    @contextmanager
    def transaction(self):
        yield


@pytest.fixture
def logs():
    output = StringIO()
    sink = RuntimeLogger('test.data', LogConfig(format='json'), stream=output)
    with bind_context(operation_id='data-test'), data_logging(sink):
        yield output
    assert sink.failure_count == 0


def events(output):
    assert SECRET not in output.getvalue()
    result = [json.loads(line) for line in output.getvalue().splitlines()]
    assert all(row['correlation']['operation_id'] == 'data-test' for row in result)
    return result


@pytest.mark.parametrize('asset,symbol', [('stocks', 'DEMO'), ('crypto', 'BTC/USD')])
def test_provider_partial_result_preserves_stock_and_crypto(logs, asset, symbol):
    """Accepted, malformed and missing symbol counts explain partial provider coverage."""
    source = AlpacaMarketDataSource('', '', '', [symbol, 'BAD', 'MISSING'], asset_class=asset,
        client=Provider({symbol: [bar(symbol)], 'BAD': [{'t': TS}]}))
    result = source.fetch()
    assert len(result) == 1 and result[0].symbol == symbol
    outcome = next(row for row in events(logs) if row['event'] == 'data.provider.result')
    assert outcome['level'] == 'WARNING'
    assert outcome['fields'] == {'rows_accepted': 1, 'rows_excluded': 1, 'missing_symbols': 1, 'source': 'alpaca'}


def test_provider_failure_propagates_without_exception_disclosure(logs):
    """A failed request stays failed while its credential-bearing prose never enters logs."""
    source = AlpacaMarketDataSource('', '', '', ['DEMO'], client=Provider(fail=True))
    with pytest.raises(RuntimeError):
        source.fetch()
    assert events(logs)[-1]['event'] == 'data.provider.fetch.failed'


@pytest.mark.parametrize('fail', [False, True])
def test_backfill_only_reports_transaction_result_after_success(logs, monkeypatch, fail):
    """A write failure cannot produce the successful backfill summary or hide row exclusions."""
    monkeypatch.setattr(backfill, '_build_client', lambda *args: Provider({'DEMO': [bar(), {'t': TS}]}))
    monkeypatch.setattr(backfill, 'notify_market_data', lambda *args, **kwargs: False)
    store = Store(fail)
    runner = backfill.MarketDataBackfillRunner(build_config({}),
        backfill.BackfillSpec(TS, TS+timedelta(minutes=1), TimeFrame.Minute, None),
        symbols=['DEMO'], event_store=store)
    if fail:
        with pytest.raises(RuntimeError):
            runner.run()
        assert not any(row['event'] == 'data.backfill.result' for row in events(logs))
    else:
        assert runner.run() == len(store.rows) == 1
        outcome = next(row for row in events(logs) if row['event'] == 'data.backfill.result')
        assert outcome['fields']['rows_accepted'] == outcome['fields']['rows_excluded'] == 1


@pytest.mark.parametrize('asset,symbol', [('stocks', 'DEMO'), ('crypto', 'BTC/USD')])
def test_stream_thousand_bars_has_bounded_info_and_final_counters(logs, monkeypatch, asset, symbol):
    """Streaming retains each write while INFO volume depends on time, not bar count."""
    monkeypatch.setattr(stream, '_build_stream', lambda *args: SimpleNamespace())
    monkeypatch.setattr(stream, 'notify_market_data', lambda *args, **kwargs: True)
    monkeypatch.setattr('trader.market_data.diagnostics.monotonic', lambda: 0.0)
    store = Store()
    runner = stream.MarketDataStreamRunner(build_config({}), store, symbols=[symbol], asset_class=asset)
    async def deliver():
        for _ in range(1000):
            await runner._handle_bar(bar(symbol))
        await runner._handle_bar({})
    asyncio.run(deliver())
    runner._progress.report(final=True)
    assert len(store.rows) == 1000
    rows = events(logs)
    assert len(rows) == 1
    assert rows[0]['fields'] == {'rows_persisted': 1000, 'rows_excluded': 1, 'error_count': 0}


def test_stream_failed_write_is_safe_and_not_counted_as_persisted(logs, monkeypatch):
    """A recoverable storage failure emits a safe cause and does not invent a persisted bar."""
    monkeypatch.setattr(stream, '_build_stream', lambda *args: SimpleNamespace())
    runner = stream.MarketDataStreamRunner(build_config({}), Store(True), symbols=['DEMO'])
    asyncio.run(runner._handle_bar(bar()))
    runner._progress.report(final=True)
    rows = events(logs)
    assert rows[0]['event'] == 'data.stream.persist_failed'
    assert rows[-1]['fields']['rows_persisted'] == 0
    assert rows[-1]['fields']['error_count'] == 1


def test_replay_distinguishes_attempts_from_delivered_notifications(logs, monkeypatch):
    """Disabled NOTIFY remains a recorded attempt, never a claimed delivered message."""
    monkeypatch.setattr(replay, '_fetch_bars', lambda *args: [('DEMO', TS)]*1000)
    monkeypatch.setattr(replay, 'notify_market_data', lambda *args, **kwargs: False)
    monkeypatch.setattr(replay.time, 'monotonic', lambda: 0.0)
    config = replay.ReplayConfig('stocks', ['DEMO'], '1Min', TS, TS, 0, None, None)
    assert replay.replay_market_data(Store(), config) == 1000
    rows = events(logs)
    assert len(rows) == 4
    outcome = next(row for row in rows if row['event'] == 'data.replay.result')
    assert outcome['fields'] == {'rows_attempted': 1000, 'notification_count': 0, 'notification_failures': 1000}


def test_quality_cli_separates_json_result_from_common_diagnostics(tmp_path):
    """The documented CLI leaves stdout parseable and renders diagnostics as JSON on stderr."""
    config = tmp_path/'quality.yaml'
    config.write_text('database:\n  event_store: noop\nmarket_data:\n  symbols: [DEMO]\ndata_quality:\n  symbols: [DEMO]\n')
    result = subprocess.run([sys.executable, 'run_data_quality.py', str(config), '--json', '--log-format', 'json'],
                            capture_output=True, text=True, check=True)
    assert json.loads(result.stdout)['command'] == 'data_quality'
    rows = [json.loads(line) for line in result.stderr.splitlines()]
    assert any(row['event'] == 'data.quality.unavailable' for row in rows)
    assert rows[-1]['event'] == 'data.quality.command.completed'


def test_debug_preserves_bar_facts_without_dumping_provider_payload(monkeypatch):
    """Opt-in detail retains useful bar values but excludes unrelated provider fields."""
    output = StringIO()
    logger = RuntimeLogger('test.data', LogConfig(level='DEBUG', format='json'), stream=output)
    monkeypatch.setattr(stream, '_build_stream', lambda *args: SimpleNamespace())
    monkeypatch.setattr(stream, 'notify_market_data', lambda *args, **kwargs: True)
    runner = stream.MarketDataStreamRunner(build_config({}), Store(), symbols=['DEMO'])
    with data_logging(logger):
        asyncio.run(runner._handle_bar({**bar(), 'provider_secret': SECRET}))
    row = json.loads(output.getvalue())
    assert row['fields']['close'] == 1.5 and row['fields']['symbol'] == 'DEMO'
    assert row['event'] == 'data.stream.bar'
    assert SECRET not in output.getvalue()


def test_broken_sink_cannot_change_successful_provider_result():
    """Diagnostic delivery failure leaves accepted bars intact and exposes loss through the emitter."""
    class BrokenOutput(StringIO):
        def write(self, text):
            raise OSError(SECRET)
    fallback = StringIO()
    logger = RuntimeLogger('test.data', stream=BrokenOutput(), fallback=fallback)
    source = AlpacaMarketDataSource('', '', '', ['DEMO'], client=Provider({'DEMO': [bar()]}))
    with data_logging(logger):
        assert len(source.fetch()) == 1
    assert logger.failure_count > 0
    assert fallback.getvalue().count('logging.delivery_failed') == 1
    assert SECRET not in fallback.getvalue()


def test_backfill_command_failure_omits_raw_provider_exception(tmp_path, monkeypatch, capsys):
    """The external command exits nonzero with safe JSON diagnostics, never a credential traceback."""
    import run_market_data_backfill as command
    config = tmp_path/'backfill.yaml'
    config.write_text('{}')
    monkeypatch.setattr(sys, 'argv', ['run_market_data_backfill.py', str(config), '--json', '--log-format', 'json'])
    def fail(*args):
        raise RuntimeError(SECRET)
    monkeypatch.setattr(command, 'run_backfill_command', fail)
    with pytest.raises(SystemExit) as error:
        command.main()
    assert error.value.code == 1
    captured = capsys.readouterr()
    assert captured.out == '' and SECRET not in captured.err
    assert json.loads(captured.err)['event'] == 'data.command.failed'


def test_async_ingestor_restores_consumer_context_on_yield_and_close(logs):
    """A partially consumed stream preserves writes and never leaks its context into the consumer."""
    from trader.market_data import MarketDataIngestor
    from trader.market_data.ingestion.stream import StreamContext, _build_bar_event
    from trader_logging import capture_context
    store = Store()
    event = _build_bar_event(StreamContext(store, 'stocks', 'alpaca', '1Min'), bar())
    async def source():
        yield event
        yield event
    ingestor = MarketDataIngestor(store, SimpleNamespace(stream=source))
    async def consume():
        before = capture_context()
        iterator = ingestor.ingest_stream()
        assert await anext(iterator) == event
        assert capture_context() == before
        await iterator.aclose()
        assert capture_context() == before
    asyncio.run(consume())
    assert len(store.rows) == 1
    assert events(logs)[-1]['fields']['rows_persisted'] == 1
