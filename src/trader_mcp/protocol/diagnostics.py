"""Bounded diagnostic metadata, independent of tool arguments and authority."""
from collections.abc import Mapping
from trader_logging import capture_context

CORRELATION_META_KEY = 'trader/correlation'
_IDENTITIES = frozenset(('operation_id', 'session_id', 'branch_id', 'delegation_id', 'attempt_id', 'call_id'))


def diagnostic_context(value: object) -> dict[str, str]:
    """Accept only a complete bounded identity map; malformed maps are discarded."""
    if not isinstance(value, Mapping) or set(value) - _IDENTITIES:
        return {}
    if any(not isinstance(v, str) or not v or len(v) > 128 or not v.isascii() or not all(c.isalnum() or c in '-_.:' for c in v) for v in value.values()):
        return {}
    return dict(value)


def diagnostic_meta() -> dict[str, object]:
    """Capture approved caller IDs for the MCP metadata channel, never arguments."""
    return {CORRELATION_META_KEY: diagnostic_context({k: v for k, v in capture_context().items() if k in _IDENTITIES})}
