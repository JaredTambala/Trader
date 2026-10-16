"""Independent decimal ledger inspection and known-answer replay composition.

This test support reads actual journals but imports no portfolio arithmetic,
valuation or recovery helper. Hand calculations live in the adjacent fixture.
The replay functions compose existing canonical runner examples; this is not
an alternate strategy executor or a source of product research artifacts.
"""

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
import hashlib
import json
from pathlib import Path

from trader.backtest import BacktestRunner, TerminalPositionPolicy
from trader.portfolio.targets import TargetContribution, ExposureInputs
from trader_standard.risk import NoOpRiskManager
from trader_standard.strategies import TargetRebalanceStrategy
from tests.trader.backtest.test_complete_baskets import run_basket_case
from tests.trader.backtest.test_funded_terminal_policy import run_funded_case
from tests.trader.backtest.test_matched_accounts import matched_fixture
from tests.trader.backtest.test_short_account_execution import run_short_case
from tests.trader.portfolio.test_account_corporate_actions import run_action_case
from tests.trader.portfolio.test_cash_financing import run_idle_financing_case

ORACLES = json.loads((Path(__file__).parent/"fixtures/account_oracles.json").read_text())["cases"]


def _decimal(value):
    return Decimal(str(value))


def _close(actual, expected):
    if abs(_decimal(actual)-_decimal(expected)) > Decimal("0.00000001"):
        raise AssertionError(f"Independent ledger mismatch: {actual} != {expected}")


def run_oracle_case(store, name):
    """Compose the actual public replay for a named independent account calculation."""
    if name in {"long_actions", "short_actions"}:
        result, _, _ = run_action_case(store, short=name == "short_actions", run_id=None)
        return result
    if name in {"short_loan", "borrow_reject"}:
        return run_short_case(store, terminal=True, available=0 if name == "borrow_reject" else 100)
    if name in {"shared_names", "missing_leg", "gap_reject"}:
        def transform(snapshot):
            cutoff = snapshot.start+timedelta(minutes=2)
            rows = []
            for row in snapshot.bars:
                if name == "missing_leg" and row.symbol == "B" and row.ts >= cutoff:
                    continue
                if name == "gap_reject" and row.symbol == "A" and row.ts >= cutoff:
                    row = replace(row, open=200, high=200, low=200, close=200)
                rows.append(row)
            return replace(snapshot, bars=tuple(rows))
        return run_basket_case(store, transform=transform)
    if name == "funded_liquidation":
        return run_funded_case(store)
    if name in {"cash_interest", "debit_financing"}:
        return run_idle_financing_case(store, borrowed=name == "debit_financing")[0]
    if name == "rebalance":
        setup, _ = matched_fixture()
        snapshot = replace(setup.snapshot, bars=tuple(replace(r, open=100, high=100, low=100, close=100)
                                                      for r in setup.snapshot.bars))
        def exposure(context):
            return ExposureInputs(context.decision_at, context.decision_at, "oracle:exposures",
                                  {"SPY": 100}, {"SPY": "tech"}, {"SPY": 1})
        def producer(context):
            minute = int((context.decision_at-setup.spec.start).total_seconds()/60)
            return (TargetContribution("fixture", "fixture-spy", [2, 3, 1, 1][minute]),)
        strategy = TargetRebalanceStrategy(provider_id="independent-rebalance-fixture", securities={"fixture-spy": "SPY"},
            producer=producer, mandate=setup.mandate, exposure_provider=exposure)
        return BacktestRunner(setup.config, setup.spec, strategy=strategy, risk_manager=NoOpRiskManager(),
            event_store=store, data_snapshot=snapshot, initial_cash=1000, assumptions=setup.assumptions,
            execution_policy=setup.execution_policy, terminal_position_policy=TerminalPositionPolicy("retain", "fail"),
            cash_financing=setup.financing, rebalance_execution_policy="complete_basket").run()
    raise ValueError("Unknown independent account fixture")


def reconcile_account(connection, *, run_id, name):
    """Reconstruct signed shares/cash from journals and check independent hand answers.

    SQL reads are scoped to the run. Decimal arithmetic derives fill cash, split
    shares and dividend obligations rather than trusting reported deltas. Final
    complete snapshot membership and balances are checked without Portfolio's
    reader. Loan/interest amounts additionally face independent fixture totals.
    """
    oracle = ORACLES[name]
    cash = _decimal(oracle["initial_cash"])
    positions = {symbol: _decimal(qty) for symbol, qty in oracle["initial_positions"].items()}
    orders = {}
    for identity, symbol, side in connection.execute(
            "SELECT DISTINCT client_order_id,symbol,side FROM order_events WHERE run_id=%s", [run_id]).fetchall():
        if identity in orders and orders[identity] != (symbol, side):
            raise AssertionError("Conflicting order identity in independent audit")
        orders[identity] = (symbol, side)
    events, fills = [], []
    for at, identity, qty, price, fee in connection.execute(
            "SELECT fill_ts,client_order_id,fill_qty,fill_price,fee_amount FROM fill_events WHERE run_id=%s "
            "ORDER BY fill_ts,client_order_id", [run_id]).fetchall():
        symbol, side = orders[identity]
        event = {"kind": "fill", "timestamp": at.isoformat(), "symbol": symbol, "side": side, "qty": qty, "price": price, "fee": fee}
        events.append((at, 3, event))
        fills.append(event)
    for at, symbol, kind, value, delta in connection.execute(
            "SELECT effective_at,symbol,kind,value,cash_delta FROM account_action_events WHERE run_id=%s "
            "ORDER BY effective_at,action_id", [run_id]).fetchall():
        events.append((at, 1 if kind == "split" else 2,
                       {"kind": kind, "symbol": symbol, "value": value, "reported_delta": delta}))
    interest = sum((_decimal(row[0]) for row in connection.execute(
        "SELECT amount FROM cash_accrual_events WHERE run_id=%s", [run_id]).fetchall()), Decimal(0))
    borrow = sum((_decimal(row[0]) for row in connection.execute(
        "SELECT borrow_fee FROM borrow_charge_events WHERE run_id=%s", [run_id]).fetchall()), Decimal(0))
    fees, distributions = Decimal(0), Decimal(0)
    for _, _, event in sorted(events, key=lambda e: (e[0], e[1], e[2]["symbol"])):
        symbol = event["symbol"]
        qty = positions.get(symbol, Decimal(0))
        if event["kind"] == "split":
            positions[symbol] = qty*_decimal(event["value"])
            _close(event["reported_delta"], 0)
        elif event["kind"] == "cash_dividend":
            delta = qty*_decimal(event["value"])
            distributions += delta
            cash += delta
            _close(delta, event["reported_delta"])
        elif event["kind"] == "fill":
            signed = _decimal(event["qty"])*(1 if event["side"] == "buy" else -1)
            positions[symbol] = qty+signed
            cash -= signed*_decimal(event["price"])+_decimal(event["fee"])
            fees += _decimal(event["fee"])
    cash += interest-borrow
    positions = {symbol: float(qty) for symbol, qty in positions.items() if qty}
    identity, observed_cash, count = connection.execute(
        "SELECT snapshot_id,cash_balance,position_count FROM portfolio_snapshots WHERE run_id=%s "
        "ORDER BY asof_ts DESC,snapshot_sequence DESC LIMIT 1", [run_id]).fetchone()
    observed = connection.execute("SELECT symbol,qty FROM position_snapshots WHERE snapshot_id=%s AND symbol IS NOT NULL",
                                  [identity]).fetchall()
    assert count == len(observed)
    assert {s: q for s, q in observed if q} == positions == oracle["positions"]
    _close(cash, observed_cash)
    expected_cash = _decimal(oracle["cash"]) if "cash" in oracle else (
        _decimal(oracle["principal"])*_decimal(oracle["annual_factor"])**(_decimal(oracle["days"])/Decimal(365)))
    _close(cash, expected_cash)
    _close(fees, oracle["fees"])
    _close(borrow, oracle["borrow_fees"])
    _close(distributions, oracle["distributions"])
    assert len(fills) == oracle["fills"]
    marks = {symbol: 100 for symbol in positions}
    nav = cash+sum((_decimal(qty)*marks[symbol] for symbol, qty in positions.items()), Decimal(0))
    expected_nav = oracle.get("nav", expected_cash+sum(_decimal(qty)*100 for qty in oracle["positions"].values()))
    _close(nav, expected_nav)
    economics = {"case": name, "cash": float(cash), "positions": positions, "nav": float(nav),
                 "fees": float(fees), "borrow_fees": float(borrow), "distributions": float(distributions),
                 "interest": float(interest), "fills": sorted(fills, key=lambda f: (f["timestamp"], f["symbol"], f["side"])), "calculation": oracle["calculation"]}
    stable = {**economics, "cash": round(float(cash), 8), "nav": round(float(nav), 8),
              "borrow_fees": round(float(borrow), 8), "interest": round(float(interest), 8)}
    digest = hashlib.sha256(json.dumps(stable, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"run_id": run_id, "economics": economics, "economic_digest": digest}
