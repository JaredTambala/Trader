"""Host diagnostics for real managed Python workers.

Subject: Worker lifecycle, bounded waiting and safe terminal cause projection.
Level: Linux/Bubblewrap integration, using actual protocol pipes and kernel limits.
Collaborators: Real worker, registered source, shared logger and host cancellation.
Guarantees: Correlated lifecycle/outcomes, unchanged pinned budgets, no raw output
or source disclosure, no per-call INFO flood and no protocol contamination.
Non-goals: Scientific progress detection, aggregate process-tree quotas, or live trading.
"""
from concurrent.futures import ThreadPoolExecutor
import io
import json
import signal
import sys
import time

import pytest

from trader_logging import RuntimeLogger, LogConfig, bind_context
from trader_research.experiments import research_logging
from trader_research.experiments.implementations.isolation import process
from trader_research.experiments.implementations.isolation.process import ManagedProcess
from trader_research.experiments.implementations.isolation.supervision import ManagedExecutionError
from tests.trader_research.experiments.test_managed_supervision_linux import _implementation, _decide
from tests.trader_research.experiments.test_managed_python_linux import SOURCE, ARGUMENTS

pytestmark = pytest.mark.skipif(sys.platform != 'linux', reason='Linux managed execution profile')


def logs(stream):
    """Decode the actual common logger stream emitted during worker execution."""
    return [json.loads(line) for line in stream.getvalue().splitlines()]


def test_success_is_correlated_and_worker_output_never_enters_logs():
    """Real replies stay usable and fast calls remain DEBUG while lifecycle is INFO."""
    stream = io.StringIO()
    sink = RuntimeLogger('test', LogConfig('INFO', 'json'), stream)
    source = SOURCE.replace('self.calls += 1', "print('private-source-output-canary'); self.calls += 1")
    implementation = _implementation(source)
    with research_logging(sink), bind_context(operation_id='campaign', run_id='run-a'):
        worker = ManagedProcess(implementation.to_dict(), ARGUMENTS)
        try:
            for index in range(1, 4):
                assert _decide(worker)['orders'][0]['qty'] == index
            assert worker.limits.to_dict() == implementation.resource_bounds
        finally:
            worker.close()
    events = logs(stream)
    assert [r['event'] for r in events] == ['worker.launching', 'worker.budgets', 'worker.ready', 'worker.exited']
    assert all(r['correlation']['attempt_id'] == worker.attempt_id for r in events)
    assert all(r['correlation']['operation_id'] == 'campaign' for r in events)
    assert all(r['correlation']['run_id'] == 'run-a' for r in events)
    assert events[-1]['fields']['request_index'] == 4
    assert events[-1]['fields']['reason_code'] == 'host_closed'
    assert 'private-source-output-canary' not in stream.getvalue()
    assert sink.failure_count == 0


@pytest.mark.parametrize(('body', 'code'), [
    ("raise ValueError('private-exception-canary')", 'user_exception'),
    ("__import__('os').write(1, b'{}\\n')", 'protocol_error'),
    ("__import__('os')._exit(9)", 'worker_lost'),
    ('bytearray(4_294_967_296)', 'memory_limit'),
    ("while True: print('private-flood-canary' * 1024, flush=True)", 'output_limit'),
])
def test_terminal_codes_match_real_failure_receipts(body, code):
    """Actual malformed replies, crash and budgets produce safe codes and one terminal event."""
    stream = io.StringIO()
    sink = RuntimeLogger('test', LogConfig('DEBUG', 'json'), stream)
    with research_logging(sink):
        worker = ManagedProcess(_implementation(SOURCE.replace('self.calls += 1', body)).to_dict(), ARGUMENTS)
        try:
            with pytest.raises(ManagedExecutionError) as error:
                _decide(worker)
            with pytest.raises(ManagedExecutionError):
                _decide(worker)
            assert error.value.failure.code == code
            assert worker._process.poll() is not None
        finally:
            worker.close()
    events = logs(stream)
    terminal = [r for r in events if r['event'] == 'worker.failed']
    assert len(terminal) == 1
    assert terminal[0]['fields']['reason_code'] == code
    assert terminal[0]['fields']['exit_code'] == worker.failure.exit_code
    assert terminal[0]['fields']['request_index'] == 2
    assert terminal[0]['correlation']['attempt_id'] == worker.failure.attempt_id
    assert 'private-' not in stream.getvalue()
    assert not any(r['event'] == 'worker.call_completed' and r['fields']['request_index'] == 2 for r in events)
    assert sink.failure_count == 0


def test_waiting_is_bounded_and_canonical_timeout_is_unchanged():
    """A pinned ten-second callback budget emits waiting evidence then the actual timeout."""
    stream = io.StringIO()
    with research_logging(RuntimeLogger('test', LogConfig('INFO', 'json'), stream)):
        implementation = _implementation(SOURCE.replace('self.calls += 1', 'while True: pass'),
                                         {'request_timeout_seconds': 10})
        worker = ManagedProcess(implementation.to_dict(), ARGUMENTS)
        try:
            with pytest.raises(ManagedExecutionError) as error:
                _decide(worker)
            assert error.value.failure.code == 'request_timeout'
            assert worker.limits.to_dict() == implementation.resource_bounds
            assert worker._timeout == 10
        finally:
            worker.close()
    waiting = [r for r in logs(stream) if r['event'] == 'worker.awaiting_reply' and r['fields']['request_index'] == 2]
    assert len(waiting) == 1
    assert waiting[0]['fields']['elapsed_seconds'] >= 5
    assert waiting[0]['fields']['process_running'] is True
    assert logs(stream)[-1]['fields']['reason_code'] == 'request_timeout'


def test_cancel_from_another_thread_preserves_call_context(monkeypatch):
    """Host cancellation uses the attempt's saved active run/cycle even without caller context."""
    kill_requested = []
    class OrderedStream(io.StringIO):
        def write(self, value):
            if json.loads(value)['event'] == 'worker.cancel_requested':
                assert kill_requested, 'Termination must precede potentially slow diagnostic delivery'
            return super().write(value)

    stream = OrderedStream()
    sink = RuntimeLogger('test', LogConfig('DEBUG', 'json'), stream)
    with research_logging(sink), bind_context(operation_id='campaign'):
        worker = ManagedProcess(_implementation(SOURCE.replace('self.calls += 1', 'while True: pass')).to_dict(), ARGUMENTS)
    original_signal = process._signal_init

    def send_signal(fd, sig):
        original_signal(fd, sig)
        kill_requested.append(sig)

    monkeypatch.setattr(process, '_signal_init', send_signal)
    def decide():
        with bind_context(run_id='run-b', cycle_id='cycle-b'):
            return _decide(worker)
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(decide)
            deadline = time.monotonic() + 3
            while not any(r['event'] == 'worker.call_started' and r['fields']['request_index'] == 2 for r in logs(stream)):
                assert time.monotonic() < deadline
                time.sleep(0.01)
            worker.cancel()
            with pytest.raises(ManagedExecutionError):
                future.result(timeout=3)
    finally:
        worker.close()
    assert kill_requested == [signal.SIGKILL]
    terminal = next(r for r in logs(stream) if r['event'] == 'worker.cancelled')
    assert terminal['correlation'] == {'operation_id': 'campaign', 'attempt_id': worker.attempt_id,
                                       'run_id': 'run-b', 'cycle_id': 'cycle-b'}
    assert sum(r['event'] == 'worker.exited' for r in logs(stream)) == 1
    assert sink.failure_count == 0


def test_idle_watchdog_has_attempt_correlation_without_thread_context():
    """Lifetime expiry is observable when no request is active and reaps the worker."""
    stream = io.StringIO()
    with research_logging(RuntimeLogger('test', LogConfig('INFO', 'json'), stream)), bind_context(operation_id='idle'):
        worker = ManagedProcess(_implementation(bounds={'wall_time_seconds': 10}).to_dict(), ARGUMENTS)
    try:
        deadline = time.monotonic() + 12
        while not any(r['event'] == 'worker.failed' for r in logs(stream)):
            assert time.monotonic() < deadline
            time.sleep(0.02)
        terminal = next(r for r in logs(stream) if r['event'] == 'worker.failed')
        assert terminal['fields']['reason_code'] == 'wall_time_exceeded'
        assert terminal['correlation']['operation_id'] == 'idle'
        assert terminal['correlation']['attempt_id'] == worker.attempt_id
        assert worker._process.poll() is not None
    finally:
        worker.close()


def test_unavailable_isolation_reports_launch_failure_without_fallback(monkeypatch):
    """Missing Bubblewrap produces a safe correlated cause and never starts researcher code."""
    from trader_research.experiments.implementations.isolation.process import IsolationUnavailable

    implementation = _implementation()
    stream = io.StringIO()
    monkeypatch.setattr('trader_research.experiments.implementations.isolation.process.shutil.which', lambda _: None)
    with research_logging(RuntimeLogger('test', LogConfig('INFO', 'json'), stream)):
        with pytest.raises(IsolationUnavailable):
            ManagedProcess(implementation.to_dict(), ARGUMENTS)
    events = logs(stream)
    assert [r['event'] for r in events] == ['worker.launching', 'worker.failed']
    assert events[-1]['fields']['reason_code'] == 'isolation_unavailable'


def test_broken_log_sink_does_not_change_real_worker_reply():
    """Failed log delivery cannot turn an accepted real protocol response into failure."""
    class BrokenStream:
        def write(self, value):
            raise OSError('private-sink-canary')

    sink = RuntimeLogger('test', LogConfig('DEBUG', 'json'), BrokenStream())
    with research_logging(sink):
        worker = ManagedProcess(_implementation().to_dict(), ARGUMENTS)
        try:
            assert _decide(worker)['orders'][0]['qty'] == 1
            assert worker.failure is None
        finally:
            worker.close()
    assert sink.failure_count > 0


def test_concurrent_workers_keep_distinct_parent_and_attempt_identities():
    """Two real workers sharing a sink cannot exchange operation/run correlation."""
    stream = io.StringIO()
    sink = RuntimeLogger('test', LogConfig('DEBUG', 'json'), stream)
    implementation = _implementation()
    def run(identity):
        with research_logging(sink), bind_context(operation_id=identity, run_id=identity):
            worker = ManagedProcess(implementation.to_dict(), ARGUMENTS)
            try:
                assert _decide(worker)['orders'][0]['qty'] == 1
                return identity, worker.attempt_id
            finally:
                worker.close()
    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = dict(pool.map(run, ('first', 'second')))
    assert len(set(attempts.values())) == 2
    for event in logs(stream):
        correlation = event['correlation']
        assert correlation['attempt_id'] == attempts[correlation['operation_id']]
        assert correlation['run_id'] == correlation['operation_id']
    assert sink.failure_count == 0


def test_initialization_interruption_reaps_worker_before_terminal_log(monkeypatch):
    """An interrupted startup cannot report termination while leaving its namespace alive."""
    captured = []
    def interrupted(worker, payload):
        captured.append(worker)
        raise KeyboardInterrupt('private-initialization-canary')
    monkeypatch.setattr(ManagedProcess, 'request', interrupted)
    stream = io.StringIO()
    with research_logging(RuntimeLogger('test', LogConfig('INFO', 'json'), stream)):
        with pytest.raises(KeyboardInterrupt):
            ManagedProcess(_implementation().to_dict(), ARGUMENTS)
    assert captured[0]._process.poll() is not None
    assert captured[0]._closed
    assert [r['event'] for r in logs(stream)][-2:] == ['worker.exited', 'worker.failed']
    assert 'private-initialization-canary' not in stream.getvalue()


def test_initialization_timeout_matches_pinned_failure_receipt():
    """A deliberately short startup budget remains enforced and never claims readiness."""
    stream = io.StringIO()
    source = SOURCE.replace("return Idea()", "while True: pass")
    implementation = _implementation(source, {"request_timeout_seconds": 1})
    with research_logging(RuntimeLogger("test", LogConfig("INFO", "json"), stream)):
        with pytest.raises(ManagedExecutionError) as error:
            ManagedProcess(implementation.to_dict(), ARGUMENTS)
    failure = error.value.failure
    assert failure.code == "request_timeout"
    assert failure.operation == "initialize" and failure.request_index == 1
    assert failure.exit_code is not None
    events = logs(stream)
    assert "worker.ready" not in {event["event"] for event in events}
    terminal = next(event for event in events if event["event"] == "worker.failed")
    assert terminal["correlation"]["attempt_id"] == failure.attempt_id
    assert terminal["fields"]["exit_code"] == failure.exit_code
    assert next(event for event in events if event["event"] == "worker.budgets")["fields"]["request_timeout_seconds"] == 1
