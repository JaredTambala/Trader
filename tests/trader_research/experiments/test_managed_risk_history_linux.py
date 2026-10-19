"""Declared history transport into real isolated custom risk code.

Subject: Host-enforced terminal subset and immutable order facts in Python workers.
Level: Real Linux/Bubblewrap integration and closed-codec validation.
Collaborators: Actual managed factory, core history owner and JSON codec.
Guarantees: A worker receives only requested terminal history and cannot mutate facts.
Non-goals: Backtest integration, paper authority or performance claims.
"""

from datetime import timedelta
from dataclasses import replace
from pathlib import Path
import inspect
import json
import sys

import pytest

from tests.trader.cycle.test_risk_history import NOW, _event, _history
from tests.trader_research.experiments.test_managed_python_linux import implementation
from trader.risk import RiskContext, RiskAccountSnapshot
from trader.risk.history import HistoryRequirement
from trader_research.experiments.implementations import close_runtime_instance, instantiate_risk_manager
from trader_research.experiments.implementations import validate_risk_manager_implementation
from trader_research.foundation import InMemoryResearchArtifactStore
from trader_research.experiments.implementations.isolation.codec import json_default, risk_context, risk_payload


SOURCE = '''from trader.risk import RiskManager
from trader.risk.history import HistoryRequirement
class Risk(RiskManager):
    def history_requirements(self):
        return (HistoryRequirement(count=1),)
    def validate(self, orders, context):
        assert len(context.history.terminal) == 1
        assert context.history.terminal[0].sequence == 3
        try:
            context.history.terminal[0].qty = 999
        except AttributeError:
            pass
        else:
            raise ValueError("mutable history")
        return list(orders)
def build_risk():
    return Risk()
'''


def _context():
    history = _history(HistoryRequirement(count=3), HistoryRequirement(count=1))
    for i in range(1, 4):
        history.apply(_event(i, status="filled", filled_qty=10))
    timestamp = NOW + timedelta(seconds=3)
    return RiskContext({}, (), {}, "run", "cycle", timestamp, history=history.view(decision_ts=timestamp))


@pytest.mark.skipif(sys.platform != "linux", reason="Requires actual Linux namespace worker")
def test_actual_worker_gets_declared_terminal_subset():
    """Initialization declares last-one history, and the host trims three retained records to one."""
    manager = instantiate_risk_manager(implementation(SOURCE, kind="risk_manager"), parameters={})
    try:
        assert manager.history_requirements() == (HistoryRequirement(count=1),)
        order = {"client_order_id": "new", "symbol": "A", "side": "buy", "qty": 1}
        approved, rejected = manager.evaluate([order], _context())
        assert tuple(approved) == (order,) and not rejected
        with pytest.raises(ValueError, match="unavailable"):
            manager.evaluate([order], RiskContext({}, (), {}, "run", "cycle", NOW))
    finally:
        close_runtime_instance(manager)


def test_codec_roundtrip_validates_scope_clock_and_unknown_fields():
    """Closed transport rejects added authority and future order records after JSON decoding."""
    context = _context().for_history((HistoryRequirement(count=1),))
    payload = json.loads(json.dumps(risk_payload(context), default=json_default))
    assert risk_context(payload).history == context.history
    payload["history"]["terminal"][0]["occurred_at"] = (NOW + timedelta(days=1)).isoformat()
    with pytest.raises(ValueError, match="future"):
        risk_context(payload)
    payload["history"]["database"] = "not-authority"
    with pytest.raises(ValueError, match="fields"):
        risk_context(payload)


@pytest.mark.skipif(sys.platform != "linux", reason="Requires actual Linux namespace worker")
def test_history_declaring_custom_risk_can_pass_normal_admission():
    """The normal smoke admits a declared-history manager against explicit fresh-run coverage."""
    source = '''from trader.risk import RiskManager
from trader.risk.history import HistoryRequirement
class Risk(RiskManager):
    def history_requirements(self):
        return (HistoryRequirement(count=5),)
    def validate(self, orders, context):
        assert context.history.coverage_start == context.decision_ts
        assert context.history.terminal == ()
        return list(orders)
def build_risk():
    return Risk()
'''
    artifacts = InMemoryResearchArtifactStore()
    impl = implementation(source, kind="risk_manager", store=artifacts)
    report = validate_risk_manager_implementation(implementation_version_id=impl.implementation_version_id, artifact_store=artifacts)
    assert report.ok, report.errors


@pytest.mark.skipif(sys.platform != "linux", reason="Requires actual Linux namespace worker")
def test_actual_worker_receives_detached_account_and_session_count_from_current_source():
    """A source-pinned real worker sees typed reservations and cannot mutate the host account."""
    source_path = Path(inspect.getfile(RiskAccountSnapshot)).resolve()
    assert source_path == Path(__file__).resolve().parents[3] / "src/trader/risk/context.py"
    source = '''from trader.risk import RiskManager, RiskAccountSnapshot
class Risk(RiskManager):
    def validate(self, orders, context):
        assert isinstance(context.account, RiskAccountSnapshot)
        assert context.account.authority == "reserved_account"
        assert (context.account.cash_balance, context.account.cash_reserved, context.account.available_cash) == (1000, 700, 300)
        assert context.admitted_count == 2
        try:
            context.account.available_cash = 1000
        except AttributeError:
            pass
        else:
            raise ValueError("mutable account")
        return list(orders)
def build_risk():
    return Risk()
'''
    context = _context()
    account = RiskAccountSnapshot(context.history.account_id, 4, "funded", 1000, 700, 300, 700, 0, 0, False)
    context = replace(context, account=account, admitted_count=2)
    manager = instantiate_risk_manager(implementation(source, kind="risk_manager"), parameters={})
    try:
        order = {"client_order_id": "new", "symbol": "A", "side": "buy", "qty": 1}
        assert tuple(manager.evaluate([order], context)[0]) == (order,)
        assert context.account.available_cash == 300
    finally:
        close_runtime_instance(manager)
