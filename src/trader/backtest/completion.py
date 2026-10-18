"""Run-level durability evidence shared by result publishers and readback consumers."""

from dataclasses import asdict, dataclass
import json
from typing import Mapping

from trader.event_store import EventStore


def require_completion_boundary(store: EventStore) -> None:
    """Reject an enclosing PostgreSQL transaction that could expose uncommitted success.

    Production SQL connections use autocommit between explicit transitions. A
    caller-owned transaction cannot turn a flush or read-your-writes into a commit.
    """
    connection = store.connection()
    info = getattr(connection, "info", None)
    if info is not None and (not connection.autocommit or info.transaction_status != 0):
        raise ValueError("Completion requires an idle autocommit connection, outside an enclosing transaction")


@dataclass(frozen=True)
class BacktestCompletion:
    """Required evidence prefix, confirmed together with a successful core lifecycle.

    Attributes:
        run_id: Fresh replay identity, never a resume checkpoint.
        mode: Synchronous retention or an ordered writer stream.
        stream_id: Writer lifetime identity; absent for synchronous retention.
        after_sequence: Exclusive stream boundary captured before run start.
        required_sequence: Inclusive committed evidence boundary before final accounting.
            The successful lifecycle record is a separate, later confirmed commit.
    """

    run_id: str
    mode: str
    stream_id: str | None = None
    after_sequence: int | None = None
    required_sequence: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, str) or not self.run_id:
            raise ValueError("Completion requires a run identity")
        if self.mode == "ordered":
            if (not isinstance(self.stream_id, str) or not self.stream_id
                    or type(self.after_sequence) is not int or type(self.required_sequence) is not int
                    or not 0 <= self.after_sequence < self.required_sequence):
                raise ValueError("Completion requires a valid ordered evidence range")
        elif self.mode != "synchronous" or any(value is not None for value in (
                self.stream_id, self.after_sequence, self.required_sequence)):
            raise ValueError("Invalid completion retention mode")

    @classmethod
    def from_dict(cls, value: Mapping[str, object]) -> "BacktestCompletion":
        """Reject malformed persisted completion evidence without coercing identities."""
        if not isinstance(value, Mapping) or set(value) != set(cls.__dataclass_fields__):
            raise ValueError("Malformed backtest completion")
        return cls(**value)


def load_backtest_completion(store: EventStore, run_id: str) -> BacktestCompletion:
    """Read and verify successful lifecycle and its required committed evidence prefix.

    Queue acceptance cannot satisfy this read. Missing, failed, unbound or lagging
    records raise ValueError. Reads do not flush, repair status or execute a strategy.
    """
    require_completion_boundary(store)
    connection = store.connection()
    if connection is None:
        raise ValueError("Backtest completion requires retained SQL evidence")
    row = connection.execute(
        "SELECT status, config_snapshot FROM runs WHERE run_id=%s", (run_id,)).fetchone()
    if row is None or row[0] != "success":
        raise ValueError("Backtest has no successful committed lifecycle")
    config = json.loads(row[1]) if isinstance(row[1], str) else row[1]
    if not isinstance(config, Mapping):
        raise ValueError("Backtest has no retained completion evidence")
    completion = BacktestCompletion.from_dict(config.get("evidence_completion"))
    if completion.run_id != run_id:
        raise ValueError("Backtest completion identity mismatch")
    binding = {"mode": completion.mode, "stream_id": completion.stream_id,
               "after_sequence": completion.after_sequence}
    if config.get("evidence_binding") != binding:
        raise ValueError("Backtest completion differs from its run binding")
    if completion.mode == "ordered":
        snapshot = read_backtest_persistence(store, run_id)
        if (snapshot["status"] != "success" or snapshot["completion"] != asdict(completion)
                or snapshot["binding"] != binding):
            raise ValueError("Backtest completion changed during verification")
        watermark = snapshot["committed_sequence"]
        if watermark is None or watermark < completion.required_sequence:
            raise ValueError("Required backtest evidence is not committed")
    return completion


def require_backtest_completion(store: EventStore, run_id: str,
                               completion: BacktestCompletion | None) -> None:
    """Gate publication on an exact readback of the core's completion receipt."""
    if completion is None or load_backtest_completion(store, run_id) != completion:
        raise ValueError("Backtest result does not match committed completion evidence")


def completion_payload(completion: BacktestCompletion | None) -> dict[str, object] | None:
    """Return detached JSON-compatible evidence for lifecycle and artifact metadata."""
    return asdict(completion) if completion is not None else None


def read_backtest_persistence(store: EventStore, run_id: str) -> dict[str, object]:
    """Inspect a PostgreSQL run and durable stream prefix in one statement snapshot.

    Accepted sequences and computed counts belong to the running producer and are
    deliberately absent. A missing completion means incomplete, even if the writer
    has caught up. The prefix can include groups from other runs sharing the writer.
    This read does not flush or alter the attempt; it is suitable after interruption.
    """
    row = store.connection().execute("""
        SELECT r.status, r.config_snapshot->'evidence_binding',
               r.config_snapshot->'evidence_completion', s.committed_sequence
        FROM runs r LEFT JOIN evidence_streams s
          ON s.stream_id = r.config_snapshot->'evidence_binding'->>'stream_id'
        WHERE r.run_id = %s
        """, (run_id,)).fetchone()
    if row is None:
        raise ValueError("Backtest run not found")
    return {"run_id": run_id, "status": row[0], "binding": row[1],
            "completion": row[2], "committed_sequence": row[3]}
