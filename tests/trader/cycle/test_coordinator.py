"""Run-owned cycle resource and asynchronous cleanup contracts.

Subject: Deterministic coordinator lifetime and complete custom strategy gather.
Level: Unit and in-process integration.
Collaborators: Real asyncio loops, production cycle, DuckDB and deterministic broker.
Guarantees: Reused loops inherit current context, keep one owner, close generators
and pending compute, preserve failures, and cache only immutable run setup.
Non-goals: PostgreSQL durability, external broker behavior or throughput qualification.
"""

import asyncio
from contextvars import ContextVar
from dataclasses import replace
import inspect
from threading import Thread, get_ident

import pytest
from tests.support.duckdb_store import DuckDBEventStore

from trader.cycle import CycleCoordinator
from tests.support.runtime_harness import ExecutionHarness
from trader_standard.risk import NoOpRiskManager
from tests.trader.cycle.factories import build_cycle_config
from tests.trader.cycle.test_gathered_admission import Proposal, execute, order


def test_loop_reused_with_current_context_and_closed_at_run_boundary():
    """Each decision sees current correlation context while the run reuses one loop."""
    marker = ContextVar('coordinator-test', default='missing')
    async def inspect_context():
        return asyncio.get_running_loop(), marker.get(), get_ident()
    with CycleCoordinator() as coordinator:
        marker.set('first')
        first = coordinator.run(inspect_context())
        marker.set('second')
        second = coordinator.run(inspect_context())
        assert first[0] is second[0]
        assert first[1:] == ('first', get_ident()) and second[1:] == ('second', get_ident())
    assert first[0].is_closed()


def test_stable_setup_is_reused_but_another_binding_is_rejected():
    """Symbol subsets vary without rebuilding descriptors; other run bindings fail explicitly."""
    class CountingManager(NoOpRiskManager):
        calls = 0
        def components(self):
            self.calls += 1
            return super().components()
    config = build_cycle_config('unused')
    strategy, manager = Proposal([]), CountingManager()
    with CycleCoordinator() as coordinator:
        first = coordinator.prepare(strategy, manager, config, 'backtest')
        assert coordinator.prepare(strategy, manager, replace(config, market_data_symbols=('MSFT',)), 'backtest') is first
        assert manager.calls == 1
        for changed_strategy, changed_manager, changed_config in (
            (Proposal([]), manager, config), (strategy, NoOpRiskManager(), config),
            (strategy, manager, replace(config, broker_type='internal')),
        ):
            with pytest.raises(ValueError, match='stable'):
                coordinator.prepare(changed_strategy, changed_manager, changed_config, 'backtest')


@pytest.mark.parametrize('failure', [ValueError('compute failed'), asyncio.CancelledError('cancelled')])
def test_failure_cancels_child_compute_and_preserves_original(failure):
    """Failed or cancelled gathered work leaves no child running in the reused loop."""
    closed = []
    async def child():
        try:
            await asyncio.Event().wait()
        finally:
            closed.append(True)
    async def operation():
        asyncio.create_task(child())
        await asyncio.sleep(0)
        raise failure
    with CycleCoordinator() as coordinator:
        with pytest.raises(type(failure)) as caught:
            coordinator.run(operation())
        assert caught.value is failure and closed == [True]
        async def remaining():
            return len(asyncio.all_tasks())
        assert coordinator.run(remaining()) == 1


def test_rejected_nested_foreign_and_closed_calls_close_input_coroutines():
    """Unsupported use fails before work and does not emit unawaited coroutine leaks."""
    async def unused():
        raise AssertionError('must not execute')
    with CycleCoordinator() as coordinator:
        async def nested():
            operation = unused()
            with pytest.raises(RuntimeError, match='active event loop'):
                coordinator.run(operation)
            assert inspect.getcoroutinestate(operation) == inspect.CORO_CLOSED
        coordinator.run(nested())
        failures = []
        def foreign():
            operation = unused()
            try:
                coordinator.run(operation)
            except RuntimeError as exc:
                failures.append(str(exc))
            assert inspect.getcoroutinestate(operation) == inspect.CORO_CLOSED
        thread = Thread(target=foreign)
        thread.start()
        thread.join()
        assert failures == ['Cycle coordinator must run on its owning account thread']
    operation = unused()
    with pytest.raises(RuntimeError, match='closed'):
        coordinator.run(operation)
    assert inspect.getcoroutinestate(operation) == inspect.CORO_CLOSED


@pytest.mark.parametrize('failure', [ValueError('custom failure'), asyncio.CancelledError('custom cancellation')])
def test_custom_generator_failure_closes_before_any_submission(store, failure):
    """An async strategy yielding then failing never publishes a partial proposal or success."""
    class Custom(ExecutionHarness):
        strategy_id = 'custom'
        decision_scope = 'universe_snapshot'
        closed = False
        def generate_orders(self, **kwargs):
            raise AssertionError('custom async capability must be preserved')
        async def order_stream_with_recent_bar_reader(self, **kwargs):
            try:
                yield order('first')
                await asyncio.sleep(0)
                raise failure
            finally:
                self.closed = True
    strategy = Custom()
    with pytest.raises(type(failure)):
        execute(store, [order('first')], strategy=strategy)
    assert strategy.closed
    assert store.connection().execute('SELECT COUNT(*) FROM order_events').fetchone()[0] == 0
    assert store.connection().execute("SELECT status FROM run_events WHERE status != 'started'").fetchall() == [('failed',)]


def test_custom_async_gather_precedes_single_owner_broker_calls(store):
    """All custom async signals finish before ordered risk/execution on the caller thread."""
    from trader.broker import InternalPaperBroker
    sequence = []
    class Custom(Proposal):
        async def order_stream_with_recent_bar_reader(self, **kwargs):
            for key in ('first', 'second'):
                await asyncio.sleep(0)
                sequence.append('computed:' + key)
                yield order(key, qty=1)
    class Broker(InternalPaperBroker):
        def submit_orders(self, orders):
            assert get_ident() == owner_thread
            sequence.extend('broker:' + item['client_order_id'] for item in orders)
            return super().submit_orders(orders)
    owner_thread = get_ident()
    execute(store, [order('first', qty=1), order('second', qty=1)], strategy=Custom([]),
            broker=Broker(sleep_on_fill_delay=False))
    assert sequence == ['computed:first', 'computed:second', 'broker:first', 'broker:second']


def test_cached_composition_detaches_nested_descriptor_parameters():
    """Later caller mutation cannot change the content associated with the cached fingerprint."""
    from trader.risk.evidence import RiskManagerDescriptor
    parameters = {'windows': [1, 2]}
    class Manager(NoOpRiskManager):
        def risk_descriptor(self):
            return RiskManagerDescriptor('id', 'test', '1', parameters)
    with CycleCoordinator() as coordinator:
        prepared = coordinator.prepare(Proposal([]), Manager(), build_cycle_config('unused'), 'backtest')
        parameters['windows'].append(3)
        assert prepared.risk_composition.managers[0].parameters['windows'] == (1, 2)
        with pytest.raises(TypeError):
            prepared.risk_composition.managers[0].parameters['new'] = True


@pytest.fixture
def store(tmp_path):
    """Own a disposable SQL evidence store for one cleanup contract."""
    value = DuckDBEventStore(str(tmp_path / "coordinator.duckdb"))
    yield value
    value.close()


@pytest.mark.parametrize('source_fails', [False, True])
def test_plain_async_iterator_close_preserves_original_failure(source_fails):
    """Close errors propagate after success but never mask the original iterator failure."""
    from trader.cycle.coordinator import closing_stream
    original = ValueError('source failed')
    cleanup = RuntimeError('close failed')
    class Iterator:
        closed = False
        def __aiter__(self):
            return self
        async def __anext__(self):
            if source_fails:
                raise original
            raise StopAsyncIteration
        async def aclose(self):
            self.closed = True
            raise cleanup
    iterator = Iterator()
    async def consume():
        async with closing_stream(iterator) as stream:
            async for _ in stream:
                pass
    expected = original if source_fails else cleanup
    with CycleCoordinator() as coordinator, pytest.raises(type(expected)) as caught:
        coordinator.run(consume())
    assert caught.value is expected and iterator.closed
