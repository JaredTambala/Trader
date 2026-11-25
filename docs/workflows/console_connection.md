# Open the local Trader Console

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

Open **Connection** to answer two questions about the system in front of you. Which environment is the browser showing? Can its API read a compatible PostgreSQL database? The local demo gives you a known answer to both. It creates a synthetic environment with an empty trading inventory. You can finish this tutorial without loading prices, starting a worker or connecting a broker account.

## Start the demo database and API

Open a terminal at the root of a Trader checkout. You need Docker with Compose, Python 3.12 and `uv`. The demo has its own PostgreSQL service on loopback port `55432`. If that port is occupied, use the [demo runbook's port override](../_examples/console_demo/README.md#start) so the database and both Python commands use the same port.

<!-- verified: integration:console tests/cross_package/workflows/test_console_demo_postgres.py -->
```bash
docker compose -f examples/console_demo/compose.yml up -d --wait
uv run --extra console python -m examples.console_demo bootstrap
uv run --extra console python -m examples.console_demo api
```

Compose waits for PostgreSQL to accept connections. Bootstrap then installs the tables and views that the Console API expects to read. On a fresh demo volume those structures exist even though there are no trading rows. The last command starts the HTTP API on `127.0.0.1:8001`. Leave it running in this terminal.

## Open the browser

Open a second terminal at the same checkout. The frontend uses Node **24.20.0** and npm **11.19.0**. Activate those versions before installing the locked frontend dependencies. The [frontend setup](../_packages/trader_console/README.md#start-the-screen) gives the user-local installation steps.

<!-- verified: integration:console tests/cross_package/workflows/test_console_browser.py -->
```bash
cd apps/trader-console
npm ci
npm run dev
```

Leave the frontend running and open `http://127.0.0.1:3000`. The home screen is **Connection**. The browser asks the frontend for context and health; the frontend forwards those requests to the API.

## Read the connection

First read the configured context. You should see **Synthetic demo**, scope `console-demo` and **Not applicable** for the brokerage account. These values identify the environment whose status you are about to inspect.

Under **Connection status**, wait for the two checks to finish.

| Check | Healthy demo | What it establishes |
| --- | --- | --- |
| **Console API** | **Available** | The API has answered its liveness request at `/health/live`. |
| **Database schema** | **Compatible** | The API has reached PostgreSQL and accepted its schema at `/health/ready`. |

You have now verified the connection. To see what a ready, empty database looks like, choose **Data**. On a fresh volume the inventory under **Choose data** reads “No market datasets are available in this database.” The API has successfully answered a query that returned zero datasets. Individual workflows can require additional setup even when the database schema is compatible.

If the database stops after the API has started, the API can still show **Available** while **Database schema** shows **Unavailable**. Read the issue beneath that check, restore the demo database, then choose **Retry**. If **Console API** is unavailable, check the foreground API terminal first. The [demo recovery exercises](../_examples/console_demo/README.md#exercise-failure-and-recovery) walk through each state.

## Finish the session

Once you can identify the scope and explain both checks, stop the frontend and API with **Ctrl-C** in their own terminals. In the first terminal, from the repository root, stop the demo database. This keeps its volume for the next session.

<!-- verified: integration:console tests/cross_package/workflows/test_console_demo_postgres.py -->
```bash
docker compose -f examples/console_demo/compose.yml down
```

To explore data you already hold, use the [existing local Trader database setup](../environment.md#existing-local-trader-data). To follow a data selection through a named experiment, use the [Console manual](../_packages/trader_console/README.md#choose-data-and-prepare-an-experiment).
