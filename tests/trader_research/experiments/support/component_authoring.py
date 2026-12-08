"""Real component meanings and explicit synthetic human authority for authoring tests."""

import json
from pathlib import Path

from trader_research.experiments import PythonSourceBundle, capture_python_environment
from trader_research.foundation import ArtifactReference, InMemoryResearchArtifactStore
from trader_research.governance import AuthoringBudget, ComponentDecisionCommand
from trader_research.infrastructure.component_decisions import InMemoryComponentDecisionStore
from trader_research.methodology import ComponentServices, numerical_conformance
from tests.trader_research.methodology.component_fixtures import definition_payload
from tests.trader_research.governance.support.component_decisions import authorize, decision_service


FIXTURES = Path(__file__).parents[1] / "fixtures"
OWNER = "human:component-authoring-test"
SCOPE = "synthetic-component-authoring"

SIGNAL = '''from trader_standard.predictions import ranked_session_return
class Signal:
    def __init__(self, parameters):
        self.parameters = parameters
    def evaluate(self, inputs):
        return ranked_session_return(inputs, **self.parameters)
def build_component(parameters):
    return Signal(parameters)
'''
COMPOSITE = '''from trader_standard.predictions import weighted_score_sum
from decimal import Decimal
class Composite:
    def __init__(self, parameters):
        self.weights = tuple(Decimal(value) for value in parameters["weights"])
    def evaluate(self, inputs):
        return weighted_score_sum(inputs, weights=self.weights)
def build_component(parameters):
    return Composite(parameters)
'''
ALLOCATION = '''from trader_standard.strategies import CappedAllocationPolicy
from decimal import Decimal
def build_component(parameters):
    return CappedAllocationPolicy(max_positions=parameters["max_positions"], cap=Decimal(parameters["cap"]),
        sizing=parameters["sizing"], redistribute=parameters["redistribute"])
'''


def _component_services(artifacts=None, decisions=None):
    artifacts = artifacts or InMemoryResearchArtifactStore()
    decisions = decisions or InMemoryComponentDecisionStore()
    return {
        "artifacts": artifacts,
        "methods": ComponentServices(artifacts, requested_by=OWNER, scope_id=SCOPE, actor="quantitative_methods"),
        "human": decision_service(decisions, artifacts, requested_by=OWNER, scope_id=SCOPE, actor=OWNER),
        "executor": decision_service(decisions, artifacts, requested_by=OWNER, scope_id=SCOPE, actor="strategy_engineering"),
    }


def _setup(profile="composite", *, authorize=True, artifacts=None, decisions=None):
    """Compose actual canonical evidence and distinct synthetic acceptance/work receipts."""
    ctx = _component_services(artifacts, decisions)
    methods = ctx["methods"]
    pins = {}
    for name, lookback, negate in (("momentum", 63, False), ("reversal", 5, True)):
        payload = definition_payload(name=name)
        payload["parameters"] = {"lookback_sessions": lookback, "negate": negate}
        payload["input_contract"]["history_sessions"] = lookback + 1
        result = methods.define(payload)
        assert result.ok, result.errors
        pins[name] = ArtifactReference(**result.artifacts["definition"])
    if profile in pins:
        definition_ref = pins[profile]
    else:
        payload = definition_payload("allocation", name=profile)
        if profile == "composite":
            payload.update(kind="composite", operation="weighted_score_sum", parameters={"weights": ["0.6", "0.4"]},
                           children=[pins[key].to_dict() for key in ("momentum", "reversal")],
                           output_contract={"kind": "signed_score_snapshot", "units": "dimensionless"})
        elif profile == "proportional":
            payload["parameters"]["sizing"] = "proportional"
        result = methods.define(payload)
        assert result.ok, result.errors
        definition_ref = ArtifactReference(**result.artifacts["definition"])
    formal = methods.validate(definition_ref)
    assert formal.ok, formal.errors
    formal_ref = ArtifactReference(**formal.artifacts["formal_report"])
    brief = methods.get_brief(definition_ref, formal_ref)
    frozen = json.loads((FIXTURES / "component_reference_v1.json").read_text())["components"][profile]["reference_cases"]
    assert brief.data["reference_cases"]["cases"] == frozen["cases"]
    assert brief.data["reference_cases"]["rejections"] == frozen["rejections"]
    human = ctx["human"]
    state = human.create(definition_ref)
    authorization = None
    if authorize:
        human.decide(state.working_id, ComponentDecisionCommand(operation_key="meaning", expected_revision=0,
            action="accept_meaning", definition_ref=definition_ref, formal_report_ref=formal_ref,
            rationale="Explicit synthetic test-operator review of the frozen engineering cases"))
        authorization = human.decide(state.working_id, ComponentDecisionCommand(operation_key="authorize", expected_revision=1,
            action="authorize_work", definition_ref=definition_ref,
            budget=AuthoringBudget(max_attempts=4, max_wall_time_seconds=300),
            rationale="Authorize bounded synthetic source checks, without human adoption"))
    return {**ctx,
            "working_id": state.working_id, "definition": definition_ref, "formal": formal_ref,
            "authorization": authorization, "brief": brief, "profile": profile}


def bar_payload():
    """Describe a two-close change with distinct reviewed bar histories."""
    examples = []
    for label, previous, current, expected in (("up", "10", "12", "2"), ("down", "1.20", "1.10", "-0.10")):
        rows = [[value, value, value, value, "100"] for value in (previous, current)]
        examples.append({"label": label, "bars": rows, "expected": expected})
    return definition_payload(name="Close change", operation="bar_signal_v1",
        input_contract={"kind": "ohlcv_bars", "clock": "completed_session_close", "history_sessions": 2, "horizon_sessions": 1},
        output_contract={"kind": "signal_evaluation", "units": "price"},
        numeric_policy="finite_scalar", missing_policy="insufficient_bars",
        parameters={"calculation": "Latest close minus the preceding close.", "score_comparison": "relative", "examples": examples})


def bar_context(ctx=None, *, with_grant=True):
    """Freeze two Methods examples for an original OHLCV close-change calculation."""
    if ctx is None:
        ctx = _component_services()
    result = ctx["methods"].define(bar_payload())
    assert result.ok, result.errors
    ref = ArtifactReference(**result.artifacts["definition"])
    check = ctx["methods"].validate(ref)
    assert check.ok, check.errors
    formal = ArtifactReference(**check.artifacts["formal_report"])
    ctx.update(definition=ref, formal=formal, working_id=ctx["human"].create(ref).working_id,
               brief=ctx["methods"].get_brief(ref, formal), profile="Close change")
    ctx["authorization"] = authorize(ctx, attempts=2, timeout=300) if with_grant else None
    return ctx


def qualified_context():
    """Build a disposable mathematical revision and explicit fixture grant."""
    ctx = _setup(profile="momentum", authorize=False)
    suite = json.loads(Path(numerical_conformance.__file__).with_name("volume_turnover_cases.json").read_text())
    meaning = suite["meaning"]
    definition = definition_payload(name="Turnover test", operation="numerical_signal_v1",
        **{key: meaning[key] for key in ("input_contract", "output_contract", "numeric_policy", "missing_policy")},
        parameters={"selected": "turnover", "observations": meaning["observations"],
                    "variants": [{"key": "turnover", "label": "Turnover", "raw": meaning["raw"], "score": meaning["score"]}],
                    "examples": [{"label": "Illustration", "values": suite["cases"][0]["observations"]}]})
    ref = ArtifactReference(**ctx["methods"].define(definition).artifacts["definition"])
    report = ArtifactReference(**ctx["methods"].validate(ref).artifacts["formal_report"])
    ctx.update(definition=ref, formal=report, working_id=ctx["human"].create(ref).working_id,
               brief=ctx["methods"].get_brief(ref, report), profile="Turnover test")
    ctx["authorization"] = authorize(ctx, attempts=2, timeout=300)
    return ctx


def _arguments(context, *, source=None, operation="attempt-1", previous=None, bounds=None):
    """Bind one current source submission to its exact authorization and working revision."""
    kind = context["brief"].data["definition"]["kind"]
    source = source or {"signal": SIGNAL, "composite": COMPOSITE, "allocation": ALLOCATION}[kind]
    return dict(name=context["profile"], version=operation, implementation_kind=kind,
                bundle=PythonSourceBundle({"component": source}, "component", capture_python_environment(), {}),
                factory_name="build_component", artifact_store=context["artifacts"],
                component_authority=context["executor"], definition_ref=context["definition"], formal_report_ref=context["formal"],
                working_id=context["working_id"], expected_revision=context["executor"].read(context["working_id"]).revision,
                operation_key=operation, authorization_receipt_id=(context["authorization"].receipt_id
                    if context["authorization"] is not None else "no-authority"),
                timeout_seconds=300, previous_implementation_ref=previous, resource_bounds=bounds)
