"""Shared backend logging boundary contracts.

Subject: Distribution-level diagnostics consumed across backend package boundaries.
Level: Unit and subprocess integration contracts.
Collaborators: Real streams, ContextVars, asyncio, threads and Python subprocesses.
Guarantees: Safe bounded envelopes, isolated correlation, clean imports/stdout and failure isolation.
Non-goals: Producer migration, broker accounting, Postgres evidence or log-volume qualification.
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import io
import json
import logging
from pathlib import Path
import subprocess
import sys

import pytest

from trader_logging import LogConfig, RuntimeLogger, bind_context, capture_context, resolve_config


NOW = datetime(2026, 10, 17, tzinfo=timezone.utc)


def test_renderings_preserve_the_same_event_and_escape_lines():
    """Human and JSON output retain identical fields and prevent forged log lines."""
    streams = [io.StringIO(), io.StringIO()]
    with bind_context(run_id="r1", operation_id="op1"):
        for stream, format in zip(streams, ("human", "json")):
            assert RuntimeLogger("trader.backtest", LogConfig(format=format), stream).emit(
                "backtest.started", "Backtest started", timestamp=NOW,
                fields={"symbol": "DEMO\nFORGED", "count": 3},
                allowed_fields=frozenset({"symbol", "count"}))
    human, structured = (stream.getvalue() for stream in streams)
    payload = json.loads(structured)
    assert payload == {"schema_version": 1, "timestamp": NOW.isoformat(), "level": "INFO",
                       "event": "backtest.started", "message": "Backtest started",
                       "component": "trader.backtest", "correlation": {"run_id": "r1", "operation_id": "op1"},
                       "fields": {"symbol": "DEMO\nFORGED", "count": 3}}
    assert len(human.splitlines()) == len(structured.splitlines()) == 1
    assert json.loads(human.split(" fields=", 1)[1]) == payload["fields"]
    assert 'correlation={"operation_id":"op1","run_id":"r1"}' in human
    assert 'message="Backtest started" schema_version=1' in human


def test_settings_have_one_explicit_precedence():
    """Explicit values override common environment settings; old names are not aliases."""
    env = {"TRADER_LOG_LEVEL": "debug", "TRADER_LOG_FORMAT": "JSON", "LOG_LEVEL": "ERROR"}
    assert resolve_config(environ=env) == LogConfig("DEBUG", "json")
    assert resolve_config(level=" warning ", format="human", environ=env) == LogConfig("WARNING", "human")
    assert resolve_config(environ={"TRADER_AGENTS_LOG_LEVEL": "DEBUG", "LOG_LEVEL": "ERROR"}) == LogConfig()
    with pytest.raises(ValueError):
        resolve_config(environ={"TRADER_LOG_LEVEL": "invalid"})
    with pytest.raises(ValueError):
        LogConfig(format="xml")


@pytest.mark.parametrize("fields", [
    {"password": "PRIVATE"}, {"dsn": "PRIVATE"}, {"prompt": "PRIVATE"},
    {"raw_payload": "PRIVATE"}, {"value": {"nested": "PRIVATE"}},
    {"value": float("nan")}, {"value": float("inf")}, {"value": 2**70},
    {"value": "x" * 513}, {"value": "\ud800"}, {"x\nforged": "PRIVATE"},
])
def test_invalid_or_sensitive_fields_never_reach_either_sink(fields):
    """Even explicitly allowlisted sensitive or malformed values cannot be emitted."""
    output, fallback = io.StringIO(), io.StringIO()
    logger = RuntimeLogger("test", stream=output, fallback=fallback)
    for _ in range(2):
        assert not logger.emit("test.failed", "Test outcome", fields=fields, allowed_fields=frozenset(fields))
    assert output.getvalue() == ""
    assert fallback.getvalue() == "WARNING logging.delivery_failed diagnostic output unavailable\n"
    assert logger.failure_count == 2


def test_unknown_fields_and_event_budgets_are_rejected():
    """Unknown fields, too many fields and oversized encoded envelopes fail safely."""
    output = io.StringIO()
    logger = RuntimeLogger("test", stream=output, fallback=io.StringIO())
    assert not logger.emit("test.event", "Event", fields={"unapproved": "value"})
    fields = {f"field_{i}": "x" for i in range(33)}
    assert not logger.emit("test.event", "Event", fields=fields, allowed_fields=frozenset(fields))
    fields = {f"field_{i}": "\u0001" * 512 for i in range(10)}
    assert not logger.emit("test.event", "Event", fields=fields, allowed_fields=frozenset(fields))
    assert not logger.emit("test.event", "Event", timestamp=datetime(2026, 1, 1))
    assert not logger.emit("bad\nevent", "Event")
    assert output.getvalue() == ""


def test_nested_context_restores_after_failure_and_snapshots_are_detached():
    """Nested scopes restore parent identities; caller mutation cannot alter a bound scope."""
    assert capture_context() == {}
    with bind_context(operation_id="parent", run_id="r1"):
        snapshot = capture_context()
        snapshot["run_id"] = "mutated"
        assert capture_context()["run_id"] == "r1"
        with pytest.raises(RuntimeError):
            with bind_context(replace=True, operation_id="child"):
                assert capture_context() == {"operation_id": "child"}
                raise RuntimeError("test")
        assert capture_context()["operation_id"] == "parent"
        with pytest.raises(ValueError):
            with bind_context(password="private"):
                pass
    assert capture_context() == {}


def test_async_tasks_do_not_mix_run_identities():
    """Interleaved async tasks retain their own run identity and inherit parent operation."""
    stream = io.StringIO()
    logger = RuntimeLogger("test", LogConfig(format="json"), stream)

    async def child(run_id):
        with bind_context(run_id=run_id):
            await asyncio.sleep(0)
            logger.emit("test.completed", "Completed")

    async def run():
        with bind_context(operation_id="parent"):
            await asyncio.gather(child("a"), child("b"))

    asyncio.run(run())
    assert [json.loads(line)["correlation"] for line in stream.getvalue().splitlines()] == [
        {"operation_id": "parent", "run_id": "a"}, {"operation_id": "parent", "run_id": "b"}]
    assert capture_context() == {}


def test_thread_context_is_explicit_and_writes_remain_complete():
    """Explicit snapshots propagate to reusable threads without leaking between jobs."""
    stream = io.StringIO()
    logger = RuntimeLogger("test", LogConfig(format="json"), stream)

    def work(snapshot, run):
        assert capture_context() == {}
        with bind_context(snapshot, replace=True, run_id=run):
            for _ in range(10):
                assert logger.emit("test.progress", "Progress")
        assert capture_context() == {}

    with bind_context(operation_id="parent"):
        snapshot = capture_context()
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(work, snapshot, str(i)) for i in range(4)]
        for future in futures:
            future.result()
    records = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert len(records) == 40
    assert {r["correlation"]["run_id"] for r in records} == {"0", "1", "2", "3"}
    assert all(r["correlation"]["operation_id"] == "parent" for r in records)


def test_process_context_is_explicit_and_stdout_is_clean():
    """A real child binds a safe snapshot and writes diagnostics only to stderr."""
    code = '''
import json, sys
from trader_logging import RuntimeLogger, LogConfig, bind_context
with bind_context(json.loads(sys.argv[1]), replace=True, process_id="child"):
    RuntimeLogger("test", LogConfig(format="json")).emit("test.completed", "Completed")
print('{"result":"ok"}')
'''
    with bind_context(operation_id="parent", run_id="r1"):
        payload = json.dumps(capture_context())
    result = subprocess.run([sys.executable, "-c", code, payload], capture_output=True, text=True, check=True)
    assert json.loads(result.stdout) == {"result": "ok"}
    assert json.loads(result.stderr)["correlation"] == {
        "operation_id": "parent", "run_id": "r1", "process_id": "child"}


def test_import_has_no_engine_or_logging_side_effects():
    """The standalone shared module neither imports Trader nor installs global handlers."""
    code = '''
import logging, sys
before = list(logging.root.handlers)
import trader_logging
assert logging.root.handlers == before
assert not any(name == "trader" or name.startswith("trader.") for name in sys.modules)
assert not any(name.startswith(("trader_agents", "trader_research", "trader_console_api")) for name in sys.modules)
'''
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert result.stdout == result.stderr == ""


def test_sink_failures_do_not_escape_or_recurse():
    """Broken primary and fallback sinks cannot fail an operation or flood warnings."""
    class BrokenStream:
        def __init__(self):
            self.calls = 0

        def write(self, text):
            self.calls += 1
            raise OSError("PRIVATE")

    primary, fallback = BrokenStream(), BrokenStream()
    logger = RuntimeLogger("test", stream=primary, fallback=fallback)
    for _ in range(3):
        assert not logger.emit("test.completed", "Completed")
    assert logger.failure_count == 3
    assert primary.calls == 3 and fallback.calls == 1


def test_filtered_events_and_multiple_instances_do_not_duplicate_handlers():
    """Threshold filtering and repeated construction do not change stdlib log handlers."""
    handlers = list(logging.root.handlers)
    stream = io.StringIO()
    for _ in range(2):
        logger = RuntimeLogger("test", stream=stream)
        assert logger.emit("test.detail", "Detail", level="DEBUG")
        assert logger.emit("test.completed", "Completed")
    assert len(stream.getvalue().splitlines()) == 2
    assert logging.root.handlers == handlers


def test_documented_example_executes():
    """Execute the documented shared-emitter example against real public imports."""
    import doctest

    source = Path("docs/system_architecture.md").read_text()
    section = source.split("### Shared emitter usage", 1)[1].split("```pycon\n", 1)[1].split("```", 1)[0]
    parser = doctest.DocTestParser()
    runner = doctest.DocTestRunner()
    runner.run(parser.get_doctest(section, {}, "shared logging", None, 0))
    assert runner.summarize().failed == 0
