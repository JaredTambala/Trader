"""Fail-closed startup recovery of account, order commitments and declared risk history."""

from collections.abc import Mapping, Sequence
from datetime import datetime
from hashlib import sha256
import json
from math import isfinite

from trader.event_store import EventStore
from trader.operational import operational_event
from trader.portfolio import Portfolio, persist_portfolio_snapshot
from trader.portfolio.models import PortfolioState
from trader.portfolio.reservations import Reservation, ReservationBook, ReservationOrder, ReservationUpdate
from trader.risk.history import HistoryRequirement, OrderHistoryUpdate, RiskHistory
from trader.risk.history.models import ACTIVE_STATUSES, TERMINAL_STATUSES, utc
from trader.runtime.order_recovery import parse_timestamp, partition_broker_orders
from trader.runtime.portfolio_sync import build_broker_portfolio_sync_snapshot
from .models import PaperRecoveryError, PaperRecoverySettings, RecoveredPaperAccount
from .repository import RecoveryRepository


def recover_paper_account(*, event_store: EventStore, broker: object, settings: PaperRecoverySettings,
                          run_id: str, symbols: Sequence[str], asset_class: str, timeframe: str,
                          requirements: Sequence[HistoryRequirement], as_of: datetime,
                          max_price_age_seconds: float, mode: str = "resume", state_version: int = 1) -> RecoveredPaperAccount:
    """Build and persist a complete bounded startup baseline before strategy execution.

    Broker reads are repeated to detect moving account/order snapshots. Unknown
    outcomes and missing scope/history/marks block. Existing cumulative fills are
    installed over actual broker holdings, never applied to those holdings again.
    No broker mutation occurs. The caller owns subsequent lifecycle integration.
    """
    try:
        result = _recover(event_store, broker, settings, run_id, symbols, asset_class, timeframe,
                          tuple(requirements), utc(as_of), max_price_age_seconds, mode, state_version)
    except Exception as exc:
        operational_event("runtime.recovery.blocked", "Paper account recovery blocked", level="ERROR", fields={
            "run_id": run_id, "reason": exc.reason if isinstance(exc, PaperRecoveryError) else "invalid_recovery_evidence",
            "status": "blocked", "count": len(getattr(exc, "unresolved_orders", ())),
        })
        raise
    view = result.history.view(decision_ts=as_of)
    operational_event("trader.runtime.service.broker_account_summary", "Broker account summary", fields={
        "run_id": run_id, "cash": result.reservations.portfolio.cash_balance,
        "configured_symbols_count": len(set(symbols)),
        "matched_positions_count": len(result.reservations.portfolio.positions),
        "mismatched_positions_count": 0, "state_version": result.reservations.version,
    })
    operational_event("runtime.recovery.ready", "Paper account recovery ready", fields={
        "run_id": run_id, "status": "ready", "state_version": result.reservations.version,
        "active_orders": len(view.active), "terminal_orders": len(view.terminal),
        "row_count": result.order_events_read, "updates": result.reconciled_orders,
    })
    return result


def _broker_snapshot(broker, settings, symbols, asset_class, as_of):
    for name in ("get_account", "get_positions", "list_open_orders", "get_order_by_id"):
        if not callable(getattr(broker, name, None)):
            raise PaperRecoveryError("broker_recovery_capability_missing")
    account = dict(_broker_read(broker.get_account, "broker_account_read_failed"))
    if str(account.get("account_id", "")) != settings.account_id:
        raise PaperRecoveryError("broker_account_mismatch")
    cash = account.get("cash")
    if cash is None or isinstance(cash, bool) or not isfinite(float(cash)):
        raise PaperRecoveryError("broker_cash_missing_or_invalid")
    positions = list(_broker_read(broker.get_positions, "broker_positions_read_failed"))
    seen_symbols = set()
    for position in positions:
        if not isinstance(position, Mapping) or not position.get("symbol") or not position.get("asset_class"):
            raise PaperRecoveryError("invalid_broker_position")
        if position["symbol"] in seen_symbols:
            raise PaperRecoveryError("duplicate_broker_position")
        seen_symbols.add(position["symbol"])
        for key in ("qty", "avg_entry_price"):
            value = position.get(key)
            if value is None or isinstance(value, bool) or not isfinite(float(value)):
                raise PaperRecoveryError("invalid_broker_position")
        if float(position["avg_entry_price"]) < 0:
            raise PaperRecoveryError("invalid_broker_position")
    portfolio = build_broker_portfolio_sync_snapshot(account=account, positions_raw=positions,
                                                    configured_symbols=symbols, configured_asset_class=asset_class)
    if len({position.symbol for position in portfolio.positions}) != len(portfolio.positions):
        raise PaperRecoveryError("duplicate_broker_position")
    if portfolio.mismatches:
        raise PaperRecoveryError("broker_positions_out_of_scope")
    raw_orders = list(_broker_read(broker.list_open_orders, "broker_open_order_listing_failed",
                                  max_orders=settings.max_open_orders))
    if len(raw_orders) > settings.max_open_orders:
        raise PaperRecoveryError("broker_open_order_budget_exceeded")
    orders, foreign = partition_broker_orders(raw_orders, configured_symbols=symbols, configured_asset_class=asset_class)
    if foreign:
        raise PaperRecoveryError("broker_orders_out_of_scope")
    by_id = {}
    for order in orders:
        client_id = order.get("client_order_id")
        if not client_id or not order.get("broker_order_id"):
            raise PaperRecoveryError("broker_order_identity_missing")
        if order.get("account_id") not in (None, settings.account_id):
            raise PaperRecoveryError("broker_order_account_mismatch", unresolved_orders=(client_id,))
        for key in ("created_at", "fill_ts"):
            if order.get(key) is not None:
                timestamp = parse_timestamp(order[key])
                if timestamp is None or timestamp > as_of:
                    raise PaperRecoveryError("future_or_invalid_broker_order_time", unresolved_orders=(client_id,))
        if client_id in by_id and by_id[client_id] != order:
            raise PaperRecoveryError("conflicting_broker_order_duplicate", unresolved_orders=(client_id,))
        by_id[client_id] = order
    return portfolio, by_id


def _broker_read(reader, reason, **kwargs):
    try:
        return reader(**kwargs)
    except Exception as exc:
        raise PaperRecoveryError(reason) from exc


def _recover(store, broker, settings, run_id, symbols, asset_class, timeframe, requirements, as_of, price_age, mode, state_version):
    if not isinstance(settings, PaperRecoverySettings):
        raise PaperRecoveryError("typed_recovery_settings_required")
    if isinstance(price_age, bool) or not isfinite(price_age) or price_age < 0:
        raise PaperRecoveryError("invalid_recovery_mark_age")
    if mode not in {"resume", "fail_closed"} or not symbols:
        raise PaperRecoveryError("explicit_recovery_mode_and_universe_required")
    if settings.coverage_start > as_of:
        raise PaperRecoveryError("future_history_coverage")
    for requirement in requirements:
        if ((requirement.required_since is not None and requirement.required_since < settings.coverage_start)
                or as_of - requirement.horizon < settings.coverage_start):
            raise PaperRecoveryError("required_history_coverage_missing")
    baseline, open_orders = _broker_snapshot(broker, settings, symbols, asset_class, as_of)
    if mode == "fail_closed" and open_orders:
        raise PaperRecoveryError("open_orders_forbidden_by_startup_mode", unresolved_orders=tuple(sorted(open_orders)))
    repository = RecoveryRepository(store, settings)
    with repository.connection.transaction():
        repository.connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        repository.assert_run_scope(run_id)
        rows = repository.orders(as_of=as_of)
        local = {}
        for row in rows:
            if not row["client_order_id"]:
                raise PaperRecoveryError("local_order_identity_missing")
            local.setdefault(row["client_order_id"], row)
        repository.assert_client_scope(tuple(set(local) | set(open_orders)))
        if sum(row["status"] in ACTIVE_STATUSES for row in local.values()) > settings.limits.active_capacity:
            raise PaperRecoveryError("active_recovery_capacity_exceeded")
        resolved_orders = _resolve_orders(local, open_orders, broker, settings, symbols, asset_class, as_of)
        reconciled = _select_rows(resolved_orders, local, requirements, settings.coverage_start, as_of)
        fills = repository.fills(tuple(reconciled), as_of=as_of)
        needed_marks = {p.symbol for p in baseline.positions if p.qty}
        needed_marks.update(row["symbol"] for row in reconciled.values() if row["status"] in ACTIVE_STATUSES)
        prices, marked_at = repository.marks(tuple(needed_marks), asset_class=asset_class, timeframe=timeframe,
                                  as_of=as_of, max_age_seconds=price_age)
    repeated = _broker_snapshot(broker, settings, symbols, asset_class, as_of)
    if (_account_identity(repeated[0]) != _account_identity(baseline) or repeated[1] != open_orders
            or _resolve_orders(local, repeated[1], broker, settings, symbols, asset_class, as_of) != resolved_orders):
        raise PaperRecoveryError("broker_snapshot_changed_during_recovery")
    history, active, provenance = _hydrate_history(reconciled, local, fills, settings, run_id, requirements, as_of, prices)
    portfolio = PortfolioState({p.symbol: p for p in baseline.positions}, baseline.cash)
    book = ReservationBook(account_id=settings.account_id, run_id=run_id, portfolio=portfolio, prices=prices,
                           as_of=as_of, marked_at=marked_at, policy=settings.policy,
                           active_capacity=settings.limits.active_capacity,
                           terminal_capacity=settings.limits.terminal_capacity, active=active,
                           version=state_version, order_watermark=len(active), event_watermark=len(active))
    if book.capacity.blockers:
        raise PaperRecoveryError("recovered_account_" + book.capacity.blockers[0],
                                 unresolved_orders=tuple(row.order.client_order_id for row in active))
    updates = _persist_recovery(store, reconciled, local, fills, run_id, settings.account_id, as_of, portfolio)
    return RecoveredPaperAccount(book, history, provenance, len(rows), updates)


def _account_identity(snapshot):
    return snapshot.cash, tuple(sorted((position.symbol, position.qty, position.avg_price)
                                       for position in snapshot.positions))


def _resolve_orders(local, remote, broker, settings, symbols, asset_class, as_of):
    result = dict(local)
    for client_id, row in local.items():
        if row["status"] not in ACTIVE_STATUSES | TERMINAL_STATUSES:
            raise PaperRecoveryError("unknown_local_order_status", unresolved_orders=(client_id,))
        if row["status"] not in ACTIVE_STATUSES:
            if client_id in remote:
                raise PaperRecoveryError("terminal_order_reopened_at_broker", unresolved_orders=(client_id,))
            continue
        if row["symbol"] not in symbols:
            raise PaperRecoveryError("local_active_order_out_of_scope", unresolved_orders=(client_id,))
        resolved = remote.get(client_id)
        if resolved is None:
            if not row.get("broker_order_id"):
                raise PaperRecoveryError("unresolved_local_order", unresolved_orders=(client_id,))
            try:
                resolved = broker.get_order_by_id(row["broker_order_id"])
            except Exception as exc:
                raise PaperRecoveryError("broker_order_lookup_failed", unresolved_orders=(client_id,)) from exc
            if resolved is None:
                raise PaperRecoveryError("unresolved_local_order", unresolved_orders=(client_id,))
        in_scope, foreign = partition_broker_orders([resolved], configured_symbols=symbols, configured_asset_class=asset_class)
        if foreign or not in_scope:
            raise PaperRecoveryError("reconciled_order_out_of_scope", unresolved_orders=(client_id,))
        resolved = in_scope[0]
        for key in ("created_at", "fill_ts"):
            if resolved.get(key) is not None:
                timestamp = parse_timestamp(resolved[key])
                if timestamp is None or timestamp > as_of:
                    raise PaperRecoveryError("future_or_invalid_broker_order_time", unresolved_orders=(client_id,))
        if (resolved.get("client_order_id") != client_id or resolved.get("symbol") != row["symbol"]
                or resolved.get("side") != row["side"] or float(resolved.get("qty", 0)) != float(row["qty"])
                or resolved.get("account_id") not in (None, settings.account_id)
                or (row.get("broker_order_id") and resolved.get("broker_order_id") != row["broker_order_id"])):
            raise PaperRecoveryError("reconciled_order_identity_mismatch", unresolved_orders=(client_id,))
        result[client_id] = {**row, **resolved}
    for client_id, row in remote.items():
        if client_id not in result:
            result[client_id] = {**row, "source_strategy_id": "broker_recovered", "run_id": "broker_recovered"}
    if any(row["status"] not in ACTIVE_STATUSES | TERMINAL_STATUSES or row["status"] == "error"
           for row in result.values()):
        raise PaperRecoveryError("ambiguous_broker_order_state", unresolved_orders=tuple(sorted(
            key for key, row in result.items() if row["status"] not in TERMINAL_STATUSES | (ACTIVE_STATUSES - {"error"}))))
    return result


def _select_rows(rows, local, requirements, coverage_start, as_of):
    if any(requirement.count or requirement.horizon.total_seconds() for requirement in requirements):
        for row in rows.values():
            timestamp = row.get("created_at")
            if row["status"] in TERMINAL_STATUSES and (not isinstance(timestamp, datetime) or timestamp > as_of):
                raise PaperRecoveryError("invalid_order_history_timestamp")
    selected = {key for key, row in rows.items() if row["status"] in ACTIVE_STATUSES
                or (key in local and local[key]["status"] in ACTIVE_STATUSES)}
    terminal = sorted(((key, row) for key, row in rows.items() if row["status"] in TERMINAL_STATUSES
                       and isinstance(row.get("created_at"), datetime)
                       and coverage_start <= row["created_at"] <= as_of), key=lambda pair: (pair[1]["created_at"], pair[0]))
    for requirement in requirements:
        eligible = [(key, row) for key, row in terminal if requirement.strategy_id is None
                    or row.get("source_strategy_id") == requirement.strategy_id]
        if requirement.count:
            selected.update(key for key, _ in eligible[-requirement.count:])
        if requirement.horizon.total_seconds() > 0:
            selected.update(key for key, row in eligible if row["created_at"] >= as_of - requirement.horizon)
    return {key: row for key, row in rows.items() if key in selected}


def _cumulative(row, previous):
    qty, notional, fees = previous
    if "fill_qty" in row:
        qty = float(row.get("fill_qty") or 0)
        price = float(row.get("fill_price") or 0)
        notional = qty * price
    if not all(isfinite(value) and value >= 0 for value in (qty, notional, fees)):
        raise PaperRecoveryError("invalid_cumulative_fills")
    if qty < previous[0] or notional < previous[1] or (qty > 0 and notional <= 0) or (qty == previous[0] and notional != previous[1]):
        raise PaperRecoveryError("inconsistent_cumulative_fills")
    if row["status"] == "filled" and qty != float(row["qty"]):
        raise PaperRecoveryError("required_fill_history_missing")
    return qty, notional, fees


def _hydrate_history(rows, local, fills, settings, run_id, requirements, as_of, prices):
    history = RiskHistory(account_id=settings.account_id, run_id=run_id, inception=settings.coverage_start,
                          requirements=requirements, limits=settings.limits)
    records, active, provenance = [], [], []
    for client_id, row in sorted(rows.items()):
        previous = fills.get(client_id, (0.0, 0.0, 0.0))
        qty, notional, fees = _cumulative(row, previous)
        terminal = row["status"] in TERMINAL_STATUSES
        timestamp = row.get("created_at") if terminal and client_id in local and row == local[client_id] else as_of
        if not isinstance(timestamp, datetime) or timestamp > as_of:
            raise PaperRecoveryError("invalid_order_history_timestamp", unresolved_orders=(client_id,))
        if terminal and timestamp < settings.coverage_start:
            continue
        records.append((timestamp, client_id, row, qty))
        source_run, source_strategy = _source_identity(row)
        if source_strategy:
            row = {**row, "source_strategy_id": source_strategy}
            records[-1] = (timestamp, client_id, row, qty)
        provenance.append((client_id, str(source_run or row.get("run_id") or "broker_recovered")))
        if not terminal:
            ordinal = len(active) + 1
            bound = max(prices[row["symbol"]] * (1 + settings.price_buffer_fraction), float(row.get("limit_price") or 0))
            order = ReservationOrder(ordinal, client_id, row["symbol"], row["side"], float(row["qty"]),
                                     float(row["qty"]), bound, fees + settings.fee_bound)
            update = ReservationUpdate(settings.account_id, run_id, ordinal, "recovery:" + client_id,
                                       client_id, as_of, row["status"], qty, notional, fees, reconciled=True)
            active.append(Reservation(order, update))
    terminal = sorted((record for record in records if record[2]["status"] in TERMINAL_STATUSES), key=lambda v: (v[0], v[1]))
    selected = {record[1] for record in records if record[2]["status"] in ACTIVE_STATUSES}
    for requirement in requirements:
        eligible = [record for record in terminal if requirement.strategy_id is None
                    or record[2].get("source_strategy_id") == requirement.strategy_id]
        if requirement.count:
            selected.update(record[1] for record in eligible[-requirement.count:])
        if requirement.horizon.total_seconds() > 0:
            selected.update(record[1] for record in eligible if record[0] >= as_of - requirement.horizon)
    records = [record for record in records if record[1] in selected]
    provenance = [record for record in provenance if record[0] in selected]
    for sequence, (timestamp, client_id, row, qty) in enumerate(sorted(records, key=lambda v: (v[0], v[1])), 1):
        history.apply(OrderHistoryUpdate(settings.account_id, run_id, sequence,
                                         str(row.get("order_event_id") or "recovery:" + client_id), timestamp,
                                         client_id, str(row.get("source_strategy_id") or "broker_recovered"),
                                         row["symbol"], row["side"], float(row["qty"]), qty, row["status"]))
    history.view(decision_ts=as_of)
    return history, tuple(active), tuple(provenance)


def _source_identity(row):
    evidence = row.get("decision_evidence")
    evidence = json.loads(evidence) if isinstance(evidence, str) else evidence
    evidence = evidence if isinstance(evidence, Mapping) else {}
    return (evidence.get("source_run_id") or row.get("run_id") or "broker_recovered",
            evidence.get("source_strategy_id") or row.get("source_strategy_id") or "broker_recovered")


def _persist_recovery(store, rows, local, fills, run_id, account_id, as_of, portfolio):
    changes = 0
    with store.transaction():
        for client_id, row in rows.items():
            previous = fills.get(client_id, (0.0, 0.0, 0.0))
            qty, notional, fees = _cumulative(row, previous)
            prior = local.get(client_id)
            if (prior is not None and prior["status"] == row["status"] and previous[0] == qty
                    and prior.get("broker_order_id") == row.get("broker_order_id")):
                continue
            source_run, source_strategy = _source_identity(row)
            digest = sha256(json.dumps([account_id, client_id, row["status"], qty, notional], sort_keys=True).encode()).hexdigest()
            store.record_event("order_events", {
                "order_event_id": "recovery_" + digest, "client_order_id": client_id, "run_id": run_id,
                "session_id": run_id, "symbol": row["symbol"], "side": row["side"], "qty": row["qty"],
                "order_type": row.get("order_type", "market"), "status": row["status"],
                "broker_order_id": row.get("broker_order_id"), "created_at": as_of,
                "rejection_reason": "startup_reconciled",
                "decision_evidence": json.dumps({"source_run_id": source_run,
                                                  "source_strategy_id": source_strategy, "filled_qty": qty,
                                                  "filled_notional": notional, "fees": fees}),
            })
            if qty > previous[0]:
                store.record_event("fill_events", {
                    "fill_event_id": "recovery_fill_" + digest, "client_order_id": client_id,
                    "run_id": run_id, "session_id": run_id, "fill_ts": as_of,
                    "fill_qty": qty - previous[0], "fill_price": (notional - previous[1]) / (qty - previous[0]),
                    "fee_amount": 0.0,
                })
            changes += 1
        owner = Portfolio(positions=dict(portfolio.positions), cash_balance=portfolio.cash_balance)
        persist_portfolio_snapshot(owner.snapshot(asof_ts=as_of, run_id=run_id, session_id=run_id), store)
    return changes
