"""Recorded-open pending execution through the actual strategy/risk/runner path.

Subject: Declared delays, immutable raw prices, account chronology and exclusions.
Level: Execution integration and independent price-selection oracles.
Collaborators: Real runner, SQL store, strategy extension and deterministic broker.
Guarantees: Delay changes actual fill prices; cash/holdings do not change early;
missing/zero-activity opens never become fills; offline labels share the selector.
Non-goals: Venue liquidity, financing, full research studies or durable run resume.
"""

from dataclasses import replace
from datetime import timedelta, timezone

import pytest

from trader.backtest import BacktestRunner, BacktestSpec, RecordedOpenIndex, RecordedOpenPolicy
from trader.config import build_config
from trader.market_data import RecentBarRequest
from trader.portfolio import Portfolio
from tests.support.runtime_harness import ExecutionHarness
from trader_standard.risk import NoOpRiskManager
from tests.support.duckdb_store import DuckDBEventStore
from tests.trader.market_data.test_snapshots import capture


class BuyOnce(ExecutionHarness):
    """Submit one market intent and observe actual subsequent account/history state."""

    def __init__(self, timeframe="1Min"):
        self.observations = []
        self.timeframe = timeframe

    @property
    def strategy_id(self):
        """Identify this known-answer execution consumer."""
        return "recorded-open-oracle"

    def generate_orders(self, **kwargs):
        """Require the normal public reader extension."""
        raise AssertionError("Expected injected history reader")

    def generate_orders_for_symbol_with_recent_bar_reader(self, symbol, *, decision_ts,
                                                          portfolio, recent_bar_reader, **kwargs):
        """Observe information/account chronology and submit only on the first decision."""
        bars = recent_bar_reader.read(RecentBarRequest(symbol, "stocks", self.timeframe, decision_ts, 1))
        self.observations.append((decision_ts, portfolio.cash_balance,
                                  sum(p.qty for p in portfolio.positions.values()), bars[0].close))
        return [{"symbol": symbol, "side": "buy", "qty": 1, "order_type": "market"}] if len(self.observations) == 1 else []


def open_capture(*, hourly=False):
    """Retain distinct opens and completed closes so wrong price selection is detectable."""
    original = capture()
    step = timedelta(hours=1) if hourly else timedelta(minutes=1)
    timeframe = "1Hour" if hourly else "1Min"
    rows = tuple(replace(original.bars[0], timeframe=timeframe, ts=original.start + i * step,
                         open=100 + 10*i, high=105 + 10*i, low=99 + 10*i, close=105 + 10*i)
                 for i in range(5))
    return replace(original, timeframe=timeframe, bars=rows, end=rows[-1].ts)


def run_open_case(store, policy, *, snapshot=None, max_runs=None, end_offset=4):
    """Execute the public delayed-open contract over independently chosen observations."""
    snapshot = snapshot or open_capture()
    step = snapshot.bars[1].ts - snapshot.bars[0].ts
    strategy = BuyOnce(snapshot.timeframe)
    config = build_config({"market_data": {"asset_class": "stocks", "symbols": ["SPY"]}})
    result = BacktestRunner(config, BacktestSpec(snapshot.start + step,
        snapshot.start + end_offset * step, snapshot.timeframe, max_runs=max_runs),
        strategy=strategy, risk_manager=NoOpRiskManager(), event_store=store,
        data_snapshot=snapshot, execution_policy=policy, initial_cash=1000).run()
    return result, strategy, snapshot


@pytest.mark.parametrize("policy,hourly,target_index", [
    (RecordedOpenPolicy("full_minute_delay"), False, 2),
    (RecordedOpenPolicy("full_minute_delay", 2), False, 3),
    (RecordedOpenPolicy("intervening_hour_delay"), True, 2),
    (RecordedOpenPolicy("optimistic_next_open", 0), False, 1),
])
def test_declared_delay_changes_real_price_without_early_account_mutation(tmp_path, policy, hourly, target_index):
    """Recorded opens, fill times and account cash agree independently of decision closes."""
    store = DuckDBEventStore(str(tmp_path / "opens.duckdb"))
    try:
        result, strategy, snapshot = run_open_case(store, policy, snapshot=open_capture(hourly=hourly))
        expected = snapshot.bars[target_index]
        fill = store.connection().execute("SELECT fill_ts, raw_fill_price, fill_price FROM fill_events").fetchall()
        assert [(ts.replace(tzinfo=timezone.utc), raw, price) for ts, raw, price in fill] == [(expected.ts, expected.open, expected.open)]
        assert strategy.observations[0][1:] == (1000, 0, 105)
        for at, cash, qty, _ in strategy.observations:
            if at < expected.ts:
                assert (cash, qty) == (1000, 0)
            elif at > expected.ts:
                assert (cash, qty) == (1000 - expected.open, 1)
        bars = snapshot.replay_bars(symbols=["SPY"], timeframe=snapshot.timeframe,
                                    start=snapshot.start, end=snapshot.end)
        reference = RecordedOpenIndex(bars).select(symbol="SPY", decision_at=strategy.observations[0][0], policy=policy)
        assert (reference.timestamp, reference.price, reference.reason) == (expected.ts, expected.open, None)
        assert result.review_scope.execution_policy == policy.to_dict()
        assert Portfolio.from_event_store(store).cash_balance == 1000 - expected.open
        assert result.benchmark_curve
        assert result.benchmark_performance.start_equity == pytest.approx(result.benchmark_curve[0].equity)
        assert result.benchmark_performance.end_equity == pytest.approx(result.benchmark_curve[-1].equity)
        assert result.benchmark_performance.total_return is not None
    finally:
        store.close()


@pytest.mark.parametrize("unusable", ["missing", "zero_volume", "zero_trades"])
def test_unusable_exact_open_is_rejected_without_later_or_stale_substitution(tmp_path, unusable):
    """Available earlier/later prices cannot rescue an excluded scheduled execution."""
    snapshot = open_capture()
    rows = list(snapshot.bars)
    if unusable == "missing":
        rows.pop(2)
    else:
        rows[2] = replace(rows[2], **({"volume": 0} if unusable == "zero_volume" else {"trade_count": 0}))
    snapshot = replace(snapshot, bars=tuple(rows))
    store = DuckDBEventStore(str(tmp_path / "excluded.duckdb"))
    try:
        result, _, _ = run_open_case(store, RecordedOpenPolicy("full_minute_delay"), snapshot=snapshot)
        assert store.connection().execute("SELECT COUNT(*) FROM fill_events").fetchone()[0] == 0
        reason = store.connection().execute("SELECT rejection_reason FROM order_events WHERE status='rejected'").fetchone()[0]
        assert reason == ("missing_exact_recorded_open" if unusable == "missing" else "zero_or_unknown_activity")
        assert all(point.equity == 1000 for point in result.equity_curve)
    finally:
        store.close()


def test_replay_cutoff_cancels_pending_order_and_never_consumes_its_future_open(tmp_path):
    """An early stop leaves cash unchanged and publishes a terminal cancellation."""
    store = DuckDBEventStore(str(tmp_path / "stop.duckdb"))
    try:
        result, _, _ = run_open_case(store, RecordedOpenPolicy("full_minute_delay"), max_runs=1)
        assert result.total_runs == 1
        assert store.connection().execute("SELECT COUNT(*) FROM fill_events").fetchone()[0] == 0
        assert store.connection().execute("SELECT rejection_reason FROM order_events WHERE status='canceled'").fetchone()[0] == "replay_boundary"
        assert Portfolio.from_event_store(store).cash_balance == 1000
    finally:
        store.close()


def test_execution_at_final_open_does_not_use_that_intervals_unfinished_close(tmp_path):
    """An order filled at the replay end is valued at its recorded open, not its future close."""
    snapshot = open_capture()
    store = DuckDBEventStore(str(tmp_path / "final-open.duckdb"))
    try:
        result, _, _ = run_open_case(store, RecordedOpenPolicy("full_minute_delay"),
                                     snapshot=snapshot, end_offset=2)
        assert result.positions[0].last_price == 120
        assert result.equity_curve[-1].equity == 1000
        assert result.positions[0].last_ts == snapshot.bars[2].ts
    finally:
        store.close()


def test_failed_fill_account_publication_rolls_back_execution_and_preserves_cash(tmp_path, monkeypatch):
    """A failure after terminal/fill/holding writes cannot commit a half-filled account."""
    store = DuckDBEventStore(str(tmp_path / "rollback.duckdb"))
    record = store.record_event

    def fail_account_header(event_type, payload):
        if event_type == "portfolio_snapshots" and payload["position_count"] > 0:
            raise RuntimeError("injected complete account failure")
        record(event_type, payload)

    monkeypatch.setattr(store, "record_event", fail_account_header)
    try:
        with pytest.raises(RuntimeError, match="injected complete account"):
            run_open_case(store, RecordedOpenPolicy("full_minute_delay"))
        assert store.connection().execute("SELECT COUNT(*) FROM fill_events").fetchone()[0] == 0
        assert store.connection().execute("SELECT COUNT(*) FROM order_events WHERE status='filled'").fetchone()[0] == 0
        account = Portfolio.from_event_store(store)
        assert (account.cash_balance, account.positions) == (1000, {})
    finally:
        store.close()


def test_pending_order_is_cancelled_when_a_corporate_action_changes_its_share_basis(tmp_path):
    """A pending pre-split share intent cannot silently fill in post-split units."""
    from trader.market_data.equity.corporate_actions import CorporateActionEvidence, EquityCorporateAction
    from trader.portfolio import EquityAccountActions

    snapshot = open_capture()
    start = snapshot.start
    action = EquityCorporateAction("split", "security-1", "split", start + timedelta(minutes=2), 2, start)
    evidence = CorporateActionEvidence("fixture", "1", start + timedelta(days=1), start,
        snapshot.end + timedelta(minutes=1), ("security-1",), True, (action,))
    policy = EquityAccountActions.for_snapshot(snapshot, evidence, distribution_cash_timing="effective_at")
    store = DuckDBEventStore(str(tmp_path / "split-pending.duckdb"))
    try:
        config = build_config({"market_data": {"asset_class": "stocks", "symbols": ["SPY"]}})
        BacktestRunner(config, BacktestSpec(start + timedelta(minutes=1), snapshot.end, "1Min"),
            strategy=BuyOnce(), risk_manager=NoOpRiskManager(), event_store=store,
            data_snapshot=snapshot, account_actions=policy,
            execution_policy=RecordedOpenPolicy("full_minute_delay", 2), initial_cash=1000).run()
        assert store.connection().execute("SELECT COUNT(*) FROM fill_events").fetchone()[0] == 0
        assert store.connection().execute("SELECT rejection_reason FROM order_events WHERE status='canceled'").fetchone()[0] == "corporate_action_discontinuity"
    finally:
        store.close()


def test_timestamp_only_latency_is_not_a_supported_backtest_delay(tmp_path):
    """Reject the obsolete delayed-timestamp model before any replay writes."""
    from trader.backtest import BacktestAssumptions

    snapshot = open_capture()
    store = DuckDBEventStore(str(tmp_path / "obsolete-delay.duckdb"))
    try:
        with pytest.raises(ValueError, match="recorded-open delay"):
            BacktestRunner(build_config({}), BacktestSpec(snapshot.start, snapshot.end, "1Min"),
                strategy=BuyOnce(), risk_manager=NoOpRiskManager(), event_store=store,
                assumptions=BacktestAssumptions(latency_ms=1000))
        assert store.connection().execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 0
    finally:
        store.close()


def test_costs_are_charged_against_the_delayed_open(tmp_path):
    """Independently reconcile slippage and fee cash from the chosen 120 raw open."""
    from trader.backtest import BacktestAssumptions, FeeAssumptions, SlippageAssumptions

    snapshot = open_capture()
    store = DuckDBEventStore(str(tmp_path / "costed-open.duckdb"))
    try:
        config = build_config({"market_data": {"asset_class": "stocks", "symbols": ["SPY"]}})
        result = BacktestRunner(config, BacktestSpec(snapshot.start + timedelta(minutes=1),
            snapshot.start + timedelta(minutes=2), "1Min"), strategy=BuyOnce(),
            risk_manager=NoOpRiskManager(), event_store=store, data_snapshot=snapshot,
            execution_policy=RecordedOpenPolicy("full_minute_delay"), initial_cash=1000,
            assumptions=BacktestAssumptions(fees=FeeAssumptions(fixed_per_order=2, bps=10),
                                            slippage=SlippageAssumptions(bps=100))).run()
        raw, price, fee = store.connection().execute(
            "SELECT raw_fill_price, fill_price, fee_amount FROM fill_events").fetchone()
        assert raw == 120
        assert price == pytest.approx(121.2)
        assert fee == pytest.approx(2.1212)
        assert Portfolio.from_event_store(store).cash_balance == pytest.approx(876.6788)
        assert result.equity_curve[-1].equity == pytest.approx(996.6788)
    finally:
        store.close()
