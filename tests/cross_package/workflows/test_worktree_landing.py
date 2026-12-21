"""Prove landing decisions with disposable target branches and real linked worktrees.

Subject: Exact worktree evidence, combined checks and local fast-forward.
Level: Repository workflow integration.
Collaborators: Real Git, harness, YAML and shell checks. A fixture supplies Notion API objects.
Guarantees: Independent passes never hide a combined failure or stale approval.
Non-goals: Authenticating to a live Notion workspace, publishing to GitHub or placing orders.
"""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from tools import development_harness as harness
from tools import notion_scope


ROOT = Path(__file__).resolve().parents[3]
BLOCK_ID = "00000000-0000-4000-8000-000000000002"
PAGE_ID = "3ede5fad-e831-815a-a559-e89534eefe62"
STATE_PAGE_ID = "00000000-0000-4000-8000-000000000003"
REVIEWER_ID = "00000000-0000-4000-8000-000000000004"
VISION_PAGE_ID = "00000000-0000-4000-8000-000000000005"
ITEM_PAGES = {
    "left": "00000000-0000-4000-8000-000000000006",
    "right": "00000000-0000-4000-8000-000000000007",
}
LOCAL_MANIFEST = ".trader-development/landing.yaml"
STATE_REVISION = "2020-01-01T00:00:00.000Z"


@pytest.fixture
def decision_block(monkeypatch):
    """Serve an editable Notion API response without touching a live workspace."""
    block = {
        "id": BLOCK_ID, "object": "block", "parent": {"type": "page_id", "page_id": PAGE_ID},
        "last_edited_by": {"id": REVIEWER_ID},
        "type": "code", "in_trash": False, "archived": False, "has_children": False,
        "last_edited_time": datetime.now(UTC).isoformat(), "code": {"rich_text": []},
    }

    def fetch(endpoint, object_id):
        if endpoint == "blocks" and object_id == BLOCK_ID:
            return block
        if (endpoint, object_id) == ("users", REVIEWER_ID):
            return {"object": "user", "type": "person", "id": REVIEWER_ID}
        assert object_id in {STATE_PAGE_ID, VISION_PAGE_ID, *ITEM_PAGES.values()}
        if endpoint == "markdown":
            return {"object": "page_markdown", "id": object_id, "markdown": "Approved source " + object_id,
                    "truncated": False, "unknown_block_ids": []}
        assert endpoint == "pages"
        return {"object": "page", "id": object_id, "archived": False, "in_trash": False,
                "last_edited_time": STATE_REVISION, "properties": {
                    "Title": {"type": "title", "title": [{"plain_text": "Approved fixture"}]},
                    "Acceptance criteria": {"type": "rich_text", "rich_text": [{"plain_text": "Check the selected profile"}]},
                }}

    monkeypatch.setattr(notion_scope, "_notion_get", fetch)
    return block


def _git(path: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=path, text=True).strip()


@pytest.fixture
def batch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision_block, request) -> harness.HarnessConfig:
    """Create two source branches with a rule that fails when both are present."""
    for name in list(os.environ):
        if name.startswith("GIT_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    target = getattr(request, "param", "main")
    _git(tmp_path, "init", "-b", target)
    _git(tmp_path, "config", "user.name", "Test")
    _git(tmp_path, "config", "--local", "trader.scopeReviewer", REVIEWER_ID)
    _git(tmp_path, "config", "user.email", "test@example.com")
    (tmp_path / ".gitignore").write_text(".worktrees/\n.trader-development/\n")
    manifest = yaml.safe_load((ROOT / "plans/development_tracks.yaml").read_text())
    manifest["vision_page_id"] = VISION_PAGE_ID
    manifest["state_page_id"] = STATE_PAGE_ID
    manifest["repository"]["base_branch"] = target
    for name in ("left", "right", "combined"):
        track = dict(manifest["tracks"][0], id=name, branch=f"dev/{name}", workspace_files=[], depends_on=[])
        if name in ITEM_PAGES:
            track["scope_page_id"] = ITEM_PAGES[name]
        track["merge"] = {"mode": "independent", "target": target}
        track["checks"] = [
            {"name": "source", "command": f"test -f {name}"},
            {"name": "contract", "profile": "compatibility",
             "command": "test -f adapter || test ! -f left || test ! -f right"},
        ]
        if name == "combined":
            track["merge"] = {"mode": "integration", "target": target, "after": ["left", "right"]}
            track["checks"] = [
                {"name": "connected", "profile": "journey" if target == "main" else "focused",
                 "command": 'test "$PYTHONPATH" = "$PWD/src:$PWD" && test -f left && test -f right '
                            '&& test ! -f .trader-development/pause'},
            ]
            if target == "main":
                track["checks"].append({"name": "CI fixture", "profile": "ci", "command": "git diff --check"})
        manifest["tracks"].append(track)
    (tmp_path / LOCAL_MANIFEST).parent.mkdir()
    (tmp_path / LOCAL_MANIFEST).write_text(yaml.safe_dump(manifest))
    _git(tmp_path, "add", ".gitignore")
    _git(tmp_path, "commit", "-m", "setup")
    config = harness.load_config(tmp_path / LOCAL_MANIFEST, tmp_path)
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
    if target == "develop":
        return config
    decision = harness.scope_template(config, "combined")
    assert decision["decision"] == "proposed" and not decision["authority"]
    decision.update(decision="approve", authority="Human approved this fixture")
    decision_block["code"]["rich_text"] = [{"plain_text": json.dumps(decision)}]
    digest = harness.inspect_scope(config, "combined", BLOCK_ID).sha256
    harness.record_scope(config, "combined", BLOCK_ID, digest)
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


@pytest.mark.parametrize("batch", ["main", "develop"], indirect=True)
def test_approved_candidate_lands_once_and_verification_holds_the_queue(
    batch: harness.HarnessConfig, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fast-forward only the approved SHA and block successors after a failed local smoke test."""
    sha = _repair(batch)
    monkeypatch.chdir(batch.root)
    cli = ["--manifest", LOCAL_MANIFEST]
    assert harness.main([*cli, "landing-check", "combined"]) == 0
    with pytest.raises(harness.HarnessError, match="human approval"):
        harness.land(batch, "combined", sha)
    assert harness.main([*cli, "landing-approve", "combined", "--commit", sha, "--notes", "fixture review"]) == 0
    with harness._exclusive(batch, batch.base_branch), pytest.raises(harness.HarnessError, match="busy"):
        harness.land(batch, "combined", sha)
    assert harness.main([*cli, "land", "combined", "--commit", sha]) == 0
    assert _git(batch.root, "rev-parse", "HEAD") == sha
    pause = batch.root / ".trader-development/pause"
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
    landing = harness._read_state(batch, batch.tracks[-1])["landing"]
    assert landing["approval"]["target"] == landing["inputs"]["target"] == batch.base_branch
    assert landing["approval"]["base"] == landing["inputs"]["base"]
    assert [attempt["results"][0]["returncode"] for attempt in landing["verification"]] == [1, 0]


def test_landed_database_journey_stays_in_its_registered_worktree(batch, monkeypatch):
    """Only the worktree holding the private database receipt can exercise the landed database journey."""
    sha = _repair(batch)
    candidate = batch.tracks[-1]
    db = harness.Check(
        "private test store",
        'test "$(git branch --show-current)" = dev/combined && test "$PYTHONPATH" = "$PWD/src:$PWD"',
        "journey", requires_database=True,
    )
    track = replace(candidate, checks=(*candidate.checks, db))
    config = replace(batch, tracks=(*batch.tracks[:-1], track))

    def database(tree, mode):
        assert Path(tree.path) == config.worktrees_dir / "combined" and mode == "test"
        return SimpleNamespace(port=5432, name="fixture", password="fixture")

    monkeypatch.setattr(harness, "load_database", database)
    harness.landing_check(config, "combined")
    harness.approve_landing(config, "combined", sha, "fixture approval")
    harness.land(config, "combined", sha)
    harness.verify_landing(config, "combined", sha)
    assert not harness._hold_path(config).exists()


@pytest.mark.parametrize("batch", ["develop"], indirect=True)
def test_develop_approval_cannot_move_to_another_target_or_a_new_base(batch):
    """A focused check belongs to one develop tip, even when main names the same revision."""
    sha = _repair(batch)
    harness.record_review(batch, "left", "merge", "reviewed in chat")
    left = next(track for track in batch.tracks if track.track_id == "left")
    assert harness.track_status(batch, left)["phase"] == "ready-for-integration"
    harness.landing_check(batch, "combined")
    with pytest.raises(harness.HarnessError, match="approval reference"):
        harness.approve_landing(batch, "combined", sha, " ")
    harness.approve_landing(batch, "combined", sha, "local test decision")
    _git(batch.root, "switch", "-c", "main")
    with pytest.raises(harness.HarnessError, match="Expected develop"):
        harness.land(batch, "combined", sha)
    with pytest.raises(harness.HarnessError, match="matching"):
        harness.land(replace(batch, base_branch="main"), "combined", sha)
    _git(batch.root, "switch", "develop")
    _git(batch.root, "commit", "--allow-empty", "-m", "target moved")
    changed = _git(batch.root, "rev-parse", "HEAD")
    with pytest.raises(harness.HarnessError):
        harness.land(batch, "combined", sha)
    assert _git(batch.root, "rev-parse", "HEAD") == changed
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

@pytest.mark.parametrize("change", ["edited", "moved", "archived", "scope", "revoked", "expired", "removed", "state-revised", "bot-edited", "wrong-authority", "bot-account"])
def test_changed_notion_evidence_blocks_land(batch, decision_block, change, monkeypatch):
    """After candidate approval a remote revision, withdrawal or missing record blocks the fast-forward."""
    sha = _repair(batch)
    harness.landing_check(batch, "combined")
    harness.approve_landing(batch, "combined", sha, "fixture commit approval")
    if change == "edited":
        decision_block["last_edited_time"] = "2020-01-02T10:00:00Z"
    elif change == "moved":
        decision_block["parent"]["page_id"] = BLOCK_ID
    elif change == "archived":
        decision_block["archived"] = True
    elif change == "bot-edited":
        decision_block["last_edited_by"] = {"id": BLOCK_ID}
    elif change == "wrong-authority":
        _git(batch.root, "config", "--unset", "trader.scopeReviewer")
    elif change == "bot-account":
        fetch = notion_scope._notion_get
        def impersonated(endpoint, object_id):
            payload = fetch(endpoint, object_id)
            if endpoint == "users":
                payload["type"] = "bot"
            return payload
        monkeypatch.setattr(notion_scope, "_notion_get", impersonated)
    elif change == "removed":
        def missing(endpoint, object_id):
            raise notion_scope.ScopeError("Notion scope decision unavailable (HTTP 404)")
        monkeypatch.setattr(notion_scope, "_notion_get", missing)
    elif change == "state-revised":
        fetch = notion_scope._notion_get
        def changed_state(endpoint, object_id):
            payload = fetch(endpoint, object_id)
            if endpoint == "pages":
                payload["last_edited_time"] = "2020-02-02T00:00:00.000Z"
            return payload
        monkeypatch.setattr(notion_scope, "_notion_get", changed_state)
    else:
        span = decision_block["code"]["rich_text"][0]
        record = json.loads(span["plain_text"])
        if change == "revoked":
            record["decision"] = "revisit"
        elif change == "scope":
            record["scope"] = ["right", "left", "combined"]
        else:
            record["reviewed_on"] = (datetime.now(UTC).date() - timedelta(days=15)).isoformat()
        span["plain_text"] = json.dumps(record)
    before = _git(batch.root, "rev-parse", "HEAD")
    with pytest.raises(harness.HarnessError):
        harness.land(batch, "combined", sha)
    assert _git(batch.root, "rev-parse", "HEAD") == before


def test_missing_or_unreviewed_scope_blocks_candidate_approval(batch, monkeypatch):
    """A passing candidate requires a fresh digest from a human review of the right Notion block."""
    sha = _repair(batch)
    monkeypatch.chdir(batch.root)
    cli = ["--manifest", LOCAL_MANIFEST]
    track = batch.tracks[-1]
    state = harness._read_state(batch, track)
    del state["scope_review"]
    harness._write_state(batch, track, state)
    assert harness.main([*cli, "landing-check", "combined"]) == 0
    assert harness.main([*cli, "landing-approve", "combined", "--commit", sha, "--notes", "test"]) == 2
    args = ["combined", "--block-id", BLOCK_ID]
    assert harness.main([*cli, "scope-template", "combined"]) == 0
    assert harness.main([*cli, "inspect-scope", *args]) == 0
    assert harness.main([*cli, "review-scope", *args, "--sha256", "a" * 64]) == 2
    digest = harness.inspect_scope(batch, "combined", BLOCK_ID).sha256
    assert harness.main([*cli, "review-scope", *args, "--sha256", digest]) == 0
    assert harness.main([*cli, "land", "combined", "--commit", sha]) == 2
    assert harness.main([*cli, "landing-approve", "combined", "--commit", sha, "--notes", "fixture approval"]) == 0

def test_source_track_readiness_requires_a_matching_scoped_decision(batch, decision_block):
    """An individual source becomes ready only with its own reviewed checks, commit and human scope."""
    track = next(track for track in batch.tracks if track.track_id == "left")
    harness.record_review(batch, "left", "merge", "source reviewed")
    assert harness.track_status(batch, track)["phase"] == "needs-review"
    with pytest.raises(harness.HarnessError, match="exact ordered"):
        harness.inspect_scope(batch, "left", BLOCK_ID)
    span = decision_block["code"]["rich_text"][0]
    record = json.loads(span["plain_text"])
    record["scope"] = ["left"]
    record["sources"]["items"].pop("right")
    span["plain_text"] = json.dumps(record)
    digest = harness.inspect_scope(batch, "left", BLOCK_ID).sha256
    harness.record_scope(batch, "left", BLOCK_ID, digest)
    assert harness.track_status(batch, track)["phase"] == "ready-for-integration"

@pytest.mark.parametrize("change", ["vision", "item-body", "acceptance", "truncated", "unknown", "property-limit", "concurrent"])
def test_independent_substantive_scope_edits_block_land(batch, monkeypatch, change):
    """Changing authoritative prose or criteria blocks a previously approved exact candidate."""
    sha = _repair(batch)
    harness.landing_check(batch, "combined")
    harness.approve_landing(batch, "combined", sha, "approved before the external change")
    previous = notion_scope._notion_get
    reads = 0

    def changed(endpoint, page):
        nonlocal reads
        result = previous(endpoint, page)
        if endpoint == "blocks" and change == "concurrent":
            reads += 1
            if reads == 2:
                return dict(result, in_trash=True)
        if change == "property-limit" and (endpoint, page) == ("pages", ITEM_PAGES["left"]):
            result["properties"]["Acceptance criteria"]["rich_text"] *= 25
        if (change == "vision" and (endpoint, page) == ("markdown", VISION_PAGE_ID)
                or change == "item-body" and (endpoint, page) == ("markdown", ITEM_PAGES["left"])):
            result["markdown"] += " Altered requirement."
        if (endpoint, page) == ("pages", ITEM_PAGES["right"]) and change == "acceptance":
            result["properties"]["Acceptance criteria"]["rich_text"] = [{"plain_text": "Different tests required"}]
        if (endpoint, page) == ("markdown", ITEM_PAGES["right"]):
            if change == "truncated":
                result["truncated"] = True
            elif change == "unknown":
                result["unknown_block_ids"] = [BLOCK_ID]
        return result

    monkeypatch.setattr(notion_scope, "_notion_get", changed)
    before = _git(batch.root, "rev-parse", "HEAD")
    with pytest.raises(harness.HarnessError):
        harness.land(batch, "combined", sha)
    assert _git(batch.root, "rev-parse", "HEAD") == before


@pytest.mark.parametrize("age,declared_age", [(15, 0), (15, 15), (0, 1)])
def test_claimed_review_date_requires_a_recent_matching_notion_edit(batch, decision_block, age, declared_age):
    """A fresh date pasted into old authenticated content cannot renew review."""
    now = datetime.now(UTC)
    decision_block["last_edited_time"] = (now - timedelta(days=age)).isoformat()
    span = decision_block["code"]["rich_text"][0]
    record = json.loads(span["plain_text"])
    record["reviewed_on"] = (now - timedelta(days=declared_age)).date().isoformat()
    span["plain_text"] = json.dumps(record)
    with pytest.raises(harness.HarnessError, match="date|stale"):
        harness.inspect_scope(batch, "combined", BLOCK_ID)
