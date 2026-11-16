"""Expose Postgres implementations of research persistence ports.

The package owns schema management, canonical artifact storage, and typed
projection writers. Importing it does not open a connection; concrete stores
receive or create database resources explicitly.
"""

from .artifact_store import (
    RESEARCH_ARTIFACT_SCHEMA_STATEMENTS,
    PostgresResearchArtifactStore,
)
from .component_decision_store import COMPONENT_DECISION_SCHEMA_STATEMENTS, PostgresComponentDecisionStore
from .conversation_store import CONVERSATION_SCHEMA_STATEMENTS, PostgresConversationStore
from .job_store import (
    PostgresResearchJobStore,
    ResearchJobConflict,
    ResearchJobNotFound,
    ResearchJobStoreError,
    ResearchJobTransitionError,
)
from .knowledge import PostgresKnowledgeStore
from .market_data_reader import inspect_stored_bars, load_equity_snapshot, read_only_research_dsn

__all__ = [
    "COMPONENT_DECISION_SCHEMA_STATEMENTS",
    "PostgresComponentDecisionStore",
    "CONVERSATION_SCHEMA_STATEMENTS",
    "PostgresConversationStore",
    "inspect_stored_bars", "load_equity_snapshot", "read_only_research_dsn",
    "RESEARCH_ARTIFACT_SCHEMA_STATEMENTS",
    "PostgresKnowledgeStore",
    "PostgresResearchArtifactStore",
    "PostgresResearchJobStore",
    "ResearchJobConflict",
    "ResearchJobNotFound",
    "ResearchJobStoreError",
    "ResearchJobTransitionError",
]
