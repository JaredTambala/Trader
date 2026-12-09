# Documentation surface inventory and navigation proposal

> **Status: superseded as the active navigation proposal.** The reader-led
> information architecture in [documentation information architecture](documentation_information_architecture.md),
> the [target navigation](start_here.md), and the [page-level migration map](documentation_migration_map.md)
> were the next design at that time. Read the [formal manual](manual/index.md) for the current publication.
> This page remains as the TRD-569 inventory and migration history;
> do not use its former navigation proposal as current site structure.

This is the canonical audit for TRD-569. It records the active documentation and executable-example surface as reviewed on 2026-10-23, assigns one owner and learning classification to every path, captures known stale or contradictory claims, and maps the journeys required by the Trader Documentation Product initiative. Repository files remain authoritative; this page is an index and review record, not a second source of behavioral truth.

## Scope and counting method

Inventory roots are `docs/`, `src/*/docs/`, `examples/`, and `plans/`, matching TRD-569. The pre-existing surface contained **94 Markdown pages**; this audit adds this canonical index as the 95th page. It also found **4 package notebooks** and **31 Python example files** (plus YAML/compose support files). Active means a file shipped in the working tree and not under `docs/history/`; history is listed separately so it remains discoverable without being mistaken for current guidance. Documentation tests define the executable contract in `tests/cross_package/documentation/test_package_documentation.py`; notebook, source-excerpt, research, roadmap and qualification checks extend it.

## Canonical inventory

The tables retain the paths and classifications recorded in the audit. Each path opens the page or example source included in this site build. To read the versions examined in the original audit, look up these paths at repository revision `4962f28`.

| Path | Classification | Canonical owner |
|---|---|---|
| [`docs/README.md`](documentation_index.md) | reference / navigation | `repository cross-package docs` |
| [`docs/development_harness.md`](development_harness.md) | operations | `repository cross-package docs` |
| [`docs/environment.md`](environment.md) | operations | `repository cross-package docs` |
| [`docs/functional_refactoring_control_document.md`](functional_refactoring_control_document.md) | explanation | `repository cross-package docs` |
| [`docs/history/README.md`](history/README.md) | history | `repository cross-package docs` |
| [`docs/history/platform_audit_2026-05-03.md`](history/platform_audit_2026-05-03.md) | history | `repository cross-package docs` |
| [`docs/history/platform_sprint_5_plan_2026-05-04.md`](history/platform_sprint_5_plan_2026-05-04.md) | history | `repository cross-package docs` |
| [`docs/history/platform_sprint_task_breakdown_2026-05-03.md`](history/platform_sprint_task_breakdown_2026-05-03.md) | history | `repository cross-package docs` |
| [`docs/history/research_agents/AGENTS_trading_research_addendum.md`](history/research_agents/AGENTS_trading_research_addendum.md) | history | `repository cross-package docs` |
| [`docs/history/research_agents/agent_operating_model.md`](history/research_agents/agent_operating_model.md) | history | `repository cross-package docs` |
| [`docs/history/research_agents/agents_mcp_user_guide.md`](history/research_agents/agents_mcp_user_guide.md) | history | `repository cross-package docs` |
| [`docs/history/research_agents/ai_tool_workflows.md`](history/research_agents/ai_tool_workflows.md) | history | `repository cross-package docs` |
| [`docs/history/research_agents/codex_trading_research_framework_brief.md`](history/research_agents/codex_trading_research_framework_brief.md) | history | `repository cross-package docs` |
| [`docs/history/research_agents/mcp_trading_research_tools.md`](history/research_agents/mcp_trading_research_tools.md) | history | `repository cross-package docs` |
| [`docs/history/research_agents/research_operations_before_package_ownership.md`](history/research_agents/research_operations_before_package_ownership.md) | history | `repository cross-package docs` |
| [`docs/product_intent.md`](product_intent.md) | explanation | `repository cross-package docs` |
| [`docs/product_state.md`](product_state.md) | explanation | `repository cross-package docs` |
| [`docs/python_code_quality.md`](python_code_quality.md) | explanation | `repository cross-package docs` |
| [`docs/system_architecture.md`](system_architecture.md) | explanation | `repository cross-package docs` |
| [`docs/test_architecture.md`](test_architecture.md) | explanation | `repository cross-package docs` |
| [`docs/workflows/getting_started.md`](workflows/getting_started.md) | explanation | `repository cross-package docs` |
| [`docs/workflows/research.md`](workflows/research.md) | explanation | `repository cross-package docs` |
| [`docs/workflows/research_operations.md`](workflows/research_operations.md) | operations | `repository cross-package docs` |
| [`src/trader/docs/architecture.md`](_packages/trader/architecture.md) | explanation | `trader` |
| [`src/trader/docs/backtesting.md`](_packages/trader/backtesting.md) | explanation | `trader` |
| [`src/trader/docs/broker_and_portfolio.md`](_packages/trader/broker_and_portfolio.md) | explanation | `trader` |
| [`src/trader/docs/configuration.md`](_packages/trader/configuration.md) | reference | `trader` |
| [`src/trader/docs/data_model.md`](_packages/trader/data_model.md) | reference | `trader` |
| [`src/trader/docs/event_store.md`](_packages/trader/event_store.md) | explanation | `trader` |
| [`src/trader/docs/execution.md`](_packages/trader/execution.md) | explanation | `trader` |
| [`src/trader/docs/market_data.md`](_packages/trader/market_data.md) | explanation | `trader` |
| [`src/trader/docs/operations.md`](_packages/trader/operations.md) | operations | `trader` |
| [`src/trader/docs/results_and_metrics.md`](_packages/trader/results_and_metrics.md) | explanation | `trader` |
| [`src/trader/docs/runtime.md`](_packages/trader/runtime.md) | explanation | `trader` |
| [`src/trader/docs/runtime_hot_path_and_reconciliation.md`](_packages/trader/runtime_hot_path_and_reconciliation.md) | explanation | `trader` |
| [`src/trader/docs/schema.md`](_packages/trader/schema.md) | reference | `trader` |
| [`src/trader/docs/strategy_and_risk.md`](_packages/trader/strategy_and_risk.md) | explanation | `trader` |
| [`src/trader/docs/testing.md`](_packages/trader/testing.md) | explanation | `trader` |
| [`src/trader/docs/tutorial.md`](_packages/trader/tutorial.md) | tutorial | `trader` |
| [`src/trader/docs/usage.md`](_packages/trader/usage.md) | reference | `trader` |
| [`src/trader_agents/docs/architecture.md`](_packages/trader_agents/architecture.md) | explanation | `trader_agents` |
| [`src/trader_agents/docs/checkpointing_and_recovery.md`](_packages/trader_agents/checkpointing_and_recovery.md) | explanation | `trader_agents` |
| [`src/trader_agents/docs/contracts.md`](_packages/trader_agents/contracts.md) | reference | `trader_agents` |
| [`src/trader_agents/docs/coordinator.md`](_packages/trader_agents/coordinator.md) | explanation | `trader_agents` |
| [`src/trader_agents/docs/mcp_integration.md`](_packages/trader_agents/mcp_integration.md) | explanation | `trader_agents` |
| [`src/trader_agents/docs/model_runtime.md`](_packages/trader_agents/model_runtime.md) | explanation | `trader_agents` |
| [`src/trader_agents/docs/qualification.md`](_packages/trader_agents/qualification.md) | explanation | `trader_agents` |
| [`src/trader_agents/docs/roles_and_authority.md`](_packages/trader_agents/roles_and_authority.md) | explanation | `trader_agents` |
| [`src/trader_agents/docs/specialists.md`](_packages/trader_agents/specialists.md) | explanation | `trader_agents` |
| [`src/trader_agents/docs/tutorial.md`](_packages/trader_agents/tutorial.md) | tutorial | `trader_agents` |
| [`src/trader_agents/docs/usage.md`](_packages/trader_agents/usage.md) | reference | `trader_agents` |
| [`src/trader_console_api/docs/architecture.md`](_packages/trader_console_api/architecture.md) | explanation | `trader_console_api` |
| [`src/trader_console_api/docs/tutorial.md`](_packages/trader_console_api/tutorial.md) | tutorial | `trader_console_api` |
| [`src/trader_console_api/docs/usage.md`](_packages/trader_console_api/usage.md) | reference | `trader_console_api` |
| [`src/trader_mcp/docs/architecture.md`](_packages/trader_mcp/architecture.md) | explanation | `trader_mcp` |
| [`src/trader_mcp/docs/configuration.md`](_packages/trader_mcp/configuration.md) | reference | `trader_mcp` |
| [`src/trader_mcp/docs/contracts.md`](_packages/trader_mcp/contracts.md) | reference | `trader_mcp` |
| [`src/trader_mcp/docs/tools.md`](_packages/trader_mcp/tools.md) | reference | `trader_mcp` |
| [`src/trader_mcp/docs/tutorial.md`](_packages/trader_mcp/tutorial.md) | tutorial | `trader_mcp` |
| [`src/trader_mcp/docs/usage.md`](_packages/trader_mcp/usage.md) | reference | `trader_mcp` |
| [`src/trader_mlflow/docs/architecture.md`](_packages/trader_mlflow/architecture.md) | explanation | `trader_mlflow` |
| [`src/trader_mlflow/docs/tutorial.md`](_packages/trader_mlflow/tutorial.md) | tutorial | `trader_mlflow` |
| [`src/trader_mlflow/docs/usage.md`](_packages/trader_mlflow/usage.md) | reference | `trader_mlflow` |
| [`src/trader_research/docs/architecture.md`](_packages/trader_research/architecture.md) | explanation | `trader_research` |
| [`src/trader_research/docs/artifacts_and_persistence.md`](_packages/trader_research/artifacts_and_persistence.md) | explanation | `trader_research` |
| [`src/trader_research/docs/coding.md`](_packages/trader_research/coding.md) | explanation | `trader_research` |
| [`src/trader_research/docs/data.md`](_packages/trader_research/data.md) | explanation | `trader_research` |
| [`src/trader_research/docs/experiments.md`](_packages/trader_research/experiments.md) | explanation | `trader_research` |
| [`src/trader_research/docs/knowledge.md`](_packages/trader_research/knowledge.md) | explanation | `trader_research` |
| [`src/trader_research/docs/methodology.md`](_packages/trader_research/methodology.md) | explanation | `trader_research` |
| [`src/trader_research/docs/ml.md`](_packages/trader_research/ml.md) | explanation | `trader_research` |
| [`src/trader_research/docs/review.md`](_packages/trader_research/review.md) | explanation | `trader_research` |
| [`src/trader_research/docs/tutorial.md`](_packages/trader_research/tutorial.md) | tutorial | `trader_research` |
| [`src/trader_research/docs/usage.md`](_packages/trader_research/usage.md) | reference | `trader_research` |
| [`src/trader_standard/docs/architecture.md`](_packages/trader_standard/architecture.md) | explanation | `trader_standard` |
| [`src/trader_standard/docs/catalogue.md`](_packages/trader_standard/catalogue.md) | reference | `trader_standard` |
| [`src/trader_standard/docs/strategy_authoring.md`](_packages/trader_standard/strategy_authoring.md) | explanation | `trader_standard` |
| [`src/trader_standard/docs/tutorial.md`](_packages/trader_standard/docs/tutorial.md) | tutorial | `trader_standard` |
| [`src/trader_standard/docs/usage.md`](_packages/trader_standard/usage.md) | reference | `trader_standard` |
| [`examples/console_demo/README.md`](_examples/console_demo/README.md) | reference / navigation | `example owner: console_demo` |
| [`examples/superset_demo/README.md`](_examples/superset_demo/README.md) | reference / navigation | `example owner: superset_demo` |
| [`plans/agent_designs/data_research.md`](_plans/agent_designs/data_research.md) | explanation / design | `planning authority (design only)` |
| [`plans/agent_designs/experiment_design.md`](_plans/agent_designs/experiment_design.md) | explanation / design | `planning authority (design only)` |
| [`plans/agent_designs/first_agentic_slice_implementation_plan.md`](_plans/agent_designs/first_agentic_slice_implementation_plan.md) | explanation / design | `planning authority (design only)` |
| [`plans/agent_designs/knowledge_research.md`](_plans/agent_designs/knowledge_research.md) | explanation / design | `planning authority (design only)` |
| [`plans/agent_designs/long_running_operation_model.md`](_plans/agent_designs/long_running_operation_model.md) | explanation / design | `planning authority (design only)` |
| [`plans/agent_designs/quantitative_methods.md`](_plans/agent_designs/quantitative_methods.md) | explanation / design | `planning authority (design only)` |
| [`plans/agent_designs/research_coordinator.md`](_plans/agent_designs/research_coordinator.md) | explanation / design | `planning authority (design only)` |
| [`plans/agent_designs/robustness_walk_forward.md`](_plans/agent_designs/robustness_walk_forward.md) | explanation / design | `planning authority (design only)` |
| [`plans/agent_designs/strategy_engineering.md`](_plans/agent_designs/strategy_engineering.md) | explanation / design | `planning authority (design only)` |
| [`plans/agent_designs.md`](_plans/agent_designs.md) | explanation / design | `planning authority (design only)` |
| [`plans/agentic_orchestration_redesign.md`](_plans/agentic_orchestration_redesign.md) | explanation / design | `planning authority (design only)` |
| [`plans/mcp_trading_research_tools_plan.md`](_plans/mcp_trading_research_tools_plan.md) | explanation / design | `planning authority (design only)` |
| [`plans/research_capability_roadmap.md`](_plans/research_capability_roadmap.md) | explanation / design | `planning authority (design only)` |

### Executable examples

| Path | Role and verifier owner |
|---|---|
| [`examples/backtest_support.py`](_examples/backtest_support.py) | offline runnable journey/support fixture; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/console_demo/__init__.py`](_examples/console_demo/__init__.py) | Console local demo (see `examples/console_demo/README.md`); execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/console_demo/__main__.py`](_examples/console_demo/__main__.py) | Console local demo (see `examples/console_demo/README.md`); execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/console_demo/runtime.py`](_examples/console_demo/runtime.py) | Console local demo (see `examples/console_demo/README.md`); execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/frozen_study.py`](_examples/frozen_study.py) | offline runnable journey/support fixture; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/funded_admission.py`](_examples/funded_admission.py) | offline runnable journey/support fixture; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/load_sample_market_data.py`](_examples/load_sample_market_data.py) | offline runnable journey/support fixture; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/python_research/function_idea.py`](_examples/python_research/function_idea.py) | research journey component; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/python_research/risk.py`](_examples/python_research/risk.py) | research journey component; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/python_research/strategy.py`](_examples/python_research/strategy.py) | research journey component; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/python_research_journey.py`](_examples/python_research_journey.py) | research journey component; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/research_account_policy/risk.py`](_examples/research_account_policy/risk.py) | research journey component; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/research_account_policy/strategy.py`](_examples/research_account_policy/strategy.py) | research journey component; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/research_account_policy_journey.py`](_examples/research_account_policy_journey.py) | research journey component; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/run_injected_backtest.py`](_examples/run_injected_backtest.py) | offline runnable journey/support fixture; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/run_injected_trader_service.py`](_examples/run_injected_trader_service.py) | offline runnable journey/support fixture; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/run_library_backtest.py`](_examples/run_library_backtest.py) | offline runnable journey/support fixture; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/run_library_trader_service.py`](_examples/run_library_trader_service.py) | offline runnable journey/support fixture; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/run_reproducible_backtest.py`](_examples/run_reproducible_backtest.py) | offline runnable journey/support fixture; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/session_momentum_labels.py`](_examples/session_momentum_labels.py) | E1 label construction demonstration; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/strategy_library_support.py`](_examples/strategy_library_support.py) | offline runnable journey/support fixture; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/superset_demo/__init__.py`](_examples/superset_demo/__init__.py) | Superset local evaluation/support fixture; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/superset_demo/__main__.py`](_examples/superset_demo/__main__.py) | Superset local evaluation/support fixture; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/superset_demo/backtest_fixtures.py`](_examples/superset_demo/backtest_fixtures.py) | Superset local evaluation/support fixture; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/superset_demo/candlestick.py`](_examples/superset_demo/candlestick.py) | Superset local evaluation/support fixture; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/superset_demo/database.py`](_examples/superset_demo/database.py) | Superset local evaluation/support fixture; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/superset_demo/initialize.py`](_examples/superset_demo/initialize.py) | Superset local evaluation/support fixture; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/superset_demo/mcp_seed.py`](_examples/superset_demo/mcp_seed.py) | Superset local evaluation/support fixture; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/superset_demo/runtime.py`](_examples/superset_demo/runtime.py) | Superset local evaluation/support fixture; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/superset_demo/smoke.py`](_examples/superset_demo/smoke.py) | Superset local evaluation/support fixture; execution contract is documented by its owning README/tutorial or focused tests. |
| [`examples/superset_demo/superset_config.py`](_examples/superset_demo/superset_config.py) | Superset local evaluation/support fixture; execution contract is documented by its owning README/tutorial or focused tests. |

### Notebooks and non-Python executable material

| Surface | Classification and check |
|---|---|
| `src/trader/docs/backtesting_tutorial.ipynb` | Core tutorial; temporary-copy execution by `test_tutorial_notebooks.py`. |
| `src/trader_standard/docs/strategy_composition_tutorial.ipynb` | Maintained-strategy tutorial; same notebook check. |
| `src/trader_research/docs/research_evidence_tutorial.ipynb` | Research evidence tutorial; same notebook check. |
| `src/trader_mlflow/docs/mlflow_prediction_tutorial.ipynb` | MLflow adapter tutorial; same notebook check. |
| YAML fences in active Markdown | Configuration reference; normalized through production config by `test_configuration_snippets_use_the_real_config_boundary`. |
| Shell fences in active Markdown | Syntax checked and, when declared, run by `test_declared_shell_examples`; verifier must name a test or integration requirement. |

## Classification and ownership decisions

* **Tutorial** teaches a normal first journey and is owned by the package that executes it. **How-to** pages are currently embedded in package usage/operations pages; until split, the containing page is canonical. **Reference** covers contracts, APIs, schemas and catalogues. **Explanation** covers architecture, rationale, product state and design. **Operations** covers setup, recovery and operator response. **History** is retained context under `docs/history/` and is never a current procedure.
* Root `docs/` owns only cross-package relationships, workflows, product state/intent, environment, testing and contributor standards. Package internals stay under `src/<package>/docs`; examples own their runnable README and scripts. Plans are design authority and must not be presented as implementation status.
* `docs/product_state.md` is the current-state authority; `docs/product_intent.md` is desired behavior. `plans/research_capability_roadmap.md` is a migration/design reference, not live status. This distinction resolves the most consequential navigation ambiguity.

## Stale and contradictory claim register

| Finding | Evidence and risk | Resolution / owner |
|---|---|---|
| The versioned documentation site was previously absent. | TRD-570–TRD-573 now provide `mkdocs.yml`, `.readthedocs.yaml`, generated API pages, editable Mermaid sources, and CI validation. | **Resolved 2026-10-23.** `docs/README.md` remains the repository landing page; `mkdocs.yml` is the site navigation authority and `docs/documentation_reconciliation.md` records the current audit. |
| Package READMEs promise each package has architecture/tutorial/usage, but focused pages are only discoverable if README links are complete. | `test_package_readme...` enforces links for files under package `docs/`; missing links fail. | Keep test as guard; inventory above is review baseline. Owner: each package README. |
| Historical research-agent pages contain old operating models and pre-package ownership. | `docs/history/README.md` and filenames explicitly mark them historical; some pages still use imperative language. | Keep under history navigation and label as historical evidence; never link from current how-to paths. Owner: repository docs. |
| E1–E8 labels can be mistaken for shipped models. | `docs/product_state.md` states no programme-compliant E1–E8 experiment is qualified; tutorials repeat that examples are engineering evidence. | Every E1–E8 page must link to product state and state its limitation; package tutorial owners maintain wording. |
| Plans and roadmap contain future-tense capabilities beside current docs. | `plans/*` is design-only and `docs/product_state.md` carries current status. | Navigation proposal separates Plans/History from user journeys; do not merge their claims into reference pages. |

## Critical user-journey, E1–E8 examples, and E9 validation map

| Journey / dependency | Tutorial or how-to entry | Explanation / reference owner | Executable evidence | Status and gap |
|---|---|---|---|---|
| Install and run locally | docs/workflows/getting_started.md | docs/environment.md; src/trader/docs/configuration.md | examples/load_sample_market_data.py | Covered; site navigation is published through `mkdocs.yml`. |
| Author plain and stateful strategy | src/trader/docs/tutorial.md; src/trader_standard/docs/tutorial.md | src/trader/docs/strategy_and_risk.md; src/trader_standard/docs/strategy_authoring.md | examples/run_reproducible_backtest.py | Covered. |
| Per-symbol/universe StrategyHost | src/trader_standard/docs/tutorial.md | src/trader/docs/runtime.md; src/trader/docs/strategy_and_risk.md | examples/run_library_backtest.py | Covered; link from root nav should be surfaced. |
| Backtest, paper and live hosts | src/trader/docs/tutorial.md | src/trader/docs/execution.md; src/trader/docs/operations.md | examples/run_injected_backtest.py; examples/run_injected_trader_service.py | Covered with paper/live limitations. |
| Bars → risk → broker → portfolio → evidence | src/trader/docs/tutorial.md | src/trader/docs/runtime_hot_path_and_reconciliation.md; src/trader/docs/broker_and_portfolio.md; src/trader/docs/event_store.md | examples/run_reproducible_backtest.py | Covered; runtime walkthrough is exposition exemplar. |
| Timing, delayed fills, sharing, reproducibility | src/trader/docs/backtesting.md; src/trader/docs/backtesting_tutorial.ipynb | src/trader/docs/results_and_metrics.md; src/trader/docs/data_model.md | examples/run_reproducible_backtest.py | Covered. |
| Managed Python isolation and failure | src/trader_research/docs/tutorial.md | src/trader_research/docs/coding.md; src/trader_research/docs/artifacts_and_persistence.md | examples/python_research_journey.py | Covered; environment prerequisites explicit. |
| Retained research experiment and evidence | docs/workflows/research.md; src/trader_research/docs/tutorial.md | src/trader_research/docs/experiments.md; src/trader_research/docs/review.md | examples/python_research_journey.py | Covered; Console path needs site-level cross-link. |
| E1 momentum labels | src/trader_research/docs/tutorial.md | docs/product_state.md; src/trader/docs/backtesting.md#qualified-e1e8-public-extension-profiles | examples/session_momentum_labels.py | Engineering evidence only; model qualification absent. |
| E2 continuation | src/trader_research/docs/tutorial.md | docs/product_intent.md; docs/product_state.md | examples/frozen_study.py | Journey entry is narrative; no dedicated E2 producer. |
| E3 descriptive response | src/trader_research/docs/tutorial.md | docs/product_intent.md; src/trader_research/docs/data.md | examples/frozen_study.py | Data/measurement prerequisites remain explicit. |
| E4 shared-account portfolio | src/trader_standard/docs/tutorial.md | src/trader/docs/broker_and_portfolio.md; src/trader_standard/docs/usage.md | examples/research_account_policy_journey.py | Engineering mechanics covered; scientific portfolio result absent. |
| E5 prediction inputs | src/trader_standard/docs/usage.md | src/trader/docs/backtesting.md; src/trader_mlflow/docs/usage.md | examples/funded_admission.py | Prediction contract covered; fitted model absent. |
| E6 static allocation | src/trader_standard/docs/usage.md | docs/product_state.md; src/trader/docs/backtesting.md | examples/research_account_policy_journey.py | Fixed forecast comparison only. |
| E7 scheduled ranks/statistics | src/trader_standard/docs/usage.md | src/trader_research/docs/methodology.md | examples/frozen_study.py | Planned scientific producer. |
| E8 signal decay/dynamic allocation | src/trader_standard/docs/usage.md | docs/product_intent.md; docs/product_state.md | examples/frozen_study.py | Deferred until E6 and decay evidence. |
| E9 protocol-driven validation | docs/workflows/research.md; src/trader_research/docs/tutorial.md | src/trader_research/docs/experiments.md; src/trader_research/docs/review.md | examples/frozen_study.py | Protocol/governance, baseline, optimisation, sealed holdout, and optimisation-specific audit exist; general WFO and broad robustness execution remain open. |
| Recover/reconcile/diagnose | docs/workflows/research_operations.md; src/trader/docs/operations.md | src/trader/docs/runtime_hot_path_and_reconciliation.md; src/trader_agents/docs/checkpointing_and_recovery.md | examples/console_demo/README.md | Covered; no unified root recovery landing page. |

## Reviewed navigation proposal

Adopt a single landing path while preserving package ownership:

1. `docs/README.md` remains the repository landing page and adds four top-level routes: **Start here** (getting started and normal tutorials), **Journeys** (cross-package workflows and E1–E8 map), **Reference** (contracts/API links by package), and **Operate** (environment, recovery, testing and qualification).
2. Each package README remains the canonical package landing page. Its first links are Tutorial, How-to/Usage, Reference, Architecture, then notebooks and focused pages. The inventory table above is the review checklist for link completeness.
3. Keep `docs/history/` and `plans/` in separate, clearly labelled navigation groups. History is contextual; plans are design authority. Neither appears in the normal user journey.
4. The MkDocs/Read the Docs site now generates API reference from docstrings and includes the same four routes. Do not copy package prose into root pages. Mermaid source stays beside the owning page and is validated in CI.
5. Every critical journey row above must expose at least one tutorial/how-to, one explanation/reference, executable evidence, and limitations. Rows with a stated gap are explicit work items; none is unowned.

## Verification performed for this audit

- `find docs src/*/docs examples plans -type f ...` inventory: 130 files reviewed; counts recorded above.
- `uv run pytest tests/cross_package/documentation/test_package_documentation.py tests/cross_package/documentation/test_agent_orchestration_docs.py tests/cross_package/documentation/test_controlled_qualification_docs.py tests/cross_package/documentation/test_research_capability_docs.py tests/cross_package/documentation/test_research_roadmap_docs.py -q` (run after this page is linked).
- `git status --short` reviewed before handoff; only TRD-569 documentation files should be changed.

## Open limitations

The repository does not commit rendered HTML; the hosted site is produced by Read the Docs from the checked-in
configuration. The reconciliation report records remaining claims that require a code or product decision rather than
silently treating historical prose as current behavior.

## Generated API reference (TRD-572)

The MkDocs site publishes source-generated contract pages under `docs/reference/api/`. These pages select supported public exports and let `mkdocstrings` render signatures and members from the installed packages:

- [`docs/reference/api/strategies.md`](reference/api/strategies.md) — `Strategy`, `StrategyContext`, `StrategyOutput`, and `StrategyHost`.
- [`docs/reference/api/risk.md`](reference/api/risk.md) — core risk context, evaluation, manager, and pipeline contracts.
- [`docs/reference/api/backtest.md`](reference/api/backtest.md) — the public `trader.backtest` package API.
- [`docs/reference/api/research.md`](reference/api/research.md) — research foundation and governance implementation/evidence contracts.

The Markdown files contain only page framing and generated directives; package docstrings remain the authority for signatures and public member descriptions.
