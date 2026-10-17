"""Run TraderService with one of the trader_standard policy-driven strategies."""

from __future__ import annotations

from trader.operational import operational_logging, operational_event
from trader_logging import RuntimeLogger, resolve_config

from dataclasses import replace
from typing import Mapping

from dotenv import load_dotenv

from trader.config import build_config, load_yaml_config, resolve_log_level
from trader.runtime.service import TraderService

from strategy_library_support import build_library_risk_manager, build_library_strategy


def main() -> None:
    load_dotenv(".env")
    config_data = load_yaml_config("configs/library_example.yaml")
    with operational_logging(RuntimeLogger('trader.application', resolve_config(level=resolve_log_level(config_data)))):
        config = build_config(config_data)

        risk_cfg = config_data.get("risk", {})
        if risk_cfg is None:
            risk_cfg = {}
        if not isinstance(risk_cfg, Mapping):
            raise ValueError("risk section must be a mapping")

        service_cfg = config_data.get("trader_service", {})
        mode = service_cfg.get("mode", config.mode) if isinstance(service_cfg, dict) else config.mode
        config = replace(config, mode=str(mode))

        strategy = build_library_strategy(config_data, config)
        risk_manager = build_library_risk_manager(risk_cfg)

        operational_event(
            'trader.application.starting_library_trader_service',
            'Starting library trader service',
            level='INFO',
            fields={
                'mode': config.mode,
                'symbols_count': len(config.market_data_symbols),
                'timeframe': config.strategy_timeframe,
                'strategy': strategy.strategy_id,
                'risk_manager': risk_manager.__class__.__name__,
            },
        )

        service = TraderService(
            config=config,
            strategy=strategy,
            risk_manager=risk_manager,
            config_snapshot=config_data,
        )
        service.run()


if __name__ == "__main__":
    main()
