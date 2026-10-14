"""Separate real API and canonical recovery processes for the human brief journey.

Authentication is an explicit loopback test identity. This helper never seeds a
brief, starts a worker, or makes deployment authentication claims.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys

from trader_console_api import create_app
from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.contracts import TraderPrincipal
from trader_research.foundation import json_payload_hash
from trader_research.governance import resolve_hypothesis_brief_handoff
from trader_research.infrastructure.postgres import PostgresResearchArtifactStore
from tests.cross_package.qualification.support.postgres_verification import (
    assert_verification_database, load_test_settings,
)


class HumanAuthentication:
    """Supply the named test human through the real application's composition seam."""

    async def authenticate(self, request: object) -> TraderPrincipal:
        """Return test-owned human identity independently of request content."""
        del request
        return TraderPrincipal(principal_id="human:brief-browser")


def _dsn() -> str:
    settings = load_test_settings()
    if settings is None:
        raise RuntimeError("Human brief journey requires guarded PG_TEST_* settings")
    assert_verification_database(settings)
    return settings.conninfo()


def api() -> None:
    """Start the actual Console app; schema installation belongs to the test runner."""
    import uvicorn

    settings = ConsoleApiSettings.from_environment({
        "TRADER_CONSOLE_DATABASE_URL": _dsn(),
        "TRADER_CONSOLE_SCOPE_ID": os.environ["HYPOTHESIS_CONSOLE_SCOPE"],
        "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest",
    })
    uvicorn.run(create_app(settings, authentication_provider=HumanAuthentication()),
                host="127.0.0.1", port=int(os.environ["HYPOTHESIS_CONSOLE_API_PORT"]))


def verify() -> None:
    """Resolve only browser-created exact revisions in a fresh Research process."""
    receipt = json.loads(Path(os.environ["HYPOTHESIS_CONSOLE_RECEIPT"]).read_text())
    store = PostgresResearchArtifactStore(dsn=_dsn(), ensure_schema=False)
    verified = []
    try:
        for response in receipt["revisions"]:
            brief = response["hypothesis_brief"]
            handoff = response["downstream_handoff"]
            record = store.load_artifact_record("hypothesis_card", brief["artifact_id"])
            assert record.payload["revision"] == brief["revision"]
            assert record.payload["status"] == brief["status"]
            assert record.payload["question"] == brief["question"]
            assert record.requested_by == record.actor == "human:brief-browser"
            assert json_payload_hash(record.payload) == handoff["brief_ref"]["metadata"]["payload_sha256"]
            for role in handoff["target_roles"]:
                resolved = resolve_hypothesis_brief_handoff(handoff=handoff, recipient=role, artifact_store=store)
                assert resolved.ok, resolved.errors
                assert resolved.data["hypothesis_brief"] == record.payload
            verified.append({"artifact_id": record.artifact_id, "payload_sha256": record.source_hash,
                             "revision": brief["revision"], "status": brief["status"]})
    finally:
        store.close()
    print(json.dumps(verified, sort_keys=True))


if __name__ == "__main__":
    {"api": api, "verify": verify}[sys.argv[1]]()
