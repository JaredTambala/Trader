"""Evaluate a saved draft inside the disposable coding container without expected answers."""

import json
from importlib import import_module
from pathlib import Path


def main() -> None:
    """Return one observation result per input, including boundary rejections."""
    # These modules are supplied beside this script in the disposable workspace.
    build_component = import_module("implementation").build_component
    adapter = import_module("named_signal")

    request = json.loads(Path("inputs.json").read_text())
    results: list[dict[str, object]] = []
    for sample in request["samples"]:
        try:
            observations = adapter.named_inputs(sample, request["parameters"]["observations"])
        except ValueError:
            results.append({"rejected": True})
            continue
        try:
            candidate = build_component(parameters=request["parameters"])
            results.append(adapter.named_output(candidate.evaluate(observations)))
        except Exception as error:
            results.append({"error": str(error)[:240] or type(error).__name__})
    print(json.dumps(results))


if __name__ == "__main__":
    main()
