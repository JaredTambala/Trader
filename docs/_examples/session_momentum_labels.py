"""Show separate E1 statistical and tradable labels on explicitly synthetic prices.

Run from the repository root. This computes labels only: it does not fit a model,
claim a market effect, persist evidence, load a provider or submit orders.
"""

from datetime import date, datetime, timedelta, timezone
import json

from trader.market_data.equity.corporate_actions import CorporateActionEvidence
from trader.market_data.equity.sessions import ExchangeCalendar
from trader.market_data.equity.snapshots import EquitySnapshot, EquitySnapshotSource
from trader.market_data.queries.domain import BarRecord
from trader_research.data import build_session_momentum_labels


def example_labels() -> dict[str, object]:
    """Return independent paper/executable outcomes for two controlled full sessions."""
    extracted = datetime(2026, 1, 1, tzinfo=timezone.utc)
    calendar = ExchangeCalendar.from_local_records(
        [{"date": day, "open": "09:30", "close": "16:00"} for day in ("2023-03-10", "2023-03-13")],
        source="synthetic tutorial", extracted_at=extracted,
        start_date=date(2023, 3, 10), end_date=date(2023, 3, 13))
    source = EquitySnapshotSource("synthetic", "https://example.test/tutorial", "synthetic", "raw",
        "interval_start", extracted, (("DEMO", "synthetic-demo"),), extracted,
        "2023-03-10", "explicit synthetic no-action coverage")
    bars = tuple(BarRecord("DEMO", "1Min", session.opens_at+timedelta(minutes=i),
                          100+i, 101+i, 99+i, 100.5+i, 100, 1, None, "synthetic")
                 for session in calendar.sessions for i in range(390))
    snapshot = EquitySnapshot(source, "1Min", bars[0].ts, bars[-1].ts, bars)
    actions = CorporateActionEvidence("synthetic", "1", extracted, snapshot.start,
                                      snapshot.end+timedelta(minutes=1), ("synthetic-demo",), True, ())
    return build_session_momentum_labels(snapshot=snapshot, calendar=calendar, actions=actions)


if __name__ == "__main__":
    print(json.dumps(example_labels(), indent=2))
