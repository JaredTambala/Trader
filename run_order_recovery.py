"""Operator entrypoint for broker/local order recovery and local cleanup."""

from __future__ import annotations

from trader.operational import operational_logging, operational_event
from trader_logging import RuntimeLogger, resolve_config

import argparse
from pprint import pformat

from dotenv import load_dotenv

from trader.config import build_config, load_yaml_config, resolve_log_level
from trader.event_store import build_event_store
from trader.runtime.broker_factory import build_runtime_broker
from trader.runtime.orders import inspect_recovery_state, run_local_clean_start, run_startup_recovery


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Inspect and repair local order state.")
    parser.add_argument("config", help="Path to the YAML configuration file.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("report", help="Report local-open and broker-open order state.")
    subparsers.add_parser("reconcile", help="Run resume-style bidirectional startup recovery.")
    subparsers.add_parser("clean-start", help="Close local open orders in the configured universe without touching broker state.")
    return parser.parse_args()


def main() -> None:
    load_dotenv(".env")
    args = _parse_args()
    config_data = load_yaml_config(args.config)
    with operational_logging(RuntimeLogger('trader.application', resolve_config(level=resolve_log_level(config_data)))):
        config = build_config(config_data)
        event_store = build_event_store(config)
        broker = None

        if args.command in {"report", "reconcile"}:
            broker = build_runtime_broker(config, event_store)

        if args.command == "report":
            assert broker is not None
            report = inspect_recovery_state(
                event_store=event_store,
                broker=broker,
                configured_symbols=config.market_data_symbols,
                configured_asset_class=config.market_data_asset_class,
            )
            operational_event(
                'trader.application.local_open',
                'Local open',
                level='INFO',
                fields={
                    'orders': report.local_open_before,
                },
            )
            operational_event(
                'trader.application.broker_open_in',
                'Broker open in',
                level='INFO',
                fields={
                    'scope': report.broker_open_in_scope,
                    'out_of_scope': report.broker_open_out_of_scope,
                },
            )
            print("local_open:")
            print(pformat(report.local_open))
            print("broker_open_in_scope:")
            print(pformat(report.in_scope_broker_open))
            print("broker_open_out_of_scope:")
            print(pformat(report.out_of_scope_broker_open))
            return

        if args.command == "clean-start":
            report = run_local_clean_start(
                event_store=event_store,
                configured_symbols=config.market_data_symbols,
                configured_asset_class=config.market_data_asset_class,
                run_id=None,
            )
        else:
            assert broker is not None
            report = run_startup_recovery(
                event_store=event_store,
                broker=broker,
                configured_symbols=config.market_data_symbols,
                configured_asset_class=config.market_data_asset_class,
                mode="resume",
                run_id=None,
            )
        operational_event(
            'trader.application.order_recovery',
            'Order recovery',
            level='INFO',
            fields={
                'command': args.command,
                'local_open_before': report.local_open_before,
                'local_closed_missing': report.local_closed_missing,
                'local_updated_from_broker': report.local_updated_from_broker,
                'adopted_broker_open': report.adopted_broker_open,
                'local_clean_start_closed': report.local_clean_start_closed,
            },
        )
        print(pformat(report.actions))


if __name__ == "__main__":
    main()
