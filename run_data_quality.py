"""External entrypoint for data quality checks."""

from __future__ import annotations

import argparse

from dotenv import load_dotenv
from trader_logging import RuntimeLogger, resolve_config
from trader.market_data.diagnostics import data_logging, emit

from trader.config import load_yaml_config
from trader.market_data.quality.stored import run_data_quality, write_data_quality_report
from trader.market_data.quality.cli import render_data_quality_cli_json


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check market data timestamp gaps.")
    parser.add_argument("config", help="Path to the YAML configuration file.")
    parser.add_argument("--output-json", help="Optional path for a JSON data-quality report.")
    parser.add_argument("--json", action="store_true", help="Emit a stable tool JSON envelope to stdout.")
    parser.add_argument("--log-level", choices=("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"))
    parser.add_argument("--log-format", choices=("human", "json"))
    return parser.parse_args()


def main() -> None:
    load_dotenv(".env")
    args = _parse_args()
    config_data = load_yaml_config(args.config)
    settings = config_data.get("logging") or {}
    logger = RuntimeLogger("trader.market_data", resolve_config(
        level=args.log_level or settings.get("level"), format=args.log_format or settings.get("format")))
    with data_logging(logger):
        try:
            report = run_data_quality(config_data)
            output_path = None
            if args.output_json:
                output_path = str(write_data_quality_report(report, args.output_json))
                emit("data.quality.report_written", "Data quality report file written")
            if args.json:
                print(
                    render_data_quality_cli_json(
                        report,
                        report_path=output_path,
                    )
                )
        except Exception:
            emit("data.command.failed", "Data command failed; inspect configuration and provider/store availability",
                 level="ERROR", reason="command_failed")
            raise SystemExit(1) from None


if __name__ == "__main__":
    main()
