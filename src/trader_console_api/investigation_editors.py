"""Match local, pre-provisioned code-server mounts to owned investigations."""

from collections.abc import Collection
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re


@dataclass(frozen=True)
class InvestigationEditors:
    """Bind a bounded pool of network-isolated editors for one local researcher."""

    owner: str
    scope: str
    root: Path
    slots: tuple[str, ...]

    def __post_init__(self) -> None:
        if (not self.owner.strip() or not self.scope.strip() or self.root.resolve() != self.root
                or not 1 <= len(set(self.slots)) == len(self.slots) <= 64
                or any(not re.fullmatch(r"slot_[a-z0-9_]{1,32}", key) for key in self.slots)):
            raise ValueError("Invalid local editor pool configuration.")

    def resolve(self, owner: str, conversation: str, *, reserve: bool = False) -> str | None:
        """Find a durable binding or exclusively reserve an empty mount on a human command."""
        if owner != self.owner or not re.fullmatch(r"conversation_[a-zA-Z0-9_-]+", conversation):
            return None
        import fcntl

        # The lock belongs to the host directory, outside every editor's writable mounts.
        fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX if reserve else fcntl.LOCK_SH)
            return self._resolve_locked(conversation, reserve)
        finally:
            os.close(fd)

    def _resolve_locked(self, conversation: str, reserve: bool) -> str | None:
        binding = [self.scope, self.owner, conversation]
        selected = None
        free = None
        for key in self.slots:
            directory = self.root / key
            record = directory / ".investigation.json"
            if directory.resolve() != directory or not directory.is_dir() or record.is_symlink():
                raise ValueError("Repair the local editor mount before reopening this investigation.")
            if not record.exists():
                if free is None and not any(directory.iterdir()):
                    free = key
                continue
            if json.loads(record.read_text()) == binding:
                if selected is not None:
                    raise ValueError("More than one editor claims this investigation.")
                selected = key
        if selected or not reserve or free is None:
            return selected
        record = self.root / free / ".investigation.json"
        with record.open("x") as handle:
            json.dump(binding, handle)
            handle.flush()
            os.fsync(handle.fileno())
        return free


def editor_key(conversation: str, owner: str, configured: Collection[str],
               pool: InvestigationEditors | None, *, reserve: bool = False) -> str | None:
    """Keep exact investigation mounts separate from automatically assigned mounts."""
    if conversation in configured and not conversation.startswith("slot_"):
        return conversation
    return pool.resolve(owner, conversation, reserve=reserve) if pool else None
