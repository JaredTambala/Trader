"""Preview numerical meaning as data and check researcher code in a disposable local container."""

import ast
import json
from pathlib import Path
from pprint import pformat
import tempfile

from trader_research.experiments.implementations.isolation import named_signal
from trader_research.foundation import ArtifactReference
from trader_research.methodology import numerical_conformance, numerical_reference
from trader_research.methodology.components import ComponentDefinition
from trader_research.methodology.numerical_review import numerical_blockers, numerical_review

from .workspace import DockerContainerRunner


def _fields(definition: ComponentDefinition) -> dict:
    params = definition.to_dict()["parameters"]
    variant = next((v for v in params["variants"] if v["key"] == params["selected"]), None)
    if variant is None:
        raise ValueError("Select a calculation before opening its draft.")
    return {
        "raw": variant["raw"], "score": variant["score"], "label": variant["label"],
        "history_sessions": definition.input_contract["history_sessions"],
        "horizon_sessions": definition.input_contract["horizon_sessions"],
        "observations": params["observations"], "examples": params["examples"],
        "purpose": definition.purpose, "source_notes": list(definition.evidence_notes),
    }


def definition_file(definition: ComponentDefinition) -> str:
    """Render the selected meaning as bounded, editable assignments."""
    lines = [
        "# Save to preview in Research review. Trader reads these assignments as data.",
        "# Use observation names, integer ratios, + - * / and sign(). Score can use raw.",
        "# simple_return(a,b) and acf1(a,b,c,d,...) take named positive closes oldest first.",
    ]
    for key, value in _fields(definition).items():
        rendered = value if key in {"raw", "score"} else pformat(value, width=88, sort_dicts=False)
        lines.append(f"{key} = {rendered}")
    return "\n\n".join(lines) + "\n"


def draft_definition(
    base: ComponentDefinition, reference: ArtifactReference, source: str,
) -> ComponentDefinition:
    """Parse a proposed successor without importing or executing the editor file."""
    original = _fields(base)
    fields = {}
    try:
        tree = ast.parse(source)
        if sum(1 for _ in ast.walk(tree)) > 5000:
            raise ValueError("Definition exceeds the supported expression size.")
        for node in tree.body:
            if not isinstance(node, ast.Assign) or len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
                raise ValueError("Use one assignment per field in definition.py.")
            key = node.targets[0].id
            if key not in original or key in fields:
                raise ValueError(f"Unknown or repeated definition field: {key}.")
            if key in {"raw", "score"}:
                expression = ast.get_source_segment(source, node.value)
                # AST locations omit redundant outer parentheses.
                fields[key] = (original[key] if ast.dump(node.value) == ast.dump(ast.parse(original[key], mode="eval").body)
                               else expression)
            else:
                fields[key] = ast.literal_eval(node.value)
        if fields.keys() != original.keys():
            raise ValueError("Missing fields: " + ", ".join(sorted(original.keys() - fields.keys())))
        json.dumps(fields, allow_nan=False)
    except (TypeError, SyntaxError, RecursionError, OverflowError) as exc:
        raise ValueError("Check the assignments in definition.py: " + str(exc)[:200]) from exc
    if fields == original:
        return base
    data = base.to_dict()
    params = data["parameters"]
    selected = next(v for v in params["variants"] if v["key"] == params["selected"])
    selected.update({k: fields[k] for k in ("label", "raw", "score")})
    params.update({k: fields[k] for k in ("observations", "examples")})
    data["input_contract"].update({k: fields[k] for k in ("history_sessions", "horizon_sessions")})
    data.update(purpose=fields["purpose"], evidence_notes=fields["source_notes"])
    calculation_changed = any(fields[k] != original[k] for k in
                              ("raw", "score", "observations", "history_sessions", "horizon_sessions"))
    if calculation_changed:
        if fields["label"] == original["label"]:
            selected["label"] = "Revised calculation"
        if fields["purpose"] == original["purpose"]:
            data["purpose"] = f"Revised {base.name}. Raw value: {selected['raw']}. Score: {selected['score']}."
        if fields["source_notes"] == original["source_notes"] and base.evidence_notes:
            data["evidence_notes"] = [
                note if note.startswith("Prior revision: ") else "Prior revision: " + note
                for note in base.evidence_notes
            ]
    for group in ("parameters", "input_contract"):
        if data[group] != base.to_dict()[group]:
            data["field_origins"] = {k: v for k, v in data["field_origins"].items()
                                     if not k.startswith(group + ".")}
            data["field_origins"][group] = {"origin": "operator_specified", "reference": "Code workspace draft"}
    for key in ("definition_id", "schema_version", "scope_id", "requested_by"):
        del data[key]
    data["predecessor"] = reference.to_dict()
    proposed = ComponentDefinition.from_request(data, requested_by=base.requested_by, scope_id=base.scope_id)
    issues = numerical_blockers(proposed, numerical_review(proposed))
    if issues:
        raise ValueError(" ".join(issues))
    return proposed


def check_draft(definition: ComponentDefinition, source: bytes, image: str) -> list[dict]:
    """Compare isolated outputs to worked examples and independent cases on the host."""
    review = numerical_review(definition)
    if review.selected is None:
        raise ValueError("Select a calculation before checking the draft.")
    suite = numerical_conformance.matching_suite(definition, review)
    manifest = (numerical_conformance.independent_cases(definition, suite) if suite
                else numerical_reference.build_cases(definition, review))
    sample = manifest["cases"][0]["input"]
    examples = [
        {"name": row["name"], "input": {**sample, "observations": row["inputs"]},
         "expected": {key: row[key] for key in ("status", "raw", "score")}}
        for row in review.outcomes()[review.selected]
    ]
    cases = [*examples, *manifest["cases"], *manifest["rejections"]]
    inputs = {"parameters": review.model_dump(), "samples": [row["input"] for row in cases]}
    runner = DockerContainerRunner(container_image=image)
    with tempfile.TemporaryDirectory(prefix="trader-signal-check-") as directory:
        snapshot = Path(directory) / "snapshot"
        candidate = snapshot / "candidate"
        candidate.mkdir(parents=True)
        (candidate / "implementation.py").write_bytes(source)
        (candidate / "inputs.json").write_text(json.dumps(inputs))
        (candidate / "named_signal.py").write_bytes(Path(named_signal.__file__).read_bytes())
        (candidate / "draft_outputs.py").write_bytes(Path(__file__).with_name("draft_outputs.py").read_bytes())
        # Only the nested snapshot is mounted. The container runs under an independent UID.
        snapshot.chmod(0o755)
        candidate.chmod(0o755)
        for path in candidate.iterdir():
            path.chmod(0o644)
        run = runner.run(workspace_path=snapshot, check_name="signal_draft",
                         timeout_seconds=20, max_output_bytes=32768)
    if run.exit_code != 0 or run.timed_out or run.output_limit_exceeded:
        raise ValueError("Draft run failed or reached its limit. " + run.stderr[-320:])
    outputs = json.loads(run.stdout.strip().split("\n")[-1])
    if not isinstance(outputs, list) or len(outputs) != len(cases):
        raise ValueError("Draft run returned incomplete results.")
    results = []
    for index, (row, actual) in enumerate(zip(cases, outputs)):
        if actual != {"rejected": True} and not (isinstance(actual, dict) and set(actual) == {"error"}
                                                  and isinstance(actual["error"], str)):
            named_signal.named_output(actual)
        expected = row.get("expected", {"rejected": True})
        results.append({"name": row["name"], "example": index < len(examples), "expected": expected,
                        "actual": actual, "passed": actual == expected})
    return results
