"""Fresh-process terminal replay with fail-on-call model and tool sentinels."""

import argparse
import asyncio
import json
from pathlib import Path
import re

from psycopg.conninfo import make_conninfo

from trader_agents import (
    AgentEventEmitter,
    StructuredModelRunner,
    development_model_profiles,
)
from trader_agents import first_slice_programs, open_postgres_checkpointer
from trader_research.governance import ResearchSession
from tests.cross_package.qualification.support.development_postgres import (
    development_settings,
)
from tests.cross_package.qualification.support.local_data_loop import (
    compose_data_runtime,
)


class NoExternalWork:
    """Fail immediately if terminal replay attempts model or MCP work."""

    read_timeout_seconds = 180

    async def complete_json(self, request):
        """Reject any model invocation during the replay-only proof."""
        raise AssertionError("terminal replay attempted inference")

    async def list_tools(self):
        """Reject any capability discovery during terminal replay."""
        raise AssertionError("terminal replay attempted MCP discovery")

    async def call_tool(self, name, arguments):
        """Reject any MCP effect or read during terminal replay."""
        raise AssertionError("terminal replay attempted an MCP call")


async def replay(session: ResearchSession, schema: str):
    """Reopen the actual owned checkpoint with the same production identities."""
    if re.fullmatch(r"local_data_loop_[0-9a-f]{32}", schema) is None:
        raise ValueError("replay requires the exact fixture-owned schema")
    settings = development_settings()
    if settings is None:
        raise ValueError("replay requires an owned development database")
    dsn = make_conninfo(**settings, options=f"-c search_path={schema}")
    profiles = development_model_profiles()
    profiles.get(session.model_profile_id)
    programs = first_slice_programs(model_profile_id=session.model_profile_id)
    sentinel = NoExternalWork()
    async with open_postgres_checkpointer(dsn=dsn) as checkpointer:
        runtime = compose_data_runtime(
            coordinator_client=sentinel,
            data_client=sentinel,
            strategy_client=sentinel,
            model_runner=StructuredModelRunner(sentinel),
            programs=programs,
            profiles=profiles,
            checkpointer=checkpointer,
            emitter=AgentEventEmitter(),
        )
        return await runtime.start(session)


def main():
    """Read public session inputs; credentials stay in the guarded private manifest."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument("--schema", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    session = ResearchSession.from_dict(json.loads(args.session.read_text()))
    result = asyncio.run(replay(session, args.schema))
    args.output.write_text(json.dumps(result.model_dump(mode="json"), indent=2) + "\n")


if __name__ == "__main__":
    main()
