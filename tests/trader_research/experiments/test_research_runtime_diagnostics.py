"""Research service diagnostic safety at public application boundaries.

Subject: Service failure narratives and scoped logger delivery.
Level: Component tests using real service validation and in-memory artifacts.
Collaborators: Real shared logger; only the failing output stream is a test double.
Guarantees: Missing evidence reports failure without payload leakage or context leaks;
a broken diagnostic sink preserves the application result.
Non-goals: Replay economics and PostgreSQL commit/reopen, covered by workflow tests.
"""
import io
import json

from trader_logging import RuntimeLogger, LogConfig, capture_context
from trader_research.experiments import get_backtest_results, research_logging
from trader_research.foundation import InMemoryResearchArtifactStore


def test_missing_result_has_terminal_failure_without_reference_payload():
    """Missing canonical evidence reports a bounded failure and restores caller context."""
    stream = io.StringIO()
    sink = RuntimeLogger('test', LogConfig('INFO', 'json'), stream)
    before = capture_context()
    with research_logging(sink):
        result = get_backtest_results(run_id='private-reference-canary',
                                      artifact_store=InMemoryResearchArtifactStore())
    assert not result.ok
    events = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert [event['event'] for event in events] == ['research.reopen.started', 'research.reopen.failed']
    assert events[-1]['fields']['elapsed_seconds'] >= 0
    assert events[0]['correlation'] == events[-1]['correlation']
    assert 'private-reference-canary' not in stream.getvalue()
    assert capture_context() == before


def test_broken_sink_preserves_public_service_result():
    """Delivery failure cannot replace the canonical lookup error or escape the service."""
    class BrokenStream:
        def write(self, value):
            raise OSError('private-output-canary')

    store = InMemoryResearchArtifactStore()
    sink = RuntimeLogger('test', LogConfig('INFO', 'json'), BrokenStream())
    with research_logging(sink):
        actual = get_backtest_results(run_id='missing', artifact_store=store)
    with research_logging(RuntimeLogger('test', LogConfig('CRITICAL', 'json'), io.StringIO())):
        expected = get_backtest_results(run_id='missing', artifact_store=store)
    assert actual == expected
    assert sink.failure_count == 2


def test_cli_failure_is_structured_and_keeps_stdout_empty():
    """Both entrypoints report setup failure without a traceback or credential payload."""
    import os
    from pathlib import Path
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[3]
    environment = {key: value for key, value in os.environ.items() if key != 'TRADER_RESEARCH_DSN'}
    environment['TRADER_LOG_LEVEL'] = 'CRITICAL'
    for entry in (['examples/python_research_journey.py'], ['-m', 'examples.frozen_study']):
        process = subprocess.run([sys.executable, *entry, '--log-format', 'json', '--log-level', 'INFO'],
            cwd=root, env=environment, text=True, capture_output=True, timeout=30)
        assert process.returncode == 1 and not process.stdout
        records = [json.loads(line) for line in process.stderr.splitlines()]
        assert len(records) == 1 and records[0]['event'] == 'research.journey.failed'
        assert records[0]['level'] == 'ERROR'
        assert 'Traceback' not in process.stderr
        assert 'TRADER_RESEARCH_DSN' not in process.stderr
