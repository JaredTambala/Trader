"""MCP semantic lifecycle adapter over the shared backend emitter."""
from dataclasses import dataclass, field
import os
import sys
from typing import TextIO
from uuid import uuid4

from trader_logging import LogConfig, RuntimeLogger, Scalar, bind_context, resolve_config

_FIELDS = frozenset(('role', 'server', 'transport', 'tool_count', 'environment', 'tool_name', 'elapsed_seconds', 'is_error'))


@dataclass
class McpConsoleLogger:
    """Deliver bounded MCP lifecycle facts to stderr using common configuration."""

    config: LogConfig = field(default_factory=resolve_config)
    stream: TextIO = field(default_factory=lambda: sys.stderr)
    role: str = field(default_factory=lambda: os.environ.get('TRADER_MCP_SERVER_ROLE', 'standalone'))
    process_instance_id: str = field(default_factory=lambda: uuid4().hex)
    runtime_logger: RuntimeLogger = field(init=False)

    def __post_init__(self) -> None:
        """Validate process labels before execution and compose the shared sink."""
        if not self.role.strip() or len(self.role) > 100:
            raise ValueError('MCP server role must contain 1 to 100 characters')
        with bind_context(process_id=self.process_instance_id):
            pass
        self.runtime_logger = RuntimeLogger('trader_mcp', self.config, stream=self.stream)

    def info(self, event: str, **fields: Scalar) -> None:
        """Observe one safe informational outcome."""
        self.write(event, 'INFO', **fields)

    def debug(self, event: str, **fields: Scalar) -> None:
        """Observe scoped diagnostic detail."""
        self.write(event, 'DEBUG', **fields)

    def write(self, event: str, level: str, **fields: Scalar) -> None:
        """Project only producer-approved scalars; sink failure cannot affect execution."""
        with bind_context(process_id=self.process_instance_id):
            self.runtime_logger.emit(event, 'MCP lifecycle observation', level=level,
                                     fields={'role': self.role, **fields}, allowed_fields=_FIELDS)


def configure_sdk_logging(console: McpConsoleLogger) -> None:
    """At process composition, replace SDK text with bounded failure observations."""
    import logging

    class Handler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            console.write('trader.mcp.transport.failed', 'ERROR')

    sdk = logging.getLogger('mcp')
    sdk.handlers = [Handler()]
    sdk.propagate = False
    sdk.setLevel(logging.WARNING)
