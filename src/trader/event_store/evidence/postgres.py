"""PostgreSQL atomic group ledger and idempotent ambiguous-commit resolution."""

from typing import Callable

from trader.operational import operational_event

from ..buffered_events import plan_buffered_event_write, write_buffered_event
from ..postgres import PostgresEventStore, psycopg
from .models import EvidenceGroup

_METADATA_OPERATIONS = {
    "__upsert_experiment__": "upsert_experiment",
    "__experiment_run_start__": "record_experiment_run_start",
    "__experiment_run_finish__": "record_experiment_run_finish",
}


class PostgresGroupSink:
    """Own a worker-created connection and commit groups under database stream ownership.

    A reconnect retains the owner identity and retries the same frozen groups. A
    different owner cannot reuse a stream. SQL errors roll back; connection errors
    receive one bounded reconnect/retry, which resolves a matching committed ledger.
    """

    def __init__(self, factory: Callable[[], PostgresEventStore], stream_id: str, owner_id: str):
        """Open the writer connection on the calling worker thread."""
        if psycopg is None:
            raise ImportError("psycopg is required for PostgreSQL evidence batching")
        psycopg.capabilities.has_pipeline(check=True)
        self._factory, self._stream_id, self._owner_id = factory, stream_id, owner_id
        self._store = factory()

    def commit(self, groups: tuple[EvidenceGroup, ...]) -> None:
        """Commit whole consecutive groups or resolve an exact retry without duplicate rows."""
        try:
            self._commit(groups)
        except (psycopg.OperationalError, psycopg.InterfaceError) as exc:
            state = exc.sqlstate
            if state is not None and not (state.startswith("08") or state in {"57P01", "57P02", "57P03"}):
                raise
            operational_event("storage.writer.retry", "Retrying frozen evidence after connection uncertainty",
                              level="WARNING", fields={"stream_id": self._stream_id, "retry_count": 1})
            self._store.close()
            self._store = self._factory()
            self._commit(groups)

    def _commit(self, groups: tuple[EvidenceGroup, ...]) -> None:
        connection = self._store.connection()
        with self._store.transaction():
            connection.execute(
                "INSERT INTO evidence_streams (stream_id, owner_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (self._stream_id, self._owner_id),
            )
            owner, committed = connection.execute(
                "SELECT owner_id, committed_sequence FROM evidence_streams WHERE stream_id = %s FOR UPDATE",
                (self._stream_id,),
            ).fetchone()
            if owner != self._owner_id:
                raise ValueError("Evidence stream already belongs to a different writer")
            # Pipeline synchronization confirms statement results, not COMMIT.
            # Keep it inside the real transaction so receipts still follow its exit.
            new_groups: dict[int, EvidenceGroup] = {}
            with self._store.pipeline_writes():
                for group in groups:
                    if group.stream_id != self._stream_id:
                        raise ValueError("Evidence stream identity mismatch")
                    if group.sequence <= committed:
                        pending = new_groups.get(group.sequence)
                        if pending is not None:
                            digest = pending.digest
                        else:
                            row = connection.execute(
                                "SELECT digest FROM evidence_groups WHERE stream_id = %s AND sequence = %s",
                                (group.stream_id, group.sequence),
                            ).fetchone()
                            digest = row[0] if row is not None else None
                        if digest != group.digest:
                            raise ValueError("Evidence group identity/content conflict")
                        continue
                    if group.sequence != committed + 1:
                        raise ValueError("Evidence group sequence gap")
                    for write in group.writes:
                        payload = write.thaw()
                        method = _METADATA_OPERATIONS.get(write.event_type)
                        if method is not None:
                            getattr(self._store, method)(**payload)
                        else:
                            write_buffered_event(self._store, plan_buffered_event_write(write.event_type, payload))
                    new_groups[group.sequence] = group
                    committed = group.sequence
                if new_groups:
                    # Keep one row per group without a bind-parameter limit per row.
                    # Local digests above validate duplicates before this deferred insert.
                    connection.execute(
                        "INSERT INTO evidence_groups (stream_id, sequence, digest, event_count) "
                        "SELECT %s, sequence, digest, event_count FROM "
                        "unnest(%s::bigint[], %s::text[], %s::integer[]) "
                        "AS batch(sequence, digest, event_count)",
                        (self._stream_id, list(new_groups),
                         [group.digest for group in new_groups.values()],
                         [len(group.writes) for group in new_groups.values()]),
                    )
                connection.execute(
                    "UPDATE evidence_streams SET committed_sequence = %s WHERE stream_id = %s",
                    (committed, self._stream_id),
                )

    def close(self) -> None:
        """Close only on the owning worker, after it has stopped committing."""
        self._store.close()
