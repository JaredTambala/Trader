"""Authenticate actual producer ordering despite PostgreSQL heap placement.

Subject: Release readback's complete journal identity join and economic comparison.
Level: Guarded PostgreSQL qualification contract.
Collaborators: Actual 1,000-decision universe replay, buffered writer and fresh readback.
Guarantees: Heap relocation changes no logical evidence; missing/reordered producer facts fail.
Non-goals: Speed qualification, live brokers or scientific research acceptance.
"""

from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys

import psycopg
from psycopg import sql
import pytest

sys.path.insert(0, str(Path(__file__).parent))
from hot_path_campaign import reopen, test_dsn as campaign_dsn  # noqa: E402
from research_release_evidence import readback  # noqa: E402
from research_release_campaign import CANDIDATE  # noqa: E402


@pytest.mark.postgres
def test_readback_uses_complete_producer_order_not_heap_address(postgres_settings, tmp_path):
    """Real heap relocation is harmless; lost or reversed producer evidence is rejected."""
    root = Path(__file__).resolve().parents[3]
    output = tmp_path/'universe.json'
    process = subprocess.run([sys.executable, str(Path(__file__).with_name('research_release_campaign.py')),
        'sample', '--workload', 'universe', '--count', '1000', '--output', str(output)],
        cwd=root, env={**os.environ, 'PYTHONPATH': str(root/'src')+os.pathsep+str(root)},
        capture_output=True, text=True, timeout=90)
    assert process.returncode == 0, process.stderr[-3000:]
    report = json.loads(output.read_text())
    schema = report['schema']
    journal = json.loads(output.with_suffix('.order.json').read_text())
    try:
        with psycopg.connect(campaign_dsn(schema), autocommit=True) as connection:
            connection.execute('CLUSTER order_events USING order_events_pkey')
        relocated = reopen(schema)
        assert relocated['tables']['order_events'] != report['tables']['order_events']
        audited = readback(schema, CANDIDATE, journal)
        assert audited == report['semantic']
        missing = deepcopy(journal)
        missing['order_events'].pop()
        with pytest.raises(AssertionError, match='missing or extra'):
            readback(schema, CANDIDATE, missing)
        reversed_orders = deepcopy(journal)
        reversed_orders['order_events'][:2] = reversed(reversed_orders['order_events'][:2])
        with pytest.raises(AssertionError):
            readback(schema, CANDIDATE, reversed_orders)
        reversed_snapshots = deepcopy(journal)
        reversed_snapshots['portfolio_snapshots'][:2] = reversed(reversed_snapshots['portfolio_snapshots'][:2])
        changed = readback(schema, CANDIDATE, reversed_snapshots)
        assert changed['tables']['portfolio_snapshots'] != report['semantic']['tables']['portfolio_snapshots']
    finally:
        with psycopg.connect(campaign_dsn(), autocommit=True) as connection:
            connection.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))
