"""Safety and lifecycle contracts for isolated candidate coding workspaces.

Subject: Workspace creation, bounded repository access, candidate writes, checks, packaging, and cleanup.
Level: Offline application and local subprocess contract.
Collaborators: Real filesystem service, injected check runner, and a fake Docker-compatible executable.
Guarantees: Workspaces are idempotent, path-safe, resource-bounded, inspectable, and exactly destructible.
Non-goals: Real container execution, package installation, strategy admission, Postgres, or agent reasoning.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from hashlib import sha256
from pathlib import Path

import pytest

from trader_research.coding import (
    CodingWorkspacePolicy,
    CodingWorkspaceService,
    ContainerExecution,
    DockerContainerRunner,
)


_PINNED_IMAGE = f"trader-agent-coding@sha256:{'a' * 64}"


@dataclass
class _Runner:
    result: ContainerExecution

    def run(
        self,
        *,
        workspace_path: Path,
        check_name: str,
        timeout_seconds: int,
        max_output_bytes: int,
    ) -> ContainerExecution:
        assert workspace_path.is_dir()
        assert check_name in {"compile", "ruff", "pytest"}
        assert timeout_seconds > 0
        assert max_output_bytes > 0
        return self.result


def test_workspace_is_idempotent_and_packages_inert_source(tmp_path: Path) -> None:
    """Repeated workspace operations preserve identity and package only inert source evidence."""
    service = _service(tmp_path)

    first = service.create_workspace(
        attempt_id="attempt-1", build_contract_id="contract-1"
    )
    second = service.create_workspace(
        attempt_id="attempt-1", build_contract_id="contract-1"
    )
    workspace_id = first.data["workspace"]["workspace_id"]
    written = service.write_candidate_file(
        workspace_id,
        "implementation.py",
        "def build_strategy(**kwargs):\n    return kwargs\n",
        operation_id="write-step-1",
    )
    restarted_service = _service(tmp_path)
    replayed = restarted_service.write_candidate_file(
        workspace_id,
        "implementation.py",
        "def build_strategy(**kwargs):\n    return kwargs\n",
        operation_id="write-step-1",
    )
    conflicted = restarted_service.write_candidate_file(
        workspace_id,
        "implementation.py",
        "raise RuntimeError('different write')\n",
        operation_id="write-step-1",
    )
    packaged = restarted_service.package_candidate(workspace_id)

    assert first.ok is True
    assert second.data["workspace"]["workspace_id"] == workspace_id
    assert written.ok is True
    assert written.data["idempotent_replay"] is False
    assert replayed.ok is True
    assert replayed.data["idempotent_replay"] is True
    assert conflicted.ok is False
    assert conflicted.errors[0]["code"] == "coding_operation_conflict"
    assert packaged.ok is True
    package = packaged.data["candidate_package"]
    assert package["status"] == "packaged_inert_candidate"
    assert package["source_hash"] == written.data["content_sha256"]
    assert "source_code" not in package
    assert package["declared_functions"] == ["build_strategy"]
    assert package["files"] == [
        {
            "relative_path": "implementation.py",
            "content_sha256": written.data["content_sha256"],
            "content_bytes": written.data["content_bytes"],
        }
    ]
    retained = service.resolve_candidate_package(package["package_id"])
    assert retained["source_code"] == (
        "def build_strategy(**kwargs):\n    return kwargs\n"
    )


def test_bound_investigation_exposes_exact_candidate_and_retains_source_after_cleanup(tmp_path: Path) -> None:
    """The editor sees the packaged bytes and cannot address another investigation through its binding."""
    policy = _service(tmp_path).policy
    sources = tmp_path / "visible"
    service = CodingWorkspaceService(policy, investigation_sources=sources)
    other = CodingWorkspaceService(policy, investigation_sources=tmp_path / "other")
    identity = {"attempt_id": "attempt-visible", "build_contract_id": "contract-visible"}
    workspace = service.create_workspace(**identity).data["workspace"]["workspace_id"]
    assert other.create_workspace(**identity).data["workspace"]["workspace_id"] != workspace
    source = "def build_strategy(**kwargs): return kwargs\n"
    assert service.write_candidate_file(workspace, "implementation.py", source).ok
    visible = sources / workspace / "candidate" / "implementation.py"
    assert visible.read_text() == source
    pointer = sources / "current-workspace.json"
    assert {path for path in sources.rglob("*") if path.is_file()} == {visible, pointer}
    assert json.loads(pointer.read_text())["workspace_id"] == workspace
    assert not other.write_candidate_file(workspace, "implementation.py", "pass").ok
    package = service.package_candidate(workspace).data["candidate_package"]
    assert package["source_hash"] == sha256(visible.read_bytes()).hexdigest()
    assert service.destroy_workspace(workspace).ok
    assert visible.read_text() == source
    assert not service.create_workspace(**identity).ok


def test_closed_write_requires_exact_author_definition_source_and_isolated_compile(tmp_path: Path) -> None:
    """A new checker can package the pinned single file without moving the public workspace."""
    runner = _Runner(ContainerExecution(exit_code=0, stdout="ok", stderr=""))
    root = tmp_path / "visible"
    service = CodingWorkspaceService(_service(tmp_path).policy, runner=runner, investigation_sources=root)
    ws = service.create_workspace(attempt_id="author", build_contract_id="meaning").data["workspace"]["workspace_id"]
    source = "def build_component(parameters): return parameters\n"
    assert service.write_candidate_file(ws, "implementation.py", source).ok
    assert service.destroy_workspace(ws).ok
    args = dict(workspace_id=ws, author="author", definition_id="meaning",
                source_hash=sha256(source.encode()).hexdigest(), checker="checker")
    for changes in ({"author": "other"}, {"definition_id": "other"}, {"source_hash": "a" * 64}):
        with pytest.raises(ValueError):
            service.package_closed_write(**{**args, **changes})
    package = service.package_closed_write(**args)
    assert package["attempt_id"] == "checker" and package["source_hash"] == args["source_hash"]
    assert json.loads((root / "current-workspace.json").read_text())["workspace_id"] == ws
    assert (root / ws / "candidate" / "implementation.py").read_text() == source


def test_bound_revision_rejects_a_redirected_candidate_folder(tmp_path: Path) -> None:
    """A revision remains bound to its own source folder if the host directory changes."""
    service = CodingWorkspaceService(_service(tmp_path).policy, investigation_sources=tmp_path / "visible")
    workspace = service.create_workspace(attempt_id="redirect", build_contract_id="contract").data["workspace"]["workspace_id"]
    candidate = tmp_path / "visible" / workspace / "candidate"
    elsewhere = tmp_path / "other-source"
    elsewhere.mkdir()
    candidate.rmdir()
    candidate.symlink_to(elsewhere, target_is_directory=True)
    assert not service.write_candidate_file(workspace, "implementation.py", "pass").ok
    assert not (elsewhere / "implementation.py").exists()


def test_packaging_lists_declarations_without_executing_or_claiming_a_valid_factory(tmp_path: Path) -> None:
    """Inert packaging reports module declarations, excluding class methods and nested functions."""
    service = _service(tmp_path)
    workspace = service.create_workspace(attempt_id="names", build_contract_id="contract").data["workspace"]
    source = (
        "raise RuntimeError('packaging must never execute this')\n"
        "class Candidate:\n    def method(self): pass\n"
        "def factory(parameters):\n    def nested(): pass\n    return Candidate()\n"
        "async def async_function(): pass\n"
    )
    assert service.write_candidate_file(workspace["workspace_id"], "implementation.py", source).ok
    result = service.package_candidate(workspace["workspace_id"])
    assert result.ok
    package = result.data["candidate_package"]
    assert package["declared_functions"] == ["async_function", "factory"]
    assert package["status"] == "packaged_inert_candidate"
    assert "source_code" not in package
    assert _service(tmp_path).package_candidate(workspace["workspace_id"]).data == result.data


@pytest.mark.parametrize("replaced", [False, True], ids=["before-replace", "after-replace"])
def test_prepared_write_recovery_requires_the_exact_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, replaced: bool,
) -> None:
    """Only an exact retry can complete a prepared write, with no replacement once materialized."""
    service = _service(tmp_path)
    workspace = service.create_workspace(attempt_id="interrupted-write", build_contract_id="contract")
    workspace_id = workspace.data["workspace"]["workspace_id"]
    operation_id = "write-original"
    source = "def build_strategy():\n    pass\n"
    assert service.write_candidate_file(workspace_id, "other.py", source).ok
    replace = service._write_bytes_atomic

    def interrupt(path: Path, content: bytes, *, operation_id: str) -> None:
        if replaced:
            replace(path, content, operation_id=operation_id)
        raise OSError("simulated interruption around candidate replacement")

    monkeypatch.setattr(service, "_write_bytes_atomic", interrupt)
    interrupted = service.write_candidate_file(workspace_id, "original.py", source, operation_id=operation_id)
    assert interrupted.errors[0]["code"] == "candidate_write_failed"
    receipt = service._operation_path(workspace_id, operation_id)
    prepared = receipt.read_bytes()
    assert json.loads(prepared)["status"] == "prepared"

    reopened = _service(tmp_path)
    digest = sha256(source.encode()).hexdigest()
    for name, status in (("original.py", "materialized" if replaced else "prepared"), ("other.py", "conflict")):
        observed = reopened.get_candidate_write_status(workspace_id, operation_id, name, digest)
        assert observed.ok and observed.data == {"workspace_id": workspace_id, "operation_id": operation_id,
            "relative_path": name, "content_sha256": digest, "status": status}
        assert receipt.read_bytes() == prepared
    replacements = []

    def record_replacement(path: Path, content: bytes, *, operation_id: str) -> None:
        replacements.append(path.name)
        replace(path, content, operation_id=operation_id)

    monkeypatch.setattr(reopened, "_write_bytes_atomic", record_replacement)
    conflict = reopened.write_candidate_file(workspace_id, "other.py", source, operation_id=operation_id)
    assert conflict.errors[0]["code"] == "coding_operation_conflict"
    assert receipt.read_bytes() == prepared
    assert reopened.read_candidate_file(workspace_id, "original.py").ok is replaced

    recovered = reopened.write_candidate_file(workspace_id, "original.py", source, operation_id=operation_id)
    assert recovered.ok
    assert recovered.data["idempotent_replay"] is replaced
    assert replacements == ([] if replaced else ["original.py"])
    assert json.loads(receipt.read_bytes())["status"] == "accepted"
    assert reopened.get_candidate_write_status(workspace_id, operation_id, "original.py", digest).data["status"] == "accepted"
    assert reopened.read_candidate_file(workspace_id, "original.py").data["content"] == source


def test_workspace_rejects_path_escape_and_unsupported_files(tmp_path: Path) -> None:
    """Candidate writes reject directory escapes and files outside the approved source policy."""
    service = _service(tmp_path)
    created = service.create_workspace(
        attempt_id="attempt-1", build_contract_id="contract-1"
    )
    workspace_id = created.data["workspace"]["workspace_id"]

    escaped = service.write_candidate_file(workspace_id, "../../outside.py", "pass\n")
    unsupported = service.write_candidate_file(workspace_id, "payload.sh", "exit 0\n")

    assert escaped.ok is False
    assert escaped.errors[0]["code"] == "candidate_write_failed"
    assert unsupported.ok is False
    assert not (tmp_path / "outside.py").exists()


def test_repository_reads_are_bounded_and_read_only(tmp_path: Path) -> None:
    """Repository search and reads remain inside approved roots without mutation authority."""
    service = _service(tmp_path)

    searched = service.search_repository(query="public contract", roots=("src",))
    read = service.read_repository_file("src/interface.py")
    escaped = service.read_repository_file("../secret.txt")

    assert searched.ok is True
    assert searched.data["matches"][0]["relative_path"] == "src/interface.py"
    assert read.data["content"] == "# public contract\n"
    assert escaped.ok is False


def test_dependency_policy_never_installs_unapproved_packages(tmp_path: Path) -> None:
    """Dependency resolution accepts preinstalled allowlisted packages and denies every other request."""
    service = _service(tmp_path)
    created = service.create_workspace(
        attempt_id="attempt-1", build_contract_id="contract-1"
    )
    workspace_id = created.data["workspace"]["workspace_id"]

    accepted = service.resolve_dependencies(workspace_id, ["trader"])
    denied = service.resolve_dependencies(workspace_id, ["requests"])

    assert accepted.ok is True
    assert accepted.data["resolution"] == "preinstalled_in_pinned_container"
    assert denied.ok is False
    assert denied.errors[0]["code"] == "dependency_policy_denied"


def test_checks_fail_closed_without_runner_and_preserve_bounded_evidence(
    tmp_path: Path,
) -> None:
    """Checks require an injected runner and retain bounded terminal evidence."""
    unavailable = _service(tmp_path)
    created = unavailable.create_workspace(
        attempt_id="attempt-1", build_contract_id="contract-1"
    )
    workspace_id = created.data["workspace"]["workspace_id"]
    unavailable.write_candidate_file(workspace_id, "implementation.py", "pass\n")

    blocked = unavailable.run_check(workspace_id, "compile")
    passing = _service(
        tmp_path,
        runner=_Runner(ContainerExecution(exit_code=0, stdout="ok", stderr="")),
    ).run_check(workspace_id, "compile")

    assert blocked.ok is False
    assert blocked.errors[0]["code"] == "coding_check_unavailable"
    assert passing.ok is True
    assert passing.data["check"]["status"] == "passed"


def test_workspace_policy_requires_content_pinned_container_image(
    tmp_path: Path,
) -> None:
    """Workspace policy rejects mutable tags, malformed digests, and incomplete image identities."""
    repository_root = tmp_path / "repository"
    repository_root.mkdir()

    for image in (
        "trader-agent-coding:latest",
        "trader-agent-coding@sha256:demo",
        "trader-agent-coding@sha256:" + "g" * 64,
    ):
        with pytest.raises(ValueError, match="pinned"):
            CodingWorkspacePolicy(
                workspace_root=tmp_path / "workspaces",
                repository_root=repository_root,
                repository_revision="revision-1",
                container_image=image,
            )


def test_container_runner_builds_locked_down_non_root_invocation(
    tmp_path: Path,
) -> None:
    """The Docker-compatible client receives every accepted isolation control as explicit arguments."""
    executable = _fake_container_executable(
        tmp_path,
        "import sys\nprint('\\n'.join(sys.argv[1:]))\n",
    )
    workspace = tmp_path / "workspace"
    (workspace / "candidate").mkdir(parents=True)
    runner = DockerContainerRunner(
        _PINNED_IMAGE,
        executable=str(executable),
    )

    execution = runner.run(
        workspace_path=workspace,
        check_name="compile",
        timeout_seconds=5,
        max_output_bytes=16_000,
    )

    arguments = execution.stdout.splitlines()
    assert execution.exit_code == 0
    assert execution.timed_out is False
    assert execution.output_limit_exceeded is False
    assert _argument_value(arguments, "--network") == "none"
    assert _argument_value(arguments, "--ipc") == "none"
    assert _argument_value(arguments, "--user") == "65534:65534"
    assert _argument_value(arguments, "--pids-limit") == "128"
    assert _argument_value(arguments, "--memory") == "512m"
    assert _argument_value(arguments, "--cpus") == "1.0"
    assert "--read-only" in arguments
    assert "ALL" in arguments
    assert "no-new-privileges" in arguments
    assert f"nofile={runner.nofile_limit}:{runner.nofile_limit}" in arguments
    assert f"nproc={runner.pids_limit}:{runner.pids_limit}" in arguments
    assert any(
        item.startswith("type=bind,") and item.endswith(",readonly")
        for item in arguments
    )
    assert _PINNED_IMAGE in arguments
    assert execution.metadata["output_limit_enforced_during_execution"] is True


def test_container_runner_terminates_on_output_limit(tmp_path: Path) -> None:
    """The host terminates noisy container clients while retaining bounded output evidence."""
    executable = _fake_container_executable(
        tmp_path,
        "import os\nos.write(1, b'x' * 4096)\nos.write(2, b'y' * 4096)\n",
    )
    workspace = tmp_path / "workspace"
    (workspace / "candidate").mkdir(parents=True)
    runner = DockerContainerRunner(
        _PINNED_IMAGE,
        executable=str(executable),
    )

    execution = runner.run(
        workspace_path=workspace,
        check_name="compile",
        timeout_seconds=5,
        max_output_bytes=128,
    )

    assert execution.timed_out is False
    assert execution.output_limit_exceeded is True
    assert len(execution.stdout.encode("utf-8")) <= 128
    assert len(execution.stderr.encode("utf-8")) <= 128
    assert (
        "output truncated" in execution.stdout or "output truncated" in execution.stderr
    )


def test_container_runner_terminates_on_deadline(tmp_path: Path) -> None:
    """The host-enforced deadline terminates execution and returns bounded timeout evidence."""
    executable = _fake_container_executable(
        tmp_path,
        "import time\nprint('started', flush=True)\ntime.sleep(5)\n",
    )
    workspace = tmp_path / "workspace"
    (workspace / "candidate").mkdir(parents=True)
    runner = DockerContainerRunner(
        _PINNED_IMAGE,
        executable=str(executable),
    )

    execution = runner.run(
        workspace_path=workspace,
        check_name="compile",
        timeout_seconds=1,
        max_output_bytes=128,
    )

    assert execution.exit_code is None
    assert execution.timed_out is True
    assert execution.output_limit_exceeded is False
    assert execution.stdout == "started\n"


def test_cleanup_removes_only_exact_workspace(tmp_path: Path) -> None:
    """Cleanup destroys only the requested workspace and replays idempotently after restart."""
    service = _service(tmp_path)
    first = service.create_workspace(
        attempt_id="attempt-1", build_contract_id="contract-1"
    )
    second = service.create_workspace(
        attempt_id="attempt-2", build_contract_id="contract-1"
    )

    destroyed = service.destroy_workspace(first.data["workspace"]["workspace_id"])
    restarted_service = _service(tmp_path)
    replayed = restarted_service.destroy_workspace(
        first.data["workspace"]["workspace_id"]
    )
    resolved = restarted_service.get_workspace(first.data["workspace"]["workspace_id"])
    still_present = service.get_workspace(second.data["workspace"]["workspace_id"])

    assert destroyed.ok is True
    assert destroyed.data["recoverable"] is False
    assert destroyed.data["idempotent_replay"] is False
    assert replayed.ok is True
    assert replayed.data["idempotent_replay"] is True
    assert resolved.ok is True
    assert resolved.data["workspace"]["status"] == "destroyed"
    assert resolved.data["workspace"]["candidate_files"] == []
    assert still_present.ok is True


def _service(
    tmp_path: Path,
    *,
    runner: _Runner | None = None,
) -> CodingWorkspaceService:
    repository_root = tmp_path / "repository"
    (repository_root / "src").mkdir(parents=True, exist_ok=True)
    (repository_root / "src" / "interface.py").write_text(
        "# public contract\n",
        encoding="utf-8",
    )
    policy = CodingWorkspacePolicy(
        workspace_root=tmp_path / "workspaces",
        repository_root=repository_root,
        repository_revision="revision-1",
        container_image=_PINNED_IMAGE,
        allowed_dependencies=("trader",),
    )
    return CodingWorkspaceService(policy, runner=runner)


def _fake_container_executable(tmp_path: Path, body: str) -> Path:
    """Create an executable test double for a Docker-compatible CLI."""
    executable = tmp_path / f"fake-container-{abs(hash(body))}"
    executable.write_text(f"#!/usr/bin/env python3\n{body}", encoding="utf-8")
    executable.chmod(0o755)
    return executable


def _argument_value(arguments: list[str], option: str) -> str:
    """Return the value immediately following one invocation option."""
    return arguments[arguments.index(option) + 1]
