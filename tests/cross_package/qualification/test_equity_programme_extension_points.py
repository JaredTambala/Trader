"""Public E1–E8 extension-point qualification, not scientific experiment delivery.

Subject: Data/labels/forecast/strategy/risk/account seams needed by eight programme profiles.
Level: Canonical runtime campaign plus real PostgreSQL fresh-process recovery and reexecution.
Collaborators: Actual core/standard/research services, retained sources and checked known-answer inputs.
Guarantees: Each profile runs through public seams; unavailable/future inputs fail and persisted output reproduces.
Non-goals: Fitted estimators/optimizers, full programme data readiness, alpha conclusions or Console authoring.
"""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from trader.market_data.equity.snapshot_store import PostgresEquitySnapshotStore
from trader_research.foundation import InMemoryResearchArtifactStore
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.portfolio.test_corporate_actions_postgres import action_store as action_store
from tests.cross_package.qualification.equity_extension_campaign import run_profile
from tests.cross_package.qualification.equity_extension_inputs import PROFILES


class MemoryCaptures:
    """In-process retention collaborator; the separately marked campaign uses real PostgreSQL."""

    def __init__(self):
        self.snapshots = {}

    def save(self, snapshot):
        """Retain the actual immutable capture by its content identity."""
        self.snapshots[snapshot.snapshot_id] = snapshot
        return snapshot.snapshot_id

    def load(self, identity):
        """Return only the exact retained capture; no mutable table fallback."""
        return self.snapshots[identity]


def check_profile(report):
    """Compare actual public outputs with hand-calculated profile expectations."""
    profile = report["profile"]
    rows = report["results"]
    expected = {"E1": [1026], "E2": [1018], "E3": [1000], "E4": [1997],
                "E5": [998], "E6": [1026, 1027], "E7": [1030], "E8": [1026]}
    assert [r["final_nav"] for r in rows] == pytest.approx(expected[profile])
    if profile == "E1":
        label = report["evidence"]["label"]["series"]["observations"][0]
        assert label["entry_price"] == 461 and label["exit_price"] == 489
        assert label["gross_return"] == pytest.approx(489/461-1)
        assert rows[0]["feature"]["first_half_hour_return"] == pytest.approx(.295)
        assert rows[0]["feature"]["last_completed_close"] == 459.5
        assert rows[0]["feature"]["prior_session_close"] == 489.5
        assert rows[0]["feature"]["bar_count"] == 361
        assert [t["raw_price"] for t in rows[0]["trades"]] == [461, 489]
    elif profile == "E2":
        assert rows[0]["daily_navs"] == [1000, 1019]
        assert [t["side"] for t in rows[0]["trades"]] == ["buy", "sell"]
    elif profile == "E3":
        grid = report["evidence"]["event_grid"]
        assert grid["full_intervals"] == 6 and grid["last_interval_partial"]
        assert grid["valid_three_hour_response_indices"] == [1, 2]
        assert report["evidence"]["descriptive_series"]["artifact_type"] == "equity_return_series"
        assert rows[0]["trades"] == []
    elif profile == "E4":
        assert [(t["symbol"], t["side"], t["qty"]) for t in rows[0]["trades"]] == [("A", "buy", 6), ("B", "sell", 5), ("C", "buy", 3)]
    elif profile == "E5":
        assert len(rows[0]["consumed_batches"]) == 1
        assert rows[0]["decisions"][0]["selected_targets"] == {"A": 1, "B": 2}
    elif profile == "E6":
        assert rows[0]["consumed_batches"] == rows[1]["consumed_batches"]
        assert rows[0]["decisions"][1]["positions_before"] == {"A": 2, "B": 1}
        assert rows[0]["decisions"][1]["prices"] == {"A": 120, "B": 90}
        assert rows[0]["decisions"][1]["selected_targets"] == {"A": 4, "B": 2}
        assert rows[1]["decisions"][1]["selected_targets"] == {"A": 2, "B": 2}
    elif profile == "E7":
        assert rows[0]["decisions"][1]["positions_before"] == {"A": 4, "B": 1}
        inputs = rows[0]["consumed_batches"][1]["statistical_inputs"]
        assert inputs["A"]["total_return_index"] == pytest.approx(122)
        assert inputs["B"]["total_return_index"] == pytest.approx(90)
    elif profile == "E8":
        assert len(rows[0]["decisions"]) == 2
        assert rows[0]["decisions"][1]["selected_targets"] == {"A": 1, "B": 0}
        assert max(t["qty"] for t in rows[0]["trades"]) <= 2
    if profile not in {"E1", "E3"}:
        assert all(d["future_read_rejected"] for row in rows for d in row["decisions"])


@pytest.mark.parametrize("profile", PROFILES)
def test_profile_uses_documented_public_extension_points(profile, tmp_path):
    """Known-answer inputs execute real data/strategy/account services for each programme need."""
    store = DuckDBEventStore(str(tmp_path/(profile+".duckdb")))
    try:
        report = run_profile(profile, event_store=store, artifact_store=InMemoryResearchArtifactStore(), snapshot_store=MemoryCaptures())
        check_profile(report)
    finally:
        store.close()


@pytest.mark.parametrize("profile", PROFILES)
def test_profile_rejects_or_is_insensitive_to_unavailable_future_inputs(profile, tmp_path):
    """Missing prices/coverage/forecasts reject; unused future planned actions cannot change E8 trades."""
    store = DuckDBEventStore(str(tmp_path/(profile+"-negative.duckdb")))
    artifacts, captures = InMemoryResearchArtifactStore(), MemoryCaptures()
    try:
        if profile in {"E5", "E6", "E7"}:
            with pytest.raises(ValueError, match={"E5": "availability", "E6": "coverage", "E7": "complete evidence"}[profile]):
                run_profile(profile, event_store=store, artifact_store=artifacts, snapshot_store=captures, negative=True)
        elif profile == "E8":
            original = run_profile(profile, event_store=store, artifact_store=artifacts, snapshot_store=captures)
            poisoned = run_profile(profile, event_store=store, artifact_store=artifacts, snapshot_store=captures, poison_future=True)
            assert poisoned["economic_digest"] == original["economic_digest"]
        else:
            report = run_profile(profile, event_store=store, artifact_store=artifacts, snapshot_store=captures, negative=True)
            assert report["results"][0]["trades"] == []
            if profile == "E1":
                assert not report["evidence"]["label"]["series"]["observations"][0]["eligible"]
            if profile == "E3":
                assert report["evidence"]["incomplete_series_rejected"]
    finally:
        store.close()


@pytest.mark.postgres
def test_eight_profiles_recover_and_replay_from_retained_postgres_sources(action_store):
    """All profiles retain actual producer evidence and reproduce through fresh-process canonical execution."""
    store, dsn = action_store
    snapshots = PostgresEquitySnapshotStore(store.connection())
    snapshots.install_schema()
    artifacts = PostgresResearchArtifactStore(dsn=dsn)
    try:
        reports = []
        for profile in PROFILES:
            report = run_profile(profile, event_store=store, artifact_store=artifacts, snapshot_store=snapshots)
            check_profile(report)
            reports.append(report)
        script = '''
import json, sys
from trader.event_store import PostgresEventStore
from trader.market_data.equity.snapshot_store import PostgresEquitySnapshotStore
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from tests.cross_package.qualification.equity_extension_campaign import run_profile
from tests.cross_package.qualification.test_equity_programme_extension_points import check_profile
args = json.load(sys.stdin)
store = PostgresEventStore(dsn=args["dsn"])
snapshots = PostgresEquitySnapshotStore(store.connection())
artifacts = PostgresResearchArtifactStore(dsn=args["dsn"])
recovered = []
try:
    for prior in args["reports"]:
        source = snapshots.load(prior["source_snapshot_id"])
        for run_id, result in zip(prior["run_ids"], prior["results"]):
            row = store.connection().execute("SELECT payload FROM metrics_snapshots WHERE run_id=%s", [run_id]).fetchone()
            payload = row[0] if isinstance(row[0], dict) else json.loads(row[0])
            assert payload["equity_curve"][-1]["equity"] == result["final_nav"]
        replay = run_profile(prior["profile"], event_store=store, artifact_store=artifacts,
                             snapshot_store=snapshots, snapshot=source)
        check_profile(replay)
        assert replay["economic_digest"] == prior["economic_digest"]
        recovered.append({"profile": prior["profile"], "source_snapshot_id": source.snapshot_id,
                          "economic_digest": replay["economic_digest"], "replay_run_ids": replay["run_ids"]})
    print(json.dumps(recovered))
finally:
    artifacts.close()
    store.close()
'''
        child = subprocess.run([sys.executable, "-c", script], input=json.dumps({"dsn": dsn, "reports": reports}),
                               capture_output=True, text=True, check=True)
        recovered = json.loads(child.stdout)
        assert len(recovered) == 8
        output_path = os.environ.get("TRADER_EQUITY_QUALIFICATION_OUTPUT")
        if output_path:
            output = Path(output_path)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps({"status": "passed", "classification": "engineering_extension_qualification",
                                         "profiles": reports, "fresh_process": recovered}, indent=2)+"\n")
    finally:
        artifacts.close()
