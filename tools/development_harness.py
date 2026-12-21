"""Local control surface for concurrent, outcome-driven Trader development.

The harness owns local execution state only. Notion remains authoritative for
assignment, priority, dependencies, and delivery status.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from xml.etree import ElementTree

import yaml

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import notion_scope

from tests.cross_package.qualification.support.worktree_postgres import (
    WORKTREE_TEST_ENV,
    DevelopmentPostgresError,
    Worktree,
    load_database,
    manage_databases,
)


DEFAULT_MANIFEST = Path("plans/development_tracks.yaml")
DEFAULT_STATE_DIR = Path(".trader-development/state")


class HarnessError(ValueError):
    """Raised when the development manifest or local state is invalid."""


@dataclass(frozen=True)
class Check:
    """One declared validation command for a development track."""

    name: str
    command: str
    profile: str = "focused"
    requires_database: bool = False


@dataclass(frozen=True)
class WorkspaceFile:
    """A tracked template copied into an isolated worktree without overwriting."""

    source: Path
    target: Path


@dataclass(frozen=True)
class MergePlan:
    """Declared integration strategy for one independently mergeable work item."""

    mode: str
    target: str
    after: tuple[str, ...]


@dataclass(frozen=True)
class Evidence:
    """Evidence obligations a human can inspect before a merge decision."""

    required: tuple[str, ...]
    artifacts: tuple[str, ...]


@dataclass(frozen=True)
class Track:
    """A product-facing development stream with executable validation."""

    track_id: str
    capability_id: str
    title: str
    branch: str
    depends_on: tuple[str, ...]
    workspace_files: tuple[WorkspaceFile, ...]
    merge: MergePlan
    checks: tuple[Check, ...]
    evidence: Evidence
    scope_page_id: str | None = None
    ports: tuple[int, ...] = ()


@dataclass(frozen=True)
class HarnessConfig:
    """Validated repository and track configuration."""

    root: Path
    base_branch: str
    worktrees_dir: Path
    state_dir: Path
    approval_page_id: str
    state_page_id: str
    vision_page_id: str
    tracks: tuple[Track, ...]


def _string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise HarnessError(f"{field} must be a non-empty string")
    return value.strip()


def _strings(value: Any, field: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        raise HarnessError(f"{field} must be a list of non-empty strings")
    return tuple(item.strip() for item in value)


def _mapping(value: Any, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise HarnessError(f"{field} must be a mapping")
    return value


def _relative_file(value: Any, field: str) -> Path:
    path = Path(_string(value, field))
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise HarnessError(f"{field} must be a relative path inside the worktree")
    return path


def _service_ports(value: Any, used: set[int]) -> tuple[int, ...]:
    """Reserve distinct API and Console ports for both modes in the shared manifest."""
    if value is None:
        return ()
    names = ("dev_api", "dev_console", "test_api", "test_console")
    ports = _mapping(value, "ports")
    if set(ports) != set(names):
        raise HarnessError("Declare dev_api, dev_console, test_api and test_console together")
    resolved = []
    for name in names:
        port = ports[name]
        if type(port) is not int or not 1024 <= port <= 65535 or port in used:
            raise HarnessError(f"Invalid or already assigned service port for {name}")
        used.add(port)
        resolved.append(port)
    return tuple(resolved)


def _service_environment(track: Track, mode: str) -> dict[str, str]:
    if not track.ports:
        # Never route a service in an unconfigured item to the default operator API.
        return {"TRADER_CONSOLE_API_ORIGIN": "http://127.0.0.1:0"}
    api, web = track.ports[:2] if mode == "dev" else track.ports[2:]
    return {
        "UVICORN_HOST": "127.0.0.1", "UVICORN_PORT": str(api), "PORT": str(web),
        "TRADER_CONSOLE_API_ORIGIN": f"http://127.0.0.1:{api}",
        "CONSOLE_TEST_WEB_ORIGIN": f"http://127.0.0.1:{web}",
    }


def load_config(manifest: Path, root: Path | None = None) -> HarnessConfig:
    """Load and validate a development track manifest.

    Args:
        manifest: YAML manifest path, relative to the repository root unless absolute.
        root: Optional repository root used for tests and embedding.

    Returns:
        A typed configuration with validated dependencies and checks.

    Raises:
        HarnessError: If the manifest is malformed or contains a dependency cycle.
    """
    repository_root = (root or Path.cwd()).resolve()
    manifest_path = manifest if manifest.is_absolute() else repository_root / manifest
    try:
        raw = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
    except FileNotFoundError as exc:
        raise HarnessError(f"manifest not found: {manifest_path}") from exc
    document = _mapping(raw, "manifest")
    if document.get("version") != 2:
        raise HarnessError("manifest version must be 2 (Notion scope approval)")
    repository = _mapping(document.get("repository"), "repository")
    base_branch = _string(repository.get("base_branch"), "repository.base_branch")
    worktrees_dir = Path(_string(repository.get("worktrees_dir"), "repository.worktrees_dir"))
    state_dir = Path(_string(repository.get("state_dir"), "repository.state_dir"))
    if "postgres" in repository:
        raise HarnessError("Remove repository.postgres. Provision an owned shared development server.")
    try:
        approval_page_id = notion_scope.notion_id(document.get("approval_page_id"))
        state_page_id = notion_scope.notion_id(document.get("state_page_id"))
        vision_page_id = notion_scope.notion_id(document.get("vision_page_id"))
    except ValueError as exc:
        raise HarnessError("Set approval_page_id, state_page_id and vision_page_id to their owning Notion page UUIDs") from exc
    raw_tracks = document.get("tracks")
    if not isinstance(raw_tracks, list) or not raw_tracks:
        raise HarnessError("tracks must be a non-empty list")

    used_ports: set[int] = set()
    tracks: list[Track] = []
    ids: set[str] = set()
    branches: set[str] = set()
    merge_modes = {"independent", "stacked", "contract-first", "integration"}
    for index, raw_track in enumerate(raw_tracks):
        item = _mapping(raw_track, f"tracks[{index}]")
        track_id = _string(item.get("id"), f"tracks[{index}].id")
        if track_id in ids:
            raise HarnessError(f"duplicate track id: {track_id}")
        ids.add(track_id)
        branch = _string(item.get("branch"), f"{track_id}.branch")
        if branch in branches:
            raise HarnessError(f"duplicate track branch: {branch}")
        branches.add(branch)
        raw_checks = item.get("checks")
        if not isinstance(raw_checks, list) or not raw_checks:
            raise HarnessError(f"tracks[{index}].checks must be a non-empty list")
        checks_list: list[Check] = []
        for raw_check in raw_checks:
            check = _mapping(raw_check, "check")
            checks_list.append(
                Check(
                    name=_string(check.get("name"), f"{track_id}.checks.name"),
                    command=_string(check.get("command"), f"{track_id}.checks.command"),
                    profile=str(check.get("profile", "focused")),
                    requires_database=bool(check.get("requires_database", False)),
                )
            )
        checks = tuple(checks_list)
        raw_workspace_files = item.get("workspace_files", [])
        if not isinstance(raw_workspace_files, list):
            raise HarnessError(f"{track_id}.workspace_files must be a list")
        workspace_files: list[WorkspaceFile] = []
        for file_index, raw_file in enumerate(raw_workspace_files):
            file = _mapping(raw_file, f"{track_id}.workspace_files[{file_index}]")
            workspace_files.append(
                WorkspaceFile(
                    source=_relative_file(
                        file.get("source"), f"{track_id}.workspace_files[{file_index}].source"
                    ),
                    target=_relative_file(
                        file.get("target"), f"{track_id}.workspace_files[{file_index}].target"
                    ),
                )
            )
        if len({file.target for file in workspace_files}) != len(workspace_files):
            raise HarnessError(f"{track_id}.workspace_files has duplicate targets")
        raw_merge = _mapping(item.get("merge", {}), f"{track_id}.merge")
        merge_mode = _string(
            raw_merge.get("mode", "independent"), f"{track_id}.merge.mode"
        )
        if merge_mode not in merge_modes:
            raise HarnessError(
                f"{track_id}.merge.mode must be one of {sorted(merge_modes)}"
            )
        merge = MergePlan(
            mode=merge_mode,
            target=_string(raw_merge.get("target", base_branch), f"{track_id}.merge.target"),
            after=_strings(raw_merge.get("after", []), f"{track_id}.merge.after"),
        )
        raw_evidence = _mapping(item.get("evidence"), f"{track_id}.evidence")
        try:
            page_id = notion_scope.notion_id(item["scope_page_id"]) if "scope_page_id" in item else None
        except ValueError as exc:
            raise HarnessError(f"Invalid {track_id}.scope_page_id UUID") from exc
        tracks.append(
            Track(
                track_id=track_id,
                capability_id=_string(
                    item.get("capability_id", track_id), f"{track_id}.capability_id"
                ),
                title=_string(item.get("title"), f"{track_id}.title"),
                branch=branch,
                scope_page_id=page_id,
                ports=_service_ports(item.get("ports"), used_ports),
                depends_on=_strings(item.get("depends_on", []), f"{track_id}.depends_on"),
                workspace_files=tuple(workspace_files),
                merge=merge,
                checks=checks,
                evidence=Evidence(
                    required=_strings(raw_evidence.get("required"), f"{track_id}.evidence.required"),
                    artifacts=_strings(raw_evidence.get("artifacts", []), f"{track_id}.evidence.artifacts"),
                ),
            )
        )
    track_ids = {track.track_id for track in tracks}
    for track in tracks:
        missing = set(track.depends_on) - track_ids
        if missing:
            raise HarnessError(f"{track.track_id} depends on unknown tracks: {sorted(missing)}")
        missing_merge_after = set(track.merge.after) - track_ids
        if missing_merge_after:
            raise HarnessError(
                f"{track.track_id} merge plan references unknown tracks: "
                f"{sorted(missing_merge_after)}"
            )
    _assert_acyclic(tracks)
    return HarnessConfig(
        root=repository_root,
        base_branch=base_branch,
        worktrees_dir=repository_root / worktrees_dir,
        state_dir=repository_root / state_dir,
        approval_page_id=approval_page_id,
        state_page_id=state_page_id,
        vision_page_id=vision_page_id,
        tracks=tuple(tracks),
    )


def _assert_acyclic(tracks: list[Track]) -> None:
    dependencies = {track.track_id: set(track.depends_on) for track in tracks}
    resolved: set[str] = set()
    while dependencies:
        ready = {track_id for track_id, deps in dependencies.items() if not deps - resolved}
        if not ready:
            raise HarnessError("track dependencies contain a cycle")
        resolved.update(ready)
        for track_id in ready:
            dependencies.pop(track_id)


def _git(root: Path, *args: str, cwd: Path | None = None) -> str:
    completed = subprocess.run(
        ["git", *args],
        cwd=cwd or root,
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode:
        detail = completed.stderr.strip() or completed.stdout.strip()
        raise HarnessError(f"git {' '.join(args)} failed: {detail}")
    return completed.stdout.strip()


def install_main_guard(root: Path) -> Path:
    """Install or verify the reviewed guard in the clone's shared Git hooks.

    Args:
        root: Checkout or linked worktree to protect.

    Returns:
        Path of the executable hook shared by this clone's worktrees.

    Raises:
        HarnessError: Git uses custom hooks, an existing hook differs, or
            the shared hook cannot be installed.
    """
    custom = subprocess.run(["git", "config", "--get", "core.hooksPath"], cwd=root, capture_output=True)
    if custom.returncode != 1:
        raise HarnessError("Review core.hooksPath before installing the main guard. No hooks changed.")
    hooks = (root / _git(root, "rev-parse", "--git-common-dir")).resolve() / "hooks"
    target = hooks / "prepare-commit-msg"
    try:
        content = Path(__file__).with_name(target.name).read_text(encoding="utf-8").encode()
        if hooks.is_symlink():
            raise HarnessError(f"Review the shared hooks directory link {hooks}. No hooks changed.")
        hooks.mkdir(exist_ok=True)
        if target.is_symlink() or target.exists():
            if (
                not target.is_symlink()
                and target.is_file()
                and os.access(target, os.X_OK)
                and target.read_bytes() == content
            ):
                return target
            raise HarnessError(f"Review existing hook {target}. No hooks changed.")
        with TemporaryDirectory(dir=hooks) as directory:
            staged = Path(directory) / target.name
            staged.write_bytes(content)
            staged.chmod(0o755)
            # Publish a complete executable without overwriting a concurrent install.
            os.link(staged, target)
    except OSError as exc:
        raise HarnessError(f"Cannot install the main guard at {target}: {exc}") from exc
    return target


def _track(config: HarnessConfig, track_id: str) -> Track:
    for track in config.tracks:
        if track.track_id == track_id:
            return track
    raise HarnessError(f"unknown track: {track_id}")


def _worktree(config: HarnessConfig, track: Track) -> Path:
    return config.worktrees_dir / track.track_id


def _state_path(config: HarnessConfig, track: Track) -> Path:
    return config.state_dir / f"{track.track_id}.json"


def _item_pages(config: HarnessConfig, track: Track) -> dict[str, str]:
    tracks = _source_tracks(config, track) if track.merge.mode == "integration" else (track,)
    pages = {}
    for item in tracks:
        if not item.scope_page_id:
            raise HarnessError(f"Declare the owning Notion work item UUID as {item.track_id}.scope_page_id")
        pages[item.track_id] = item.scope_page_id
    if config.approval_page_id in {config.vision_page_id, config.state_page_id, *pages.values()}:
        raise HarnessError("Keep the decision on a separate Notion page from its reviewed sources")
    return pages


def scope_template(config: HarnessConfig, track_id: str) -> dict[str, Any]:
    """Prepare source fingerprints for human inspection without recording an approval."""
    track = _track(config, track_id)
    items = _item_pages(config, track)
    scope = [*track.merge.after, track_id] if track.merge.mode == "integration" else [track_id]
    return {
        "decision": "proposed",
        "scope": scope,
        "reviewed_on": datetime.now(UTC).date().isoformat(),
        "authority": "",
        **notion_scope.state_revision(config.state_page_id),
        "sources": notion_scope.source_pins(config.vision_page_id, items),
    }


def inspect_scope(config: HarnessConfig, track_id: str, block_id: str) -> notion_scope.ScopeDecision:
    """Read the authoritative decision on the configured page for this exact scope."""
    track = _track(config, track_id)
    sources = track.merge.after if track.merge.mode == "integration" else ()
    try:
        reviewer = notion_scope.notion_id(_git(config.root, "config", "--local", "--get", "trader.scopeReviewer"))
    except ValueError as exc:
        raise HarnessError("Configure trader.scopeReviewer in this clone with the trusted human Notion UUID") from exc
    try:
        return notion_scope.read_decision(
            config.approval_page_id, block_id, (*sources, track_id), config.state_page_id, reviewer,
            config.vision_page_id, _item_pages(config, track),
        )
    except notion_scope.ScopeError as exc:
        raise HarnessError(str(exc)) from exc


def record_scope(config: HarnessConfig, track_id: str, block_id: str, digest: str) -> None:
    """Pin a human-reviewed decision and invalidate previous candidate authorization."""
    track = _track(config, track_id)
    with _exclusive(config, track_id):
        _ensure_writable(config, track)
        decision = inspect_scope(config, track_id, block_id)
        if decision.sha256 != digest:
            raise HarnessError("Notion scope decision differs from the reviewed SHA-256")
        state = _read_state(config, track)
        state["scope_review"] = decision.receipt()
        landing = state.get("landing", {})
        landing.pop("approval", None)
        landing.pop("scope", None)
        _write_state(config, track, state)


def _verified_scope(config: HarnessConfig, track: Track, state: dict[str, Any]) -> dict[str, str] | None:
    # Routine develop work uses the recorded review and exact landing decision.
    # Always recheck a pinned Notion decision, and require one for releases.
    if config.base_branch == track.merge.target == "develop" and "scope_review" not in state:
        return None
    receipt = state.get("scope_review")
    if not isinstance(receipt, dict) or not receipt.get("block_id"):
        raise HarnessError(f"Review the Notion scope decision for {track.track_id}")
    current = inspect_scope(config, track.track_id, receipt["block_id"]).receipt()
    if current != receipt:
        raise HarnessError("Notion scope approval changed since human review")
    return current


def _registered_tree(config: HarnessConfig, track: Track) -> Worktree:
    path = _worktree(config, track)
    if not path.is_dir() or path.resolve() != path:
        raise HarnessError("Start the declared linked worktree before selecting an environment")
    tree = Worktree.inspect(track.track_id, path)
    common = Path(_git(config.root, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    if (tree.branch != track.branch or Path(tree.path) != path
            or Path(tree.git_dir).parent != common / "worktrees"):
        raise HarnessError("The worktree does not match the registered item, branch and repository")
    return tree


def _database_state(config: HarnessConfig, track: Track) -> dict[str, str]:
    if not _worktree(config, track).is_dir():
        return {}
    tree = _registered_tree(config, track)
    return {mode: tree.name(mode) for mode in ("dev", "test") if tree.receipt(mode).is_file()}


def test_environment(config: HarnessConfig, track_id: str) -> dict[str, str]:
    """Verify both live identities and return their names without credentials."""
    tree = _registered_tree(config, _track(config, track_id))
    return {mode: load_database(tree, mode).name for mode in ("dev", "test")}


def _environment(
    config: HarnessConfig, track_id: str, mode: str, database: bool, *, landed: bool = False,
) -> dict[str, str]:
    tree = _registered_tree(config, _track(config, track_id))
    root = config.root if landed else Path(tree.path)
    # Never inherit database URLs, PG*, BASH_ENV, credentials, or another
    # checkout's Python imports. Share a prebuilt uv environment only read-only.
    env = {k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL", "TERM") if k in os.environ}
    if os.environ.get("UV_NO_SYNC") == "1" and os.environ.get("UV_PROJECT_ENVIRONMENT"):
        env.update(UV_NO_SYNC="1", UV_PROJECT_ENVIRONMENT=os.environ["UV_PROJECT_ENVIRONMENT"])
    env.update(_service_environment(_track(config, track_id), mode))
    env.update(TRADER_DEV_TRACK_ID=track_id, PYTHONPATH=f"{root / 'src'}:{root}",
               PYTHONNOUSERSITE="1", TZ="UTC")
    for key, leaf in (("HOME", "home"), ("TMPDIR", "tmp"), ("TRADER_DEV_OUTPUT_DIR", "outputs")):
        location = config.state_dir / "runtime" / tree.name(mode) / leaf
        if location.resolve() != location:
            raise HarnessError("Worktree runtime directories must not be symlinks")
        location.mkdir(mode=0o700, parents=True, exist_ok=True)
        env[key] = str(location)
    if database:
        db = load_database(tree, mode)
        env.update(PG_HOST="127.0.0.1", PG_PORT=str(db.port), PG_DB=db.name, PG_USER=db.name,
                   PG_PASSWORD=db.password, PGHOST="127.0.0.1", PGPORT=str(db.port), PGDATABASE=db.name,
                   PGUSER=db.name, PGPASSWORD=db.password,
                   TRADER_CONSOLE_SCOPE_ID=db.name, TRADER_CONSOLE_SCOPE_ENVIRONMENT="synthetic_demo",
                   TRADER_CONSOLE_DATABASE_URL=f"postgresql://{db.name}:{db.password}@127.0.0.1:{db.port}/{db.name}")
        if mode == "test":
            env[WORKTREE_TEST_ENV] = str(tree.receipt("test"))
    return env


def check_environment(config: HarnessConfig, track_id: str, *, requires_database: bool) -> dict[str, str]:
    """Scope a check to the item's source, scratch space and optional test login."""
    return _environment(config, track_id, "test", requires_database)


def development_environment(config: HarnessConfig, track_id: str) -> dict[str, str]:
    """Give local services the dev login only. Do not store or print the result."""
    return _environment(config, track_id, "dev", True)


def redact_output(output: str, environment: dict[str, str]) -> str:
    """Remove the selected login credential before truncating or retaining output."""
    password = environment.get("PG_PASSWORD")
    return output.replace(password, "[redacted]") if password else output


def _read_state(config: HarnessConfig, track: Track) -> dict[str, Any]:
    path = _state_path(config, track)
    if not path.exists():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HarnessError(f"invalid state file: {path}") from exc
    return value if isinstance(value, dict) else {}


def prepare_track(config: HarnessConfig, track_id: str) -> list[str]:
    """Copy declared tracked templates into a worktree without replacing local files."""
    track = _track(config, track_id)
    path = _worktree(config, track)
    if not path.is_dir():
        raise HarnessError(f"start the track before preparing it: {path}")
    worktree_root = path.resolve()
    created: list[str] = []
    for workspace_file in track.workspace_files:
        source = path / workspace_file.source
        target = path / workspace_file.target
        if not source.resolve().is_relative_to(worktree_root) or source.is_symlink():
            raise HarnessError(f"workspace template escapes the worktree: {source}")
        if not target.parent.resolve().is_relative_to(worktree_root) or target.is_symlink():
            raise HarnessError(f"workspace file target escapes the worktree: {target}")
        if not source.is_file():
            raise HarnessError(f"workspace template is missing: {source}")
        _git(config.root, "ls-files", "--error-unmatch", "--", str(workspace_file.source), cwd=path)
        if target.exists():
            if not target.is_file():
                raise HarnessError(f"workspace file target is not a file: {target}")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        created.append(str(workspace_file.target))
    return created


def start_track(config: HarnessConfig, track_id: str) -> Path:
    """Create an isolated worktree and branch for a registered track."""
    track = _track(config, track_id)
    path = _worktree(config, track)
    if path.exists():
        raise HarnessError(f"worktree already exists: {path}")
    config.worktrees_dir.mkdir(parents=True, exist_ok=True)
    _git(config.root, "worktree", "add", "-b", track.branch, str(path), config.base_branch)
    prepare_track(config, track_id)
    return path


def _write_state(config: HarnessConfig, track: Track, state: dict[str, Any]) -> None:
    config.state_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=config.state_dir) as directory:
        staged = Path(directory) / "state.json"
        staged.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        staged.replace(_state_path(config, track))


def _fingerprint(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, default=str, sort_keys=True).encode()).hexdigest()


@contextmanager
def _exclusive(config: HarnessConfig, *names: str) -> Iterator[None]:
    """Serialize operations on the same item even across local manifests."""
    common = Path(_git(config.root, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    with ExitStack() as stack:
        for name in sorted(set(names)):
            lock = common / f"trader-{_fingerprint(name)}.lock"
            try:
                lock.mkdir()
            except FileExistsError as exc:
                raise HarnessError(f"{name} is busy. Check for an active owner before removing {lock}") from exc
            stack.callback(lock.rmdir)
        yield


def _clean_head(config: HarnessConfig, branch: str, path: Path) -> str:
    """Resolve a clean, settled checkout belonging to the expected repository."""
    if not path.is_dir() or path.resolve() != path:
        raise HarnessError(f"Expected checkout at {path}")
    if Path(_git(path, "rev-parse", "--show-toplevel")) != path:
        raise HarnessError(f"Not a checkout: {path}")
    common = ("rev-parse", "--path-format=absolute", "--git-common-dir")
    if _git(path, *common) != _git(config.root, *common):
        raise HarnessError(f"Different repository at {path}")
    if _git(path, "symbolic-ref", "HEAD") != f"refs/heads/{branch}":
        raise HarnessError(f"Expected {branch} at {path}")
    if _git(path, "status", "--porcelain", "--untracked-files=all"):
        raise HarnessError(f"{branch} is dirty. Commit or preserve pending work first.")
    git_dir = Path(_git(path, "rev-parse", "--absolute-git-dir"))
    pending = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply", "sequencer")
    if any((git_dir / entry).exists() for entry in pending):
        raise HarnessError(f"{branch} has an unfinished Git operation")
    return _git(path, "rev-parse", "HEAD")


def _item_commit(config: HarnessConfig, track: Track) -> str:
    return _clean_head(config, track.branch, _worktree(config, track))


def _passed(checks: tuple[Check, ...], results: list[dict[str, Any]]) -> bool:
    """Every declared command must have a matching success, including duplicates."""
    if len(checks) != len(results) or any(row.get("returncode") != 0 for row in results):
        return False
    expected = sorted(_fingerprint(asdict(c)) for c in checks)
    actual = sorted(_fingerprint({key: row.get(key) for key in asdict(checks[0])}) for row in results)
    return actual == expected


def _item_passed(track: Track, commit: str, state: dict[str, Any]) -> bool:
    return (
        state.get("commit") == commit
        and state.get("plan") == _fingerprint(asdict(track))
        and _passed(track.checks, state.get("checks", []))
    )


def _run_with_evidence(check: Check, path: Path, environment: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """Require actual pytest cases in database and journey checks, even under double quiet."""
    require_cases = (check.requires_database or check.profile == "journey") and re.search(r"\bpytest\b", check.command)
    with TemporaryDirectory() as directory:
        report = Path(directory) / "cases.xml"
        if require_cases:
            environment["PYTEST_ADDOPTS"] = f"--junitxml={report}"
        completed = subprocess.run(
            ["bash", "-eu", "-o", "pipefail", "-c", check.command], cwd=path,
            check=False, capture_output=True, text=True, env=environment,
        )
        if require_cases and completed.returncode == 0:
            try:
                root = ElementTree.parse(report).getroot()
                successful = root.find(".//testcase") is not None and all(
                    root.find(f".//{tag}") is None for tag in ("skipped", "failure", "error")
                )
            except (OSError, ElementTree.ParseError):
                successful = False
            if not successful:
                completed.returncode = 1
                completed.stderr += "\nRequired pytest evidence missing, skipped or unsuccessful."
    return completed


def _execute_checks(
    config: HarnessConfig, track_id: str, selected: tuple[Check, ...], *, landed: bool = False,
) -> list[dict[str, Any]]:
    track = _track(config, track_id)
    results: list[dict[str, Any]] = []
    for check in selected:
        # A test database belongs only to its registered worktree. Verification
        # pins that worktree and the target to the same commit before and after.
        on_target = landed and not check.requires_database
        path = config.root if on_target else _worktree(config, track)
        missing = [str(f.target) for f in track.workspace_files if not (path / f.target).is_file()]
        if missing:
            raise HarnessError(f"prepare {track_id} before running checks; missing workspace files: {missing}")
        command_environment = _environment(config, track_id, "test", check.requires_database, landed=on_target)
        completed = _run_with_evidence(check, path, command_environment)
        results.append(
            {
                "name": check.name,
                "command": check.command,
                "profile": check.profile,
                "requires_database": check.requires_database,
                "returncode": completed.returncode,
                "stdout": redact_output(completed.stdout, command_environment)[-4000:],
                "stderr": redact_output(completed.stderr, command_environment)[-4000:],
            }
        )
    return results


def run_checks(config: HarnessConfig, track_id: str, profile: str) -> dict[str, Any]:
    """Replace one profile's evidence on a clean revision and invalidate prior approval."""
    track = _track(config, track_id)
    selected = tuple(check for check in track.checks if check.profile == profile)
    if not selected:
        raise HarnessError(f"{track_id} has no checks for profile {profile!r}")
    with _exclusive(config, track_id):
        _ensure_writable(config, track)
        state = _read_state(config, track)
        commit = _item_commit(config, track)
        plan = _fingerprint(asdict(track))
        previous = state.get("checks", []) if (state.get("commit"), state.get("plan")) == (commit, plan) else []
        retained = [row for row in previous if row.get("profile") != profile]
        state.update(track_id=track_id, commit=commit, plan=plan, checks=retained)
        state.pop("landing", None)
        if state.get("human_review", {}).get("decision") == "merge":
            state.pop("human_review")
        # An interrupted rerun must not leave the last green verdict in force.
        _write_state(config, track, state)
        results = _execute_checks(config, track_id, selected)
        if _item_commit(config, track) != commit:
            raise HarnessError(f"{track_id} changed during checks")
        state.update(checked_at=datetime.now(UTC).isoformat(), checks=retained + results)
        _write_state(config, track, state)
        return state


def record_review(config: HarnessConfig, track_id: str, decision: str, notes: str) -> None:
    """Bind an item review to its commit. This cannot approve a landing."""
    if decision not in {"continue", "merge", "pause", "redirect"}:
        raise HarnessError(f"Unknown review decision {decision}")
    track = _track(config, track_id)
    with _exclusive(config, track_id):
        _ensure_writable(config, track)
        state = _read_state(config, track)
        commit = _item_commit(config, track)
        if decision == "merge" and not _item_passed(track, commit, state):
            raise HarnessError(f"All declared profiles must pass for {track_id} on {commit}")
        state["human_review"] = {
            "decision": decision, "commit": commit, "notes": notes,
            "recorded_at": datetime.now(UTC).isoformat(),
        }
        state.get("landing", {}).pop("approval", None)
        _write_state(config, track, state)


def _item_phase(config: HarnessConfig, track: Track, state: dict[str, Any]) -> str:
    try:
        commit = _item_commit(config, track)
    except HarnessError:
        return "invalid-worktree"
    if track.merge.mode == "integration":
        return _landing_phase(config, track, state)
    review = state.get("human_review", {})
    if review.get("decision") in {"pause", "redirect"}:
        return "paused" if review["decision"] == "pause" else "redirected"
    if state.get("commit") == commit and any(row.get("returncode") != 0 for row in state.get("checks", [])):
        return "blocked-by-check"
    if not _item_passed(track, commit, state):
        return "needs-check"
    if review.get("decision") == "merge" and review.get("commit") == commit:
        try:
            _verified_scope(config, track, state)
        except HarnessError:
            return "needs-review"
        return "ready-for-integration"
    return "needs-review"


def _source_tracks(config: HarnessConfig, candidate: Track) -> tuple[Track, ...]:
    order = candidate.merge.after
    target = candidate.merge.target
    if candidate.merge.mode != "integration" or target not in ("develop", "main") or target != config.base_branch:
        raise HarnessError("Declare an integration track matching the develop or main base branch")
    if not order or len(set(order)) != len(order) or candidate.track_id in order:
        raise HarnessError("Declare distinct ordered source tracks in merge.after")
    if not set(candidate.depends_on).issubset(order):
        raise HarnessError("Include all candidate dependencies in merge.after")
    sources = tuple(_track(config, name) for name in order)
    for i, track in enumerate(sources):
        if track.merge.target not in (target, candidate.branch):
            raise HarnessError(f"{track.track_id} targets a different integration")
        if not set(track.depends_on + track.merge.after).issubset(order[:i]):
            raise HarnessError(f"Include dependencies before {track.track_id} in merge.after")
    required = "journey" if target == "main" else "focused"
    if not any(check.profile == required for check in candidate.checks):
        raise HarnessError(f"Declare a combined {required} check on the integration track")
    return sources


def _landing_inputs(config: HarnessConfig, candidate: Track) -> dict[str, Any]:
    sources = _source_tracks(config, candidate)
    base = _clean_head(config, config.base_branch, config.root)
    head = _item_commit(config, candidate)
    _git(config.root, "merge-base", "--is-ancestor", base, head)
    history = _git(config.root, "rev-list", "--first-parent", "--reverse", f"{base}..{head}").splitlines()
    previous = -1
    pins = []
    for track in sources:
        commit = _item_commit(config, track)
        state = _read_state(config, track)
        if not _item_passed(track, commit, state):
            raise HarnessError(f"Run every required profile for {track.track_id} on {commit}")
        if state.get("human_review", {}).get("decision") in {"pause", "redirect"}:
            raise HarnessError(f"Resolve the pending decision on {track.track_id}")
        _git(config.root, "merge-base", "--is-ancestor", base, commit)
        _git(config.root, "merge-base", "--is-ancestor", commit, head)
        descendants = set(_git(config.root, "rev-list", "--ancestry-path", f"{commit}..{head}").splitlines())
        included = next((i for i, sha in enumerate(history) if sha == commit or sha in descendants), -1)
        if commit == base or included <= previous:
            raise HarnessError(f"Merge {track.track_id} separately in the declared order")
        previous = included
        pins.append({"track": track.track_id, "commit": commit, "evidence": _fingerprint(state)})
    return {
        "target": config.base_branch, "base": base, "candidate": head,
        "sources": pins, "plan": _fingerprint(asdict(config)),
    }


def _combined_passed(config: HarnessConfig, candidate: Track, landing: dict[str, Any]) -> bool:
    results = landing.get("results", {})
    return all(
        _passed(track.checks, results.get(track.track_id, []))
        for track in (*_source_tracks(config, candidate), candidate)
    )


def landing_check(config: HarnessConfig, track_id: str) -> dict[str, Any]:
    """Re-run every source check and the candidate's own checks on the combined revision."""
    candidate = _track(config, track_id)
    with _exclusive(config, track_id, *candidate.merge.after):
        _ensure_writable(config, candidate)
        state = _read_state(config, candidate)
        state.pop("landing", None)
        _write_state(config, candidate, state)
        inputs = _landing_inputs(config, candidate)
        results = {}
        for track in (*_source_tracks(config, candidate), candidate):
            results[track.track_id] = _execute_checks(config, candidate.track_id, track.checks)
            if _item_commit(config, candidate) != inputs["candidate"]:
                raise HarnessError("Integration revision changed during checks")
        if _landing_inputs(config, candidate) != inputs:
            raise HarnessError("Landing inputs changed during checks")
        landing = {"inputs": inputs, "checked_at": datetime.now(UTC).isoformat(), "results": results}
        state["landing"] = landing
        _write_state(config, candidate, state)
        return landing


def _validated_landing(config: HarnessConfig, track: Track, commit: str, state: dict[str, Any]) -> dict[str, Any]:
    inputs = _landing_inputs(config, track)
    landing = state.get("landing", {})
    if commit != inputs["candidate"] or landing.get("inputs") != inputs:
        raise HarnessError("Stale landing. Check the exact candidate, base, sources and manifest again.")
    if not _combined_passed(config, track, landing):
        raise HarnessError("Combined checks are incomplete or failed")
    if config.base_branch == "main" and not any(check.profile == "ci" for check in track.checks):
        raise HarnessError("Declare and pass the candidate CI profile before approval")
    if state.get("human_review", {}).get("decision") in {"pause", "redirect"}:
        raise HarnessError("Resolve the pending candidate decision")
    scope = _verified_scope(config, track, state)
    if "scope" in landing and scope != landing["scope"]:
        raise HarnessError("Candidate scope differs from the approved landing")
    return landing


def _receipt(landing: dict[str, Any]) -> str:
    return _fingerprint([landing["inputs"], landing["checked_at"], landing["results"], landing.get("scope")])


def approve_landing(config: HarnessConfig, track_id: str, commit: str, notes: str) -> dict[str, Any]:
    """Record the operator's approval of a fully tested, explicitly named candidate."""
    track = _track(config, track_id)
    with _exclusive(config, track_id, *track.merge.after):
        state = _read_state(config, track)
        landing = _validated_landing(config, track, commit, state)
        landing["scope"] = state.get("scope_review")
        approval = {
            "target": config.base_branch, "base": landing["inputs"]["base"],
            "commit": commit, "receipt": _receipt(landing), "notes": _string(notes, "approval reference"),
            "recorded_at": datetime.now(UTC).isoformat(),
        }
        landing["approval"] = approval
        _write_state(config, track, state)
        return approval


def _hold_path(config: HarnessConfig) -> Path:
    common = Path(_git(config.root, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    return common / "trader-pending-landing.json"


def land(config: HarnessConfig, track_id: str, commit: str) -> None:
    """Fast-forward the approved target. Both targets share one pending delivery hold."""
    track = _track(config, track_id)
    target = config.base_branch
    with _exclusive(config, "landing", target, track_id, *track.merge.after):
        hold = _hold_path(config)
        if hold.exists():
            raise HarnessError(f"Verify the previous landing before continuing. See {hold}")
        state = _read_state(config, track)
        landing = _validated_landing(config, track, commit, state)
        receipt = _receipt(landing)
        if landing.get("approval", {}).get("receipt") != receipt:
            raise HarnessError("Exact landing requires human approval")
        pending = {"track": track_id, "target": target, "commit": commit, "receipt": receipt}
        # An interruption after advancing the branch must leave the hold in place.
        hold.write_text(json.dumps(pending), encoding="utf-8")
        try:
            if _clean_head(config, target, config.root) != landing["inputs"]["base"]:
                raise HarnessError(f"{target} advanced before landing")
            _git(config.root, "merge", "--ff-only", "--no-overwrite-ignore", commit)
        except HarnessError:
            if _clean_head(config, target, config.root) == landing["inputs"]["base"]:
                hold.unlink()
            raise
        if _clean_head(config, target, config.root) != commit:
            raise HarnessError(f"Unexpected revision after integration. Inspect {target} before recovery.")


def verify_landing(config: HarnessConfig, track_id: str, commit: str) -> None:
    """Verify the target checkout and retain failed attempts across recovery."""
    track = _track(config, track_id)
    target = config.base_branch
    with _exclusive(config, "landing", target, track_id):
        state = _read_state(config, track)
        landing = state.get("landing", {})
        hold = _hold_path(config)
        if not hold.is_file() or not landing or landing["inputs"]["plan"] != _fingerprint(asdict(config)):
            raise HarnessError("No matching landing to verify")
        expected = {"track": track_id, "target": target, "commit": commit, "receipt": _receipt(landing)}
        if json.loads(hold.read_text(encoding="utf-8")) != expected:
            raise HarnessError("Pending landing differs from the requested candidate")
        if _clean_head(config, target, config.root) != commit or _item_commit(config, track) != commit:
            raise HarnessError(f"Local {target} and the integration worktree must match the approved commit")
        profiles = {"journey"} if target == "main" else {"focused", "journey"}
        checks = tuple(c for c in track.checks if c.profile in profiles)
        results = _execute_checks(config, track_id, checks, landed=True)
        landing.setdefault("verification", []).append({"at": datetime.now(UTC).isoformat(), "results": results})
        _write_state(config, track, state)
        if not _passed(checks, results):
            raise HarnessError("Post-landing verification failed. Further landings paused.")
        if _clean_head(config, target, config.root) != commit or _item_commit(config, track) != commit:
            raise HarnessError("Commit changed during verification")
        hold.unlink()


def _ensure_writable(config: HarnessConfig, track: Track) -> None:
    hold = _hold_path(config)
    if hold.exists() and json.loads(hold.read_text(encoding="utf-8"))["track"] == track.track_id:
        raise HarnessError("Run landing-verify before replacing the integration evidence")


def _landing_phase(config: HarnessConfig, track: Track, state: dict[str, Any]) -> str:
    if _hold_path(config).exists():
        return "landing-on-hold"
    if state.get("landing", {}).get("verification"):
        return "landing-recorded"
    try:
        commit = _item_commit(config, track)
        landing = _validated_landing(config, track, commit, state)
    except HarnessError as exc:
        return f"blocked: {exc}"
    if landing.get("approval", {}).get("receipt") != _receipt(landing):
        return "needs-landing-approval"
    return "ready-to-land"


def track_status(config: HarnessConfig, track: Track) -> dict[str, Any]:
    """Return local execution and evidence status for one track."""
    path = _worktree(config, track)
    state = _read_state(config, track)
    phase = _item_phase(config, track, state) if path.is_dir() else "planned"
    return {
        "id": track.track_id,
        "capability_id": track.capability_id,
        "title": track.title,
        "phase": phase,
        "worktree": str(path),
        "branch": track.branch,
        "workspace_files": [str(item.target) for item in track.workspace_files],
        "merge": {
            "mode": track.merge.mode,
            "target": track.merge.target,
            "after": list(track.merge.after),
        },
        "evidence": list(track.evidence.required),
        "artifacts": list(track.evidence.artifacts),
        "test_database": _database_state(config, track),
        "state": state,
    }


def render_report(config: HarnessConfig) -> str:
    """Render a concise report for human review across all tracks."""
    lines = ["# Trader development report", ""]
    for track in config.tracks:
        status = track_status(config, track)
        lines.extend(
            [
                f"## {track.title} (`{track.track_id}`)",
                f"- Phase: **{status['phase']}**; capability `{track.capability_id}`; branch `{track.branch}`; worktree `{status['worktree']}`",
                f"- Merge strategy: `{track.merge.mode}` into `{track.merge.target}` after `{', '.join(track.merge.after) or 'none'}`",
                f"- Evidence to inspect: {'; '.join(track.evidence.required)}",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("install-main-guard")
    subparsers.add_parser("validate")
    subparsers.add_parser("inspect-state", help="Read the current Notion capability baseline revision")
    start = subparsers.add_parser("start")
    start.add_argument("track")
    prepare = subparsers.add_parser("prepare")
    prepare.add_argument("track")
    check = subparsers.add_parser("check")
    check.add_argument("track")
    check.add_argument("--profile", default="focused")
    provision = subparsers.add_parser("provision-db")
    provision.add_argument("track")
    provision.add_argument("--server", type=Path, required=True)
    provision.add_argument("--reset", action="store_true", help="Recreate only the disposable test database.")
    retire = subparsers.add_parser("retire-db")
    retire.add_argument("track")
    retire.add_argument("--server", type=Path, required=True)
    retire.add_argument("--discard-dev", action="store_true", required=True)
    dev = subparsers.add_parser("run-dev")
    dev.add_argument("track")
    dev.add_argument("program", nargs=argparse.REMAINDER)
    environment = subparsers.add_parser("test-env")
    environment.add_argument("track")
    review = subparsers.add_parser("review")
    review.add_argument("track")
    review.add_argument("decision", choices=("continue", "merge", "pause", "redirect"))
    review.add_argument("--notes", default="")
    for name in ("landing-check", "landing-approve", "land", "landing-verify"):
        action = subparsers.add_parser(name)
        action.add_argument("track")
        if name != "landing-check":
            action.add_argument("--commit", required=True)
        if name == "landing-approve":
            action.add_argument("--notes", required=True)
    template = subparsers.add_parser("scope-template", help="Prepare Notion source fingerprints for human review")
    template.add_argument("track")
    for name in ("inspect-scope", "review-scope"):
        action = subparsers.add_parser(name, help="Read the exact human decision from Notion")
        action.add_argument("track")
        action.add_argument("--block-id", required=True)
        if name == "review-scope":
            action.add_argument("--sha256", required=True)
    status = subparsers.add_parser("status")
    status.add_argument("--json", action="store_true")
    report = subparsers.add_parser("report")
    report.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the development harness CLI."""
    args = _parser().parse_args(argv)
    try:
        if args.command == "install-main-guard":
            print(install_main_guard(Path.cwd()))
            return 0
        config = load_config(args.manifest)
        if args.command == "validate":
            print(f"valid: {len(config.tracks)} tracks")
        elif args.command == "start":
            print(start_track(config, args.track))
        elif args.command == "prepare":
            print(json.dumps({"created": prepare_track(config, args.track)}, indent=2))
        elif args.command == "check":
            state = run_checks(config, args.track, args.profile)
            print(json.dumps(state, indent=2))
            return 0 if all(item["returncode"] == 0 for item in state["checks"]) else 1
        elif args.command in ("provision-db", "retire-db"):
            tree = _registered_tree(config, _track(config, args.track))
            action = "retire" if args.command == "retire-db" else ("reset" if args.reset else "provision")
            with _exclusive(config, args.track):
                manage_databases(tree, args.server.absolute(), action)
            print(json.dumps(_database_state(config, _track(config, args.track)), indent=2))
        elif args.command == "run-dev":
            if not args.program:
                raise HarnessError("Specify the local service command to run")
            if not _track(config, args.track).ports:
                raise HarnessError("Declare service ports before running development services")
            environment = development_environment(config, args.track)
            return subprocess.run(args.program, cwd=_worktree(config, _track(config, args.track)),
                                  env=environment, check=False).returncode
        elif args.command == "test-env":
            print(json.dumps(test_environment(config, args.track), indent=2))
        elif args.command == "review":
            record_review(config, args.track, args.decision, args.notes)
            print(f"recorded {args.decision} for {args.track}")
        elif args.command == "landing-check":
            landing = landing_check(config, args.track)
            print(json.dumps(landing, indent=2))
            return 0 if _combined_passed(config, _track(config, args.track), landing) else 1
        elif args.command == "landing-approve":
            print(json.dumps(approve_landing(config, args.track, args.commit, args.notes), indent=2))
        elif args.command == "land":
            land(config, args.track, args.commit)
            print(f"Advanced local {config.base_branch} to {args.commit}. Run landing-verify before further integrations.")
        elif args.command == "landing-verify":
            verify_landing(config, args.track, args.commit)
            print(f"Verified {args.commit} on local {config.base_branch}. No push was performed.")
        elif args.command == "scope-template":
            print(json.dumps(scope_template(config, args.track), indent=2))
        elif args.command == "inspect-state":
            print(json.dumps(notion_scope.state_revision(config.state_page_id), indent=2))
        elif args.command == "inspect-scope":
            decision = inspect_scope(config, args.track, args.block_id)
            print(json.dumps(asdict(decision), indent=2))
        elif args.command == "review-scope":
            record_scope(config, args.track, args.block_id, args.sha256)
            print(f"Recorded reviewed Notion scope for {args.track}")
        elif args.command == "status":
            values = [track_status(config, track) for track in config.tracks]
            print(json.dumps(values, indent=2) if args.json else "\n".join(f"{v['id']}: {v['phase']}" for v in values))
        elif args.command == "report":
            values = [track_status(config, track) for track in config.tracks]
            print(json.dumps(values, indent=2) if args.json else render_report(config), end="")
        return 0
    except (HarnessError, DevelopmentPostgresError, notion_scope.ScopeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
