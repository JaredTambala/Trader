"""Exercise the checkout strategy example through the public cycle entry point.

Subject: The external authoring example and its no-op configuration.
Level: Local subprocess integration.
Collaborators: Real strategy host, risk pipeline, static bar, no-op broker and store.
Guarantees: One scoped AAPL buy reaches the broker boundary and the cycle succeeds.
Non-goals: Broker fills, durable persistence and paper account recovery.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys


def test_demo_evaluates_one_buy_through_the_noop_cycle() -> None:
    """The checked-in script produces a validated order with no broker response."""
    repository = Path(__file__).resolve().parents[3]
    result = subprocess.run(
        [sys.executable, "external_strategy_demo.py"],
        cwd=repository,
        env={**os.environ, "TRADER_LOG_FORMAT": "json", "TRADER_LOG_LEVEL": "INFO"},
        capture_output=True,
        check=True,
        text=True,
        timeout=30,
    )
    events = [json.loads(line) for line in result.stderr.splitlines() if line.startswith("{")]
    summaries = [item for item in events if item["event"] == "trader.cycle.stream_pipeline.cycle_order_summary"]
    assert len(summaries) == 1
    summary = summaries[0]
    assert summary["fields"]["orders_emitted"] == 1
    assert summary["fields"]["orders_validated"] == 1
    assert summary["fields"]["orders_submitted"] == 1
    assert summary["fields"]["broker_responses"] == 0

    submitted = [
        item["fields"] for item in events
        if item["event"] == "trader.cycle.order_status" and item["fields"]["status"] == "submitted"
    ]
    assert [(row["symbol"], row["side"], row["qty"]) for row in submitted] == [("AAPL", "buy", 1.0)]
    assert summary["correlation"]["cycle_id"] in result.stdout
    assert "status='success'" in result.stdout
