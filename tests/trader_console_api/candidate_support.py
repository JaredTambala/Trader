"""Canonical admitted candidate fixtures for Console inspection tests.

Subject: Complete candidate input construction. Level: Shared test support.
Collaborators: Real deterministic research admission services and in-memory store.
Guarantees: Content-addressed references are produced by their canonical services.
Non-goals: LLMs, broker access and evidence of profitable strategy behavior.
"""

from trader_research.experiments import (
    create_risk_stack_specification, create_strategy_candidate_handoff, create_strategy_specification,
    register_risk_manager_implementation, register_strategy_implementation,
    validate_risk_manager_implementation, validate_risk_stack_specification,
    validate_strategy_implementation, validate_strategy_specification,
)
from trader_research.foundation import InMemoryResearchArtifactStore, json_payload_hash
from trader_research.governance import (
    DataRequirement, HYPOTHESIS_AGENT_OWNER, HypothesisBrief, HypothesisScope, persist_hypothesis_brief,
)


def candidate_fixture() -> tuple[InMemoryResearchArtifactStore, str]:
    """Build exact reusable strategy and risk evidence owned by operator:jared."""
    store = InMemoryResearchArtifactStore()
    brief = HypothesisBrief(
        brief_id="console-candidate", revision=1, question="Does this candidate survive costs?",
        mechanism="Bounded continuation", falsifier="Nonpositive holdout return after costs",
        scope=HypothesisScope(universe="declared", timeframe="1D", start="2025-01-01T00:00:00Z", end="2025-02-01T00:00:00Z", symbols=("AAA",), source_policy="fixture"),
        data_requirements=(DataRequirement(symbols=("AAA",), asset_class="equity", timeframe="1D", start="2025-01-01T00:00:00Z", end="2025-02-01T00:00:00Z", source="fixture"),),
        strategy_intent="Admitted strategy", risk_intent="Bound exposure", expected_evidence=("holdout return",),
        assumptions=("complete bars",), decision_rules={"supports": "Review", "falsified": "Reject"},
        requested_by="operator:jared", actor=HYPOTHESIS_AGENT_OWNER,
    )
    brief_result = persist_hypothesis_brief(brief=brief, artifact_store=store)
    assert brief_result.ok, brief_result.errors
    validations = []
    definitions = (
        (register_strategy_implementation, validate_strategy_implementation, "build_strategy",
         "from trader.strategies import Strategy\nclass Candidate(Strategy):\n    @property\n    def strategy_id(self): return 'candidate:1'\n    def generate_orders(self, **kwargs): return ()\ndef build_strategy(**kwargs): return Candidate()\n"),
        (register_risk_manager_implementation, validate_risk_manager_implementation, "build_risk_manager",
         "from trader.risk import RiskManager\nclass CandidateRisk(RiskManager):\n    def validate(self, orders, context): return list(orders)\ndef build_risk_manager(**kwargs): return CandidateRisk()\n"),
    )
    for register, validate, factory, source in definitions:
        registered = register(name=factory, version="1", source_code=source, factory_name=factory,
                              parameter_schema={"type": "object", "properties": {}, "required": []},
                              capabilities=["bounded"], metadata={"portfolio_mode": "single_asset"}, artifact_store=store)
        assert registered.ok, registered.errors
        validated = validate(implementation_version_id=registered.data["implementation_version"]["implementation_version_id"], artifact_store=store)
        assert validated.ok, validated.errors
        validations.append(validated.data["implementation_validation_report"])
    strategy, risk = validations
    strategy_spec = create_strategy_specification(implementation_validation_ref=strategy["validation_id"], parameters={}, artifact_store=store)
    strategy_report = validate_strategy_specification(strategy_specification_id=strategy_spec.data["strategy_specification"]["strategy_specification_id"], artifact_store=store)
    risk_spec = create_risk_stack_specification(risk_managers=[{"implementation_validation_ref": risk["validation_id"], "parameters": {}}], artifact_store=store)
    risk_report = validate_risk_stack_specification(risk_stack_specification_id=risk_spec.data["risk_stack_specification"]["risk_stack_specification_id"], artifact_store=store)
    result = create_strategy_candidate_handoff(
        brief_handoff=brief_result.data["downstream_handoff"],
        catalogue_comparison={"comparison_id": "comparison:reuse", "implementation_version_id": strategy["implementation_version_id"],
                              "validation_ref": strategy["validation_id"], "direct_reuse_eligible": True, "decision_authority": "strategy_engineering_agent"},
        construction_decision="exact_reuse", strategy_validation_ref=strategy_report.data["strategy_specification_validation_report"]["validation_id"],
        risk_validation_ref=risk_report.data["risk_stack_specification_validation_report"]["validation_id"],
        next_decision="Review a prospective protocol before executing", artifact_store=store,
        data_refs=candidate_data_refs(store),
    )
    assert result.ok, result.errors
    return store, result.data["candidate"]["candidate_id"]


def candidate_data_refs(store):
    """Retain exact Data fixture identities without claiming market-data qualification."""
    references = []
    for kind in ("dataset_manifest", "data_quality_report"):
        record = store.save_artifact(artifact_type=kind, artifact_id=f"candidate-{kind}", domain_owner="Data",
                                     producer_tool="candidate_fixture", payload={"artifact_type": kind, "status": "captured", "dataset_id": "candidate-dataset"}, status="captured")
        references.append({"artifact_type": kind, "artifact_id": record.artifact_id, "domain_owner": "Data", "uri": record.uri,
                           "metadata": {"payload_sha256": json_payload_hash(record.payload), "source_hash": record.source_hash}})
    return references
