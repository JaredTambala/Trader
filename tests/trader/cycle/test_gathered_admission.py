"""Gathered strategy admission through real cycle orchestration.

Subject: Complete proposals, deterministic reservations, manager contracts and authority.
Level: In-process integration.
Collaborators: Real cycle, DuckDB evidence, reservation state and deterministic paper broker.
Guarantees: No partial computation/invalid manager result reaches submission; funded
capacity is shared and evidence retains each manager and reservation.
Non-goals: Broker recovery, venue atomicity, release throughput or research alpha.
Cohesion: Cases share the same complete-proposal boundary and production-cycle harness;
keeping the malformed-output, lifecycle and authority cases together exposes cross-cutting rollback guarantees.
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
import json
from time import monotonic

import pytest

from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.cycle.factories import build_cycle_config, stock_event
from trader.broker import InternalPaperBroker
from trader.control import ControlState
from trader.cycle import run_cycle
from trader.cycle.admission import AccountAdmissionState
from trader.market_data import StaticMarketDataSource
from trader.portfolio import Portfolio
from trader.portfolio.reservations import ReservationPolicy
from trader.risk import RiskPipeline
from tests.support.runtime_harness import ExecutionHarness
from trader_standard.risk import NoOpRiskManager, MaxOrdersPerRunRiskManager, OpenBuyOrderLimitRiskManager

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def order(key, symbol="AAPL", qty=7):
    """Construct distinct competing 700-unit commitments."""
    return {"client_order_id": key, "symbol": symbol, "side": "buy", "qty": qty,
            "price": 100, "order_type": "market"}


class Proposal(ExecutionHarness):
    """Return a configured decision using either supported scope."""

    strategy_id = "admission"

    def __init__(self, orders, scope="universe_snapshot", action=None):
        self.orders, self.scope, self.action = orders, scope, action

    @property
    def decision_scope(self):
        return self.scope

    def generate_orders(self, **kwargs):
        if self.action:
            self.action(kwargs["portfolio"])
        return self.orders


class RejectFirst(NoOpRiskManager):
    """Reject one designated proposal after earlier manager approval."""

    def validate(self, orders, context):
        return [item for item in orders if item["client_order_id"] != "first"]


class Resize(NoOpRiskManager):
    """Reduce the first commitment to a requested known-answer quantity."""

    def validate(self, orders, context):
        return [{**item, "qty": 3} if item["client_order_id"] == "first" else item for item in orders]


def execute(store, orders, *, manager=None, scope="universe_snapshot", action=None, owner=None,
            portfolio=None, broker=None, control=None, logging=True, strategy=None, history=None):
    """Exercise the production entry point with explicit funded admission."""
    portfolio = portfolio or Portfolio.empty(cash_balance=1000)
    owner = owner or AccountAdmissionState.start(portfolio=portfolio, run_id="admission", timestamp=NOW,
                                                policy=ReservationPolicy())
    symbols = tuple(dict.fromkeys(item["symbol"] for item in orders))
    config = replace(build_cycle_config("unused"), mode="backtest", broker_type="internal", market_data_symbols=symbols,
                     log_order_events=logging, log_fill_events=logging, log_position_snapshots=logging)
    run_cycle(strategy=strategy or Proposal(orders, scope, action), risk_manager=manager or NoOpRiskManager(),
        event_store=store, broker=broker or InternalPaperBroker(sleep_on_fill_delay=False), portfolio=portfolio,
        config=config, decision_ts=NOW, run_type="backtest", run_id="admission", ingest_market_data=False,
        market_data_source=StaticMarketDataSource([replace(stock_event(ts=NOW), symbol=s) for s in symbols]),
        admission_state=owner, control=control, risk_history=history)
    return portfolio, owner


@pytest.fixture
def store(tmp_path):
    """Own one real SQL evidence store per independent decision."""
    value = DuckDBEventStore(str(tmp_path / "admission.duckdb"))
    yield value
    value.close()


@pytest.mark.parametrize("scope", ["per_symbol", "universe_snapshot"])
def test_competing_orders_share_funded_capacity_before_any_fill(store, scope):
    """Accepted correction: two 700 buys reserve only the first against cash 1000."""
    portfolio, owner = execute(store, [order("first"), order("second")], scope=scope)
    assert portfolio.cash_balance == 300
    assert portfolio.positions["AAPL"].qty == 7
    assert owner.book.portfolio.cash_balance == 300
    assert not owner.book.active
    rows = store.connection().execute("SELECT client_order_id, rejection_reason, decision_evidence "
                                      "FROM order_events WHERE status='rejected'").fetchall()
    assert rows[0][:2] == ("second", "insufficient_cash")
    evidence = json.loads(rows[0][2])["admission"]
    assert len(evidence["proposal_id"]) == 64
    assert (evidence["proposal_ordinal"], evidence["proposal_order_count"]) == (1, 2)
    assert evidence["capital_policy"] == "funded"


@pytest.mark.parametrize("manager,cash,count", [(Resize(), 0, 2),
    (RiskPipeline([OpenBuyOrderLimitRiskManager(), RejectFirst()]), 300, 1)])
def test_only_final_approved_quantities_consume_capacity(store, manager, cash, count):
    """Reductions reserve final costs; downstream rejection leaves no buy slot behind."""
    portfolio, owner = execute(store, [order("first"), order("second")], manager=manager)
    assert portfolio.cash_balance == cash
    assert owner.admitted_count == count


def test_complete_basket_rejection_submits_nothing(store):
    """One unaffordable dependent leg rejects every commitment before any broker call."""
    portfolio = Portfolio.empty(cash_balance=1000)
    owner = AccountAdmissionState.start(portfolio=portfolio, run_id="admission", timestamp=NOW,
                                       policy=ReservationPolicy(), complete_basket=True)
    portfolio, owner = execute(store, [order("first"), order("second", "MSFT")], owner=owner, portfolio=portfolio)
    assert portfolio.cash_balance == 1000 and not portfolio.positions
    assert not owner.book.active
    assert store.connection().execute("SELECT COUNT(*) FROM order_events WHERE status='submitted'").fetchone()[0] == 0


@pytest.mark.parametrize("violation", ["duplicate", "drop", "increase", "identity", "limit_price", "stop_price", "asset_class"])
def test_invalid_later_manager_result_never_partially_submits(store, violation):
    """A malformed second output fails the complete proposal, including its valid first order."""
    class Invalid(NoOpRiskManager):
        def evaluate(self, orders, context):
            item = tuple(orders)[0]
            if item["client_order_id"] == "first":
                return [item], []
            if violation == "duplicate":
                return [item, item], []
            if violation == "drop":
                return [], []
            change = {"qty": 8} if violation == "increase" else ({"symbol": "MSFT"} if violation == "identity"
                else {violation: 123})
            return [{**item, **change}], []
    with pytest.raises(ValueError, match="Risk manager"):
        execute(store, [order("first"), order("second")], manager=Invalid())
    assert store.connection().execute("SELECT COUNT(*) FROM fill_events").fetchone()[0] == 0
    assert store.connection().execute("SELECT COUNT(*) FROM order_events").fetchone()[0] == 0


def test_required_computation_failure_cannot_publish_a_partial_proposal(store):
    """An async generator that yields then fails cannot execute the yielded prefix."""
    class Failed(Proposal):
        async def order_stream_with_recent_bar_reader(self, **kwargs):
            yield order("first")
            raise RuntimeError("required computation failed")
    with pytest.raises(RuntimeError, match="required computation"):
        execute(store, [order("first")], strategy=Failed([]))
    assert store.connection().execute("SELECT COUNT(*) FROM order_events").fetchone()[0] == 0


def test_fill_arriving_during_strategy_discards_stale_proposal(store):
    """Changed actual cash during strategy work rejects output without rerunning the callback."""
    portfolio = Portfolio.empty(cash_balance=1000)
    calls = []
    def concurrent_fill(snapshot):
        calls.append(snapshot.cash_balance)
        portfolio.cash_balance = 800
        assert snapshot.cash_balance == 1000
    portfolio, owner = execute(store, [order("first")], portfolio=portfolio, action=concurrent_fill)
    assert calls == [1000] and portfolio.cash_balance == 800 and not owner.book.active
    assert store.connection().execute("SELECT rejection_reason FROM order_events WHERE status='rejected'").fetchone()[0] == "stale_account_version"


def test_control_change_during_strategy_rejects_whole_proposal(store):
    """Control authority is revalidated after computation before any submission."""
    control = ControlState(replay=True)
    portfolio, owner = execute(store, [order("first")], control=control, action=lambda _: control.unavailable())
    assert portfolio.cash_balance == 1000 and not owner.book.active


def test_reservations_operate_with_optional_order_logging_disabled(store):
    """Turning off evidence detail cannot disable account feasibility or fill consumption."""
    portfolio, owner = execute(store, [order("first"), order("second")], logging=False)
    assert portfolio.cash_balance == owner.book.portfolio.cash_balance == 300
    assert not owner.book.active
    assert store.connection().execute("SELECT COUNT(*) FROM order_events").fetchone()[0] == 0


def test_run_limit_counts_final_host_admissions(store):
    """Run-level counting persists beyond one manager call and ignores downstream rejection."""
    portfolio, owner = execute(store, [order("first", qty=1), order("second", qty=1)],
                               manager=MaxOrdersPerRunRiskManager(limit=1))
    assert owner.admitted_count == 1 and portfolio.cash_balance == 900


def test_partial_fill_then_duplicate_and_cancel_preserves_exact_remaining_commitment(store):
    """Actual fill is consumed once, uncertainty retains reserve, cancellation releases remainder."""
    from trader.cycle.risk_history import RiskHistoryEventStore
    from trader.event_store import NoOpEventStore
    from trader.risk.history import RiskHistory
    class Partial(InternalPaperBroker):
        def submit_orders(self, orders):
            item = tuple(orders)[0]
            return [{"client_order_id": item["client_order_id"], "status": "partially_filled",
                     "fill_qty": 2, "fill_price": 100, "fill_ts": NOW, "fee_amount": 0,
                     "fill_event_id": "partial-one"}]
    history = RiskHistory(account_id="admission", run_id="admission", inception=NOW)
    portfolio, owner = execute(store, [order("first")], broker=Partial(), history=history)
    assert portfolio.cash_balance == owner.book.portfolio.cash_balance == 800
    assert owner.book.active[0].remaining_qty == 5
    assert owner.book.capacity.available_cash == 300
    adapter = RiskHistoryEventStore(NoOpEventStore(), history, strategy_id="admission", effective_at=NOW,
                                    admission_state=owner)
    base = {"client_order_id": "first", "run_id": "admission", "symbol": "AAPL", "side": "buy",
            "qty": 7, "created_at": NOW}
    adapter.record_event("order_events", {**base, "order_event_id": "uncertain", "status": "error"})
    adapter.record_event("fill_events", {"client_order_id": "first", "run_id": "admission",
        "fill_event_id": "partial-one", "fill_qty": 2, "fill_price": 100, "fee_amount": 0})
    assert owner.book.capacity.available_cash == 300
    adapter.record_event("order_events", {**base, "order_event_id": "cancelled", "status": "canceled"})
    assert owner.book.capacity.available_cash == 800 and not owner.book.active
    adapter.record_event("fill_events", {"client_order_id": "first", "run_id": "admission",
        "fill_event_id": "partial-one", "fill_qty": 2, "fill_price": 100, "fee_amount": 0})
    assert owner.book.capacity.available_cash == 800 and portfolio.cash_balance == 800




@pytest.mark.parametrize("mismatch", ["run", "account"])
def test_scoped_owners_cannot_be_combined(store, mismatch):
    """A caller cannot admit against another run or another recovered account."""
    from trader.risk.history import RiskHistory
    portfolio = Portfolio.empty(cash_balance=1000)
    owner = AccountAdmissionState.start(portfolio=portfolio, run_id="other" if mismatch == "run" else "admission",
        account_id="other", timestamp=NOW)
    history = RiskHistory(account_id="admission", run_id="admission", inception=NOW)
    with pytest.raises(ValueError, match="identities differ"):
        execute(store, [order("first")], owner=owner, portfolio=portfolio, history=history)


def test_rejected_intents_do_not_overflow_active_history(store):
    """Capacity one admits the first commitment and records rejection without a second active slot."""
    from trader.risk.history import RiskHistory, HistoryLimits
    portfolio = Portfolio.empty(cash_balance=1000)
    owner = AccountAdmissionState.start(portfolio=portfolio, run_id="admission", timestamp=NOW,
        active_capacity=1, policy=ReservationPolicy())
    history = RiskHistory(account_id="admission", run_id="admission", inception=NOW,
                          limits=HistoryLimits(active_capacity=1))
    execute(store, [order("first", qty=1), order("second", qty=1)], owner=owner,
            portfolio=portfolio, history=history)
    assert portfolio.cash_balance == 900 and owner.admitted_count == 1


def test_known_fees_are_reserved_before_fill(store):
    """Two nominally affordable buys compete for the actual configured per-order fee budget."""
    portfolio = Portfolio.empty(cash_balance=200)
    owner = AccountAdmissionState.start(portfolio=portfolio, run_id="admission", timestamp=NOW,
        policy=ReservationPolicy(), fee_fixed=1)
    execute(store, [order("first", qty=1), order("second", qty=1)], owner=owner, portfolio=portfolio,
            broker=InternalPaperBroker(fee_fixed_per_order=1, sleep_on_fill_delay=False))
    assert portfolio.cash_balance == 99 and owner.book.portfolio.cash_balance == 99


def test_new_symbol_mark_does_not_refresh_held_symbol_age():
    """Refreshing A leaves the older held B mark conservative for conditional-short checks."""
    from trader.portfolio import Position
    portfolio = Portfolio({"B": Position("B", -1, 100)}, 1100)
    owner = AccountAdmissionState.start(portfolio=portfolio, run_id="admission", timestamp=NOW)
    owner.prepare(portfolio, {"B": 100}, NOW)
    book = owner.prepare(portfolio, {"A": 100}, NOW + timedelta(minutes=10))
    assert book.marked_at == NOW and owner.mark_times["A"] > owner.mark_times["B"]


def test_explicit_unconstrained_cash_does_not_implicitly_enable_shorts(store):
    """Only the separately named research short convention waives a borrow requirement."""
    portfolio = Portfolio.empty(cash_balance=1000)
    owner = AccountAdmissionState.start(portfolio=portfolio, run_id="admission", timestamp=NOW,
        policy=ReservationPolicy(capital="unconstrained"))
    execute(store, [{**order("short", qty=1), "side": "sell"}], owner=owner, portfolio=portfolio)
    assert not portfolio.positions and owner.admitted_count == 0
    assert store.connection().execute("SELECT COUNT(*) FROM fill_events").fetchone()[0] == 0


def test_external_cycle_requires_scoped_recovery_before_submission(store):
    """Direct external execution cannot silently invent an empty research account authority."""
    config = replace(build_cycle_config("unused"), mode="once", broker_type="alpaca")
    control = ControlState(replay=False)
    control.observe(halted=False, observed_at=monotonic())
    with pytest.raises(ValueError, match="TraderService recovery"):
        run_cycle(strategy=Proposal([order("first")]), risk_manager=NoOpRiskManager(),
            event_store=store, broker=InternalPaperBroker(), config=config,
            portfolio=Portfolio.empty(cash_balance=1000), run_id="paper-session", control=control,
            decision_ts=NOW, ingest_market_data=False)
    assert store.connection().execute("SELECT COUNT(*) FROM order_events").fetchone()[0] == 0


def test_paper_history_uses_observation_clock_and_shared_session_counter(store, monkeypatch):
    """Older market bars cannot backdate recovered history or reset the run admission limit."""
    from trader.cycle import SessionAdmissionCounter, state as cycle_state
    from trader.risk.history import RiskHistory
    monkeypatch.setattr(cycle_state, "_load_latest_order_events", lambda *_: pytest.fail("per-risk SQL"), raising=False)
    observed = datetime.now(UTC)
    market_at = observed - timedelta(seconds=20)
    history = RiskHistory(account_id="paper-account", run_id="paper-session", inception=observed)
    counter = SessionAdmissionCounter()
    portfolio = Portfolio.empty(cash_balance=1000)
    config = replace(build_cycle_config("unused"), mode="once", market_data_symbols=("AAPL",))
    control = ControlState(replay=False)
    control.observe(False, observed_at=monotonic())
    class Inspect(MaxOrdersPerRunRiskManager):
        def evaluate(self, orders, context):
            assert context.history.decision_ts >= observed
            assert context.decision_ts == context.history.decision_ts
            assert context.account.authority == "scoped_history"
            return super().evaluate(orders, context)
    for index in range(2):
        run_cycle(strategy=Proposal([order(str(index), qty=1)]), risk_manager=Inspect(limit=1),
            event_store=store, broker=InternalPaperBroker(sleep_on_fill_delay=False), config=config,
            portfolio=portfolio, run_id="paper-session", control=control, risk_history=history,
            admission_counter=counter, decision_ts=market_at + timedelta(seconds=index), ingest_market_data=False,
            market_data_source=StaticMarketDataSource([stock_event(ts=market_at + timedelta(seconds=index))]))
    assert counter.value == 1
    assert store.connection().execute("SELECT COUNT(*) FROM order_events WHERE rejection_reason='max_orders_per_run'").fetchone()[0] == 1


def test_strategy_cannot_mutate_detached_actual_holdings(store):
    """A strategy receives immutable account values instead of a mutable Portfolio reference."""
    def mutate(snapshot):
        with pytest.raises((TypeError, AttributeError)):
            snapshot.positions["AAPL"] = object()
        with pytest.raises(AttributeError):
            snapshot.cash_balance = 0
    portfolio, _ = execute(store, [order("first", qty=1)], action=mutate)
    assert portfolio.cash_balance == 900


@pytest.mark.parametrize("authority", ["account", "control"])
def test_version_change_without_changed_cash_discards_once(store, authority):
    """A new host observation invalidates captured authority even if its numerical values agree."""
    portfolio = Portfolio.empty(cash_balance=1000)
    owner = AccountAdmissionState.start(portfolio=portfolio, run_id="admission", timestamp=NOW)
    control = ControlState(replay=True)
    calls = []
    def advance(snapshot):
        calls.append(snapshot.cash_balance)
        if authority == "account":
            owner.book = replace(owner.book, version=owner.book.version + 1)
        else:
            control.observe(False, observed_at=monotonic())
    execute(store, [order("first")], owner=owner, portfolio=portfolio, control=control, action=advance)
    assert calls == [1000] and portfolio.cash_balance == 1000
    reason = store.connection().execute("SELECT rejection_reason FROM order_events WHERE status='rejected'").fetchone()[0]
    assert reason == "stale_" + authority + "_version"
    retained = store.connection().execute("SELECT decision_evidence FROM order_events WHERE status='rejected'").fetchone()[0]
    admission = json.loads(retained)["admission"]
    assert admission["proposal_order_count"] == 1 and admission["reserved_qty"] == 0
