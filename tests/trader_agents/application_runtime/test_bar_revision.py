"""Methods revisions from a selected definition to exact public OHLCV cases.

Subject: Repeated and literal chronological inputs, published fixtures and background bookmarks.
Level: Application integration through the native worker and scoped MCP.
Collaborators: Scripted model choices, real Coordinator and Methods, in-memory stores.
Guarantees: A revision preserves the selected reading and all rows and expected scores
    without authorizing implementation. The formal checker diagnoses wrong lengths.
Non-goals: Live inference, Engineering/adoption decisions and market performance.
"""

from dataclasses import asdict
from fractions import Fraction

import anyio
import pytest
from pydantic import ValidationError

from trader_agents.contracts.methods import AuthoredBarExample
from trader_research.foundation import ArtifactReference, BookLink, stable_research_id
from trader_research.methodology import ComponentDefinition
from trader_research.governance import (
    AttemptStatus,
    ConversationContext,
    PublicIntent,
    TurnCommand,
)
from tests.trader_agents.application_runtime.support.conversation import (
    ask_operator,
    delegate,
    proposal_sequence,
    question,
    setup,
    start,
)
from tests.trader_agents.support.native_model import native_tool_call
from tests.trader_research.methodology.component_fixtures import definition_payload


def row(close):
    """Construct a flat synthetic candle with a separately supplied volume."""
    return [close, close, close, close, "100"]


def ema_event(latest_first):
    """Calculate the last crossing independently using exact chronological SMA-seeded EMAs."""
    closes = [Fraction(str(bar["close"])) for bar in reversed(latest_first)]

    def last_two(period):
        ema = sum(closes[:period]) / period
        values = [ema]
        for close in closes[period:]:
            ema += Fraction(2, period + 1) * (close - ema)
            values.append(ema)
        return values[-2:]

    previous_fast, fast = last_two(10)
    previous_slow, slow = last_two(30)
    return int(previous_fast <= previous_slow and fast > slow) - int(
        previous_fast >= previous_slow and fast < slow
    )


@pytest.mark.parametrize("reading", ["keep", "change", "remove", "unsourced"])
def test_revise_selected_bar_definition_freezes_the_complete_histories_and_background(
    reading,
):
    """Each public revision saves its exact requested reading and all chronological worked cases."""
    tails = {
        "upward": ("9", "12", "1"),
        "downward": ("11", "8", "-1"),
        "same side": ("11", "12", "0"),
    }

    def assign(public):
        call = delegate(public, mutation=True).tool_calls[0]
        call["args"]["task"].update(
            work_kind="define", signal_interface="ohlcv_bars", unresolved_fields=[]
        )
        if reading == "change":
            call["args"]["task"]["book_indexes"] = [1]
        elif reading == "remove":
            call["args"]["task"]["book_indexes"] = []
        return native_tool_call("task", call["args"], call_id="delegate-bars")

    def corrected(public):
        examples = [
            {
                "label": label,
                "bars": [{"repeat": 29, "row": row("10")}, row(a), row(b)],
                "expected": score,
            }
            for label, (a, b, score) in tails.items()
        ]
        return native_tool_call(
            "research_define_component",
            {
                "name": "Daily 10/30 EMA crossover",
                "purpose": "Score a crossing at the latest completed close.",
                "history_sessions": 31,
                "horizon_sessions": 1,
                "output_units": "event",
                "parameters": {
                    "calculation": "Seed each EMA from its initial simple mean and update with 2/(period+1). "
                    "Compare fast and slow on the last two closes. Return +1 on crossing above, -1 on crossing below, "
                    "and 0 otherwise. A prior tie can start a crossing.",
                    "score_comparison": "exact",
                    "examples": examples,
                },
                "_trader_mutation_reason": "Propose inspectable worked examples on completed bars.",
            },
            call_id="define-bars",
        )

    canonical, service, worker, _, _, calls = setup(
        [delegate, question, ask_operator, assign, corrected, *proposal_sequence()[2:]]
    )
    conversation_id = stable_research_id(
        "conversation",
        {
            "scope_id": service.scope_id,
            "requested_by": service.requested_by,
            "operation_key": "initial-idea",
        },
    )
    link = BookLink(
        conversation_id, "synthetic-book", "a" * 64, "b" * 64, "Background reading", 102
    )
    observations = {
        key: key.replace("_", " ") + " EMA"
        for key in ("prev_fast", "prev_slow", "today_fast", "today_slow")
    }
    prior = definition_payload(
        name="Daily 10/30 EMA Crossover",
        operation="numerical_signal_v1",
        input_contract={
            "kind": "named_observations",
            "clock": "completed_session_close",
            "history_sessions": 2,
            "horizon_sessions": 1,
        },
        output_contract={"kind": "scalar_score", "units": "dimensionless"},
        numeric_policy="rational_half_even_12",
        missing_policy="required_input_unavailable",
        parameters={
            "observations": observations,
            "selected": "crossover",
            "variants": [
                {
                    "key": "crossover",
                    "label": "Crossover",
                    "raw": "today_fast - today_slow",
                    "score": "sign(raw) * sign(1 - sign(raw) * sign(prev_fast - prev_slow))",
                }
            ],
            "examples": [
                {"label": label, "values": dict(zip(observations, values, strict=True))}
                for label, values in [
                    ("up", ["10", "11", "11", "10"]),
                    ("down", ["11", "10", "10", "11"]),
                ]
            ],
        },
    )
    prior_links = [] if reading == "unsourced" else [link]
    if reading == "change":
        prior_links.append(
            BookLink(
                conversation_id,
                link.source_id,
                link.file_sha256,
                link.generation_sha256,
                link.title,
                39,
            )
        )
    predecessor = canonical["methods"].define(
        {**prior, "book_links": [asdict(item) for item in prior_links]}
    )
    assert predecessor.ok, predecessor.errors
    ref = ArtifactReference(**predecessor.artifacts["definition"])
    initial = canonical["human"].create(ref)
    conversation = start(service, selected=ref)
    conversation = anyio.run(worker.run_pending, conversation.conversation_id)
    service.submit(
        conversation.conversation_id,
        TurnCommand(
            operation_key="revise-ema",
            expected_revision=conversation.revision,
            intent=PublicIntent.REVISE,
            context=ConversationContext(selected_ref=ref),
            text="Revise the worked cases for a 31-close 10/30 EMA crossing. "
            + {
                "keep": "Keep the background reading.",
                "remove": "Remove the background reading.",
                "change": "Keep only the page 39 bookmark.",
                "unsourced": "Keep this idea unsourced.",
            }[reading],
        ),
    )
    result = anyio.run(worker.run_pending, conversation.conversation_id)
    assert result.attempts[-1].status is AttemptStatus.SUCCEEDED, result.attempts[-1]
    reply = next(t for t in reversed(result.turns) if t.role == "quant_methods_agent")
    pins = {pin.artifact_type: pin for pin in reply.context.evidence_refs}
    saved = canonical["methods"].get(pins["component_definition"]).data["definition"]
    expected_links = {
        "keep": [link],
        "remove": [],
        "unsourced": [],
        "change": prior_links[1:],
    }[reading]
    assert saved.get("book_links", []) == [asdict(item) for item in expected_links]
    assert saved["predecessor"] == ref.to_dict()
    assert canonical["methods"].get(ref).data == predecessor.data
    assert all(
        origin["origin"] != "source_supported"
        for origin in saved["field_origins"].values()
    )
    frozen = (
        canonical["artifacts"]
        .load_artifact_record(
            "component_reference_cases",
            pins["component_reference_cases"].uri.rsplit("/", 1)[-1],
        )
        .payload
    )
    for example, case in zip(
        saved["parameters"]["examples"], frozen["cases"], strict=True
    ):
        a, b, score = tails[case["name"]]
        chronological = [row("10")] * 29 + [row(a), row(b)]
        assert example["bars"] == chronological
        assert [
            [bar[k] for k in ("open", "high", "low", "close", "volume")]
            for bar in case["input"]
        ] == [list(map(float, data)) for data in reversed(chronological)]
        dates = [bar["ts"] for bar in case["input"]]
        assert dates == sorted(set(dates), reverse=True) and len(dates) == 31
        assert ema_event(case["input"]) == int(score) == case["expected"]["value"]
    (rejection,) = frozen["rejections"]
    assert (
        rejection["expected_error"] == "invalid_input"
        and rejection["input"] == frozen["cases"][0]["input"][1:]
    )
    # An explicitly literal revision and its compact input have identical immutable meaning.
    raw = {
        k: v
        for k, v in saved.items()
        if k not in {"definition_id", "schema_version", "requested_by", "scope_id"}
    }
    literal = ComponentDefinition.from_request(
        raw, requested_by=service.requested_by, scope_id=service.scope_id
    )
    assert literal.to_dict() == saved
    assert canonical["human"].read(initial.working_id) == initial
    assert all(role != "strategy_engineering_agent" for role, _, _ in calls)


@pytest.mark.parametrize("bad", [True, 0, -1, 513, 2.0, "3"])
def test_repeat_counts_are_strict_bounded_positive_integers(bad):
    """Reject ambiguous counts before creating a canonical bar fixture."""
    with pytest.raises(ValidationError):
        AuthoredBarExample(
            label="bad", bars=[{"repeat": bad, "row": row("10")}], expected="1"
        )


def test_arbitrary_literal_rows_and_mixed_repeats_keep_market_values_and_bounds():
    """Preserve nonuniform candles in order and enforce cumulative and market-data bounds."""
    candle = ["10", "15", "8", "12", "777.5"]
    authored = AuthoredBarExample(
        label="mixed", bars=[row("10"), {"repeat": 2, "row": candle}], expected="-0.5"
    )
    assert authored.model_dump(mode="json")["bars"] == [row("10"), candle, candle]
    for bars in (
        [{"repeat": 512, "row": candle}, candle],
        [{"repeat": 2, "row": ["10", "9", "8", "12", "1"]}],
    ):
        with pytest.raises(ValidationError):
            AuthoredBarExample(label="invalid", bars=bars, expected="0")
