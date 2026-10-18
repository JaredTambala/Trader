"""Actual asynchronous replay evidence and account publication contracts.

Subject: Immediate and recorded-open replay with a background PostgreSQL owner.
Level: Guarded PostgreSQL workflow integration.
Collaborators: Real writer, runner, strategy/risk, broker and independent readers.
Guarantees: Working decisions do not read lagging evidence; returned results are durable.
Non-goals: Strategy resume, external paper orders or release-scale performance.
"""

import pytest

from trader.backtest import RecordedOpenPolicy
from trader.event_store import BufferedEventStore, PostgresEventStore
from trader.event_store.evidence import WriterLimits
from trader.event_store.evidence.postgres import PostgresGroupSink
from trader.portfolio import Portfolio
from tests.trader.backtest.test_recorded_open_execution import run_open_case
from tests.trader.backtest.test_complete_baskets import run_basket_case
from tests.trader.portfolio.test_corporate_actions_postgres import action_store as action_store

pytestmark = pytest.mark.postgres


@pytest.fixture
def buffered_store(action_store):
    """Build independent reader/writer connections in the fixture's owned schema."""
    _, dsn = action_store
    store = BufferedEventStore(PostgresEventStore(dsn=dsn),
        writer_factory=lambda stream, owner: PostgresGroupSink(lambda: PostgresEventStore(dsn=dsn), stream, owner),
        max_batch_size=32, max_queue_size=128, limits=WriterLimits(batch_delay_seconds=.1))
    try:
        yield store
    finally:
        store.close()


def test_delayed_replay_uses_working_account_and_returns_committed_evidence(buffered_store, action_store):
    """Delayed fills affect later decisions before final drain and are all readable on return."""
    reader, _ = action_store
    result, strategy, snapshot = run_open_case(buffered_store, RecordedOpenPolicy("full_minute_delay", 2))
    assert reader.connection().execute("SELECT status FROM runs WHERE run_id=%s", (result.run_id,)).fetchone() == ("success",)
    assert Portfolio.from_event_store(reader).cash_balance == 870
    assert any(cash == 870 and qty == 1 for _, cash, qty, _ in strategy.observations)
    assert reader.connection().execute("SELECT raw_fill_price FROM fill_events").fetchone() == (130,)
    assert buffered_store.health().accepted_sequence == buffered_store.health().committed_sequence


def test_complete_basket_uses_admitted_plan_without_read_your_writes(buffered_store, action_store):
    """All three legs and the actual mandate are durable despite intentional batching delay."""
    reader, _ = action_store
    run_basket_case(buffered_store)
    account = Portfolio.from_event_store(reader)
    assert account.cash_balance == 597
    assert {s: p.qty for s, p in account.positions.items()} == {"A": 6, "B": -5, "C": 3}
    assert reader.connection().execute("SELECT outcome FROM rebalance_executions").fetchone() == ("filled",)


@pytest.mark.parametrize("scenario", ["actions_long", "actions_short", "cash_credit", "cash_debit", "short_retain", "short_liquidate"])
def test_chronological_account_extensions_keep_known_answers(buffered_store, action_store, scenario):
    """Actions, interest, loan charges and terminal liquidation share admitted complete snapshots."""
    from tests.trader.portfolio.test_account_corporate_actions import run_action_case
    from tests.trader.portfolio.test_cash_financing import run_idle_financing_case
    from tests.trader.backtest.test_short_account_execution import run_short_case
    reader, _ = action_store
    if scenario.startswith("actions"):
        result, _, _ = run_action_case(buffered_store, short=scenario == "actions_short")
        assert result.equity_curve[-1].equity == (1940 if scenario == "actions_short" else 2060)
        assert reader.connection().execute("SELECT count(*) FROM account_action_events").fetchone() == (2,)
    elif scenario.startswith("cash"):
        borrowed = scenario == "cash_debit"
        result, _ = run_idle_financing_case(buffered_store, borrowed=borrowed)
        expected = -1000 * 1.21**(2/365) if borrowed else 1000 * 1.1**(2/365)
        assert Portfolio.from_event_store(reader).cash_balance == pytest.approx(expected)
        assert reader.connection().execute("SELECT count(*) FROM cash_accrual_events").fetchone()[0] >= 3
    else:
        result = run_short_case(buffered_store, terminal=scenario == "short_liquidate")
        assert result.equity_curve[-1].equity == pytest.approx(999)
        assert reader.connection().execute("SELECT sum(borrow_fee) FROM borrow_charge_events").fetchone()[0] == pytest.approx(1)
    assert reader.connection().execute("SELECT status FROM runs WHERE run_id=%s", (result.run_id,)).fetchone() == ("success",)


def test_working_decisions_continue_while_fill_commit_is_held(action_store, monkeypatch):
    """A later strategy sees cash 870 while independent SQL sees no fill and return still waits."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from tests.trader.backtest.test_recorded_open_execution import BuyOnce
    reader, dsn = action_store
    entered, release, observed = Event(), Event(), Event()
    class HeldSink(PostgresGroupSink):
        def commit(self, groups):
            if any(w.event_type == "fill_events" for g in groups for w in g.writes):
                entered.set()
                assert release.wait(5)
            super().commit(groups)
    original = BuyOnce.generate_orders_for_symbol_with_recent_bar_reader
    def observe(self, *args, **kwargs):
        orders = original(self, *args, **kwargs)
        if kwargs["portfolio"].cash_balance == 870:
            observed.set()
        return orders
    monkeypatch.setattr(BuyOnce, "generate_orders_for_symbol_with_recent_bar_reader", observe)
    store = BufferedEventStore(PostgresEventStore(dsn=dsn),
        writer_factory=lambda stream, owner: HeldSink(lambda: PostgresEventStore(dsn=dsn), stream, owner))
    try:
        with ThreadPoolExecutor(1) as pool:
            future = pool.submit(run_open_case, store, RecordedOpenPolicy("full_minute_delay", 2))
            try:
                assert entered.wait(3) and observed.wait(3)
                assert reader.connection().execute("SELECT count(*) FROM fill_events").fetchone() == (0,)
                assert not future.done()
            finally:
                release.set()
            result, _, _ = future.result(5)
            assert result.failed_runs == 0
    finally:
        release.set()
        store.close()


def test_writer_failure_cannot_return_success_or_commit_partial_account(action_store):
    """Failure inside a fill group leaves the attempt incomplete and never publishes a success marker."""
    from trader.event_store.evidence import PersistenceFailure
    reader, dsn = action_store
    class BrokenStore(PostgresEventStore):
        def record_event(self, kind, payload):
            if kind == "portfolio_snapshots" and payload["cash_balance"] == 870:
                raise RuntimeError("injected complete-account failure")
            super().record_event(kind, payload)
    store = BufferedEventStore(PostgresEventStore(dsn=dsn),
        writer_factory=lambda stream, owner: PostgresGroupSink(lambda: BrokenStore(dsn=dsn), stream, owner))
    try:
        with pytest.raises(PersistenceFailure):
            run_open_case(store, RecordedOpenPolicy("full_minute_delay", 2))
        assert reader.connection().execute("SELECT count(*) FROM runs WHERE status='success'").fetchone() == (0,)
        assert reader.connection().execute("SELECT count(*) FROM fill_events").fetchone() == (0,)
        assert Portfolio.from_event_store(reader).cash_balance == 1000
    finally:
        with pytest.raises(PersistenceFailure):
            store.close()


def test_result_construction_failure_persists_failed_not_success(buffered_store, action_store, monkeypatch):
    """A fully drained simulation cannot publish success when canonical result construction fails."""
    import trader.backtest.core as core
    def fail(**kwargs):
        raise ValueError("injected result construction failure")
    monkeypatch.setattr(core, "_build_completed_backtest_result", fail)
    with pytest.raises(ValueError, match="result construction"):
        run_open_case(buffered_store, RecordedOpenPolicy("full_minute_delay", 2))
    reader, _ = action_store
    assert reader.connection().execute("SELECT status FROM runs").fetchone() == ("failed",)
    assert reader.connection().execute("SELECT count(*) FROM fill_events").fetchone() == (1,)


@pytest.mark.parametrize("delayed", [False, True])
def test_rejected_admission_restores_working_account_history_and_pending(buffered_store, action_store, monkeypatch, delayed):
    """A queue rejection cannot leave a simulated fill or pending intent visible to later decisions."""
    import trader.backtest.core as core
    accounts, brokers, histories = [], [], []
    build_account = core._build_initial_portfolio
    build_broker = core.PendingRecordedOpenBroker
    build_store = core.ReplayEventStore
    def capture_account(*args, **kwargs):
        account = build_account(*args, **kwargs)
        accounts.append(account)
        return account
    def capture_broker(*args, **kwargs):
        broker = build_broker(*args, **kwargs)
        brokers.append(broker)
        return broker
    def capture_store(inner, retention):
        histories.append(retention.history)
        return build_store(inner, retention)
    monkeypatch.setattr(core, "_build_initial_portfolio", capture_account)
    monkeypatch.setattr(core, "PendingRecordedOpenBroker", capture_broker)
    monkeypatch.setattr(core, "ReplayEventStore", capture_store)
    submit = buffered_store._writer.submit
    rejected = []
    def reject(writes, reservation):
        reject_response = (delayed and brokers and brokers[0]._pending and any(w.event_type == "order_events" for w in writes))
        reject_fill = not delayed and any(w.event_type == "fill_events" for w in writes)
        if reject_response or reject_fill:
            rejected.append(writes)
            raise ValueError("injected admission rejection")
        return submit(writes, reservation)
    monkeypatch.setattr(buffered_store._writer, "submit", reject)
    with pytest.raises(ValueError, match="admission rejection"):
        run_open_case(buffered_store, RecordedOpenPolicy("full_minute_delay") if delayed else None)
    assert rejected and accounts[0].cash_balance == 1000 and not accounts[0].positions
    order = next(w.thaw() for w in rejected[0] if w.event_type == "order_events")
    assert histories[0].latest(order["client_order_id"]).filled_qty == 0
    assert histories[0].latest(order["client_order_id"]).status == "submitted"
    if delayed:
        assert brokers[0]._pending == []
    reader, _ = action_store
    assert reader.connection().execute("SELECT count(*) FROM fill_events").fetchone() == (0,)
    assert reader.connection().execute("SELECT status FROM runs").fetchone() == ("failed",)


@pytest.mark.parametrize("deferred", [False, True])
def test_fresh_attempt_guard_does_not_overwrite_prior_success(buffered_store, action_store, monkeypatch, deferred):
    """Reusing a run identity fails before changing its previously committed lifecycle."""
    import trader.backtest.core as core
    monkeypatch.setattr(core, "deterministic_run_session_id", lambda *args: "same-attempt")
    store = buffered_store if deferred else action_store[0]
    first, _, _ = run_open_case(store, RecordedOpenPolicy("full_minute_delay"))
    with pytest.raises(ValueError, match="fresh run ID"):
        run_open_case(store, RecordedOpenPolicy("full_minute_delay"))
    reader, _ = action_store
    assert reader.connection().execute("SELECT status FROM runs WHERE run_id=%s", (first.run_id,)).fetchone() == ("success",)
    assert reader.connection().execute("SELECT count(*) FROM fill_events").fetchone() == (1,)


@pytest.mark.parametrize("outcome", ["partial", "rejected"])
def test_immediate_partial_and_rejection_account_evidence(buffered_store, action_store, monkeypatch, outcome):
    """Immediate partial fills retain actual quantity; rejected orders cannot alter the account."""
    from trader.broker import InternalPaperBroker
    submit = InternalPaperBroker.submit_orders
    def respond(self, orders):
        responses = submit(self, orders)
        if outcome == "rejected":
            return [{**r, "status": "rejected", "fill_qty": 0} for r in responses]
        return [{**r, "status": "partially_filled", "fill_qty": r["fill_qty"] / 2} for r in responses]
    monkeypatch.setattr(InternalPaperBroker, "submit_orders", respond)
    run_open_case(buffered_store, None)
    reader, _ = action_store
    account = Portfolio.from_event_store(reader)
    if outcome == "partial":
        assert account.cash_balance == 947.5 and account.positions["SPY"].qty == .5
        assert reader.connection().execute("SELECT fill_qty FROM fill_events").fetchone() == (.5,)
    else:
        assert account.cash_balance == 1000 and not account.positions
        assert reader.connection().execute("SELECT count(*) FROM fill_events").fetchone() == (0,)


def test_buffered_basket_logs_admission_without_claiming_commit(buffered_store, monkeypatch):
    """Buffered outcomes preserve fill facts and expose stream prefixes instead of false committed wording."""
    import io
    import json
    import trader.backtest.core as core
    from trader_logging import LogConfig, RuntimeLogger
    stream = io.StringIO()
    sink = RuntimeLogger("admission.proof", LogConfig("INFO", "json"), stream)
    monkeypatch.setattr(core, "RuntimeLogger", lambda *args: sink)
    run_basket_case(buffered_store)
    records = [json.loads(line) for line in stream.getvalue().splitlines()]
    basket = next(r for r in records if r["event"] == "execution.basket_admitted")
    assert basket["fields"]["persistence_state"] == "admitted"
    assert basket["fields"]["stream_id"] == buffered_store.health().stream_id
    assert basket["fields"]["committed_sequence"] <= basket["fields"]["accepted_sequence"]
    assert not any(r["event"] == "execution.basket_committed" for r in records)
    assert sum(r["event"] == "execution.filled" for r in records) == 3
    events = [r["event"] for r in records]
    assert events.index("execution.basket_admitted") < events.index("backtest.completed")
    assert buffered_store.health().accepted_sequence == buffered_store.health().committed_sequence
