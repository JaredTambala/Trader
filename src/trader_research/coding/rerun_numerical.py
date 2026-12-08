#!/usr/bin/env python3
"""Rerun a revision's independent signal cases inside its local investigation editor."""

import argparse
import importlib.util
import json
from pathlib import Path
import sys
from hashlib import sha256


def main() -> int:
    """Check one explicitly identified candidate using the definition and saved independent cases."""
    # The editor receives only the standalone adapter beside this script.

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", help="Choose an exact workspace when this revision has several attempts.")
    parser.add_argument("--factory", default="build_component", help="The factory name in the Engineering handoff.")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    review = json.loads((root / "review.json").read_text())
    bar = review.get("validator") == "ohlcv_signal_conformance_v1"
    adapter = importlib.import_module("bar_signal" if bar else "named_signal")
    candidates = {p.parent.parent.name: p for p in root.glob("coding_workspace_*/candidate/implementation.py")}
    pointer = root / "current-workspace.json"
    if args.workspace is None and pointer.is_file():
        args.workspace = json.loads(pointer.read_text())["workspace_id"]
        if args.workspace not in candidates:
            print(f"Engineering has opened {args.workspace} and has not written implementation.py there yet.")
            return 2
    if args.workspace is None and len(candidates) == 1:
        source = next(iter(candidates.values()))
    elif args.workspace in candidates:
        source = candidates[args.workspace]
    else:
        print("Choose --workspace from: " + ", ".join(sorted(candidates)) if candidates
              else "Engineering has not written implementation.py for this revision yet.")
        return 2
    print(f"Definition {review['definition_id']} | {review['definition_digest']}")
    source_bytes = source.read_bytes()
    print(f"Source {source} | {sha256(source_bytes).hexdigest()}")
    module_spec = importlib.util.spec_from_loader("reviewed_candidate", loader=None)
    if module_spec is None:
        raise ImportError("Unable to prepare the selected candidate module")
    module = importlib.util.module_from_spec(module_spec)
    # Execute the bytes whose digest was printed, even if Engineering publishes a later edit.
    exec(compile(source_bytes, str(source), "exec"), module.__dict__)
    factory = getattr(module, args.factory)
    failures = 0
    for case in review["cases"] + review["rejections"]:
        try:
            try:
                values = (adapter.decode_bars(case["input"], review["parameters"]["window"]) if bar else
                          adapter.named_inputs(case["input"], review["parameters"]["observations"]))
            except ValueError:
                if case.get("expected_error") != "invalid_input":
                    raise
            else:
                if "expected_error" in case:
                    raise ValueError("Expected input rejection")
                instance = factory(parameters=review["parameters"])
                if bar:
                    from trader_standard.bar_signals import compute_signal_evaluations

                    instance = adapter.require_signal(instance, review["parameters"]["window"])
                    result = compute_signal_evaluations(signals=[instance], bars=values)
                    actual = {"value": adapter.encode_evaluation(result[instance.name])["value"]}
                else:
                    actual = adapter.named_output(instance.evaluate(values))
                if actual != case["expected"]:
                    raise ValueError(f"Expected {case['expected']}, received {actual}")
            print("PASS", case["name"])
        except Exception as error:
            failures += 1
            print("FAIL", case["name"], str(error))
    print(f"{len(review['cases']) + len(review['rejections']) - failures} passed, {failures} failed")
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
