"""Read-only Alpaca startup listing and account/status normalization.

Subject: Provider completeness and uncertainty at the recovery boundary.
Level: Unit adapter contracts. Collaborators: Real Alpaca request models with a
recording client; no provider credentials, network or mutation.
Guarantees: A saturated page never claims completeness; nonterminal provider
states cannot become false terminal acknowledgements.
Non-goals: Provider availability and paper submission behavior.
"""

import pytest

from trader.broker import AlpacaPaperBroker
from trader.broker.alpaca_domain import normalize_alpaca_account, normalize_alpaca_order_response, normalize_alpaca_position
from trader.event_store import NoOpEventStore


@pytest.mark.parametrize("status", ["pending_cancel", "done_for_day", "held", "suspended"])
def test_uncertain_provider_states_remain_explicit(status):
    """Cancellation requests and day completion cannot release outstanding exposure."""
    result = normalize_alpaca_order_response({"status": status}, {})
    assert result["status"] == "error"
    assert result["raw_status"] == status


def test_remote_account_identity_is_retained():
    """Configured scope is verified against the remote account ID rather than a label."""
    assert normalize_alpaca_account({"id": "actual-account", "cash": "100"})["account_id"] == "actual-account"


@pytest.mark.parametrize("count, failed", [(1, False), (2, True)])
def test_complete_open_listing_requests_overflow_probe(count, failed):
    """The real request is explicitly open-only and one row beyond the accepted budget."""
    class Client:
        def get_orders(self, *, filter):
            assert filter.status.value == "open"
            assert filter.limit == 2
            return [{"id": str(index), "client_order_id": str(index), "status": "accepted"} for index in range(count)]
    broker = AlpacaPaperBroker(api_key="unused", secret_key="unused", event_store=NoOpEventStore(), client=Client())
    if failed:
        with pytest.raises(ValueError, match="budget exceeded"):
            broker.list_open_orders(max_orders=1)
    else:
        assert len(broker.list_open_orders(max_orders=1)) == 1


def test_sdk_enum_status_is_normalized_by_value():
    """Real alpaca-py enum responses follow the same lifecycle contract as mapping fixtures."""
    from alpaca.trading.enums import OrderStatus
    assert normalize_alpaca_order_response({"status": OrderStatus.ACCEPTED}, {})["status"] == "accepted"


def test_sdk_uuid_and_scope_enums_match_persisted_text_identities():
    """Real SDK UUID and enum values recover the same scope as stored text evidence."""
    from types import SimpleNamespace
    from uuid import UUID
    from alpaca.trading.enums import AssetClass, OrderSide, OrderStatus, PositionSide

    identity = UUID("12345678-1234-5678-1234-567812345678")
    result = normalize_alpaca_order_response(SimpleNamespace(id=identity, account_id=identity,
        client_order_id="client", status=OrderStatus.ACCEPTED, symbol="AAPL",
        asset_class=AssetClass.US_EQUITY, side=OrderSide.BUY, qty="2"), {})
    assert result["broker_order_id"] == result["account_id"] == str(identity)
    assert (result["asset_class"], result["side"]) == ("stocks", "buy")
    assert normalize_alpaca_account(SimpleNamespace(id=identity, cash="100"))["account_id"] == str(identity)
    position = normalize_alpaca_position(SimpleNamespace(symbol="AAPL", asset_class=AssetClass.US_EQUITY,
        qty="2", avg_entry_price="100", side=PositionSide.LONG))
    assert (position["asset_class"], position["side"]) == ("stocks", "long")


@pytest.mark.parametrize("changes", [{"qty": "invalid"}, {"qty": None}, {"qty": True},
                                    {"avg_entry_price": "nan"}, {"avg_entry_price": -1}])
def test_malformed_provider_positions_are_not_silently_flattened(changes):
    """Account recovery must see a provider failure rather than an invented flat position."""
    with pytest.raises(ValueError, match="Broker position"):
        normalize_alpaca_position({"symbol": "AAPL", "asset_class": "us_equity", "qty": "2",
                                  "avg_entry_price": "100"} | changes)


def test_unexpected_response_cannot_report_zero_open_orders():
    """Refuse a missing order page even if its value happens to be empty."""
    class Client:
        def get_orders(self, *, filter):
            return {}

    broker = AlpacaPaperBroker(api_key="unused", secret_key="unused", event_store=NoOpEventStore(), client=Client())
    with pytest.raises(ValueError, match="complete open-order page"):
        broker.list_open_orders(max_orders=1)
