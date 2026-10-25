"""Retained panels and actual Trader account execution for repository research notebooks.

These helpers handle data and account mechanics. Study-specific estimators and
policy decisions remain visible in notebook cells. No helper downloads prices.
"""

from dataclasses import asdict, replace
from datetime import datetime, time, timedelta, timezone
from io import BytesIO
import hashlib
import json
from pathlib import Path
from uuid import uuid4

import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
import numpy as np
import pandas as pd
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from trader.backtest import (
    BacktestRunner,
    BacktestSpec,
    BacktestAssumptions,
    RecordedOpenPolicy,
    TerminalPositionPolicy,
)
from trader.backtest.models import FeeAssumptions, SlippageAssumptions
from trader.config import build_config
from trader.event_store import PostgresEventStore
from trader.market_data.equity.sessions import NEW_YORK
from trader.portfolio.financing import CashFinancingPolicy, CashRatePoint
from trader.portfolio.financing.shorts import ShortBorrowPolicy, BorrowRatePoint
from trader.portfolio.reservations import ReservationPolicy
from trader.strategies import Strategy, StrategyOutput
from trader_standard.risk import NoOpRiskManager


def records(frame):
    """Convert a table to portable records with explicit null missing values."""
    return json.loads(frame.to_json(orient="records", date_format="iso"))


def content_id(value):
    """Hash a JSON-compatible research input independently of dictionary order."""
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, default=str, allow_nan=False).encode()
    ).hexdigest()


def price_panel(snapshot, calendar, symbols):
    """Read exact same-clock closes and delayed opens on an intact session grid."""
    if (
        snapshot.timeframe != "1Min"
        or snapshot.source.timestamp_convention != "interval_start"
    ):
        raise ValueError("Require interval-start minute bars.")
    if len(set(symbols)) != len(symbols):
        raise ValueError("Duplicate requested symbols.")
    indexed = {(b.symbol, b.ts): b for b in snapshot.bars if b.symbol in symbols}
    if len(indexed) != sum(b.symbol in symbols for b in snapshot.bars):
        raise ValueError("Duplicate source timestamps.")
    if set(symbols) - {s for s, _ in indexed}:
        raise ValueError("Snapshot does not contain the declared universe.")
    stamps = [
        datetime.combine(s.session_date, time(11, 30), NEW_YORK).astimezone(
            timezone.utc
        )
        for s in calendar.sessions
        if snapshot.start.date() <= s.session_date <= snapshot.end.date()
    ]
    panels = []
    # A close at 11:30 comes from the interval starting at 11:29. Labels use 11:31 opens.
    for offset, field in [(-1, "close"), (1, "open")]:
        rows = [
            {
                s: getattr(indexed[s, at + timedelta(minutes=offset)], field)
                if (s, at + timedelta(minutes=offset)) in indexed
                else np.nan
                for s in symbols
            }
            for at in stamps
        ]
        panel = pd.DataFrame(
            rows, index=pd.DatetimeIndex(stamps, name="decision_at"), columns=symbols
        )
        values = panel.to_numpy()
        if np.any(~np.isfinite(values[~np.isnan(values)])) or np.any(
            values[~np.isnan(values)] <= 0
        ):
            raise ValueError("Observed prices must be positive and finite.")
        panels.append(panel)
    return tuple(panels)


def execution_dates(snapshot, prices, symbols, start, end):
    """Return common complete decision dates and a retrospective coverage audit."""
    present = {(b.symbol, b.ts) for b in snapshot.bars}
    audit = []
    for at in prices.index:
        if not start <= str(at.date()) <= end:
            continue
        missing = [
            (s, offset)
            for s in symbols
            for offset in (-1, 0, 1)
            if (s, at + timedelta(minutes=offset)) not in present
        ]
        audit.append(dict(decision_at=at, eligible=not missing, missing=missing))
    return [r["decision_at"] for r in audit if r["eligible"]], pd.DataFrame(audit)


class TargetPortfolio(Strategy):
    """Translate precomputed weights or an injected causal allocator into net orders."""

    evaluation_scope = "universe_snapshot"
    required_lookback = 1

    def __init__(self, name, targets, symbols, allocator=None):
        self.name, self.targets, self.symbols = name, targets, tuple(symbols)
        self.allocator = allocator
        self.audit = []

    @property
    def strategy_id(self):
        """Identify the comparison account."""
        return self.name

    def evaluate(self, context):
        if context.as_of_ts not in self.targets:
            return StrategyOutput()
        marks = np.array([context.windows[s][0].close for s in self.symbols])
        held = np.array(
            [
                context.account.positions[s].qty
                if s in context.account.positions
                else 0
                for s in self.symbols
            ]
        )
        equity = context.account.cash_balance + held @ marks
        if equity <= 0:
            raise ValueError("Nonpositive account equity.")
        pretrade = held * marks / equity
        weights = np.asarray(self.targets[context.as_of_ts], dtype=float)
        if self.allocator is not None:
            weights = self.allocator(context.as_of_ts, pretrade.copy())
        if weights.shape != marks.shape or not np.isfinite(weights).all():
            raise ValueError("Invalid target weights.")
        delta = equity * weights / marks - held
        self.audit.append(
            dict(
                at=context.as_of_ts,
                equity=equity,
                cash=context.account.cash_balance,
                symbols=list(self.symbols),
                held=held.tolist(),
                prices=marks.tolist(),
                pretrade=pretrade.tolist(),
                weights=weights.tolist(),
                delta=delta.tolist(),
            )
        )
        return StrategyOutput(
            orders=tuple(
                dict(
                    symbol=s,
                    side="buy" if q > 0 else "sell",
                    qty=abs(float(q)),
                    order_type="market",
                )
                for s, q in zip(self.symbols, delta)
                if abs(q) > 1e-8
            )
        )


def open_store(dsn, name):
    """Create a separate retained Postgres evidence schema for one run."""
    schema = "study_" + uuid4().hex
    with psycopg.connect(dsn, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    store = PostgresEventStore(
        dsn=make_conninfo(dsn, options=f"-c search_path={schema}")
    )
    store.research_schema = schema
    print(f"{name}: account evidence {schema}", flush=True)
    return store


def run_account(
    snapshot,
    calendar,
    symbols,
    targets,
    settings,
    name,
    dsn=None,
    store_factory=None,
    allocator=None,
):
    """Run exact source bars through core accounting, with explicit terminal liquidation.

    Args:
        snapshot: Retained core snapshot.
        calendar: Exchange sessions.
        symbols: Ordered security universe matching weight vectors.
        targets: Decision timestamps mapped to weights; absence means retain holdings.
        settings: Scoring dates, capital, fees, slippage and conditional borrow scenario.
        name: Stable policy identifier.
        dsn: Database connection supplied by the caller, never exported.
        store_factory: Optional test-owned evidence-store constructor.
        allocator: Optional function of timestamp and actual pretrade weights.

    Returns:
        Core result, strategy audit and replay snapshot identity.
    """
    sessions = [
        s
        for s in calendar.sessions
        if settings["score_start"] <= str(s.session_date) <= settings["score_end"]
    ]
    if not sessions:
        raise ValueError("No scoring sessions.")
    start = datetime.combine(
        sessions[0].session_date, time(11, 30), NEW_YORK
    ).astimezone(timezone.utc)
    # Liquidate at the final 15:59 (or early-close equivalent) recorded open, charging costs.
    end = sessions[-1].closes_at - timedelta(minutes=1)
    stamps = {s.closes_at - timedelta(minutes=1) for s in sessions}
    for at in targets:
        if not start <= at < end:
            raise ValueError("Target outside the scoring period.")
        stamps.update(at + timedelta(minutes=i) for i in (-1, 0, 1))
    bars = tuple(b for b in snapshot.bars if b.symbol in symbols and b.ts in stamps)
    if len(bars) != len(stamps) * len(symbols):
        raise ValueError(
            "Missing execution or daily valuation bars; no fabricated prices."
        )
    source = replace(
        snapshot.source,
        security_ids=tuple(p for p in snapshot.source.security_ids if p[0] in symbols),
    )
    replay = replace(
        snapshot,
        source=source,
        bars=bars,
        start=start - timedelta(minutes=1),
        end=sessions[-1].closes_at,
    )
    mapping = tuple((security, symbol) for symbol, security in source.security_ids)
    loans = ShortBorrowPolicy(
        start,
        end,
        mapping,
        tuple(
            BorrowRatePoint(
                sec,
                start,
                start,
                settings.get("available_shares", 1_000_000),
                settings.get("borrow_rate", 0.03),
                "scenario:assumed-borrow",
            )
            for sec, _ in mapping
        ),
        settings.get("collateral_ratio", 1.5),
        timedelta(days=5),
        "assumed_available",
        "simple_actual_365_continuous",
        "zero",
    )
    cash = CashFinancingPolicy(
        start,
        end,
        (CashRatePoint(start, start, 0, 0, "scenario:zero-interest"),),
        "effective_annual_actual_365",
        "immediate",
    )
    strategy = TargetPortfolio(name, targets, symbols, allocator)
    store = store_factory() if store_factory else open_store(dsn, name)
    try:
        result = BacktestRunner(
            build_config(
                {"market_data": {"asset_class": "stocks", "symbols": list(symbols)}}
            ),
            BacktestSpec(start, end, "1Min"),
            strategy=strategy,
            risk_manager=NoOpRiskManager(),
            event_store=store,
            data_snapshot=replay,
            initial_cash=settings["capital"],
            reservation_policy=ReservationPolicy(short_borrow=loans),
            execution_policy=RecordedOpenPolicy("full_minute_delay", 1),
            terminal_position_policy=TerminalPositionPolicy(
                "liquidate_at_end_open", "fail"
            ),
            cash_financing=cash,
            short_borrow_policy=loans,
            assumptions=BacktestAssumptions(
                fees=FeeAssumptions(bps=settings["fee_bps"]),
                slippage=SlippageAssumptions(bps=settings["slippage_bps"]),
            ),
        ).run()
        rejected = (
            store.connection()
            .execute("SELECT COUNT(*) FROM order_events WHERE status='rejected'")
            .fetchone()[0]
        )
        if result.failed_runs or rejected:
            raise ValueError(
                f"Invalid account: {result.failed_runs} failed cycles; {rejected} rejected orders."
            )
        borrow = (
            store.connection()
            .execute("SELECT COALESCE(SUM(borrow_fee),0) FROM borrow_charge_events")
            .fetchone()[0]
        )
        result = replace(
            result,
            provenance={
                "evidence_schema": getattr(
                    store, "research_schema", "controlled-test-store"
                ),
                "borrow_fees": float(borrow),
                "rejected_orders": rejected,
            },
        )
    finally:
        store.close()
    return result, strategy.audit, replay.snapshot_id


def show_accounts(runs, capital, directory):
    """Plot actual account return/drawdown and return a comparable numeric summary."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(15, 5))
    rows = []
    for name, (result, audit, replay_id) in runs.items():
        curve = pd.Series({p.ts: p.equity for p in result.equity_curve}).sort_index()
        drawdown = curve / curve.cummax().clip(lower=capital) - 1
        daily = curve.groupby(curve.index.tz_convert(NEW_YORK).date).last()
        returns = daily.pct_change()
        returns.iloc[0] = daily.iloc[0] / capital - 1
        axes[0].plot(curve.index, curve / capital - 1, label=name)
        axes[1].plot(curve.index, drawdown, label=name)
        rows.append(
            dict(
                policy=name,
                account_return=curve.iloc[-1] / capital - 1,
                annualised_volatility=returns.std() * np.sqrt(252),
                sampled_drawdown=drawdown.min(),
                final_equity=curve.iloc[-1],
                fills=len(result.trades),
                fees=result.total_fees,
                slippage=result.total_slippage,
                borrow=result.provenance["borrow_fees"],
                gross_turnover=sum(t.fill_qty * t.fill_price for t in result.trades)
                / capital,
            )
        )
    for ax, title in zip(axes, ["Account return after costs", "Sampled drawdown"]):
        ax.set_title(title)
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.grid(alpha=0.2)
        ax.legend()
    fig.autofmt_xdate()
    fig.tight_layout()
    buffer = BytesIO()
    fig.savefig(buffer, format="png", dpi=130)
    plt.close(fig)
    (directory / "performance.png").write_bytes(buffer.getvalue())
    from IPython.display import Image, display

    display(Image(data=buffer.getvalue()))
    frame = pd.DataFrame(rows)
    display(
        frame.style.format(
            {
                c: "{:.2%}"
                for c in ["account_return", "annualised_volatility", "sampled_drawdown"]
            }
        )
    )
    return frame


def export_study(directory, name, payload, runs=None):
    """Retain readable input and account evidence with a content-derived filename."""
    if runs is not None:
        payload = dict(
            payload,
            runs={
                k: dict(result=asdict(v[0]), audit=v[1], replay_id=v[2])
                for k, v in runs.items()
            },
        )
    encoded = json.dumps(
        payload, sort_keys=True, default=str, allow_nan=False, indent=2
    )
    path = Path(directory) / (
        name + "-" + hashlib.sha256(encoded.encode()).hexdigest()[:16] + ".json"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(encoded)
    print("Saved", path)
    return path
