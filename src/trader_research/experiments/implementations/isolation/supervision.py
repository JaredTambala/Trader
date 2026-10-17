"""Pinned managed-worker budgets and bounded terminal failure evidence."""

from dataclasses import asdict, dataclass
import json
from typing import Any, Mapping


@dataclass(frozen=True)
class ExecutionLimits:
    """Hard per-process memory/CPU limits and host-enforced wall/output budgets.

    Memory is virtual address space, inherited by descendants, not an aggregate
    process-tree RSS quota. Scientific libraries share this budget with Python.

    Attributes:
        request_timeout_seconds: Deadline for one initialization or callback reply.
        wall_time_seconds: Total lifetime deadline, including idle time.
        memory_bytes: Hard virtual-address-space ceiling for each worker process.
        cpu_seconds: Hard CPU-time ceiling inherited by worker descendants.
        max_output_bytes: Maximum encoded reply frame, including its newline.
        max_diagnostic_bytes: Cumulative stderr budget for the worker lifetime.
    """

    request_timeout_seconds: int = 30
    wall_time_seconds: int = 300
    memory_bytes: int = 2_147_483_648
    cpu_seconds: int = 300
    max_output_bytes: int = 8_000_000
    max_diagnostic_bytes: int = 65_536

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ExecutionLimits":
        """Reject unknown, noninteger and out-of-policy budgets before execution."""
        ranges = {"request_timeout_seconds": (1, 300), "wall_time_seconds": (1, 3600),
                  "memory_bytes": (268_435_456, 17_179_869_184), "cpu_seconds": (1, 3600),
                  "max_output_bytes": (1024, 8_000_000), "max_diagnostic_bytes": (1024, 1_048_576)}
        unknown = set(value) - set(ranges)
        if unknown:
            raise ValueError(f"Unknown managed resource_bounds: {sorted(unknown)}")
        for key, number in value.items():
            low, high = ranges[key]
            if type(number) is not int or not low <= number <= high:
                raise ValueError(f"resource_bounds.{key} must be an integer between {low} and {high}")
        return cls(**value)

    def to_dict(self) -> dict[str, int]:
        """Return all explicit defaults for canonical implementation identity."""
        return asdict(self)


@dataclass(frozen=True)
class WorkerFailure:
    """Host-owned terminal identity and bounded evidence; never a success receipt.

    Attributes:
        attempt_id: Unique worker lifetime identity, distinct from the parent run.
        code: Classified terminal cause; unknown exits remain worker_lost.
        operation: Initialization or callback operation that was interrupted.
        request_index: One-based request number; terminal attempts cannot advance.
        message: Error explanation truncated to 1,024 characters.
        diagnostics: At most 2 KiB of captured diagnostic bytes decoded as UTF-8.
        exit_code: Reaped process exit code, when available.
        status: Failed, or cancelled for an explicit host cancellation.
    """

    attempt_id: str
    code: str
    operation: str
    request_index: int
    message: str
    diagnostics: str
    exit_code: int | None
    status: str = "failed"

    def to_dict(self) -> dict[str, Any]:
        """Expose plain evidence suitable for run/cycle error retention."""
        return asdict(self)


class ManagedExecutionError(RuntimeError):
    """A terminal worker failure; retry requires a new explicitly constructed attempt."""

    def __init__(self, failure: WorkerFailure) -> None:
        """Retain the typed receipt and render bounded JSON for existing error paths."""
        self.failure = failure
        super().__init__(json.dumps(failure.to_dict(), ensure_ascii=False, separators=(",", ":")))
