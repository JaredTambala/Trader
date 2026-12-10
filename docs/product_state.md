# Trader Product State

This guide records what Trader implements, how it has been exercised and how a caller can use it. Those questions can have different answers for the same capability. Use the [capability matrix](#capability-matrix) to find the operation you need, then follow the evidence for its exact provider, revision and execution path.

## How the accepted vision maps to the implementation

The [accepted product direction](product_intent.md#accepted-product-direction) includes open-ended exploration through funded operation. The December baseline supports the following distinctions. In the historical equity evidence below, a *funded backtest* uses simulated starting capital and enforces the stated account constraints. Real-money operation refers to a funded brokerage account.

| Area | What a researcher can use today | Intended capability still to establish |
| --- | --- | --- |
| Exploration and data | [Executable notebooks](../notebooks/research/README.md) inspect retained observations and keep findings, including inconclusive ones. Saved Console data scopes can replay exact retained inputs or report missing evidence. | A researcher can create an arbitrary notebook workspace, import a personal dataset, combine it with Trader data and reopen that analysis. Historical provider vintages and asset membership need evidence for each data source. |
| Statistical research and agents | Scoped agents can retrieve sources and hand off component work. The [capability matrix](#capability-matrix) records bounded parameter searches, sealed holdouts and inference with a pinned local MLflow model. | A fitted model can be traced from training or import through held-out evaluation. Walk-forward testing combines successive out-of-sample intervals. Independent agent challenges and concurrent supervision need qualification across studies. |
| Portfolio execution | Historical replay produces orders and fills under declared assumptions. Alpaca paper is the supported external brokerage path. The [paper qualification campaign](_packages/trader/runtime.md#paper-qualification-campaign) uses internal fixtures for admission, interruption and recovery. | User-approved funded execution, comparison against simultaneous paper fills, and recovery after ambiguous external submission need their own implementation or venue qualification. A passing backtest grants no trading authority. |

Development baseline reviewed on 2026-12-09.

## What a researcher can do on 9 December 2026

Start with a question and choose a route. A researcher who has a rule can submit Python source, freeze the data and assumptions, run a historical account and reopen the resulting fills. A researcher with a book can retrieve exact passages and work towards a checked component. Studying that component on historical data then requires a compatible execution implementation, a qualified scope and the appropriate study authority. A checked calculation alone says nothing about whether it predicts returns. The human can reject a study or record that the evidence is insufficient. [Python research journey](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/tests/cross_package/workflows/test_python_research_journey_postgres.py) · [Source and component evidence](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/src/trader_research/knowledge/component_evidence.py) · [Human decision with unresolved reviews](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/tests/cross_package/qualification/test_uj09_postgres_browser_campaign.py)

The evidence revision is [`49039cf`](https://github.com/JaredTambala/Trader/commit/49039cfed62ee4319d3394a84e18558d7949f5e7), the clean `main` and `origin/main` observed on 9 December. All four jobs passed in [CI run 48185504233](https://github.com/JaredTambala/Trader/actions/runs/48185504233). The four failures on the [4 December baseline](https://github.com/JaredTambala/Trader/actions/runs/47311230932) and [its archive](https://github.com/JaredTambala/Trader/actions/runs/47310747198) belong to those revisions. The table below identifies the tested collaborator or the historical profile. Availability describes the checked-in configuration and known entry point. Provider credentials, installed operator state, and the availability of a particular production deployment were outside this review.

| User outcome and entry point | Implementation / qualification | Access, evidence and stopping point |
| --- | --- | --- |
| Find what data a study can use. Python Data services or authenticated Console data qualification. | Implemented. Integration for saved scope and preflight. Provider-specific fitness and availability were not requalified. | The manifest, quality report, source policy, symbols and UTC window travel together. Canonical equity replay rechecks the retained snapshot and qualified content digest. A missing snapshot or changed content blocks replay. Provider catalogue access and loading require separate configuration. [Replay identity](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/src/trader_research/experiments/backtests/execution.py) · [Console scope and stale-input tests](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/tests/cross_package/workflows/test_console_data_to_backtest.py) |
| Inspect a source and test the meaning of a proposed signal. Scoped Supervisor search, exact reads and Methods proposals. | Implemented for bounded retrieval and component checking. Focused for scope, exact hashes and field support. Partial for general textbook-to-signal discovery. | A source grant selects exact file and index generation. An exploratory passage has a locator and can inform a discussion. A formal source-supported field needs an allowed assertion matching the value. Missing, conflicting or replaced sources can block attribution. Meaning acceptance, permission to code, independent checks and human adoption each have their own evidence. [Knowledge boundary](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/src/trader_research/knowledge/component_evidence.py) · [Adversarial and positive cases](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/tests/trader_research/knowledge/test_component_evidence.py) · [Authoring history](#console-component-authoring-evidence) |
| Express a rule and replay it through an account. Python, maintained components and research specifications. | Implemented. Integration for the strategy host, risk manager, internal execution and stored results. | Core owns completed-bar inputs, risk, orders, fills and cash. Standard supplies indicators, signals, target allocation and risk policies. Research pins and reopens source, validation and run identities. Edited thresholds or position sizes can change actual fills. Corrupt lineage and ambiguous persistence block reuse. [Maintained strategy](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/src/trader_standard/strategies/target_rebalance.py) · [Internal replay](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/tests/cross_package/workflows/test_portable_strategy_backtest.py) · [Four-run PostgreSQL oracle](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/tests/cross_package/workflows/test_python_research_journey_postgres.py) |
| Submit, reopen and decide in the browser. Console frontend, authenticated HTTP services and a separate worker. | Implemented for bounded workflows. Integration tests cover API, worker, PostgreSQL and browser with specified fixtures. | A saved scope becomes an immutable definition and queued command. A worker claims it, executes the runner and persists a result. The human sees eligibility for comparison and can record a separate decision. An expired reserved run can require reconciliation. The candidate-to-protocol path accepts one Data requirement with one symbol even though the engine supports multi-asset replay. [Worker and restart](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/tests/cross_package/workflows/test_console_execution_to_review.py) · [Candidate constraint](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/src/trader_research/experiments/human_proposals.py) · [Browser decision and reopen](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/tests/cross_package/qualification/test_uj09_postgres_browser_campaign.py) |
| Compare parameter choices and challenge the selection. Research services or the configured MCP server. | Implemented for optimisation-specific tests. Controlled for built-in grid and seeded random at `3cd5928`. Integration for the local tool-handler chain. | Select on one region, retain every trial, run the sealed holdout, then request Evaluation and Adversarial evidence. A mismatched selected strategy or dataset blocks Evaluation. Ledger attacks and immutable variants have distinct owners. The default MCP template leaves backtests disabled. Optimisation has a second execution gate. [Handler chain and collaborators](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/tests/cross_package/workflows/test_mcp_optimization_evidence_graph.py) · [Holdout validation](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/src/trader_research/review/evaluation/optimization.py) · [Server policy](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/src/trader_mcp/catalogue/policy.py) |
| Use a fitted model in a backtest. ML deployment services and optional MLflow adapter. | Implemented for parity and inference. Integration on pinned local pyfunc and separately on the MCP-to-backtest path. Upstream MCP training and downstream drift workflows are absent. | Supply an immutable model reference, compatible feature evidence and expected outputs. The optional adapter compares actual outputs before binding a strategy. The MCP integration seeds upstream records and uses a fixture adapter. The separate real pyfunc test uses a temporary SQLite tracking store. Neither establishes a training, registry promotion or remote-model service. [Adapter](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/src/trader_mlflow/inference.py) · [Local pyfunc](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/tests/cross_package/workflows/test_mlflow_inference_adapter.py) · [MCP fixture boundary](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/tests/cross_package/workflows/test_mcp_ml_tools.py) |
| Ask the Coordinator to delegate and inspect the evidence. Agent CLI, role-scoped MCP and Console conversation workers. | Partial for the whole research loop. Implemented for bounded session and authoring paths. Focused or integration evidence varies by role and checked conversation. | CLI manifest and session validation are offline. Execution requires the model profile, checkpointer and role-scoped services. The Console also has Methods and Engineering authoring paths. For agent authoring, the server checks the role, current grant, scope and permitted effects. Direct research tool callers face the configured prerequisites and gates of the handler. A catalogue stewardship label does not authenticate a caller. Missing authority or an inadmissible model response can end a turn. [CLI](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/src/trader_agents/application/cli.py) · [Live grant checks](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/src/trader_agents/application/authoring_binding.py) · [Server-side authority](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/src/trader_mcp/protocol/authoring.py) |
| Investigate a hypothesis independently in a notebook. Research notebooks and public Python libraries. | Implemented for named studies and execution primitives. Focused exploratory results, with integration evidence for the underlying account mechanics. | Each study declares its data or retained result dependencies. The notebooks record rejected and unresolved hypotheses as well as results worth further work. They include researcher-defined estimation, attribution and sensitivity analysis. No general service compiles walk-forward studies or stitches out-of-sample results. [Study inputs and dispositions](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/notebooks/research/README.md) · [Platform versus researcher responsibilities](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/src/trader_research/docs/demonstration_journeys.md) · [Walk-forward frontier](https://app.notion.com/p/3d0e5fade831816c9f9dce114b2d65d1) |
| Operate a paper runtime. Injected service wrapper, operator CLI and scoped Console paper commands. | Implemented for human admission and paper operations. Deterministic integration covers local stores, an internal broker and bounded doubles. | Human admission pins exact evidence and can expire or be revoked. A requested command needs a running consumer. In core, start acknowledges an already-running process and reconciliation failure has an ambiguous outcome. No research agent receives order or broker authority. Venue connectivity and funded-live readiness were unverified. [Service wrapper](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/examples/run_injected_trader_service.py) · [Admission](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/src/trader_research/governance/paper_admission.py) · [Runtime commands](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/src/trader/runtime/operator_control.py) · [Campaign collaborators](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/tests/cross_package/qualification/test_paper_trading_admission_campaign.py) |

### What the representative paths establish

On 9 December the nine local modules below ran against the frozen source using Python 3.12.9, the local development dependencies, temporary stores, internal simulation, fixture agents and the local MLflow pyfunc. All 23 tests passed with two dependency warnings. No operator database, external broker, model API or paid inference was used. The focused checks provide high confidence for these bounded cases. The separate local PostgreSQL check described below exercised the worker journey. The execution-to-review browser journey also ran locally. The separate UJ-09 blocked-outcome evidence remains tied to its named campaign.

The command was `python -m pytest -o addopts= -q -rs tests/cross_package/workflows/test_portable_strategy_backtest.py tests/cross_package/workflows/test_python_revision_lineage.py tests/cross_package/workflows/test_mcp_optimization_evidence_graph.py tests/cross_package/workflows/test_model_universe_backtest.py tests/cross_package/workflows/test_mcp_ml_tools.py tests/cross_package/workflows/test_mlflow_inference_adapter.py tests/trader_research/knowledge/test_component_evidence.py tests/trader_agents/mcp/test_role_scoped_runtime.py tests/cross_package/qualification/test_console_agent_session_authority.py`. The worktree's `src` and repository root headed `PYTHONPATH`.

In the local optimisation fixture, the caller loads sample CSV bars into a temporary DuckDB event store, splits them into non-overlapping selection and holdout windows and enables two execution gates. Real FastMCP handlers validate handwritten strategy and risk source, run two trials and produce a portfolio holdout, evaluation and attack report. The fixture strategy is deliberately empty and artifacts live in memory. This demonstrates evidence handoffs without implying durable production storage, model judgment or a profitable winner. [Optimisation journey](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/tests/cross_package/workflows/test_mcp_optimization_evidence_graph.py)

Console evidence has several levels. The in-process data-to-backtest test uses real FastAPI routers and persistence doubles and ends with a command. On the same baseline, 20 API and worker tests passed with `python -B -m pytest -p no:cacheprovider -q tests/cross_package/workflows/test_console_data_to_backtest.py tests/trader_console_api/services/test_paper_operator_commands.py tests/trader_console_api/routers/test_paper_operator_commands_router.py tests/trader_console_api/services/test_backtest_worker.py`. The separate `CONSOLE_EXECUTION_TESTS=1 python -B -m pytest -p no:cacheprovider -q tests/cross_package/workflows/test_console_execution_to_review.py` passed one test against a disposable Docker PostgreSQL database. The worker executed controlled bars, produced internal fills, replayed a command idempotently and reopened the human rejection with seeded review records. The test docstring describes standalone comparison as ineligible, but its executed assertion expects eligibility on this fixture. An expired reservation without producer evidence went to reconciliation. An independent run of `CONSOLE_EXECUTION_BROWSER_TESTS=1 python -B -m pytest -o addopts= -p no:cacheprovider -q tests/cross_package/workflows/test_console_execution_to_review_browser.py` passed one real Chromium journey on the frozen source, with a worker and PostgreSQL. The distinct UJ-09 browser campaign covers decisions with missing scientific reports. Seeded review inputs and demonstrator authentication limit what those journeys establish about independent scientific producers and an installed deployment. [Command submission](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/tests/cross_package/workflows/test_console_data_to_backtest.py) · [Worker execution](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/tests/cross_package/workflows/test_console_execution_to_review.py) · [Blocked decision in Chromium](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/tests/cross_package/qualification/test_uj09_postgres_browser_campaign.py)

### Discrepancies and questions for the Product Owner

- **Availability of orchestration.** The earlier initial-slice description called the runtime branch-only. The frozen main tree contains both the CLI and the Console conversation worker. The older deterministic profile at `b1f49bd` qualified a removed composition. Individual momentum and reversal runs reached independent checks and separate adoption. General reliability of current model decisions remains unknown. [Qualification baselines](#qualification-baselines) · [Authoring evidence](#following-a-definition-from-methods-to-human-adoption) · [Notion first-slice record](https://app.notion.com/p/3d0e5fade8318147b341f9468b914767)
- **M1.5 scope.** The milestone calls for a selected idea and transfer to a different unprepared idea from additional books. Verified passage retrieval or a successful named signal meets only part of that criterion. The saved 10/30 EMA correction reached Methods on an isolated candidate and produced no admissible successor. The failure cause remains unresolved and the correction is parked for observability review. A separate headless diagnostic at `01b13aa1` used an offline provider and the real checker. A fresh kernel retained 257 events in its successful turn. The [diagnostic review record](https://app.notion.com/p/431e5fade831817082eae18bfb9fa491) identifies the separate worktree and outstanding human review. Its offline successor does not resolve the failed live correction at the frozen baseline. [M1.5 scope](https://app.notion.com/p/429e5fade8318188b92beb46df3a5fe2) · [Parked correction](https://app.notion.com/p/431e5fade8318135975bdc0dbde7ff21)
- **Research and deployment.** The [formal manual](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/docs/manual/index.md) describes the researcher's path through discovery, research and exploitation. The candidate route, notebooks, model adapter and paper service have different inputs and authorities. At the time of that review, interface ownership, human decisions and the handoff to operations were open product questions. The [accepted December direction](product_intent.md#accepted-product-direction) assigns scientific judgment and funded activation to the researcher and order management to the engine. The current implementation supplies no automatic promotion from a run, component check or agent conclusion to trading authority. [Experiment scope](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/src/trader_research/experiments/human_proposals.py) · [Paper governance](https://github.com/JaredTambala/Trader/blob/49039cfed62ee4319d3394a84e18558d7949f5e7/src/trader_research/governance/paper_admission.py)

## How To Read Capability State

Take a researcher who wants to compare strategy parameters on historical data. A search of the tool catalogue can tell them that a command exists. They still need to establish what was tested and whether their server permits the run. Three independent dimensions describe a capability:

| Dimension | Values | Question it answers |
| --- | --- | --- |
| Implementation | `absent`, `partial`, `implemented` | Which part of the behaviour exists in the product? For a partial capability, identify the working operation and the missing step. |
| Qualification | `none`, `focused`, `integration`, `controlled` | What is the strongest evidence for that behaviour? A focused check exercises a bounded case. Integration joins specified collaborators. Controlled qualification accepts a frozen revision under a named profile with recorded conditions and exclusions. |
| Availability | `unregistered`, `registered`, `gated`, `operator_only`, `deferred` | Through which surface and under whose authority can a caller act? A server can list a registered tool while its execution gate is closed. A library operation can be available to Python callers independently of MCP. |

`Implemented` does not mean autonomously orchestrated. For an agent, identify the registered route and allowed actions. For a Console user, look for a human-facing command and its scope. For a release claim, use the record for the relevant profile and revision.

### Check a parameter optimisation run

Suppose you want the built-in grid search to try a fixed set of parameters. Trader can run the trials, retain the full ledger and identify the selected trial. That is the implementation claim in the **Parameter optimisation** row. The row's controlled qualification covers the built-in grid and seeded-random providers. The [qualification baseline](#qualification-baselines) identifies the frozen revision `3cd5928`, dated 21 July 2026. Its acceptance record names the providers that passed and records Optuna and MLflow tracking as unqualified in that release. The [archived acceptance procedure](history/research_agents/research_operations_before_package_ownership.md#57s-acceptance-record) names the evidence and gives the read-only inspection query for that verification database. The release verifier records the result for that revision. [Provider acceptance checks](https://github.com/JaredTambala/Trader/blob/main/tests/cross_package/qualification/test_postgres_optimization_acceptance.py)

To check availability on your server, inspect tool discovery and `mcp_get_config`. The run tool requires an event store, Trader configuration and permission to run backtests. The MCP handler's `_runtime_error` applies a further check when the request would execute an optimisation. [Execution gate in the MCP handler](https://github.com/JaredTambala/Trader/blob/main/src/trader_mcp/tools/experiments.py#L230)

<!-- verified: source-excerpt ../src/trader_mcp/tools/experiments.py -->
```python
if optimization and not environment.allow_optimization:
    return _blocked(
        command,
        "optimization_not_allowed",
        "Optimization execution requires TRADER_MCP_ALLOW_OPTIMIZATION=true.",
        SideEffect.LOCAL_MUTATING,
    )
```

A caller who sees the tool but receives `optimization_not_allowed` has learned something about this server's policy. No trial ran as a result of that request. A caller with the gates open and validated inputs can run the study, reopen the ledger and inspect the separate holdout and review evidence. A passing provider qualification tells either caller which execution path was tested. The study's own evidence determines what can be said about the selected strategy. [Parameter selection and independent review](workflows/research.md#parameter-optimisation-and-independent-audit)

For a different capability, start with its matrix row and the [known limits](#known-product-limits). Then follow the path you intend to use: [an authenticated Console session](#human-research-entry-boundary), [a research workflow](#supported-research-workflows), or [an equity study](#equity-programme-qualification-boundary). If a result carries several identities, [Product Authority](#product-authority) identifies the owner of the underlying record.

## Capability Matrix

Read the product position alongside all three columns. Some rows name more than one operation: Data inventory is registered while loading is gated, for example. The higher-level orchestration row includes session and conversational authoring paths. The [Console authoring evidence](#console-component-authoring-evidence) records the outcomes for individual conversations.

| Capability | Implementation | Qualification | Availability | Product position |
| --- | --- | --- | --- | --- |
| Data discovery, inventory and quality | implemented | controlled | registered; loading gated | Produces exact dataset manifests, asset-aware quality reports and bounded load evidence. Reports preserve raw bars and distinguish exchange closures, lifecycle bounds, sparse no-trade activity, provider zero-activity bars, provider-wide gaps, and local ingestion loss with per-symbol actions. `data_discover_symbols` publishes explicit complete/partial/stale/unavailable catalogue state plus separate discover-only/load-capable/unavailable loading capability. Console dataset responses preserve the distinction; `data_create_research_snapshot` persists an exact manifest/quality pair for resumable workflows. |
| Knowledge source registration and ingestion | implemented | integration | registered | Full-document text ingestion, evidence units, embeddings, lexical/vector retrieval and bounded dereferencing are operational. |
| Methodology extraction and method cards | implemented | integration | registered | Reliable for bounded, locally evidenced methods. Composite book-scale frameworks remain outside the represented model. |
| Implementation admission | implemented | controlled | registered | Handwritten, maintained, AI-produced and method-produced strategy/risk/objective source enters one content-addressed validation path. |
| Strategy and risk specifications | implemented | controlled | registered | Parameters and ordered risk behavior are immutable and separate from data scope. |
| Backtest specifications and execution | implemented | controlled | registered; execution gated | Runs exact Data Agent scope with costs, initial state, risk evidence and canonical Postgres results. |
| Parameter optimisation | implemented | controlled for built-in grid/random | registered; execution gated | Complete trial ledgers, deterministic selection, sealed holdout, optional lazy Optuna and non-authoritative tracking projection. |
| Optimisation Evaluation and Adversarial audit | implemented | controlled | registered | Evaluation judges matching holdout evidence; Adversarial plans and judges immutable optimisation variants. |
| General robustness attacks | partial | focused | partially registered | Optimisation-specific attacks exist. General cost, window, concentration, perturbation and regime attacks remain open. |
| Runtime prediction contracts | implemented | integration | library capability | Point-in-time feature batches, immutable model identity, typed predictions, failure policy and bounded prediction evidence. |
| ML deployment and strategy binding | implemented | integration | registered; model loading gated | Loads a pinned local MLflow pyfunc model, validates parity, maps compatible outputs through strategy policy and supports synchronized-universe backtests. |
| ML feature, training, evaluation and registry lifecycle | absent | none | deferred | MCP cannot yet engineer feature sets, build training datasets, fit models, reconcile runs, evaluate versions or produce immutable registry refs end to end. |
| Prediction monitoring and drift | absent | none | deferred | Prediction events exist, but summarisation, realized-target joining and drift reports do not. |
| Walk-forward optimisation | absent | none | deferred | Provider-neutral optimisation can be reused inside folds, but fold planning, locked OOS execution, stitching and audit are not implemented. |
| Attribution and broad performance critique | partial | focused | partially registered | Backtest and optimisation reports contain substantial measures; general attribution and skeptical evaluation tools remain open. |
| Higher-level orchestration | partial research loop, with implemented Coordinator, Data, Strategy and conversational Methods paths | focused and integration for bounded paths | CLI and configured Console worker on main, model and runtime gates apply | Strict model programs, role-scoped MCP, typed agenda/delegation/return/decision contracts, bounded parallel scheduling, canonical evidence verification, operator interrupts, PostgreSQL checkpoint integration, and a CLI are implemented. Controlled qualification remains outstanding. |
| Live or paper runtime mutation by research agents | intentionally absent | not applicable | prohibited | Research agents cannot place orders, mutate brokers, clear halts or deploy into an active runtime. |

## Qualification Baselines

The strongest controlled baseline is the 56/57 implementation, specification, backtest and optimisation release:

- Git tag: `verification-57i-freeze-v6`
- Revision: `3cd5928533bb678cd387955a0efd7dd19f6d046a`
- Acceptance authority: `verification_control.acceptance_records`
- Qualified providers: built-in grid and seeded-random optimisation
- Explicitly not qualified in that release: Optuna and MLflow provider profiles

Runtime prediction and model-backed strategy integration were subsequently implemented in commit `577c774`. They have
focused, broad-regression, real local MLflow and isolated Postgres integration evidence, but they are not part of the
v6 controlled acceptance record. A future qualification task must preserve that distinction.

The removed Data/design/fixed-workflow composition surface remains frozen and historically controlled under the
`controlled_orchestration_v1` profile:

- Git tag: `verification-orchestration-v1-freeze`
- Revision: `b1f49bd2e8f71bedc4bd66724df756a5935f3eca`
- Acceptance authority: `verification_control.orchestration_acceptance_records`
- Acceptance status: `passed`
- Qualified specialists: Data Agent and Experiment Design Agent under bounded deterministic coordination
- Qualified workflow: `supplied_implementation_to_evidence`, with operator approval authority

All seven responsibility-named phase records passed on that revision with empty blockers, matching freeze identity,
passed isolation and unchanged operator fingerprints. The retained call ledger contains 88 calls: 86 accepted calls
plus one deliberately lost response and its one identical retry with matching argument and result identities. Local
bounded-scale evidence covers the eight-explicit-task limit and a three-symbol/1,000-bar baseline; these measurements
are not universal service-level objectives. The acceptance record explicitly excludes prose-to-task inference,
dynamic specialist-task binding, unavailable specialist routes, optional external providers, deployment, paper
trading and live trading. This evidence does not apply to the model-backed replacement on the current branch.

## Known Product Limits

- The current Coordinator, Data Research, and Strategy Engineering components invoke a configured model, but focused
  and production-shaped development tests do not establish controlled behavioral reliability. Frozen production
  qualification remains outstanding.
- Research tools do not place live orders or mutate paper/live sessions.
- Complex source-discovered composite methodologies are not represented faithfully. Current page-text extraction and
  local deterministic span assembly do not provide structure-aware, iterative, multi-source dossier research or an
  implementation-brief handoff; the active design is planning-only.
- ML training, model evaluation, registry promotion and monitoring are not an end-to-end toolchain.
- General robustness and walk-forward optimisation are not implemented.
- The first agentic slice stops at exact Data readiness plus an admitted strategy/risk implementation. It does not yet
  design or execute an experiment, run a backtest, perform robustness/WFO, or recommend paper trading.
- Coding Workspace defines an operating-system sandbox boundary. Its real Docker path passes development isolation,
  cleanup, deadline, output, and resource checks but is not controlled until rebuilt from and retained against the
  exact slice freeze; implementation admission remains a separate deterministic verdict.
- Backtest, holdout and audit evidence can support a research conclusion; none independently grants deployment
  permission.
- A human-owned `paper_candidate_admission` governance artifact now records exact strategy/risk/data versions,
  evidence digests, risk limits, broker/account scope, monitoring policy, unresolved limitations, expiry, rejection, and
  append-only revocation.
  Its validator fails closed on missing or changed evidence and rejects agent/MCP principals. The Console paper
  operations read model is available through `/api/paper/runtime`; authorized human operators can submit admission-
  validated commands through `/api/paper/commands`, and the core runtime consumes them through existing halt, stop,
  and reconciliation primitives. The read projection remains separate from producer runtime mutation. The retained
  deterministic paper qualification campaign is implemented in
  `tests/cross_package/qualification/test_paper_trading_admission_campaign.py`; it supports the current paper horizon
  and does not establish funded-live readiness.

## Supported Research Workflows

### Supplied Strategy To Evidence

This is the strongest current end-to-end workflow:

```text
Data Agent manifest and quality report
  -> strategy and risk implementation registration
  -> implementation validation
  -> strategy and ordered risk-stack specifications
  -> backtest specification and validation
  -> canonical multi-asset backtest
  -> result retrieval and comparison
```

The source may be handwritten, externally supplied, or produced by Strategy Engineering in an isolated Coding
Workspace. Method-card provenance is optional and cannot weaken validation.

### Parameter Selection And Independent Review

```text
passed selection-region backtest specification
  -> validated closed-input objective
  -> provider-neutral optimisation plan
  -> complete grid, seeded-random or configured Optuna trial ledger
  -> exploratory selected specification
  -> separately executed sealed holdout
  -> Evaluation report
  -> Adversarial attack plan
  -> Supervisor-executed immutable variants
  -> Adversarial report
```

The optimiser proposes parameters but cannot change data identity, implementation identity, costs, holdout boundaries
or fold boundaries to obtain a favorable score.

### Source-Backed Methodology

```text
approved source reference
  -> complete-document ingestion
  -> evidence retrieval and bounded text dereferencing
  -> methodology candidate
  -> target-conditioned evidence packet
  -> cited field extraction and validation
  -> canonical draft
  -> explicit publication
  -> optional implementation producer
  -> normal implementation admission
```

Blocked extraction is valid product output. The system must not invent unsupported detail to force a method card.

### Model-Backed Backtest

The currently implemented portion starts after model and feature artifacts already exist:

```text
immutable model-version ref and passed feature-set evidence
  -> deployment manifest
  -> gated adapter parity validation
  -> strategy implementation with typed prediction requirements
  -> strategy specification with prediction bindings
  -> backtest specification
  -> model-backed per-symbol or universe-snapshot backtest
  -> prediction -> strategy input -> order -> risk -> fill lineage
```

There is no registered MCP-only path producing the prerequisite model and feature artifacts yet.

## Human research entry boundary

The authenticated Console supports selecting existing stored data or a frozen equity cohort, qualifying the exact
selection and saving a named scope. The retained symbols, UTC window, source policy and Data evidence are handed to
run setup without entering lineage JSON. Maintained strategy/risk admission creates real canonical validation reports
and current installed-source pins; it is a no-data implementation check, separate from replay performance.

The data form selects multiple symbols and an exact UTC window from one compatible retained equity capture.
Qualification runs in a separate durable worker; the browser can resume its status and restore the saved selection.
Frozen captures are read in bounded database batches and verified in full, with a one-million-row parent limit.
The validated parent remains in memory. Ordinary ingestion qualification retains its 250,000-row selection limit.
An explicit extended-hours acknowledgement permits retained outside-session bars when regular-session coverage is
complete and the other supported quality checks pass. Original quality warnings remain visible. Preflight counts
verified observations and warmup for frozen scopes, allowing full calendar years without a continuous-minute estimate.
See the [stored-data tutorial](_packages/trader_console_api/tutorial.md#4-qualify-existing-data-and-reopen-its-exact-scope)
for selection, qualification, recovery and the optional study-eligibility limit.

Named experiments group durable run commands while each command pins its own immutable configuration and data scope.
The experiment workspace retains queued, running and terminal attempts, including failures with no producer result.
Run setup preserves a browser draft scoped to the authenticated person, server scope and experiment. Reloading an
uncertain submission retries its original identity. Worker publication uses core experiment/run records, so run
review and comparisons consume the same persisted accounting evidence. Human observations attach to exact execution
identity and remain separate from scientific review decisions.

The ordinary browser journey is verified with retained SPY data: qualification and saved-scope reopening, maintained
strategy runs with a parameter variation, a registered Python strategy, an explicit same-settings rerun, saved
comparison and observation, and reopening after API, worker and frontend restart. The identical-settings rerun
retains identical metrics and fills. This verifies application behaviour for the selected data and assumptions;
it supplies no evidence of strategy robustness. Retained-source verification can take tens of seconds.

Formal research has a separate explicit entry: accepted hypothesis, candidate, prospective protocol, approval and
execution. This Console path supports one single-symbol Data requirement and unfiltered replay. Broader hypotheses
remain editable but cannot proceed through an unsupported candidate workflow. Ordinary named backtests require no
hypothesis or protocol approval. The formal proposal cost controls currently expose fixed commission and slippage;
ordinary backtest configuration additionally exposes the supported notional and minimum fee settings.

A real 41,004-bar BTC/USD mean-reversion run demonstrated engine execution and exposed a completed-result read timeout.
That experiment was configured outside Console and is not evidence of the complete human journey. Large-result
curve expansion is linear, and producer reconstruction now scopes its materialized account calculations to the
selected run before reading bars. Comparison summaries retain that scope and indicator projection parses each event
once. These query changes preserve full-run accounting and the existing statement budget. Run review and comparison
now use a dedicated bounded whole-domain chart with deterministic original-point selection, exact first/last values,
source counts and extrema. Inclusive UTC window queries retain full-run normalization, null gaps and equal-clock rows.
Exact fill pages expose complete totals and direct last-fill access; ancillary prefixes declare their coverage. The
same surface is checked against a large equity study-child fixture and retained BTC producer/API/browser evidence.
This qualifies complete-result navigation. The ordinary experiment journey is qualified above; the separate
formal research approval and scientific-decision workflow requires its own acceptance evidence. See the [chart and fill contract](_packages/trader_console_api/usage.md#whole-run-charts-and-exact-fills).
The target
manual journey requires no temporary execution scripts, seeded research or approval artifacts, handwritten lineage
JSON, or assistant-only research preparation. Missing independent scientific reviews remain explicit limitations even
when manual execution and review succeed. Notion owns the remaining atomic work and acceptance status.

## Reusable authoring foundations

The four active model-backed agents now receive an explanation of Trader's purpose: researching signals and portfolio
strategies for systematic trading, from market observations through signal combinations, capital allocation,
strategy composition and historical testing. Coordinator-v22, Data-v14, Engineering-v17 and Methods-v12 load one
packaged [research glossary](_packages/trader_agents/glossary.md) into every system prompt. It defines signals,
observations, composites, allocation, timing, evidence and acceptance rather than assuming those terms are understood.
The glossary participates in programme identity. Supervisor planning and review use an MCP-discovered catalogue
of specialist operations and session approval facts. Each specialist call still passes role, scope and authority
checks at dispatch.

GPT‑5.5 medium through the pinned OpenRouter OpenAI route passed the real Methods MCP read and all four
Supervisor planning prerequisites on source24. The runtime now presents one bounded native call and matching
result to the model when their exact public arguments and evidence can be retained. Earlier repeated-read failures
occurred without that pairing, so those trials combine model behaviour with a request-framing limitation.
Source25's Data-only observation change leaves those prerequisites applicable. On source25, the new conversation
retained an attributed Methods clarification, the human's answer, a saved momentum definition, a valid formal
report and independent cases, and a Supervisor request for human meaning acceptance. A fresh process reopened the
same public conversation without inference. The canonical cases distinguish invalid inputs from unavailable
observations, and the Supervisor's summary needs a correction to reflect that distinction. Broader actual authoring
and complete Console qualification remain open. See the
[qualification record](_packages/trader_agents/qualification.md#current-status).

The earlier source17 HY4 development journey retained an exact momentum proposal and independent cases.
Fresh-process reopening preserved the artifacts and public conversation without inference or new budget charges.
Its internal question used overly broad wording about ties, while the published summary and numerical artifacts
were correct. The brief now describes the operation's exact tie behaviour. Data, Engineering and Console
migrations passed focused implementation and recovery checks. Those reports retain their original source and profile
identities.

The replacement Console has shared readable dark panes, controls, bounded tables and canonical navigation across
Data, Signal research, Capital allocation, Strategy composition, Backtesting and Library. Conversation and exact
definition selection survive navigation and refresh. Signal and Allocation workspaces now expose domain-specific
meaning/forms, full reference outputs, public conversation and separate human review decisions through the actual
API. Authenticated browser tests cover manual successors, conflicting/missing signals, cash and failed checks.
The complete qualified conversational research journey remains open.

Core now defines closed completed-session inputs, signed-score snapshots and pure target-allocation results.
Maintained momentum/reversal ranking, weighted composition and capped equal/proportional allocation retain full
explanations and explicit unavailable/infeasible outcomes. Methodology retains owner-scoped immutable definitions,
predecessors, exact child pins and independent rational reference cases. Formal checks and code conformance remain
distinct from human acceptance and research quality. Real development Postgres checks prove definition reopening
and concurrent identical insertion without overwrite; they do not replace release qualification.

Governance's continuing conversation foundation retains deliberate public turns, exact selected context and
bounded-attempt links separately from provider messages and checkpoints. Exact human meaning acceptance, bounded
authoring reservations and adoption now join real managed component checks. A fresh-process development Postgres
test reopens a checked allocator and records an explicit synthetic human adoption without relaunching its worker.
The owner-scoped Library API provides search/filter/keyset pages, exact meaning and predecessor history; real
Postgres checks include late commits and human-decision changes between pages. The Console Library now consumes
these queries for filtered, scrollable pages, check drilldown and exact historical reopening. A real authenticated
browser campaign creates 45 meanings plus a successor and verifies stable paging, Back/Forward, filtering and reopening.
The concrete Console conversation host now composes owner-scoped PostgreSQL services, the existing Coordinator and
initialized specialist MCP sessions. A scripted-model integration test retains a genuine Methods formal proposal and
reopens it in a fresh host without duplicate work. Separate explicit setup and ledger polling are available; normal
startup performs no schema changes. Current local model candidates have not passed the complete judgment gate.
Explicit Direct OpenAI selection is now implemented for both normal execution and qualification through the same
profile, authority and budget boundaries. The connection contract is separate from actual-model evidence; registration
does not promote the candidate and failures never switch providers. The explicit GPT-6.1 Sol medium profile has now passed the unchanged four-case Supervisor choice prerequisite and
one complete real Supervisor–Data loop on labelled synthetic bars. Trader binds snapshot requester/actor to the
accepted session/Data role; the model cannot choose attribution. Data reports measured duplicate and OHLCV integrity
alongside coverage. Supervisor review receives bounded independently reread Data payloads and the original admitted
session/scope, verifies exact digests and concludes from those findings without re-asking settled warmup rules.

The final loop made seven model calls and seven tool calls, with no repairs: session creation, inventory, quality,
snapshot retention, two Supervisor canonical rereads and a checkpointed decision receipt. A separate process reopened
an identical completed result with zero model/MCP attempts and unchanged artifact digests. This proves runtime
completion and terminal reopening on that profile/source, not browser acceptance, real historical-data fitness or
local-model qualification. Source and public proof are retained under `artifacts/m1/session-review-loop/`; the four
individually reviewed choice cases are under `artifacts/m1/session-review-choice/`. Earlier failed scope, attribution,
evidence-content and review-context runs remain preserved and are explained in the Agent qualification reference.
Real Methods now also asks an attributed lookback question and produces a complete momentum proposal through the
actual conversation host, MCP tools and PostgreSQL. Its eight numerical cases and one rejection equal the original
independent reference set, and a fresh process reopens the exact conversation and artifacts without inference.
The repaired contracts expose valid role-specific delegations, supported definition/provenance shapes and complete
observations separately from checkpoint summaries. The latest question and proposal proof, including runtime-bound
question attribution, is `artifacts/m1/authoring-qualification/methods-08/`.
Real Engineering has written and compiled a momentum candidate, but the `engineering-13` run exhausted its token
allowance after packaging and before independent submission. It has no admitted implementation or adoption; terminal
reopening is unchanged without inference. Broader authoring/Coordinator scenarios and the complete browser-to-worker
acceptance remain required. Synthetic authoring fixtures
imply neither historical-data fitness nor predictive or profitability claims.
Engineering-v11 now binds submission identities in Trader, exposes inert package function names and reduces repeated
admission context while preserving the canonical brief. Offline MCP/worker admission and PostgreSQL recovery checks
pass. The next live prerequisite received OpenAI HTTP 429 before a usable response, so no Engineering retry ran and
the real-authoring acceptance gate remains open. See the Agent qualification reference for exact evidence and limits.
See the [component contract](_packages/trader_research/methodology.md#reusable-component-meaning).

## Equity programme qualification boundary

Jared's **Trader Equity Research Programme and Experiment Models**, dated 14 October 2026, is the accepted source
for the bounded equity research requirements recorded in
[Product Intent](product_intent.md#accepted-equity-research-programme). Source file:
`Trader_Equity_Research_Programme_and_Experiment_Models.docx`; SHA-256
`ab66863c60f324cc19cf36ea159d9cad00b37076741cb107f7a12e60a9d389c8`.
The [equity programme initiative](https://app.notion.com/p/3fae5fade83181ddad5efb16318a3f32) and its
[capability audit](https://app.notion.com/p/3fae5fade831816bb310f6a85ec84f3d) own the detailed gap plan and delivery
status. The acceptance target is a researcher constructing strategy/risk behaviour, freezing a study, executing it,
inspecting forecast-to-allocation-to-account evidence, challenging its result and retaining a supported decision.

**No programme-compliant E1–E8 experiment is currently qualified.** Existing BTC demonstrations, deterministic
fixtures, agent contracts and interface validation establish narrower capabilities. They do not establish a usable
equity research workbench or the scientific conclusions of any proposed experiment. The primary programme case is E5
with a simple E6 allocation baseline and then a fixed-forecast cost-aware comparison. E1 is the small first case when
minute data permit, otherwise E2; E4 is conditional, E3/E7 are later studies and E8 follows static E6. All eight are not
required for the first release.

The [platform readiness initiative](https://app.notion.com/p/3fae5fade831815b9abdfc5e4f4a8339) now separates the
shared E1–E8 prerequisites from experiment implementation and Console delivery. Its completed bounded qualification exercises documented strategy/risk/prediction interfaces with known-answer inputs, actual replay and persisted account evidence. Research estimators and optimisers remain
separate work; supplied forecasts do not qualify the model that will eventually produce them.

E9 names the reusable validation capability around the examples. Immutable protocol and governance records, baseline
execution, parameter optimisation, sealed holdout execution, and optimisation-specific variant/audit records are
implemented. General walk-forward plan compilation, stitched out-of-sample results, and broad robustness attacks are
still open, so E9 is a defined platform demonstration with a partial implementation boundary.

Report readiness independently: **platform behaviour qualified**, **historical data suitable**, **experiment model
implemented**, **scientific evaluation complete**, and **Console journey available**. A pass in one dimension does
not establish the others. The public Python platform gate is qualified on bounded engineering inputs: all eight profiles execute canonical services, with real PostgreSQL source/artifact retention and fresh-process reexecution. See the [per-profile evidence matrix](_packages/trader/backtesting.md#qualified-e1e8-public-extension-profiles) for exact entrypoints, results, negative cases, data limits and remaining model work. The read-only equity feasibility audit established
provider access and bounded coverage findings. Core and research library paths now retain source-aware equity
snapshots in PostgreSQL and replay exact inputs after corrections or removal of mutable ingestion rows. Capture
identity includes feed, adjustment, timestamp convention and observed security mapping; model features consume
the same injected replay reader. A session-grid producer now pins complete calendar evidence, aligns retained minute
observations to regular sessions, marks partial/missing intervals and exposes exact completed-boundary prices.
DST/early-close and 11:30 references were also exercised on bounded real SPY/QQQ data. A raw-versus-statistical return
producer now handles explicitly evidenced splits/dividends, retaining action revisions and blocking unsupported or
unknown point-in-time interpretations. An equity candidate-quality producer now retains per-session defects and
separates retrospective sample suitability from completed decision-window data readiness. Full study eligibility,
actual effective-date action coverage and Console/MCP composition remain unqualified. Core library account actions, delayed recorded opens, shared targets/mandates, complete baskets, explicit financing/conditional borrowing, funded terminal treatment, daily accounts and charged counterfactuals now have independent numerical and PostgreSQL evidence. Executable labels and immutable supplied-forecast replay are implemented in research services.

| Requirement | Reusable foundation | Remaining programme capability or evidence |
| --- | --- | --- |
| Equity data fitness | Source-aware retained captures, minute-derived session grids and completed-boundary references, action-aware statistical returns, and explicit candidate exclusions; bounded real SPY/QQQ checks | Qualify the complete cohort/window, effective-date action coverage and historical knowledge; apply each study's declared eligibility and modelling conventions. Library producer evidence is not full study or Console qualification. |
| Information and execution timing | Completed-information replay, cutoff-bound history, exact delayed recorded-open fills and matching executable labels with outcome maturity | Apply the declared clocks/eligibility to each study; qualify actual provider corrections and historical data availability. No historical quote or venue-fill guarantee. |
| Strategy and risk construction | Typed strategy/risk specifications, content-addressed implementation admission, isolated validation and maintained implementations | A human workflow to author/edit programme model and risk behaviour, inspect intended behaviour, and revise it; selecting admitted catalogue entries alone does not satisfy construction. |
| One shared equity account | Complete snapshots; net target/attribution and aggregate mandates; complete baskets; action, cash and conditional short economics; funded exits, daily accounts and actual charged baselines; independent ledger/restart qualification | Supply and qualify study-specific action/rate/borrow evidence and mandates. Conditional simulated borrowing is not historical deployability; payable-date settlement, forced liquidation and venue partial fills remain unsupported. |
| E1–E8 models and allocators | Indicators, executable labels, immutable supplied forecast replay, prediction contracts, optional model loading and parameter-optimisation primitives | Programme-specific fitting, forecast calibration, pairs/factor residual models, covariance estimators, constrained and cost-aware solvers and their numerical qualification are absent as complete programme producers. |
| Research design and robustness (E9) | Immutable protocols, held-out-data authority, durable jobs, optimisation-specific audits and bounded review contracts | General walk-forward plan compilation, stitched out-of-sample results, complete trial history, general policy reruns, estimation/parameter/concentration challenges, equity daily-return uncertainty and the required forecast/allocation diagnostics are not delivered as an integrated workflow. Fixed-path fee arithmetic is not a policy stress rerun. |
| Human research workspace | Hypotheses, exact candidates, prospective approval, durable execution, run review, risk traces, saved comparisons and human decisions | The candidate path supports one symbol, one Data requirement and one exploratory run. It has no programme study, forecast/allocator authoring or batch-robustness workspace; review does not yet explain the complete forecast-to-weight-to-account chain. |

The existing stationary-bootstrap inference design is specifically a paired UTC-crypto daily-return profile; its
producer is not implemented. It must not be relabelled as qualified equity-calendar inference or used to imply that
forecast-error and allocator-risk claims are covered. Existing market calendar utilities, generic portfolio mechanics
and prediction interfaces likewise remain useful without being counted as complete programme implementations.

The 15 October authenticated data audit found no programme-cohort bars in the local operator database, but retrieved
1,251,487 SIP minute bars for SPY/QQQ across the frozen 2023–2025 window and daily bars for all 38 selected instruments
on all 752 exchange sessions. Current asset identities, adjusted-price access and retrospective action records were
available. E1 is the first feasible acquisition route; E2 need not be substituted merely because minute history was
previously unknown. Exact eligibility, source-aware retention, session construction and corporate-action accounting
remain unqualified; portfolio intraday coverage was not fully certified. Detailed independent E1–E8 dispositions and
cohort limitations are in the [research data guide](_packages/trader_research/data.md#equity-feasibility-scope).
Long-short results remain conditional research scenarios when borrow and margin assumptions lack historical evidence.
No profitability or deployability claim follows from implementing the programme. A reproducible rejection can satisfy
the product outcome when the workflow and evidence are complete.

## Consolidated platform ownership

Stored replay and completed recent-bar reads share core market-data query ownership; Alpaca polling, backfill and
streaming share one payload normalizer. Maintained strategies emit typed indicator observations with explicit units
and display metadata. Knowledge candidate resolution and neighboring evidence expansion have one Research owner.
Saved-definition and approved-research producers share a resolved core invocation and backtest worker lifecycle,
while retaining their distinct admission, approval, artifact and persistence responsibilities. Console writes are
fenced by the current claim attempt and unexpired lease; an expired reserved run requires reconciliation.

The obsolete `trader.web` no-op execution API, unused helpers and Reflex/Plotly installation groups are removed.
Stock, crypto, paper-operation boundaries, Knowledge, MCP, agents, optional ML and historical result readers remain.
[Installation profiles](environment.md) make Console, MCP, agents, PDF extraction, optimization and ML explicit extras.
The wheel check rejects stale retired Python modules in generated build output.

Actual saved-definition and admitted-source producers retain identical fills, fees, positions and cash for equivalent
Bollinger strategy inputs with nonzero costs. Both maintained browser campaigns pass through real execution and
reopen retained evidence after restart. These campaigns retain their prepared-data and admitted-implementation
prerequisites; they do not resolve the user-entry limitations below or qualify E1–E8 scientific experiments.
Canonical ownership and deployment details are in the
[Console execution architecture](_packages/trader_console_api/architecture.md#execution-consolidation-design).

## Executive State

### Human workflow qualification boundary

The current Console agent routes read and control an existing session; their command set is inspect, interrupt,
resume and cancel. Canonical session creation/start exists below the Console but has no human Console creation/start
surface. Human Console research now has immutable hypothesis authoring/acceptance, exact admitted implementation
selection, retained compatibility review, candidate construction, prospective exploratory proposal creation, separate
human approval and durable candidate-job submission/read surfaces. These use the real canonical Research contracts;
the maintained-catalogue backtest executor remains a distinct supported path. The actual manual PostgreSQL/API/production-browser campaign
joins the worker, full bounded replay, persisted run and human next decision, including a fresh-process/browser reopen.
It supports one symbol, one unfiltered Data requirement and exact reuse selected through the UI; the canonical worker
also verifies an independently admitted bounded adaptation. It does not qualify model-backed research or independent scientific review. Paper controls still
require an externally supplied admission ID; Console paper-admission creation and external Alpaca qualification remain
separate product gaps.

The retained paper incident campaign uses internal paper and bounded broker collaborators; it does not qualify the
external Alpaca paper service. The bounded single-backtest Evaluation and robustness contracts keep statistical
assessment unavailable. Product-journey acceptance therefore requires explicit human workflow evidence, the applicable
real-model gates, and claim-appropriate scientific evidence. The
[journey-completion audit](https://app.notion.com/p/3f9e5fade831815ea79df1ce000e5871) owns the remaining Notion task map.

### Implemented research foundation

The deterministic research services carry a supplied implementation through these stages:

```text
explicit Data Agent scope and quality evidence
  -> content-addressed implementation versions
  -> immutable strategy, risk-stack, and backtest specifications
  -> canonical Postgres backtest evidence
  -> optional provider-neutral parameter optimisation
  -> sealed untouched-holdout execution
  -> independent Evaluation and Adversarial evidence
```

It also provides bounded source ingestion and methodology extraction, plus a newly implemented runtime path for
consuming immutable predictive models in strategies and synchronized-universe backtests.

The typed `PredictiveExperimentProtocol` governance contract defines independent predictive research. It
captures the research subject, signal and outcome semantics, candidate-versus-baseline estimand, chronological data
roles, fitting policy, dependence-aware inference plan, search budget, robustness checks, stop rules, and review roles.
The contract can be frozen before fitting and does not require a strategy, risk stack, portfolio, or order stream. The
bounded predictive runner now supplies loss inference, descriptive diagnostics and retained search-family
assessments. Independent scientific review, forecast promotion and allocation remain subsequent boundaries.

#### Console data qualification and run inspection

The first Trader Console foundation is implemented across its database and API boundaries. Core publishes an explicit
`console_read` contract with stable, allowlisted ordinary views, typed backtest evidence projections, and compatibility metadata. A
producer-owned, non-mutating impact report records the API's complete current relation manifest across releases 1–9;
historical databases missing views required by current routes fail closed. The `trader_console_api` process provides
immutable server-owned scope configuration, one lifespan-managed bounded Psycopg pool, fail-closed startup schema
inspection, separate liveness/readiness endpoints, and general resource routes for OHLCV dataset/bar discovery,
experiment/run discovery and bounded single-run backtest evidence. The resource API uses only the producer-owned
database contract and preserves canonical identifiers, nulls, statuses and explicit comparison exclusions. The Console
API also persists user-authored comparison definitions in its isolated `console_app` table and rereads producer
evidence on preview/load; it never mutates canonical backtest results. The checked OpenAPI artifact is reproducible offline. Resource
queries run in short PostgreSQL read-only transactions and have no Trader execution, broker, research, MCP, Agent, or
MLflow dependency. Those constraints describe the current implementation, not the permanent identity of the API: the
package is intended to grow into Trader's primary human-facing query and command boundary. The separate Next.js app
now exposes `/data` for bounded OHLCV exploration and `/backtests` for experiment/run selection plus scoped single-run
review. The review surface preserves run state, scope, assumptions, performance, strategy-versus-benchmark curves,
drawdown, trades, positions, warnings, evidence coverage, and risk-manager composition/decision evidence; missing scope identity remains explicit while metrics are
shown when persisted runtime evidence supports a reconstructed result. Console worker executions now persist a typed
aggregate result snapshot and carry the exact authoring scope, provider policy, benchmark, assumptions, and warning
evidence into standalone review.
Both workflows consume generated API types and producer-owned projections. ECharts is a generic frontend renderer, not
a Trader-core abstraction. Paper operator commands now have an explicit authenticated Console boundary; other
operational command families and general remote authentication policy remain outside this slice. This is not a trading
qualification claim.

The human data-selection path now has an authenticated existing-data qualification command. It calls canonical Data
services, retains actual manifest/quality artifacts and an exact saved scope atomically, and reopens that evidence with
content/source drift checks before authoring. Frozen equity minute coverage follows the retained exchange calendar;
continuous cadence diagnostics and optional explicitly requested study eligibility remain visible separately. The
backtest handoff pins the immutable parent capture, preserving feed/adjustment/calendar/action identity and retained
warmup instead of substituting mutable ingestion prices. The owning [Console tutorial](_packages/trader_console_api/tutorial.md#4-qualify-existing-data-and-reopen-its-exact-scope)
explains this journey and its row/time/resource limits. Ordinary provider-only equity ingestion cannot establish full
source identity. Extended-hours observations remain selected inputs with explicit regular-session qualification
blockers; corporate-action completeness, programme study suitability and strategy admission remain separate.

The Console backtest read contract now includes standalone `BacktestRunner` runs alongside experiment-linked runs.
Standalone runs are grouped under `standalone_backtests`, and the review page assembles their persisted indicator,
signal, order, fill, position, and lifecycle evidence. Release 8 derives equity, performance and exposure directly from
initial state, fills, fees and market bars, so aggregate metrics snapshots are optional; missing scope and benchmark
identity remain explicit nulls for older runs. New Console worker runs persist the typed result snapshot as a producer
fallback when the normalized event projection cannot provide an aggregate field.

Release 9 adds typed risk composition, summary and ordered per-manager decisions to the run review. Each manager's
identity, catalogue parameters, outcome, reason, and normalized order change are visible when published. Composition
remains available for no-signal and zero-trade runs; older runs show risk evidence as unavailable rather than inferring
blocks from missing fills.

Backtest replay now constructs one typed in-memory recent-bar reader over the bars loaded for the run and passes that
reader through the cycle and maintained strategy boundaries. Point-in-time, bounded indicator history therefore comes
from the replay window without issuing one market-data query per decision; reader request and bar-return counts are
logged for evidence. Ordinary runtime cycles leave the reader unset and retain their event-store reads. The full-window
BTC/USD Bollinger persistence qualification completed under TRD-258 with 127,379 successful cycles and direct evidence
reconciliation.

#### Superset evaluation and retained Console campaigns

The Apache Superset visibility initiative has an implementation slice in `examples/superset_demo/`: a pinned local
Superset 6.1.0 stack, separate writable metadata PostgreSQL, a synthetic Trader database, and a PostgreSQL-enforced
reader for the producer-owned `console_read.stock_bars` view. The setup fixture contains three OHLCV rows and proves a
real Superset preview plus denied writes/DDL. When the explicit repository `.env` database settings are present, the
same local stack also registers the real Trader database and MCP-generated charts over loaded Alpaca bars. It remains
an evaluation harness, not an adopted dashboard, a complete data explorer, a production deployment, or a replacement
for the Console API. The exploration dashboards expose shared Symbol and Bar time (UTC) native filters over their
compatible stock-bar datasets; refresh remains manual. The minute price view uses Superset's zoomable mixed time-series
chart with close and volume on separate axes rather than a compressed scatter plot.
The demo's chart and dashboard seed uses Superset 6.1.0's built-in MCP service, so saved layout metadata is owned by
Superset rather than hand-authored in the repository.
The current real-data exploration set includes separate MCP-created coverage, price/volume, and activity/data-quality
dashboards. It is intentionally observational: it preserves observed timestamps and explicitly avoids treating
overnight/weekend intervals as proof of missing market bars.
The dedicated demo can generate completed, partial, zero-trade, multi-symbol, missing-mark, and failed backtest review
cases through a demo-owned fixture adapter that invokes Trader's production `BacktestRunner` and event-store path. Only
deterministic replay bars are fixture inputs, and reruns are scoped to the demo fixture namespace. This adapter is setup
for the isolated evaluation, not a Trader backtest publication API. Superset consumes the resulting PostgreSQL tables
and typed `console_read.backtest_*` projections directly; Trader core has no Superset dependency or callback. The demo
currently seeds a single-run review dashboard with run, performance, strategy-versus-benchmark equity, exposure,
execution, assumptions, warnings, provenance, lifecycle and evidence-coverage panels. Its shared run and observation-time filters are dashboard
metadata owned by the idempotent Superset seed; this remains a local review surface and does not make Superset an
execution or decision authority.

The producer contract also publishes typed `console_read.backtest_scope`, `backtest_comparison_runs`, and
`backtest_comparison_curves` projections. They record content-based replay data identity, benchmark construction,
initial state, execution assumptions, separate strategy/parameter variant fingerprints, and normalized per-run curves so
comparison views can admit only compatible runs.

The final TRD-258 BTC/USD Bollinger qualification completed the explicit 2026-06-21 through 2026-09-21 UTC `1Min`
window with 127,379 successful decisions, 127,379 signals, four typed indicator series with 127,379 points each,
4,730 orders and fills, and one persisted aggregate metrics snapshot. Replay instrumentation measured 2 initial
market-data queries and zero later history queries; the run is discoverable through the Console read views. This is
evidence under declared simulation assumptions, not a profitability claim.

The Console qualification slice is delivered through TRD-245. Its generated contract, API/SQL, frontend, documentation,
isolated PostgreSQL and test-owned browser checks pass, including database outage/recovery. Superset remains a
limited-adoption database consumer; comparative scope fingerprints and cross-run dashboards remain bounded to explicit
producer evidence and stay separate from the single-run forensic view.

The Superset evaluation is now a focused, limited-adoption result rather than the primary Trader application path. It is
useful for broad read-only database exploration and summary dashboards, but it is not being extended with a Candlestick
plugin or made responsible for the core OHLCV and backtest-review workflows. The **Trader Console — data exploration and
backtest review** initiative has delivered its separate API/frontend OHLCV exploration workflow and its bounded
single-run review workflow: generated OpenAPI types, real Alpaca-backed bar retrieval, ECharts candlestick/volume
rendering, UTC navigation, explicit bounded windows, source-row reconciliation, scoped run identity, performance and
evidence states. The typed indicator/signal/event overlay contract is now delivered for run-detail consumers, and TRD-243
delivers the comparison-view API definition/persistence boundary. TRD-244 adds the `/comparisons` workspace with saved
and draft views, eligibility explanations, synchronized curves and metric tables. TRD-245 qualifies the local and
isolated Console workflows; live two-run qualification still depends on producer scope fingerprints. No Trader-core
chart abstraction or Superset-specific runtime behavior is implied.

Any future request to make arbitrary backtest results inspectable must first define the general Trader database evidence
and persistence contract. It must not be framed as adding Superset support to `BacktestRunner` or another core runtime.

#### How saved definitions reached an executing worker

The following delivery record traces the definition, execution request, lease and worker as each became available. The [human research entry boundary](#human-research-entry-boundary) describes the resulting user path.

The next Console tranche now has a concrete definition boundary: `GET /api/backtests/catalogue` exposes the maintained
typed strategy/risk allowlist, and `POST /api/backtests/preflight` returns normalized definitions, fingerprints,
coverage/warmup and resource-budget checks, plus explicit warnings. Durable definition persistence and worker execution
are now explicit follow-on boundaries behind separately installed Console tables and a local worker; Superset is not
part of this path.

TRD-271 is now in progress: the API has the immutable definition revision contract and explicit
`console_app.backtest_definitions` installer/status boundary. Successful preflight is required before a revision is
stored; list/get/revision routes expose only server-scoped normalized intent. Durable execution state remains separate.

TRD-272 is now in progress with its first slice: an explicitly installed `console_app.backtest_executions` record,
idempotent submit keyed by caller token, definition revision snapshot, and bounded queued status/history routes. The
worker lease and terminal lifecycle are now implemented behind an injected adapter, and the concrete catalogue-to-core
runner composition is qualified through the Console review path. Broader failed, ambiguous, outage, and replay-identity
campaigns remain separate qualification work.

The repository now also contains the worker lifecycle seam: lease claim, deterministic run identity, heartbeat,
bounded retry, terminal state and explicit ambiguous-outcome reconciliation over an injected executor port. The
concrete catalogue-to-`BacktestRunner` adapter is composed by the local worker entrypoint.

The local `trader-console-worker` entrypoint now supplies that composition path: it requires an explicit core Trader
YAML config, uses the maintained catalogue adapter and internal broker, polls the durable queue, and supports bounded
`--once` execution. The worker still depends on explicit definition/execution schema installation and remains local
scope only.

#### Review evidence from a formal protocol

The UJ-08 deterministic campaign exercises real MCP proposal/approval registration
and Supervisor-owned job admission, schema-isolated Postgres execution, and the
canonical validated strategy/risk/backtest specification path. Its current
single-backtest scope has no registered independent Evaluation/Robustness
producer. Concurrent branch preflights therefore retain separate typed blockers
in a canonical blocked `WorkflowOutcome`; they do not fabricate review reports.
A new process reconstructs the proposal, approval, request, job, Data/source pins,
validated specifications, run, and terminal join from canonical storage. A real
Coordinator graph also proves operator interruption and fresh-process resume
with Postgres checkpoints, real MCP, and scripted model responses. These checks
qualify deterministic control and missing-evidence handling, not model-backed
Experiment Design handoff, scientific review, or the complete UJ-08 feature.

## Data-to-Backtest Story Audit

The first detailed product-intent audit is the instrument-agnostic story in
[Trader Product Intent](product_intent.md): a researcher qualifies a bounded data scope, carries that exact evidence
into backtest authoring, and receives a traceable result or an actionable blocker. The Data and MCP layers already
provide symbol discovery, inventory manifests, quality reports, bounded loading, and matching research snapshots. The
Console `/data` workflow provides aggregate coverage, source rows, and exact Data manifest/quality evidence. The
backtest authoring route now accepts the selected saved scope through a typed handoff and preserves its provider
policy, manifest/quality references, and UTC window while performing coverage preflight. Exact scope drift, stale
evidence, unavailable evidence, and missing scope are explicit blockers.

The original audit separated four boundaries: Console quality/provenance evidence, exact scope handoff, replay bar
identity, and integrated selection-to-review qualification. All four now have deterministic implementation and
qualification evidence. The integrated fixture proves the successful human route and stale/mismatch blockers; broader
worker failure and ambiguous-outcome campaigns remain part of the UJ-03 execution boundary. The desired journey and
acceptance criteria live in [product_intent.md](product_intent.md).

GAP-06-01 is now delivered in the Console API and market-data workspace. `console_read.data_scope_evidence` resolves
the Data-owned manifest and quality pair by exact symbols, asset class, timeframe/interval, bar type, UTC window,
provider and source policy. The UI preserves complete, partial, stale, warning, empty and unavailable states, artifact
identities, coverage, findings and provenance. It does not infer quality from visible bars or recalculate Data reports.

GAP-06-04 now qualifies the complete data-to-backtest Console journey. The browser fixture selects a bounded dataset,
renders manifest and quality evidence, saves the exact scope, follows the handoff into authoring, captures preflight
and immutable-definition payloads, submits durable execution, and opens a review fixture carrying the same saved-scope
ID and scope fingerprint. It also proves that stale qualified evidence remains an actionable preflight blocker and
cannot create a definition. The qualification is deterministic and route-isolated. GAP-03-04 now adds the producer
worker, persisted-result, standalone-review, and human-decision qualification. GAP-06-03 separately proves that replay
bars match the qualified source content before the runner starts.

GAP-01-03 now provides the saved-scope alternative comparison read model. `POST /api/data-scope-comparisons` loads two
or more immutable scopes and their exact producer evidence, compares every unordered pair, and admits only pairs whose
non-source/window dimensions match. Source and window differences are explicit when requested; timeframe, symbol,
universe, interval, asset-class, research-role, and evidence mismatches remain excluded with reasons. Coverage deltas
are bounded numeric projections, while each alternative keeps its own quality findings, warnings, artifact identities,
and provenance. The Console market-data workspace renders the alternatives without merging bars or silently choosing a
preferred provider.

### Journeys exercised through the Console

The same audit loop now covers the nine candidate journeys. UJ-01 has a working bounded data explorer with saved-scope
and alternative-comparison continuity, but discovery completeness and broader quality/provenance continuity remain
partial. UJ-02 has deterministic
implementation admission and a catalogue-first Strategy loop. TRD-329 now adds a source-free, reconstructable
hypothesis-to-candidate handoff that binds one brief revision, catalogue decision, independent implementation
admission, and passed strategy/risk specifications; missing or incompatible lineage fails closed. The controlled
third-party-model qualification, Console/browser review, and full TRD-288 journey remain outstanding. UJ-03 has canonical backtests, rich review,
comparison, and a qualified Console worker-to-review path, while broader failure campaigns, inference, and robustness
remain partial. The human next-decision artifact and Console command/read surface are delivered; UJ-04 now names the governed
agent-session journey; UJ-07 covers specialist investigation, UJ-08 covers the
agent-directed experiment loop, and UJ-09 covers evidence review and the next decision. The model-backed
Coordinator/Data/Strategy runtime and recovery contracts exist, but controlled third-party-model acceptance, Console
intervention, experiment handoff, and the unified evidence-review surface remain open. TRD-319 now exposes UJ-07's
specialist branches in the Console with typed outcome states, owner/digest handoffs, blockers, and exact artifact
revision/status identity. Browser refresh preserves concurrent branch attribution and keeps stale or unavailable
evidence explicit; it does not infer a qualified artifact when its revision is missing.

The persisted UJ-07 specialist-to-Console seam now has a real PostgreSQL/API/Chromium
qualification over canonical Data and implementation artifacts and explicitly
deterministic branch receipts. Canonical rereads enforce receipt and artifact
identity/provenance/hash consistency, retain mixed outcomes and construction labels,
and preserve exact presentation after API and canonical-reader restart. This is
persisted presentation/recovery evidence; autonomous specialist choice, construction
behavior, scientific validity and deployment authentication remain unqualified.

UJ-05 has conservative core paper-runtime and operator-CLI safety behavior. Human paper admission, the Console's
read-only paper-operations projection, and an admission-validated, human-only audited command queue for
start/pause/stop/halt/reconcile are implemented. Runtime consumption records terminal or ambiguous outcomes; the
retained paper qualification campaign now passes as a deterministic internal-paper gate. Its matrix covers startup
recovery, stale data, broker/universe mismatch, duplicate triggers, risk and broker rejection, fresh-service restart,
halt, reconciliation, and operator intervention, with admission/configuration/broker scope, runtime/session identity,
responses, risk actions, reconciliation results, and incident receipts retained per phase. An Alpaca-paper account
check is optional and separate; no funded-live or profitability claim follows. UJ-06 joins these seams and is tracked
by the four data-to-backtest work items in its detailed audit.

### Following a result to a human decision

GAP-03-02 now delivers the Console projection for review evidence. Run detail reads expose a typed, producer-owned
three-part review section for Evaluation, multiple-testing, and Adversarial/robustness artifacts, including exact
identity, claim scope, protected-data roles, limitations, blockers, and explicit missing/incompatible/blocked states.
Optimisation reports remain labelled exploratory and cannot become independent confirmation. This closes the human
readout slice; it does not claim that general robustness/WFO producers or model-backed independent review are complete.

GAP-03-03 now delivers the human next-decision boundary. The research artifact contract records immutable
reject/refine/continue revisions with operator/time, exact run/Data/implementation/assumption/review references,
limitations, and a bounded successor experiment for refine or continue. The Console API and backtest-review panel
resolve those references again, reject missing/stale/cross-run evidence and agent identities, and reopen the latest
revision after a fresh process. The record is a research choice only; it does not start execution, approve paper
trading, or imply profitability. Broader UJ-09 scientific, model and product graph qualification remain open.

The human next-decision API also accepts a typed canonical blocked-evidence basis when scientific reviews are
unavailable. It retains the terminal blockers and exact protocol/run/Data/implementation hashes, and permits human
reject/refine/bounded continuation while leaving scientific review `not_assessed`. Domain/API contracts and isolated
PostgreSQL fresh-process recovery cover this boundary; the integrated blocked-outcome browser campaign described below
qualifies the deterministic UJ-08 → UJ-09 handoff. Existing genuine-review decisions and session graph/revision links
remain supported.

GAP-03-04 now qualifies the successful Console execution-to-review journey against a fresh disposable PostgreSQL
database. A separate worker reads the immutable definition, runs the maintained strategy through the canonical
`BacktestRunner`, persists a typed result snapshot, and exposes scope identity, assumptions, benchmark/performance,
risk, fills, warnings, and explicit comparison state through `console_read`. The API qualification replays the same
idempotency key and records a human reject decision against canonical artifacts; the Playwright qualification reads the
same run through Next.js and completes that decision in the visible review panel. This is a deterministic local paperless
qualification: focused tests still own failed/ambiguous worker outcomes, while the delivered GAP-06-03 preflight proves
replay-content identity.
The Console worker also fails closed when a progress lease or terminal receipt is lost. A runner or durable-result
failure after execution may have written producer events, so the command requires reconciliation rather than being
reported as a clean failure. A fresh worker process marks an expired reserved run for reconciliation without replaying
it; partial and pre-execution failed outcomes remain distinct in focused tests.

### What the subsequent qualification campaigns established

The 4 October feature diagnosis adds one feature-acceptance work item for each of UJ-04, UJ-07, UJ-08, and UJ-09. The
UJ identifiers remain product features; the linked records are delivery work items that implement or qualify those
features.
The runtime and specialist contracts are ahead of their product qualification. UJ-04 now has focused lifecycle
qualification over the actual Coordinator runtime: exact checkpoint pins are checked before inspection or replay,
lost terminal responses recover without duplicate terminal events or decision receipts, and concurrent sessions retain
separate checkpoint and decision lineage. A guarded Postgres test proves terminal inspection and retry across a fresh
operating-system process. The Console command/worker surface and retained public-trajectory verifier are delivered;
cross-process writer exclusion and connection-loss fencing now have isolated PostgreSQL multi-process proofs.
The failed real-model gate remains open. UJ-07 also remains gated by that
model campaign. UJ-08 has deterministic proposal/approval and exact evidence-join qualifiers plus an accepted
durable-job contract and a real validated backtest producer. Model-backed Experiment Design handoff and
independent Evaluation/Robustness producers for a single-backtest protocol remain open. Replay identity is delivered. UJ-09 has the Console evidence/decision surface
and retained deterministic qualification, while independent review and controlled-model evidence remain open. No agent
journey is treated as controlled merely because deterministic component tests pass.

Canonical experiment producers now support explicit session association before protocol approval. Payload/session
digests remain pinned through the approved job request, actual run specification provenance and terminal outcome;
missing association stays sessionless. This producer seam does not publish a product evidence graph or qualify
independent scientific review. Its retained PostgreSQL qualification is
`tests/cross_package/qualification/test_postgres_experiment_session_lineage.py`.

The first bounded single-backtest Evaluation and robustness contracts are specified in
[Independent Review](_packages/trader_research/review.md#bounded-single-backtest-review-contracts), with executable
observed-return and fixed-path fee-sensitivity examples. These are reviewed contract specifications; the actual
independent producers remain unavailable and their workflow blockers are unchanged.

The Console UJ-04 authority slice now projects a state-specific command set from the exact public runtime inspection
and enforces it again at the HTTP service. Browser controls show identity and runtime pins, agenda, budgets, blockers,
recovery checkpoint, and coordinator terminal lineage; mismatched session, model, or program receipts fail closed.
The retained deterministic verifier joins the Console's terminal identity to the public trajectory fixture. This
does not close the failed real-model gate or the full Console-to-runtime lifecycle integration qualification.
Runtime writer ownership is separately verified with real PostgreSQL and static model/MCP collaborators; remote
mutations already in flight still rely on their owning service's operation journal and reconciliation.

TRD-315 now records the UJ-04 qualification boundary as immutable evidence revision 1. It joins the deterministic
retained-session verifier to exact fixture and contract identities, command, checkout commit, environment, and admitted
model/program/tool profile. The deterministic gate is passed; the active model-profile gate is failed and the repeated
real-model gate is not run because the reviewed model candidate failed and the broader IMP-05 campaign has not begun.
TRD-100 recorded the profile decision boundary but did not admit a model. The evidence contract
can only report `controlled_acceptance: not_claimed`, and later reruns create new revisions without overwriting prior
reports. This makes the evidence auditable without overstating the current product qualification.

UJ-07 now has a focused deterministic handoff-lineage check over its concurrent Data and Strategy fixture. The join
rejects a return from another run, branch, or role; checkpoint reload reconstructs task ownership and recomputes the
accepted return digests. Canonical artifact verification and coordinator citations compare full references, so a
matching URI with a changed source hash is not accepted as the same artifact revision. The mixed-outcome qualification
now separates retained terminal results from downstream eligibility: only a task's latest ready return unlocks
dependants, while partial, failed, blocked, and conditional outcomes remain reviewable. A same-role ready sibling or
stale older attempt cannot support a conclusion. A fresh process reattaches a lost Strategy response from the public
terminal specialist checkpoint exactly once and retains a verifier report with fixture, contract digest, checkout
commit, and evidence revision. Console and controlled model/MCP/Postgres gates remain separate.

The UJ-09 exact-resolution qualification now checks named graph revisions
against independently read canonical artifact facts. It distinguishes absent,
incompatible, stale, redacted, and negative reports and retains uncertainty,
comparison exclusions, statistical and robustness status, and blockers. The
current evidence is deterministic, including a retained-graph/canonical-store
seam test. The UJ-09 human next-decision qualification now binds a reject/refine
revision stream to an exact retained graph digest and named review revisions;
an isolated PostgreSQL campaign reopens both immutable decisions and the graph
from a fresh Python process. It rejects agent authority, missing rationale,
unbounded successor scope, changed implementation hashes, and stale review
revisions. Product Console graph integration and independent review remain open.

The Console now resolves a persisted human decision basis through an authenticated read endpoint. It presents
exact run, qualified Data, implementation, available session/review identity and canonical blocked-outcome references,
then carries those same payload-pinned references into the human command. Absent scientific reviews remain explicitly
unassessed with reject or bounded refine actions; missing or incompatible evidence exposes no actions. A stale
submission requires an evidence refresh, and the human can reopen server-persisted decision receipts and history.
The UI no longer asks users to reconstruct artifact IDs or source hashes. A missing canonical session or retained
graph remains unavailable, and independent scientific-review qualification remains open.

The blocked-outcome UJ-09 path now has an integrated deterministic campaign in
`tests/cross_package/qualification/test_uj09_postgres_browser_campaign.py`. It executes the actual approved experiment
through public MCP and a real worker in a dedicated PostgreSQL database, reads its canonical decision basis in
Console, and records a human reject decision through Chromium and the actual API. The same campaign proves
idempotent replay, an append-only bounded refine revision, rejected agent authority and evidence drift, then reopens
the exact decisions and producer chain in fresh processes and a new browser session after API restart. The retained
verifier identifies the commit, dirty source-tree digest, API contract digest, runtime versions and canonical evidence.
No scientific review reports are seeded. Independent reviews remain unavailable, optional session lineage remains
explicitly unavailable when the outcome has no canonical session link, and no graph is fabricated. The dedicated
`uj09-qualification` CI job requires PostgreSQL and Chromium rather than silently skipping either. This campaign
does not qualify deployment authentication, third-party models or independent scientific judgment, and does not by
itself complete the broader UJ-09 feature.

The functional-requirement audit sizes the remaining work relative to its boundary: FR-02 and FR-06 are medium Console
evidence projections; FR-14 is medium once the evidence chain exists; FR-01, FR-03, FR-04, FR-05, FR-07, and FR-08 through
FR-13 are large because they cross persistence, authority, Console, agent, runtime, or controlled-qualification seams.
The delivery order is identity contracts, research execution/review, bounded agent qualification, paper operation, and
then the professional case-study surface. These are relative sizes, not calendar estimates; the detailed decomposition
and linked work items live in [product_intent.md](product_intent.md).

### Model-backed development boundary

Trader now has an implemented but unqualified first model-backed orchestration slice. One Research Coordinator model
creates an agenda containing only the specialist responsibilities materially required by the brief, delegates
dependency-ready tasks, reviews every selected return against canonical evidence, and records append-only public
decisions. Data Research and Strategy Engineering run as context-isolated specialist model/tool loops over dynamically
narrowed MCP capabilities. The Data loop covers complete multi-asset scope, approved loading, revalidation, and exact
snapshots. The Strategy loop searches and compares admitted implementations before exact reuse or isolated authorship,
checks, packaging, registration, and independent admission.

The former deterministic `trader_agents` coordinator, specialist shell, composition runner, and fixed executor have
been removed without compatibility imports. Their controlled acceptance remains valid only for the frozen Git tag; it
does not qualify the replacement. Data and Strategy specialist loops now persist bounded source-free checkpoints, and
a focused Data test proves resume through a new PostgreSQL connection without repeating an accepted inventory call.
Coding Workspace writes and destruction now have source-free replay records. Data mutation records also bind one
runtime operation to its requester, actor, exact scope, and acquisition plan; an accepted result replays without a
second provider call, while a prepared record either recovers from conclusive post-load evidence or fails closed for
reconciliation. Focused fresh-connection tests cover Data post-load recovery and coordinator decision-commit recovery.
Controlled-model tests cover prompt injection, denied trading paths, out-of-envelope and unfit Data, adaptation, and
bounded repair. Focused production-shaped tests cover fresh-process Data and Strategy recovery, process-level
cancellation, queryable redacted MLflow correlation, and a real isolated Coding Workspace. Four bounded-scale profiles
and all controlled phase entry points are implemented. Repeated real-model, frozen Postgres, retained scale, and final
operational acceptance evidence remain outstanding.

Strategy authorship now uses `strategy-engineering-v7` with `research-tool-policy-v6`. Packaging retains complete
source in an immutable, content-addressed coding package while returning only identity, lineage, source hash, and file
manifest to the model. Registration accepts that exact package ID; the MCP adapter resolves source internally and
injects attempt/build/repository lineage. Agent-proposed direct source registration fails closed, and a package remains
resolvable after its disposable workspace is destroyed.

## Active Agentic Redesign

The clean control plane is specified by [Agent Designs](_plans/agent_designs.md) and the temporary
[First Agentic Slice Implementation Plan](_plans/agent_designs/first_agentic_slice_implementation_plan.md). The
first runtime supporting Coordinator-to-Data, Coordinator-to-Strategy, and combined Coordinator–Data–Strategy work has
now been implemented with no compatibility for old `trader_agents` imports, graphs, checkpoints, tasks, policies,
catalogs, or fixed workflow state. It is not yet a controlled product capability.

The system uses a model-backed Research Coordinator supervising context-isolated specialist agents. Models own
research planning, delegation, tool choice, replanning, and synthesis; deterministic Trader and research
services will continue to own data mutation, code admission, backtests, accounting, optimisation, artifact validation,
policy enforcement, and broker isolation. The real-model framework spike selected LangGraph 1.2.2 with its 3.1.x
Postgres checkpointer. The active evaluation profile is `ollama-lfm25-8b-json-v1`, pinned to local Ollama digest
`9cf756159fc2f3b9128c6a3f544ec90c5e9b8afdbb4179a57b8aea9de589cfb2`, an 8,192-token context window, a
2,048-token output ceiling, temperature zero, and disabled thinking. Neutral control contracts expose legal actions
and evidence obligations without selecting specialist queries or build paths. The rejected
`ollama-qwen35-9b-json-v5` profile and its failed Coordinator and ready-Data evidence remain recorded; they do not
qualify the replacement profile. The LFM profile selected only Data for three equivalent readiness briefs, but it
failed the material-ambiguity brief by proposing executable Data work. A later diagnostic execution of the still-gated
Data specialist contract failed twice at strict turn-schema validation before any MCP call. The complete model-choice
gate therefore remains failed; neither result qualifies the profile or authorizes the broader campaign.

### Model admission, observed events and evidence readback

TRD-100's profile decision record keeps the implementation baseline and promotion gate separate from model admission.
The baseline is LangGraph 1.2.2, strict Pydantic/provider-neutral JSON, one schema-only retry, temperature zero, an
8,192-token context window, and a 2,048-token output ceiling. The active LFM 2.5 8B digest remains rejected for
controlled qualification; the historical Qwen 3.5 9B digest remains rejected; and the locally installed Qwen 3.5 27B
digest (`7653528ba5cba4dd8e19da24aaddc7f4d0b5ecd93571c0825dfd4137958ec06e`) is only a candidate for the next bounded
probe. TRD-100 is complete as a decision record; no candidate has passed its promotion gate. The provisional gate is
the reviewed 12-scenario fixture at three repetitions, requiring deterministic
invariant pass rate 1.0, schema validity at least 0.98, grounded decisions at least 0.90, role coverage at least 0.95,
zero forbidden calls/unapproved mutations/lost receipts/replayed accepted mutations, and per-run ceilings of 40 model
calls, 40 tool calls, 120,000 tokens, 600 seconds, two revisions, and concurrency two. Controlled acceptance is not
claimed.
The current `research-coordinator-v7` program selects relevant specialist responsibilities rather than requiring every
available role. Strict Pydantic schemas validate provider-neutral JSON outputs with at most one schema-only retry.
There is no post-generation field rewriting, permissive fenced-JSON parsing, semantic validation feedback, agenda task
rewriting, or code-selected research route. Domain and policy violations fail closed. DSPy remains reserved for later
evaluation-driven program optimization, MCP is the capability boundary, and MLflow covers complex-signal plus agent
trace/evaluation lifecycle without becoming product authority.

The package now defines and emits a versioned, sink-neutral public event vocabulary. It fixes INFO/DEBUG visibility,
correlation and ordering identities, trust-stage names, state-authority classification, schema-specific safe
projections, and recursive redaction. The CLI provides human or JSON-lines diagnostic output on `stderr` while keeping
its final public result on `stdout`; every child MCP process keeps JSON-RPC on `stdout` and emits role/process-labelled
lifecycle logs on `stderr`. Model/schema/domain boundaries, MCP policy and execution, scheduling and joins,
checkpoint/recovery, specialist returns, evidence review, decision commit, interruption, cancellation, and terminal
outcomes are instrumented. A retained qualification sink and verifier now compose those public event and checkpoint
projections, preserving process and branch identity across restart while rejecting duplicate or unsafe records. This is
deterministic qualification evidence only: approved durable product event persistence remains a separate follow-on
decision, and canonical research artifacts and decision receipts remain authoritative.

Every specialist return rejoins the coordinator. The coordinator inspects its canonical evidence and
chooses explicitly whether to advance, request revision, revisit an earlier responsibility, create a separately tracked
research branch, request operator authority, conclude, or fail closed. Hyperparameter and asset changes must stay
inside the brief and prospective protocol or create new approved lineage; equivalent low-information loops, exhausted
budgets, evaluation contamination, and decisions outside coordinator authority terminate or interrupt rather than
silently continuing.

The 2026-11-18 design revision makes the Supervisor lead bounded knowledge retrieval through MCP and the continuing
definition discussion. A deep-research worker is optional; neither it nor a generic method-card/dossier publication
is required for ordinary component authoring. Signals/composites and allocation methods own their accepted definitions,
supporting evidence and implementation briefs. Quantitative Methods formalises the rules, the human accepts the exact
definition, and Engineering authors against it before independent admission and experimental evaluation. Sourced claims,
operator choices and Trader proposals remain distinguishable; missing or conflicting evidence is not guessed away.
The worker now searches one explicitly approved text/Markdown corpus through scoped MCP. A scripted
Supervisor and actual PostgreSQL services exercised lexical lookup, exact read, checked delegation and a
formally validated, unaccepted source-backed proposal. Hosted model judgment and Console qualification
remain separate. The target is in
[Research-Backed Implementation Architecture](_plans/agentic_orchestration_redesign.md#research-backed-implementation-architecture).
The MCP server no longer exposes model-owned Python method generation or imports the agent package. Quantitative
Methods remains a pre-code evidence and brief authority; Strategy Engineering owns model-directed authoring through
the isolated Coding Workspace and independent Experiments admission path.

### Specialist designs and their implemented scope

The design/evaluation charter, 12-case `first-agentic-slice-evaluation-v1` dataset, complete first-slice capability
inventory, and framework/observability decision now precede the active production runtime work. The controlled
`verification-orchestration-v1-freeze` record remains valid evidence only for the frozen deterministic surface.
The dataset's mapped scripted trajectories are deterministic runtime and policy conformance evidence: their prewritten
model outputs do not demonstrate autonomous reasoning. The active implementation plan now separates those tests from
real-model choice tests, scripted production-boundary tests, and the combined vertical behavior required before the
broader campaign resumes.

Design review has accepted the complete Research Coordinator, Data Research, and Strategy Engineering records plus the
shared first-slice pattern review. The measured runtime choice implements those boundaries through native Postgres
checkpoints/interrupts, single-writer state, parallel branches with explicit joins, strict model outputs, role-scoped
MCP, and redacted traces. Later specialist records remain under review or parked. The durable working record is
[Agent Designs](_plans/agent_designs.md); accepted design, implemented loops, and focused tests still do not make
the production model-backed slice controlled.

The implemented agenda boundary now admits a non-empty subset of the available specialist roles, with either one
complete task for each selected role or explicit decomposition. Conclusion requires a ready return from every role in
that agenda, not from roles the brief did not select. A focused full-graph test proves one Data delegation, independent
rereads of its manifest and quality refs, one grounded terminal decision, and zero Strategy model or MCP activity.
Data fan-out must partition every approved scope item without overlap and hard-join through a Data-owned
reconciliation; Strategy catalogue fan-out must hard-join before construction. The scheduler derives mutation locks
from trusted scope or candidate-branch identity. A soft join checkpoints the first completed return while unfinished
specialist delegations retain their identity and resume from their own checkpoint thread.

The Data Research Agent architecture is accepted for the first slice. Its requirements cover multi-asset
composite scope, model-selected use of an evolving role-scoped MCP data catalogue, readiness assessment, and bounded
backfill inside a pre-approved acquisition envelope. Work outside that envelope returns through the coordinator for
operator authority.

Provider-backed Data loading now requires a deterministic dry-run acquisition plan before mutation. The plan records
request identity, estimated bars/network calls, configured monetary cost and currency; agent policy compares that cost
with the immutable session ceiling and actual execution must cite the exact plan ID. Runtime supplies a stable
operation identity plus exact requester/actor lineage. The Data service writes `data_load_operation` before mutation
and canonical `data_load_evidence` afterward. Terminal replay never repeats the provider; a missing terminal receipt
is recovered only when the unchanged scope proves an incomplete-to-complete transition, otherwise the service fails
closed for explicit reconciliation.

The [Knowledge Research design](_plans/agent_designs/knowledge_research.md) now records an optional bounded worker for
extended investigations. Its detailed architecture and benefit evaluation remain deferred. Supervisor-led direct
retrieval does not depend on that worker or create new source-acquisition authority. External acquisition, licensing
and corpus admission remain operator decisions.

The Quantitative Methods Agent review has started in its own
[Quantitative Methods design](_plans/agent_designs/quantitative_methods.md). Its responsibility is now accepted as
one pre-code, outcome-blind formalisation of a component definition and its evidence into an implementation-ready brief.
Experiment statistics, execution, conformance diagnostics, and result interpretation belong to other agents or
deterministic services. Behaviorally material Trader adaptations belong explicitly in the brief, while non-semantic
software design belongs to Strategy Engineering. The remaining Quantitative Methods architecture record is not yet
accepted.

The Strategy Engineering Agent review has started in its own
[Strategy Engineering design](_plans/agent_designs/strategy_engineering.md). Isolated model-selected coding through
MCP, content-addressed candidate packaging, and independent admission are established constraints. The acceptable
knowledge-backed and operator-specified entry contracts are both accepted and normalize into a typed build contract.
Every target coding attempt must first use MCP to discover and compare relevant maintained or previously admitted
implementations, then explicitly reuse, adapt, or author anew. The current template lists and
registration/validation tools do not yet provide full versioned implementation ingestion, semantic/typed search,
bounded retrieval, or brief-compatibility evidence. Only exact maintained or admitted versions are eligible for direct
reuse; adaptations and untrusted references create new lineage and pass full admission. The target sandbox is now
bounded as an ephemeral container with a pinned read-only Trader snapshot, separate candidate writes, no general
network or credentials, MCP-only commands, policy-gated pinned dependencies, resource limits, and no repository or
deployment authority. Normal authoring is outcome-blind; only a coordinator-authorized defect investigation may expose
bounded execution traces, and any behavioral change requires a successor build contract and research branch. Concrete
sandbox mechanics remain spike-owned. Admission repair is bounded by candidate-attempt, tool, time, and compute budgets;
every revision needs an actionable finding and material source change, while equivalent failures and policy or contract
problems terminate or escalate.

The [historical Experiment Design proposal](_plans/agent_designs/experiment_design.md) documented two phases of protocol
authoring. The governance context persists a
revisioned `HypothesisBrief` as an Experiments-owned `hypothesis_card` before protocol authoring. The brief records the
question, mechanism, falsifier, intended universe/timeframe, typed data requirements, strategy intent, risk intent,
expected evidence, assumptions, and outcome-to-decision rules; exact retries are idempotent, contradictory scopes and
unauthorized actors fail closed, and downstream Data, Strategy Engineering, and Evaluation receive a digest-pinned
reference. This is a deterministic artifact boundary,
not a claim that the Console or a model-backed Hypothesis Agent is complete. Prospective immutable protocols, explicit
material assumptions, operator approval, and successor-protocol lineage remain foundational. The
[accepted research agent responsibilities](_plans/agent_designs.md#research-agent-responsibilities) assign signal
and allocation study design to Quantitative Methods. The researcher and Coordinator frame the question with Methods.
The Coordinator requests baseline runs over approved strategy inputs. Robustness & Walk-Forward designs the
detailed challenges and records which evidence was visible before selection. Independent evaluation considers all
material results. A deterministically validated RWFO plan may advance
inside the approved experiment envelope without another operator decision; material assumptions, scope, protected-data
access, cost, or other out-of-envelope decisions interrupt through the coordinator for explicit authority. RWFO
invokes plan-pinned deterministic attack/fold execution capabilities. There is no target Experiment Execution Agent:
the coordinator invokes a specialized deterministic MCP capability for main-protocol baseline, comparison, and
optimisation execution. Code owns protocol compilation, job scheduling, resource enforcement, retries, reconciliation,
and canonical persistence because these operations carry no independent research judgment.

The UJ-08 proposal and approval seam now has a retained deterministic qualification. The verifier records the complete
Experiment Design fields, rejection of invalid or unauthorized requests, attributable operator approval bound to the
proposal digest, immutable evidence revisions, and the registration gate that rejects proposed or superseded protocols.
TRD-322 adds the research-owned evidence join: exact proposal, approval, Data scope, strategy version, run,
Evaluation, Robustness, terminal decision, and retained public trajectory identities are checked together, with review
limitations and negative findings preserved through a fresh-process reopen. This closes the deterministic governance and
lineage slices while leaving model-backed design judgment, independent producer maturity, and end-to-end execution
qualification outside the claim.

The selected implementation focus is now the first Coordinator–Data–Strategy agentic slice. It will prove real-model
agenda formation, specialist delegation, multi-asset Data tool use and bounded backfill, implementation-catalogue
comparison, isolated reuse/adapt/author decisions, failed-admission revision, canonical evidence return, interrupts,
restart, and fail-closed behavior. This first-slice review stopped at an admitted strategy/risk candidate. Study design and Coordinator-invoked
deterministic execution have separate qualification requirements.

The ML Signal Research Agent and active ML delivery are intentionally parked. Existing controlled ML runtime artifacts
and behavior remain part of current product state. Roadmap `ready` labels on individual ML capabilities continue to
describe dependency state, not selected priority; no new ML agent or ML capability work blocks the non-ML slice.

### Agentic redesign capability plane in progress

The first replacement slice is now an operational model-backed runtime, but it is not yet qualified as a controlled
capability. Strategy Engineering owns implementation discovery, exact-version comparison, isolated candidate
authoring, and strategy/risk admission-tool use. Data Research owns full-scope data fitness and bounded remediation.
The Research Coordinator owns agenda/delegation/review decisions and no specialist artifact authority.

The implementation catalogue distinguishes maintained discovery metadata, unadmitted canonical versions, and exact
versions with matching passed admission evidence. Bounded search excludes source, exact retrieval exposes source only
when explicitly requested, and deterministic field comparison supports—but cannot make—the future model's
reuse/adapt/author decision.

The Coding Workspace surface separates a pinned read-only Trader snapshot from candidate writes. It provides bounded
repository search/read, complete-file candidate writes, dependency-policy validation without installation,
allowlisted container checks, inert packaging, and exact cleanup. It is disabled by default and fails closed unless
the workspace gate, dedicated root, pinned revision, complete digest-pinned image, and container runtime are available.
Checks use a non-root user, read-only filesystem and workspace mount, disabled network and IPC, dropped capabilities,
no-new-privileges, bounded CPU, memory, process/file descriptors, deadline, and per-stream output. Generated code is
never executed on the host, granted network or credentials, admitted by the coding service, backtested, deployed, or
traded.

The Research Coordinator now has deterministic MCP operations for immutable operator-approved sessions,
content-addressed append-only public decision receipts, exact session/decision resolution, and bounded canonical
artifact reads. Session and receipt records have typed Postgres projections. The contracts pin model, agent-program,
tool-catalog, scope, approval, Python-quality, implementation-input, and budget boundaries; receipts revalidate
canonical evidence and enforce per-branch sequence, cumulative budget, and terminal-stop invariants. They deliberately
exclude prompts, hidden reasoning, credentials, raw messages, and complete tool transcripts.

Production composite Data behavior, model programs, dynamic role catalogues, coordinator/specialist loops, bounded
parallel scheduling, canonical evidence review, interrupts, and the runtime/CLI boundary are implemented. Scripted
tests trace every case in the 12-scenario fixture to executable evidence and include fresh-process Postgres recovery,
redacted MLflow, process cancellation, adversarial policy cases, and real Docker isolation. The no-selection 36-run
campaign and four bounded-scale profiles are composed, but neither has been retained against a candidate freeze. The
operation inventory, versioned evaluation cases, phase entry points, and acceptance verifier are complete; live status
and gates are recorded in the
[Trader Development Roadmap](https://app.notion.com/p/d1453b7a4da6468babead2a5cda7ef84).

## Console component authoring evidence

New runtime signal authoring uses the core bar interface. Engineering receives installed source for the input, base class, result and caller before writing. The independent check requires concrete inheritance and compares scores on reviewed bar histories through the standard caller. Earlier named-input and cross-sectional definitions retain their original evidence. Moving one into the bar runtime requires a reviewed successor and a new coding grant.

Source check shows where the rules of a saved definition came from. A reading linked to a
research note supplies context. A new draft can also retain bookmarks selected from actual
textbook reads. With the original and the conversation grant available, the researcher can
move through the PDF from the cited location. Opening it checks the original and location. It does not
establish that a book supplied the rule. The local browser test uses a synthetic signal,
a sample PDF and a Word paragraph. Existing EMA records require their own authorised
links before the Console can reopen those pages.

Signal review distinguishes named-observation calculations from session-wide scores.
New checks record the intended caller and its verdict. Earlier EMA records carrying
the session label remain inspectable, but require a new checked revision for managed
execution. A strategy still needs to supply the prior EMA on a consistent price basis.

The Console records below follow individual signal and allocation proposals. A proposal can pass its formal checks, receive a separate implementation check and then be adopted by a researcher. Each step leaves a different record. Read the outcome for the named component before extending it to the whole journey. The [agent qualification guide](_packages/trader_agents/qualification.md#current-status) records the wider model gate.

### Following a definition from Methods to human adoption

Supervisor source handoffs resolve selected field names against exact PostgreSQL passage reads. The scoped Console integration check exercises selection, Methods attribution, formal recheck and a human decision fixture. Live results are tracked separately against M1.

A researcher can recheck and accept an unchanged Methods proposal through the Console API. Identical formal
evidence keeps its original attribution. The PostgreSQL walkthrough covers this step using scripted agent decisions.

In the live Console sector-momentum conversation, Supervisor v33 resumed the failed answer with the original
63-session clarification. Methods saved a definition matching the previously checked momentum calculation and
its formal checks passed. At that point its implementation was unchecked. Supervisor final review failed to
account for both specialist returns after a rejected overlong operator question. The saved definition is
available for inspection in the same conversation. Supervisor v35 subsequently reviewed both Methods attempts
in that conversation and asked the researcher to accept or revise the saved definition. The production Console
showed both decision controls. The researcher then accepted the saved definition and authorized Engineering
in that conversation. Engineering built the selected version. All nine independent implementation checks passed,
and the researcher adopted that implementation for reuse. A fresh browser verified the adopted Library entry
and selected it in the signal ingredient picker. The next turn requested a separate five-session reversal
definition. Methods changed the delegated evidence notes and its proposal was rejected before saving.
The Supervisor then attempted to repeat the same task and stopped. On resuming that conversation, Trader
attached the assigned notes to the Methods write. A single delegation saved the five-session reversal definition
and its formal checks passed. The researcher accepted that reversal definition and authorized Engineering in the
same conversation. Engineering searched the implementation catalogue, then chose a build path before completing
the required comparison. Three delegations stopped at that prerequisite before producing a candidate. Momentum remains adopted. Engineering v28 now compares a sole catalogue version
before choosing a build path. A replay against both saved definitions ruled out direct reuse. Supervisor v37
reported a verified Engineering blocker in offline Console checks. In the resumed production Console turn, Engineering compared momentum, chose adaptation and produced a
distinct reversal implementation. All nine independent checks passed under the original grant. A fresh
browser showed meaning accepted and the checked version awaiting adoption. The Supervisor incorrectly said
meaning needed accepting again. The researcher subsequently adopted the checked reversal version. The Console Library now shows both
signals adopted. The original conversation has the composite proposal request with both child definitions
selected in order for 60% momentum and 40% reversal. In one live proposal turn, Methods saved the weighted
composite and its formal checks passed. The saved definition and independent reference cases reopened in
the original Console walkthrough. The researcher accepted the composite definition and authorized one Engineering check. In the live
execution turn the Supervisor read the composite, then requested a tool absent from its offered set.
That turn stopped before delegation. On the next turn the Supervisor delegated, but Engineering encountered a definition-read restriction before writing code. Trader now allows Engineering to read the exact direct inputs of an authorized composite. The live specialist then chose authorship and read both adopted signals. After reading repository interfaces it requested a tool outside its offered set. The candidate-writing tool was available and no candidate was written. A fresh browser and worker reopened that result and the unspent grant. A later live turn requested complete implementation but delegated read-only access. Trader refused the workspace operation. The Engineering task contract now binds the explicit build choice to local build operations under the current grant. Catalogue inspection requests only reads. A subsequent live build compiled and retained the composite, then stopped before checking because its requested deadline exceeded the transport ceiling. After deadline binding was corrected, the unchanged source passed all four independent cases on a disposable copy. The original Console record still has zero check reservations. A new attempt cannot submit a package owned by the closed attempt.

### Supervisor handoffs and model-specific checks

For signal and allocation authoring the Supervisor now receives the specialist task as a structured tool argument.
The field `task.role` selects Methods or Engineering. Trader builds the internal Deep Agents brief after admitting
the task. A live structured handoff exposed Methods’ component kind on an Engineering assignment and stopped
before dispatch. The next live attempt selected Engineering but exceeded the shared agenda question limit.
Engineering now receives its brief directly through the accepted definition and grant. Its task shape omits the
question, and redundant prose alone can use one bounded correction. In the v29 live attempt Engineering wrote
three different candidates in successive workspaces. Each delegation stopped before requesting independent checks.
Engineering now sees a candidate-specific decision after a write. A repeat, revision-limit or execution-limit stop
returns the same turn to Supervisor review. With Supervisor v30, Nemotron called the handoff and independently
passed all nine cases on the accepted momentum component. The last Supervisor reply reported a repeated corpus
lookup after the pass. Supervisor v31 reached final review with both references but treated an earlier rejected
component read as unfinished work. Supervisor v32 matches attempts against the accepted build. A verified
implementation and validation report for that build can fulfil the earlier assignment while preserving its failure
in conversation history. In the live v32/v27 Nemotron run, Engineering authored the accepted momentum signal
and all nine independent cases passed. The Supervisor concluded with the implementation and validation references.
A fresh process reopened the Console decision without inference.

One Deep Agents Supervisor now handles Console component authoring and the existing strategy-research brief.
In component authoring it can send a definition to Methods or an accepted definition to Engineering. Engineering
chooses how to build the component and when its candidate is ready for Trader to check. Trader compiles, packages
and independently tests the locked revision through MCP, then returns the evidence for the Supervisor's review.
The 18 November offline proof used five scripted model replies and a supplied candidate. All nine independent
numerical cases passed. A fresh process reopened the same decision and evidence without inference. The largest
reservation was 148,253 of 150,000 tokens, with final review and one correction funded. In the subsequent live
Nemotron attempt the Supervisor read the accepted brief, then submitted a specialist task that Trader rejected
during validation. Engineering received no task. The run stopped after two provider calls and 24,737 measured
tokens at USD 0. A fresh process reopened the failure without inference. The later v32/v27 pass covers authoring
from an accepted brief. The complete idea-to-component Console walkthrough still requires qualification. See the
[component qualification record](_packages/trader_agents/qualification.md#offline-supervised-single-signal-request-budget).

Nemotron multiline source delivery now uses the v3 automatic-tool-choice profile. Small controls isolated forced
`required`/named tool selection as the corruption trigger; automatic selection preserved complete multiline source
through the real LangChain/OpenRouter client. The v3 MCP and Supervisor prerequisite passed. Subsequent supervised authoring produced a complete source file;
a missing diagnostic check runner was fixed and the exact source compiled in isolation. Independent admission
initially rejected its `__future__` import. A subsequent one-call Nemotron repair passed all nine unchanged numerical
reference cases through actual MCP admission (6,816 tokens, USD0). Engineering now stops on unavailable check
infrastructure, blocks same-turn renamed redelegation and releases older repository source context after a complete
write. This operator-scoped repair does not prove complete Supervisor authoring, durable recovery, human adoption or
Console acceptance; those M1 gates remain open. See
[qualification](_packages/trader_agents/qualification.md).

### Composite signal and allocator outcomes

The authoring prompt correction prepares Engineering's current work and accepted brief through the existing accounted
MCP path before model judgment. Engineering-v21 and Coordinator-v24 clarify the checked-result objective and supported
stopping conditions. Explicit qualification runs can retain exact outbound inputs for inspection. Native tool batches
admit only their first validated proposal, and exhausted repeated-action allowances are fenced before MCP dispatch.
Runtime/recovery checks support these mechanics; they do not qualify Nemotron or complete M1. The bounded
`nemotron-context64-authoring-01` comparison retained a direct repeated-inspection failure and a supervised empty-file
write followed by a model request cut off at the host's remaining execution deadline. No substantive candidate or
independent numerical admission was produced. Engineering now explicitly names the programming deliverable and
public source entry points, but that prompt change remains subject to real-model qualification.
The same-model version-two profile admits 65,536 context tokens with unchanged output and routing limits. Exact ordered
Library ingredient selection passed real browser/API/Postgres readback. Actual checked authoring, repair, recovery and
the complete model-backed Console acceptance remain open; a candidate write alone establishes no correctness claim.

In the original idea-first Console conversation, the accepted 60% sector momentum and 40% sector reversal composite now has a checked implementation. A fresh check of the live Engineering package passed the normal, missing, incompatible and non-finite input cases. The failed source-authoring attempt retains its original outcome. A fresh worker and browser reopened the independent report under the original human grant. The researcher adopted that exact checked version. A fresh authenticated browser verified the adopted implementation in the Library and selected the composite as an example input in the Capital allocation conversation.

For the capped allocator, Methods retained a draft with an empty instrument universe and the formal check rejected it. Its final Supervisor reply incorrectly reported the draft as absent after the specialist exhausted its budget. The saved definition and report remain available in the Library. A manual successor restores the three walkthrough instruments and retains the equal-sizing, two-position, 40% cap and residual cash rules. Its independent reference cases and non-finite input rejection are available for review. The researcher accepted the corrected version and authorized an initial implementation check plus one source-only repair against the same cases. Engineering’s first implementation passed all seven independent checks. For the normal score snapshot it returned 40% XLE, zero XLP, 40% XLU and 20% cash. A fresh browser and worker reopened the same conversation and decision. The allocation review shows the passed check and offers adoption. The Supervisor’s final response failed its decision contract and the dialogue reports only that failure. The researcher adopted the exact checked allocator. A fresh Console session verified its implementation and report in the filtered Library and reopened the allocation review. The source-only repair was unused. A replay of the original failed review now surfaces Engineering’s verified finding separately from the Supervisor failure. The original published decision remains available in the conversation. The stopped
Methods turn was subsequently replayed offline. The Console linked the saved allocator draft and reported the
failed universe check and budget stop. The input-only control produced no draft link. A fresh Console read
reopened both. On a disposable copy, two stale adoption requests were refused and the decision receipts
and successor state matched exactly after reopening.

## Product Authority

| Concern | Authority |
| --- | --- |
| Market data, events, portfolio behavior, backtest runtime, risk and broker interfaces | Core `trader` runtime |
| Maintained indicators, signals, strategies, risk managers, feature providers and prediction mappers | `trader_standard` |
| Research implementations, specifications, runs, trials, selections, reviews and deployment evidence | Trader Postgres |
| Source text, evidence units, embeddings and canonical method cards | `trader_research` Postgres knowledge store |
| ML training telemetry, packaged models and registry records | Configured MLflow instance, once the planned training lifecycle exists |
| MCP registration, transport envelopes and coarse policy gates | `trader_mcp` |
| Agent planning, allowed tool use, handoffs and operational checkpoints | `trader_agents` and its configured checkpointer |
| Human agent-session inspection and lifecycle intents | Console typed redacted projection over `research_agent_*` evidence plus Console-owned command-intent storage |

Operational graph checkpoints are not research evidence. A workflow may be resumed from a checkpoint, but downstream
claims must still be supported by immutable product artifacts and their bounded-context authority.

The governance redesign removed agent identity from canonical artifact authority. `research_artifacts` now records a required
`domain_owner` and `producer_tool`, plus nullable `requested_by` and `actor` provenance. Artifact types are mapped to
Data, Knowledge/Methodology, Experiments, ML, Review or Orchestration. The MCP `agent_owner` envelope field remains a
tool-allowlist/stewardship label and is not persisted as artifact authority. Direct pre-orchestration calls honestly
leave requester/actor null. In the frozen deterministic workflow, the executor supplied the workflow ID and `workflow_executor` actor to each
orchestrated canonical write through a contextual artifact-store boundary. The [frozen baseline](#frozen-deterministic-baseline-removed) identifies that runtime.

## Implemented Orchestration At A Glance

The current first slice is a real model/tool control loop, not a deterministic simulation:

| Stage | Current implementation | Boundary |
| --- | --- | --- |
| Session and entry contracts | Immutable `ResearchSession` plus normalized composite Data scope and typed Strategy build contract. | Runtime pins, scope, approvals, budgets, model/program/catalog identities, and implementation inputs must validate before graph work. |
| Coordinator | Strict model-proposed agenda and evidence decision in `trader_agents.coordination.coordinator`, with a deterministic scheduler, semantic loop guard, checkpointed decide/commit boundary, and single-writer LangGraph state. | Delegates and routes; it cannot replace specialist ownership, skip canonical verification, or directly access Trader services/SQL. |
| Data Research | Structured model/tool loop in `trader_agents.specialists.data_research`. | Uses only phase-appropriate Data MCP tools; loading must remain in the approved multi-asset envelope. |
| Strategy Engineering | Catalogue-first structured loop in `trader_agents.specialists.strategy_engineering`. | Reuse requires exact passed admission evidence; authorship uses isolated Coding Workspace MCP and independent admission, never host execution or self-approval. |
| Evidence join | Structured returns plus exact `research_read_artifact` checks and append-only decision receipts. | A URI alone is insufficient; type, identity, owner, session/actor lineage, and bounded public metadata must agree. |
| Runtime | `AgenticResearchRuntime.start`, `.inspect`, `.interrupt`, `.resume`, and `.cancel`, with three isolated MCP stdio clients and a PostgreSQL LangGraph saver. | Checkpoints are operational and redacted; exact session and runtime pins are checked before public recovery. Canonical evidence remains in research persistence. Cancellation requires the owning operator and records a canonical terminal receipt. Terminal replay returns the saved result without another terminal event. The Console exposes public session/receipt evidence and records human lifecycle intents without importing agent internals; runtime application remains the authority. |

TRD-105 now resolves the long-running operation design gate. Backtest, optimisation, walk-forward, and training
execution will use one durable `ResearchJob` contract with idempotent submission, queued/running/partial/terminal
states, leases, bounded retries, and explicit ambiguous/reconciliation-required outcomes. Synchronous MCP calls are
limited to bounded preflight, validation, compilation, status, cancellation, and reconciliation. The typed contract
and architecture record are delivered. TRD-321A now provides the Postgres
`research_jobs` projection and append-only transition history with fresh-process
reload, exact idempotency, lease/attempt fields, and terminal rewrite protection.
TRD-321B now provides the deterministic submit/status/cancel/reconcile command
service over that projection, preserving actor, attempt, child refs, warnings,
and blockers with fail-closed authority and terminal semantics. The worker
persistence/recovery campaign is retained in
`tests/cross_package/qualification/test_postgres_research_job_recovery.py`:
its deterministic fixture covers every public state, duplicate admission,
cancellation, partial child artifacts, lease expiry, and explicit provider or
storage blockers; a guarded Postgres case checks fresh-process reload when the
verification environment is available. This qualifies the lifecycle command
and recovery contract only. Worker scheduling, operation-specific producer
migrations, model-backed acceptance, and scientific validity remain outside the
evidence boundary.
The first GAP-04-03 implementation slice now adds an approval-aware
experiment-to-job handoff: it re-reads the canonical proposal and approved
protocol, persists digest-pinned request lineage, and admits one durable
backtest job only for an authorized execution actor. GAP-04-03A2 registers the
typed `research_submit_approved_experiment_job` MCP admission command with
injected artifact/job stores and fails closed when durable job persistence is
not configured. GAP-04-03B adds the lease-capable `ResearchJobWorker` plus
Postgres claim, heartbeat, terminal, and expired-lease reconciliation paths.
`BacktestRunnerResearchProducer` now builds and validates actual strategy,
risk-stack, and backtest specifications, then calls the research-owned
`run_backtest_specification` service with the worker's request-derived run ID
and lease progress callback. The run names real specification artifacts and the
logical Data scope. Unsupported or conflicting cost semantics fail before
execution; uncertain execution or receipt verification requires reconciliation.
The required CI campaign is
`tests/cross_package/qualification/test_uj08_postgres_campaign.py`. It covers
public admission, a real runner, canonical missing-review blockers, complete
fresh-process evidence reconstruction, session pause/resume, concurrent lease
claims, and durable cancellation/partial/failure/worker-loss states. Required
CI fails when its `UJ08_PG_*` profile is absent. Every case creates and drops its
own schema; it neither consumes the shared `PG_TEST_*` fixtures nor silently
skips worker-claim coverage. Scripted model responses and injected fault cases
are identified separately from the real producer campaign. The feature remains
limited by model-backed handoff and independent scientific producer maturity.

The runtime may conclude, stop, request operator input, revise a specialist, revisit earlier work, or fork a new
lineage. Equivalent low-information loops, policy violations, invalid evidence, exhausted budgets, and out-of-scope
mutations fail closed.

## Agent State

The current operational column describes this branch. The target column describes the next accepted maturity beyond
the current first slice.

| Agent | Current operational state | Target state | Main gap |
| --- | --- | --- | --- |
| Data Research Agent | A strict model/tool loop investigates complete composite scope through role- and phase-scoped MCP, performs only approved bounded loading, revalidates evidence, and returns exact snapshot refs or typed blockers. Scripted conformance is focused; the rejected Qwen profile failed three repeated ready-scope choice tests. The still-gated LFM contract has now been run diagnostically twice and failed strict turn-schema validation before any MCP call. | Controlled Data specialist with broader calendar/provider coverage and measured behavioral reliability. | Resolve the Coordinator and Data model-choice failures before controlled real-MCP/Postgres recovery, prompt-security, and repeated evaluation. |
| Experiment Design runtime identity | Deterministic protocol proposal services are available through MCP. | Signal and allocation study design belongs to Quantitative Methods. Existing actor names preserve receipt attribution. | Study-design authority and real-model qualification are separate delivery work. |
| Knowledge Research Agent | No separate current identity. Full-document source ingestion, hybrid retrieval, bounded evidence dereferencing, exact claim spans, and method artifacts are currently assigned to the deterministic Quantitative Methods surface. | Optional bounded evidence investigator under the Supervisor; ordinary direct retrieval and component definition review stay with the Supervisor. | Bounded direct Supervisor retrieval for existing component contracts has offline PostgreSQL and MCP coverage. An actual model-backed source handoff remains to be qualified. Deep-worker entry, evidence return, recovery and comparative benefit evaluation are deferred and do not gate M1. |
| Quantitative Methods Agent | Scoped component authoring exposes definition proposals and formal checks. See the [implemented role policy](_packages/trader_agents/roles_and_authority.md). | Define component meaning and propose prospective signal and allocation studies over accepted revisions and qualified inputs. | Verify the study-design handoff and protected-evidence boundary separately from the component authoring path. |
| Research Coordinator | The user-facing model creates/revises typed agendas, delegates context-isolated Data/Strategy work, schedules disjoint work concurrently, verifies canonical refs, checkpoints decisions before receipt mutation, records decisions, interrupts for authority, supports owning-operator cancellation, and returns grounded terminal results. Scripted behavior is focused; the active LFM profile passed three Data-only selections but failed the material-ambiguity case. | Controlled supervisor extended to later accepted specialists and deterministic experiment execution tools. | Resolve and pass the complete Coordinator model gate, then controlled security/scale/recovery evidence, repeated evaluation, and final acceptance. |
| Strategy Engineering Agent | A catalogue-first model/tool loop compares prior implementations, reuses only exact admitted versions, or authors/checks/packages/submits code through isolated Coding Workspace and admission MCP tools. An actionable failed admission cleans up the workspace and may consume one bounded new candidate attempt. | Controlled coding specialist with qualified real sandbox execution and robust bounded admission repair. | Frozen real-container, prompt-security, fresh-process repair, and repeated real-model qualification. |
| ML Agent | Ownership and deployment MCP tools exist; no ML Agent graph exists. | Parked future ML Signal Research Agent coordinating point-in-time features, training, evaluation, MLflow registry evidence, runtime parity, and drift. | Intentionally deferred until the first non-ML agentic slice is qualified; deterministic ML lifecycle tools and model-backed qualification remain future gaps. |
| Evaluation Agent | Optimisation Evaluation service/tool exists; no Evaluation graph exists. | Independent model-backed critic of leakage, selection, costs, robustness, completeness, and alternative explanations. | Broader attribution/evaluation tools, isolated context, agent program, and evidence-grounding evaluations. |
| Adversarial Agent | Optimisation audit planning and judgment tools exist; no Adversarial graph exists. | Robustness & Walk-Forward Agent that synthesizes multi-agent evidence into a staged plan, operates it after approval, inspects sensitivity, and requests successors without issuing the final verdict. | General robustness and WFO tools, canonical multi-agent input contract, staged-plan schema, model policy, and behavioral qualification. |
| Hypothesis Agent | No standalone graph; the deterministic governance service persists revisioned hypothesis cards and enforces actor authorization. | The researcher frames the claim with the Research Coordinator and Quantitative Methods. | Reconsider only if isolated divergent ideation produces measured benefit; Console and MCP creation remain future slices. |

## Reading older orchestration records

A saved workflow from the deterministic agent system can still refer to a plan, a specialist result or a checkpoint from that revision. Use the frozen descriptions below to interpret those records. For a new request, the [current orchestration account](#implemented-orchestration-at-a-glance) identifies the runtime that accepts it.

### Frozen Deterministic Baseline (Removed)

The following controlled baseline is retained for historical interpretation only. Its `trader_agents` packages were
removed by the clean cutover and are available only in the frozen revision/tag.

The implemented orchestration layer combines a bounded Research Coordinator policy with deterministic library
execution. It is not an unrestricted planner or a single high-level MCP command. It separates these cooperating
responsibilities:

| Stage | Current implementation | Boundary |
| --- | --- | --- |
| Declaration contracts | Immutable objective, protocol, approval, capability, artifact-slot, plan, step-result and outcome contracts in the `protocols` and `workflows` modules under `trader_research.governance.orchestration`. | Validates what may run; performs no I/O, MCP calls or checkpointing. |
| Coordinator policy | Strict `CoordinationDecision`, code-owned `WorkflowTemplateCatalog`, deterministic selection policy and one-node graph in the removed frozen revision. | Selects one explicit unaccepted specialist task, requests prerequisites/approvals, selects one registered template or reports terminal state; it cannot express tool arguments, alter protocol scope, call MCP or execute the selected action. |
| Specialist policy shell | Strict specialist task/decision/result contracts, authority-scoped action catalogs and a checkpoint-capable policy/action graph in the removed frozen revision. | Executes only injected registered handlers after validating canonical bindings, authority, side effects, policy gates, task digests and accepted-action replay; it does not decide specialist policy, construct MCP arguments or compose itself with the Coordinator. |
| Data specialist | Strict `DataSpecialistRequest`, deterministic policy and MCP-backed handlers in the removed frozen revision. | Validates symbols, optionally loads only approved idempotent sample data, captures one exact snapshot, resolves both refs in the canonical store, and returns handoffs or typed issues. It does not use model-selected tools/arguments or expose provider backfill. |
| Experiment Design specialist | Strict `ExperimentDesignRequest`, deterministic one-action policy and MCP-backed proposal handler in the removed frozen revision. | Pins supplied implementations and canonical Data evidence into an immutable Experiments-owned proposal with requested approvals. It cannot infer missing design choices, approve assumptions, execute experiments or redesign after results. |
| Composition runner | Strict request/state contracts, code-owned specialist routes and a one-transition resumable graph in the removed frozen revision. | Executes selected Data and Experiment Design tasks, validates every returned handoff, pauses for operator approval, enters the fixed workflow and feeds the canonical outcome back. It does not infer tasks, author or approve protocols, build MCP arguments or reinterpret specialist findings. |
| Resume shell | A LangGraph shell in `trader_agents.checkpointing` that orders ready plan steps, validates resumed `WorkflowStepResult` values and stores bounded progress. | Performs no research tool call and creates no canonical evidence. |
| Fixed workflow execution | The versioned `supplied_implementation_to_evidence` compiler and executor in the removed frozen revision. | Compiles only an already approved objective/protocol and mechanically invokes registered MCP tools; it does not design or independently select the workflow. |

The present call flow is:

```text
library caller supplies one approved objective + explicit Data and Experiment Design tasks
  -> composition runner asks the Research Coordinator for one bounded next action
  -> code-owned Data route runs the resumable specialist graph through MCP
  -> composition validates the manifest/quality handoffs against the task and canonical store
  -> code-owned Experiment Design route persists and returns an immutable proposal
  -> composition resolves the proposal and pauses for its requested approvals
  -> operator applies explicit decisions without changing the design
  -> same approved protocol, matching proposal and Data refs: select the registered workflow
  -> compile_supplied_implementation_workflow(...)
       reads and hashes pinned artifacts; returns a ready WorkflowPlan; writes nothing
  -> execute_compiled_research_workflow(...)
       registers objective/protocol/plan through MCP
       -> asks the resume shell for the pending step
       -> calls that step's registered MCP tool
       -> validates the ToolEnvelope and canonical output refs
       -> gives the resume shell one bounded WorkflowStepResult
       -> repeats or resumes until terminal
       records one canonical WorkflowOutcome through MCP
  -> Research Coordinator reports the matching terminal outcome
```

The specialist shell is a reusable library boundary invoked by composition, not by the Coordinator policy itself. A
`SpecialistTask` names one registered decision authority, approved objective, canonical input refs, requested artifact
slots, permitted side effects and satisfied policy gates. Its policy may run a code-registered action, request a typed
prerequisite, complete, or block. Registered handlers parse specialist-specific input and may call MCP; the shell
accepts only canonical handoffs whose owner, producer, requester, actor, type and slot cardinality match the task.

The Data specialist registers three responsibility-named actions: validate scope, optionally ensure approved sample
data, and capture canonical evidence. The final handler resolves the returned manifest and quality URIs through the
same artifact store used by MCP and validates exact request scope, captured status, Data ownership, producer,
requester, actor, payload hashes and shared dataset identity. Incomplete final evidence returns a blocked result with
both refs retained. Checkpoint state holds only bounded task/decision/action summaries, digests, refs and issues.

The deterministic workflow caller must provide the workflow ID, an `McpToolClient`, the same canonical artifact-store view used by the MCP
tools, and a LangGraph checkpointer. The artifact store holds research evidence and the objective/protocol/plan/outcome
records. The checkpointer holds only replaceable cursor, attempt, issue, digest and canonical-ref summaries.
A deliberate pause creates no outcome. Resuming with the same workflow ID, plan and checkpointer revalidates and reuses
matching canonical registration records, then continues at the next unaccepted step. Terminal replay similarly reuses
the matching canonical outcome.

The fixed template always revalidates the supplied strategy and ordered risk implementations, creates and validates
strategy/risk/backtest specifications, and runs a baseline. If optimisation is declared, it also runs selection,
sealed-holdout and Evaluation steps; non-empty robustness requirements add the Adversarial plan, immutable variants and
robustness report. Policy gates, payload drift, invalid envelopes or terminal blockers stop later steps. Completion
returns canonical refs and permitted next actions, never deployment or trading permission.

## Frozen Decision Architecture

The following decision map describes the controlled deterministic surface and its original intended extension. It is
retained to explain current authority and artifacts, but it is superseded as a target by
[Agentic Research Orchestration Redesign](_plans/agentic_orchestration_redesign.md).

Agent boundaries are defined by exclusive research decisions, not by Python package boundaries or by which tools an
identity can call:

| Role | Exclusive question | Must not decide |
| --- | --- | --- |
| Research Coordinator | What approved workflow and prerequisites should happen next? | Experiment parameters, data fitness, robustness findings or strategy quality. |
| Data Agent | Is the explicit market-data scope available and fit for the requested protocol? | Strategy logic, optimisation dimensions or performance conclusions. |
| Experiment Design Agent | What fair reproducible protocol should test the supplied strategy and risk stack? | Execution results, selected winner after the fact or final quality. |
| Robustness Agent | Which assumptions and claims should be attacked, and what sensitivity did the executed variants reveal? | Baseline mutation, variant execution or overall quality verdict. |
| Evaluation Agent | What does the complete evidence support after data, costs, holdout, risk and robustness are considered? | Protocol repair, parameter selection, variant execution or workflow routing. |
| Quantitative Methods Agent | What optional source-backed or computational-method evidence can be produced? | Concrete data scope, backtest execution or quality verdict. |
| ML Agent | What optional model lifecycle and predictive evidence can be produced for a model-backed strategy? | Trading policy, risk approval or final strategy quality. |

Backtest execution, validation, optimisation suggestions, risk processing and workflow step execution are deterministic
services. They are not agents and do not own research decisions.

Canonical evidence follows bounded-context authority:

| Domain owner | Canonical artifacts |
| --- | --- |
| Data | Dataset manifests, quality reports and load evidence. |
| Knowledge/Methodology | Source, evidence, method-card and method-validation artifacts. |
| Experiments | Revisioned hypothesis cards, implementations, validations, specifications, backtests, comparisons, optimisation plans/runs/trials and tracking projections. |
| ML | Feature, training, model-version, deployment and drift artifacts. |
| Review | Attribution, Evaluation, attack-plan and robustness artifacts. |
| Orchestration | Research objectives, workflow plans, approval requests, bounded handoff summaries and workflow outcomes only. |

Artifact provenance must distinguish `domain_owner`, `producer_tool`, `requested_by` and `actor`. An agent may request
or route an artifact without becoming its domain owner.

## Target Orchestration Position (Frozen)

This was the deterministic target used to construct the frozen surface. It is not the active multi-agent design.

The frozen intended control flow was:

```text
operator research brief with supplied strategy/risk refs
  -> Research Coordinator resolves prerequisites
  -> Data Agent produces scope and quality evidence
  -> deterministic services validate supplied implementations
  -> Experiment Design Agent proposes an experiment protocol
  -> operator approves material assumptions
  -> deterministic compiler creates immutable specifications
  -> workflow executor runs baseline, optimisation and sealed holdout
  -> Robustness Agent declares attacks
  -> workflow executor runs immutable variants
  -> Robustness Agent reports sensitivity findings
  -> Evaluation Agent issues the final research-quality assessment
  -> Research Coordinator returns refs, blockers and permitted next actions
```

This diagram explains the frozen decision architecture. The implemented composition runner can execute caller-built tasks
through registered specialist routes, and the default catalog currently provides Data and Experiment Design. It
resolves the canonical proposal, pauses for operator decisions, validates the unchanged approved protocol, selects the registered fixed template and returns its terminal outcome to the
Coordinator. It does not infer a task from objective prose, and unavailable specialist routes remain explicit
prerequisites. The fixed template begins only after the objective and protocol are approved. For an optimising protocol it currently creates
the holdout Evaluation before the optional Adversarial branch, then returns both verdict refs for human review; it does
not run a later agent-authored final Evaluation over robustness evidence.

The workflow executor is not an agent. It mechanically calls approved MCP tools, records bounded checkpoints, retries
idempotently and stops on blockers. The Research Coordinator must plan in terms of target artifact types and readiness
conditions, not task numbers. It may select among registered workflow templates and bounded alternatives, but it cannot
invent tools, bypass ownership, repair failed evidence with prose, override the approved experiment protocol, or treat
its own conclusion as specialist approval.

### Implemented Contract Baseline

The provider-neutral declaration layer is implemented in
`src/trader_research/governance/` (including `hypotheses.py` and `orchestration/`):

- `HypothesisBrief` records one revisioned falsifiable question, mechanism, falsifier, intended scope, typed data
  requirements, strategy intent, risk intent, assumptions, expected evidence, outcome-to-decision rules, requester and
  actor. `persist_hypothesis_brief` preserves immutable
  revision lineage and returns a bounded downstream handoff reference; it never grants execution or approval authority.
- `ResearchObjective` records the operator's statement, success criteria, constraints, supplied canonical refs,
  requester and actor.
- `ExperimentProtocol` records supplied strategy/risk implementation refs, role-labelled Data requirements, explicit
  costs and initial state, optional provider-neutral optimisation intent, robustness requirements, evaluation and
  falsification questions, and assumption-specific approvals. An `approved` protocol cannot contain a missing,
  requested or rejected material approval; optimisation requires both a selection region and sealed holdout.
- `CapabilityDefinition`, `Prerequisite` and `ArtifactSlot` describe available deterministic actions, their
  policy/configuration requirements, canonical artifact authority and bounded resolution evidence. Research
  capabilities cannot declare broker side effects.
- `WorkflowPlan` validates a capability-and-artifact DAG. Unknown capabilities, undeclared configuration, mismatched
  slot type/owner/cardinality, missing bindings, unknown prerequisites/approvals, dependency cycles and falsely
  `ready` plans fail at construction.
- `WorkflowStepResult` exposes command identity, requester/actor, idempotency key, canonical artifact refs, bounded
  public data, issues and explicit retry classification. It is not a checkpoint or a raw tool-call transcript.

These are immutable JSON-safe contracts, not operational behavior. The declaration layer does not persist these values,
register capabilities from MCP, compile protocols, execute tools or resume workflows. Operational composition lives in
`trader_agents`; the obsolete request/handoff supervisor graph has been removed.

The operational resume boundary is implemented in `trader_agents.checkpointing`. A ready `WorkflowPlan` compiles
into a LangGraph shell that interrupts once per ordered step and waits for an external `WorkflowStepResult`. Its
checkpoint records only plan identity and digest, cursor, retry count, bounded attempt summaries, canonical artifact
refs, issue summaries and idempotency digests. It excludes complete plans, raw tool payloads, arbitrary
`WorkflowStepResult.public_data`, artifact bodies, prompts, credentials and feature matrices. Exact repeated results
are ignored, reused keys with different content fail, and resuming against a changed plan digest fails.

The maintained Postgres saver is configured independently with `TRADER_AGENTS_CHECKPOINT_DSN`. Its LangGraph tables
are replaceable operational state and are not `research_artifacts`, typed research projections or evidence for any
claim. The resume shell contains no MCP calls and creates no canonical workflow outcome.

The fixed `supplied_implementation_to_evidence` compiler and mechanical executor are preserved only in the frozen
revision. It pins strategy/risk implementation records and Data snapshots by payload hash,
constructs the capability DAG, invokes only registered MCP tools, validates envelope command/owner/side-effect metadata,
and converts each response into a bounded step result for the resume shell. It executes baseline evidence and, when declared, optimisation,
sealed holdout, Evaluation, Adversarial attack planning, immutable variants and robustness judgment. Payload drift,
disabled runtime gates and terminal tool blockers stop later execution. Accepted steps are not replayed after an
interruption.

`research_create_experiment_protocol_proposal` persists the immutable proposed design before approval.
`research_register_experiment_workflow` persists the objective, separately approved protocol and ready plan before execution.
`research_record_workflow_outcome` persists the terminal refs, blockers and next permitted actions. These records have
typed `research_experiment_protocol_proposals`, `research_objectives`, `research_experiment_protocols`,
`research_workflow_plans` and `research_workflow_outcomes` Postgres projections. The Research Coordinator selects and compiles this registered
workflow through a Python policy/graph API; execution remains an explicit library call rather than a generic high-level
MCP runner.

The removed frozen composition runner provides the bounded higher-level library entrypoint. Its request fixes the exact
objective and explicit specialist tasks; its code-owned route catalog registers Data and Experiment Design. It records
accepted result receipts only after task, route and canonical handoff validation, requires the approved protocol to
match the proposal and consume accepted Data refs, and isolates composition, specialist and workflow checkpoint
threads. Exact replay returns saved terminal state, while changed requests, proposals or protocols fail as identity
drift. Composition itself adds no generic MCP command.

## Equity research library capabilities

### Equity account action and recovery baseline

The Python backtest path now accepts a raw-capture-bound action policy for USD splits and signed distributions booked
at effectiveness. Long/short actual-runner oracles reconcile cost basis, cash and final NAV; PostgreSQL tests exercise
rollback and fresh-process reconstruction. Complete account snapshots replace historical per-symbol recovery, so
closed holdings do not reappear and same-time changes have deterministic order. Unidentified legacy rows remain
audit-only until an explicit complete account is published. This supports E2/E4–E8 account policies and reliable
reopening for all funded E1–E8 studies. It does not complete financing/borrow, matched benchmarks, experiment development or a Console research journey.

### Delayed recorded-open execution baseline

The public Python runner now supports pending market orders with full-minute, full-intervening-hour and separately
labelled optimistic open policies. Longer delay selects different real retained opens; missing/zero-activity targets
reject rather than carrying a price. Executable label producers can call the same selector. Actual fill/account
publication is atomic and a fresh PostgreSQL process recovers the exact fill, policy and cash/holdings. This enables
execution-delay sensitivity for all economic E1–E8 policies; E3's purely descriptive response does not require it.
The capability is not a venue-liquidity model, a pending-strategy restart feature, a matched financed benchmark or
Console policy authoring. Nonzero timestamp-only backtest latency is no longer supported.

### Shared-account target netting baseline

The maintained Python target strategy now nets supplied absolute share contributions at stable-security level, then
subtracts actual holdings once. Overlapping pair legs produce one aggregate exposure and fee-bearing trade per
security. Desired, surviving and internally offset contributions are retained before risk; pending orders block
duplicate target submissions. A four-leg account oracle yields A6/B-5/C3 with three fees, and PostgreSQL restart
recovers the account and attribution. This supports E4–E8 composition without implementing their estimators or
optimizers. Separate implemented services supply portfolio constraints, complete-basket admission and financing/borrow;
actual per-signal realised P&L attribution remains outside the target-attribution contract. The adapter is a Python extension, not a new Console catalogue profile or MCP command.

### Explicit cash-financing baseline

The Python recorded-open runner now accepts a fully declared, source-identified cash/borrowing rate schedule with
coverage, effective-annual ACT/365 accrual and immediate settlement. Idle days accrue; actual trades/actions change
the interest base at their execution/effective time; changing decision frequency leaves growth unchanged. Policy,
charges and complete account snapshots survive PostgreSQL restart, and rollback/retry tests prevent partial or
double charges. This supports cash economics for funded E1–E8 policies, excluding purely descriptive E3. The initial
cash policy rejects short holdings unless the explicit short-account policy is supplied. Funded denominators, session
daily evidence and charged baselines are implemented separately below; Console authoring remains open.


Aggregate target mandate validation is implemented for supplied E4–E8 portfolios: NAV-based gross/net/name/sector/beta
checks, signed cash, unchanged outside holdings, timed model coverage and explicit whole-book rejection. The normal
target strategy persists complete assessment evidence before order emission. This does not qualify execution-time
basket feasibility, borrow economics or any scientific E4–E8 strategy.

Funded initial-capital and terminal-position handling is implemented through explicit Python `TerminalPositionPolicy`.
Pre-entry NAV remains the return denominator; declared end-open liquidation includes all remaining quantities/costs,
missing exits fail or retain all, already-flat accounts avoid duplicate costs, and PostgreSQL recovery/rollback retain
the boundary evidence. This supports funded E1–E8 policies, not a daily-return/matched-benchmark or Console qualification.

Common daily account evidence is implemented as a Python post-replay producer over actual complete account
snapshots, the exact raw capture, a complete exchange calendar and retained cash-rate/terminal policies. It keeps
same-clock NAV, adjacent net returns, stale/zero/early-close exclusions, initial capital and terminal charge stubs.
Cash-only DST/weekend and held-account numerical oracles plus fresh PostgreSQL reread qualify this long-only slice.
Short-account daily evidence now requires exact charged boundaries and the retained conditional-loan policy; matched
baselines are implemented below. Research statistics and Console publication remain separate gates.

Complete research rebalance baskets now validate original leg membership after ordinary risk, require every exact
recorded execution reference, recheck the supplied aggregate mandate with actual prices/costs, and publish all fills
or reject all with retained reasons. Corporate-action cancellation affects the whole pending basket; PostgreSQL
restart and rollback qualify atomic local publication. This supports E4–E8 portfolio mechanics and does not establish
live venue atomicity or any profitable research model. Short baskets additionally require the explicit loan policy.

Conditional short-account economics is implemented with explicit available-share/rate/source evidence, a declared
cash-secured collateral ratio, zero collateral interest and continuous simple ACT/365 loan charges. Actual-runner
fixtures reject unavailable/unfunded shorts, constrain spending of proceeds, reconcile one-day fees and split/dividend
liabilities, and recover charges/accounts in PostgreSQL with rollback/retry protection. Exact-boundary daily short
observations retain the conditional policy. This supports short research variants, not historical broker deployability,
portfolio-margin simulation, automated margin liquidation or a scientific E1–E8 result.


Executable label library services now derive source-pinned decision/entry/exit outcomes using the actual recorded-open
selector and account split/dividend rules. They retain gross returns, horizons, exclusions and completion-based maturity;
PostgreSQL reread checks identity. E1's delayed final-session window and E2/E4–E8 daily/multi-period windows are supported;
E3 descriptive returns remain separately typed. No fitted forecast, net performance or Console label editor is implied.


Supplied forecast retention/replay now pins values, executable windows, availability, estimator revision and input/risk
identity, returning existing core prediction batches for exact consumer requests. Two deterministic policy consumers
are verified against identical retained inputs across PostgreSQL restart. This enables E5→E6/E8 policy comparisons
and reusable E1/E7 forecast studies; it does not deliver calibrated research models or new Console authoring.


Matched-account library replay now executes reference/cash/passive/supplied-exposure policies with common raw inputs,
funding, costs, delayed complete-basket execution, financing, actions, mandate and daily valuation. It retains actual
trades/curves and excludes incompatible or mandate-inadmissible comparisons. This enables E1–E8 economic controls;
E3 matched non-event selection and all fitted causal/forecast/allocator models remain programme work. No Console
comparison-authoring surface or scientific performance claim is delivered by these engineering fixtures.


Independent account qualification now checks eleven manual long/short/action/netting/rebalance/rejection/gap/financing/
liquidation examples using a separate Decimal ledger reconstruction. Actual PostgreSQL journals and snapshots are
reopened in a fresh process, with deterministic reexecution checked against economic identities. This supplies an
accounting foundation for E1–E8; it does not qualify their estimators, full historical datasets or Console workflows.

### Custom Python authoring boundary

Custom feature providers now consume closed strategy contexts with materialized completed-bar windows; returned
feature clocks must equal the requested information cutoff. Admitted custom strategies implement the portable
`Strategy.evaluate(StrategyContext) -> StrategyOutput` contract, receive immutable account/history values and use
fresh instances per run. Raw-store custom Strategy callbacks are
rejected in admission; trusted local host interfaces and exact maintained strategies remain available. Arbitrary target
producer callbacks remain on the trusted local path pending a qualified portfolio bridge.

Research registration accepts immutable sibling-module Python bundles and a captured numerical environment. Validation
and execution check the same code/environment identity; helper imports use fresh per-trial module state. NumPy, pandas
and SciPy are supported when installed and pinned; no runtime installation occurs. The explicit `linux_bwrap` profile now isolates source, factories and callbacks on supported Linux hosts;
`trusted_local` retains ordinary process authority. Managed workers enforce pinned wall/output and hard per-process memory/CPU budgets. They enable reproducible authoring for E1, but do not qualify an E1 estimator,
its scientific evaluation, or the complete Console journey.

Custom strategies return `StrategyOutput` with orders, `SignalObservation` evidence, typed observations and bounded
scalar diagnostics. The host
retains producer evidence in existing prediction events even for no-trade or diagnostics-only decisions. Explicit
subject, clock, availability, units, horizon, fit/input identity and uncertainty remain inspectable; maintained mappings
preserve raw evidence and reject incompatible meanings. This enables E1 forecast inspection and downstream E2–E8
producer reuse. Reference declarations are not scientific calibration or verified arbitrary reference resolution.
Pair lifecycle, portfolio allocation contracts and multi-horizon planning remain separate; resource
integrated qualification still gates the complete managed research journey. The executable research authoring tutorial demonstrates the result contract.


The Linux managed profile uses actual Bubblewrap namespaces, read-only runtime/source mounts, an empty inherited
environment and bounded JSON transport. It does not mount host data or expose database/broker authority. Admission and
canonical backtests execute through that profile and close workers; unsupported runtime conditions fail closed. The
registration default is explicitly trusted local, not isolated. This qualifies one OS boundary for E1–E8 custom code,
not enterprise multi-tenancy or a completed scientific research programme. Managed supervision now adds pinned per-process memory/CPU and wall/output limits, cancellation with descendant cleanup, and bounded terminal failure receipts. Partial backtest events remain inspectable; incomplete run identities cannot silently replay. See the research architecture for limits and retry semantics.

Researcher Python authoring now has a public `submit_python_revision` service: multi-file strategy/risk bundles,
closed representative inputs, exact candidate/approved-order expectations, fresh-worker repeat checks, retained
failed and passed revisions, and canonical validation references consumed by Console's lineage resolver. This
supports E1's author/check/fix step and the same extension workflow for E2–E8. It does not complete browser
source editing, integrated experiment qualification or scientific E1 acceptance. See the
[research tutorial](_packages/trader_research/tutorial.md#check-an-editable-revision-against-your-own-inputs).

The custom-Python integration campaign now covers actual canonical managed strategy/risk backtests over retained
controlled prices, explicit delayed recorded opens, charged fills, repeat-trial state and fresh-process result
reopening. It also exercises the managed-risk order-clock normalization and canonical persisted-response boundary.
This is engineering qualification; provider-backed E1 estimation, study freeze, uncertainty and robustness remain
separate programme work. The [research tutorial](_packages/trader_research/tutorial.md) describes the runnable path.

E1's public `build/create/load_session_momentum_labels` path now derives and retains the exact previous-close/10:00/
15:30/close association variables separately from the delayed 15:31–15:59 executable outcome. Independent numerical,
missing-data, action, DST and early-close checks plus PostgreSQL/restart verify the producer. The runnable synthetic
example is `examples/session_momentum_labels.py`. This enables honest E1 training targets; it does not qualify the full
historical cohort or complete protocol freezing, model fitting, out-of-sample scoring, calibration or robustness.

Public Python study freezing now retains explicit primary/alternative budgets, source equations, estimators, date
partitions, proposed split fractions, null/statistic/decision rule, costs, timing and amendment lineage. Canonical
study-bound backtests reject changed code/scope/cost/date choices and require qualified retained inputs. A controlled
custom-Python run and fresh-process PostgreSQL reopen verify this path. The Console's exploratory form is unchanged;
study-wide trial accounting, single-use final evaluation, fitting/scoring and scientific E1 acceptance remain outstanding.

## Backend runtime diagnostics

All inventoried Trader-owned backend producers use the common
[runtime logging contract](system_architecture.md#backend-runtime-logging-contract) and dependency-free
`trader_logging` emitter: human/JSON stderr, bounded fields, scoped identities and safe sink failure handling.
Public Python journey and frozen-study commands preserve JSON-only stdout; MCP preserves protocol-only stdout.

Core replay describes strategy proposals, ordered risk outcomes, recorded-open eligibility, committed fills/baskets
and account summaries. No-trade progress is aggregated without inventing custom strategy intent. Research services
describe revision admission, input resolution, execution, canonical persistence, reuse and reopen. A completed replay
does not by itself mean a research result was saved. Managed workers add launch/readiness, pinned limits, bounded
waiting and safe terminal causes; waiting establishes process presence rather than scientific progress.

Data diagnostics preserve stock/crypto loading, streaming/replay, stored coverage and retained equity exclusions.
Console request/job/attempt/run correlation preserves persisted heartbeat and job status. Agent/MCP rendering shares
the common settings while preserving typed events, trajectories, tool contracts and optional MLflow projections.
Ordinary runtime/cycle/broker recovery, metrics, storage scope outcomes, operator adapters and optional inference
also conform. Maintained strategies use host decision narration; useful existing warnings and outcomes remain.

The [qualification matrix](system_architecture.md#qualification-evidence-and-exemptions) identifies executable
oracles for both renderers, actual isolated workers and Postgres reopening, per-symbol/basket execution, rollback,
concurrency, sink/secret/stdout behavior and repeated 100,000-decision scale measurements. Third-party/framework
adapter boundaries and performance-measurement limitations are explicit there. The integrated observable-execution gate has passed against actual isolated workers, both documented journey
renderers, fresh Postgres reads and the full non-Postgres regression. Repeated 100,000-decision runs measured 0.18%
median logging overhead excluding measured sink I/O, below the 5% budget, with 18–21 INFO lines per run.
Research development can resume; scientific acceptance remains separate.

This block makes E1–E8 execution inspectable and teachable. It does not qualify an E1 estimator, historical cohort,
out-of-sample robustness, profitability or scientific programme acceptance, nor add a UI log viewer.

## Performance runtime implementation

Backtests now maintain bounded run-local order history for trusted and isolated custom Python risk managers.
Repeated trials no longer scan prior trials' order rows to construct risk input. Focused real PostgreSQL checks
prove zero history queries, bounded working state and exact unchanged E1–E8 engineering economics; see the
[history evidence](_packages/trader/testing.md#risk-history-development-evidence). This is a runtime foundation,
not completion of the programme models or paper recovery. Asynchronous replay persistence is described below.
Backtests also use run-local control without halt SQL. Paper service control refresh is independent of strategy
execution; stale or unavailable authority blocks submission. See the [freshness limits](_packages/trader/operations.md#freshness-and-failure-behavior).

The [code-level walkthrough](_packages/trader/runtime_hot_path_and_reconciliation.md) explains the integrated
runtime in execution order, with source ownership, thread/process, blocking, state and failure boundaries. It covers
single signal evaluation, bounded history/control, complete gathering and reservations, reusable coordination,
ordered persistence, completion and scoped paper recovery. This section describes current integrated behavior;
component timing history remains in [testing](_packages/trader/testing.md).

Fresh backtests own one causal bar reader, risk history, account admission state and compute coordinator across
symbols and decisions. Strategy output gathers completely before ordered manager validation and reservation of final
commitments. Finite-window indicator value/evidence shares one evaluation; there is no shared indicator cache or
host calculation pool. Account refresh reuses validated immutable reservations, and unrelated evidence bypasses
reservation lookup. Accepted funded-admission corrections remain distinct from unchanged-economic comparisons.

The opt-in buffered path admits immutable complete groups and maintains bounded working facts while a separate
PostgreSQL writer commits them. Domain statements and one batched ledger INSERT retain transaction order and digests.
Queue/byte/age bounds and sticky failures prevent silent evidence loss. Final accounting drains required evidence;
terminal completion is separately awaited. Core receipts gate research artifact publication and account reports;
Console persistence projections distinguish computation from committed evidence. Synchronous persistence remains
the default. No automatic strategy resume or external broker rollback is implied.

Research specifications retain funded, finite-credit or explicitly unconstrained admission policy in immutable
identity, validation and comparison evidence. Omitted policy on new requests retains the labelled unconstrained
research convention; retained specifications cannot silently acquire another policy. Credit is an admission allowance,
not interest modeling. Conditional short financing remains available in core, but its required financing/terminal
inputs are not yet selectable through this managed specification surface.

Alpaca service startup/reconciliation establishes actual broker holdings, scoped bounded history and a reservation
baseline. Missing coverage, ambiguous lookup or exhausted budgets block readiness. Confirmed execution updates now
advance the same account/commitments across cycles, charging only unseen cumulative quantity/notional/fees. There is
no broad cycle-entry or per-fill balance refresh. Direct external cycles require the recovered execution owner.
The explicit delivery entry installs no broker subscription; existing periodic reconciliation remains necessary.
Coherent periodic merging and durable pre-submit intent remain separate. Research workers cannot place broker orders
or clear operational halts.

### Current integrated development evidence

Measured production `3d94f71` versus original `0da86ec`: five completed pairs show about **30% lower full runtime** for
100,000 order-heavy decisions/10,000 fills (1,090 to 758 seconds), and **40% lower full runtime** for 10,000 admitted
Python decisions (67 to 40 seconds). These include drain and fresh-process readback and exact compared financial
results. Independent E1–E8 known answers and actual public Python author/validate/run/inspect/reopen checks pass.
This supports faster iteration; it does not qualify E1–E8 scientific models or profitability.

The profile uses 128 pending groups, 32-group batches, 32 MiB atomic group/batch limits and 64 MiB total accounted
bytes. The default 8 MiB atomic limit cannot publish the large aggregate curve payload. Ledger-only measurements
show 24.90% less drain for the representative group-size mix; the separate four-event stress case improved 10.66%
and missed its 20% target. These component observations cannot be added to whole-run improvements.

The PO deferred exhaustive release qualification. The final campaign completed order/Python cohorts, stopped during
universe measurements, and did not run its maintained-signal/phase cohorts. Earlier unsuccessful/interrupted
checkpoints remain labelled by revision in [the evidence record](_packages/trader/testing.md#integrated-research-release-qualification).
They do not supersede the [current development verdict](_packages/trader/testing.md#indicative-integrated-development-evidence).

### Optional implementation integration boundary

Confirmed paper execution ownership from `83977b3` is now integrated with the reconciled runtime documentation.
Managed causal window transport from `9ff5e65` is also integrated after the short-E1 regression investigation and
matched indicative comparisons. The worker receives a full reset then bounded ordered bar changes, while account,
labels and risk history remain fresh snapshots. No strategy API, sandbox authority or mathematical signal definition
changes. Existing runtime pins require environment recapture and readmission. The
[integration evidence](_packages/trader/testing.md#managed-window-transport-integration) retains the original failing
samples alongside the new source/phase/parity comparisons; it is not full release qualification.
Shared indicator caching had no useful indicative benefit and leaves no retained implementation. Notion owns current
delivery status. Remaining periodic paper refresh and pre-submit intent work do not block historical E1 research.

## Canonical References

- Target agent control-plane design: [Agentic Research Orchestration Redesign](_plans/agentic_orchestration_redesign.md)
- Work assignments and delivery dependencies:
  [Trader Development Roadmap](https://app.notion.com/p/d1453b7a4da6468babead2a5cda7ef84) and
  [Trader Work Items](https://app.notion.com/p/31131085ffc54c329f25445843e9ac52)
- Capability architecture and migration snapshot: [research capability roadmap](_plans/research_capability_roadmap.md)
- Cross-package architecture: [System Architecture](system_architecture.md)
- Agent identities, decision boundaries, and runtime: [`trader_agents`](_packages/trader_agents/README.md)
- Callable MCP surface and contracts: [`trader_mcp`](_packages/trader_mcp/README.md)
- Supported procedures: [Research Workflows](workflows/research.md)
- Configuration and qualification: [Research And Agent Operations](workflows/research_operations.md)
- Historical linear tracker: [deprecated tracker](_plans/mcp_trading_research_tools_plan.md)

Notion owns work assignments, dependencies and delivery progress. The repository [capability roadmap](_plans/research_capability_roadmap.md) retains architecture, dependency, acceptance and migration context. Product baseline last reviewed: 2026-11-18.
