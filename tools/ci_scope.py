"""Select routine development checks or full qualification for a GitHub event."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys


def _git(*args: str) -> bytes:
    return subprocess.run(["git", *args], capture_output=True, check=True).stdout


def _comparison(event: str, ref: str, event_base: str) -> bytes:
    if event == "pull_request" or ref == "refs/heads/develop":
        if re.fullmatch(r"[0-9a-f]{40}", event_base) is None:
            return b""
        base = event_base
        _git("merge-base", "--is-ancestor", base, "HEAD")
    else:
        base = _git("merge-base", "refs/remotes/origin/develop", "HEAD").decode().strip()
    # Keep deleted sources visible across renames and preserve filename boundaries.
    return _git("diff", "--raw", "-z", "--no-renames", "--ignore-submodules=none", base, "HEAD", "--")


def _reader_document(path: Path) -> bool:
    if path.as_posix() in {"README.md", "AGENTS.md"}:
        return True
    if path.suffix != ".md" or path.as_posix() == "docs/product_intent.md":
        return False
    parts = path.parts
    return parts[0] == "docs" or (
        len(parts) >= 3 and parts[0] == "src"
        and (parts[2:] == ("README.md",) or (len(parts) >= 4 and parts[2] == "docs"))
    )


def _focused_tests(paths: list[Path]) -> list[str]:
    selected = {Path("tests/cross_package/boundaries")}
    for path in paths:
        parts = path.parts
        if parts[0] == "tests" and path.match("test_*.py") and path.is_file():
            selected.add(path)
        if len(parts) >= 4 and parts[0] == "src" and path.suffix == ".py":
            context = Path("tests", parts[1], parts[2])
            if context.is_dir() and any(context.rglob("test_*.py")):
                selected.add(context)
    # Pytest should collect each test once when its owning directory is also selected.
    return sorted(str(path) for path in selected if selected.isdisjoint(path.parents))


def select_checks(event: str, ref: str, target: str, event_base: str) -> tuple[str, list[str]]:
    """Choose checks for the destination, then narrow development checks by changed paths.

    Main pushes, promotions targeting main, tags, manual dispatches and unknown
    events use full CI. A development event with unavailable history retains
    the development checks and boundary suite. Only a proven diff of ordinary
    reader documents can take the narrower documentation profile.
    """
    if event == "push":
        if ref == "refs/heads/main" or not ref.startswith("refs/heads/"):
            return "full", []
    elif event == "pull_request":
        if not target or target == "main":
            return "full", []
    else:
        return "full", []

    try:
        raw = _comparison(event, ref, event_base)
    except subprocess.CalledProcessError:
        print("Comparison unavailable. Running development checks.", file=sys.stderr)
        raw = b""
    if not raw:
        return "development", _focused_tests([])

    fields = raw.removesuffix(b"\0").split(b"\0")
    paths = []
    docs_only = True
    for record, name in zip(fields[::2], fields[1::2], strict=True):
        path = Path(os.fsdecode(name))
        old_mode, new_mode = record.removeprefix(b":").split()[:2]
        if {old_mode, new_mode} - {b"000000", b"100644"} or not _reader_document(path):
            docs_only = False
        paths.append(path)
    return ("docs", []) if docs_only else ("development", _focused_tests(paths))


def main() -> int:
    """Emit GitHub job outputs or run the selected local pytest paths on a development event."""
    if sys.argv[1:] == ["--run-focused"]:
        targets = json.loads(os.environ["CI_TEST_TARGETS"])
        if not targets or not all(isinstance(item, str) and item.startswith("tests/") for item in targets):
            raise ValueError("Expected development test paths under tests/")
        return subprocess.call([sys.executable, "-m", "pytest", "-m", "not postgres", "-q", "--", *targets])

    profile, targets = select_checks(
        os.environ["GITHUB_EVENT_NAME"], os.environ["GITHUB_REF"],
        os.environ.get("GITHUB_BASE_REF", ""), os.environ.get("CI_COMPARE_BASE", ""),
    )
    print(f"Selected {profile} CI", *targets)
    if output := os.environ.get("GITHUB_OUTPUT"):
        with Path(output).open("a", encoding="utf-8") as stream:
            print(f"profile={profile}", file=stream)
            print(f"targets={json.dumps(targets)}", file=stream)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
