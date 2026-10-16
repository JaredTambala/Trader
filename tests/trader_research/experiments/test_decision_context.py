"""Closed custom strategy inputs and fresh-run state.

Subject: Host-to-research decision boundary.
Level: Component tests with real materialization, replay readers and adapter.
Collaborators: Real immutable values; explicit user strategy and recording store.
Guarantees: No raw store/full reader, immutable account, cutoff and scope checks,
state isolation, and candidate orders through the host strategy interface.
Non-goals: Hostile Python sandboxing or scientific validity of E1.
"""

from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

import pytest

from trader.backtest.recent_bars import InMemoryRecentBarReader
from trader.event_store import NoOpEventStore
from trader.market_data import RecentBarRequest
from trader.portfolio import Portfolio, PortfolioState, Position
from trader.signals import Bar
from trader.strategies import DecisionResult, DecisionStrategy, materialize_decision_context
from trader_research.experiments.implementations.strategy_adapter import (
    ResearchStrategyAdapter,
)

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _reader():
    bars = [
        Bar(NOW + timedelta(minutes=i), 10, 10, 10, 10, 1, None, None)
        for i in (-2, -1, 0, 1)
    ]
    return InMemoryRecentBarReader(
        bars_by_symbol={"SPY": bars}, asset_class="stocks", timeframe="1Min"
    )


def _context():
    return materialize_decision_context(
        decision_ts=NOW,
        symbols=["SPY"],
        asset_class="stocks",
        timeframe="1Min",
        lookback=2,
        reader=_reader(),
        account=PortfolioState({"SPY": Position("SPY", 3, 10)}, 100),
    )


def test_context_detaches_account_and_contains_only_completed_windows():
    """The user sees immutable values and cannot navigate to the full replay reader."""
    context = _context()
    assert [bar.ts for bar in context.windows["SPY"]] == [
        NOW - timedelta(minutes=1),
        NOW - timedelta(minutes=2),
    ]
    assert not hasattr(context, "event_store") and not hasattr(context, "reader")
    with pytest.raises(TypeError):
        context.account.positions["SPY"] = Position("SPY", 999, 10)
    with pytest.raises(FrozenInstanceError):
        context.account.cash_balance = 999
    with pytest.raises(TypeError):
        context.windows["SPY"] = ()


@pytest.mark.parametrize(
    "symbol,cutoff,limit",
    [("QQQ", NOW, 1), ("SPY", NOW + timedelta(seconds=1), 1), ("SPY", NOW, 3)],
)
def test_context_rejects_scope_clock_and_window_expansion(symbol, cutoff, limit):
    """Read requests cannot expand any declared input dimension."""
    with pytest.raises(ValueError):
        _context().read(RecentBarRequest(symbol, "stocks", "1Min", cutoff, limit))


class StatefulIdea(DecisionStrategy):
    """Generate increasing quantities to expose accidental instance reuse."""

    strategy_id = "custom-stateful"
    required_lookback = 2

    def __init__(self):
        self.calls = 0

    def decide(self, context):
        self.calls += 1
        assert context.account.cash_balance == 100
        return DecisionResult(orders=[
            {
                "symbol": context.symbols[0],
                "side": "buy",
                "qty": self.calls,
                "order_type": "market",
            }
        ])


def test_fresh_strategy_instances_isolate_trials_and_reuse_is_rejected():
    """Within-run state is deliberate; another run must construct and replay afresh."""

    def adapter():
        return ResearchStrategyAdapter(
            StatefulIdea(), symbols=["SPY"], asset_class="stocks", timeframe="1Min"
        )

    def run(strategy, run_id):
        return strategy.generate_orders_with_recent_bar_reader(
            run_id=run_id,
            cycle_id="cycle",
            decision_ts=NOW,
            event_store=NoOpEventStore(),
            portfolio=Portfolio.empty(cash_balance=100),
            recent_bar_reader=_reader(),
        )

    first = adapter()
    assert run(first, "a")[0]["qty"] == 1
    assert run(first, "a")[0]["qty"] == 2
    assert run(adapter(), "b")[0]["qty"] == 1
    with pytest.raises(ValueError, match="cannot cross runs"):
        run(first, "b")


def test_host_rejects_unmatured_training_labels_before_callback():
    """A supplied training outcome must be available at the actual decision."""
    from trader.strategies import TrainingLabel

    for offset in (-1, 0, 1):

        def build():
            return materialize_decision_context(
                decision_ts=NOW,
                symbols=["SPY"],
                asset_class="stocks",
                timeframe="1Min",
                lookback=2,
                reader=_reader(),
                training_labels=[
                    TrainingLabel("label", NOW + timedelta(seconds=offset), 0.2)
                ],
            )

        if offset > 0:
            with pytest.raises(ValueError, match="training label exceeds"):
                build()
        else:
            assert build().training_labels[0].value == 0.2


def test_single_symbol_scope_is_applied_before_custom_decision():
    """A per-symbol call cannot observe or generate decisions for unrelated symbols."""

    class ScopeIdea(DecisionStrategy):
        strategy_id = "scope"

        def decide(self, context):
            assert context.symbols == ("SPY",)
            return DecisionResult()

    strategy = ResearchStrategyAdapter(
        ScopeIdea(), symbols=["SPY", "QQQ"], asset_class="stocks", timeframe="1Min"
    )
    assert (
        strategy.generate_orders_for_symbol(
            "spy",
            run_id="a",
            cycle_id="c",
            decision_ts=NOW,
            event_store=NoOpEventStore(),
            portfolio=Portfolio.empty(),
        )
        == ()
    )


def test_faulty_host_reader_cannot_publish_future_bars():
    """Validate materialized availability, not merely the requested cutoff."""

    class FutureReader:
        def read(self, request):
            return _reader().read(
                RecentBarRequest("SPY", "stocks", "1Min", NOW + timedelta(days=1), 1)
            )

    with pytest.raises(ValueError, match="outside the bounded decision"):
        materialize_decision_context(
            decision_ts=NOW,
            symbols=["SPY"],
            asset_class="stocks",
            timeframe="1Min",
            lookback=1,
            reader=FutureReader(),
        )


def test_admission_rejects_custom_raw_store_strategy_contract():
    """Custom authors cannot regain a raw EventStore by selecting the host interface."""
    from trader_research.experiments.implementations import register_strategy_implementation, validate_strategy_implementation
    from trader_research.foundation import InMemoryResearchArtifactStore
    source = '''from trader.strategies import Strategy
class RawStrategy(Strategy):
    strategy_id = "raw"
    def generate_orders(self, **kwargs):
        return ()
def build_strategy():
    return RawStrategy()
'''
    store = InMemoryResearchArtifactStore()
    registered = register_strategy_implementation(name='raw', version='1', source_code=source,
        factory_name='build_strategy', artifact_store=store)
    report = validate_strategy_implementation(
        implementation_version_id=registered.data['implementation_version']['implementation_version_id'], artifact_store=store)
    assert not report.ok
    assert 'raw Strategy callbacks are host-only' in report.errors[0]['message']
