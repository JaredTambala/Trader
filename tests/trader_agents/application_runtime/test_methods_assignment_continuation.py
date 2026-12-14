"""Subject: A researcher revises a selected Methods result after the worker restarts.
Level: Conversation worker integration.
Collaborators: A deterministic HTTP peer drives the graph, persisted checkpoints, local MCP and validator.
Guarantees: The reply identifies its assignment, one successor preserves the untouched cases, and
    replay or stale selection cannot repeat the work or grant Engineering authority.
Non-goals: Live model quality and signal predictive value.
"""

from dataclasses import replace
from tempfile import TemporaryDirectory
from pathlib import Path

import httpx
import anyio
import pytest
from langgraph.checkpoint.memory import InMemorySaver, PersistentDict

from trader_agents import development_model_profiles, first_slice_programs
from trader_agents.model_runtime.profiles import NEMOTRON_ULTRA_MODEL_PROFILE_ID
from trader_agents.model_runtime.providers import open_chat_model
from trader_research.foundation import ArtifactReference
from trader_research.governance import (
    ComponentDecisionCommand,
    ConversationContext,
    ConversationConflict,
    PublicIntent,
    TurnCommand,
)
from tests.trader_agents.application_runtime.support.conversation import setup
from tests.trader_agents.support.assignment_ema import (
    choices,
    controlled_lineage,
    crossover,
)
from tests.trader_agents.support.delegation_wire import WirePeer
from tests.trader_research.governance.support.component_decisions import context


def test_methods_revises_selected_result_after_worker_recreation(tmp_path):
    """Continue the selected result after recreating the worker and replay the completed operation."""
    anyio.run(_exercise, tmp_path)


async def _exercise(tmp_path):
    """A selected specialist result continues once with its exact prior evidence after worker recreation."""
    ctx = context()
    methods = ctx["methods"]
    original = ArtifactReference(
        **methods.define(controlled_lineage()[0]).artifacts["definition"]
    )
    failed = methods.validate(original)
    assert not failed.ok and failed.data["formal_report"]["blockers"]
    report = ArtifactReference(**failed.artifacts["formal_report"])
    root = ctx["human"].create(original)
    first = "Repair the three worked examples for the selected daily 10/30 EMA. Preserve its calculation and one-session horizon."
    follow = "Keep the rule and both crossing cases. Change only the no-cross example to 31 equal closes of 103."
    peer = WirePeer([*choices(first, followup=False), *choices(follow, followup=True)])
    profile = development_model_profiles().get(NEMOTRON_ULTRA_MODEL_PROFILE_ID)
    directory = TemporaryDirectory(dir=tmp_path)

    def open_saver():
        slots = iter(("checkpoints", "writes", "blobs"))

        def storage(*args):
            path = Path(directory.name) / next(slots)
            value = PersistentDict(*args, filename=str(path))
            if path.exists():
                value.load()
            return value

        return InMemorySaver(factory=storage)

    saver = open_saver()

    def build(model, conversations=None):
        _, service, worker, *_ = setup(
            [], canonical=ctx, conversations=conversations, checkpointer=saver
        )
        worker.model = model
        worker.programs = first_slice_programs(model_profile_id=profile.profile_id)
        worker.policy = replace(
            worker.policy,
            model_profile_id=profile.profile_id,
            validator_sha256=failed.data["formal_report"]["validator_sha256"],
        )
        return service, worker

    async with open_chat_model(
        profile,
        environment={"TRADER_AGENTS_LLM_API_KEY": "offline-fixture"},
        transport=httpx.MockTransport(peer.reply),
    ) as model:
        service, worker = build(model)
        state, turn = service.start(
            TurnCommand(
                operation_key="start",
                expected_revision=0,
                intent=PublicIntent.PROPOSE,
                text=first,
                context=ConversationContext(
                    selected_ref=original, evidence_refs=(report,)
                ),
            )
        )
        state = await worker.run_turn(state.conversation_id, turn.turn_id)
        peer.save(tmp_path, "methods")
        replies = [t for t in state.turns if t.delegation_id]
        assert replies, [(t.role, t.text) for t in state.turns]
        reply = replies[-1]
        successor = next(
            r
            for r in reply.context.evidence_refs
            if r.artifact_type == "component_definition" and r != original
        )
        checked = next(
            r
            for r in reply.context.evidence_refs
            if r.artifact_type == "component_formal_report" and r != report
        )
        ctx["human"].decide(
            root.working_id,
            ComponentDecisionCommand(
                operation_key="select",
                expected_revision=root.revision,
                action="select_version",
                definition_ref=successor,
                rationale="Select the returned definition to request a revision.",
            ),
        )
        saver.stack.close()
        saver = open_saver()
        service, worker = build(model, service.store)
        cmd = TurnCommand(
            operation_key="revise",
            expected_revision=state.revision,
            intent=PublicIntent.REVISE,
            text=follow,
            context=ConversationContext(
                selected_ref=successor,
                result_turn_id=reply.turn_id,
                evidence_refs=(checked,),
            ),
        )
        # A retained specialist reply without its worker identity cannot prove provenance.
        incomplete = reply.model_copy(update={"attempt_id": None})
        damaged = state.model_copy(
            update={"turns": tuple(incomplete if t == reply else t for t in state.turns)}
        )
        follow_up = state.turns[0].model_copy(
            update={"sequence": reply.sequence + 1, "intent": cmd.intent, "context": cmd.context}
        )
        with pytest.raises(ConversationConflict, match="attempt or delegation identity"):
            await worker._previous_result(damaged, follow_up)

        # The URI alone is insufficient when a report's content pin has changed.
        substituted = replace(checked, metadata={"payload_sha256": "0" * 64})
        mismatched = cmd.context.model_copy(update={"evidence_refs": (substituted,)})
        with pytest.raises(ConversationConflict, match="formal report"):
            await worker._previous_result(state, follow_up.model_copy(update={"context": mismatched}))

        receipt = service.submit(state.conversation_id, cmd)
        state = await worker.run_turn(state.conversation_id, receipt.turn_id)
        peer.save(tmp_path, "methods")
        next_reply = [
            t for t in state.turns if t.delegation_id and t.sequence > reply.sequence
        ]
        assert next_reply, [(t.role, t.text) for t in state.turns]
        assert service.submit(state.conversation_id, cmd) == receipt
        before = len(peer.exchanges)
        await worker.run_turn(state.conversation_id, receipt.turn_id)
        assert len(peer.exchanges) == before
        children = [
            r
            for r in ctx["artifacts"].list_artifacts(
                artifact_type="component_definition"
            )
            if r.payload.get("predecessor") == successor.to_dict()
        ]
        (child,) = children
        before_cases = methods.get(successor).data["definition"]["parameters"][
            "examples"
        ]
        cases = child.payload["parameters"]["examples"]
        assert cases[:2] == before_cases[:2] and cases[-1] != before_cases[-1]
        assert [crossover(c["bars"]) for c in cases] == [1, -1, 0]
        last = next(
            r
            for r in next_reply[-1].context.evidence_refs
            if r.uri.endswith("/" + child.artifact_id)
        )
        fresh_report = next(
            r
            for r in next_reply[-1].context.evidence_refs
            if r.artifact_type == "component_formal_report"
            and r not in (checked, report)
        )
        assert methods.get_formal_report(fresh_report)["valid"]
        assert methods.get_formal_report(fresh_report)["definition"] == last.to_dict()
        assert ctx["human"].read(root.working_id).authorization_receipt_id is None
        stale = cmd.model_copy(
            update={
                "operation_key": "stale-result",
                "expected_revision": state.revision,
            }
        )
        stale_receipt = service.submit(state.conversation_id, stale)
        after = await worker.run_turn(state.conversation_id, stale_receipt.turn_id)
        assert (
            after.attempts[-1].status.value == "failed"
            and len(peer.exchanges) == before
        )
        await peer.save_turns(
            tmp_path,
            "methods",
            worker,
            [
                (reply.attempt_id, reply.delegation_id),
                (next_reply[-1].attempt_id, next_reply[-1].delegation_id),
            ],
        )
    saver.stack.close()
    directory.cleanup()
