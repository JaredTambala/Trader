"""Synthetic OHLCV histories and model choices for a real, locally checked Methods assignment."""

from fractions import Fraction

from tests.trader_research.experiments.support.component_authoring import bar_payload
from tests.trader_agents.support.native_model import native_tool_call
from tests.trader_agents.application_runtime.support.conversation import (
    formal_call,
    proposed_result,
    ask_operator,
)

RULE = (
    "Use 31 completed daily OHLCV bars in chronological order. Seed EMA10 with the mean of "
    "closes 1 through 10 and EMA30 with the mean of closes 1 through 30. Update each with "
    "alpha = 2 / (period + 1). Compare the two averages at closes 30 and 31. Score +1 when "
    "fast was <= slow and becomes > slow, -1 when fast was >= slow and becomes < slow, "
    "otherwise 0. With fewer than 31 completed bars the score is unavailable."
)


LABELS = ("cross_above_case", "cross_below_case", "no_cross_case")


def examples(*, corrected):
    """Return three invented histories with either the reported defect or full coverage."""
    rows = []
    for label, final, expected, length in zip(
        LABELS, (101, 99, 100), (1, -1, 0), (30, 29, 29), strict=True
    ):
        closes = [100] * ((31 if corrected else length) - 1) + [final]
        bars = [[str(close)] * 4 + ["1000"] for close in closes]
        rows.append({"label": label, "bars": bars, "expected": str(expected)})
    return rows


def controlled_lineage():
    """Construct a redistributable failed input, independent of installed research data."""
    value = bar_payload()
    value.update(
        name="Controlled daily 10/30 EMA crossover",
        purpose="Detect a change in daily EMA order.",
    )
    value["input_contract"]["history_sessions"] = 31
    value["output_contract"]["units"] = "dimensionless"
    value["parameters"] = {
        "calculation": RULE,
        "score_comparison": "exact",
        "examples": examples(corrected=False),
    }
    return [value]


def crossover(bars):
    """Calculate the score independently with rational arithmetic on chronological closes."""
    if len(bars) != 31:
        return None
    closes = [Fraction(str(row[3])) for row in bars]

    def moving_average(period):
        alpha = Fraction(2, period + 1)
        value = sum(closes[:period]) / period
        history = [value]
        for price in closes[period:]:
            value += alpha * (price - value)
            history.append(value)
        return history[-2:]

    fast, slow = moving_average(10), moving_average(30)
    if fast[0] <= slow[0] and fast[1] > slow[1]:
        return 1
    if fast[0] >= slow[0] and fast[1] < slow[1]:
        return -1
    return 0


def choices(instruction, *, followup):
    """Choose independently editable specialist actions at the controlled HTTP peer."""

    def choose(step, public):
        if step == "task":
            choice = native_tool_call(
                "task",
                {
                    "task": {
                        "task_id": "repair-examples",
                        "role": "quant_methods_agent",
                        "work_kind": "define",
                        "mutation_requested": True,
                        "component_kind": "signal",
                        "signal_interface": "ohlcv_bars",
                        "question": instruction,
                        "required_evidence": ["Revised definition and formal report"],
                        "expected_information_gain": "Verify three worked crossover cases.",
                    }
                },
                call_id="methods",
            )
        elif step == "read":
            predecessor = public["request"]["predecessor_ref"]
            ref = {
                "artifact_type": predecessor["artifact_type"],
                "uri": predecessor["uri"],
                "path": None,
                "metadata": {"payload_sha256": predecessor["payload_sha256"]},
            }
            choice = native_tool_call(
                "research_get_component",
                {"definition_ref": ref},
                call_id="read-predecessor",
            )
        elif step == "define":
            definition = public["observations"][-1]["summary"]["definition"]
            args = {k: definition[k] for k in ("name", "purpose", "parameters")}
            revised = examples(corrected=True)
            if followup:
                revised = list(definition["parameters"]["examples"])
                revised[-1] = {
                    **revised[-1],
                    "bars": [["103", "103", "103", "103", "1000"] for _ in range(31)],
                }
            args.update(
                history_sessions=31,
                horizon_sessions=1,
                output_units=definition["output_contract"]["units"],
                parameters={**args["parameters"], "examples": revised},
                _trader_mutation_reason="Save the three corrected worked examples for human review.",
            )
            choice = native_tool_call(
                "research_define_component", args, call_id="define"
            )
        elif step in {"validate", "brief"}:
            name = (
                "research_validate_component"
                if step == "validate"
                else "research_get_component_brief"
            )
            choice = formal_call(public, name)
        elif step == "methods_final":
            verified = {
                row["tool_name"]: row["summary"] for row in public["observations"]
            }
            before = verified["research_get_component"]["definition"]["parameters"][
                "examples"
            ]
            brief = verified["research_get_component_brief"]
            after = brief["definition"]["parameters"]["examples"]
            assert brief["formal_report"]["valid"]
            changed = [
                case["label"]
                for original, case in zip(before, after, strict=True)
                if original != case
            ]
            scores = [crossover(case["bars"]) for case in after]
            assert all(
                score == int(case["expected"])
                for score, case in zip(scores, after, strict=True)
            )
            choice = proposed_result(public)
            choice.tool_calls[0]["args"]["conclusion"].update(
                findings=[
                    "Updated " + ", ".join(changed) + ".",
                    "Checked "
                    + ", ".join(
                        f"{case['label']} = {score}"
                        for case, score in zip(after, scores, strict=True)
                    )
                    + ".",
                ],
                advisory_next_actions=[
                    "Review the revised definition and its formal report."
                ],
            )
        else:
            choice = ask_operator(public)
        return choice

    return [
        lambda public, step=step: choose(step, public)
        for step in (
            "task",
            "read",
            "define",
            "validate",
            "brief",
            "methods_final",
            "coordinator_final",
        )
    ]
