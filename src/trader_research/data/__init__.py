"""Public Data Agent application facade.

Callers enter through this package surface. The domain, catalog, inventory,
quality, and loading modules remain implementation details of the Data context.
External provider adapters live under :mod:`trader_research.infrastructure`.
"""

from .catalog import data_discover_symbols, resolve_data_provider_context
from .domain import (
    DATA_DISCOVER_SYMBOLS,
    DATA_ENSURE_LOADED,
    DATA_GET_INVENTORY,
    DATA_SUMMARIZE_QUALITY,
    BackfillRunner,
    DataEnsureLoadedPolicy,
    DataEnsureLoadedRequest,
    DataInventoryRequest,
    DataProviderCapability,
    DataProviderContext,
    DataProviderResolutionError,
    DataQualityRequest,
    DataSymbolDiscoveryPolicy,
    DataSymbolDiscoveryRequest,
    SymbolCatalogProvider,
    SymbolCatalogResult,
)
from .evidence import (
    DATA_CREATE_RESEARCH_SNAPSHOT,
    build_replay_data_identity,
    bind_retained_equity_snapshot,
    create_data_research_snapshot,
    validate_replay_data_identity,
)
from trader_research.foundation import (
    ReplayDataIdentity,
    ReplayDataIdentityMismatch,
    ReplayDataSourceSemantics,
)
from .inventory import get_data_inventory
from .loading import data_ensure_loaded
from .quality import data_summarize_quality
from .equity_coverage import summarize_equity_session_coverage
from .session_grids import create_session_observation_grid, load_session_observation_grid
from .equity_returns import create_equity_return_series, load_equity_return_series
from .equity_quality import create_equity_observation_quality, load_equity_observation_quality

from .labels import (build_session_momentum_labels, create_session_momentum_labels, load_session_momentum_labels,
                     ExecutableLabelRequest, build_executable_label_series,
                     create_executable_label_series, load_executable_label_series)

__all__ = [
    "summarize_equity_session_coverage",
    "build_session_momentum_labels", "create_session_momentum_labels", "load_session_momentum_labels",
    "ExecutableLabelRequest", "build_executable_label_series",
    "create_executable_label_series", "load_executable_label_series",
    "create_equity_observation_quality",
    "load_equity_observation_quality",
    "create_equity_return_series",
    "load_equity_return_series",
    "create_session_observation_grid",
    "load_session_observation_grid",
    "bind_retained_equity_snapshot",
    "DATA_DISCOVER_SYMBOLS",
    "DATA_CREATE_RESEARCH_SNAPSHOT",
    "DATA_ENSURE_LOADED",
    "DATA_GET_INVENTORY",
    "DATA_SUMMARIZE_QUALITY",
    "BackfillRunner",
    "DataEnsureLoadedPolicy",
    "DataEnsureLoadedRequest",
    "DataInventoryRequest",
    "DataProviderCapability",
    "DataProviderContext",
    "DataProviderResolutionError",
    "DataQualityRequest",
    "DataSymbolDiscoveryPolicy",
    "DataSymbolDiscoveryRequest",
    "ReplayDataIdentity",
    "ReplayDataIdentityMismatch",
    "ReplayDataSourceSemantics",
    "SymbolCatalogProvider",
    "SymbolCatalogResult",
    "data_discover_symbols",
    "create_data_research_snapshot",
    "build_replay_data_identity",
    "validate_replay_data_identity",
    "data_ensure_loaded",
    "data_summarize_quality",
    "get_data_inventory",
    "resolve_data_provider_context",
]
