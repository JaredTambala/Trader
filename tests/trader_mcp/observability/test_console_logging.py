"""MCP diagnostic adapter unit contracts.

Subject: common rendering, bounded fields and failure isolation.
Level: unit. Collaborators: real shared emitter, in-memory streams.
Guarantees: stderr projections preserve role/process labels and safe defaults.
Non-goals: subprocess dispatch, research persistence or provider execution.
"""
from io import StringIO
import json
import pytest
from trader_logging import LogConfig, resolve_config
from trader_mcp.observability.console import McpConsoleLogger


def test_common_settings_and_process_identity():
    """MCP uses the platform envelope and settings, with process-owned labels."""
    stream = StringIO()
    logger = McpConsoleLogger(resolve_config(environ={'TRADER_LOG_LEVEL': 'DEBUG', 'TRADER_LOG_FORMAT': 'json'}), stream, 'data_research', 'process-1')
    logger.debug('trader.mcp.server.configured', tool_count=90)
    payload = json.loads(stream.getvalue())
    assert payload['level'] == 'DEBUG'
    assert payload['schema_version'] == 1
    assert payload['fields'] == {'role': 'data_research', 'tool_count': 90}
    assert payload['correlation']['process_id'] == 'process-1'


def test_default_filters_detail_and_preserves_lifecycle():
    """Default INFO retains lifecycle with common human representation."""
    stream = StringIO()
    logger = McpConsoleLogger(LogConfig(), stream)
    logger.debug('trader.mcp.server.configured')
    logger.info('trader.mcp.server.started')
    assert len(stream.getvalue().splitlines()) == 1
    assert 'INFO trader_mcp trader.mcp.server.started' in stream.getvalue()


def test_unsafe_fields_fail_without_affecting_caller():
    """Rejected diagnostics do not leak secrets or throw into protocol execution."""
    stream = StringIO()
    logger = McpConsoleLogger(stream=stream)
    logger.info('trader.mcp.server.started', api_key='do-not-log')
    assert logger.runtime_logger.failure_count == 1
    assert not stream.getvalue()


def test_invalid_role_fails_before_execution():
    """Invalid process labels fail at composition before any operation runs."""
    with pytest.raises(ValueError, match='role'):
        McpConsoleLogger(role='')
