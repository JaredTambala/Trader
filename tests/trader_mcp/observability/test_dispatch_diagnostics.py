"""MCP dispatch context and failure isolation contracts.

Subject: request metadata admission, concurrency and terminal observations.
Level: in-process integration. Collaborators: SDK tool dispatcher, real common
emitter and deterministic tools; request context supplied as bounded metadata.
Guarantees: isolated identities, restored context and safe failure observations.
Non-goals: agent policy, database writes, network protocol or scientific evidence.
"""
import asyncio
from contextvars import ContextVar
from io import StringIO
import json
from types import SimpleNamespace

import pytest
from mcp.types import CallToolResult
from trader_logging import LogConfig, bind_context, capture_context
from trader_mcp.observability.console import McpConsoleLogger
from trader_mcp.observability.server import ObservedFastMCP
from trader_mcp.protocol.diagnostics import diagnostic_context


@pytest.mark.parametrize('value', [{'password':'secret'}, {'call_id':'x'*129}, {'call_id':3}, {'call_id':'line\nbreak'}, None])
def test_metadata_rejects_malformed_identity_maps(value):
    """Unknown, oversized and non-token metadata cannot enter diagnostic context."""
    assert diagnostic_context(value) == {}


def test_concurrent_dispatch_restores_context_and_reports_returned_errors():
    """Concurrent SDK tools retain their own metadata and classify returned errors."""
    stream = StringIO()
    server = ObservedFastMCP('test', console=McpConsoleLogger(LogConfig(format='json'), stream))
    request = ContextVar('request', default={})
    server.get_context = lambda: SimpleNamespace(request_context=SimpleNamespace(
        meta=SimpleNamespace(model_dump=lambda: {'trader/correlation': request.get()})))

    @server.tool()
    async def probe(fail: bool) -> CallToolResult:
        await asyncio.sleep(0)
        assert capture_context()['call_id'] == ('failed' if fail else 'passed')
        return CallToolResult(content=[], isError=fail)

    async def call(fail):
        identity = 'failed' if fail else 'passed'
        token = request.set({'call_id':identity, 'operation_id':identity})
        try:
            with bind_context(session_id='unrelated'):
                await server.call_tool('probe', {'fail':fail})
                assert capture_context() == {'session_id':'unrelated'}
        finally:
            request.reset(token)

    async def run():
        await asyncio.gather(call(False), call(True))
    asyncio.run(run())
    rows = [json.loads(line) for line in stream.getvalue().splitlines()]
    terminals = [r for r in rows if r['event'].endswith('.completed')]
    assert len(terminals) == 2
    assert {r['correlation']['call_id']:r['fields']['is_error'] for r in terminals} == {'passed':False,'failed':True}
    assert all('session_id' not in r['correlation'] for r in rows)


@pytest.mark.parametrize('cancel', [False, True])
def test_dispatch_terminal_failures_do_not_log_exception_prose(cancel):
    """Raised errors and cancellation produce one terminal event without raw prose."""
    stream = StringIO()
    server = ObservedFastMCP('test', console=McpConsoleLogger(LogConfig(format='json'), stream))

    @server.tool()
    async def fail() -> str:
        if cancel:
            raise asyncio.CancelledError()
        raise ValueError('private-exception-prose')

    with pytest.raises(BaseException):
        asyncio.run(server.call_tool('fail', {}))
    rows = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert len(rows) == 2
    assert rows[-1]['event'] == ('trader.mcp.tool.cancelled' if cancel else 'trader.mcp.tool.failed')
    assert 'private-exception-prose' not in stream.getvalue()
    assert capture_context() == {}
