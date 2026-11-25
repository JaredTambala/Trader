# Trader Console API reference

> **Work In Progress** — The HTTP catalogue covers the registered operations. Python coverage currently traces application setup and the backtest execution path. The other router, service and contract docstrings still need a Python reference entry.

HTTP clients address one configured Console service. A resource lookup, a preflight response and a queued command have different meanings even when all three requests succeed. Read the [Console API manual](index.md) for how a command becomes an inspectable producer result.

## Python interfaces

The application factory binds the environment, authentication provider and database pool. The execution service admits a command, the worker claims it and the resource service reads back producer evidence. These signatures and descriptions come from the owning Python objects.

::: trader_console_api.application.create_app
    options:
      heading_level: 3
      show_root_heading: true
      show_root_full_path: false
      show_source: false

::: trader_console_api.routers.backtest_executions.submit_backtest_execution
    options:
      heading_level: 3
      show_root_heading: true
      show_root_full_path: false
      show_source: false

::: trader_console_api.contracts.BacktestExecutionSubmit
    options:
      heading_level: 3
      show_root_heading: true
      show_root_full_path: false
      show_source: false
      members: [definition_id, definition_revision, source_execution_id, experiment_id, idempotency_key]
      show_if_no_docstring: true

::: trader_console_api.contracts.BacktestExecutionRecord
    options:
      heading_level: 3
      show_root_heading: true
      show_root_full_path: false
      show_source: false
      members: [execution_id, definition_id, definition_revision, status, run_id, warning_summary, terminal_error_code, terminal_error_message]
      show_if_no_docstring: true

::: trader_console_api.services.backtest_executions.BacktestExecutionService
    options:
      heading_level: 3
      show_root_heading: true
      show_root_full_path: false
      show_source: false
      members: [submit, get, list]

::: trader_console_api.worker.BacktestExecutionWorker
    options:
      heading_level: 3
      show_root_heading: true
      show_root_full_path: false
      show_source: false
      members: [run_once]

::: trader_console_api.services.resources.ResourceService
    options:
      heading_level: 3
      show_root_heading: true
      show_root_full_path: false
      show_source: false
      members: [market_data_evidence, risk_decisions, comparison_evidence]

::: trader_console_api.services.comparison_views.ComparisonViewService
    options:
      heading_level: 3
      show_root_heading: true
      show_root_full_path: false
      show_source: false
      members: [preview, save, get]

## HTTP operations

The service's OpenAPI contract supplies the operation descriptions from the Python router docstrings, along with path and query arguments, JSON body models and response models. Look up an operation under its API resource group. A `202` execution receipt identifies admitted work. Retrieve that receipt to determine its outcome.

<!-- console-http-reference -->
