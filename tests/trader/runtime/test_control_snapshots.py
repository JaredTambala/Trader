"""Fresh host authority, failed refreshes and closed control input contracts.

Subject: Monotonic snapshot freshness and strict authoritative halt reads.
Level: Deterministic state/adapter unit tests.
Collaborators: Actual snapshot/refresher/config with injected clocks and readers.
Guarantees: Stale/unavailable never authorizes; hints cannot clear a known halt.
Non-goals: PostgreSQL networking, broker submission and command authentication.
"""

from types import SimpleNamespace

import pytest

from trader.config import build_config
from trader.control import ControlState, ControlRefresher, read_halt


def test_startup_age_boundary_failure_and_authoritative_recovery():
    """Only successful reads restore authority, and exact maximum age blocks."""
    now = [100.0]
    state = ControlState(clock=lambda: now[0])
    assert state.snapshot().reason == 'control_unavailable'
    state.observe(False, observed_at=now[0])
    initial = state.snapshot()
    assert initial.reason is None and initial.version == 1
    now[0] += 5
    assert state.snapshot().reason == 'control_stale'
    state.observe(True, observed_at=now[0])
    state.unavailable()
    assert state.snapshot().halted and state.snapshot().reason == 'control_unavailable'
    state.observe(False, observed_at=now[0])
    assert state.snapshot().reason is None
    assert initial.halted is False and initial.version == 1


def test_failed_read_blocks_immediately_and_notification_is_not_authority():
    """A failed refresh keeps the known halt and age until an authoritative read succeeds."""
    now = [10.0]
    state = ControlState(clock=lambda: now[0])
    state.observe(True, observed_at=now[0])
    def failed():
        raise OSError('private connection details')
    refresh = ControlRefresher(state, failed, clock=lambda: now[0])
    now[0] += 1
    refresh.refresh()
    view = state.snapshot()
    assert view.halted and view.age_seconds == 1 and view.reason == 'control_unavailable'
    refresh.request_refresh()
    assert state.snapshot() == view


def test_slow_success_cannot_make_old_authority_look_fresh():
    """Freshness begins before SQL wait, so a delayed successful response is stale."""
    now = [0.0]
    state = ControlState(clock=lambda: now[0])
    def slow():
        now[0] += 6
        return False
    ControlRefresher(state, slow, clock=lambda: now[0]).refresh()
    assert state.snapshot().reason == 'control_stale'


def test_stop_during_refresh_cannot_publish_authority_after_shutdown():
    """A response arriving after stop cannot reauthorize queued work."""
    state = ControlState()
    def stopping():
        refresh.stop()
        return False
    refresh = ControlRefresher(state, stopping)
    refresh.refresh()
    assert state.snapshot().reason == 'control_unavailable'


def test_replay_control_is_explicit_and_has_no_wall_clock_expiry():
    """Historical research uses only its local halt and never global freshness."""
    now = [0.0]
    state = ControlState(replay=True, clock=lambda: now[0])
    now[0] += 1_000_000
    assert state.snapshot().reason is None
    state.observe(True, observed_at=now[0])
    assert state.snapshot().reason == 'replay_halt'
    with pytest.raises(ValueError):
        ControlRefresher(state, lambda: False)


@pytest.mark.parametrize('maximum,interval', [(5, 5), (5, 0), (0, 1), (float('nan'), 1), (5, float('inf'))])
def test_invalid_control_freshness_configuration_is_rejected(maximum, interval):
    """Impossible, disabled or nonfinite freshness policies fail during configuration."""
    with pytest.raises(ValueError, match='Control'):
        build_config({'trader_service': {'control_max_age_seconds': maximum,
                                         'control_refresh_interval_seconds': interval}})


@pytest.mark.parametrize('raw,expected', [(None, False), ('false', False), ('true', True), ('yes', True), ('0', False)])
def test_strict_control_reader_preserves_supported_flag_values(raw, expected):
    """An absent flag is a successful default read; explicit supported flags normalize."""
    connection = SimpleNamespace(execute=lambda _: SimpleNamespace(fetchone=lambda: None if raw is None else (raw,)))
    assert read_halt(connection) is expected


@pytest.mark.parametrize('raw', ['', 'broken', None])
def test_malformed_or_unavailable_authority_never_becomes_unhalted(raw):
    """Missing connections and malformed stored values cannot authorize orders."""
    connection = None if raw is None else SimpleNamespace(execute=lambda _: SimpleNamespace(fetchone=lambda: (raw,)))
    with pytest.raises((ValueError, RuntimeError)):
        read_halt(connection)


def test_retired_owner_rejects_late_authoritative_publication():
    """An in-flight read finishing after shutdown cannot reverse withdrawal of authority."""
    state = ControlState(clock=lambda: 1.0)
    state.retire()
    version = state.snapshot().version
    state.observe(False, observed_at=1.0)
    assert state.snapshot().reason == 'control_unavailable'
    assert state.snapshot().version == version


def test_background_failure_logs_preserve_correlation_and_redact_exception_details():
    """The independent worker uses the shared JSON style and bounded public control facts."""
    from io import StringIO
    import json
    from threading import Event
    from trader.operational import operational_logging
    from trader_logging import LogConfig, RuntimeLogger

    output, failed = StringIO(), Event()
    logger = RuntimeLogger('test.control', LogConfig('INFO', 'json'), output)
    calls = [0]
    def reader():
        calls[0] += 1
        if calls[0] > 1:
            failed.set()
            raise OSError('secret DSN must never be logged')
        return False
    state = ControlState()
    refresher = ControlRefresher(state, reader, interval_seconds=.01)
    with operational_logging(logger, identities={'run_id': 'control-test'}):
        refresher.start()
        assert failed.wait(2)
        refresher.close()
    rows = [json.loads(line) for line in output.getvalue().splitlines()]
    warning = next(row for row in rows if row['event'] == 'trader.cycle.state.risk_context_halt_query_failed')
    assert warning['correlation']['run_id'] == 'control-test'
    assert warning['fields']['code'] == 'control_unavailable'
    assert 'control_version' in warning['fields']
    assert 'secret DSN' not in output.getvalue()
