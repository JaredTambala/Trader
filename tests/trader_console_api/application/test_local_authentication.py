"""Supported local human authentication composition contracts.

Subject: Loopback credential composition and HTTP identity/isolation checks.
Level: Application contract with real FastAPI authentication and HTTP Basic parsing.
Collaborators: In-memory ASGI transport and a recording owner/scope service; no database.
Guarantees: Exact deployment principal, missing/invalid credential denial, host/origin
isolation, no fixture identity fallback, and stable credentials across app recreation.
Non-goals: Remote IAM, broker operations, native browser dialog and persistent service ownership.
"""

import base64

from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
import pytest

from trader_console_api import ConsoleApiSettings, ConsoleScope, create_app
from trader_console_api.configuration import ConsoleConfigurationError
from trader_console_api.routers.hypothesis_briefs import get_hypothesis_brief_service

PASSWORD = "sufficiently-long-generated-test-secret-1"
ORIGIN = "http://127.0.0.1:8001"


def settings(**overrides: str) -> ConsoleApiSettings:
    """Normalize an isolated process environment with an explicitly named human."""
    values = {
        "TRADER_CONSOLE_DATABASE_URL": "postgresql://unused/test",
        "TRADER_CONSOLE_SCOPE_ID": "local-research",
        "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest",
        "TRADER_CONSOLE_LOCAL_AUTH_PRINCIPAL_ID": "human:jared",
        "TRADER_CONSOLE_LOCAL_AUTH_PASSWORD": PASSWORD,
        "TRADER_CONSOLE_LOCAL_AUTH_SCOPE_ID": "local-research",
        "TRADER_CONSOLE_LOCAL_AUTH_API_ORIGIN": ORIGIN,
        "TRADER_CONSOLE_LOCAL_AUTH_BROWSER_ORIGIN": "http://127.0.0.1:3000",
    }
    values.update(overrides)
    return ConsoleApiSettings.from_environment(values)


def client(**overrides: str) -> TestClient:
    """Build a real HTTP app without entering database lifespan."""
    return TestClient(create_app(settings(**overrides)), base_url=ORIGIN)


def test_missing_and_invalid_credentials_fail_closed_without_status_prompt() -> None:
    """Only explicit sign-in prompts; protected routes always deny unverified identity."""
    http = client()
    status = http.get("/api/authentication")
    assert status.json() == {
        "authenticated": False,
        "principal_id": None,
        "scope_id": None,
    }
    assert "www-authenticate" not in status.headers
    for authorization in (
        None,
        "Bearer fake",
        "Basic !!!",
        "Basic /w==",
        "Basic " + base64.b64encode(b"jared:wrong").decode(),
    ):
        headers = {} if authorization is None else {"Authorization": authorization}
        response = http.get("/api/hypothesis-briefs", headers=headers)
        assert response.status_code == 401
        assert response.headers["www-authenticate"].startswith("Basic ")
        assert PASSWORD not in response.text
    challenge = http.get("/api/authentication?sign_in=true")
    assert challenge.status_code == 401
    assert "www-authenticate" in challenge.headers


def test_configured_login_opens_the_existing_owner_account() -> None:
    """A renamed login keeps the owner identity and refuses the previous username."""
    http = client(TRADER_CONSOLE_LOCAL_AUTH_USERNAME="reviewer")
    response = http.get("/api/authentication", auth=("reviewer", PASSWORD))
    assert response.json()["principal_id"] == "human:jared"
    assert http.get("/api/authentication?sign_in=true", auth=("jared", PASSWORD)).status_code == 401


def test_sign_in_and_app_restart_resolve_exact_human_and_scope() -> None:
    """A persisted deployment credential survives app recreation without a fixture fallback."""
    for _ in range(2):
        http = client()
        response = http.get("/api/authentication", auth=("jared", PASSWORD))
        assert response.json() == {
            "authenticated": True,
            "principal_id": "human:jared",
            "scope_id": "local-research",
        }
        assert response.headers["cache-control"] == "no-store"
        redirect = http.get(
            "/api/authentication?sign_in=true",
            auth=("jared", PASSWORD),
            follow_redirects=False,
        )
        assert redirect.status_code == 303 and redirect.headers["location"] == "/"
        assert (
            http.get(
                "/api/authentication?sign_in=true", auth=("someone-else", PASSWORD)
            ).status_code
            == 401
        )


@pytest.mark.parametrize(
    "headers",
    [
        {"Host": "attacker.example:8001"},
        {"Origin": "https://attacker.example"},
        {"Origin": "http://127.0.0.1:3001"},
        {"Origin": "null"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
    ],
)
def test_foreign_hosts_and_browser_contexts_cannot_reuse_credentials(
    headers: dict[str, str],
) -> None:
    """Cached Basic credentials cannot authorize another site or a DNS-rebound hostname."""
    http = client()
    for method, path in (
        ("GET", "/api/authentication"),
        ("POST", "/api/hypothesis-briefs"),
    ):
        assert (
            http.request(
                method, path, auth=("jared", PASSWORD), headers=headers, json={}
            ).status_code
            == 403
        )


def test_authenticated_human_route_preserves_owner_and_scope_and_denies_other_user() -> (
    None
):
    """Normal human reads receive the exact server identity rather than client-selected authority."""
    from trader_console_api.hypothesis_brief_contracts import (
        HypothesisBriefListResponse,
    )

    class OwnerService:
        async def list(self, principal, *, limit, offset):
            assert principal.principal_id == "human:jared"
            return HypothesisBriefListResponse(
                items=(),
                page={"limit": limit, "offset": offset, "total": 0, "has_more": False},
            )

    http = client()
    http.app.dependency_overrides[get_hypothesis_brief_service] = lambda: OwnerService()
    response = http.get(
        "/api/hypothesis-briefs?scope_id=other&principal_id=human:other",
        auth=("jared", PASSWORD),
    )
    assert response.status_code == 200
    assert http.app.state.scope.scope_id == "local-research"
    assert (
        http.get("/api/hypothesis-briefs", auth=("other", PASSWORD)).status_code == 401
    )


@pytest.mark.parametrize(
    "overrides",
    [
        {"TRADER_CONSOLE_LOCAL_AUTH_PRINCIPAL_ID": "agent:data"},
        {"TRADER_CONSOLE_LOCAL_AUTH_PRINCIPAL_ID": "mcp:research"},
        {"TRADER_CONSOLE_LOCAL_AUTH_PRINCIPAL_ID": "human:jar ed"},
        {"TRADER_CONSOLE_LOCAL_AUTH_PRINCIPAL_ID": "human:jar\ted"},
        {"TRADER_CONSOLE_LOCAL_AUTH_PASSWORD": "has space"},
        {"TRADER_CONSOLE_LOCAL_AUTH_PASSWORD": "control\x7f"},
        {"TRADER_CONSOLE_LOCAL_AUTH_PASSWORD": "nonascii\u00e9"},
        {"TRADER_CONSOLE_LOCAL_AUTH_API_ORIGIN": "http://0.0.0.0:8001"},
        {"TRADER_CONSOLE_LOCAL_AUTH_BROWSER_ORIGIN": "https://remote.example:443"},
    ],
)
def test_invalid_local_authentication_configuration_is_rejected(
    overrides: dict[str, str],
) -> None:
    """Local auth rejects agent identities, invalid password characters and remote bindings."""
    with pytest.raises(ValidationError):
        settings(**overrides)


def test_partial_scope_mismatch_and_ambiguous_composition_fail_closed() -> None:
    """Misconfigured credential scope never falls back to a different identity/provider."""
    with pytest.raises(ConsoleConfigurationError):
        settings(TRADER_CONSOLE_LOCAL_AUTH_PASSWORD="")
    with pytest.raises(ValueError, match="scope must match"):
        create_app(settings(TRADER_CONSOLE_LOCAL_AUTH_SCOPE_ID="other"))
    with pytest.raises(ValueError, match="Choose local"):
        create_app(settings(), authentication_provider=object())
    assert PASSWORD not in repr(settings())
    assert PASSWORD not in settings().model_dump_json()


def test_unconfigured_normal_application_keeps_protected_routes_closed() -> None:
    """Absent local settings retain the existing protected-route denial."""
    scope = ConsoleScope(
        scope_id="local",
        display_name="Local",
        environment="backtest",
        broker_account_binding="not_applicable",
    )
    app = create_app(ConsoleApiSettings(database_url=SecretStr("unused"), scope=scope))
    assert TestClient(app).get("/api/hypothesis-briefs").status_code == 401


def test_forwarded_identity_and_host_headers_are_not_authentication_authority() -> None:
    """A proxy-like identity assertion cannot forge a local human credential or valid host."""
    http = client()
    forged = {
        "X-Forwarded-Host": "127.0.0.1:8001",
        "X-Forwarded-User": "human:jared",
        "X-Forwarded-For": "127.0.0.1",
    }
    assert http.get("/api/hypothesis-briefs", headers=forged).status_code == 401
    assert (
        http.get(
            "/api/authentication",
            auth=("jared", PASSWORD),
            headers={**forged, "Host": "foreign.example:8001"},
        ).status_code
        == 403
    )


def test_cli_rejects_remote_or_mismatched_local_bindings(monkeypatch) -> None:
    """Normal entrypoint cannot expose the local Basic provider on a remote interface."""
    from trader_console_api.application import main

    monkeypatch.setattr(ConsoleApiSettings, "from_environment", lambda: settings())
    for arguments in (["--host", "0.0.0.0"], ["--port", "9000"]):
        with pytest.raises(SystemExit) as failure:
            main(arguments)
        assert failure.value.code == 1


def test_generated_credentials_are_private_persistent_and_not_printed(
    tmp_path, capsys
) -> None:
    """Setup creates an owner-only credential once without disclosing it to logs/stdout."""
    from trader_console_api.authentication import write_local_auth_environment

    output = tmp_path / "auth.env"
    arguments = dict(
        principal_id="human:jared",
        scope_id="local-research",
        api_origin=ORIGIN,
        browser_origin="http://127.0.0.1:3000",
    )
    write_local_auth_environment(output, **arguments)
    original = output.read_text()
    assert output.stat().st_mode & 0o777 == 0o600
    assert "export TRADER_CONSOLE_LOCAL_AUTH_PASSWORD=" in original
    assert capsys.readouterr().out == ""
    with pytest.raises(FileExistsError):
        write_local_auth_environment(output, **arguments)
    assert output.read_text() == original


def test_invalid_password_is_hidden_in_validation_errors() -> None:
    """Configuration failures can be reported without displaying submitted credentials."""
    marker = "private password marker"
    with pytest.raises(ValidationError) as failure:
        settings(TRADER_CONSOLE_LOCAL_AUTH_PASSWORD=marker)
    assert marker not in str(failure.value)


def test_explicit_short_local_password_authenticates_exact_human() -> None:
    """A chosen short password authenticates only the configured user and exact password."""
    http = client(TRADER_CONSOLE_LOCAL_AUTH_PASSWORD="admin")
    response = http.get("/api/authentication", auth=("jared", "admin"))
    assert response.status_code == 200
    assert response.json()["principal_id"] == "human:jared"
    assert http.get("/api/hypothesis-briefs", auth=("jared", "wrong")).status_code == 401
    assert http.get("/api/hypothesis-briefs", auth=("other", "admin")).status_code == 401
