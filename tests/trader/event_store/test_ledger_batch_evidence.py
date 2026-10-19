"""Protocol evidence counts SQL executions, including prepared-statement reuse.

Subject: Ledger benchmark measurement oracle.
Level: Pure unit contract.
Collaborators: Synthetic libpq trace records; no database or clock.
Guarantees: Parsing once and executing repeatedly cannot undercount ledger work.
Non-goals: PostgreSQL performance or economic correctness.
"""

from tests.trader.event_store.ledger_batch_workload import ledger_executions


def test_prepared_ledger_bindings_count_each_execution():
    """Count repeated ledger executions and exclude interleaved unrelated statements."""
    trace = '\n'.join([
        't\tF\t1\tParse\t "prepared" "INSERT INTO evidence_groups ..."',
        't\tF\t1\tBind\t "" "prepared"',
        't\tF\t1\tExecute\t "" 0',
        't\tF\t1\tParse\t "" "INSERT INTO fill_events ..."',
        't\tF\t1\tBind\t "" ""',
        't\tF\t1\tExecute\t "" 0',
        't\tF\t1\tBind\t "" "prepared"',
        't\tF\t1\tExecute\t "" 0',
    ])
    assert ledger_executions(trace) == 2
