"""Actual loopback Console API process for prospective-protocol browser qualification."""

import os

from trader_console_api import create_app
from trader_console_api.configuration import ConsoleApiSettings
from trader_console_api.contracts import TraderPrincipal
from tests.cross_package.qualification.support.postgres_verification import assert_verification_database, load_test_settings


class ProtocolHumanAuthentication:
    """Provide one fixed test human independently of browser request content."""

    async def authenticate(self, request: object) -> TraderPrincipal:
        """Return the owner of the seeded prospective proposal."""
        del request
        return TraderPrincipal(principal_id="operator:jared")


def main() -> None:
    """Run actual application wiring against the explicitly guarded test database."""
    import uvicorn
    profile = load_test_settings()
    if profile is None:
        raise RuntimeError("Protocol review browser qualification requires guarded PG_TEST_*")
    assert_verification_database(profile)
    settings = ConsoleApiSettings.from_environment({"TRADER_CONSOLE_DATABASE_URL": profile.conninfo(),
        "TRADER_CONSOLE_SCOPE_ID": "test-protocol", "TRADER_CONSOLE_SCOPE_ENVIRONMENT": "backtest"})
    uvicorn.run(create_app(settings, authentication_provider=ProtocolHumanAuthentication()),
                host="127.0.0.1", port=int(os.environ["PROTOCOL_CONSOLE_API_PORT"]))


if __name__ == "__main__":
    main()
