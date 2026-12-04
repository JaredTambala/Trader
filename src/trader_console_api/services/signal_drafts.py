"""Bridge an owned numerical revision to the two files in its local investigation editor."""

from dataclasses import replace
from hashlib import sha256
import os
from pathlib import Path
import stat
import tempfile

from trader_research.coding.signal_draft import check_draft, definition_file, draft_definition
from trader_research.experiments.implementations.component_binding import load_component_record
from trader_research.governance import ComponentDecisionConflict
from trader_research.methodology.components import ComponentDefinition
from trader_research.methodology.numerical_review import numerical_review

from ..repositories.research_authoring import ResearchAuthoringSession
from ..research_authoring_contracts import DraftComparison, SignalDraftRequest, SignalDraftView


def draft_base(session: ResearchAuthoringSession, request: SignalDraftRequest) -> tuple[ComponentDefinition, bytes]:
    """Read an owned base and checked code, falling back to its predecessor for a new proposal."""
    state = session.decisions.read(request.working_id)
    base = session.decisions.evidence.get_definition(request.base_ref)
    if not isinstance(base, ComponentDefinition):
        raise ValueError("The editor requires a complete component definition.")
    numerical_review(base)
    if request.action == "prepare" and state.definition_ref != request.base_ref:
        raise ComponentDecisionConflict("Make this version current before saving a successor.")
    for reference in (request.base_ref, base.predecessor):
        if reference is None:
            break
        decision = next((r.command for r in reversed(state.receipts)
                         if r.command.definition_ref == reference and r.command.action in {"adopt", "reject"}), None)
        implementation = decision.implementation_ref if decision and decision.action == "adopt" else next(
            (a.implementation_ref for a in reversed(state.attempts)
             if a.pins.definition_ref == reference and a.status == "completed"), None)
        if implementation:
            record = load_component_record(session.decisions.artifacts, implementation,
                                           expected_type="implementation_version", requested_by=state.requested_by,
                                           scope_id=state.scope_id)
            return base, record.payload["source_code"].encode()
        if reference == request.base_ref and "implementation_seed" in base.field_origins:
            return base, b""
    return base, b""


def _read(directory: int, name: str) -> bytes:
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, "rb") as stream:
        meta = os.fstat(fd)
        if not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1:
            raise ValueError(f"Save {name} as a regular file.")
        data = stream.read(128001)
    if len(data) > 128000:
        raise ValueError(f"{name} exceeds the 128 KB draft limit.")
    data.decode("utf-8")
    return data


def _snapshot(folder: Path) -> tuple[bytes, bytes]:
    directory = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        return _read(directory, "definition.py"), _read(directory, "implementation.py")
    finally:
        os.close(directory)


def _open(folder: Path, base: ComponentDefinition, source: bytes) -> None:
    if folder.exists():
        return
    # Stage both files outside the editor mount, then publish the directory in one rename.
    with tempfile.TemporaryDirectory(dir=folder.parent.parent) as tmp:
        staged = Path(tmp) / "draft"
        staged.mkdir(mode=0o700)
        (staged / "definition.py").write_text(definition_file(base))
        (staged / "implementation.py").write_bytes(source)
        try:
            staged.rename(folder)
        except OSError:
            if not folder.is_dir():
                raise


def signal_draft(workspace: Path, trusted: Path, image: str, request: SignalDraftRequest,
                 base: ComponentDefinition, initial: bytes) -> SignalDraftView:
    """Preview or explicitly test the saved bytes. Only prepare freezes an edited source."""
    if workspace.resolve() != workspace or trusted.resolve() != trusted:
        raise ValueError("Investigation directories changed. Reconnect the editor.")
    seed = base.field_origins.get("implementation_seed")
    if seed and not initial:
        initial = (trusted / base.definition_id / "draft-source.py").read_bytes()
        if sha256(initial).hexdigest() != seed["reference"]:
            raise ValueError("The saved researcher source does not match this revision.")
    folder = workspace / f"draft_{base.definition_id}_{sha256(initial).hexdigest()[:12]}"
    if request.action == "open":
        _open(folder, base, initial)
    meaning, source = _snapshot(folder)
    source_digest = sha256(source).hexdigest()
    fingerprint = sha256(folder.name.encode() + sha256(meaning).digest() + sha256(source).digest()).hexdigest()
    if request.action in {"check", "prepare"} and request.fingerprint != fingerprint:
        raise ComponentDecisionConflict("The draft changed. Review the updated preview and retry.")
    try:
        proposed = draft_definition(base, request.base_ref, meaning.decode())
    except ValueError as exc:
        raise ValueError(f"Correct {folder.name}/definition.py in Code workspace. {exc}") from exc
    edited = bool(source.strip()) and source != initial
    changed = proposed != base or edited
    if changed:
        origins = dict(proposed.field_origins)
        origins.pop("implementation_seed", None)
        if edited:
            origins["implementation_seed"] = {"origin": "operator_specified", "reference": source_digest}
        proposed = replace(proposed, predecessor=request.base_ref, field_origins=origins)
    comparisons = None
    if request.action == "check":
        if not source.strip():
            raise ValueError("Add a build_component implementation or authorize Engineering on the saved revision.")
        comparisons = [DraftComparison.model_validate(row) for row in check_draft(proposed, source, image)]
    if request.action == "prepare":
        if not changed:
            raise ValueError("Save a change in the editor first.")
        if edited:
            directory = trusted / proposed.definition_id
            directory.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=directory) as tmp:
                tmp.write(source)
                tmp.flush()
                try:
                    os.link(tmp.name, directory / "draft-source.py")
                except FileExistsError:
                    if (directory / "draft-source.py").read_bytes() != source:
                        raise ComponentDecisionConflict("This successor already pins different code.")
    review = numerical_review(proposed)
    if review.selected is None:
        raise ValueError("Select a calculation before previewing the editor draft.")
    return SignalDraftView(folder=folder.name, fingerprint=fingerprint, source_sha256=source_digest,
                           definition=proposed.to_dict(), examples=review.outcomes()[review.selected],
                           changed=changed, edited_code=edited, comparisons=comparisons)
