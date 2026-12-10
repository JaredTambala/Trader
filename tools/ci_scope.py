"""Select the GitHub Actions profile from the complete change under review.

Run from the checked-out repository. Only a nonempty diff of ordinary reader
documents can take the documentation profile. Unknown revisions and event types
retain the full CI workflow.
"""

from __future__ import annotations

import os
import re
from pathlib import PurePosixPath
import subprocess
import sys


def _git(*args: str) -> bytes:
    return subprocess.run(
        ["git", *args], capture_output=True, check=True,
    ).stdout


def _reader_document(name: bytes) -> bool:
    path = PurePosixPath(os.fsdecode(name))
    if path in (PurePosixPath("README.md"), PurePosixPath("AGENTS.md")):
        return True
    if path.suffix != ".md" or path == PurePosixPath("docs/product_intent.md"):
        return False
    parts = path.parts
    if parts[0] == "docs":
        return True
    return len(parts) >= 3 and parts[0] == "src" and (
        parts[2:] == ("README.md",) or (len(parts) >= 4 and parts[2] == "docs")
    )


def select_profile(event: str, ref: str, default_branch: str, event_base: str) -> str:
    """Return docs for a proven documentation-only diff, otherwise full.

    Pull requests use the event's base and checked-out merge result. An ordinary
    branch push includes the whole branch since divergence from the default
    branch, even when the last commit only touched a README. A default-branch
    push covers everything introduced since its previous tip.
    """
    if event not in {"push", "pull_request"} or not default_branch:
        return "full"
    if event == "push" and not ref.startswith("refs/heads/"):
        return "full"

    try:
        if event == "push" and ref != f"refs/heads/{default_branch}":
            base = _git("merge-base", f"refs/remotes/origin/{default_branch}", "HEAD").decode().strip()
        else:
            if re.fullmatch(r"[0-9a-f]{40}", event_base) is None:
                return "full"
            base = event_base
            _git("merge-base", "--is-ancestor", base, "HEAD")
        # Report both sides of renames and preserve filename boundaries.
        changes = _git("diff", "--raw", "-z", "--no-renames", "--ignore-submodules=none", base, "HEAD", "--")
    except subprocess.CalledProcessError:
        print("Git could not establish the comparison. Selecting full CI.", file=sys.stderr)
        return "full"

    if not changes:
        return "full"
    fields = changes.removesuffix(b"\0").split(b"\0")
    for record, name in zip(fields[::2], fields[1::2], strict=True):
        old_mode, new_mode = record.removeprefix(b":").split()[:2]
        if {old_mode, new_mode} - {b"000000", b"100644"} or not _reader_document(name):
            return "full"
    return "docs"


if __name__ == "__main__":
    print(select_profile(
        os.environ["GITHUB_EVENT_NAME"], os.environ["GITHUB_REF"],
        os.environ["CI_DEFAULT_BRANCH"], os.environ.get("CI_COMPARE_BASE", ""),
    ))
