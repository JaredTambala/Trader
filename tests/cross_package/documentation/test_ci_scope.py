"""Change selection for the hosted CI workflow.

Subject: Choosing documentation, development or full qualification for a GitHub event.
Level: Repository integration.
Collaborators: Real Git histories and the workflow's selector entry point.
Guarantees: The whole proposed change determines scope, including removals and
mode changes. Release qualification follows the merge destination.
Non-goals: Starting hosted runners or qualifying Trader runtime behaviour.
"""

import os
import json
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
    """Create a two-branch repository with distinct development and main references."""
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
    _git("update-ref", "refs/remotes/origin/develop", "HEAD")
    _git("switch", "-qc", "topic")
    return _git("rev-parse", "HEAD")


def _checks(event: str, ref: str, before: str, target: str = "") -> tuple[str, list[str]]:
    output = Path(".git/ci-output").resolve()
    output.write_text("")
    env = dict(os.environ, GITHUB_EVENT_NAME=event, GITHUB_REF=ref, GITHUB_BASE_REF=target, CI_COMPARE_BASE=before, GITHUB_OUTPUT=str(output))
    subprocess.run([sys.executable, str(SELECTOR)], env=env, check=True, capture_output=True)
    fields = dict(line.split("=", 1) for line in output.read_text().splitlines())
    return fields["profile"], json.loads(fields["targets"])


def test_documentation_uses_focused_development_and_full_promotion(base: str) -> None:
    """The same tree takes focused documentation on develop and full qualification on main."""
    Path("docs").mkdir()
    Path("docs/guide with spaces.md").write_text("Research guide\n")
    _git("add", ".")
    _git("commit", "-qm", "docs")
    assert _checks("push", "refs/heads/topic", "0" * 40)[0] == "docs"
    assert _checks("push", "refs/heads/develop", base)[0] == "docs"
    assert _checks("pull_request", "refs/pull/5/merge", base, "develop")[0] == "docs"
    assert _checks("pull_request", "refs/pull/5/merge", base, "main")[0] == "full"
    assert _checks("push", "refs/heads/main", base)[0] == "full"
    assert _checks("workflow_dispatch", "refs/heads/develop", base)[0] == "full"
    assert _checks("push", "refs/tags/v1", base)[0] == "full"


def test_application_changes_select_owning_context_and_changed_tests(base: str) -> None:
    """Select a changed package context once, plus changed tests outside it and boundary checks."""
    for name in ("src/trader/portfolio/target.py", "tests/trader/portfolio/test_target.py", "tests/trader/runtime/test_order.py"):
        path = Path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("pass\n")
    _git("add", ".")
    _git("commit", "-qm", "change portfolio behaviour")
    previous = _git("rev-parse", "HEAD")
    Path("README.md").write_text("Next steps\n")
    _git("commit", "-qam", "describe change")
    expected = ("development", ["tests/cross_package/boundaries", "tests/trader/portfolio", "tests/trader/runtime/test_order.py"])
    assert _checks("push", "refs/heads/topic", previous) == expected
    assert _checks("pull_request", "refs/pull/5/merge", base, "develop") == expected
    assert _checks("push", "refs/heads/develop", base) == expected
    assert _checks("push", "refs/heads/main", base)[0] == "full"


def test_renamed_implementation_remains_an_application_change(base: str) -> None:
    """A rename to Markdown cannot hide the removed Python implementation."""
    Path("docs").mkdir()
    _git("mv", "engine.py", "docs/example.md")
    _git("commit", "-qm", "retire implementation")
    assert _checks("push", "refs/heads/topic", base)[0] == "development"


@pytest.mark.parametrize("name", ["docs/example.ipynb", "docs/product_intent.md", "docs/helper.py", ".github/workflows/ci.yml", "pyproject.toml"])
def test_executable_inputs_use_development_checks(base: str, name: str) -> None:
    """Inputs to builds, runtime and harnesses do not enter the reader-document route."""
    path = Path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("fixture\n")
    _git("add", ".")
    _git("commit", "-qm", "change input")
    assert _checks("push", "refs/heads/develop", base)[0] == "development"


def test_missing_empty_and_mode_changes_still_run_development_checks(base: str) -> None:
    """A non-release branch with uncertain history still runs the fixed boundary suite."""
    expected = ("development", ["tests/cross_package/boundaries"])
    assert _checks("push", "refs/heads/develop", base) == expected
    _git("update-index", "--chmod=+x", "README.md")
    _git("commit", "-qm", "executable README")
    assert _checks("push", "refs/heads/develop", base) == expected
    assert _checks("push", "refs/heads/develop", "0" * 40) == expected
    _git("update-ref", "-d", "refs/remotes/origin/develop")
    assert _checks("push", "refs/heads/topic", base) == expected


def test_workflow_reserves_offline_browser_and_postgres_campaigns_for_full_ci() -> None:
    """Development executes its own tests and the Console unit checks; promotion adds all campaigns."""
    workflow = yaml.load((SELECTOR.parents[1] / ".github/workflows/ci.yml").read_text(), Loader=yaml.BaseLoader)
    assert {"push", "pull_request", "workflow_dispatch"} <= workflow["on"].keys()
    jobs = workflow["jobs"]
    steps = {step["name"]: step for step in jobs["test"]["steps"] if "name" in step}
    assert "if" not in steps["Require a selected CI profile"]
    assert "if" not in steps["Documentation quality gate"]
    assert steps["Focused development tests"]["if"] == "needs.scope.outputs.profile == 'development'"
    assert steps["Offline tests"]["if"] == "needs.scope.outputs.profile == 'full'"
    assert jobs["console"]["if"] == "needs.scope.outputs.profile != 'docs'"
    for step in jobs["console"]["steps"]:
        if "playwright install" in step.get("run", "") or "CONSOLE_BROWSER_TESTS" in step.get("env", {}):
            assert step["if"] == "needs.scope.outputs.profile == 'full'"
    for name in ("uj08-qualification", "uj09-qualification"):
        assert jobs[name]["needs"] == "scope"
        assert jobs[name]["if"] == "needs.scope.outputs.profile == 'full'"
