"""Final Supervisor review of a formally checked definition awaiting a human decision."""

from dataclasses import dataclass
from typing import Literal

from pydantic import Field

from trader_agents.contracts.authoring import AuthoringDecision, MethodsStopReview
from trader_agents.contracts.domain import CanonicalEvidenceRef, CoordinatorAction, CoordinatorDecision, SpecialistDelegation, SpecialistReturn, SpecialistStatus, StrictPublicModel, PublicIssue
from trader_agents.contracts.methods import METHODS_ARTIFACT_TYPES
from trader_agents.mcp.policy import PolicyViolation
from trader_agents.specialists.methods_policy import tool_reference


class ProposalAssessment(StrictPublicModel):
    """Supervisor judgment on an already verified, selected proposal."""

    outcome: Literal["ask_for_meaning", "blocked"]
    summary: str = Field(min_length=1, max_length=1500,
        description="In a short paragraph, explain the attempts, the formal result and any remaining limitation.")

@dataclass(frozen=True)
class ProposalReview:
    """Verified Methods history and the exact three references for one pending proposal."""

    attempts: tuple[SpecialistReturn, ...]
    refs: tuple[CanonicalEvidenceRef, ...]
    question: str = "Do you accept this definition, or would you like to revise it?"

    @classmethod
    def from_checkpoint(cls, state: dict) -> "ProposalReview | None":
        """Select a single verified proposal after any unsuccessful Methods attempts."""
        payloads = state.get("specialist_returns", ())
        verified = set(state["authoring"].get("verified_delegation_ids", ()))
        if not payloads or any(row["role"] != "quant_methods_agent" or row["delegation_id"] not in verified
                               for row in payloads):
            return None
        attempts = tuple(SpecialistReturn.model_validate(row) for row in payloads)
        if any(row.status not in {SpecialistStatus.FAILED, SpecialistStatus.BLOCKED} for row in attempts[:-1]):
            return None
        last = attempts[-1]
        if (last.status not in {SpecialistStatus.PARTIAL, SpecialistStatus.CONDITIONAL}
                or [issue.code for issue in last.blockers] != ["methods_awaiting_acceptance"]):
            return None
        pins = last.blockers[0].details.get("brief_refs")
        refs = tuple(ref for ref in last.evidence_refs if ref.artifact_type in METHODS_ARTIFACT_TYPES)
        if (len(refs) != len(METHODS_ARTIFACT_TYPES) or {r.artifact_type for r in refs} != METHODS_ARTIFACT_TYPES
                or not isinstance(pins, list) or len(pins) != len(refs)
                or any(tool_reference(ref) not in pins for ref in refs)):
            return None
        return cls(attempts, refs)

    def model_context(self) -> dict:
        """Describe each actual outcome, the proposed meaning and the outstanding choice."""
        return {"attempts": [{"status": row.status.value, "findings": row.findings,
                              "blockers": [issue.code for issue in row.blockers]} for row in self.attempts],
                "operator_question": self.question}

    def bind(self, decision: AuthoringDecision) -> AuthoringDecision:
        """Attach the verified history and proposal pins to the Supervisor's meaning review."""
        if decision.action not in {CoordinatorAction.STOP_FAIL_CLOSED, CoordinatorAction.ASK_OPERATOR}:
            raise PolicyViolation("proposal_requires_human_review", "The saved proposal awaits human meaning acceptance.")
        ids = [row.delegation_id for row in self.attempts]
        if (set(decision.reviewed_delegation_ids) - set(ids)
                or any(ref not in self.refs for ref in decision.cited_evidence_refs)):
            raise PolicyViolation("proposal_review_mismatch", "The review names work outside the verified proposal.")
        if decision.action is CoordinatorAction.STOP_FAIL_CLOSED:
            return decision.model_copy(update={"reviewed_delegation_ids": ids, "cited_evidence_refs": list(self.refs)})
        return decision.model_copy(update={"reviewed_delegation_ids": ids, "cited_evidence_refs": list(self.refs),
            "operator_question": self.question, "permitted_next_actions": ["accept_meaning", "revise"]})

    def decision(self, assessment: ProposalAssessment) -> AuthoringDecision:
        """Build the exact public decision from the judgment and verified evidence."""
        asking = assessment.outcome == "ask_for_meaning"
        return self.bind(AuthoringDecision(action=CoordinatorAction.ASK_OPERATOR if asking else CoordinatorAction.STOP_FAIL_CLOSED,
            summary=assessment.summary, operator_question=self.question if asking else None,
            criteria_applied=["Verified Methods attempts and exact proposal evidence"],
            blockers=[] if asking else [PublicIssue(code="proposal_review_blocked", message=assessment.summary)]))

    def public_reply(self, decision: CoordinatorDecision) -> str:
        """Include the human decision in Console history as well as the stored decision."""
        if decision.action is CoordinatorAction.ASK_OPERATOR and self.question not in decision.summary:
            return decision.summary.rstrip() + "\n\n" + self.question
        return decision.summary

def needs_methods_stop_review(delegation: SpecialistDelegation, returned: SpecialistReturn) -> bool:
    """Review the effects of a stopped write-capable Methods assignment."""
    return (
        returned.role == "quant_methods_agent"
        and delegation.task.mutation_requested
        and returned.status in {SpecialistStatus.BLOCKED, SpecialistStatus.FAILED}
        and bool(returned.blockers)
        and not returned.unresolved_questions
    )


def stopped_methods_draft(delegation: SpecialistDelegation, returned: SpecialistReturn,
                          records: list[dict]) -> MethodsStopReview:
    """Describe only outputs written by this attempt and linked by the verified formal report."""
    inputs = {ref.uri for ref in delegation.required_input_refs}
    pins = {ref.uri: ref for ref in returned.evidence_refs}
    owned = [r for r in records if r["actor"] == "agent:" + returned.attempt_id
             and r["reference"]["uri"] not in inputs]
    drafts = [pins[r["reference"]["uri"]] for r in owned if r["producer_tool"] == "research_define_component"
              and r["reference"]["artifact_type"] == "component_definition"]
    reports = [r for r in owned if r["producer_tool"] == "research_validate_component"
               and r["reference"]["artifact_type"] == "component_formal_report"]
    if not drafts:
        return MethodsStopReview(delegation_id=returned.delegation_id,
                                 finding="No new Methods draft was verified for this assignment.", evidence_refs=())
    findings = ["Methods saved a draft." if len(drafts) == 1 else f"Methods saved {len(drafts)} draft versions."]
    refs = []
    for index, draft in enumerate(drafts, start=1):
        refs.append(draft)
        label = "The formal check" if len(drafts) == 1 else f"The check for draft {index}"
        for record in reports:
            report = record["payload"]
            if report.get("definition") != tool_reference(draft):
                continue
            refs.append(pins[record["reference"]["uri"]])
            if report.get("valid") is True:
                findings.append(f"{label} passed.")
            elif report.get("valid") is False:
                reasons = report.get("blockers") or []
                reason = f" {str(reasons[0]).rstrip('.')}." if reasons else ""
                findings.append(f"{label} rejected the definition.{reason}")
    return MethodsStopReview(delegation_id=returned.delegation_id, finding=" ".join(findings)[:1050],
                             evidence_refs=tuple(refs))


def bind_stopped_methods_review(decision: CoordinatorDecision, review: MethodsStopReview,
                               delegations: list[dict], returns: list[dict]) -> CoordinatorDecision:
    """Publish the verified partial result while preserving the stopped decision and its causes."""
    if decision.action is not CoordinatorAction.STOP_FAIL_CLOSED or review.delegation_id not in decision.reviewed_delegation_ids:
        raise ValueError("stopped Methods finding does not belong to the blocked review")
    assignment = next(item for item in delegations if item["delegation_id"] == review.delegation_id)
    current = next(item for item in returns if item["delegation_id"] == review.delegation_id)
    local_uris = {ref["uri"] for ref in [*assignment["required_input_refs"], *current["evidence_refs"]]}
    other_uris = {ref["uri"] for item in returns if item["delegation_id"] != review.delegation_id
                  for ref in item["evidence_refs"]}
    retained = [ref for ref in decision.cited_evidence_refs if ref.uri not in local_uris or ref.uri in other_uris]
    refs = list(review.evidence_refs) + [ref for ref in retained if ref not in review.evidence_refs]
    return decision.model_copy(update={
        "summary": review.summary_for(decision.blockers[0]),
        "cited_evidence_refs": refs[:24],
    })
