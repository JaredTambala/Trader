"""Console projection of the core backtest completion barrier.

Subject: Existing read-view status while buffered completion is uncommitted.
Level: Guarded PostgreSQL integration.
Collaborators: Installed production views, real runner/writer and independent reader.
Guarantees: Computed fills do not become a successful Console run before final commit.
Non-goals: UI progress widgets, application job leases or new read-contract columns.
"""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

from psycopg.conninfo import make_conninfo
import pytest

from trader.backtest import RecordedOpenPolicy
from trader.event_store import BufferedEventStore, PostgresEventStore
from trader.event_store.evidence.postgres import PostgresGroupSink
from tests.trader.backtest.test_recorded_open_execution import run_open_case
from tests.trader.event_store.test_console_read_contract_postgres import (
    installed_console_read_contract as installed_console_read_contract,
)

pytestmark = pytest.mark.postgres


def test_console_run_success_follows_final_commit(installed_console_read_contract, postgres_settings):
    """The same view reports started with readable fills, then success only after commitment."""
    reader = installed_console_read_contract
    dsn = make_conninfo(**postgres_settings)
    entered, release = Event(), Event()

    class HeldCompletion(PostgresGroupSink):
        def commit(self, groups):
            if any(w.event_type == "__run_session_finish__" for g in groups for w in g.writes):
                entered.set()
                assert release.wait(10)
            super().commit(groups)

    store = BufferedEventStore(PostgresEventStore(dsn=dsn),
        writer_factory=lambda stream, owner: HeldCompletion(lambda: PostgresEventStore(dsn=dsn), stream, owner))
    try:
        with ThreadPoolExecutor(1) as pool:
            future = pool.submit(run_open_case, store, RecordedOpenPolicy("full_minute_delay", 2))
            try:
                assert entered.wait(5)
                run_id = reader.connection().execute(
                    "SELECT run_id FROM runs WHERE run_type='backtest' AND status='started'").fetchone()[0]
                query = "SELECT status FROM console_read.backtest_runs WHERE run_id=%s"
                assert reader.connection().execute(query, (run_id,)).fetchone() == ("started",)
                assert reader.connection().execute(
                    "SELECT raw_fill_price FROM fill_events WHERE run_id=%s", (run_id,)).fetchone() == (130,)
                assert not future.done()
            finally:
                release.set()
            result, _, _ = future.result(5)
            assert result.run_id == run_id
            assert reader.connection().execute(query, (run_id,)).fetchone() == ("success",)
    finally:
        release.set()
        store.close()
