"""Contracts for observable research data readiness and retained exclusions.

Subject: Load, inventory and equity eligibility diagnostic outcomes.
Level: In-process service integration.
Collaborators: Real services, DuckDB, in-memory evidence and provider failure fakes.
Guarantees: Coverage is distinct from load success and logs agree with retained findings.
Non-goals: Live provider access, PostgreSQL durability, model validity or trading outcomes.
"""
from contextlib import closing
from io import StringIO
import json

import pytest

from trader.market_data.diagnostics import data_logging
from trader.market_data.equity.quality import EquityQualityPolicy
from trader.market_data.ingestion.sample import load_sample_market_data_csv
from trader_logging import LogConfig, RuntimeLogger
from trader_research.data import data_ensure_loaded, DataEnsureLoadedPolicy, create_equity_observation_quality
from trader_research.foundation import InMemoryResearchArtifactStore, ResearchArtifactStoreError
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader_research.data.test_ensure_loaded import _request, SAMPLE_CSV
from tests.trader.market_data.test_equity_quality import quality_inputs


@pytest.fixture
def logs():
    output = StringIO()
    logger = RuntimeLogger('test.research_data', LogConfig(format='json'), stream=output)
    with data_logging(logger):
        yield output
    assert logger.failure_count == 0


def events(output):
    rows = [json.loads(line) for line in output.getvalue().splitlines()]
    assert len({row['correlation']['operation_id'] for row in rows}) == 1
    return rows


@pytest.mark.parametrize('complete', [False, True])
def test_existing_data_outcome_matches_actual_coverage(logs, tmp_path, complete):
    """The same request explains empty inputs versus complete stored data without a model run."""
    with closing(DuckDBEventStore(str(tmp_path/'data.duckdb'))) as store:
        if complete:
            load_sample_market_data_csv(store, SAMPLE_CSV)
        result = data_ensure_loaded(store, _request())
    assert result.ok == complete
    rows = events(logs)
    assert rows[-1]['event'] == ('research.data.load.completed' if complete else 'research.data.load.failed')
    coverage = next(row for row in rows if row['event'] == 'research.data.quality.assessment')
    assert coverage['fields']['complete'] == complete
    assert coverage['fields']['rows_accepted'] == (12 if complete else 0)


def test_failed_provider_has_safe_terminal_reason_and_no_retry(logs, tmp_path):
    """Provider exception prose is omitted and a failing bounded call is not automatically repeated."""
    calls = []
    def fail(request, store):
        calls.append(request)
        raise RuntimeError('password=provider-secret')
    with closing(DuckDBEventStore(str(tmp_path/'data.duckdb'))) as store:
        policy = DataEnsureLoadedPolicy(allow_data_loading=True, backfill_runner=fail)
        plan = data_ensure_loaded(store, _request(mode='backfill'), policy=policy)
        plan_id = plan.data['load_result']['backfill_plan']['plan_id']
        result = data_ensure_loaded(store, _request(mode='backfill', dry_run=False,
            acquisition_plan_id=plan_id, operation_id='load-test'), policy=policy,
            artifact_store=InMemoryResearchArtifactStore())
    assert not result.ok and len(calls) == 1
    assert 'provider-secret' not in logs.getvalue()
    assert events(logs)[-1]['fields']['reason'] == 'backfill_failed'


def test_load_reuse_emits_no_second_mutation(logs, tmp_path):
    """A retried operation reuses retained evidence and explicitly reports no provider retry."""
    with closing(DuckDBEventStore(str(tmp_path/'data.duckdb'))) as store:
        policy = DataEnsureLoadedPolicy(allow_data_loading=True, sample_csv_path=SAMPLE_CSV)
        request = _request(mode='sample', dry_run=False, operation_id='sample-test')
        artifacts = InMemoryResearchArtifactStore()
        assert data_ensure_loaded(store, request, policy=policy, artifact_store=artifacts).ok
        assert data_ensure_loaded(store, request, policy=policy, artifact_store=artifacts).ok
    rows = events(logs)
    assert sum(row['event'] == 'data.sample.started' for row in rows) == 1
    assert sum(row['event'] == 'research.data.load.reused' for row in rows) == 1


def test_equity_exclusions_and_staleness_match_retained_report(logs):
    """E3-style observations expose actual stale exclusions without inventing trades."""
    snapshot, calendar = quality_inputs()
    bars = tuple(row for i, row in enumerate(snapshot.bars) if not 105 <= i < 120)
    result = create_equity_observation_quality(rows=bars, source=snapshot.source, calendar=calendar,
        policy=EquityQualityPolicy(), artifact_store=InMemoryResearchArtifactStore())
    assessment = result['report']['assessment']['sessions']
    outcome = next(row for row in events(logs) if row['event'] == 'research.data.equity_quality.retained')
    assert outcome['fields']['stale_count'] == sum('stale' in row['decision']['exclusions'] for row in assessment) == 1
    assert outcome['fields']['excluded_count'] == 1
    assert outcome['fields']['eligible_count'] == 0


def test_evidence_write_failure_cannot_claim_retained_quality(logs):
    """Failed artifact storage produces a failure with no false retention event or error prose."""
    class BrokenStore(InMemoryResearchArtifactStore):
        def save_artifact(self, **kwargs):
            raise ResearchArtifactStoreError('password=storage-secret')
    snapshot, calendar = quality_inputs()
    with pytest.raises(ResearchArtifactStoreError):
        create_equity_observation_quality(rows=snapshot.bars, source=snapshot.source, calendar=calendar,
            policy=EquityQualityPolicy(), artifact_store=BrokenStore())
    rows = events(logs)
    assert not any(row['event'].endswith('.retained') for row in rows)
    assert rows[-1]['event'] == 'research.data.equity_quality.failed'
    assert 'storage-secret' not in logs.getvalue()


def test_successful_provider_return_does_not_claim_complete_coverage(logs, tmp_path):
    """A successful empty load remains visibly incomplete when subsequent stored inspection finds no bars."""
    with closing(DuckDBEventStore(str(tmp_path/'data.duckdb'))) as store:
        policy = DataEnsureLoadedPolicy(allow_data_loading=True, backfill_runner=lambda *_: {'rows_loaded': 0})
        plan = data_ensure_loaded(store, _request(mode='backfill'), policy=policy)
        result = data_ensure_loaded(store, _request(mode='backfill', dry_run=False,
            acquisition_plan_id=plan.data['load_result']['backfill_plan']['plan_id'], operation_id='empty-load'),
            policy=policy, artifact_store=InMemoryResearchArtifactStore())
    assert result.ok
    outcome = [row for row in events(logs) if row['event'] == 'research.data.load.coverage'][-1]
    assert outcome['fields']['complete'] is False
    assert outcome['fields']['rows_accepted'] == 0
    assert outcome['level'] == 'WARNING'
