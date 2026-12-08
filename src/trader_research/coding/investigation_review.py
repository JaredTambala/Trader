"""Publish read-only, exact-revision replay material alongside the agent's live source."""

from collections.abc import Mapping
from hashlib import sha256
import json
import os
from pathlib import Path
from stat import S_IXUSR
import tempfile

from trader_research.experiments.implementations.isolation import bar_signal, named_signal
from trader_research.foundation.signal_callers import BAR_VALIDATOR
from trader_research.foundation import bar_scores
from trader_research.governance.orchestration.component_decisions import ComponentBrief
from trader_research.methodology.numerical_conformance import VALIDATOR


def editor_revision(root: Path, brief: ComponentBrief) -> Path:
    """Prepare one accepted revision for local replay without putting answers in the candidate package."""
    manifest = brief.reference_cases
    if manifest.get("validator") not in (VALIDATOR, BAR_VALIDATOR):
        return root
    directory = root / manifest["definition_id"]
    if directory.parent != root or directory.resolve() != directory:
        raise ValueError("Invalid investigation revision directory.")
    directory.mkdir(parents=True, exist_ok=True)
    evidence = {key: manifest[key] for key in ("definition_id", "definition_digest", "cases", "rejections")}
    seed = brief.definition.to_dict()["field_origins"].get("implementation_seed")
    if seed:
        saved = directory / "draft-source.py"
        if saved.is_symlink() or not saved.is_file() or sha256(saved.read_bytes()).hexdigest() != seed["reference"]:
            raise ValueError("Reopen the original investigation to recover the exact researcher implementation.")
        evidence["implementation_seed"] = seed["reference"]
    if isinstance(manifest["provenance"], Mapping):
        evidence.update(provenance=dict(manifest["provenance"]), numeric_policy=manifest["numeric_policy"])
    evidence.update(pins=brief.pins.model_dump(mode="json"), parameters=brief.definition.to_dict()["parameters"])
    bar = manifest["validator"] == BAR_VALIDATOR
    if bar:
        evidence.update(validator=BAR_VALIDATOR, score_comparison=manifest["score_comparison"], parameters={"window": brief.definition.to_dict()["input_contract"]["history_sessions"]})
    adapter_path = Path(bar_signal.__file__) if bar else Path(named_signal.__file__)
    files = {"review.json": json.dumps(evidence, sort_keys=True, indent=2).encode(),
             adapter_path.name: adapter_path.read_bytes(),
             "rerun.py": Path(__file__).with_name("rerun_numerical.py").read_bytes()}
    if bar:
        files["bar_scores.py"] = Path(bar_scores.__file__).read_bytes()
    for name, content in files.items():
        target = directory / name
        if target.is_symlink():
            raise ValueError("The revision contains an unexpected linked file.")
        launcher = name == "rerun.py"
        if target.exists() and target.read_bytes() == content:
            if not launcher or target.stat().st_mode & S_IXUSR:
                continue
        with tempfile.NamedTemporaryFile(dir=directory, delete=False) as tmp:
            tmp.write(content)
        try:
            if name == "review.json" and target.exists() and target.read_bytes() != content:
                raise ValueError("A different independent case set already exists for this workspace revision.")
            if launcher:
                Path(tmp.name).chmod(0o700)
            os.replace(tmp.name, target)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    return directory
