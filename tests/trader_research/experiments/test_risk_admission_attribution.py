"""Research manager attribution through core proposal admission.

Subject: Recorded research implementations retain their individual durable identities.
Level: Adapter integration with the actual cycle and SQL evidence.
Collaborators: Research wrapper, two real managers and an in-process DuckDB store.
Guarantees: Ordered individual decisions retain transformed quantities and implementation IDs.
Non-goals: Managed worker isolation, PostgreSQL durability or research alpha.
"""

from tests.trader.cycle.test_gathered_admission import execute, order, Resize, store as store
from trader_standard.risk import NoOpRiskManager


def test_actual_managers_keep_individual_identity_through_research_wrapper(store):
    """Research telemetry wrappers expose each implementation in durable composition/decisions."""
    from trader_research.experiments.backtests.execution import RecordingRiskPipeline
    manager = RecordingRiskPipeline((("risk:first", Resize()), ("risk:second", NoOpRiskManager())))
    execute(store, [order("first")], manager=manager)
    rows = store.connection().execute("SELECT manager_id,manager_position,before_qty,after_qty "
                                     "FROM risk_decisions ORDER BY manager_position").fetchall()
    assert rows == [("risk:first", 0, 7, 3), ("risk:second", 1, 3, 3)]
    assert [row["implementation_version_id"] for row in manager.decisions] == ["risk:first", "risk:second"]


def test_nested_research_pipeline_keeps_each_leaf_attribution(store):
    """A registered composite cannot conceal its individually ordered managers."""
    from trader.risk import RiskPipeline
    from trader_research.experiments.backtests.execution import RecordingRiskPipeline
    manager = RecordingRiskPipeline((("risk:composite", RiskPipeline([Resize(), NoOpRiskManager()])),))
    execute(store, [order("first")], manager=manager)
    rows = store.connection().execute("SELECT manager_id FROM risk_decisions ORDER BY manager_position").fetchall()
    assert rows == [("risk:composite:component:0",), ("risk:composite:component:1",)]
