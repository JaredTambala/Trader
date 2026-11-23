"""Explicit single-human HTTP Basic composition for loopback Console deployments."""

from __future__ import annotations

import base64
import binascii
import os
from pathlib import Path
import secrets
import shlex
from hmac import compare_digest
from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from .contracts import TraderPrincipal


class LocalAuthenticationSettings(BaseModel):
    """Bind a deployment secret to an exact human and one local scope.

    Attributes:
        principal_id: Exact human:/operator: identity retained by existing services.
        password: Operator-configured local secret; never public configuration.
        scope_id: Scope for which this credential may authenticate.
        api_origin: Exact loopback API origin, including port.
        browser_origin: Exact loopback frontend origin, including port.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    principal_id: str
    username: str | None = Field(default=None, min_length=1, max_length=200, pattern=r"^[!-9;-~]+$")
    password: SecretStr
    scope_id: str
    api_origin: str
    browser_origin: str

    @field_validator("principal_id")
    @classmethod
    def validate_principal(cls, value: str) -> str:
        """Require an exact explicit human namespace, never a fixture fallback."""
        if (
            not value.startswith(("human:", "operator:"))
            or not value.partition(":")[2].strip()
            or ":" in value.partition(":")[2]
        ):
            raise ValueError(
                "Local authentication requires an exact human:/operator: principal"
            )
        if (
            len(value) > 200
            or value != value.strip()
            or not value.isascii()
            or any(ord(char) <= 32 or ord(char) == 127 for char in value)
        ):
            raise ValueError(
                "Local principal must be an ASCII identity of at most 200 characters"
            )
        return value

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: SecretStr) -> SecretStr:
        """Accept an explicitly chosen nonempty printable ASCII local password."""
        secret = value.get_secret_value()
        if (
            not secret
            or any(not 33 <= ord(char) <= 126 for char in secret)
        ):
            raise ValueError(
                "Local password must contain nonempty printable ASCII characters without spaces"
            )
        return value

    @field_validator("api_origin", "browser_origin")
    @classmethod
    def validate_origin(cls, value: str) -> str:
        """Allow exact loopback HTTP origins only, without URL credentials or paths."""
        parsed = urlsplit(value)
        if (
            parsed.scheme != "http"
            or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
            or parsed.username
            or parsed.password
            or parsed.path
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "Local authentication origins must be exact loopback HTTP origins"
            )
        if parsed.port is None:
            raise ValueError(
                "Local authentication origins must include an explicit port"
            )
        return value


class LocalBasicAuthenticationProvider:
    """Verify one deployment credential without granting agent or broker authority.

    Only explicitly configured Host and Origin values are admitted. Browser
    cross-site requests fail even when HTTP Basic credentials have been cached.
    Forwarded headers never supply identity, host, origin or scope authority.
    """

    def __init__(self, settings: LocalAuthenticationSettings, scope_id: str) -> None:
        if settings.scope_id != scope_id:
            raise ValueError(
                "Local authentication scope must match the configured Console scope"
            )
        self.settings = settings
        self._origins = {settings.api_origin, settings.browser_origin}
        self._hosts = {urlsplit(origin).netloc for origin in self._origins}

    async def authenticate(self, request: Request) -> TraderPrincipal:
        """Resolve exact identity or reject invalid credentials and foreign browser contexts."""
        if (
            request.headers.get("host") not in self._hosts
            or request.headers.get("origin", self.settings.browser_origin)
            not in self._origins
            or request.headers.get("sec-fetch-site")
            not in {None, "none", "same-origin"}
        ):
            raise HTTPException(
                403, "Local Console host and browser origin are required"
            )
        authorization = request.headers.get("authorization", "")
        scheme, _, encoded = authorization.partition(" ")
        try:
            decoded = base64.b64decode(encoded, validate=True).decode("ascii")
            username, separator, password = decoded.partition(":")
            username_matches = compare_digest(
                username, self.settings.username or self.settings.principal_id.partition(":")[2]
            )
            valid = (
                scheme.lower() == "basic"
                and bool(separator)
                and username_matches
                and compare_digest(password, self.settings.password.get_secret_value())
            )
        except (ValueError, binascii.Error, UnicodeError):
            valid = False
        if not valid:
            raise HTTPException(
                401,
                "Human authentication is required",
                headers={
                    "WWW-Authenticate": 'Basic realm="Trader Console", charset="UTF-8"',
                    "Cache-Control": "no-store",
                },
            )
        return TraderPrincipal(principal_id=self.settings.principal_id)


def write_local_auth_environment(
    path: Path,
    *,
    principal_id: str,
    scope_id: str,
    api_origin: str,
    browser_origin: str,
) -> None:
    """Create a private, sourceable local credential file without printing secrets.

    The generated random password persists across process restarts. Creation is
    exclusive with owner-only permissions; an existing credential is never rotated
    implicitly. The caller deliberately loads this file into the API environment.

    Raises:
        FileExistsError: If the credential file already exists.
        ValueError: If the requested identity/origins violate local auth policy.
    """
    settings = LocalAuthenticationSettings(
        principal_id=principal_id,
        password=SecretStr(secrets.token_urlsafe(32)),
        scope_id=scope_id,
        api_origin=api_origin,
        browser_origin=browser_origin,
    )
    values = settings.model_dump(exclude_none=True)
    values["password"] = settings.password.get_secret_value()
    content = "".join(
        f"export TRADER_CONSOLE_LOCAL_AUTH_{name.upper()}={shlex.quote(value)}\n"
        for name, value in values.items()
    )
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as output:
        output.write(content)
