"""Compare retained replay evidence with one explicit risk-configuration addition.

Run after hot_path_campaign.py captures reference/candidate orders, universe and
managed workloads. This comparator does not relax the frozen economic oracle:
it separately verifies the sole new runs.config_snapshot.risk_history field.
"""

import argparse
import json
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from hot_path_campaign import test_dsn
from hot_path_evidence import fingerprint_rows


def compare_managed(before: dict, after: dict) -> str:
    """Verify source intent, checking the explicit null-history admission schema addition."""
    from trader_research.foundation import stable_research_id

    documents = []
    for index, sample in enumerate((before, after)):
        with psycopg.connect(test_dsn(sample["schema"]), row_factory=dict_row) as connection:
            implementations = connection.execute("SELECT payload FROM research_implementation_versions ORDER BY implementation_kind").fetchall()
            validations = connection.execute("SELECT payload FROM research_implementation_validations ORDER BY implementation_kind").fetchall()
        for row in implementations:
            payload = row["payload"]
            del payload["implementation_version_id"]
            bundle = payload["runtime_requirements"]["python_bundle"]
            del bundle["bundle_id"], bundle["environment_digest"], bundle["environment"]["trader_code_digest"]
        for row in validations:
            payload = row["payload"]
            del payload["implementation_version_id"], payload["validation_id"]
            for case in payload["fixture"].get("behavior_cases", []):
                assert case["case_id"] == stable_research_id("behavior_case", case["input"])
                if case["input"]["kind"] == "risk_manager" and index == 1:
                    assert case["input"]["context"].pop("history") is None
                    case["case_id"] = stable_research_id("behavior_case", case["input"])
        documents.append((implementations, validations))
    assert documents[0] == documents[1], "Managed intent differs beyond verified null-history addition"
    return "exact source/parameters/environment/admission outputs; added history=null and derived case identity verified"


def compare(directory: Path) -> dict:
    """Reopen run metadata and compare all unchanged economic and evidence facts."""
    reports = {}
    for workload in ("orders", "universe", "managed"):
        before, after = (json.loads((directory / f"{label}-{workload}.json").read_text())
                         for label in ("reference", "candidate"))
        for sample in (before, after):
            assert sample["reopened"] and sample["failed_runs"] == 0
        for field in ("input_digest", "decisions", "economics_sha256"):
            assert before[field] == after[field], (workload, field)
        provenance = compare_managed(before, after) if workload == "managed" else "not applicable"
        for table in before["tables"]:
            if table != "runs":
                assert before["tables"][table] == after["tables"][table], (workload, table)
        rows = []
        for sample in (before, after):
            with psycopg.connect(test_dsn(sample["schema"]), row_factory=dict_row) as connection:
                rows.append(connection.execute("SELECT * FROM runs ORDER BY run_id").fetchall())
        additions = []
        for old, new in zip(*rows, strict=True):
            old_config = old["config_snapshot"]
            new_config = new["config_snapshot"]
            if isinstance(old_config, str):
                old_config = json.loads(old_config)
            if isinstance(new_config, str):
                new_config = json.loads(new_config)
            assert "risk_history" not in (old_config or {})
            addition = new_config.pop("risk_history")
            assert addition == {"terminal_capacity": 10000, "active_capacity": 10000,
                "max_horizon_seconds": 31536000.0, "requirements": [
                    {"count": 0, "horizon_seconds": 0.0, "strategy_id": None, "required_since": None}]}
            assert new_config == (old_config or {})
            # Restore the reference representation only after checking exact added
            # provenance. Nothing else in the run row is exempted from comparison.
            new["config_snapshot"] = old["config_snapshot"]
            additions.append(addition)
        assert fingerprint_rows("runs", rows[0]) == fingerprint_rows("runs", rows[1])
        assert after["sql_counts"].get("risk_history_reads", 0) == 0
        reports[workload] = {"decisions": after["decisions"], "economics_sha256": after["economics_sha256"],
            "unchanged_evidence": "exact", "managed_intent": provenance, "verified_run_metadata_additions": additions,
            "reference_history_reads": before["sql_counts"].get("risk_history_reads", 0),
            "candidate_history_reads": 0, "reference_full_seconds": before["full_seconds"],
            "candidate_full_seconds": after["full_seconds"]}
    return {"status": "passed", "reference_commit": "0c6a86a",
            "classification": "short development parity; not full-scale speedup qualification", "workloads": reports}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    result = compare(args.directory)
    (args.directory / "parity.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
