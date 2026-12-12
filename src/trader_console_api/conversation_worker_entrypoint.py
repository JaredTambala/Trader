"""Serve durable research conversations with a separately deployed local worker."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
from typing import cast

from trader.runtime.operator_control import is_human_operator_principal
from trader_agents import checkpoint_dsn_from_env, open_postgres_checkpointer
from trader_agents.checkpointing.session_writer import SessionWriterBusyError
from trader_agents.contracts.authoring import AuthoringHostPolicy
from trader_mcp.catalogue.policy import load_local_environment
from trader_research.experiments.implementations.bundles import NUMERICAL_PACKAGES, capture_python_environment
from trader_research.governance import AgentBudget, ConversationBusy, ConversationConflict
from trader_research.infrastructure.postgres import (
    PostgresComponentDecisionStore, PostgresConversationStore, PostgresResearchArtifactStore,
)

from .configuration import ConsoleApiSettings
from .conversation_runtime import _connection, open_conversation_runtime
from .diagnostics import run_worker_command
from .repositories.agent_sessions_schema import INSTALL_PUBLIC_STATE_SQL
from .repositories.conversation_worker import ConversationWorkRepository


def load_policy(path: Path) -> AuthoringHostPolicy:
    """Read an explicit, closed deployment policy without implicit model or budget selection."""
    if path.stat().st_size > 65_536:
        raise ValueError("conversation policy exceeds 64 KiB")
    payload = json.loads(path.read_text(encoding="utf-8"))
    fields = {"model_profile_id", "validator_sha256", "budget", "python_quality_guide"}
    if not isinstance(payload, dict) or set(payload) != fields:
        raise ValueError("conversation policy requires exactly model, validator, budget and quality guide")
    if any(not isinstance(payload[name], str) for name in fields - {"budget"}):
        raise ValueError("conversation policy identities and quality guide must be strings")
    if not isinstance(payload["budget"], dict):
        raise ValueError("conversation policy budget must be an object")
    return AuthoringHostPolicy(**{**payload, "budget": AgentBudget.from_dict(payload["budget"])})


async def provision(*, settings: ConsoleApiSettings, checkpoint_dsn: str) -> None:
    """Install canonical stores explicitly before starting API or worker processes."""
    if not checkpoint_dsn.strip():
        raise ValueError("An explicit checkpoint DSN is required")
    artifacts = await asyncio.to_thread(PostgresResearchArtifactStore,
                                        dsn=settings.database_url.get_secret_value())
    artifacts.close()
    async with _connection(settings) as connection:
        PostgresComponentDecisionStore(connection).ensure_schema()
        PostgresConversationStore(connection).ensure_schema()
        connection.execute(INSTALL_PUBLIC_STATE_SQL)
    async with open_postgres_checkpointer(dsn=checkpoint_dsn, setup=True):
        pass


def _conversation_owner() -> str:
    owner = os.environ.get("TRADER_CONVERSATION_OWNER", "").strip()
    if not is_human_operator_principal(owner):
        raise ValueError("TRADER_CONVERSATION_OWNER must name the authenticated human owner")
    return owner


async def show_pending(policy: AuthoringHostPolicy, held: tuple[str, ...]) -> None:
    """Print the selected owner, scope, model and eligible work without claiming it or calling a provider."""
    owner = _conversation_owner()
    settings = ConsoleApiSettings.from_environment()
    async with _connection(settings) as connection:
        queue = ConversationWorkRepository(connection, requested_by=owner, scope_id=settings.scope.scope_id)
        candidates = queue.pending(held=held)
        more = len(candidates) == 100 and bool(queue.pending(after=candidates[-1], held=held, limit=1))
    try:
        captured = await asyncio.to_thread(capture_python_environment)
        versions = cast(dict[str, str], captured["distributions"])
        numerical_environment = {
            "available": True,
            "packages": {name: versions[name] for name in NUMERICAL_PACKAGES},
            "trader_code_digest": captured["trader_code_digest"],
        }
    except ValueError as error:
        numerical_environment = {"available": False, "reason": str(error)}
    print(json.dumps({"numerical_environment": numerical_environment, "owner": owner, "scope": settings.scope.scope_id, "model_profile_id": policy.model_profile_id,
                      "turn_budget": policy.budget.to_dict(), "eligible": candidates,
                      "more_eligible": more, "held": held}, indent=2))


async def run_worker(*, policy: AuthoringHostPolicy, env_path: Path, once: bool,
                     poll_seconds: float = 2, held: tuple[str, ...] = ()) -> None:
    """Poll the actual conversation ledger with host-owned identities and resources.

    A pass scans bounded keyset pages, so busy early conversations cannot starve
    later ones. Restart recovers the retained attempt; it does not create a new
    command, accept meaning, grant work authority or adopt an implementation.
    """
    if not 0.1 <= poll_seconds <= 300:
        raise ValueError("poll_seconds must be between 0.1 and 300")
    owner = _conversation_owner()
    checkpoint_dsn = checkpoint_dsn_from_env()
    settings = ConsoleApiSettings.from_environment()
    environment = load_local_environment(env_path)
    async with open_conversation_runtime(settings=settings, requested_by=owner, environment=environment,
        policy=policy, checkpoint_dsn=checkpoint_dsn, model_environment=os.environ) as worker:
        async with _connection(settings) as connection:
            repository = ConversationWorkRepository(connection, requested_by=owner, scope_id=settings.scope.scope_id)
            after = ""
            while True:
                pending = repository.pending(after=after, held=held)
                for identity in pending:
                    try:
                        await worker.run_pending(identity)
                    except (SessionWriterBusyError, ConversationBusy, ConversationConflict):
                        # A competing host or human revision won the existing
                        # claim; the next pass re-reads current durable state.
                        continue
                if pending:
                    after = pending[-1]
                    continue
                if once:
                    return
                after = ""
                await asyncio.sleep(poll_seconds)


def main(arguments: list[str] | None = None) -> None:
    """Provision explicitly or serve conversations using an explicit policy file."""
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--setup", action="store_true", help="install canonical schemas and exit; never execute research")
    mode.add_argument("--once", action="store_true", help="make one bounded-page pass over currently pending conversations")
    mode.add_argument("--show-pending", action="store_true", help="show the queue and model budget without executing work")
    parser.add_argument("--hold-conversation", action="append", default=[], metavar="ID",
                        help="leave this saved conversation untouched during this run; repeat for other IDs")
    parser.add_argument("--policy", type=Path, help="explicit JSON host policy required for execution")
    parser.add_argument("--env-file", type=Path, default=Path("local.env"))
    parser.add_argument("--poll-seconds", type=float, default=2)
    parser.add_argument("--log-level", choices=("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"))
    parser.add_argument("--log-format", choices=("human", "json"))
    options = parser.parse_args(arguments)
    if not options.setup and options.policy is None:
        parser.error("--policy is required for conversation execution")
    held = tuple(options.hold_conversation)
    if options.setup:
        def factory():
            return provision(settings=ConsoleApiSettings.from_environment(),
                             checkpoint_dsn=checkpoint_dsn_from_env())
    elif options.show_pending:
        def factory():
            return show_pending(load_policy(options.policy), held)
    else:
        policy = load_policy(options.policy)
        def factory():
            return run_worker(policy=policy, env_path=options.env_file,
                              once=options.once, poll_seconds=options.poll_seconds, held=held)
    run_worker_command(factory, level=options.log_level, format=options.log_format)


if __name__ == "__main__":
    main()
