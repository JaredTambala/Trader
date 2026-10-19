"""Check the publication budget for release-scale curve shapes before costly replay.

Subject: Serialized metrics group capacity, not economic correctness.
Level: Pure representation preflight. Collaborators: Actual immutable write encoder.
Guarantees: A 100k-point portfolio/benchmark payload cannot fit the 8 MiB default.
Non-goals: Running a strategy, producing research evidence, or performance qualification.
"""

from datetime import UTC, datetime, timedelta
import json
from pathlib import Path

from trader.event_store.evidence.models import FrozenWrite


def probe():
    """Size two minimally valued curves; full replay must still prove its actual payload fits."""
    start = datetime(2026, 1, 5, 15, tzinfo=UTC)
    curve = [{'ts': (start+timedelta(minutes=i)).isoformat(), 'equity': 0.0} for i in range(100000)]
    payload = {'ts': start, 'run_id': 'capacity-probe', 'session_id': 'capacity-probe', 'cycle_id': None,
               'payload': json.dumps({'equity_curve': curve, 'benchmark_curve': curve})}
    try:
        FrozenWrite.freeze('metrics_snapshots', payload, max_bytes=8388608)
    except ValueError as error:
        assert str(error) == 'Atomic evidence group exceeds max_group_bytes'
    else:
        raise AssertionError('Curve shape unexpectedly fits the default group budget')
    write = FrozenWrite.freeze('metrics_snapshots', payload, max_bytes=33554432)
    return {'classification': 'Synthetic representation capacity probe; no strategy/economic or speed claim',
            'points_per_curve': len(curve), 'curves': 2, 'default_group_bytes': 8388608,
            'default_limit': 'rejected_whole', 'publication_profile_group_bytes': 33554432,
            'encoded_probe_bytes': write.size_bytes,
            'limitation': 'Full real replay must prove the complete result, including trades and metadata, fits.'}


if __name__ == '__main__':
    path = Path('artifacts/qualification/research_release/publication-capacity.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(probe(), indent=2)+'\n')
