"""Safe data-service result projections; retained evidence remains authoritative."""
from collections.abc import Mapping
from functools import wraps
from time import monotonic
from typing import Callable, ParamSpec

from trader.market_data.diagnostics import data_logging, emit
from trader_research.foundation import ApplicationResult

_P = ParamSpec('_P')
_CODES = frozenset('data_missing validation_error event_store_connection_unavailable '
    'data_loading_not_allowed data_load_lineage_required data_load_journal_required '
    'data_load_journal_failed data_load_journal_conflict data_loading_failed '
    'acquisition_plan_mismatch data_operation_id_required backfill_runner_required '
    'backfill_failed data_research_snapshot_failed'.split())


def observed(event: str) -> Callable[[Callable[_P, ApplicationResult]], Callable[_P, ApplicationResult]]:
    """Report returned application failures as failures, without copying their prose."""
    def decorate(function: Callable[_P, ApplicationResult]) -> Callable[_P, ApplicationResult]:
        @wraps(function)
        def call(*args: _P.args, **kwargs: _P.kwargs) -> ApplicationResult:
            with data_logging():
                started = monotonic()
                emit(event + '.started', 'Research data operation started')
                try:
                    result = function(*args, **kwargs)
                except BaseException:
                    emit(event + '.failed', 'Research data operation raised', level='ERROR', reason='operation_failed')
                    raise
                load = result.data.get('load_result')
                if isinstance(load, Mapping):
                    quality = load.get('post_load_quality_report')
                    complete = quality.get('complete') if isinstance(quality, Mapping) else None
                    count = load.get('rows_loaded')
                    emit('research.data.load.coverage', 'Load outcome and observed post-load coverage',
                         level='WARNING' if complete is False else 'INFO',
                         rows_accepted=count if type(count) is int else None,
                         complete=complete if type(complete) is bool else None,
                         dry_run=load.get('dry_run') if type(load.get('dry_run')) is bool else None)
                code = next((error.get('code') for error in result.errors), None)
                emit(event + ('.completed' if result.ok else '.failed'), 'Research data operation outcome',
                     level='INFO' if result.ok else 'WARNING', status='passed' if result.ok else 'blocked',
                     reason=code if isinstance(code, str) and code in _CODES else ('none' if result.ok else 'data_operation_failed'),
                     warning_count=len(result.warnings), elapsed_seconds=monotonic()-started)
                return result
        return call
    return decorate
