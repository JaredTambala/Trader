"""Gross executable holding outcomes using the simulator's price/action rules."""

from collections.abc import Sequence
from datetime import datetime
import math

from trader.backtest.execution.policy import RecordedOpenIndex, RecordedOpenPolicy
from trader.market_data.availability import completed_bar
from trader.market_data.equity.corporate_actions import CorporateActionEvidence
from trader.market_data.equity.sessions import ExchangeCalendar, NEW_YORK
from trader.market_data.equity.snapshots import EquitySnapshot
from trader.portfolio.corporate_actions import EquityAccountActions, apply_equity_account_action
from trader.portfolio.models import PortfolioState, Position
from trader.signals import Bar

from trader_research.foundation import ExecutableLabelRequest


def build_executable_label_series(*, snapshot: EquitySnapshot, calendar: ExchangeCalendar,
                                  actions: CorporateActionEvidence, requests: Sequence[ExecutableLabelRequest],
                                  execution_policy: RecordedOpenPolicy,
                                  normal_sessions_only: bool) -> dict[str, object]:
    """Derive exact-open gross labels; retain missing/closed/zero-activity exclusions.

    This is a hypothetical one-share long holding, with effective-time cash
    distributions and no reinvestment, fees or financing. It is not account P&L
    or proof that a strategy submitted orders. Calendar and action evidence are
    explicit; their completeness is never inferred from available price rows.
    """
    if not isinstance(normal_sessions_only, bool):
        raise ValueError("Normal-session eligibility must be explicit")
    requests = tuple(sorted(requests, key=lambda r: r.label_key))
    if not requests or len({r.label_key for r in requests}) != len(requests):
        raise ValueError("Executable labels require nonempty unique request keys")
    account_actions = EquityAccountActions.for_snapshot(snapshot, actions, distribution_cash_timing="effective_at")
    symbols = dict(account_actions.security_symbols)
    if any(r.security_id not in symbols for r in requests):
        raise ValueError("Label security is outside the retained source")
    bars: dict[str, list[Bar]] = {symbol: [] for symbol in symbols.values()}
    for bar in snapshot.bars:
        bars[bar.symbol].append(completed_bar(
            Bar(bar.ts, bar.open, bar.high, bar.low, bar.close, bar.volume, bar.vwap, bar.trade_count),
            snapshot.timeframe, convention=snapshot.source.timestamp_convention))
    index = RecordedOpenIndex(bars)
    observations = []
    for request in requests:
        entry_at = execution_policy.target_at(request.decision_at)
        if entry_at >= request.exit_at:
            raise ValueError("Execution delay leaves no positive holding horizon")
        relevant = account_actions.in_window(entry_at, request.exit_at)
        relevant = tuple(a for a in relevant if a.security_id == request.security_id and a.effective_at > entry_at)
        symbol = symbols[request.security_id]
        entry = index.select(symbol=symbol, decision_at=request.decision_at, policy=execution_policy)
        exit_ref = index.at(symbol=symbol, timestamp=request.exit_at)
        reasons = []
        for name, stamp in (("decision", request.decision_at), ("entry", entry_at), ("exit", request.exit_at)):
            reason = _session_reason(calendar, stamp, normal_sessions_only)
            if reason:
                reasons.append(f"{name}:{reason}")
        for name, reference in (("entry", entry), ("exit", exit_ref)):
            if reference.reason:
                reasons.append(f"{name}:{reference.reason}")
        row: dict[str, object] = {**request.to_dict(), "symbol": symbol, "planned_entry_at": entry_at.isoformat(),
               "entry_at": None, "entry_price": None, "exit_price": None,
               "actual_exit_at": None, "horizon_seconds": None, "available_at": None,
               "gross_return": None, "terminal_shares": None, "cash_distributions": None,
               "applied_action_ids": [], "eligible": not reasons, "exclusions": reasons}
        if not reasons:
            if (entry.price is None or exit_ref.price is None
                    or entry.eligibility_available_at is None or exit_ref.eligibility_available_at is None):
                raise ValueError("An eligible recorded open requires a price and availability time")
            state = PortfolioState({symbol: Position(symbol, 1.0, entry.price)}, 0.0)
            for action in relevant:
                state = apply_equity_account_action(state, symbol=symbol, action=action)
            shares = state.positions[symbol].qty
            available = max(entry.eligibility_available_at, exit_ref.eligibility_available_at)
            gross_return = (shares*exit_ref.price+state.cash_balance)/entry.price-1.0
            if not math.isfinite(gross_return):
                raise ValueError("Executable label return is not finite")
            row.update(entry_at=entry_at.isoformat(), actual_exit_at=request.exit_at.isoformat(),
                       entry_price=entry.price, exit_price=exit_ref.price,
                       horizon_seconds=(request.exit_at-entry_at).total_seconds(),
                       available_at=available.isoformat(), terminal_shares=shares,
                       cash_distributions=state.cash_balance, applied_action_ids=[a.action_id for a in relevant],
                       gross_return=gross_return)
        observations.append(row)
    return {"schema_version": 1, "label_kind": "executable_gross_holding_return",
            "source_snapshot_id": snapshot.snapshot_id, "calendar": calendar.to_dict(),
            "calendar_id": calendar.calendar_id, "account_actions": account_actions.to_dict(),
            "execution_policy": execution_policy.to_dict(), "normal_sessions_only": normal_sessions_only,
            "costs_and_financing": "excluded_use_funded_account_for_net_returns",
            "availability_convention": "completed_reference_bars_under_retained_capture",
            "observations": observations}


def _session_reason(calendar: ExchangeCalendar, stamp: datetime, normal_only: bool) -> str | None:
    local_date = stamp.astimezone(NEW_YORK).date()
    if not calendar.start_date <= local_date <= calendar.end_date:
        return "calendar_coverage_missing"
    session = next((s for s in calendar.sessions if s.session_date == local_date), None)
    if session is None or not session.opens_at <= stamp < session.closes_at:
        return "outside_regular_session"
    if normal_only and not session.is_normal:
        return "not_normal_session"
    return None
