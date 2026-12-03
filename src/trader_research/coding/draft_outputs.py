"""Evaluate a saved draft inside the disposable coding container without expected answers."""

import json
from pathlib import Path


def main() -> None:
    """Return one observation result per input, including boundary rejections."""
    from implementation import build_component
    from named_signal import named_inputs, named_output

    request = json.loads(Path("inputs.json").read_text())
    results = []
    for sample in request["samples"]:
        try:
            observations = named_inputs(sample, request["parameters"]["observations"])
        except ValueError:
            results.append({"rejected": True})
            continue
        try:
            candidate = build_component(parameters=request["parameters"])
            results.append(named_output(candidate.evaluate(observations)))
        except Exception as error:
            results.append({"error": str(error)[:240] or type(error).__name__})
    print(json.dumps(results))


if __name__ == "__main__":
    main()
