"""Safe HTTP diagnostics and lifecycle composition contracts.

Subject: Request isolation, safe errors, correlation and duplicate suppression.
Level: In-process ASGI and application lifecycle integration.
Collaborators: Real FastAPI app/middleware, HTTPX and a recording pool.
Guarantees: One terminal request event, no raw URL/body/credentials, isolated IDs.
Non-goals: Network server throughput, authentication policy or database durability.
"""
import asyncio
from io import StringIO
import json
import logging

from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
import httpx
import pytest

from trader_console_api.application import create_app
from trader_console_api.diagnostics import SafeServerHandler, job_event
from trader_logging import LogConfig, RuntimeLogger
from tests.trader_console_api.application.test_lifecycle_and_health import _settings, _RecordingPool

SECRET = 'private-body-credential'


def build():
    output = StringIO()
    logger = RuntimeLogger('test.console', LogConfig(format='json'), stream=output)
    app = create_app(_settings(), runtime_logger=logger, pool_factory=lambda _: _RecordingPool())
    return app, output


def records(output):
    assert SECRET not in output.getvalue()
    return [json.loads(line) for line in output.getvalue().splitlines()]


def test_concurrent_requests_link_jobs_without_logging_untrusted_inputs():
    """Concurrent admission events retain separate server IDs and omit bodies, query strings and headers."""
    app, output = build()
    @app.post('/diagnostic/{job}')
    async def endpoint(job: str, request: Request):
        await request.body()
        await asyncio.sleep(0)
        job_event('console.job.admitted', 'Test receipt available', job_id=job)
        return {'ok': True}
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url='http://test') as client:
            return await asyncio.gather(*(client.post(f'/diagnostic/job-{i}?secret={SECRET}', content=SECRET,
                headers={'Authorization': SECRET, 'X-Request-ID': SECRET}) for i in range(2)))
    responses = asyncio.run(run())
    rows = records(output)
    terminal = [row for row in rows if row['event'] == 'console.request.completed']
    assert len(terminal) == 2
    ids = {response.headers['x-request-id'] for response in responses}
    assert len(ids) == 2 and SECRET not in ids
    assert {row['correlation']['request_id'] for row in terminal} == ids
    assert {row['fields']['route'] for row in terminal} == {'/diagnostic/{job}'}
    admitted = [row for row in rows if row['event'] == 'console.job.admitted']
    assert len({row['correlation']['request_id'] for row in admitted}) == 2
    assert {row['correlation']['job_id'] for row in admitted} == {'job-0', 'job-1'}


@pytest.mark.parametrize('mode', ['raise', 'returned_error', 'unmatched'])
def test_failed_and_unmatched_requests_emit_one_safe_terminal(mode):
    """Unexpected and handled server failures never leak prose or produce duplicate terminal observations."""
    app, output = build()
    @app.get('/failure')
    async def endpoint():
        if mode == 'raise':
            raise RuntimeError(SECRET)
        return JSONResponse({'code': 'unavailable'}, status_code=503)
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url='http://test') as client:
            return await client.get('/'+SECRET if mode == 'unmatched' else '/failure')
    response = asyncio.run(run())
    rows = records(output)
    assert len(rows) == 1
    assert response.status_code == {'raise':500, 'returned_error':503, 'unmatched':404}[mode]
    assert rows[0]['fields']['status_code'] == response.status_code
    assert SECRET not in response.text if mode == 'raise' else True


def test_lifespan_reports_ready_and_shutdown_with_existing_pool_cleanup():
    """Startup admission and cleanup remain the actual lifecycle authority."""
    app, output = build()
    with TestClient(app) as client:
        assert client.get('/health/live').status_code == 200
    names = [row['event'] for row in records(output)]
    assert names == ['console.api.starting', 'console.api.ready', 'console.request.completed', 'console.api.stopped']


def test_startup_failure_is_safe_and_never_reports_ready():
    """A pool failure stays a startup exception and cannot produce readiness diagnostics."""
    output = StringIO()
    app = create_app(_settings(), runtime_logger=RuntimeLogger('test.console', LogConfig(format='json'), stream=output),
                     pool_factory=lambda _: _RecordingPool(fail_open=True))
    with pytest.raises(Exception):
        with TestClient(app):
            pass
    names = [row['event'] for row in records(output)]
    assert names == ['console.api.starting', 'console.api.failed', 'console.api.stopped']


def test_framework_handler_never_formats_exception_or_request_arguments():
    """The server's residual error path drops owned exceptions and safely projects other failures."""
    output = StringIO()
    handler = SafeServerHandler(format_name='json')
    handler.sink = RuntimeLogger('test.server', LogConfig(format='json'), stream=output)
    handler.emit(logging.LogRecord('uvicorn.error', logging.ERROR, '', 0, 'server %s', (SECRET,), None))
    handler.emit(logging.LogRecord('uvicorn.error', logging.ERROR, '', 0, 'Exception in ASGI application\n', (), (RuntimeError, RuntimeError(SECRET), None)))
    assert len(records(output)) == 1


@pytest.mark.parametrize('fail_commit', [False, True])
def test_real_admission_service_links_request_only_after_commit(fail_commit):
    """The HTTP admission link names the persisted job; failed transaction exit emits no admitted event."""
    from contextlib import asynccontextmanager
    from uuid import uuid4
    from trader_console_api.services.backtest_executions import BacktestExecutionService
    from tests.trader_console_api.services.test_execution_service import _Session, _record
    app, output = build()
    definition_id = uuid4()
    record = _record(definition_id)
    class Repository:
        @asynccontextmanager
        async def session(self, *, write=False):
            yield _Session(record)
            if fail_commit:
                raise RuntimeError(SECRET)
    app.state.backtest_execution_service = BacktestExecutionService(Repository())
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url='http://test') as client:
            return await client.post('/api/backtests/executions', json={'definition_id':str(definition_id), 'idempotency_key':SECRET})
    response = asyncio.run(run())
    rows = records(output)
    admitted = [row for row in rows if row['event'] == 'console.job.admitted']
    if fail_commit:
        assert response.status_code == 500 and not admitted
    else:
        assert response.status_code == 202 and len(admitted) == 1
        assert admitted[0]['correlation']['request_id'] == response.headers['x-request-id']
        assert admitted[0]['correlation']['job_id'] == record.execution_id


def test_request_cancellation_stays_cancelled_without_invented_http_status():
    """Cancellation before headers preserves task cancellation and does not fabricate a sent 500 response."""
    app, output = build()
    @app.get('/cancel')
    async def endpoint():
        raise asyncio.CancelledError()
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url='http://test') as client:
            await client.get('/cancel')
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(run())
    row = records(output)[0]
    assert row['event'] == 'console.request.cancelled'
    assert row['fields']['status_code'] is None


def test_api_entrypoint_owns_framework_logging_configuration(monkeypatch):
    """The supported server command disables access duplication and passes explicit common settings."""
    import uvicorn
    import trader_console_api.application as application
    captured = {}
    monkeypatch.setattr(application.ConsoleApiSettings, 'from_environment', _settings)
    monkeypatch.setattr(application, 'create_app', lambda **kwargs: captured.update(kwargs) or object())
    monkeypatch.setattr(uvicorn, 'run', lambda *args, **kwargs: captured.update(kwargs))
    application.main(['--log-level', 'WARNING', '--log-format', 'json'])
    assert captured['access_log'] is False
    assert captured['runtime_logger'].config == LogConfig(level='WARNING', format='json')
    handlers = captured['log_config']['handlers']
    assert handlers['safe_console']['class'] == 'trader_console_api.diagnostics.SafeServerHandler'
    assert handlers['safe_console']['format_name'] == 'json'
