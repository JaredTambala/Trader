"""Compute read-only quality evidence for an explicit market-data scope.

Quality reports summarize coverage and integrity for a normalized request and
identify blockers without repairing, fetching, or otherwise changing stored
market data.
"""

from __future__ import annotations

from typing import Any
from collections import Counter
from collections.abc import Sequence
from math import isfinite

from trader.event_store import EventStore
from trader.market_data.diagnostics import emit
from trader.market_data.queries.domain import BarRecord
from trader.market_data.quality.stored import BarObservation
from trader.market_data.quality.summary import summarize_bar_quality_from_timestamps
from trader.market_data.queries.stored import EventStoreConnectionUnavailable, fetch_all_bars

from trader_research.foundation import ApplicationResult, error_result, success_result

from .catalog import (
    _merge_provider_context_fields,
    _provider_context_from_request,
    _provider_error_result,
)
from .domain import DATA_SUMMARIZE_QUALITY, DataProviderResolutionError, DataQualityRequest
from .inventory import _bar_query_from_fields, _validate_records


from .diagnostics import observed

@observed("research.data.quality")
def data_summarize_quality(event_store: EventStore | None, request: DataQualityRequest, *,
                          records: Sequence[BarRecord] | None = None) -> ApplicationResult:
    """Return a read-only Data Agent data-quality result.

    Args:
        event_store: Event store that exposes a read-only database connection.
        request: Bounded quality request.
        records: Optional exact fetched records from a caller-owned read
            snapshot. Core timestamp and activity rules are unchanged; rows
            outside the normalized scope are rejected before assessment.

    Returns:
        Data Agent tool result with an embedded data-quality report.
    """
    try:
        provider_context = _provider_context_from_request(request)
        query = _bar_query_from_fields(
            symbols=request.symbols,
            asset_class=provider_context.legacy_asset_class,
            timeframe=request.timeframe,
            start=request.start,
            end=request.end,
            source=request.source,
        )
        if records is None:
            if event_store is None:
                raise ValueError("Supply an event store or exact stored records")
            records = fetch_all_bars(event_store, query)
        _validate_records(records, query)
        grouped = {symbol: [row for row in records if row.symbol == symbol] for symbol in query.symbols}
        report, warnings = summarize_bar_quality_from_timestamps(
            query, {symbol: [row.ts for row in rows] for symbol, rows in grouped.items()},
            observations_by_symbol={symbol: (BarObservation(
                ts=row.ts, volume=row.volume, trade_count=row.trade_count, source=row.source,
            ) for row in rows) for symbol, rows in grouped.items()},
        )
        integrity_warnings = []
        for detail in report["symbols_detail"]:
            integrity = _bar_integrity(grouped[detail["symbol"]])
            detail["integrity"] = integrity
            detail["complete"] = detail["complete"] and integrity["valid"]
            if not integrity["valid"]:
                detail["action"] = "review"
                integrity_warnings.append(f"Bar integrity checks failed for {detail['symbol']}.")
        report["integrity_valid"] = all(item["integrity"]["valid"] for item in report["symbols_detail"])
        report["complete"] = report["complete"] and report["integrity_valid"]
        warnings = (*warnings, *integrity_warnings)
        report["warnings"] = list(warnings)
        report["provider_context"] = provider_context.to_dict()
        _merge_provider_context_fields(report, provider_context)
        emit("research.data.quality.assessment", "Stored bar coverage and integrity assessed",
             rows_accepted=report["total_bars"], complete=report["complete"],
             warning_count=len(warnings), missing_gaps=report["missing_gap_count"],
             symbol_count=len(query.symbols))
    except DataProviderResolutionError as exc:
        return _provider_error_result(
            command=DATA_SUMMARIZE_QUALITY,
            error=exc,
        )
    except EventStoreConnectionUnavailable as exc:
        return error_result(
            command=DATA_SUMMARIZE_QUALITY,
            code="event_store_connection_unavailable",
            message=str(exc),
            data={"request": _raw_quality_request_payload(request)},
        )
    except ValueError as exc:
        return error_result(
            command=DATA_SUMMARIZE_QUALITY,
            code="validation_error",
            message=str(exc),
        )

    return success_result(
        command=DATA_SUMMARIZE_QUALITY,
        data={"data_quality_report": report},
        warnings=warnings,
    )


def _bar_integrity(records: Sequence[BarRecord]) -> dict[str, Any]:
    """Assess raw rows before timestamp deduplication can conceal conflicts."""
    fields = ("open", "high", "low", "close", "volume")
    timestamps = Counter(row.ts for row in records)
    invalid_fields = dict.fromkeys(fields, 0)
    invalid_rows = 0
    invalid_price_order = 0
    negative_volume = 0
    for row in records:
        invalid = [field for field in fields if not _finite_number(getattr(row, field))]
        for field in invalid:
            invalid_fields[field] += 1
        bad_price_order = not any(field in invalid for field in fields[:4]) and not (
            row.low <= row.open <= row.high and row.low <= row.close <= row.high
        )
        bad_volume = "volume" not in invalid and row.volume < 0
        invalid_price_order += int(bad_price_order)
        negative_volume += int(bad_volume)
        invalid_rows += int(bool(invalid) or bad_price_order or bad_volume)
    duplicate_rows = sum(count - 1 for count in timestamps.values())
    return {
        "checked_fields": list(fields),
        "row_count": len(records),
        "unique_timestamp_count": len(timestamps),
        "duplicate_timestamp_count": sum(count > 1 for count in timestamps.values()),
        "duplicate_row_count": duplicate_rows,
        "invalid_field_counts": invalid_fields,
        "invalid_price_order_count": invalid_price_order,
        "negative_volume_count": negative_volume,
        "invalid_row_count": invalid_rows,
        "valid": bool(records) and duplicate_rows == 0 and invalid_rows == 0,
    }


def _finite_number(value: Any) -> bool:
    """Require a present finite numeric observation, excluding booleans."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value)


def _raw_quality_request_payload(request: DataQualityRequest) -> dict[str, Any]:
    """Build error context for an unnormalized quality request.

    Args:
        request: Raw quality request.

    Returns:
        JSON-compatible request payload.
    """
    return {
        "symbols": list(request.symbols),
        "asset_class": request.asset_class,
        "timeframe": request.timeframe,
        "start": request.start.isoformat(),
        "end": request.end.isoformat(),
        "source": request.source,
        "provider": request.provider,
        "instrument_type": request.instrument_type,
        "bar_type": request.bar_type,
        "configured_provider": request.configured_provider,
        "configured_asset_class": request.configured_asset_class,
    }
