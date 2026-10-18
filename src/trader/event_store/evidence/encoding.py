"""Size-limited canonical tagged JSON encoding without a duplicate normalized tree."""

from collections.abc import Mapping
from datetime import date, datetime
from decimal import Decimal
from io import StringIO
import json
from uuid import UUID


def freeze_payload(value: Mapping[str, object], *, max_bytes: int | None = None) -> bytes:
    """Encode incrementally, rejecting an oversized payload before retaining its bytes.

    The caller's original object is outside writer ownership. Temporary scalar
    escaping is chunked; traversal uses no payload-sized normalized copy. Mapping
    keys are sorted for canonical identity and count towards the same size check.
    """
    output = StringIO()
    size = 0

    def emit(text):
        nonlocal size
        size += len(text)  # JSON is ASCII because ensure_ascii remains enabled.
        if max_bytes is not None and size > max_bytes:
            raise ValueError("Atomic evidence group exceeds max_group_bytes")
        output.write(text)

    def string(text):
        emit('"')
        for start in range(0, len(text), 1024):
            emit(json.dumps(text[start:start + 1024])[1:-1])
        emit('"')

    def encode(item, depth=0):
        if depth > 64:
            raise ValueError("Evidence payload exceeds maximum nesting depth")
        if item is None or isinstance(item, (str, bool, int, float)):
            emit('["scalar",')
            if isinstance(item, str):
                string(item)
            else:
                emit(json.dumps(item, allow_nan=False))
            emit(']')
        elif isinstance(item, (datetime, date, Decimal, UUID)):
            tag = ("datetime" if isinstance(item, datetime) else "date" if isinstance(item, date)
                   else "Decimal" if isinstance(item, Decimal) else "UUID")
            emit('["' + tag + '",')
            string(item.isoformat() if isinstance(item, (datetime, date)) else str(item))
            emit(']')
        elif isinstance(item, Mapping):
            if any(not isinstance(key, str) for key in item):
                raise TypeError("Evidence mapping keys must be strings")
            # A mapping with N keys requires at least N encoded bytes. Avoid
            # allocating a huge sort list for an already-impossible group.
            if max_bytes is not None and len(item) > max_bytes - size:
                raise ValueError("Atomic evidence group exceeds max_group_bytes")
            emit('["mapping",[')
            for index, key in enumerate(sorted(item)):
                if index:
                    emit(',')
                emit('[')
                string(key)
                emit(',')
                encode(item[key], depth + 1)
                emit(']')
            emit(']]')
        elif isinstance(item, (tuple, list)):
            emit('["' + ('tuple' if isinstance(item, tuple) else 'list') + '",[')
            for index, child in enumerate(item):
                if index:
                    emit(',')
                encode(child, depth + 1)
            emit(']]')
        else:
            raise TypeError(f"Unsupported evidence value type: {type(item).__name__}")

    encode(value)
    return output.getvalue().encode('ascii')
