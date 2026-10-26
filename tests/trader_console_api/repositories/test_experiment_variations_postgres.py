"""Actual parameter variations reuse canonical comparison scope and original settings.

Subject: Named experiment comparison and exact executed definition projection.
Level: Guarded PostgreSQL/API/actual-worker integration.
Collaborators: Existing maintained admission, Data artifacts, producer execution,
comparison persistence, and request owner authorization; no mock result metrics.
Guarantees: A non-lookback parameter variation compares; changed accounting excludes;
configuration comes from the executed immutable revision and survives reconnects.
Non-goals: Scientific significance, live broker behavior or browser interaction.
"""

import asyncio

from fastapi.testclient import TestClient
import pytest

from tests.trader_console_api.repositories import test_named_experiment_publication_postgres as publication_fixture
from tests.trader_console_api.repositories.test_named_experiment_publication_postgres import (
    _app, _experiment, _post, _submit, _worker,
)
from tests.trader.event_store.test_console_read_contract_postgres import (
    installed_console_read_contract as installed_console_read_contract,
)

publication = publication_fixture.publication
pytestmark = pytest.mark.postgres


def test_actual_variations_compare_and_reopen_original_configuration(publication):
    """Same-basis multiplier changes compare while cost changes remain honestly excluded."""
    dsn, scope, config, stored = publication
    with TestClient(_app(dsn, scope), headers={"Authorization": "fixture-human"}) as client:
        experiment = _experiment(client, "variations")
        original = stored["definition"]
        variation = _post(client, "/api/backtests/definitions", {
            **original, "strategy_parameters": {**original["strategy_parameters"], "stddev_multiplier": 1.5},
        })
        cost_change = _post(client, "/api/backtests/definitions", {
            **original, "assumptions": {**original["assumptions"], "fee_bps": 7},
        })
        commands = [_submit(client, record["definition_id"], experiment, key) for record, key in
                    ((stored, "reference"), (variation, "multiplier"), (cost_change, "changed-cost"))]
        worker = _worker(dsn, scope, config)
        for _ in commands:
            assert asyncio.run(worker.run_once())
        receipts = [client.get("/api/backtests/executions/" + command["execution_id"]).json() for command in commands]
        assert all(receipt["status"] == "completed" for receipt in receipts), receipts
        run_ids = [receipt["run_id"] for receipt in receipts]
        selection = {"name": "Multiplier variation", "run_ids": run_ids, "reference_run_id": run_ids[0]}
        saved = _post(client, f"/api/experiments/{experiment}/comparison-views", selection)
        assert saved["evaluation"]["eligible_run_ids"] == run_ids[:2], saved
        assert saved["evaluation"]["runs"][2]["exclusion_reason"] == "scope_mismatch"
        evidence = [client.get(f"/api/runs/{run_id}/comparison-evidence") for run_id in run_ids]
        assert all(response.status_code == 200 for response in evidence), [response.text for response in evidence]
        configurations = [response.json()["configuration"] for response in evidence]
        assert configurations[0] == stored
        assert configurations[1] == variation
        assert configurations[1]["definition"]["strategy_parameters"]["stddev_multiplier"] == 1.5
        assert configurations[2]["definition"]["assumptions"]["fee_bps"] == 7
        # A later definition revision must not change the settings displayed for its existing run.
        _post(client, f'/api/backtests/definitions/{stored["definition_id"]}/revisions', {
            **original, "strategy_parameters": {**original["strategy_parameters"], "stddev_multiplier": 1.8},
        })
        assert client.get(f"/api/runs/{run_ids[0]}/comparison-evidence").json()["configuration"] == stored
        saved_id = saved["view"]["view_id"]
    with TestClient(_app(dsn, scope), headers={"Authorization": "fixture-human"}) as reopened:
        retained = reopened.get(f"/api/experiments/{experiment}/comparison-views/{saved_id}").json()
        assert retained["view"]["definition"]["run_ids"] == run_ids
        assert retained["evaluation"]["eligible_run_ids"] == run_ids[:2]
        assert reopened.get(f"/api/runs/{run_ids[1]}/comparison-evidence").json()["configuration"] == variation
    with TestClient(_app(dsn, scope, "human:other"), headers={"Authorization": "fixture-human"}) as other:
        assert other.get(f"/api/runs/{run_ids[1]}/comparison-evidence").status_code == 404
