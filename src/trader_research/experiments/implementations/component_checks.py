"""Complete independent-case conformance inside the existing managed worker.

The caller resolves the retained case manifest and authorizing reservation first.
This checker never creates expected answers, accepts a component meaning, changes
the oracle or grants adoption. Trusted tests may exercise it directly.
"""

from collections.abc import Mapping
import json
from typing import Any

from trader_research.foundation import json_payload_hash

from trader_research.foundation.signal_interfaces import (
    NUMERICAL_INPUT, NUMERICAL_OUTPUT, NUMERICAL_VALIDATOR, reference_provenance,
)
from trader_research.foundation.signal_callers import BAR, BAR_VALIDATOR, checked_signal_contract
from .isolation.bar_signal import SHORT_HISTORY, decode_bars
from trader_research.foundation.bar_scores import bar_score_matches
from .isolation.named_signal import named_inputs, named_output
from .domain import ImplementationVersion, PURE_COMPONENT_KINDS
from .isolation.codec import component_input, component_output
from .isolation.process import ManagedProcess
from .isolation.supervision import ManagedExecutionError
from .runtime import close_runtime_instance, instantiate_component


INPUT_CONTRACTS = {"signal": "trader.predictions.SessionCloseInput",
                   "composite": "tuple[trader.predictions.ScoreSnapshot,...]",
                   "allocation": "trader.portfolio.AllocationInput"}
OUTPUT_CONTRACTS = {"signal": "trader.predictions.ScoreSnapshot",
                    "composite": "trader.predictions.ScoreSnapshot",
                    "allocation": "trader.portfolio.AllocationResult"}


def validate_component_cases(manifest: Mapping[str, Any], kind: str) -> None:
    """Reject a changed case shape, missing mandatory case or malformed oracle.

    Exact retained-reference, validator-source and definition checks remain the
    caller's responsibility through ComponentServices.get_brief. This function
    verifies the current execution shape before any worker can start.
    """
    fields = {"schema_version", "validator", "validator_sha256", "numeric_policy", "definition_id",
              "definition_digest", "provenance", "required_case_names", "cases", "rejections"}
    bar_signal = isinstance(manifest, Mapping) and kind == "signal" and manifest.get("validator") == BAR_VALIDATOR
    if bar_signal:
        fields.add("score_comparison")
        if manifest.get("score_comparison") not in ("exact", "relative"):
            raise ValueError("A bar signal requires a supported score comparison")
    if kind not in PURE_COMPONENT_KINDS or not isinstance(manifest, Mapping) or set(manifest) != fields:
        raise ValueError("component reference manifest differs from the current closed contract")
    numerical = kind == "signal" and manifest["validator"] == NUMERICAL_VALIDATOR
    known_provenance = manifest["provenance"] == "synthetic_engineering_fixture" or (
        numerical and manifest["provenance"] == reference_provenance()
    )
    if bar_signal:
        known_provenance = manifest["provenance"] == "reviewed_ohlcv_examples"
    if manifest["schema_version"] != "1" or not known_provenance:
        raise ValueError("unsupported component reference schema or fixture provenance")
    expected_policy = "finite_scalar" if bar_signal else ("rational_half_even_12" if numerical else "decimal34_half_even_12")
    if manifest["numeric_policy"] != expected_policy:
        raise ValueError("unsupported independent-case numeric policy")
    cases, rejections = manifest["cases"], manifest["rejections"]
    if (not isinstance(cases, list) or not 1 <= len(cases) <= 32
            or not isinstance(rejections, list) or not 1 <= len(rejections) <= 16):
        raise ValueError("component reference cases and rejections must be bounded nonempty arrays")
    observation_names = cases[0].get("input", {}).get("observations") if numerical and isinstance(cases[0], Mapping) else {}

    def validate_input(payload):
        if bar_signal:
            return decode_bars(payload, len(cases[0]["input"]))
        return named_inputs(payload, observation_names) if numerical else component_input(kind, payload)

    names = []
    for case, rejection in [(item, False) for item in cases] + [(item, True) for item in rejections]:
        expected_fields = ({"name", "input", "expected_error", "input_contract"} if rejection else
                           {"name", "purpose", "input", "expected", "input_contract", "output_contract"})
        if not isinstance(case, Mapping) or set(case) != expected_fields:
            raise ValueError("component reference case differs from the closed contract")
        name = case["name"]
        if not isinstance(name, str) or not name.strip() or len(name) > 128:
            raise ValueError("component reference case requires a bounded name")
        names.append(name)
        input_contract = "ohlcv_bars" if bar_signal else (NUMERICAL_INPUT if numerical else INPUT_CONTRACTS[kind])
        if case["input_contract"] != input_contract:
            raise ValueError("reference input contract differs from the component kind")
        if rejection:
            if case["expected_error"] != "invalid_input":
                raise ValueError("unsupported reference rejection outcome")
            try:
                validate_input(case["input"])
            except ValueError:
                pass
            else:
                raise ValueError("reference rejection input is valid under the declared core contract")
        else:
            output_contract = BAR if bar_signal else (NUMERICAL_OUTPUT if numerical else OUTPUT_CONTRACTS[kind])
            if case["output_contract"] != output_contract:
                raise ValueError("reference output contract differs from the component kind")
            validate_input(case["input"])
            if bar_signal:
                expected = case["expected"]
                if set(expected) != {"value"} or type(expected["value"]) not in (int, float):
                    raise ValueError("A bar reference requires a scalar expected value")
                continue
            expected = named_output(case["expected"]) if numerical else component_output(kind, case["expected"]).to_dict()
            if expected != case["expected"]:
                raise ValueError("independent expected output is not canonical")
    if len(set(names)) != len(names) or manifest["required_case_names"] != names:
        raise ValueError("reference manifest must retain every required case and rejection exactly once")
    if len(json.dumps(manifest, allow_nan=False).encode()) > 32_000_000:
        raise ValueError("component reference manifest exceeds its bounded execution profile")


def check_component_cases(
    implementation: ImplementationVersion, parameters: Mapping[str, Any], manifest: Mapping[str, Any],
    *, deadline: float | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Run every retained case twice in fresh workers and compare whole outputs.

    Args:
        implementation: Exact registered managed component revision.
        parameters: Configuration resolved from its pinned semantic definition.
        manifest: Independently retained and already scope/digest-verified cases.
        deadline: Host monotonic deadline shared by every worker in this attempt.

    Returns:
        Bounded actual-output and failure evidence plus blockers. A failed
        attempt remains inspectable; no expected answer is revised here.
    """
    if implementation.runtime_requirements.get("execution_profile") != "linux_bwrap":
        raise ValueError("component conformance requires linux_bwrap execution")
    kind = implementation.implementation_kind
    validate_component_cases(manifest, kind)

    contract = implementation.entrypoint["runtime_contract"]
    if kind == "signal" and contract != checked_signal_contract(manifest["validator"]):
        raise ValueError("Independent cases require a different signal caller")
    results: list[dict] = []
    blockers: list[str] = []
    for case in manifest["cases"]:
        result = _result(case, expected_digest=json_payload_hash(case["expected"]))
        try:
            for _ in range(2):
                instance = instantiate_component(implementation, parameters=parameters, deadline=deadline)
                try:
                    if contract == BAR:
                        bars = decode_bars(case["input"], parameters["window"])
                        actual = {"value": instance.evaluate(bars).value}
                    elif manifest["validator"] == NUMERICAL_VALIDATOR:
                        actual = instance.evaluate(case["input"])
                    else:
                        inputs = component_input(kind, case["input"])
                        actual = (instance.allocate(inputs) if kind == "allocation" else instance.evaluate(inputs)).to_dict()
                    result["actual"].append(actual)
                    matches = (bar_score_matches(actual, case["expected"], manifest["score_comparison"])
                               if contract == BAR else actual == case["expected"])
                    if not matches:
                        result["blockers"].append("complete typed output differs from the independent expected result")
                finally:
                    close_runtime_instance(instance)
            if result["actual"][0] != result["actual"][1]:
                result["blockers"].append("fresh component attempts produced different complete results")
        except Exception as exc:
            _failure(result, exc)
        _finish(result, results, blockers)
    for case in manifest["rejections"]:
        result = _result(case, expected_digest=json_payload_hash({"expected_error": case["expected_error"]}))
        for _ in range(2):
            worker = None
            try:
                worker = ManagedProcess(implementation.to_dict(), {"parameters": dict(parameters)}, deadline=deadline)
                actual = worker.request({"operation": "component", "input": case["input"]})
                result["actual"].append(actual)
                result["blockers"].append("managed boundary accepted a required invalid input")
            except ManagedExecutionError as exc:
                if contract == BAR and (worker is None or exc.failure.message != f"ValueError: {SHORT_HISTORY}"):
                    result["blockers"].append("The core caller did not reject the submitted signal on short history")
                result["failure_receipts"].append(exc.failure.to_dict())
                if exc.failure.code != "user_exception" or not exc.failure.message.startswith("ValueError:"):
                    result["blockers"].append("required input rejection failed for an unrelated worker cause")
            except Exception as exc:
                _failure(result, exc)
            finally:
                if worker is not None:
                    worker.close()
        _finish(result, results, blockers)
    normal, rejected = results[:len(manifest["cases"])], results[len(manifest["cases"]):]
    callable_ok = all(len(row["actual"]) == 2 for row in normal) and all(row["status"] == "passed" for row in rejected)
    return {"status": "passed" if not blockers else "blocked", "kind": "component_reference",
            "runtime_contract": contract, "caller_check": "passed" if callable_ok else "blocked",
            "validator": manifest["validator"], "validator_sha256": manifest["validator_sha256"],
            "case_results": results}, blockers


def _result(case: Mapping[str, Any], *, expected_digest: str) -> dict[str, Any]:
    return {"name": case["name"], "input_digest": json_payload_hash(case["input"]),
            "expected_digest": expected_digest, "actual": [], "failure_receipts": [], "blockers": []}


def _failure(result: dict[str, Any], exc: Exception) -> None:
    result["blockers"].append(str(exc)[:4096])
    if isinstance(exc, ManagedExecutionError):
        result["failure_receipts"].append(exc.failure.to_dict())


def _finish(result: dict[str, Any], results: list, blockers: list[str]) -> None:
    result["status"] = "passed" if not result["blockers"] else "blocked"
    blockers.extend(f"{result['name']}: {message}" for message in result["blockers"])
    results.append(result)
