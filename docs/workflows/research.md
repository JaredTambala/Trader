# End-to-end research workflows

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

Suppose you have a strategy, a risk manager and a period of market data. You want to know what orders that combination would have admitted and what evidence another researcher could reopen. Start with one backtest. Trader needs to identify three things independently before it runs anything: the rows the strategy can see, the code that will act on them, and the assumptions under which those actions become simulated trades.

The steps below use an authorised client of the Trader MCP server. To set up a server or inspect its configured database, use the [research operations guide](research_operations.md#start-the-server). To interpret a completed study or compare portfolio policies on fixed forecasts, start with the [research guide](../research.md).

## Worked Implementation-To-Evidence Walkthrough

### Establish what this client can do

Start with MCP tool discovery and `mcp_get_config`. Discovery tells you which names this client can call. The returned configuration describes the server's runtime policy and configured resources. For example, the experiment tools can be visible even when the server has no event-store provider, or when the operator has disabled backtests. In either case a run request stops before execution. An existing result can still be read if the research store is available and the client has access. [Tool catalogue and gates](../_packages/trader_mcp/docs/tools.md#capability-flags-and-gates)

The next two steps involve research writes. Use a client authorised for the relevant tools and a configured research artifact store. For each response, read the status, warnings, blockers and errors before passing its references onward. A returned artifact can be evidence of a failed validation. Downstream specification tools require the passed validation for that exact version. [MCP response contract](../_packages/trader_mcp/docs/contracts.md#envelope)

### Data Agent Workflow

Choose the symbols, timeframe and bounded dates for this question. `data_discover_symbols` can help identify symbols. Read `data_get_inventory` and `data_summarize_quality` for the **same** scope. Discovery answers whether a symbol is known. Inventory and quality establish which observations are locally available and whether they cover the request.

If the data are adequate, call `data_create_research_snapshot` to persist the matching manifest and quality report. Retain both references. The manifest identifies the dataset. The quality report records the limitations a reviewer must see alongside its results. An incomplete scope is a reason to narrow the question or acquire data before proceeding.

Acquisition is a separate decision. Actual sample loading or provider backfill through `data_ensure_loaded` needs loading authority and `TRADER_MCP_ALLOW_DATA_LOADING=true`. Provider backfill also needs a matching, costed dry run within the approved budget. A researcher can stop at the inventory read while the operator decides. After an authorised load, read the resulting evidence and capture the scope that will actually be tested. [Data tool contracts](../_packages/trader_mcp/docs/tools.md#data-agent-tools)

### Bind the supplied strategy and risk manager

Handwritten code and AI-produced code enter the same content-addressed implementation registry. A method card is not required. An approved card or a source reference can explain where an implementation came from. Its execution identity comes from the registered version, source hash and admission evidence.

First look up existing versions with `research_search_implementations` and `research_get_implementation`. If you already have matching passed admission evidence, keep its reference. For new source, an authorised caller uses `research_register_strategy_implementation` and `research_register_risk_manager_implementation`, followed by `research_validate_strategy_implementation` and `research_validate_risk_manager_implementation`. A Strategy Engineering agent supplies its immutable Coding Workspace candidate through the admission route. A non-agent caller may supply source through the supported registration interface. Registration identifies the bytes. Validation checks their interface and declared fixtures. A blocked implementation needs attention before it can become the strategy for this run. [Implementation admission](../_packages/trader_mcp/docs/contracts.md#register-and-test-an-implementation)

### Portfolio Risk Toolchain

Set the strategy parameters and sizing in `research_create_strategy_specification`, then obtain the passed result from `research_validate_strategy_specification`. Specify the risk managers in execution order, each with its admitted version and explicit limits. Call `research_create_risk_stack_specification` and `research_validate_risk_stack_specification`. A prose statement such as “control drawdown” cannot supply a numeric limit. The risk stack helps explain later why a proposed order was resized or rejected.

These specifications can be reused on different data. Bind them to this run with `research_create_backtest_specification`. Supply the strategy and risk-stack **validation references**, the matching Data manifest and quality **payloads**, and the intended costs, initial cash, positions, benchmark, account admission policy and seed. Then call `research_validate_backtest_specification`. Keep its passed validation reference. If upstream evidence or its identity has changed, resolve the discrepancy before requesting a run. [Research specification contracts](../_packages/trader_mcp/docs/contracts.md#canonical-implementation-specification-and-optimisation-contracts)

### Run the baseline

The caller's last preparation step produced a validation reference. Pass that reference to `research_run_backtest_specification`. This registered MCP operation hands execution to the canonical research backtest service. It requires the event store, Trader configuration and the explicit `TRADER_MCP_ALLOW_BACKTESTS=true` runtime gate. The service reopens the validated inputs, runs the simulated account and records the result. No stage in this workflow places an order with a live broker.

A successful call returns a reference of the form `research://postgres/backtest_run/{run_id}`. Copy the actual URI from the response. It identifies the evidence to reopen even after the caller disconnects. You do not have to register an agent session, start an optimisation or issue an independent review to read that run.

## Backtest Result Review

Call `research_get_backtest_results` with either the run ID or the URI. A successful lookup means the stored record could be read. Look at `data.backtest_run.status` before interpreting its summary. For a run marked `passed`, the reader checks that the completion receipt is well formed and that its run ID agrees with both the record and the bundled result. The excerpt shows where `_require_saved_completion` begins that check. [Result reader source](https://github.com/JaredTambala/Trader/blob/main/src/trader_research/experiments/backtests/execution.py#L669)

<!-- verified: source-excerpt ../../src/trader_research/experiments/backtests/execution.py -->
```python
if payload.get("status") == "passed":
    result = (payload.get("bundle") or {}).get("result") or {}
    completion = result.get("completion")
    if not isinstance(completion, Mapping):
        raise ValueError("Canonical result is missing its completion receipt")
    receipt = BacktestCompletion.from_dict(completion)
```

If the returned run is blocked, read its warnings and blockers to find out why it stopped. The lookup can succeed for that record even when there is no completion receipt. If the run cannot be found, or a run marked `passed` has a missing, malformed or mismatched receipt, lookup fails. Reconcile the original run identity and evidence before deciding whether another execution is needed.

For a passed run, read the positions, trades, per-symbol measures and exposures beside the risk decisions and breaches. A run with no fills, for example, calls for inspection of the proposals and admission decisions before interpreting its return.

Once you have verified both runs, decide what was held fixed. Compare the Data scope, costs, execution timing and account admission policy. For an allocator comparison, also check that the allocations consumed the same supplied forecasts. `research_compare_backtest_results` takes 2–50 explicit run references and **writes** a report ordered by a numeric summary metric. A blocked run with that metric can appear in the ranking with its original status. A rank alone therefore cannot certify completion or turn an incomplete comparison into evidence for either policy. [Interpreting a fixed-forecast comparison](../research.md)

| Evidence | What the reader can establish | What it does not prove |
| --- | --- | --- |
| Implementation validation | The identified version passed the declared checks. | Economic intent or profitability. |
| Completed backtest and its bundle | The identified inputs produced this simulated result under the recorded assumptions. | Performance on another period or account. |
| Optimisation selection | The declared objective selected a configuration on the selection data. | Holdout performance. |
| Holdout Evaluation and optimisation audit | Each review reached its recorded conclusion on the stated evidence. | General robustness, live suitability or deployment permission. |

## Submit a prospectively approved study

A formal study adds a question that a direct baseline cannot answer on its own: **did this run execute the design that someone approved before seeing the result?** Start this route before execution. The caller prepares an approved objective and a complete design with canonical implementation and Data references, costs, initial state, checks and the named material decisions. `research_create_experiment_protocol_proposal` validates and stores an immutable proposal. The responsible operator reviews that exact proposal. For an eligible Console proposal the protocol review records the decision and the protocol identity. Approval itself produces no run.

For a backtest within the supported admission scope, `research_submit_approved_experiment_job` accepts digest-pinned proposal and approved-protocol references, the authorised requester and actor, and code and environment identities. Admission needs both the research artifact store and a lease-capable job store. It rechecks the decision and upstream evidence before it saves an `experiment_job_request` and admits the job. The human Console path additionally requires its accepted candidate, one single-symbol dataset, one run and an explicit bound on bars. The admission service rejects an optimisation protocol here. [Approved experiment handoff](../_packages/trader_research/docs/experiments.md) · [Registered admission contract](../_packages/trader_mcp/docs/tools.md#durable-execution-boundary)

The returned job ID is the handoff. A separately running worker claims the job, derives the producer run identity and renews its lease while the producer executes. On completion it verifies the produced references before recording the outcome. If submission or completion has an uncertain response, reopen the same job. Compare the request digest, attempt and producer evidence. A completed matching receipt lets you read the result. An ambiguous outcome requires reconciliation before retry. The [managed operations walkthrough](managed_research_operations.md#3-let-console-and-agents-request-durable-work) follows this boundary through worker recovery.

## Parameter Optimisation And Independent Audit

A baseline asks what one configuration did. Selection asks which of several allowed configurations scored best. Establish the search space, constraints, budget and objective before opening the selection data. Register and validate the closed-input objective with `research_register_optimization_objective` and `research_validate_optimization_objective`. Give `research_create_parameter_optimization_plan` the passed selection-region backtest specification, the later sealed holdout manifest and quality report, and the declared search inputs. The holdout is reserved for measuring the result after selection.

Read `research_get_optimizer_runtime` to see available engines. Running `research_run_parameter_optimization` requires the backtest **and** optimisation gates (`TRADER_MCP_ALLOW_BACKTESTS` and `TRADER_MCP_ALLOW_OPTIMIZATION`). Grid and seeded-random search can run locally. Optuna also requires external-research-write and Optuna-write authority for its sampler state. The research store keeps the immutable child specifications, complete trial ledger and exploratory selection. `research_get_parameter_optimization_results` reopens that evidence even without the optional provider. A tracking projection is an explicitly authorised external write which mirrors already-recorded evidence. [Runtime and write gates](../_packages/trader_mcp/docs/tools.md#capability-flags-and-gates)

A controlled example uses the first six minute bars of the checked-in sample for selection and the following six for holdout. It runs two trials. Only after selection does the caller create, validate and run a separate holdout specification using the selected configuration and original risk lineage.

Pass the completed optimisation ledger and holdout run to `evaluation_generate_parameter_optimization_report`. Evaluation checks that the ledger has a selected trial and the holdout passed without blockers. The holdout's `selection_origin_ref` must identify that optimisation, its dataset hash must match the sealed holdout, and its strategy specification must be the selected one. Even if those identities match, the report is blocked if the run lists missing required risk telemetry. Read the recorded blockers to learn which evidence is missing or inconsistent. A high selection score cannot supply it. [Holdout evaluation source](https://github.com/JaredTambala/Trader/blob/main/src/trader_research/review/evaluation/optimization.py)

The example passes these checks. `adversarial_create_parameter_optimization_audit_plan` then declares the challenges. The experiment runner executes the immutable requested variants with `research_run_parameter_optimization_variants`. `adversarial_generate_parameter_optimization_audit` reports the sensitivity of that selection. The example obtains passing review and audit artifacts while the original selected trial stays fixed. The reports concern this declared procedure. A general Robustness Agent and a final scientific verdict on an arbitrary strategy are separate capabilities. [Executable example and assertions](https://github.com/JaredTambala/Trader/blob/main/tests/cross_package/workflows/test_mcp_optimization_evidence_graph.py)

## Method-To-Backtest Toolchain

If the starting material is a paper or a textbook, establish what the source actually specifies before producing code. A researcher who already has admitted code can start with the baseline above. A researcher who needs a citable method first follows the source through ingestion, bounded extraction and publication. A published card can inform a maintained template or an external producer. Any resulting source re-enters the normal registry and is tested against an independently chosen Data scope.

### Methodology Operator Workflow

Register the source reference, type, file hash and operator metadata. Registration does not ingest the text. Ingest the full document and confirm that retrieval returns schema-v2 evidence units with locators before treating a search miss as an absence of evidence. Where a source predates this evidence schema, an explicit forced reingest replaces the active unit set.

Discover a candidate by method identity and assemble its evidence for the relevant roles, such as inputs, formula, entry, exit and failure conditions. An evidence unit may discuss adjacent methods. Check that each extracted field is supported by a cited claim about the selected method. Wrong-method citations, stale hashes, missing family requirements or unsupported high-risk fields can block validation. A draft still requires packet-backed readiness and explicit approval to publish. If the source cannot support a field, keep the limitation. Changing the title or supplying an uncited value would destroy the evidence linking the card to the source. The [knowledge manual](../_packages/trader_research/docs/knowledge.md) explains multi-span evidence, quote limits, accepted aliases, reingestion and the treatment of overlapping claims.

A statistical-arbitrage card can support a maintained pairs template if it supplies spread or leg definitions, the relationship test or hedge ratio, entries, exits and required price inputs. A risk template also needs explicit numeric limits. A card for an options straddle still needs an appropriate implementation. An RSI card needs formula, threshold and warmup evidence. A commodity sentiment card needs the series source, mapping, lags and noise controls. In every case a published description and an admitted implementation answer different questions. [Maintained template contracts](../_packages/trader_mcp/docs/contracts.md#maintained-implementation-template-catalog)

## MLflow Model Lifecycle And Runtime Integration

A model-backed strategy starts here only if an immutable model-version reference and passed feature-set validation already exist. `ml_create_deployment_manifest` records the deployment identity in the research store. `ml_validate_deployment` loads the pinned adapter to test inference parity and requires `TRADER_MCP_ALLOW_ML_RUNTIME`. The strategy specification binds its typed prediction requirements to the validated deployment. Running the backtest then requires both backtest and model-runtime authority. The result links prediction events to strategy signals, order decisions and risk or fill evidence. Cross-sectional decisions wait for the complete symbol set at one decision timestamp.

A moving model alias cannot change the pinned version of an active run. The inference path does not make a tracking write for each decision. The deployment evidence concerns backtest or paper use. The catalogue has no complete MCP-only path that produces the prerequisite feature and model versions from training. The proposed training, registry and monitoring stages have their own design, including chronological folds, leakage checks and independent model evaluation. Predictive performance still has to be tested in the trading strategy after costs and risk. [Registered ML tools and planned ownership](../_packages/trader_mcp/docs/tools.md#ml-agent-tools) · [Model lifecycle](../_packages/trader_research/docs/ml.md)

## Handoff And Blockers

Pass the exact canonical reference, its domain owner, producer, requester, actor, warnings and blockers to the next reader or tool. A checkpoint allows operational recovery. The corresponding research record lets another reader inspect what the run produced. If an expected reference is missing, belongs to the wrong owner or fails revalidation, stop at that boundary and retain the issue. An operator can use the resulting evidence in a human-reviewed proposal. These workflows have no authority to change live trading.

## Target Orchestrated Supplied-Strategy Workflow

The historical workflow used a coordinator delegating to Data and Experiment Design, pausing for approval, running a fixed plan and handing evidence to independent specialists. That account belongs to the [frozen target design](https://app.notion.com/p/3d0e5fade831812ab92cf6bfa1675418). The current model-backed runtime has its own registered specialist capabilities and checks returned evidence by identity. The [agent manual](../_packages/trader_agents/docs/architecture.md) explains its current execution boundary. General Robustness and final Evaluation specialist graphs in the target design are not steps a caller can dispatch after a backtest.

### Specialist Task And Result Flow

In the frozen design, a specialist task named a permitted action and output slot. A role-specific handler parsed the request and a shell validated the returned canonical handoff. Data returned scope and quality evidence. Experiment Design proposed an immutable protocol, and an operator decided its requested approvals. The earlier [deterministic specialist and composition record](https://app.notion.com/p/3d0e5fade831812ab92cf6bfa1675418) preserves those contracts, route-selection rules and fail-closed conditions for interpreting old evidence.

### Declaration, Resume, And Deterministic Execution

In that same revision the fixed `supplied_implementation_to_evidence` compiler accepted an approved objective and protocol, checked pinned hashes and built a capability plan without writing. An executor registered the plan, resolved artifact slots and recorded terminal refs. Its checkpoint could resume without repeating accepted steps. That compiler and executor were removed from the current agent package. The registered record tools `research_register_experiment_workflow` and `research_record_workflow_outcome` can still persist qualifying plan and terminal records. Neither record operation executes the historical template. The [contract history](../_packages/trader_mcp/docs/contracts.md#historical-orchestration-records) preserves the vocabulary and replay guarantees.

### Current Delivery Focus

The [research capability roadmap](../../plans/research_capability_roadmap.md) preserves the delivery sequence that established the knowledge, admission, Data, baseline, optimisation and review stages. Earlier candidate/stack regressions document methodology lineage. The current implementation identity and specification route for new work is the [supplied-source walkthrough](#worked-implementation-to-evidence-walkthrough).

## Deferred Walk-Forward Optimisation Workflow

The walk-forward design repeats training or parameter selection **inside each fold**, locks the choice, then runs it on that fold's untouched out-of-sample interval. Evaluation would stitch together only those out-of-sample returns. An independent audit would vary boundaries, windows, choices, costs, data and search budgets, and inspect selection instability or concentration. Neither review would rewrite a prior selection or promote a model. The registered selection and sealed-holdout workflow above supplies one comparison. General walk-forward orchestration and its stitched review remain deferred. [Deferred contracts and fold invariants](../_packages/trader_mcp/docs/contracts.md#deferred-walk-forward-contract-invariants)
