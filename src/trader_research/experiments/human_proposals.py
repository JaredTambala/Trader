"""Human-authored exploratory protocols from exact accepted candidate evidence.

This entrypoint retains the actual human actor. It shares the canonical proposal
builder and pinning validators with specialist design, without acquiring an agent
identity or granting protocol approval, experiment execution or scientific claims.
"""

from collections.abc import Mapping
from dataclasses import dataclass
import math
from typing import Any

from trader.runtime.operator_control import is_human_operator_principal
from trader_research.foundation import ApplicationResult, ResearchArtifactStore, ResearchArtifactStoreError, error_result, json_payload_hash, stable_research_id, success_result
from trader_research.governance.handoffs import ArtifactReportRef
from trader_research.governance.orchestration.enums import DatasetRole, ResearchObjectiveStatus
from trader_research.governance.orchestration.protocols import CostAssumption, InitialPortfolio, MaterialAssumption, ObjectiveConstraint, ProtocolDataset, ProtocolRiskManager, ProtocolStrategy, ResearchObjective
from trader_research.governance.orchestration.proposals import ExperimentDesignRequest, build_experiment_protocol_proposal
from trader_research.governance.orchestration.services import _pin_experiment_design, _save_proposal_idempotently

COMMAND = "research_create_human_experiment_protocol_proposal"


@dataclass(frozen=True)
class HumanProtocolAssumptions:
    """Explicit human choices for one exploratory baseline backtest."""

    initial_cash: float
    currency: str
    commission_per_order: float
    slippage_bps: float
    max_bars: int
    deterministic_seed: int
    max_runs: int
    claim_scope: str

    def __post_init__(self) -> None:
        """Reject unsupported scope, costs and budgets before any artifact is retained."""
        if self.currency != "USD" or self.claim_scope != "exploratory_single_backtest" or self.max_runs != 1:
            raise ValueError("Human protocol authoring supports one exploratory USD baseline backtest")
        for value in (self.initial_cash, self.commission_per_order, self.slippage_bps):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError("Cash and cost assumptions must be finite nonnegative numbers")
        if self.initial_cash <= 0:
            raise ValueError("Initial cash must be positive")
        if type(self.max_bars) is not int or not 1 <= self.max_bars <= 1_000_000:
            raise ValueError("max_bars must be an integer from 1 through 1000000")
        if type(self.deterministic_seed) is not int or not 0 <= self.deterministic_seed <= 2**31 - 1:
            raise ValueError("deterministic_seed must be a nonnegative 32-bit integer")
        if type(self.max_runs) is not int:
            raise ValueError("max_runs must be the integer 1")

    def to_dict(self) -> dict[str, Any]:
        """Return complete explicit assumptions for identity and material approval."""
        from dataclasses import asdict
        return asdict(self)


def _reference(store: ResearchArtifactStore, kind: str, identity: str) -> ArtifactReportRef:
    record = store.load_artifact_record(kind, identity)
    return ArtifactReportRef(identity, kind, record.domain_owner, record.uri,
        metadata={"payload_sha256": json_payload_hash(record.payload), "source_hash": record.source_hash})


def _require_single_symbol_baseline(brief: Mapping[str, Any]) -> None:
    requirements = brief["data_requirements"]
    if len(requirements) != 1 or len(requirements[0]["symbols"]) != 1:
        raise ValueError("The exploratory baseline requires one exact accepted single-symbol Data requirement; multi-symbol bar and cycle budgets are not supported")


def create_human_experiment_protocol_proposal(
    *, candidate_ref: Mapping[str, Any], brief_payload_sha256: str,
    assumptions: HumanProtocolAssumptions, owner: str, artifact_store: ResearchArtifactStore,
) -> ApplicationResult:
    """Build and retain an unapproved proposal derived from the owner's accepted candidate.

    Args:
        candidate_ref: Exact canonical candidate with a required payload hash.
        brief_payload_sha256: Exact accepted intent hash displayed to the human.
        assumptions: Explicit bounded baseline costs, starting state and run budget.
        owner: Authenticated human identity supplied by trusted composition.
        artifact_store: Canonical transaction-owned reader and staged writer.

    Returns:
        Immutable objective/proposal payloads or actionable authority/evidence blockers.
    """
    from trader_research.experiments.candidate_handoff import resolve_strategy_candidate_handoff
    from trader_research.governance.handoffs import DataRequirement
    try:
        if not is_human_operator_principal(owner):
            raise ValueError("Human protocol authoring requires an authenticated human owner")
        reference = ArtifactReportRef.from_dict(candidate_ref)
        canonical_ref = _reference(artifact_store, "strategy_candidate_handoff", reference.artifact_id)
        if (reference.artifact_type != canonical_ref.artifact_type or reference.uri != canonical_ref.uri
                or reference.domain_owner != canonical_ref.domain_owner
                or reference.metadata.get("payload_sha256") != canonical_ref.metadata["payload_sha256"]):
            raise ValueError("Candidate reference is stale or incompatible")
        resolved = resolve_strategy_candidate_handoff(candidate_ref=reference.artifact_id, artifact_store=artifact_store)
        if not resolved.ok:
            raise ValueError(str(resolved.errors[0]["message"]))
        candidate, brief = resolved.data["candidate"], resolved.data["hypothesis_brief"]
        brief_ref = _reference(artifact_store, "hypothesis_card", candidate["brief_ref"]["brief_ref"]["artifact_id"])
        if (brief["status"] != "accepted" or brief["requested_by"] != owner or brief["actor"] != owner
                or brief_ref.metadata["payload_sha256"] != brief_payload_sha256):
            raise ValueError("Exact accepted brief must belong to the human proposing the experiment")
        _require_single_symbol_baseline(brief)
        strategy = resolved.data["strategy_specification"]
        risks = resolved.data["risk_stack_specification"]["risk_managers"]
        strategy_ref = _reference(artifact_store, "implementation_version", strategy["implementation_version_id"])
        risk_refs = tuple(_reference(artifact_store, "implementation_version", item["implementation_version_id"]) for item in risks)
        objective_identity = {"candidate_ref": canonical_ref.to_dict(), "brief_ref": brief_ref.to_dict(),
                              "owner": owner, "assumptions": assumptions.to_dict()}
        objective_id = stable_research_id("research_objective", objective_identity)
        objective = ResearchObjective(
            objective_id=objective_id, statement=brief["question"], success_criteria=tuple(brief["expected_evidence"]),
            requested_by=owner, actor=owner, status=ResearchObjectiveStatus.APPROVED,
            constraints=(ObjectiveConstraint("claim_scope", assumptions.claim_scope, "One exploratory baseline, without independent confirmation"),),
            supplied_artifact_refs=tuple({item.uri: item for item in (canonical_ref, brief_ref, strategy_ref, *risk_refs)}.values()),
        )
        data_refs = {item["artifact_type"]: ArtifactReportRef.from_dict(item) for item in candidate["data_refs"]}
        manifest = artifact_store.load_artifact_record("dataset_manifest", data_refs["dataset_manifest"].artifact_id)
        if manifest.payload.get("source_filter") not in {None, ""}:
            raise ValueError("Source-filtered Data is not supported by canonical backtests; explicitly select an unfiltered qualified Data scope and create a new candidate")
        design = ExperimentDesignRequest(
            strategy=ProtocolStrategy.from_dict({"implementation_ref": strategy_ref.to_dict(), **{
                key: strategy[key] for key in ("parameters", "sizing", "portfolio_mode", "required_runtime_context",
                                               "execution_assumptions", "tunable_fields", "provenance_refs", "prediction_bindings") if key in strategy}}),
            risk_managers=tuple(ProtocolRiskManager(implementation_ref=ref, parameters=item["parameters"],
                                                    tunable_fields=tuple(item.get("tunable_fields") or ())) for item, ref in zip(risks, risk_refs, strict=True)),
            datasets=(ProtocolDataset("accepted_brief_baseline", DatasetRole.BASELINE,
                DataRequirement.from_dict(brief["data_requirements"][0]), data_refs["dataset_manifest"], data_refs["data_quality_report"]),),
            costs=(CostAssumption("commission", assumptions.commission_per_order, "USD"),
                   CostAssumption("slippage", assumptions.slippage_bps, "bps")),
            initial_portfolio=InitialPortfolio(assumptions.initial_cash, assumptions.currency),
            robustness_requirements=(), evaluation_questions=(brief["question"],), falsification_criteria=(brief["falsifier"],),
            material_assumptions=(MaterialAssumption("human_execution_scope", "execution", "Use exactly these exploratory costs and execution limits", assumptions.to_dict()),
                *(MaterialAssumption(f"brief_assumption_{index}", "research", text, {"statement": text}) for index, text in enumerate(brief["assumptions"]))),
            requested_approver=owner, deterministic_seed=assumptions.deterministic_seed, max_runs=1,
            runtime_limits={"max_bars": assumptions.max_bars}, log_cycle_details=False, optimizer_profile="not_applicable",
        )
        pinned = _pin_experiment_design(design, artifact_store)
        proposal = build_experiment_protocol_proposal(objective=objective, design=pinned.design,
            task_id=stable_research_id("human_protocol_request", objective_identity), requested_by=owner,
            proposed_by=owner, input_refs=pinned.input_refs)
        artifact_store.save_artifact(artifact_type="research_objective", artifact_id=objective_id, domain_owner="Orchestration",
            producer_tool=COMMAND, requested_by=owner, actor=owner, status="approved", payload=objective.to_dict(),
            source_hash=json_payload_hash(objective.to_dict()))
        record = _save_proposal_idempotently(artifact_store, proposal=proposal, command=COMMAND, requested_by=owner, actor=owner)
    except (ValueError, KeyError, TypeError, ResearchArtifactStoreError) as exc:
        return error_result(command=COMMAND, code="human_protocol_proposal_failed", message=str(exc))
    return success_result(command=COMMAND, data={"research_objective": objective.to_dict(), "experiment_protocol_proposal": proposal.to_dict()},
                          artifacts={"experiment_protocol_proposal": record.reference().to_dict()})
