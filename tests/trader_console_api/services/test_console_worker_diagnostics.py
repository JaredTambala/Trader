"""Durable worker outcome and correlation diagnostic contracts.

Subject: Saved/research worker claims, thread progress, cancellation and receipts.
Level: In-process integration with real worker loops and progress bridge.
Collaborators: Typed jobs, recording persistence adapters and controlled executors.
Guarantees: Concurrent identity isolation, bounded INFO, no false committed success.
Non-goals: PostgreSQL lease locking, scientific progress or stopping producer threads.
"""
import asyncio
from contextlib import asynccontextmanager
from io import StringIO
import json

import pytest

from trader_console_api.diagnostics import console_logging, run_worker_command
from trader_console_api.execution_progress import thread_progress_sink
from trader_console_api.worker import BacktestExecutionWorker, ExecutionOutcome, AmbiguousExecutionError, ResearchJobWorker, ResearchJobExecutionOutcome
from trader_logging import RuntimeLogger, LogConfig, capture_context
from tests.trader_console_api.services.test_backtest_worker import _command, _Session, _Repository, _Executor
from tests.trader_console_api.services.test_research_job_worker import _job, _Store

SECRET = 'private-worker-exception'


@pytest.fixture
def diagnostic_output():
    output = StringIO()
    logger = RuntimeLogger('test.console', LogConfig(format='json'), stream=output)
    with console_logging(logger):
        yield output
    assert logger.failure_count == 0


def records(output):
    assert SECRET not in output.getvalue()
    return [json.loads(line) for line in output.getvalue().splitlines()]


def test_concurrent_jobs_keep_thread_and_heartbeat_correlation(diagnostic_output, monkeypatch):
    """Both producer threads and their durable progress callbacks retain the correct job and run IDs."""
    monkeypatch.setattr('trader_console_api.diagnostics.monotonic', lambda: 0)
    commands = [_command(), _command()]
    seen = []
    class Executor:
        async def execute(self, definition, *, run_id, progress):
            sink = thread_progress_sink(progress)
            def produce():
                seen.append((run_id, capture_context()))
                for i in range(100):
                    sink(i, 100, None)
            await asyncio.to_thread(produce)
            return ExecutionOutcome('completed', 100, 100)
    sessions = [_Session(command) for command in commands]
    workers = [BacktestExecutionWorker(_Repository(session), Executor(), worker_id='same-worker') for session in sessions]
    async def run():
        return await asyncio.gather(*(worker.run_once() for worker in workers))
    assert asyncio.run(run()) == [True, True]
    assert all(session.calls.count('heartbeat') == 100 for session in sessions)
    rows = records(diagnostic_output)
    assert len(rows) == 6
    assert len({context['job_id'] for _, context in seen}) == 2
    assert all(run_id == context['run_id'] for run_id, context in seen)
    assert {row['correlation']['job_id'] for row in rows} == {command.execution_id for command in commands}
    assert all(row['correlation']['attempt_id'] == '1' for row in rows)


@pytest.mark.parametrize('failure', ['lease', 'finish', 'commit'])
def test_lost_ownership_or_commit_cannot_emit_success(diagnostic_output, failure):
    """Lease rejection and failed terminal writes remain explicit and never masquerade as completion."""
    session = _Session(_command(), heartbeat_ok=failure != 'lease', finish_ok=failure != 'finish')
    class Repository(_Repository):
        @asynccontextmanager
        async def session(self, *, write=False):
            yield self.session_value
            if failure == 'commit' and any(call.startswith('finish:') for call in session.calls):
                raise RuntimeError(SECRET)
    worker = BacktestExecutionWorker(Repository(session), _Executor(), worker_id='worker-a')
    if failure in {'finish', 'commit'}:
        with pytest.raises((AmbiguousExecutionError, RuntimeError)):
            asyncio.run(worker.run_once())
    else:
        assert asyncio.run(worker.run_once())
    rows = records(diagnostic_output)
    assert not any(row['event'] == 'console.job.finished' and row['fields']['status'] == 'completed' for row in rows)
    assert any(row['event'] in {'console.job.lease_lost', 'console.job.finish_failed'} for row in rows)


def test_cancellation_does_not_invent_a_terminal_receipt(diagnostic_output):
    """Cancelling a worker propagates cancellation and explains that producer stop is unproven."""
    session = _Session(_command())
    class Executor:
        async def execute(self, *args, **kwargs):
            raise asyncio.CancelledError()
    worker = BacktestExecutionWorker(_Repository(session), Executor(), worker_id='worker-a')
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(worker.run_once())
    rows = records(diagnostic_output)
    assert rows[-1]['event'] == 'console.job.cancelled'
    assert not any(call.startswith('finish:') for call in session.calls)


def test_research_failure_preserves_receipt_without_logging_error_prose(diagnostic_output):
    """A failing research producer records its existing failure outcome while logs carry only safe facts."""
    store = _Store(_job())
    class Executor:
        async def execute(self, *args, **kwargs):
            raise ValueError(SECRET)
    assert asyncio.run(ResearchJobWorker(store, Executor(), worker_id='research').run_once())
    rows = records(diagnostic_output)
    assert rows[-1]['event'] == 'console.job.finished'
    assert rows[-1]['fields']['status'] == 'failed'
    assert rows[-1]['correlation']['job_id'] == store.job.job_id


def test_research_heartbeat_preserves_identity_and_durable_frequency(diagnostic_output, monkeypatch):
    """Diagnostic throttling cannot throttle the actual research lease renewals."""
    tick = [0]
    monkeypatch.setattr('trader_console_api.diagnostics.monotonic', lambda: tick[0])
    store = _Store(_job())
    class Executor:
        async def execute(self, job, *, run_id, progress):
            for _ in range(20):
                tick[0] += 1
                await progress(None)
            return ResearchJobExecutionOutcome('succeeded')
    assert asyncio.run(ResearchJobWorker(store, Executor(), worker_id='research').run_once())
    rows = records(diagnostic_output)
    assert store.calls.count('heartbeat') == 20
    assert sum(row['event'] == 'console.job.heartbeat' for row in rows) == 4


def test_worker_cli_error_does_not_print_exception_payload(capsys):
    """The process boundary returns a failing exit code with safe stderr, preserving empty stdout."""
    async def fail():
        raise RuntimeError(SECRET)
    with pytest.raises(SystemExit) as error:
        run_worker_command(fail, format='json')
    assert error.value.code == 1
    captured = capsys.readouterr()
    assert captured.out == '' and SECRET not in captured.err
    assert json.loads(captured.err.splitlines()[-1])['event'] == 'console.worker.failed'


def test_failed_diagnostic_sink_cannot_change_durable_completion():
    """A broken output destination leaves all worker transitions intact and reports diagnostic loss once."""
    class BrokenOutput(StringIO):
        def write(self, value):
            raise OSError(SECRET)
    fallback = StringIO()
    logger = RuntimeLogger('test.console', stream=BrokenOutput(), fallback=fallback)
    session = _Session(_command())
    with console_logging(logger):
        assert asyncio.run(BacktestExecutionWorker(_Repository(session), _Executor(), worker_id='worker').run_once())
    assert 'finish:completed' in session.calls
    assert logger.failure_count > 0
    assert fallback.getvalue().count('logging.delivery_failed') == 1
    assert SECRET not in fallback.getvalue()
