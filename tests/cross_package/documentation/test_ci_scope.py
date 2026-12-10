"""Change selection for the hosted CI workflow.

Subject: Choosing documentation checks or full qualification for a GitHub event.
Level: Repository integration.
Collaborators: Real Git histories and the workflow's selector entry point.
Guarantees: The whole proposed change determines scope, including removals and
mode changes. Missing history and manual runs retain the full suite.
Non-goals: Starting hosted runners or qualifying Trader runtime behaviour.
"""

import os
from pathlib import Path
import subprocess
import sys

import pytest
import yaml


SELECTOR = Path(__file__).resolve().parents[3] / "tools" / "ci_scope.py"


def _git(*args: str) -> str:
    return subprocess.check_output(["git", *args], text=True).strip()


@pytest.fixture
def base(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """Create a two-branch repository with its base recorded in origin/main."""
    monkeypatch.chdir(tmp_path)
    for key in list(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    _git("init", "-q", "-b", "main")
    _git("config", "user.email", "ci@example.invalid")
    _git("config", "user.name", "CI fixture")
    Path("README.md").write_text("Trader\n")
    Path("engine.py").write_text("pass\n")
    _git("add", ".")
    _git("commit", "-qm", "base")
    _git("update-ref", "refs/remotes/origin/main", "HEAD")
    _git("switch", "-qc", "topic")
    return _git("rev-parse", "HEAD")


def _profile(event: str, ref: str, before: str) -> str:
    env = dict(os.environ, GITHUB_EVENT_NAME=event, GITHUB_REF=ref, CI_DEFAULT_BRANCH="main", CI_COMPARE_BASE=before)
    return subprocess.check_output([sys.executable, str(SELECTOR)], env=env, text=True).strip()


def test_documentation_push_pr_and_publication(base: str) -> None:
    """Choose documentation checks for an ordinary guide, including a new branch push."""
    Path("docs").mkdir()
    Path("docs/guide with spaces.md").write_text("Research guide\n")
    _git("add", ".")
    _git("commit", "-qm", "docs")
    assert _profile("push", "refs/heads/topic", "0" * 40) == "docs"
    assert _profile("pull_request", "refs/pull/5/merge", base) == "docs"
    assert _profile("push", "refs/heads/main", base) == "docs"
    assert _profile("workflow_dispatch", "refs/heads/main", base) == "full"
    assert _profile("push", "refs/tags/v1", base) == "full"


def test_branch_includes_earlier_code_and_both_sides_of_rename(base: str) -> None:
    """A docs-only last commit cannot conceal earlier code or a removed executable input."""
    Path("docs").mkdir()
    _git("mv", "engine.py", "docs/example.md")
    _git("commit", "-qm", "retire implementation")
    previous = _git("rev-parse", "HEAD")
    Path("README.md").write_text("Next steps\n")
    _git("commit", "-qam", "describe change")
    assert _profile("push", "refs/heads/topic", previous) == "full"
    assert _profile("pull_request", "refs/pull/5/merge", base) == "full"
    assert _profile("push", "refs/heads/main", base) == "full"


@pytest.mark.parametrize("name", ["docs/example.ipynb", "docs/product_intent.md", "docs/helper.py", ".github/workflows/ci.yml", "pyproject.toml"])
def test_executable_inputs_and_unknown_paths_get_full_coverage(base: str, name: str) -> None:
    """Preserve full coverage for build inputs, notebooks, harness inputs and workflow changes."""
    path = Path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("fixture\n")
    _git("add", ".")
    _git("commit", "-qm", "change input")
    assert _profile("push", "refs/heads/topic", base) == "full"


def test_missing_empty_and_non_regular_comparisons_keep_full_ci(base: str) -> None:
    """Missing history, an empty diff, or an executable README selects full CI."""
    assert _profile("push", "refs/heads/main", base) == "full"
    _git("update-index", "--chmod=+x", "README.md")
    _git("commit", "-qm", "executable README")
    assert _profile("push", "refs/heads/main", base) == "full"
    assert _profile("push", "refs/heads/main", "0" * 40) == "full"
    _git("update-ref", "-d", "refs/remotes/origin/main")
    assert _profile("push", "refs/heads/topic", base) == "full"


def test_workflow_keeps_the_documentation_gate_for_both_profiles() -> None:
    """Both profiles build and verify the manual; full runs also execute the qualification jobs."""
    workflow_path = SELECTOR.parents[1] / ".github/workflows/ci.yml"
    workflow = yaml.load(workflow_path.read_text(), Loader=yaml.BaseLoader)
    assert {"push", "pull_request", "workflow_dispatch"} <= workflow["on"].keys()
    jobs = workflow["jobs"]
    assert jobs["test"]["needs"] == "scope"
    steps = {step["name"]: step for step in jobs["test"]["steps"] if "name" in step}
    for name in ("Build documentation site", "Validate Mermaid diagrams", "Documentation quality gate", "Verify packaged documentation"):
        assert "if" not in steps[name]
    for name in ("Offline tests", "Ruff", "Mypy"):
        assert steps[name]["if"] == "needs.scope.outputs.profile != 'docs'"
    for name in ("console", "uj08-qualification", "uj09-qualification"):
        assert jobs[name]["needs"] == "scope"
        assert "needs.scope.outputs.profile != 'docs'" in jobs[name]["if"]
