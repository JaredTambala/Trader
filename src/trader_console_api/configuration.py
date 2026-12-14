"""Normalized server-owned configuration for the Trader Console API."""

from __future__ import annotations

from collections.abc import Mapping
import json
import os
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

from .investigation_editors import InvestigationEditors
from .authentication import LocalAuthenticationSettings
from .contracts import BrokerAccountBinding, ConsoleEnvironment, ConsoleScope


class ConsoleConfigurationError(RuntimeError):
    """Raised when required server configuration is absent."""


class ConsoleApiSettings(BaseModel):
    """Validated process settings for one isolated Console scope.

    Attributes:
        local_authentication: Optional explicit loopback human credential and scope binding.
        database_url: Local DSN baseline or value supplied by deployment
            composition. It is never part of a response model.
        scope: Safe server-owned scope description.
        pool_min_size: Connections opened when the pool starts.
        pool_max_size: Hard upper bound for pooled connections.
        pool_timeout_seconds: Maximum request wait for a connection.
        pool_open_timeout_seconds: Maximum initial pool-open wait.
        pool_close_timeout_seconds: Maximum graceful pool-close wait.
        statement_timeout_ms: PostgreSQL statement timeout applied locally to
            every repository transaction.
        research_code_identity: Trusted source identity shared with the Research worker.
        research_environment_identity: Trusted execution environment identity shared
            with the Research worker. Both identities are required for human execution.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    local_authentication: LocalAuthenticationSettings | None = None
    database_url: SecretStr
    scope: ConsoleScope
    pool_min_size: int = Field(default=1, ge=1, le=16)
    pool_max_size: int = Field(default=4, ge=1, le=32)
    pool_timeout_seconds: float = Field(default=3.0, gt=0, le=60)
    pool_open_timeout_seconds: float = Field(default=10.0, gt=0, le=120)
    pool_close_timeout_seconds: float = Field(default=5.0, gt=0, le=60)
    statement_timeout_ms: int = Field(default=10_000, ge=100, le=60_000)
    research_code_identity: str | None = Field(default=None, min_length=1, max_length=500)
    research_environment_identity: str | None = Field(default=None, min_length=1, max_length=500)
    component_corpus_path: Path | None = None
    source_review_path: Path | None = None
    source_attachment_root: Path | None = None
    book_library_dsn: SecretStr | None = None
    research_editor_ports: dict[str, Annotated[int, Field(strict=True, ge=1024, le=65535)]] = Field(default_factory=dict)
    research_editor_owner: str | None = None
    research_editor_source_root: Path | None = None
    research_editor_workspaces: dict[str, Path] = Field(default_factory=dict)
    research_draft_image: str | None = None
    equity_calendar_path: str | None = Field(default=None, min_length=1, max_length=1000)

    @model_validator(mode="after")
    def validate_pool_bounds(self) -> ConsoleApiSettings:
        """Reject a minimum pool size larger than its hard cap."""
        if self.pool_min_size > self.pool_max_size:
            raise ValueError("pool_min_size must not exceed pool_max_size")
        if any(not key or key.strip() != key for key in self.research_editor_ports):
            raise ValueError("An editor requires an exact conversation identity")
        if len(set(self.research_editor_ports.values())) != len(self.research_editor_ports):
            raise ValueError("Each investigation editor requires its own local port")
        if self.research_editor_source_root is not None and not self.research_editor_source_root.is_absolute():
            raise ValueError("The local investigation source root must be absolute")
        roots = [self.research_editor_source_root] if self.research_editor_source_root else []
        for identity, directory in self.research_editor_workspaces.items():
            if not roots or identity not in self.research_editor_ports or directory.resolve() != directory:
                raise ValueError("Each writable workspace requires an editor, source root and absolute directory")
            if any(directory.is_relative_to(root.resolve()) or root.resolve().is_relative_to(directory) for root in roots):
                raise ValueError("Writable investigation workspaces must be separate from each other and checked sources")
            roots.append(directory)
        pool = self.investigation_editors()
        if pool and any(key not in self.research_editor_workspaces for key in pool.slots):
            raise ValueError("Every pooled editor requires a private writable workspace.")
        return self

    def investigation_editors(self) -> InvestigationEditors | None:
        """Resolve only explicitly configured local editor slots for the selected scope."""
        slots = tuple(sorted(key for key in self.research_editor_ports if key.startswith("slot_")))
        if not slots:
            return None
        if not self.research_editor_owner or not self.research_editor_source_root:
            raise ValueError("Pooled editors require an explicit owner and checked source root.")
        return InvestigationEditors(self.research_editor_owner, self.scope.scope_id,
                                    self.research_editor_source_root, slots)

    @classmethod
    def from_environment(
        cls,
        environment: Mapping[str, str] | None = None,
    ) -> ConsoleApiSettings:
        """Build settings from the local environment configuration baseline.

        Args:
            environment: Optional mapping used instead of ``os.environ``.

        Returns:
            Fully normalized immutable settings.

        Raises:
            ConsoleConfigurationError: If a required setting is missing.
            ValueError: If a supplied setting violates the typed contract.
        """
        values = os.environ if environment is None else environment
        database_url = _required(values, "TRADER_CONSOLE_DATABASE_URL")
        scope_id = _required(values, "TRADER_CONSOLE_SCOPE_ID")
        scope_environment = ConsoleEnvironment(
            _required(values, "TRADER_CONSOLE_SCOPE_ENVIRONMENT")
        )
        broker_binding = (
            BrokerAccountBinding.CONFIGURED
            if scope_environment is ConsoleEnvironment.PAPER
            else BrokerAccountBinding.NOT_APPLICABLE
        )
        scope = ConsoleScope(
            scope_id=scope_id,
            display_name=values.get("TRADER_CONSOLE_SCOPE_DISPLAY_NAME", scope_id),
            environment=scope_environment,
            broker_account_display_label=values.get(
                "TRADER_CONSOLE_BROKER_ACCOUNT_DISPLAY_LABEL"
            ),
            broker_account_binding=broker_binding,
            presentation_timezone=values.get(
                "TRADER_CONSOLE_PRESENTATION_TIMEZONE", "UTC"
            ),
        )
        auth_names = ("PRINCIPAL_ID", "PASSWORD", "SCOPE_ID", "API_ORIGIN", "BROWSER_ORIGIN")
        auth_values = {name.lower(): values.get(f"TRADER_CONSOLE_LOCAL_AUTH_{name}", "") for name in auth_names}
        local_authentication = None
        username = values.get("TRADER_CONSOLE_LOCAL_AUTH_USERNAME")
        if any(auth_values.values()) or username is not None:
            if not all(auth_values.values()):
                raise ConsoleConfigurationError("All TRADER_CONSOLE_LOCAL_AUTH settings must be supplied together")
            local_authentication = LocalAuthenticationSettings.model_validate({**auth_values, "username": username})
        book_library_dsn = values.get("TRADER_CONSOLE_BOOK_LIBRARY_DSN")
        return cls(
            local_authentication=local_authentication,
            database_url=SecretStr(database_url),
            scope=scope,
            research_code_identity=values.get("TRADER_CONSOLE_RESEARCH_CODE_IDENTITY", "").strip() or None,
            research_environment_identity=values.get("TRADER_CONSOLE_RESEARCH_ENVIRONMENT_IDENTITY", "").strip() or None,
            book_library_dsn=SecretStr(book_library_dsn) if book_library_dsn else None,
            component_corpus_path=_path(values, "TRADER_MCP_COMPONENT_CORPUS_PATH"),
            source_review_path=_path(values, "TRADER_CONSOLE_SOURCE_REVIEW_PATH"),
            source_attachment_root=_path(values, "TRADER_CONSOLE_SOURCE_ATTACHMENT_ROOT"),
            research_editor_owner=values.get("TRADER_CONSOLE_RESEARCH_EDITOR_OWNER"),
            research_editor_ports=json.loads(values.get("TRADER_CONSOLE_RESEARCH_EDITOR_PORTS") or "{}"),
            research_editor_source_root=_path(values, "TRADER_CONSOLE_RESEARCH_EDITOR_SOURCE_ROOT"),
            research_editor_workspaces=json.loads(values.get("TRADER_CONSOLE_RESEARCH_EDITOR_WORKSPACES") or "{}"),
            research_draft_image=values.get("TRADER_CONSOLE_RESEARCH_DRAFT_IMAGE") or None,
            equity_calendar_path=values.get("TRADER_CONSOLE_EQUITY_CALENDAR_PATH", "").strip() or None,
            pool_min_size=_integer(values, "TRADER_CONSOLE_POOL_MIN_SIZE", 1),
            pool_max_size=_integer(values, "TRADER_CONSOLE_POOL_MAX_SIZE", 4),
            pool_timeout_seconds=_number(
                values, "TRADER_CONSOLE_POOL_TIMEOUT_SECONDS", 3.0
            ),
            pool_open_timeout_seconds=_number(
                values, "TRADER_CONSOLE_POOL_OPEN_TIMEOUT_SECONDS", 10.0
            ),
            pool_close_timeout_seconds=_number(
                values, "TRADER_CONSOLE_POOL_CLOSE_TIMEOUT_SECONDS", 5.0
            ),
            statement_timeout_ms=_integer(
                values, "TRADER_CONSOLE_STATEMENT_TIMEOUT_MS", 10_000
            ),
        )


def _path(environment: Mapping[str, str], name: str) -> Path | None:
    value = environment.get(name)
    return Path(value) if value else None


def _required(environment: Mapping[str, str], name: str) -> str:
    value = environment.get(name, "").strip()
    if not value:
        raise ConsoleConfigurationError(f"{name} must be set for Console API startup")
    return value


def _integer(environment: Mapping[str, str], name: str, default: int) -> int:
    value = environment.get(name)
    try:
        return default if value is None else int(value)
    except ValueError as exc:
        raise ConsoleConfigurationError(f"{name} must be an integer") from exc


def _number(environment: Mapping[str, str], name: str, default: float) -> float:
    value = environment.get(name)
    try:
        return default if value is None else float(value)
    except ValueError as exc:
        raise ConsoleConfigurationError(f"{name} must be a number") from exc
