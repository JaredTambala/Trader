"""Explicit session purposes survive guarded PostgreSQL reopen.

Subject: Canonical schema-2 purpose payloads and strict post-restart resolution.
Level: Real PostgreSQL integration in a disposable development schema.
Collaborators: Actual artifact store and canonical session services; no model or worker.
Guarantees: Idea-first sessions persist without placeholders, strategy sessions remain
    valid, replay is exact and old same-identity records are never silently replaced.
Non-goals: Agent execution, market-data qualification or broker authority.
"""

from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from trader_research.governance import ResearchSession, create_agent_session, get_agent_session
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from tests.cross_package.qualification.support.development_postgres import assert_selected_development_connection
from tests.trader_research.governance.test_agent_session_governance import _session
from tests.trader_research.governance.test_session_purpose import component_session


pytestmark = pytest.mark.postgres


@pytest.fixture
def purpose_dsn(development_postgres_settings):
    """Keep all session evidence inside one verified development-only schema."""
    schema = "session_purpose_" + uuid4().hex
    with psycopg.connect(**development_postgres_settings, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            yield make_conninfo(**development_postgres_settings, options=f"-c search_path={schema}")
        finally:
            assert_selected_development_connection(connection)
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


@pytest.mark.parametrize("purpose", ["component_authoring", "strategy_research"])
def test_session_purpose_reopens_exactly_without_placeholder_or_migration(purpose_dsn, purpose):
    """Fresh store connections preserve the declared purpose and fail same-ID conflicting replay."""
    session = component_session() if purpose == "component_authoring" else _session()
    first = PostgresResearchArtifactStore(dsn=purpose_dsn)
    try:
        created = create_agent_session(session.to_dict(), artifact_store=first)
        assert created.ok, created.errors
    finally:
        first.close()
    reopened = PostgresResearchArtifactStore(dsn=purpose_dsn, ensure_schema=False)
    try:
        read = get_agent_session(session.session_id, artifact_store=reopened)
        assert read.ok and ResearchSession.from_dict(read.data["research_session"]) == session
        replay = create_agent_session(session.to_dict(), artifact_store=reopened)
        assert replay.ok and replay.artifacts == created.artifacts
        opposite = _session() if purpose == "component_authoring" else component_session()
        assert not create_agent_session(opposite.to_dict(), artifact_store=reopened).ok
    finally:
        reopened.close()
