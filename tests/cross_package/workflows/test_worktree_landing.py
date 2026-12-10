"""Prove landing decisions with a disposable main and real linked worktrees.

Subject: Exact worktree evidence, combined checks and local fast-forward.
Level: Repository workflow integration.
Collaborators: Real Git, harness, YAML manifest and shell checks. Source tasks are fixtures.
Guarantees: Independent passes never hide a combined failure or stale approval.
Non-goals: GitHub publication, human authentication, model execution and database provisioning.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml

from tools import development_harness as harness


ROOT = Path(__file__).resolve().parents[3]


def _git(path: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=path, text=True).strip()


@pytest.fixture
def batch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> harness.HarnessConfig:
    """Create two source branches with a rule that fails when both are present."""
    for name in list(os.environ):
        if name.startswith("GIT_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    _git(tmp_path, "init", "-b", "main")
    _git(tmp_path, "config", "user.name", "Test")
    _git(tmp_path, "config", "user.email", "test@example.com")
    (tmp_path / ".gitignore").write_text(".worktrees/\n.trader-development/\n")
    manifest = yaml.safe_load((ROOT / "plans/development_tracks.yaml").read_text())
    manifest["repository"]["base_branch"] = "main"  # This fixture exercises a release batch.
    intent = manifest["product_intent"]["source"]
    (tmp_path / "docs").mkdir()
    (tmp_path / intent).write_bytes((ROOT / intent).read_bytes())
    (tmp_path / "state.md").write_text(f"Last reviewed: {datetime.now(UTC).date().isoformat()}\n")
    manifest["current_state"] = {"path": "state.md"}
    for name in ("left", "right", "combined"):
        track = dict(manifest["tracks"][0], id=name, branch=f"dev/{name}", workspace_files=[], depends_on=[])
        track["merge"] = {"mode": "independent", "target": "main"}
        track["checks"] = [
            {"name": "source", "command": f"test -f {name}"},
            {"name": "contract", "profile": "compatibility",
             "command": "test -f adapter || test ! -f left || test ! -f right"},
        ]
        if name == "combined":
            track["merge"] = {"mode": "integration", "target": "main", "after": ["left", "right"]}
            track["checks"] = [
                {"name": "connected", "profile": "journey",
                 "command": "test -f left && test -f right && test ! -f .trader-development/pause"},
                {"name": "CI fixture", "profile": "ci", "command": "git diff --check"},
            ]
        manifest["tracks"].append(track)
    (tmp_path / "tracks.yaml").write_text(yaml.safe_dump(manifest))
    _git(tmp_path, "add", ".gitignore", intent, "state.md", "tracks.yaml")
    _git(tmp_path, "commit", "-m", "setup")
    config = harness.load_config(tmp_path / "tracks.yaml", tmp_path)
    harness.record_intent_review(config, "accept", "test intent")
    combined = harness.start_track(config, "combined")
    for name in ("left", "right"):
        source = harness.start_track(config, name)
        (source / name).write_text(name)
        _git(source, "add", name)
        _git(source, "commit", "-m", name)
        harness.run_checks(config, name, "compatibility")
        state = harness.run_checks(config, name, "focused")
        assert len(state["checks"]) == 2 and all(item["returncode"] == 0 for item in state["checks"])
        _git(combined, "merge", "--no-ff", "--no-edit", state["commit"])
    return config


def _repair(batch: harness.HarnessConfig) -> str:
    worktree = batch.worktrees_dir / "combined"
    (worktree / "adapter").write_text("compatible")
    _git(worktree, "add", "adapter")
    _git(worktree, "commit", "-m", "Resolve incompatible contract")
    return _git(worktree, "rev-parse", "HEAD")


def test_independent_passes_do_not_admit_a_failing_combination(batch: harness.HarnessConfig) -> None:
    """Repeat both sources' checks inside the combined worktree, preserving a failure there."""
    result = harness.landing_check(batch, "combined")
    assert len(result["results"]) == 3
    assert result["results"]["combined"][0]["returncode"] == 0
    assert result["results"]["left"][1]["returncode"] != 0
    with pytest.raises(harness.HarnessError, match="incomplete or failed"):
        harness.approve_landing(batch, "combined", result["inputs"]["candidate"], "review")
    assert _git(batch.root, "rev-parse", "HEAD") == result["inputs"]["base"]


def test_approved_candidate_lands_once_and_verification_holds_the_queue(
    batch: harness.HarnessConfig, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fast-forward only the approved SHA and block successors after a failed local smoke test."""
    sha = _repair(batch)
    monkeypatch.chdir(batch.root)
    cli = ["--manifest", "tracks.yaml"]
    assert harness.main([*cli, "landing-check", "combined"]) == 0
    with pytest.raises(harness.HarnessError, match="human approval"):
        harness.land(batch, "combined", sha)
    assert harness.main([*cli, "landing-approve", "combined", "--commit", sha, "--notes", "fixture review"]) == 0
    with harness._exclusive(batch, "main"), pytest.raises(harness.HarnessError, match="busy"):
        harness.land(batch, "combined", sha)
    assert harness.main([*cli, "land", "combined", "--commit", sha]) == 0
    assert _git(batch.root, "rev-parse", "HEAD") == sha
    pause = batch.worktrees_dir / "combined/.trader-development/pause"
    pause.parent.mkdir(exist_ok=True)
    pause.touch()
    with pytest.raises(harness.HarnessError, match="Post-landing"):
        harness.verify_landing(batch, "combined", sha)
    with pytest.raises(harness.HarnessError, match="previous landing"):
        harness.land(batch, "combined", sha)
    with pytest.raises(harness.HarnessError, match="before replacing"):
        harness.landing_check(batch, "combined")
    pause.unlink()
    assert harness.main([*cli, "landing-verify", "combined", "--commit", sha]) == 0
    assert not harness._hold_path(batch).exists()


@pytest.mark.parametrize("change", ["main", "combined", "left", "dirty", "rerun", "pause"])
def test_changed_inputs_block_an_approved_landing(batch: harness.HarnessConfig, change: str) -> None:
    """Refuse changed revisions, reruns, pending work and operator holds after approval."""
    sha = _repair(batch)
    harness.landing_check(batch, "combined")
    harness.approve_landing(batch, "combined", sha, "review")
    if change == "dirty":
        (batch.worktrees_dir / "right/pending").touch()
    elif change == "rerun":
        harness.run_checks(batch, "right", "focused")
    elif change == "pause":
        harness.record_review(batch, "left", "pause", "return to author")
    else:
        path = batch.root if change == "main" else batch.worktrees_dir / change
        _git(path, "commit", "--allow-empty", "-m", "new revision")
    before = _git(batch.root, "rev-parse", "HEAD")
    with pytest.raises(harness.HarnessError):
        harness.land(batch, "combined", sha)
    assert _git(batch.root, "rev-parse", "HEAD") == before


def test_missing_ci_or_wrong_order_blocks_approval(batch: harness.HarnessConfig) -> None:
    """A rehearsal can run without CI, but reversing source order or omitting CI cannot land."""
    sha = _repair(batch)
    candidate = batch.tracks[-1]
    reversed_order = replace(candidate, merge=replace(candidate.merge, after=("right", "left")))
    with pytest.raises(harness.HarnessError, match="declared order"):
        harness.landing_check(replace(batch, tracks=(*batch.tracks[:-1], reversed_order)), "combined")
    partial = replace(batch, tracks=(*batch.tracks[:-1], replace(candidate, checks=candidate.checks[:1])))
    harness.landing_check(partial, "combined")
    with pytest.raises(harness.HarnessError, match="CI profile"):
        harness.approve_landing(partial, "combined", sha, "no CI")
    with pytest.raises(harness.HarnessError, match="Stale"):
        harness.approve_landing(batch, "combined", sha, "different plan")


def test_missing_source_profile_and_declared_ci_failure_each_stop_landing(batch: harness.HarnessConfig) -> None:
    """No result or earlier green profile can stand in for every command required now."""
    sha = _repair(batch)
    *others, left, right, candidate = batch.tracks
    extra = harness.Check("new required check", "true", "extra")
    left = replace(left, checks=(*left.checks, extra))
    ci = harness.Check("failed CI", "false", "ci")
    candidate = replace(candidate, checks=(*candidate.checks, ci))
    plan = replace(batch, tracks=(*others, left, right, candidate))
    harness.run_checks(plan, "left", "extra")
    with pytest.raises(harness.HarnessError, match="every required profile"):
        harness.landing_check(plan, "combined")
    for profile in ("focused", "compatibility"):
        harness.run_checks(plan, "left", profile)
    harness.landing_check(plan, "combined")
    with pytest.raises(harness.HarnessError, match="failed"):
        harness.approve_landing(plan, "combined", sha, "known failure")
