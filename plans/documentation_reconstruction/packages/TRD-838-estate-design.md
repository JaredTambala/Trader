# Phase III design for review

[TRD-838 and agreed Getting Started outcomes](TRD-838.md) · prepared 24 November 2026 against the [Phase II submission](TRD-833-second-reading.md). The opening, task-based tutorial choice and both stopping points have Jared's acceptance. The rest of this design is submitted for review.

**Package manuals.** The [chapter designs for all seven Python packages and the Console frontend](TRD-838-package-manuals.md) give the proposed contents of each manual, where each chapter lives, and what readers should be able to explain. The reconstruction order below groups shared changes across those manuals.

## Where readers go after Getting Started

| Reader's next question | Proposed route and stopping point |
| --- | --- |
| What happened in my run? | From the Python result, follow the run identity to signals, orders and fills. Explain which observations survived and when they became durable. Readers interpreting returns can then follow the existing daily-account explanation. |
| How do I supply my own strategy? | Start with the supported strategy input and return. Follow one maintained signal into a target and through host admission. Offer direct injection and configured composition as alternatives once the reader can identify what will actually execute. End at the contract and tested external example. |
| How do I evaluate an idea? | Start from a research question and the claim the study could support. Use an offline artifact reference before asking for database setup. Follow qualified inputs through a frozen experiment to a comparison, then reopen the evidence and state its limits. Choose a notebook by question. |
| What happens after a Console action? | From the connected screen, choose a concrete task. Introduce scope, permission and prerequisites at the point of action. Follow submission, durable job, worker lease and visible outcome. Link operational recovery from the first ambiguous or blocked state. |
| Can a tool or agent do this work? | Begin with a read-only call. Interpret the shared reply, then check the role's authority and the operation's scope. Introduce durable identity before retries. A capability claim links to current qualification and any limits. |
| Where is the exact contract, and what is supported today? | Keep exact Python members, HTTP resources and tool payloads in reference. Link generated signatures from the explanation that gives them meaning. Give contributors a direct route to current product state, qualification evidence, and separately labelled target designs or history. |

A reader can enter any of these routes from the task index. Only the two accepted introductory tasks are proposed for **Getting Started**. Deeper guides link back to the particular prerequisite a reader may have missed. The top-level architecture explains cross-package handoffs. The package where a behaviour is implemented owns its detailed account.

## Pilot recommendation

Start with **the Python local replay from a clean client to a defensible explanation of zero orders**. This task has an agreed stopping point, retained run evidence, a real failure on a clean client and a middle passage whose current ordering leads readers to attribute results to the wrong configuration. It tests whether improved pacing changes what the reader understands. The Console connection remains an equally visible entry in the final navigation. It would make a smaller pilot, but a readiness screen alone would give the reviewer less evidence about interpretation late in a chapter. The rejected-rebalance design exercise in TRD-838 remains a useful SDK comparison.

| Chapter step | Why the reader needs this here | What it establishes for the next step |
| --- | --- | --- |
| Choose the replay and identify its inputs | A newcomer knows what Trader does and has chosen Python. Show which configuration the wrapper will load, which database the client must reach and where its connection values come from. | Before starting the load, the reader can predict which sample and strategy will run and recognise a connection failure. |
| Load the bars and run the declared configuration | A successful connection makes the fixture load possible. Explain what a row count verifies, then run the wrapper and retain its run identifier. | The reader can distinguish successful ingestion from a completed replay and identify their own run. |
| Inspect the result and account for the empty trades export | An empty export is ambiguous until attached to a completed run. Reopen that run's recorded signals, read the target quantities and explain the absence of orders. | The reader can tell a completed zero-order run from a failed command or evidence from a different run. |
| Hand off to the owning contract | The reader now has a concrete reason to ask how signals and fills are stored. Link directly to the relevant durable evidence and to the next authoring task. | The reader can revisit the result independently. The first exercise has a definite end before deeper SDK material begins. |

**Boundary.** Reconstruct the first-run lesson in the core tutorial and its immediate entry, setup and return links in Getting Started, the environment guide and maintained tutorial. Keep unrelated sections and executable fixtures with their owners. The proposed pilot has F-830-001 through F-830-006 and the replay portion of F-831-001. Apply F-833-002's whole-document reading to the complete lesson and the surrounding chapter transitions. Use [the retained replay](TRD-830-evidence.json) as comparison evidence and pin the actual pre-edit text, relevant configuration and tested command at pilot entry. Recheck any implementation drift. A fixture discrepancy becomes an explicit implementation or example issue.

**Human calibration.** Bring the before/after reading, claim trace, source and execution checks, independent reviews and editorial decisions to Jared. Ask a reader why the actual configuration matters *before* the command and what the stored signals establish at the end. Preserve the example's limits in the calibrated reference. A successful run or good opening alone cannot discharge the structural finding. General reconstruction begins after the human accepts a specific candidate.

## Proposed reconstruction order

The rows are proposed scopes for future work items. No row is a live assignment. Each eventual item takes its source and evidence from the named diagnostic packet and records any shared edit with its owning item. An ID in a row assigns lead verification there. The pilot and each substantial package also use the whole-document check. Findings span layers, so an owner follows the original acceptance condition through the relevant links before asking to close it.

| Priority and predecessor | Proposed package and boundary | Lead findings | Evidence expected |
| --- | --- | --- | --- |
| First, after design acceptance | Python first replay, as bounded above. | F-830-001–006, F-831-001 | Clean-client walkthrough, actual configuration, run identity, signal evidence and independent reader explanation. |
| First general package after pilot acceptance | Agent dispatch, authority and recovery. Correct the critical multiple-proposal account first. Keep current role authority, MCP replies, profile selection and dated qualification with their respective owners. | F-836-001–006, F-836-008–014 | Follow an allowed call, a rejection, a lost reply and a possible prior write. Identify the authorised actor, recorded evidence and safe next action in each case. |
| After pilot acceptance, alongside agent work | Published entry, Console and operational handoff. Reuse the pilot's Python destination. Connect the technical overview and the Console tutorial to existing architecture, worker ownership and frontend navigation. | F-837-002–006, F-837-008–009 | Both tutorials reachable by task. From the Console, explain connection status and distinguish API submission from worker execution. Verify the affected body links in the built site. |
| After pilot acceptance | Core execution and evidence. Separate strategy decisions, risk and account transitions, durable evidence, schema lookup and recovery. Keep the daily-account progression intact. | F-834-001, F-834-004–005, F-834-008–009, F-834-012–015 | Reopen a decision and a fill, distinguish admitted evidence from a committed prefix, and identify which operator actions mutate state. |
| After the core contract and pilot | Strategy composition and prediction integration. Carry one calculated signal into an actual decision. Move authoring, registration and prediction-loading detail to the appropriate task or package. | F-831-002, F-834-002–003, F-834-006–007, F-834-010–011, F-836-007 | Run the supported external example or record the underlying code issue. Identify the strategy, adapter, host and prediction-failure stage from source and evidence. |
| After pilot acceptance, coordinate with Console and core on shared references | Research design, examples and studies. Establish the evidence vocabulary offline, then distinguish each study's question, prerequisites, result and limits. Give current callable research operations their own sequence. | F-832-001–003, F-835-001–009, F-837-007 | Trace a frozen comparison from inputs to verdict. Verify permissions before a write, the E5 and E6 routes, and the pairs study's separate scientific and policy conclusions. |
| After destinations are settled, before estate integration | Support status, navigation and full-journey reading. Each author repairs the links they touch. The integration owner reconciles the entire published link baseline and the whole-document finding. | F-837-001, F-833-001–002 | Recheck the 249 failed links recorded across 63 pages, preserve working links and walk all five discovery journeys. Explain each materially revised guide's governing question, middle transition and conclusion. |

## Outlines for the substantial changes

Read each sequence from left to right. The first step gives the reader's starting knowledge. Each subsequent step uses a distinction established in the previous one. A specific passage move is part of the outline when it changes what the reader can infer. Exact member lists, command options and field descriptions stay in reference and take their order from the lookup task.

| Source or connected group | Conceptual outline and cross-page handoff |
| --- | --- |
| Product opening, Getting Started and core tutorial | Use the opening and two-task design in [TRD-838](TRD-838.md). The complete Python pilot outline above ends in run-specific evidence. The Console path introduces the dedicated demo fixture, connects the frontend to its API, then uses the Connection view to distinguish an available API, a compatible database and an empty trading view. Place cleanup after interpreting that result. |
| Cross-package architecture, concepts and Console API opening | Begin with one available observation. Follow its cutoff into the strategy context, then the resulting decision and the record its owner emits. Introduce the Console as a consumer of those records. For a command, begin with actor, scope and prerequisite, follow the API's durable submission to worker claim and lease, then return to the outcome the caller can see. Move status vocabulary to the support route and operator decisions ahead of shutdown in the procedure. |
| Core architecture, data model, schema and event store | The architecture explains who owns control, computation and persistence. The data model starts from the meanings of proposal, assessment and observed outcome, following the [rejected-rebalance outline](TRD-838.md#a-design-exercise-inside-the-sdk). Give financing its own causal sequence from rate and interval to account posting. The schema locates the representations for those concepts. The event store explains when a record is committed and which source actually backs a Console read. Link by identity from the model to storage, then to what can be reopened. |
| Core runtime, backtesting and operations | Start from a running or completed cycle. Identify the observation time and what a count measures. Follow account admission and state persistence to the last visible evidence. Group read-only inspection before the operator's decision to change state, then give mutation prerequisites, effects and recovery together. Keep the offline worked return and fill examples and label the supplied curves and assumptions. |
| Maintained strategy tutorial, composition notebook and authoring guide | Start with bars readers can inspect. Apply one signal, explain its value, use that value in a score or target and show which host consumes the result. Finish the same example before introducing an alternative strategy. The authoring guide picks up from a supported callable, proves what actually runs, then hands off to research for identity and registration. Place prediction-provider migration at the optional integration boundary. |
| Research architecture, package tutorial, research workflow and study index | Start with a question, introduce a durable reference when the result must be reopened, then establish qualified data and a frozen comparison. Explain dispatch and result ownership when they become necessary. Link transport and performance detail from their own mechanism. Put the first offline exercise before database-backed studies. The executable workflow gives the current callable path. Give delivery history and target design explicit destinations. |
| E5, E6, continuation and pairs studies | Begin each study with the claim under examination, comparator and prerequisite access. Establish which inputs are held fixed and what would count as evidence before presenting estimates or account results. In the continuation study disclose persistent writes before execution. In the pairs study explain the spread result before examining policy performance, summarise the account output and return to both questions. Preserve uncertainty and the example of a withheld verdict in the shock-response study. |
| Agent runtime, usage, roles, specialist entry and recovery | Start from a scoped request and a specific actor. Establish the admitted profile and role's available operations. Walk proposal, validation, dispatch and recorded outcome in order. At the middle transition ask whether a side effect may already have occurred. At a lost reply, reopen evidence before considering retry. Move field bindings, specialist budgets and historical qualification counts to the contracts they support. |
| MCP contract and tutorial, MLflow tutorial | Introduce the MCP reply envelope before capability payloads. Follow a real read-only initialisation, discovery and call into the reply. Contrast a structured rejection with loss of transport using the evidence each leaves. For MLflow, start from an admissible model, follow loading into a prediction, then identify which stage produced a particular failure. Keep exact configuration and signatures in their package references. |
| Current state, qualification and reference | Readers arrive with a named capability. Define implementation, qualification and availability before presenting campaign results. Identify evidence, scope and date, then link to the implementation or the target design, as appropriate. Open the exact generated entry from its conceptual owner. Label a historical queue at the heading a deep link actually reaches. |

## Source coverage and ownership

The groups below assign a primary design disposition to every reader source in the four Phase II packets. Exact paths are relative to the checkout. The [discovery register](../discovery-sources.jsonl) retains the per-source purpose, anchors, direct links, aliases and implementation evidence. The [authority map](../authority-map.md) supplies the conceptual dependencies. Read a source's group together with its Phase II row for the positive passages to preserve or the narrower correction required. Retaining an example means keeping it as executable evidence. A failed example requires its own resolution before the associated claim passes.

### Core and maintained strategies

[Located diagnostic evidence](TRD-834.md) · [second reading](TRD-834-second-reading.md)

**Core SDK.** Retain the package entry and scenario atlas as routes to mechanism owners. Link each example at the point a reader needs its contract.

`src/trader/README.md`, `src/trader/docs/behavior_atlas.md`.

**Execution and account evidence.** Restructure explanation by actor, time and durability. Keep model meaning, schema and query authority in their current package. Preserve the worked fills, reservations and daily-account derivation.

`src/trader/docs/architecture.md`, `src/trader/docs/backtesting.md`, `src/trader/docs/broker_and_portfolio.md`, `src/trader/docs/data_model.md`, `src/trader/docs/event_store.md`, `src/trader/docs/execution.md`, `src/trader/docs/market_data.md`, `src/trader/docs/results_and_metrics.md`, `src/trader/docs/runtime_hot_path_and_reconciliation.md`, `src/trader/docs/schema.md`, `src/trader/docs/strategy_and_risk.md`.

**Core setup and operations.** Keep configuration, usage, testing and operations as task or lookup destinations. Separate diagnosis from state-changing commands and historical migration evidence from current test ownership.

`src/trader/docs/configuration.md`, `src/trader/docs/operations.md`, `src/trader/docs/runtime.md`, `src/trader/docs/testing.md`, `src/trader/docs/usage.md`.

**First replay.** Reconstruct the first-result unit of the core tutorial for the pilot. Keep the loader and wrapper as sources of truth for inputs, configuration, outputs and run identity.

`src/trader/docs/tutorial.md`, `examples/load_sample_market_data.py`, `examples/run_reproducible_backtest.py`.

**Core executable examples.** Retain the separate direct-injection and configured entry points. Annotate what the offline notebook's curve establishes. Check that the external example implements the supported strategy before using it as evidence.

`src/trader/docs/backtesting_tutorial.ipynb`, `examples/run_injected_backtest.py`, `examples/run_injected_trader_service.py`, `examples/run_library_backtest.py`, `examples/run_library_trader_service.py`, `external_strategy_demo.py`.

**Maintained strategy implementations.** Keep the package boundary and catalogue as reference. Reorder the tutorial and notebook around one continuous example. Link the authoring guide from the supported contract and hand off registration to research.

`src/trader_standard/README.md`, `src/trader_standard/docs/architecture.md`, `src/trader_standard/docs/catalogue.md`, `src/trader_standard/docs/strategy_authoring.md`, `src/trader_standard/docs/strategy_composition_tutorial.ipynb`, `src/trader_standard/docs/tutorial.md`, `src/trader_standard/docs/usage.md`.

### Research services and studies

[Located diagnostic evidence](TRD-835.md) · [second reading](TRD-835-second-reading.md)

**Research entry and studies.** Give the offline exercise the earliest task link. Group demonstrations by scientific question. The index and usage guide describe which results are saved and which must be reproduced.

`src/trader_research/README.md`, `src/trader_research/docs/demonstration_journeys.md`, `src/trader_research/docs/research_evidence_tutorial.ipynb`, `src/trader_research/docs/tutorial.md`, `src/trader_research/docs/usage.md`, `notebooks/research/README.md`.

**Research services.** Keep record identity, data readiness, method, model, review and code ownership in their individual guides. Reorder architecture and experiment chapters around declaration, execution binding and retained evidence.

`src/trader_research/docs/architecture.md`, `src/trader_research/docs/artifacts_and_persistence.md`, `src/trader_research/docs/coding.md`, `src/trader_research/docs/data.md`, `src/trader_research/docs/experiments.md`, `src/trader_research/docs/knowledge.md`, `src/trader_research/docs/methodology.md`, `src/trader_research/docs/ml.md`, `src/trader_research/docs/review.md`.

**Research notebooks.** Retain each notebook as the authority for that study's inputs, computation and bounded scientific conclusion. Restructure the affected passages identified in the study outline. Preserve effective cases as reference examples.

`notebooks/research/allocation_research.ipynb`, `notebooks/research/continuation_research.ipynb`, `notebooks/research/cross_sectional_momentum_research.ipynb`, `notebooks/research/factor_residual_research.ipynb`, `notebooks/research/fixed_forecast_allocation_research.ipynb`, `notebooks/research/pairs_research.ipynb`, `notebooks/research/session_return_research.ipynb`, `notebooks/research/shock_response_research.ipynb`, `notebooks/research/signal_decay_research.ipynb`.

**Research example code.** Retain executable specifications and supplied functions with their owners. Link the chosen example from the workflow that meets its prerequisites. Keep output, setup and scope claims tied to the actual script.

`examples/alpha_evaluation.py`, `examples/frozen_study.py`, `examples/funded_admission.py`, `examples/python_research/function_idea.py`, `examples/python_research/risk.py`, `examples/python_research/strategy.py`, `examples/python_research_journey.py`, `examples/research_account_policy/risk.py`, `examples/research_account_policy/strategy.py`, `examples/research_account_policy_journey.py`, `examples/session_momentum_labels.py`.

### Agents, MCP and model integration

[Located diagnostic evidence](TRD-836.md) · [second reading](TRD-836-second-reading.md)

**Target designs and migration history.** Retain the charter workbook for design rationale. Lead from role and accepted scope into target mechanism. Label the dated roadmap as history at deep links and direct current authority questions to the live role and evidence guides.

`plans/agent_designs.md`, `plans/agent_designs/data_research.md`, `plans/agent_designs/experiment_design.md`, `plans/agent_designs/first_agentic_slice_implementation_plan.md`, `plans/agent_designs/knowledge_research.md`, `plans/agent_designs/long_running_operation_model.md`, `plans/agent_designs/quantitative_methods.md`, `plans/agent_designs/research_coordinator.md`, `plans/agent_designs/robustness_walk_forward.md`, `plans/agent_designs/strategy_engineering.md`, `plans/agentic_orchestration_redesign.md`, `plans/research_capability_roadmap.md`.

**Research agents.** Keep role authority, contracts, qualification and recovery in the package that owns them. Reorder the runtime and usage accounts around one decision. Keep the skill as operational input and the glossary as term lookup.

`src/trader_agents/README.md`, `src/trader_agents/docs/architecture.md`, `src/trader_agents/docs/checkpointing_and_recovery.md`, `src/trader_agents/docs/contracts.md`, `src/trader_agents/docs/coordinator.md`, `src/trader_agents/docs/glossary.md`, `src/trader_agents/docs/mcp_integration.md`, `src/trader_agents/docs/model_runtime.md`, `src/trader_agents/docs/qualification.md`, `src/trader_agents/docs/roles_and_authority.md`, `src/trader_agents/docs/specialists.md`, `src/trader_agents/docs/tutorial.md`, `src/trader_agents/docs/usage.md`, `src/trader_agents/skills/definition-review/SKILL.md`.

**MCP.** Transport owns initialisation, the common envelope and error semantics. Introduce these once, demonstrate a read-only call, then link to exact per-tool catalogue entries and service-owned payload meanings.

`src/trader_mcp/README.md`, `src/trader_mcp/docs/architecture.md`, `src/trader_mcp/docs/configuration.md`, `src/trader_mcp/docs/contracts.md`, `src/trader_mcp/docs/tools.md`, `src/trader_mcp/docs/tutorial.md`, `src/trader_mcp/docs/usage.md`.

**MLflow.** Retain the optional adapter boundary and notebook as the runnable example. Give each admission, loading or prediction failure a specific point in the tutorial, with parameter and return details in usage.

`src/trader_mlflow/README.md`, `src/trader_mlflow/docs/architecture.md`, `src/trader_mlflow/docs/mlflow_prediction_tutorial.ipynb`, `src/trader_mlflow/docs/tutorial.md`, `src/trader_mlflow/docs/usage.md`.

### Shared documentation and the Console

[Located diagnostic evidence](TRD-837.md) · [second reading](TRD-837-second-reading.md)

**Checkout and contributor guidance.** Retain checkout instructions, agent guidance, test ownership and contributor verification in their existing sources. Keep the documentation governance index available to contributors when the product home moves.

`AGENTS.md`, `README.md`, `apps/trader-console/AGENTS.md`, `apps/trader-console/CLAUDE.md`, `docs/README.md`, `docs/development_harness.md`, `docs/documentation_information_architecture.md`, `docs/documentation_quality_gate.md`, `docs/functional_refactoring_control_document.md`, `docs/python_code_quality.md`, `docs/test_architecture.md`.

**Product entry and conceptual navigation.** Make the published home the technical overview from Start here. Make Getting Started a distinct section, offer both task entries, keep environment prerequisites with each path, and route later tasks through the journeys index. Cross-package mechanism and dependency maps stay at root.

`docs/architecture.md`, `docs/concepts.md`, `docs/environment.md`, `docs/journeys.md`, `docs/start_here.md`, `docs/system_architecture.md`, `docs/workflows/getting_started.md`.

**Diagrams.** Keep the diagram sources and index. Link the architecture overview to its component diagram, trace the market observation and runtime cycle in the execution account, and check the actor and state transitions against the research and Console workflows.

`docs/diagrams/README.md`, `docs/diagrams/components_boundaries.mmd`, `docs/diagrams/flow_research_evidence.mmd`, `docs/diagrams/market_data_lifecycle.mmd`, `docs/diagrams/sequence_runtime_cycle.mmd`, `docs/diagrams/state_console_execution.mmd`, `docs/diagrams/trader_overview.mmd`.

**Operations, intent and support.** Retain the operator hub, product intent, current state and history as distinct destinations. Put qualification vocabulary before current claims, carry provenance into deep links and keep verifiable operational actions with their service owner.

`docs/capability_status.md`, `docs/history/README.md`, `docs/operations.md`, `docs/product_intent.md`, `docs/product_state.md`.

**Generated and curated reference.** Retain the navigation index and exact generated Python signatures as lookup destinations. The explanation that establishes a type's meaning links directly to its rendered entry, including deep links after moves.

`docs/reference.md`, `docs/reference/api/backtest.md`, `docs/reference/api/research.md`, `docs/reference/api/risk.md`, `docs/reference/api/strategies.md`.

**Research journeys across packages.** Give authors, researchers and operators one route for each task. Separate the scientific question and executable workflow from job submission, worker lease, monitoring and recovery. Package guides retain internal contracts.

`docs/research.md`, `docs/workflows/managed_research_operations.md`, `docs/workflows/research.md`, `docs/workflows/research_operations.md`.

**Console and demonstrations.** Retain the demo runbook and CLI as startup authority. Lead from the screen to API-owned state. Keep the API guide responsible for command admission and the worker responsible for execution. Treat Superset as a separate demonstration with its own prerequisites.

`apps/trader-console/README.md`, `examples/console_demo/README.md`, `examples/console_demo/__main__.py`, `examples/register_console_strategy.py`, `examples/superset_demo/README.md`, `examples/superset_demo/__main__.py`, `src/trader_console_api/README.md`, `src/trader_console_api/docs/architecture.md`, `src/trader_console_api/docs/tutorial.md`, `src/trader_console_api/docs/usage.md`.

## Navigation changes and review decision

The proposed public home reuses the ecosystem introduction. The checkout README stays a contributor and installation entry. The existing documentation index keeps its contributor rules, and its incoming contributor links continue to target those rules. Under Getting Started, the Console task points to the maintained demo and the Python task points to the core lesson. Keep the frontend guide reachable from the Console task and the maintained strategy guide reachable from the replay's next step. After any move, check the published source route, destination, fragment and return path. The [rendered-link inventory](TRD-833-site-links.json) identifies current failing edges, including links to checkout-only source files. A new title or a passing strict build alone supplies no evidence that a reader can follow a link.

**Review requested.** Review the proposed journeys beyond Getting Started, the outlines and ownership above, the package sequence, and the bounded Python pilot. The historical Console design attachment remains a discovery input. This design gives current public capability claims to the implemented API, frontend and qualification sources. Revisit the attachment's publication only if its owner proposes a change. All 60 findings carry forward to reconstruction. Design acceptance opens only the specified pilot. The next independent session should first read TRD-838's recorded decision and the corresponding work item.
