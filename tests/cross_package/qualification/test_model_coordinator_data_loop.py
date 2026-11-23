"""Real Supervisor/Data execution on an owned development database.

Subject: Actual model/tool delegation, canonical Data evidence and durable replay.
Level: Opt-in cross-package development qualification.
Collaborators: Real PostgreSQL, initialized SDK MCP, production graphs and selected
    inference when explicitly enabled; starting bars are synthetic and labelled.
Guarantees: Fixture setup creates no model answer or retained readiness evidence;
    the real loop must supply its own decisions and exact canonical returns.
Non-goals: Engineering/Methods execution, historical data fitness, scientific
    validity, container isolation, UI acceptance or frozen release qualification.
"""

from contextlib import AsyncExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

import anyio
import pytest

import trader_agents
from trader_agents import (
    AgentEventEmitter,
    AgenticSliceResult,
    AgentRole,
    StructuredModelRunner,
)
from trader_agents import composite_data_scope_from_session, coordinator_thread_config
from trader_agents import (
    development_model_profiles,
    first_slice_programs,
    open_postgres_checkpointer,
    profile_environment,
)
from trader_agents.model_runtime.client import RuntimeConfiguredLlmClient
from trader_agents.contracts.domain import CompositeDataScope, DataAgentTurn
from trader_research.foundation import json_payload_hash
from tests.cross_package.qualification.support import local_data_loop
from tests.cross_package.qualification.support.model_scope_diagnostics import (
    scope_comparisons,
)
from tests.cross_package.qualification.support.local_data_loop import (
    compose_data_runtime,
    data_session,
    open_data_channel,
    provision_data_loop,
)


pytestmark = pytest.mark.postgres


def test_owned_fixture_reaches_actual_readiness_tools_without_preseeded_evidence(
    development_postgres_settings,
):
    """Real MCP reads complete synthetic bars and retains exact independently loaded records."""
    profile_id = development_model_profiles().public_manifest()["profiles"][0][
        "profile_id"
    ]
    session = data_session(profile_id=profile_id, revision="a" * 40)
    with provision_data_loop(development_postgres_settings, session) as fixture:
        scope = composite_data_scope_from_session(session).items[0]
        arguments = {
            "symbols": list(scope.symbols),
            "asset_class": scope.asset_class,
            "timeframe": scope.timeframe,
            "start": scope.start,
            "end": scope.end,
            "bar_type": "trade_bar",
        }

        async def exercise():
            async with open_data_channel(fixture, AgentRole.DATA_RESEARCH) as client:
                for name in ("data_get_inventory", "data_summarize_quality"):
                    result = await client.call_tool(name, arguments)
                    assert result["structuredContent"]["ok"], result[
                        "structuredContent"
                    ]["errors"]
                assert fixture.artifacts.list_artifacts() == ()
                snapshot = await client.call_tool(
                    "data_create_research_snapshot",
                    {
                        **arguments,
                        "requested_by": session.session_id,
                        "actor": "Data Research Agent",
                    },
                )
                assert snapshot["structuredContent"]["ok"], snapshot[
                    "structuredContent"
                ]["errors"]

        anyio.run(exercise)
        records = fixture.artifacts.list_artifacts()
        assert {item.artifact_type for item in records} == {
            "dataset_manifest",
            "data_quality_report",
        }
        assert all(
            item.producer_tool == "data_create_research_snapshot" for item in records
        )
        assert all(item.requested_by == session.session_id for item in records)
        assert all(item.payload["complete"] is True for item in records)
        assert [name for _, name in fixture.tool_calls] == [
            "data_get_inventory",
            "data_summarize_quality",
            "data_create_research_snapshot",
        ]


class ObservedModelRunner(StructuredModelRunner):
    """Retain bounded public call measurements without changing model choices."""

    def __init__(self, profile):
        super().__init__(
            RuntimeConfiguredLlmClient(
                env={**os.environ, **profile_environment(profile)}
            )
        )
        self.calls = []

    async def invoke(self, **kwargs):
        """Use the ordinary production client; unnecessary specialists fail this proof."""
        role = kwargs["program"].role
        if role not in {AgentRole.RESEARCH_COORDINATOR, AgentRole.DATA_RESEARCH}:
            raise AssertionError(
                "Data-only objective dispatched an unnecessary specialist"
            )
        observation = {
            "role": role.value,
            "program_id": kwargs["program"].program_id,
            "output_contract": kwargs["output_type"].__name__,
        }
        self.calls.append(observation)
        try:
            result = await super().invoke(**kwargs)
        except BaseException as exc:
            observation["error_type"] = type(exc).__name__
            raise
        observation.update(
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            duration_ms=result.duration_ms,
            schema_repairs=result.schema_repairs,
        )
        if (
            isinstance(result.output, DataAgentTurn)
            and result.output.tool_call is not None
        ):
            proposal = result.output.tool_call
            observation["tool_name"] = proposal.tool_name
            observation["scope_comparisons"] = scope_comparisons(
                proposal.arguments,
                CompositeDataScope.model_validate(
                    kwargs["public_context"]["composite_data_scope"]
                ),
            )
        return result


@pytest.mark.model_inference
@pytest.mark.skipif(
    os.environ.get("TRADER_RUN_MODEL_COORDINATOR_DATA_LOOP") != "1",
    reason="explicit real-model full-loop campaign authorization required",
)
def test_real_supervisor_data_loop_and_fresh_process_terminal_replay(
    development_postgres_settings, tmp_path
):
    """Actual choices produce exact Data evidence and a durable, replay-safe conclusion."""
    root = Path(trader_agents.__file__).resolve().parents[2]
    identity_path = root / "verification-source-identity.json"
    assert identity_path.is_file(), (
        "actual model qualification requires a verified source copy"
    )
    identity = json.loads(identity_path.read_text())
    actual_source = {
        str(path.relative_to(root)): sha256(path.read_bytes()).hexdigest()
        for path in sorted((root / "src").rglob("*.py"))
    }
    assert actual_source == identity["source_files"], "verified source changed"
    assert json_payload_hash(actual_source) == identity["source_sha256"]
    assert (
        sha256((root / "uv.lock").read_bytes()).hexdigest()
        == identity["dependency_lock_sha256"]
    )
    test_path = Path(__file__).resolve()
    fixture_path = Path(local_data_loop.__file__).resolve()
    replay_module_path = fixture_path.with_name("local_data_replay.py")
    diagnostic_path = fixture_path.with_name("model_scope_diagnostics.py")
    assert test_path.is_relative_to(root) and fixture_path.is_relative_to(root), (
        "qualification must execute tests and collaborators from the verified copy"
    )
    profile_id = os.environ["TRADER_AGENTS_MODEL_PROFILE_ID"]
    profiles = development_model_profiles()
    profile = profiles.get(profile_id)
    programs = first_slice_programs(model_profile_id=profile_id)
    choice_root = Path(os.environ["TRADER_MODEL_CHOICE_EVIDENCE"])
    choice = json.loads((choice_root / "choice-summary.json").read_text())
    assert choice["verdict"] == "four_case_choice_prerequisite_passed"
    assert choice["profile_id"] == profile_id
    assert choice["source_sha256"] == identity["source_sha256"]
    for case in ("ambiguity", "readiness1", "readiness2", "readiness3"):
        evidence_path = choice_root / f"{case}.json"
        evidence = json.loads(evidence_path.read_text())
        review = json.loads((choice_root / f"{case}-review.json").read_text())
        assert review["verdict"] == "passed"
        assert (
            review["evidence_sha256"] == sha256(evidence_path.read_bytes()).hexdigest()
        )
        assert evidence["profile_digest"] == profile.profile_digest
        assert (
            evidence["program"]
            == programs.for_role(AgentRole.RESEARCH_COORDINATOR).to_dict()
        )
    session = data_session(profile_id=profile_id, revision=identity["source_sha256"])
    report_path = Path(
        os.environ.get("TRADER_MODEL_LOOP_REPORT", str(tmp_path / "model-loop.json"))
    )
    assert not report_path.exists(), "preserve every prior qualification result"
    runner = ObservedModelRunner(profile)
    report = {
        "scope": "real Supervisor/Data loop on synthetic bars; not release or M1 acceptance",
        "source_sha256": identity["source_sha256"],
        "qualification_input_sha256": {
            str(path.relative_to(root)): sha256(path.read_bytes()).hexdigest()
            for path in (test_path, fixture_path, replay_module_path, diagnostic_path)
        },
        "model_profile": profile.to_dict(),
        "program_manifest": programs.public_manifest(),
        "session": session.to_dict(),
        "model_calls": runner.calls,
        "checkpointed_receipts": [],
    }
    with provision_data_loop(development_postgres_settings, session) as fixture:
        report["tool_calls"] = fixture.tool_calls
        report["artifact_reads"] = fixture.artifact_reads

        async def exercise():
            async with AsyncExitStack() as stack:
                saver = await stack.enter_async_context(
                    open_postgres_checkpointer(dsn=fixture.dsn, setup=True)
                )

                async def verify_before_tool(name, arguments):
                    if name != "research_record_agent_decision":
                        return
                    checkpoint = await saver.aget_tuple(
                        coordinator_thread_config(session.session_id)
                    )
                    assert checkpoint is not None
                    saved = checkpoint.checkpoint["channel_values"]["decision"]
                    receipt = arguments["receipt"]
                    assert saved["action"] == receipt["action"]
                    assert saved["summary"] == receipt["summary"]
                    report["checkpointed_receipts"].append(receipt["receipt_id"])

                fixture.before_tool = verify_before_tool
                clients = {
                    role: await stack.enter_async_context(
                        open_data_channel(fixture, role)
                    )
                    for role in (
                        AgentRole.RESEARCH_COORDINATOR,
                        AgentRole.DATA_RESEARCH,
                        AgentRole.STRATEGY_ENGINEERING,
                    )
                }
                runtime = compose_data_runtime(
                    coordinator_client=clients[AgentRole.RESEARCH_COORDINATOR],
                    data_client=clients[AgentRole.DATA_RESEARCH],
                    strategy_client=clients[AgentRole.STRATEGY_ENGINEERING],
                    model_runner=runner,
                    programs=programs,
                    profiles=profiles,
                    checkpointer=saver,
                    emitter=AgentEventEmitter(),
                )
                try:
                    return await runtime.start(session)
                finally:
                    state = await saver.aget_tuple(
                        coordinator_thread_config(session.session_id)
                    )
                    if state:
                        values = state.checkpoint["channel_values"]
                        report["public_checkpoint"] = {
                            key: values.get(key)
                            for key in ("status", "agenda", "decision", "budget_usage")
                        }

        try:
            outcome = anyio.run(exercise)
            report["public_outcome"] = outcome.model_dump(mode="json")
            assert (
                isinstance(outcome, AgenticSliceResult)
                and outcome.status == "completed"
            )
            assert outcome.data_return is not None and outcome.strategy_return is None
            assert {ref.artifact_type for ref in outcome.data_return.evidence_refs} == {
                "dataset_manifest",
                "data_quality_report",
            }
            for reference in outcome.data_return.evidence_refs:
                actual = fixture.artifacts.load_artifact_record(
                    reference.artifact_type, reference.artifact_id
                )
                assert actual is not None
                assert json_payload_hash(actual.payload) == reference.payload_sha256
                assert actual.producer_tool == "data_create_research_snapshot"
                assert actual.requested_by == session.session_id
                assert actual.actor == "Data Research Agent"
                assert (
                    AgentRole.RESEARCH_COORDINATOR.value,
                    reference.uri,
                ) in fixture.artifact_reads
                assert reference in outcome.decision.cited_evidence_refs
            names = [name for _, name in fixture.tool_calls]
            assert {
                "data_get_inventory",
                "data_summarize_quality",
                "data_create_research_snapshot",
            } <= set(names)
            assert "data_ensure_loaded" not in names
            assert names.count("research_read_artifact") >= 2
            assert len(report["checkpointed_receipts"]) == names.count(
                "research_record_agent_decision"
            )
            assert outcome.decision_receipt_ref is not None
            assert (
                outcome.decision_receipt_ref.artifact_id
                in report["checkpointed_receipts"]
            )
            before = [
                (item.artifact_type, item.artifact_id, json_payload_hash(item.payload))
                for item in fixture.artifacts.list_artifacts()
            ]
            session_path, replay_path = (
                tmp_path / "session.json",
                tmp_path / "replayed.json",
            )
            session_path.write_text(json.dumps(session.to_dict()))
            replay = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "tests.cross_package.qualification.support.local_data_replay",
                    "--session",
                    str(session_path),
                    "--schema",
                    fixture.schema,
                    "--output",
                    str(replay_path),
                ],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            assert replay.returncode == 0, replay.stderr[-3000:]
            assert json.loads(replay_path.read_text()) == outcome.model_dump(
                mode="json"
            )
            assert [
                (item.artifact_type, item.artifact_id, json_payload_hash(item.payload))
                for item in fixture.artifacts.list_artifacts()
            ] == before
            report["fresh_process_replay"] = (
                "identical outcome; zero model/MCP attempts; canonical records unchanged"
            )
            report["result"] = "passed"
        except BaseException as exc:
            report.update(result="failed", failure_type=type(exc).__name__)
            raise
        finally:
            report_path.write_text(json.dumps(report, indent=2) + "\n")
