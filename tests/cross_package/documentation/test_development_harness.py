"""Contract tests for the repository's local development harness.

Subject: Cross-track development manifest validation and human-facing reporting.
Level: In-process contract with a temporary Git worktree integration check.
Collaborators: Real YAML parser, harness module, and Git executable; no Notion or external model.
Guarantees: Track outcomes, dependencies, checks, worktree creation, local evidence state, and review decisions remain explicit.
Non-goals: Integrating Trader changes, changing Notion, product runtime behavior, or proving any track's domain capability.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[3]
MODULE_PATH = ROOT / "tools" / "development_harness.py"
SPEC = importlib.util.spec_from_file_location("development_harness", MODULE_PATH)
assert SPEC and SPEC.loader
harness = importlib.util.module_from_spec(SPEC)
sys.modules["development_harness"] = harness
SPEC.loader.exec_module(harness)


def _git(path: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=path, check=True, capture_output=True, text=True)


@pytest.fixture
def guard_repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Keep all integration and rejection checks inside a disposable Git repository."""
    for name in list(os.environ):
        if name.startswith("GIT_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    repository = tmp_path / "repository"
    repository.mkdir()
    _git(repository, "init", "-b", "main")
    _git(repository, "config", "user.name", "Test")
    _git(repository, "config", "user.email", "test@example.com")
    _git(repository, "commit", "--allow-empty", "-m", "seed")
    return repository


def test_guard_installed_from_linked_worktree_protects_main(guard_repository: Path) -> None:
    """A linked writer can commit while a rejected main commit preserves the staged work."""
    repository = guard_repository
    writer = repository.parent / "item"
    _git(repository, "worktree", "add", "-b", "item", str(writer))
    subprocess.run(
        [sys.executable, str(MODULE_PATH), "install-main-guard"], cwd=writer, check=True,
    )
    hook = harness.install_main_guard(repository)
    assert hook == repository / ".git" / "hooks" / "prepare-commit-msg"
    _git(writer, "commit", "--allow-empty", "-m", "work item")
    (repository / "change").write_text("pending", encoding="utf-8")
    _git(repository, "add", "change")
    for option in ([], ["--no-verify"], ["--amend"]):
        with pytest.raises(subprocess.CalledProcessError) as error:
            _git(repository, "commit", *option, "-m", "direct")
        assert "linked worktree" in error.value.stderr
    assert subprocess.check_output(["git", "status", "--short"], cwd=repository) == b"A  change\n"


def test_guard_accepts_merges_and_refuses_direct_squash(guard_repository: Path) -> None:
    """Fast-forwards and real merge commits work while a squash must be prepared off main."""
    repository = guard_repository
    writer = repository.parent / "item"
    harness.install_main_guard(repository)
    _git(repository, "worktree", "add", "-b", "item", str(writer))
    _git(writer, "commit", "--allow-empty", "-m", "first")
    _git(repository, "merge", "--ff-only", "item")
    _git(writer, "commit", "--allow-empty", "-m", "second")
    _git(repository, "merge", "--no-ff", "--no-edit", "item")
    _git(writer, "commit", "--allow-empty", "-m", "third")
    _git(repository, "merge", "--no-ff", "--no-commit", "item")
    _git(repository, "commit", "-m", "finish merge")
    _git(writer, "commit", "--allow-empty", "-m", "fourth")
    _git(repository, "merge", "--squash", "item")
    with pytest.raises(subprocess.CalledProcessError) as error:
        _git(repository, "commit", "--allow-empty", "-m", "direct squash")
    assert "linked worktree" in error.value.stderr


def test_guard_respects_existing_hooks(guard_repository: Path) -> None:
    """Installation preserves a different hook and refuses to redirect configured hooks."""
    hook = guard_repository / ".git" / "hooks" / "prepare-commit-msg"
    hook.write_bytes(b"original")
    with pytest.raises(harness.HarnessError, match="existing hook"):
        harness.install_main_guard(guard_repository)
    assert hook.read_bytes() == b"original"
    _git(guard_repository, "config", "core.hooksPath", "custom")
    with pytest.raises(harness.HarnessError, match="core.hooksPath"):
        harness.install_main_guard(guard_repository)
    assert not (guard_repository / "custom").exists()


MINIMAL_INTENT = """product_intent:
  source: intent.md
  mission: mission
  current_problem: problem
  decisions:
    - id: decision
      statement: decision statement
  acceptance_scenarios:
    - id: scenario
      decision: decision
      trigger: trigger
      desired_outcome: desired outcome
      evidence: [evidence]
  principles: [principle]
  open_questions: [question]
  review_question: review question
"""

MINIMAL_INTENT_SOURCE = """# Test intent

### UJ-01 — Test journey

### FR-01 — Test requirement
"""


def _write_intent_source(root: Path) -> None:
    (root / "intent.md").write_text(MINIMAL_INTENT_SOURCE, encoding="utf-8")


@pytest.fixture(autouse=True)
def _temporary_intent_source(tmp_path: Path) -> None:
    _write_intent_source(tmp_path)


def test_manifest_exposes_outcomes_dependencies_checks_and_review() -> None:
    """A valid manifest exposes enough context to choose and review a track."""
    config = harness.load_config(ROOT / "plans/development_tracks.yaml", ROOT)

    assert len(config.tracks) == 6
    assert {track.track_id for track in config.tracks} >= {
        "mcp-capabilities",
        "agent-identities",
        "console-experience",
        "data-sources",
        "backtest-reality",
        "strategy-research",
    }
    for track in config.tracks:
        assert track.user_outcome
        assert track.instrumental_purpose
        assert track.serves
        assert track.scenarios
        assert track.journeys
        assert track.requirements
        assert track.checks
        assert track.review.question
    assert config.base_branch == "develop"
    assert all(track.merge.target == "develop" for track in config.tracks)
    assert config.product_intent.mission
    assert config.product_intent.source == Path("docs/product_intent.md")
    assert {journey.identifier for journey in config.product_intent.journeys} >= {
        "UJ-01",
        "UJ-06",
    }
    assert {requirement.identifier for requirement in config.product_intent.requirements} >= {
        "FR-01",
        "FR-14",
    }
    assert {decision.decision_id for decision in config.product_intent.decisions}
    assert {scenario.scenario_id for scenario in config.product_intent.acceptance_scenarios}
    assert {track.capability_id for track in config.tracks} >= {
        "mcp",
        "agentic-qualification",
        "console",
    }
    assert config.tracks[0].merge.mode == "independent"


def test_multiple_work_items_can_share_a_capability_with_merge_order(tmp_path: Path) -> None:
    """Capability grouping does not collapse independently mergeable worktrees."""
    manifest = tmp_path / "tracks.yaml"
    manifest.write_text(
        """version: 1
repository:
  base_branch: main
  worktrees_dir: .worktrees
  state_dir: .state
"""
        + MINIMAL_INTENT
        + """tracks:
  - id: contract
    capability_id: mcp
    title: Contract
    user_outcome: outcome
    instrumental_purpose: purpose
    scope: [scope]
    branch: dev/contract
    depends_on: []
    serves: [decision]
    scenarios: [scenario]
    journeys: [UJ-01]
    requirements: [FR-01]
    merge: {mode: contract-first, target: main}
    checks: [{name: check, command: 'true'}]
    evidence: {required: [evidence]}
    review: {question: question, decision_point: point}
  - id: qualification
    capability_id: mcp
    title: Qualification
    user_outcome: outcome
    instrumental_purpose: purpose
    scope: [scope]
    branch: dev/qualification
    depends_on: []
    serves: [decision]
    scenarios: [scenario]
    journeys: [UJ-01]
    requirements: [FR-01]
    merge: {mode: stacked, target: main, after: [contract]}
    checks: [{name: check, command: 'true'}]
    evidence: {required: [evidence]}
    review: {question: question, decision_point: point}
""",
        encoding="utf-8",
    )

    config = harness.load_config(manifest, tmp_path)

    assert [track.capability_id for track in config.tracks] == ["mcp", "mcp"]
    assert config.tracks[1].merge.after == ("contract",)


def test_product_intent_render_and_review_gate(tmp_path: Path) -> None:
    """Product decisions render clearly and require explicit human acceptance."""
    manifest = tmp_path / "tracks.yaml"
    manifest.write_text(
        """version: 1
repository:
  base_branch: main
  worktrees_dir: .worktrees
  state_dir: .state
"""
        + MINIMAL_INTENT
        + """tracks:
  - id: example
    title: Example
    user_outcome: outcome
    instrumental_purpose: purpose
    scope: [scope]
    branch: dev/example
    depends_on: []
    serves: [decision]
    scenarios: [scenario]
    journeys: [UJ-01]
    requirements: [FR-01]
    checks: [{name: check, command: 'true'}]
    evidence: {required: [evidence]}
    review: {question: question, decision_point: point}
""",
        encoding="utf-8",
    )
    config = harness.load_config(manifest, tmp_path)

    rendered = harness.render_intent(config)

    assert "mission" in rendered
    assert "decision statement" in rendered
    assert "desired outcome" in rendered
    assert harness.product_intent_status(config) == "needs-review"
    harness.record_intent_review(config, "accept", "reviewed for the example")
    assert harness.product_intent_status(config) == "accept"
    (tmp_path / "intent.md").write_text(MINIMAL_INTENT_SOURCE + "\nrevision\n", encoding="utf-8")
    assert harness.product_intent_status(config) == "needs-review"


def test_current_state_evidence_detects_stale_and_contradictory_sources(tmp_path: Path) -> None:
    """Current-state review blocks stale or contradictory canonical evidence."""
    current_state = tmp_path / "current_state.md"
    current_state.write_text(
        f"# Current\nLast reviewed: {datetime.now(UTC).date().isoformat()}\nrequired\n",
        encoding="utf-8",
    )
    manifest = tmp_path / "tracks.yaml"
    manifest.write_text(
        """version: 1
repository:
  base_branch: main
  worktrees_dir: .worktrees
  state_dir: .state
current_state:
  path: current_state.md
  max_age_days: 14
  required_markers: [required]
  forbidden_markers: [contradiction]
"""
        + MINIMAL_INTENT
        + """tracks:
  - id: example
    title: Example
    user_outcome: outcome
    instrumental_purpose: purpose
    scope: [scope]
    branch: dev/example
    depends_on: []
    serves: [decision]
    scenarios: [scenario]
    journeys: [UJ-01]
    requirements: [FR-01]
    checks: [{name: check, command: 'true'}]
    evidence: {required: [evidence]}
    review: {question: question, decision_point: point}
""",
        encoding="utf-8",
    )
    config = harness.load_config(manifest, tmp_path)

    assert harness.current_state_status(config)["status"] == "fresh"

    current_state.write_text(
        f"# Current\nLast reviewed: {(datetime.now(UTC).date() - timedelta(days=15)).isoformat()}\nrequired\n",
        encoding="utf-8",
    )
    assert harness.current_state_status(config)["status"] == "stale"

    current_state.write_text(
        f"# Current\nLast reviewed: {datetime.now(UTC).date().isoformat()}\nrequired\ncontradiction\n",
        encoding="utf-8",
    )
    assert harness.current_state_status(config)["status"] == "contradictory"

    today = datetime.now(UTC).date().isoformat()
    for value in ("2026-02-30", today + "\nLast reviewed: " + today):
        current_state.write_text(f"Last reviewed: {value}\nrequired\n", encoding="utf-8")
        assert harness.current_state_status(config)["status"] == "unreviewed"


def test_database_identity_is_unique_and_guarded() -> None:
    """Long track names and similar slugs cannot alias another database."""
    names = set()
    for item in ("a-b", "a_b", "x" * 100):
        tree = harness.Worktree(item, "branch", "/path", "/git/item")
        assert len(tree.name("test")) <= 63
        names.update(tree.name(mode) for mode in ("dev", "test"))
    assert len(names) == 6


def test_manifest_rejects_dependency_cycles(tmp_path: Path) -> None:
    """A cyclic track graph fails before any worktree can be created."""
    manifest = tmp_path / "tracks.yaml"
    manifest.write_text(
        """version: 1
repository:
  base_branch: main
  worktrees_dir: .worktrees
  state_dir: .state
"""
        + MINIMAL_INTENT
        + """
tracks:
  - id: a
    title: A
    user_outcome: outcome
    instrumental_purpose: purpose
    scope: [scope]
    branch: dev/a
    depends_on: [b]
    serves: [decision]
    scenarios: [scenario]
    journeys: [UJ-01]
    requirements: [FR-01]
    checks: [{name: check, command: 'true'}]
    evidence: {required: [evidence]}
    review: {question: question, decision_point: point}
  - id: b
    title: B
    user_outcome: outcome
    instrumental_purpose: purpose
    scope: [scope]
    branch: dev/b
    depends_on: [a]
    serves: [decision]
    scenarios: [scenario]
    journeys: [UJ-01]
    requirements: [FR-01]
    checks: [{name: check, command: 'true'}]
    evidence: {required: [evidence]}
    review: {question: question, decision_point: point}
""",
        encoding="utf-8",
    )

    with pytest.raises(harness.HarnessError, match="cycle"):
        harness.load_config(manifest, tmp_path)


def test_start_and_review_bind_local_state_to_track(tmp_path: Path) -> None:
    """Starting a track creates an isolated branch and review persists locally."""
    repository = tmp_path / "repo"
    repository.mkdir()
    _write_intent_source(repository)
    _git(repository, "init", "-b", "main")
    _git(repository, "config", "user.email", "test@example.com")
    _git(repository, "config", "user.name", "Test")
    (repository / "README.md").write_text("seed\n", encoding="utf-8")
    _git(repository, "add", "README.md")
    _git(repository, "commit", "-m", "seed")
    manifest = repository / "tracks.yaml"
    manifest.write_text(
        """version: 1
repository:
  base_branch: main
  worktrees_dir: .worktrees
  state_dir: .state
"""
        + MINIMAL_INTENT
        + """
tracks:
  - id: example
    title: Example
    user_outcome: outcome
    instrumental_purpose: purpose
    scope: [scope]
    branch: dev/example
    depends_on: []
    serves: [decision]
    scenarios: [scenario]
    journeys: [UJ-01]
    requirements: [FR-01]
    checks: [{name: check, command: 'true'}]
    evidence: {required: [evidence]}
    review: {question: question, decision_point: point}
""",
        encoding="utf-8",
    )
    config = harness.load_config(manifest, repository)

    worktree = harness.start_track(config, "example")
    harness.record_review(config, "example", "continue", "keep the slice narrow")
    status = harness.track_status(config, config.tracks[0])

    assert worktree.exists()
    assert status["phase"] == "needs-check"
    assert status["state"]["human_review"]["decision"] == "continue"

    harness.run_checks(config, "example", "focused")
    harness.record_review(config, "example", "merge", "the focused check passed")
    assert harness.track_status(config, config.tracks[0])["phase"] == "needs-review"
    harness.record_intent_review(config, "accept", "the baseline is understood")
    assert harness.track_status(config, config.tracks[0])["phase"] == "ready-for-integration"
    changes = worktree / "pending"
    changes.write_text("pending", encoding="utf-8")
    assert harness.track_status(config, config.tracks[0])["phase"] == "invalid-worktree"
    with pytest.raises(harness.HarnessError, match="dirty"):
        harness.run_checks(config, "example", "focused")
    _git(worktree, "add", "pending")
    _git(worktree, "commit", "-m", "successor")
    assert harness.track_status(config, config.tracks[0])["phase"] == "needs-check"
    harness.run_checks(config, "example", "focused")
    assert harness.track_status(config, config.tracks[0])["phase"] == "needs-review"


def test_required_database_pytest_cannot_succeed_by_skipping(tmp_path: Path) -> None:
    """A required database check that returns success via pytest.skip still blocks admission."""
    (tmp_path / "test_example.py").write_text(
        "import pytest\ndef test_example(): pytest.skip('not provisioned')\n", encoding="utf-8"
    )
    check = harness.Check("fixture", f"{sys.executable} -m pytest -qq test_example.py", requires_database=True)
    result = harness._run_with_evidence(check, tmp_path, {"PATH": os.environ["PATH"]})
    assert result.returncode == 1
    assert "skipped" in result.stderr


def test_prepare_copies_tracked_template_without_overwriting_local_file(tmp_path: Path) -> None:
    """Worktree preparation makes ignored local setup reproducible and preserves edits."""
    repository = tmp_path / "repo"
    repository.mkdir()
    _write_intent_source(repository)
    _git(repository, "init", "-b", "main")
    _git(repository, "config", "user.email", "test@example.com")
    _git(repository, "config", "user.name", "Test")
    (repository / "env.template").write_text("TEMPLATE=value\n", encoding="utf-8")
    (repository / "README.md").write_text("seed\n", encoding="utf-8")
    _git(repository, "add", "README.md", "env.template")
    _git(repository, "commit", "-m", "seed")
    manifest = repository / "tracks.yaml"
    manifest.write_text(
        """version: 1
repository:
  base_branch: main
  worktrees_dir: .worktrees
  state_dir: .state
"""
        + MINIMAL_INTENT
        + """tracks:
  - id: example
    title: Example
    user_outcome: outcome
    instrumental_purpose: purpose
    scope: [scope]
    branch: dev/example
    depends_on: []
    serves: [decision]
    scenarios: [scenario]
    journeys: [UJ-01]
    requirements: [FR-01]
    workspace_files:
      - source: env.template
        target: local.env
    checks: [{name: check, command: 'true'}]
    evidence: {required: [evidence]}
    review: {question: question, decision_point: point}
""",
        encoding="utf-8",
    )
    config = harness.load_config(manifest, repository)
    worktree = harness.start_track(config, "example")

    assert (worktree / "local.env").read_text(encoding="utf-8") == "TEMPLATE=value\n"
    assert harness.prepare_track(config, "example") == []
    (worktree / "local.env").write_text("LOCAL=override\n", encoding="utf-8")
    assert harness.prepare_track(config, "example") == []
    assert (worktree / "local.env").read_text(encoding="utf-8") == "LOCAL=override\n"


def test_database_name_alone_does_not_admit_a_postgres_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Historical name-only state cannot grant authority to run a database check."""
    repository = tmp_path / "repo"
    repository.mkdir()
    _write_intent_source(repository)
    _git(repository, "init", "-b", "main")
    _git(repository, "config", "user.email", "test@example.com")
    _git(repository, "config", "user.name", "Test")
    (repository / "README.md").write_text("seed\n", encoding="utf-8")
    _git(repository, "add", "README.md")
    _git(repository, "commit", "-m", "seed")
    manifest = repository / "tracks.yaml"
    manifest.write_text(
        """version: 1
repository:
  base_branch: main
  worktrees_dir: .worktrees
  state_dir: .state
"""
        + MINIMAL_INTENT
        + """
tracks:
  - id: example
    title: Example
    user_outcome: outcome
    instrumental_purpose: purpose
    scope: [scope]
    branch: dev/example
    depends_on: []
    serves: [decision]
    scenarios: [scenario]
    journeys: [UJ-01]
    requirements: [FR-01]
    checks:
      - name: database identity
        profile: postgres
        requires_database: true
        command: test "$PG_TEST_DB" = "trader_example_test"
    evidence: {required: [evidence]}
    review: {question: question, decision_point: point}
""",
        encoding="utf-8",
    )
    monkeypatch.setenv("PG_TEST_DB", "trader_test")
    config = harness.load_config(manifest, repository)
    harness.start_track(config, "example")
    config.state_dir.mkdir(parents=True)
    (config.state_dir / "example.json").write_text(
        json.dumps({"test_environment": {"mode": "database", "database": "trader_example_test"}}),
        encoding="utf-8",
    )

    with pytest.raises(harness.DevelopmentPostgresError, match="provision-db"):
        harness.run_checks(config, "example", "postgres")
    env = harness.check_environment(config, "example", requires_database=False)
    assert "PG_TEST_DB" not in env


def test_service_ports_separate_mode_and_reject_other_track_collisions(tmp_path: Path) -> None:
    """A test Console cannot inherit the development API origin or reserve a peer port."""
    import yaml

    tracks = yaml.safe_load((ROOT / "plans/development_tracks.yaml").read_text())
    ports = {"dev_api": 20811, "dev_console": 20812, "test_api": 20813, "test_console": 20814}
    tracks["tracks"][0]["ports"] = ports
    manifest = tmp_path / "manifest.yaml"
    manifest.write_text(yaml.safe_dump(tracks))
    track = harness.load_config(manifest, ROOT).tracks[0]
    test = harness._service_environment(track, "test")
    dev = harness._service_environment(track, "dev")
    assert dev["PORT"] == "20812" and test["PORT"] == "20814"
    assert dev["TRADER_CONSOLE_API_ORIGIN"] == "http://127.0.0.1:20811"
    assert test["TRADER_CONSOLE_API_ORIGIN"] == "http://127.0.0.1:20813"
    tracks["tracks"][1]["ports"] = dict(ports, dev_api=20815)
    manifest.write_text(yaml.safe_dump(tracks))
    with pytest.raises(harness.HarnessError, match="already assigned"):
        harness.load_config(manifest, ROOT)
