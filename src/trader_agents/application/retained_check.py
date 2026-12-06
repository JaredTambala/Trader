"""Check a closed Engineering attempt's sealed submission under a fresh Console writer."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import TYPE_CHECKING, Any

from mcp.shared.exceptions import McpError

from trader_agents.checkpointing import specialist_thread_config
from trader_agents.checkpointing.session_writer import SessionWriterLostError, check_session_writer
from trader_agents.contracts.authoring import AuthoringCheckpoint, AuthoringInvocation
from trader_agents.contracts.domain import AgentRole, SpecialistDelegation, SpecialistReturn
from trader_agents.model_runtime.middleware import validate_pending_command
from trader_agents.model_runtime.native_state import NATIVE_CHECKPOINT_VERSION
from trader_agents.specialists.component_engineering import component_operation_key
from trader_agents.specialists.strategy_engineering import engineering_invocation_id
from trader_mcp.protocol.authoring import AuthoringToolContext, RetainedCandidate
from trader_mcp.protocol.contracts import SideEffect
from trader_research.foundation import ArtifactReference, json_payload_hash
from trader_research.governance import (
    AttemptStatus, ComponentDecisionError, ConversationAttempt, ConversationContext,
    ConversationConflict, PublicConversation, PublicIntent, PublicTurn,
)

from .authoring_binding import _engineering_request

if TYPE_CHECKING:
    from .conversation import ConversationAuthoringWorker


class _CheckUnavailable(ValueError):
    """Public reason the exact saved package cannot be checked."""


@dataclass(frozen=True)
class _Submission:
    candidate: RetainedCandidate
    arguments: dict[str, Any]
    source: AuthoringInvocation


async def _load_submission(worker, state, turn) -> _Submission:
    build_turns = {item.turn_id for item in state.turns if item.role == "human"
                   and item.sequence < turn.sequence and item.intent is PublicIntent.EXECUTE
                   and item.context.selected_ref == turn.context.selected_ref}
    prior = next((item for item in reversed(state.attempts) if item.turn_id in build_turns), None)
    if not prior or prior.status is not AttemptStatus.FAILED or prior.stop_requested or not prior.session_id:
        raise _CheckUnavailable("Select a definition whose last build closed with a saved candidate before checking.")
    parent = await worker._checkpoint(prior.session_id)
    if parent.get("phase") != "terminal" or parent.get("status") != "blocked" or parent.get("active_delegations"):
        raise _CheckUnavailable("The original build has no closed handoff.")
    authoring = AuthoringCheckpoint.model_validate(parent["authoring"])
    source = authoring.invocation
    if (source.turn_id != prior.turn_id or source.attempt_id != prior.attempt_id or source.writer_id != prior.writer_id
            or parent["session_id"] != prior.session_id or prior.session_id != worker.session_id(source.attempt_id)
            or source.context != prior.context or source.context.selected_ref != turn.context.selected_ref
            or source.conversation_id != state.conversation_id or source.scope_id != state.scope_id
            or not source.working_id):
        raise _CheckUnavailable("The saved build belongs to a different conversation or definition.")
    working = worker.decisions.read(source.working_id)
    grant = next((item for item in working.receipts if item.receipt_id == source.authorization_receipt_id
                  and item.meaning_receipt_id == source.meaning_receipt_id and item.command.action == "authorize_work"
                  and item.pins and item.pins.definition_ref == source.context.selected_ref), None)
    if grant is None:
        raise _CheckUnavailable("The original build has no matching accepted definition and work grant.")
    delegations = [SpecialistDelegation.model_validate(item) for item in parent["delegations"]
                   if item["task"]["role"] == AgentRole.STRATEGY_ENGINEERING.value]
    if len(delegations) != 1:
        raise _CheckUnavailable("The closed build does not identify a single Engineering author.")
    delegation = delegations[0]
    returns = [SpecialistReturn.model_validate(item) for item in parent["specialist_returns"]
               if item["delegation_id"] == delegation.delegation_id]
    if (delegation.delegation_id not in authoring.verified_delegation_ids or len(returns) != 1
            or returns[0].status.value != "failed" or returns[0].attempt_id != delegation.attempt_id
            or delegation.session_id != prior.session_id or returns[0].session_id != prior.session_id
            or not {"component_deadline_unavailable", "model_call_failed", "candidate_repair_exhausted"}.intersection(
                issue.code for issue in returns[0].blockers)):
        raise _CheckUnavailable("There is no verified failure before dispatch of the saved independent check.")
    saved = await worker.checkpointer.aget_tuple(specialist_thread_config(
        session_id=prior.session_id, delegation_id=delegation.delegation_id))
    if saved is None:
        raise _CheckUnavailable("The original Engineering handoff is unavailable.")
    request = _engineering_request(source, delegation, grant)
    return _sealed_submission(saved.checkpoint["channel_values"], request, source, delegation, returns[0],
                              parent["session_digest"], grant, working, worker, turn)


def _sealed_submission(native, request, source, delegation, returned, session_digest, grant, working,
                       worker, turn) -> _Submission:
    pins = native["pins"]
    role = native["role_state"]
    life = role["lifecycle"]
    handoff = life.get("check_handoff")
    command = validate_pending_command(native)
    if (native["checkpoint_version"] != NATIVE_CHECKPOINT_VERSION
            or pins["role"] != returned.role or pins["program_id"] != returned.program_id
            or pins["model_profile_id"] != returned.model_profile_id or pins["tool_catalog_id"] != returned.tool_catalog_id
            or pins["session_digest"] != session_digest or pins["session_id"] != delegation.session_id
            or pins["invocation_id"] != engineering_invocation_id(delegation, request)
            or role["invocation_id"] != pins["invocation_id"]
            or life["component_request_digest"] != json_payload_hash(request.model_dump(mode="json"))
            or life["candidate_attempt_id"] != delegation.attempt_id):
        raise _CheckUnavailable("The closed build identity does not match.")
    if "candidate_repair_exhausted" in {issue.code for issue in returned.blockers}:
        if command is not None:
            raise _CheckUnavailable("The last build still has an unsettled command.")
        return _failed_package(worker, turn, life, source, delegation, grant, working)
    if life["submission_history"] or life["admission_failed"] or life["admission_passed"]:
        raise _CheckUnavailable("The closed build identity or submission history does not match.")
    if "model_call_failed" in {issue.code for issue in returned.blockers}:
        if command is not None or handoff or role["phase"] != "construct":
            raise _CheckUnavailable("The saved write is not a settled, unsubmitted candidate.")
        return _numerical_write(life, source, delegation, grant, working)
    if (not handoff or role["phase"] != "admit" or "compile" not in life["checks_passed"]
            or handoff["files"] != life["candidate_files"] or not life["package_source_hash"]
            or handoff["files"].get(handoff["implementation_path"]) != life["package_source_hash"]
            or command is None or command.tool_name != "research_submit_python_revision" or command.recovery != "reconcile"):
        raise _CheckUnavailable("The closed handoff lacks a compiled package and an exact pending submission.")
    arguments = dict(command.arguments)
    arguments.pop("_trader_mutation_reason", None)
    if (arguments["operation_key"] != component_operation_key(delegation, life["repair_count"])
            or arguments["definition_ref"] != grant.pins.definition_ref.to_dict()
            or arguments["formal_report_ref"] != grant.pins.formal_report_ref.to_dict()
            or arguments["candidate_package_id"] != life["package_id"]
            or arguments["expected_revision"] != source.working_revision
            or arguments["version"] != handoff["version"] or arguments["factory_name"] != handoff["factory_name"]
            or not 0 < arguments["timeout_seconds"] <= grant.command.budget.max_wall_time_seconds
            or any(item.operation_key == arguments["operation_key"] for item in working.attempts)):
        raise _CheckUnavailable("The submission changed or its original check already has a reservation.")
    return _Submission(RetainedCandidate(life["package_id"], life["package_source_hash"], delegation.attempt_id),
                       arguments, source)


def _failed_package(worker, turn, life, source, delegation, grant, working) -> _Submission:
    """Bind a fresh one-check grant to an explicitly selected, previously rejected package."""
    refs = turn.context.evidence_refs
    if (len(refs) != 2 or not life["admission_failed"] or life["admission_passed"]
            or not life["workspace_destroyed"] or not life.get("numerical_assignment")):
        raise _CheckUnavailable("Select the exact rejected numerical implementation and its report.")
    original = (ArtifactReference(**life["checked_implementation"]), ArtifactReference(**life["checked_report"]))
    previous = worker.decisions.evidence.check(working, *original, passed=False)
    rejected = previous
    if tuple(refs) != original:
        rejected = worker.decisions.evidence.check(working, refs[0], refs[1], passed=False)
        prefix = f"check:{delegation.attempt_id}:{life['package_id']}:"
        if (rejected.status != "failed" or rejected.pins != previous.pins
                or rejected.revision <= previous.revision or not rejected.operation_key.startswith(prefix)):
            raise _CheckUnavailable("The selected rejection is not a later check of the same Engineering package.")
    fresh = next((r for r in working.receipts if r.revision == rejected.revision + 1), None)
    if (previous.status != "failed" or previous.authorization_receipt_id != grant.receipt_id
            or previous.actor != "agent:" + delegation.attempt_id or previous.pins != grant.pins
            or fresh is None or fresh.command.action != "authorize_work" or fresh.pins != previous.pins
            or fresh.meaning_receipt_id != grant.meaning_receipt_id or fresh.command.budget.max_attempts != 1):
        raise _CheckUnavailable("A new single-check grant for the same accepted meaning and cases is required.")
    record = worker.decisions.artifacts.load_artifact_record(
        "implementation_version", refs[0].uri.rsplit("/", 1)[-1]).payload
    history = life.get("submission_history") or []
    if not history or not life.get("package_id"):
        raise _CheckUnavailable("The original submitted package is unavailable.")
    saved = history[-1]
    args = saved["arguments"]
    digest = record["source_hash"]
    if (json_payload_hash(record) != refs[0].metadata["payload_sha256"]
            or digest != life["package_source_hash"] or digest != saved["source_sha256"]
            or life["candidate_files"] != {"implementation.py": digest}
            or args["candidate_package_id"] != life["package_id"]
            or args["operation_key"] != previous.operation_key
            or args["implementation_kind"] != "signal"
            or args["factory_name"] != record["entrypoint"]["factory_name"]):
        raise _CheckUnavailable("The submitted source or factory differs from the rejected implementation.")
    candidate = RetainedCandidate(life["package_id"], digest, delegation.attempt_id)
    arguments = {
        "candidate_package_id": candidate.package_id, "implementation_kind": "signal",
        "name": record["name"], "version": "recheck-" + fresh.receipt_id, "factory_name": args["factory_name"],
        "definition_ref": fresh.pins.definition_ref.to_dict(), "formal_report_ref": fresh.pins.formal_report_ref.to_dict(),
        "previous_implementation_ref": refs[0].to_dict(), "expected_revision": fresh.revision,
        "timeout_seconds": fresh.command.budget.max_wall_time_seconds,
    }
    return _Submission(candidate, arguments, source.model_copy(update={
        "working_revision": fresh.revision, "authorization_receipt_id": fresh.receipt_id,
    }))


def _numerical_write(life, source, delegation, grant, working) -> _Submission:
    """Pin a single observed repair write when the next model call failed before handoff."""
    files = life.get("candidate_files", {})
    digest = files.get("implementation.py", "")
    previous = next((a for a in reversed(working.attempts) if a.revision <= source.working_revision
                     and a.authorization_receipt_id == grant.receipt_id), None)
    if (not life.get("numerical_assignment") or life.get("component_kind") != "signal"
            or not life.get("workspace_id") or life.get("package_id") or len(files) != 1
            or not re.fullmatch("[a-f0-9]{64}", digest)
            or not previous or previous.status != "failed" or previous.pins != grant.pins
            or not previous.implementation_ref or not previous.report_ref
            or life.get("repair_predecessor") != previous.implementation_ref.to_dict()
            or life.get("prior_failure", {}).get("reservation_id") != previous.reservation_id):
        raise _CheckUnavailable("The closed build has no verified numerical repair write.")
    candidate = RetainedCandidate("retained_write_" + digest, digest, delegation.attempt_id, life["workspace_id"])
    arguments = {
        "name": life["component_name"], "implementation_kind": "signal", "version": "repair-" + digest[:16],
        "factory_name": "build_component", "candidate_package_id": candidate.package_id,
        "definition_ref": grant.pins.definition_ref.to_dict(), "formal_report_ref": grant.pins.formal_report_ref.to_dict(),
        "previous_implementation_ref": previous.implementation_ref.to_dict(),
        "expected_revision": source.working_revision, "timeout_seconds": grant.command.budget.max_wall_time_seconds,
    }
    return _Submission(candidate, arguments, source)


def _receipt(worker, submission, attempt_id, operation):
    working = worker.decisions.read(submission.source.working_id)
    receipt = next((item for item in working.attempts if item.operation_key == operation), None)
    if receipt and (receipt.actor != "agent:" + attempt_id or receipt.authorization_receipt_id != submission.source.authorization_receipt_id
                    or receipt.pins.definition_ref != submission.source.context.selected_ref):
        raise _CheckUnavailable("The check receipt belongs to a different checker or grant.")
    return working, receipt


async def check_saved_candidate(worker: ConversationAuthoringWorker, state: PublicConversation, turn: PublicTurn,
                                attempt: ConversationAttempt, writer: str) -> PublicConversation:
    """Run one submission-only check or recover its receipt without another dispatch."""
    cid = state.conversation_id
    refs: tuple[ArtifactReference, ...] = ()
    status = AttemptStatus.FAILED
    try:
        submission = await _load_submission(worker, state, turn)
        source, candidate = submission.source, submission.candidate
        # The immutable reservation exposes both authorship and the distinct checker across restarts.
        operation = f"check:{candidate.author_attempt_id}:{candidate.package_id}:{attempt.attempt_id}"
        working, receipt = _receipt(worker, submission, attempt.attempt_id, operation)
        if not receipt and not attempt.job_ids and not attempt.stop_requested and attempt.status is AttemptStatus.RESERVED:
            if (source.authorization_receipt_id is None or state.context.selected_ref != turn.context.selected_ref
                    or working.revision != source.working_revision
                    or working.meaning_receipt_id != source.meaning_receipt_id
                    or working.authorization_receipt_id != source.authorization_receipt_id):
                raise _CheckUnavailable("The selection, accepted definition or work grant has changed since the saved build.")
            worker.decisions.get_authoring_authority(working.working_id, source.authorization_receipt_id)
            invocation = worker._invocation(state, turn, attempt.attempt_id, writer)
            if invocation.working_revision != source.working_revision:
                raise _CheckUnavailable("The working revision changed before checking.")
            result = await _dispatch(worker, state, attempt, invocation, submission, operation)
            working, receipt = _receipt(worker, submission, attempt.attempt_id, operation)
            if result.isError and not receipt:
                raise _CheckUnavailable("Trader rejected the saved submission before reserving an independent check.")
        if receipt and receipt.status in {"completed", "failed"}:
            passed = receipt.status == "completed"
            if receipt.report_ref and receipt.implementation_ref:
                if worker.decisions.evidence.check(working, receipt.implementation_ref, receipt.report_ref, passed=passed) != receipt:
                    raise _CheckUnavailable("The independent report could not be matched to this check.")
                report = worker.decisions.artifacts.load_artifact_record(
                    "implementation_validation_report", receipt.report_ref.uri.rsplit("/", 1)[-1]).payload
                if report["source_hash"] != candidate.source_hash:
                    raise _CheckUnavailable("The independent report describes different source.")
                refs = (receipt.implementation_ref, receipt.report_ref)
            text = ("The saved candidate passed the independent check. Review it for adoption."
                    if passed else "The saved candidate failed its independent check. Review the check result.")
            status = AttemptStatus.SUCCEEDED if passed else AttemptStatus.FAILED
        elif attempt.stop_requested and not receipt and not attempt.job_ids:
            text, status = "The check was stopped before dispatch.", AttemptStatus.CANCELLED
        else:
            text, status = "The check outcome is unresolved. Trader will reopen its receipt before continuing.", AttemptStatus.AMBIGUOUS
    except (_CheckUnavailable, ComponentDecisionError, ConversationConflict, ValueError, KeyError, TypeError) as exc:
        text = str(exc) if isinstance(exc, _CheckUnavailable) else "Trader could not verify the saved handoff and its authority."
    except (ExceptionGroup, McpError, OSError) as exc:
        if isinstance(exc, ExceptionGroup) and exc.subgroup(SessionWriterLostError):
            raise
        current = worker.conversations.read(cid)
        actual = next(item for item in current.attempts if item.attempt_id == attempt.attempt_id)
        if actual.job_ids:
            text, status = "The check outcome is unresolved. Trader will reopen its receipt before continuing.", AttemptStatus.AMBIGUOUS
        else:
            text = "Trader could not open the independent checker."
    await check_session_writer()
    if status != AttemptStatus.AMBIGUOUS:
        worker._reply(cid, turn, operation_key="saved-check-" + attempt.attempt_id,
                      role="system", text=text, context=ConversationContext(selected_ref=turn.context.selected_ref,
                      evidence_refs=refs), invocation=attempt)
    worker.conversations.resolve_attempt(cid, attempt_id=attempt.attempt_id, writer_id=writer, status=status, outcome=text)
    return worker.conversations.read(cid)


def _check_seconds(seconds: int, channel_seconds: float) -> int:
    if not 1 <= seconds <= channel_seconds:
        raise _CheckUnavailable("The connection cannot support the full saved check deadline. No check was reserved.")
    return seconds


async def _dispatch(worker, state, attempt, invocation, submission, operation):
    context = AuthoringToolContext(
        requested_by=state.requested_by, scope_id=state.scope_id, actor="agent:" + attempt.attempt_id,
        role="strategy_engineering_agent", conversation_id=state.conversation_id, attempt_id=attempt.attempt_id,
        delegation_id=attempt.attempt_id, working_id=invocation.working_id, definition_ref=invocation.context.selected_ref,
        authorization_receipt_id=invocation.authorization_receipt_id, effects=frozenset({SideEffect.LOCAL_MUTATING}),
        capabilities=frozenset({"research_submit_python_revision"}), seeds={"python": 0}, retained_candidate=submission.candidate,
    )
    async with worker.open_mcp(context, invocation) as client:
        seconds = _check_seconds(submission.arguments["timeout_seconds"], client.read_timeout_seconds)
        arguments = {**submission.arguments, "operation_key": operation, "timeout_seconds": seconds}
        await check_session_writer()
        worker.conversations.link_execution(state.conversation_id, attempt_id=attempt.attempt_id,
                                            writer_id=attempt.writer_id, job_ids=(operation,))
        return await client.check_retained_candidate(arguments, check_authority=check_session_writer)
