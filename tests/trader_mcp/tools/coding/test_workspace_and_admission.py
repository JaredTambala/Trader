"""Adapter tests for MCP Coding Workspace and implementation admission tools.

Subject: Strategy Engineering workspace, catalogue, packaging, registration, and validation adapters.
Level: Adapter integration.
Collaborators: Real in-process services and stores with no container runner or host-check fallback.
Guarantees: Gates, source custody, attributed validation, and bounded workspace results remain explicit.
Non-goals: Real container execution, model-authored code quality, backtesting, or agent reasoning.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import anyio
import pytest

from trader_mcp.catalogue.definitions import (
    CODING_CREATE_WORKSPACE_TOOL,
    CODING_PACKAGE_CANDIDATE_TOOL,
    CODING_RUN_CHECK_TOOL,
    CODING_SEARCH_REPOSITORY_TOOL,
    CODING_WRITE_CANDIDATE_FILE_TOOL,
    RESEARCH_REGISTER_STRATEGY_IMPLEMENTATION_TOOL,
    RESEARCH_SEARCH_IMPLEMENTATIONS_TOOL,
    RESEARCH_VALIDATE_STRATEGY_IMPLEMENTATION_TOOL,
)
from trader_mcp.catalogue.policy import load_local_environment
from trader_mcp.runtime.server import create_server
from trader_research.coding import CodingWorkspacePolicy, CodingWorkspaceService
from trader_research.foundation import (
    ApplicationResult,
    ContextualResearchArtifactStore,
    InMemoryResearchArtifactStore,
    error_result,
)
from tests.trader_mcp.tools.experiments.test_authoring_tools import _call, _setup
from tests.trader_research.governance.support.component_decisions import reservation_arguments


_PINNED_IMAGE = f"trader-agent-coding@sha256:{'a' * 64}"


@pytest.mark.parametrize("history", ["absent", "foreign", "own"])
def test_component_workspace_successor_requires_exact_failed_actor_history(tmp_path, history):
    """Only a failed source attempt under the same grant and actor opens a fresh workspace."""
    ctx, server, trusted, provider, _, _ = _setup(tmp_path, "strategy_engineering_agent", accepted=True, selected=True)
    context = trusted[0]
    args = {"attempt_id": context.attempt_id, "build_contract_id": ctx["definition"].uri.rsplit("/", 1)[-1]}
    initial = _call(server, "coding_create_workspace", args)
    assert initial["ok"]
    first = initial["data"]["workspace"]
    assert _call(server, "coding_destroy_workspace", {"workspace_id": first["workspace_id"]})["ok"]
    if history != "absent":
        failed_actor = context if history == "own" else replace(context, actor="agent:other-specialist")
        decisions = provider(failed_actor).decisions
        authority = ctx["human"].read(ctx["working_id"]).receipts[-1]
        reservation = decisions.reserve_attempt(**reservation_arguments(ctx, authority)).reservation
        decisions.finish_attempt(ctx["working_id"], reservation.reservation_id, status="failed",
                                 reason="Synthetic independently failed candidate.")
    successor = _call(server, "coding_create_workspace", {**args, "candidate_revision": 1})
    if history == "own":
        assert successor["ok"]
        second = successor["data"]["workspace"]
        assert second["workspace_id"] != first["workspace_id"]
        assert second["attempt_id"] == first["attempt_id"] and second["candidate_revision"] == 1
    else:
        assert not successor["ok"] and successor["errors"][0]["code"] == "authoring_access_denied"


def test_coding_tools_are_registered_but_fail_closed_when_disabled() -> None:
    """Reject workspace creation while preserving registered Strategy Engineering ownership."""
    server = create_server(load_local_environment("env.template"))

    async def _run() -> None:
        result = await server.call_tool(
            CODING_CREATE_WORKSPACE_TOOL,
            {"attempt_id": "attempt-1", "build_contract_id": "contract-1"},
        )

        assert result.isError is True
        assert result.structuredContent is not None
        assert result.structuredContent["errors"][0]["code"] == (
            "coding_workspace_not_allowed"
        )
        assert result.structuredContent["agent_owner"] == "Strategy Engineering Agent"

    anyio.run(_run)


def test_coding_tools_expose_bounded_workspace_without_host_check_fallback(
    tmp_path: Path,
) -> None:
    """Expose bounded workspace operations without falling back to host checks."""
    repository_root = tmp_path / "repository"
    (repository_root / "src/trader").mkdir(parents=True)
    (repository_root / "src/trader_standard").mkdir()
    guide_path = Path("src/trader_research/coding/component_authoring.md")
    projected_guide = repository_root / guide_path
    projected_guide.parent.mkdir(parents=True)
    projected_guide.write_bytes((Path(__file__).resolve().parents[4] / guide_path).read_bytes())
    (repository_root / "src" / "contract.py").write_text(
        "# Strategy public contract\n",
        encoding="utf-8",
    )
    service = CodingWorkspaceService(
        CodingWorkspacePolicy(
            workspace_root=tmp_path / "workspaces",
            repository_root=repository_root,
            repository_revision="revision-1",
            container_image=_PINNED_IMAGE,
        )
    )
    environment = replace(
        load_local_environment("env.template"),
        allow_coding_workspace=True,
    )
    server = create_server(
        environment,
        coding_workspace_service_provider=lambda: service,
    )

    async def _run() -> None:
        created = await server.call_tool(
            CODING_CREATE_WORKSPACE_TOOL,
            {"attempt_id": "attempt-1", "build_contract_id": "contract-1"},
        )
        assert created.structuredContent is not None
        workspace_id = created.structuredContent["data"]["workspace"]["workspace_id"]
        searched = await server.call_tool(
            CODING_SEARCH_REPOSITORY_TOOL,
            {"query": "public contract", "roots": ["src"]},
        )
        default_search = await server.call_tool(
            CODING_SEARCH_REPOSITORY_TOOL, {"query": "Writing Python research components"},
        )
        assert default_search.structuredContent is not None
        assert default_search.structuredContent["ok"]
        matches = default_search.structuredContent["data"]["matches"]
        assert [match["relative_path"] for match in matches] == [guide_path.as_posix()]
        written = await server.call_tool(
            CODING_WRITE_CANDIDATE_FILE_TOOL,
            {
                "workspace_id": workspace_id,
                "relative_path": "implementation.py",
                "content": "def build_strategy(**kwargs):\n    return kwargs\n",
            },
        )
        packaged = await server.call_tool(
            CODING_PACKAGE_CANDIDATE_TOOL,
            {"workspace_id": workspace_id},
        )
        check = await server.call_tool(
            CODING_RUN_CHECK_TOOL,
            {"workspace_id": workspace_id, "check_name": "compile"},
        )

        assert created.isError is False
        assert searched.isError is False
        assert written.isError is False
        assert packaged.isError is False
        assert check.isError is True
        assert check.structuredContent is not None
        assert (
            check.structuredContent["errors"][0]["code"] == "coding_check_unavailable"
        )

    anyio.run(_run)


def test_implementation_search_tool_requires_canonical_store() -> None:
    """Return catalogue candidates through an explicitly supplied canonical artifact store."""
    environment = load_local_environment("env.template")
    server = create_server(
        environment,
        research_artifact_store_provider=InMemoryResearchArtifactStore,
    )

    async def _run() -> None:
        result = await server.call_tool(
            RESEARCH_SEARCH_IMPLEMENTATIONS_TOOL,
            {"implementation_kinds": ["strategy"], "query": "trend"},
        )

        assert result.isError is False
        assert result.structuredContent is not None
        assert result.structuredContent["agent_owner"] == "Strategy Engineering Agent"
        assert result.structuredContent["side_effect"] == "read_only"
        rows = result.structuredContent["data"]["implementations"]
        assert rows
        assert all(row["direct_reuse_eligible"] is False for row in rows)

    anyio.run(_run)


def test_candidate_package_registers_without_model_relaying_source(
    tmp_path: Path,
) -> None:
    """The MCP adapter resolves retained source from an exact package ID."""
    repository_root = tmp_path / "repository"
    repository_root.mkdir()
    service = CodingWorkspaceService(
        CodingWorkspacePolicy(
            workspace_root=tmp_path / "workspaces",
            repository_root=repository_root,
            repository_revision="revision-1",
            container_image=_PINNED_IMAGE,
        )
    )
    source = "def build_strategy(**kwargs):\n    return kwargs\n"
    created = service.create_workspace(
        attempt_id="attempt-1",
        build_contract_id="contract-1",
    )
    workspace_id = created.data["workspace"]["workspace_id"]
    assert service.write_candidate_file(
        workspace_id,
        "implementation.py",
        source,
    ).ok
    packaged = service.package_candidate(workspace_id)
    package_id = packaged.data["candidate_package"]["package_id"]
    assert service.destroy_workspace(workspace_id).ok

    artifact_store = InMemoryResearchArtifactStore()
    environment = replace(
        load_local_environment("env.template"),
        allow_coding_workspace=True,
    )
    server = create_server(
        environment,
        coding_workspace_service_provider=lambda: service,
        research_artifact_store_provider=lambda: artifact_store,
    )

    async def _run() -> None:
        registered = await server.call_tool(
            RESEARCH_REGISTER_STRATEGY_IMPLEMENTATION_TOOL,
            {
                "name": "PackageBackedStrategy",
                "version": "1.0.0",
                "factory_name": "build_strategy",
                "candidate_package_id": package_id,
                "authoring_origin": "agent_authored",
                "metadata": {"candidate_package_id": package_id},
            },
        )
        assert registered.isError is False
        assert registered.structuredContent is not None
        implementation = registered.structuredContent["data"]["implementation_version"]
        assert "source_code" not in implementation
        assert (
            implementation["source_hash"]
            == packaged.data["candidate_package"]["source_hash"]
        )
        assert implementation["metadata"]["candidate_package_id"] == package_id

        expanded = await server.call_tool(
            RESEARCH_REGISTER_STRATEGY_IMPLEMENTATION_TOOL,
            {"name": "PackageBackedStrategy", "version": "1.0.0",
             "factory_name": "build_strategy", "candidate_package_id": package_id,
             "runtime_requirements": {"python_bundle": {"sources": {"extra": "import socket"}}}},
        )
        assert expanded.isError is True
        assert expanded.structuredContent["errors"][0]["code"] == "candidate_bundle_not_supported"

        conflicted = await server.call_tool(
            RESEARCH_REGISTER_STRATEGY_IMPLEMENTATION_TOOL,
            {
                "name": "PackageBackedStrategy",
                "version": "1.0.0",
                "factory_name": "build_strategy",
                "source_code": source,
                "candidate_package_id": package_id,
            },
        )
        assert conflicted.isError is True
        assert conflicted.structuredContent is not None
        assert conflicted.structuredContent["errors"][0]["code"] == (
            "implementation_source_selector_invalid"
        )

    anyio.run(_run)


def test_strategy_validation_service_receives_mcp_request_context() -> None:
    """Route an injected admission service through the attributed MCP boundary."""
    captured: dict[str, Any] = {}

    def _validation_service(**kwargs: Any) -> ApplicationResult:
        captured.update(kwargs)
        return error_result(
            command=RESEARCH_VALIDATE_STRATEGY_IMPLEMENTATION_TOOL,
            code="controlled_validation_result",
            message="The injected service received the attributed request.",
        )

    artifact_store = InMemoryResearchArtifactStore()
    server = create_server(
        load_local_environment("env.template"),
        research_artifact_store_provider=lambda: artifact_store,
        strategy_validation_service=_validation_service,
    )

    async def _run() -> None:
        result = await server.call_tool(
            RESEARCH_VALIDATE_STRATEGY_IMPLEMENTATION_TOOL,
            {
                "implementation_version_id": "implementation-1",
                "requested_by": "session-1",
                "actor": "Strategy Engineering Agent",
            },
        )

        assert result.isError is True
        assert result.structuredContent is not None
        assert result.structuredContent["errors"][0]["code"] == (
            "controlled_validation_result"
        )

    anyio.run(_run)

    contextual = captured["artifact_store"]
    assert isinstance(contextual, ContextualResearchArtifactStore)
    assert contextual.requested_by == "session-1"
    assert contextual.actor == "Strategy Engineering Agent"
