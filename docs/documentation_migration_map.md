# Documentation migration map

> **Historical documentation decision.** The destinations and removal conditions below belong to the earlier concept-first rewrite. The [former-page register](../plans/documentation_reconstruction/packages/TRD-873-page-status.tsv) records the later publication cutover.

This is the page-level migration record for the concept-first documentation rewrite. It is derived from the D1 page contracts and D2 navigation skeleton. It records a disposition for every active Markdown or notebook source and every runnable example source. Python implementation modules under `src/` remain code authorities and are not documentation pages.

## How to use this map

A row names the current source, the target reader section, the owner that remains authoritative, evidence to preserve, and the condition for removal or rehoming. The map does not authorize deletion. D8 may remove a source only after the target page contains equivalent behavior, failure, limitation, and source links, and the documentation test suite passes.

Dispositions have these meanings:

- **retain**: the source remains canonical, with navigation changed if needed;
- **rehome**: the source remains authoritative but moves under a reader-led section;
- **merge**: content is absorbed into a target narrative and the old page can then be retired;
- **split**: content must be divided by reader question before retirement;
- **history**: the source describes a retired implementation or decision;
- **retire**: no supported claim remains after replacement coverage is verified.

## Active source map

| Current source | Disposition | Target section | Canonical owner | Evidence to preserve | Removal or rehome condition |
| --- | --- | --- | --- | --- | --- |
| `docs/README.md` | retain | Start here | `repository docs` | Keep orientation links and first-path examples | retire only if replaced by a reviewed Start here landing page |
| `docs/architecture.md` | retain | Architecture | `repository docs` | Keep cross-package architecture links | retain as the architecture landing page |
| `docs/capability_status.md` | retain | Capability status and history | `repository docs` | Keep status dimensions and history links | retain as the status landing page |
| `docs/concepts.md` | retain | Concepts | `repository docs` | Keep canonical vocabulary and ownership links | retain as the concepts landing page |
| `docs/development_harness.md` | rehome | Operations | `repository docs` | Keep commands, prerequisites, and checks | merge when the operations landing page has complete coverage |
| `docs/diagrams/README.md` | rehome | Architecture | `repository docs` | Keep diagram conventions and verifier rules | merge into architecture reference after diagram guidance is placed |
| `docs/documentation_information_architecture.md` | retain | Capability status and history | `repository docs` | Keep D1 design authority | retain as architecture initiative record |
| `docs/documentation_quality_gate.md` | rehome | Capability status and history / Operations | `repository docs` | Keep reconciliation evidence and CI checks | split only when target status and operations pages cover the content |
| `docs/documentation_reconciliation.md` | rehome | Capability status and history / Operations | `repository docs` | Keep reconciliation evidence and CI checks | split only when target status and operations pages cover the content |
| `docs/documentation_surface.md` | merge | Capability status and history | `repository docs` | Keep inventory and ownership evidence until D3 map is accepted | remove after the migration map and D8 validation replace its inventory sections |
| `docs/environment.md` | rehome | Operations | `repository docs` | Keep commands, prerequisites, and checks | merge when the operations landing page has complete coverage |
| `docs/functional_refactoring_control_document.md` | rehome | Operations | `repository docs` | Keep commands, prerequisites, and checks | merge when the operations landing page has complete coverage |
| `docs/journeys.md` | retain | Journeys | `repository docs` | Keep task entry links | retain as the journeys landing page |
| `docs/operations.md` | retain | Operations | `repository docs` | Keep commands, logs, recovery links | retain as the operations landing page |
| `docs/product_intent.md` | rehome | Capability status and history | `repository docs` | Keep user outcomes, current claims, and qualification limits | merge after status and journey pages preserve current claims |
| `docs/product_state.md` | rehome | Capability status and history | `repository docs` | Keep user outcomes, current claims, and qualification limits | merge after status and journey pages preserve current claims |
| `docs/python_code_quality.md` | rehome | Operations | `repository docs` | Keep commands, prerequisites, and checks | merge when the operations landing page has complete coverage |
| `docs/reference/api/backtest.md` | retain | Reference / Generated API | `repository docs` | Keep generated signatures and contract links | retain while API generation remains enabled |
| `docs/reference/api/research.md` | retain | Reference / Generated API | `repository docs` | Keep generated signatures and contract links | retain while API generation remains enabled |
| `docs/reference/api/risk.md` | retain | Reference / Generated API | `repository docs` | Keep generated signatures and contract links | retain while API generation remains enabled |
| `docs/reference/api/strategies.md` | retain | Reference / Generated API | `repository docs` | Keep generated signatures and contract links | retain while API generation remains enabled |
| `docs/reference.md` | retain | Reference | `repository docs` | Keep exact-contract links | retain as the reference landing page |
| `docs/research.md` | retain | Research methods and examples | `repository docs` | Keep method and E1–E8 links | retain as the research landing page |
| `docs/start_here.md` | retain | Start here | `repository docs` | Keep orientation links and first-path examples | retire only if replaced by a reviewed Start here landing page |
| `docs/system_architecture.md` | rehome | Architecture | `repository docs` | Keep system boundaries and test ownership | merge only after architecture landing pages cover the same source-backed explanation |
| `docs/test_architecture.md` | rehome | Architecture | `repository docs` | Keep system boundaries and test ownership | merge only after architecture landing pages cover the same source-backed explanation |
| `docs/workflows/getting_started.md` | rehome | Journeys | `repository docs` | Keep runnable steps, outputs, and limitations | merge into the corresponding journey after rewritten coverage passes |
| `docs/workflows/managed_research_operations.md` | rehome | Operations | `repository docs` | Keep runnable steps, outputs, and limitations | merge into the corresponding journey after rewritten coverage passes |
| `docs/workflows/research.md` | rehome | Journeys | `repository docs` | Keep runnable steps, outputs, and limitations | merge into the corresponding journey after rewritten coverage passes |
| `docs/workflows/research_operations.md` | rehome | Operations | `repository docs` | Keep runnable steps, outputs, and limitations | merge into the corresponding journey after rewritten coverage passes |
| `src/trader/README.md` | retain | Reference / Package landing | `trader` | Keep package scope and links to canonical package docs | retain as package reference landing |
| `src/trader/docs/architecture.md` | retain | Architecture / trader | `trader` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader/docs/backtesting.md` | retain | Reference / trader | `trader` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader/docs/backtesting_tutorial.ipynb` | retain | Journeys / trader | `trader` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader/docs/behavior_atlas.md` | retain | Reference / trader | `trader` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader/docs/broker_and_portfolio.md` | retain | Reference / trader | `trader` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader/docs/configuration.md` | retain | Reference / trader | `trader` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader/docs/data_model.md` | retain | Reference / trader | `trader` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader/docs/event_store.md` | retain | Reference / trader | `trader` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader/docs/execution.md` | retain | Reference / trader | `trader` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader/docs/market_data.md` | retain | Reference / trader | `trader` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader/docs/operations.md` | retain | Operations / trader | `trader` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader/docs/results_and_metrics.md` | retain | Reference / trader | `trader` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader/docs/runtime.md` | retain | Reference / trader | `trader` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader/docs/runtime_hot_path_and_reconciliation.md` | retain | Reference / trader | `trader` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader/docs/schema.md` | retain | Reference / trader | `trader` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader/docs/strategy_and_risk.md` | retain | Reference / trader | `trader` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader/docs/testing.md` | retain | Reference / trader | `trader` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader/docs/tutorial.md` | retain | Journeys / trader | `trader` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader/docs/usage.md` | retain | Reference / trader | `trader` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_agents/README.md` | retain | Reference / Package landing | `trader_agents` | Keep package scope and links to canonical package docs | retain as package reference landing |
| `src/trader_agents/docs/architecture.md` | retain | Architecture / trader_agents | `trader_agents` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_agents/docs/checkpointing_and_recovery.md` | retain | Reference / trader_agents | `trader_agents` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_agents/docs/contracts.md` | retain | Reference / trader_agents | `trader_agents` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_agents/docs/coordinator.md` | retain | Reference / trader_agents | `trader_agents` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_agents/docs/mcp_integration.md` | retain | Reference / trader_agents | `trader_agents` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_agents/docs/model_runtime.md` | retain | Reference / trader_agents | `trader_agents` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_agents/docs/qualification.md` | retain | Reference / trader_agents | `trader_agents` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_agents/docs/roles_and_authority.md` | retain | Reference / trader_agents | `trader_agents` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_agents/docs/specialists.md` | retain | Reference / trader_agents | `trader_agents` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_agents/docs/tutorial.md` | retain | Journeys / trader_agents | `trader_agents` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_agents/docs/usage.md` | retain | Reference / trader_agents | `trader_agents` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_console_api/README.md` | retain | Reference / Package landing | `trader_console_api` | Keep package scope and links to canonical package docs | retain as package reference landing |
| `src/trader_console_api/docs/architecture.md` | retain | Architecture / trader_console_api | `trader_console_api` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_console_api/docs/tutorial.md` | retain | Journeys / trader_console_api | `trader_console_api` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_console_api/docs/usage.md` | retain | Reference / trader_console_api | `trader_console_api` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_mcp/README.md` | retain | Reference / Package landing | `trader_mcp` | Keep package scope and links to canonical package docs | retain as package reference landing |
| `src/trader_mcp/docs/architecture.md` | retain | Architecture / trader_mcp | `trader_mcp` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_mcp/docs/configuration.md` | retain | Reference / trader_mcp | `trader_mcp` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_mcp/docs/contracts.md` | retain | Reference / trader_mcp | `trader_mcp` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_mcp/docs/tools.md` | retain | Reference / trader_mcp | `trader_mcp` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_mcp/docs/tutorial.md` | retain | Journeys / trader_mcp | `trader_mcp` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_mcp/docs/usage.md` | retain | Reference / trader_mcp | `trader_mcp` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_mlflow/README.md` | retain | Reference / Package landing | `trader_mlflow` | Keep package scope and links to canonical package docs | retain as package reference landing |
| `src/trader_mlflow/docs/architecture.md` | retain | Architecture / trader_mlflow | `trader_mlflow` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_mlflow/docs/mlflow_prediction_tutorial.ipynb` | retain | Journeys / trader_mlflow | `trader_mlflow` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_mlflow/docs/tutorial.md` | retain | Journeys / trader_mlflow | `trader_mlflow` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_mlflow/docs/usage.md` | retain | Reference / trader_mlflow | `trader_mlflow` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_research/README.md` | retain | Reference / Package landing | `trader_research` | Keep package scope and links to canonical package docs | retain as package reference landing |
| `src/trader_research/docs/architecture.md` | retain | Architecture / trader_research | `trader_research` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_research/docs/artifacts_and_persistence.md` | retain | Research methods and examples / Artifacts And Persistence | `trader_research` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_research/docs/coding.md` | retain | Research methods and examples / Coding | `trader_research` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_research/docs/data.md` | retain | Research methods and examples / Data | `trader_research` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_research/docs/demonstration_journeys.md` | retain | Research methods and examples / Demonstration Journeys | `trader_research` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_research/docs/experiments.md` | retain | Research methods and examples / Experiments | `trader_research` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_research/docs/knowledge.md` | retain | Research methods and examples / Knowledge | `trader_research` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_research/docs/methodology.md` | retain | Research methods and examples / Methodology | `trader_research` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_research/docs/ml.md` | retain | Research methods and examples / Ml | `trader_research` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_research/docs/research_evidence_tutorial.ipynb` | retain | Journeys / trader_research | `trader_research` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_research/docs/review.md` | retain | Research methods and examples / Review | `trader_research` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_research/docs/tutorial.md` | retain | Journeys / trader_research | `trader_research` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_research/docs/usage.md` | retain | Research methods and examples / Usage | `trader_research` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_standard/README.md` | retain | Reference / Package landing | `trader_standard` | Keep package scope and links to canonical package docs | retain as package reference landing |
| `src/trader_standard/docs/architecture.md` | retain | Architecture / trader_standard | `trader_standard` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_standard/docs/catalogue.md` | retain | Reference / trader_standard | `trader_standard` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_standard/docs/strategy_authoring.md` | retain | Journeys / Strategy authoring | `trader_standard` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_standard/docs/strategy_composition_tutorial.ipynb` | retain | Journeys / trader_standard | `trader_standard` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_standard/docs/tutorial.md` | retain | Journeys / trader_standard | `trader_standard` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `src/trader_standard/docs/usage.md` | retain | Reference / trader_standard | `trader_standard` | Keep source excerpts, examples, and package-owned technical authority | rehome under the target section after replacement page passes link and example checks |
| `examples/console_demo/README.md` | retain | Journeys / Console and integration examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/superset_demo/README.md` | retain | Journeys / Console and integration examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `plans/agent_designs/data_research.md` | retain | Capability status and history / Design records | `planning docs` | Keep design authority and historical decisions | retain; link from active architecture pages |
| `plans/agent_designs/experiment_design.md` | retain | Capability status and history / Design records | `planning docs` | Keep design authority and historical decisions | retain; link from active architecture pages |
| `plans/agent_designs/first_agentic_slice_implementation_plan.md` | retain | Capability status and history / Design records | `planning docs` | Keep design authority and historical decisions | retain; link from active architecture pages |
| `plans/agent_designs/knowledge_research.md` | retain | Capability status and history / Design records | `planning docs` | Keep design authority and historical decisions | retain; link from active architecture pages |
| `plans/agent_designs/long_running_operation_model.md` | retain | Capability status and history / Design records | `planning docs` | Keep design authority and historical decisions | retain; link from active architecture pages |
| `plans/agent_designs/quantitative_methods.md` | retain | Capability status and history / Design records | `planning docs` | Keep design authority and historical decisions | retain; link from active architecture pages |
| `plans/agent_designs/research_coordinator.md` | retain | Capability status and history / Design records | `planning docs` | Keep design authority and historical decisions | retain; link from active architecture pages |
| `plans/agent_designs/robustness_walk_forward.md` | retain | Capability status and history / Design records | `planning docs` | Keep design authority and historical decisions | retain; link from active architecture pages |
| `plans/agent_designs/strategy_engineering.md` | retain | Capability status and history / Design records | `planning docs` | Keep design authority and historical decisions | retain; link from active architecture pages |
| `plans/agent_designs.md` | retain | Capability status and history / Design records | `planning docs` | Keep design authority and historical decisions | retain; link from active architecture pages |
| `plans/agentic_orchestration_redesign.md` | retain | Capability status and history / Design records | `planning docs` | Keep design authority and historical decisions | retain; link from active architecture pages |
| `plans/mcp_trading_research_tools_plan.md` | retain | Capability status and history / Design records | `planning docs` | Keep design authority and historical decisions | retain; link from active architecture pages |
| `plans/research_capability_roadmap.md` | retain | Capability status and history / Design records | `planning docs` | Keep design authority and historical decisions | retain; link from active architecture pages |
| `examples/backtest_support.py` | retain | Journeys / Core execution examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/console_demo/__init__.py` | retain | Journeys / Console and integration examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/console_demo/__main__.py` | retain | Journeys / Console and integration examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/console_demo/runtime.py` | retain | Journeys / Console and integration examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/frozen_study.py` | retain | Research methods and examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/funded_admission.py` | retain | Journeys / Core execution examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/load_sample_market_data.py` | retain | Journeys / Core execution examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/python_research/function_idea.py` | retain | Research methods and examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/python_research/risk.py` | retain | Research methods and examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/python_research/strategy.py` | retain | Research methods and examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/python_research_journey.py` | retain | Research methods and examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/research_account_policy/risk.py` | retain | Research methods and examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/research_account_policy/strategy.py` | retain | Research methods and examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/research_account_policy_journey.py` | retain | Research methods and examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/run_injected_backtest.py` | retain | Journeys / Core execution examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/run_injected_trader_service.py` | retain | Journeys / Core execution examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/run_library_backtest.py` | retain | Journeys / Core execution examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/run_library_trader_service.py` | retain | Journeys / Core execution examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/run_reproducible_backtest.py` | retain | Journeys / Core execution examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/session_momentum_labels.py` | retain | Research methods and examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/strategy_library_support.py` | retain | Journeys / Core execution examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/superset_demo/__init__.py` | retain | Journeys / Console and integration examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/superset_demo/__main__.py` | retain | Journeys / Console and integration examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/superset_demo/backtest_fixtures.py` | retain | Journeys / Console and integration examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/superset_demo/candlestick.py` | retain | Journeys / Console and integration examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/superset_demo/database.py` | retain | Journeys / Console and integration examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/superset_demo/initialize.py` | retain | Journeys / Console and integration examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/superset_demo/mcp_seed.py` | retain | Journeys / Console and integration examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/superset_demo/runtime.py` | retain | Journeys / Console and integration examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/superset_demo/smoke.py` | retain | Journeys / Console and integration examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |
| `examples/superset_demo/superset_config.py` | retain | Journeys / Console and integration examples | `example owner` | Keep runnable code and its execution checks | retire only after a replacement example passes the same execution contract |

## Content that must remain separate

- E1–E8 example procedures belong under Research methods and examples. Their platform prerequisites belong under Concepts, Journeys, Architecture, or Operations.
- Generated API pages remain exact reference material. Human explanations link to them rather than copying their signatures into another source.
- Current behavior and qualification limits belong under Capability status. Retired implementation descriptions belong under History.
- Package-owned implementation pages remain source-owned. Root pages provide reader entry points and cross-package relationships.

## D3 acceptance checks

- Every active Markdown or notebook source and runnable example has one row in the map.
- Every row names a target section, canonical owner, evidence to preserve, and a removal or rehome condition.
- Duplicate, historical, and qualification content has an explicit disposition.
- The map contains no instruction to delete a source before replacement coverage and documentation checks pass.
