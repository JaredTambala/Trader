# `trader_research`

Deterministic research services are included in the base installation. PDF extraction additionally requires the `knowledge` extra; text/Markdown ingestion does not.

`trader_research` is Trader's deterministic research capability layer. It turns a bounded request into normalized
service results and canonical, inspectable evidence. It owns the research domain values, artifact contracts, persistence
ports and adapters, data readiness, knowledge evidence, computational methodology, implementation admission,
experiment specifications and execution, optimisation, evaluation, adversarial review, coding workspaces, and ML
deployment records.

The package is deliberately a library rather than an autonomous researcher. A caller supplies a request and injected
ports; the service validates the request, performs one bounded operation, and returns an `ApplicationResult`. When the
operation creates evidence, the result carries a stable `research://...` reference that later operations can resolve
and validate. This makes a research run inspectable without requiring MCP, an LLM, or a broker.

Research does not expose transport, choose the next model-directed action, own LangGraph checkpoints, or place broker
orders. Agents reach these same capabilities through the role-scoped [`trader_mcp`](../trader_mcp/README.md) boundary;
the MCP layer adds wire metadata and policy without changing deterministic service semantics.

## Product boundary

Reusable signal, composite and allocation meanings can be proposed and formally checked through
`methodology.ComponentServices`. Each exact definition, independent synthetic case manifest and formal report is
retained immutably in the authorized owner/scope. After explicit human meaning acceptance and bounded work
authorization, `experiments.submit_python_revision` checks authored signal, composite and allocator source in
managed workers against those exact independent cases. A passed technical check still requires separate human
adoption; neither step demonstrates historical profitability or enables trading. See
[component meaning](docs/methodology.md#reusable-component-meaning) and the
[authoring example](docs/tutorial.md#retain-and-review-an-original-component-rule).

The package sits between the core platform and model-facing tools:

```text
Trader core data/events        trader_research                 MCP and agents
      (runtime truth)  ->  normalize -> validate -> persist  ->  discover -> decide
                                |                 |
                                +-- ApplicationResult
                                +-- research:// artifact refs
```

Core owns market-data and execution truth. Research may read bounded core evidence and run explicitly enabled
backtests, but it does not make the live runtime depend on research. Research artifacts are evidence for comparison and
review; they are not approval to promote a strategy or submit an order.

The main boundary rules are:

- context services communicate with typed values and artifact references, never another context's database rows;
- provider, filesystem, Postgres, clock, Docker, and tracking effects enter through injected ports or outer adapters;
- canonical records are append-only and content-addressed where the contract requires it;
- model-facing callers receive bounded summaries and references, not hidden reasoning, credentials, arbitrary SQL, or
  unbounded source payloads.

Governance also owns the human next-decision artifact. An agent-session decision may bind a typed retained-graph
identity and named review revisions; canonical review hashes and session/revision metadata are checked before its
immutable revision is recorded.

The manual Console adapter uses the same canonical services for accepted briefs, exact admitted candidates, unapproved
exploratory proposals and durable job admission. It preserves real human attribution and separate approval authority.
A genuine run with missing independent review produces an explicit blocked scientific outcome usable for a bounded
human next decision. See [Experiments](docs/experiments.md) and the [tutorial](docs/tutorial.md).

## Bounded contexts

Each context has one job and a public facade. The facade is the supported import boundary; implementation modules and
concrete adapters remain behind it.

| Context | Owns | Typical question |
| --- | --- | --- |
| `foundation` | identities, results, artifact references, and persistence ports | “What stable value or reference crosses this boundary?” |
| `governance` | ownership, authority, handoffs, sessions, approvals, and protocol values | “Who may create or consume this artifact?” |
| `data` | symbol discovery, inventory, quality, bounded loading, and dataset evidence | “Is the requested market data complete and fit?” |
| `knowledge` | registered sources, chunks, retrieval, claim spans, citations, and method-card state | “Which source-backed claims support this method?” |
| `methodology` | method contracts, implementation validation, diagnostics, kernels, and packages | “Does this supplied method satisfy its declared contract?” |
| `coding` | isolated candidate workspaces, bounded checks, and inert packages | “Can this candidate be inspected and admitted safely?” |
| `experiments` | implementation admission, specifications, backtests, optimisation, and projections | “What exactly was run, under which assumptions?” |
| `review` | independent evaluation and adversarial evidence | “What could invalidate or weaken the result?” |
| `ml` | deployment manifests, adapter registries, and provider-neutral runtime resolution | “Can this exact model identity be resolved for a run?” |
| `infrastructure` | Postgres and optional provider implementations | “How does an outer effect implement the inner port?” |

The supported Postgres knowledge adapter is imported from
`trader_research.infrastructure.postgres.PostgresKnowledgeStore`. The `knowledge` facade owns the domain port and
application behavior; it does not re-export its concrete persistence implementation. The same direction applies to
the research artifact store and provider adapters: composition selects them at the edge, while deterministic contexts
remain usable with in-memory or unavailable stores in tests.

## Evidence lifecycle

The normal path is a chain of explicit evidence decisions rather than a single “run research” call:

1. Normalize the requested scope, identities, and assumptions at a context facade.
2. Discover or load bounded inputs, retaining data quality and provenance evidence.
3. Admit exact implementations and create immutable strategy, risk, and backtest specifications.
4. Execute the declared specification and persist a canonical run record.
5. Compare, optimise, and project results only through the contracts that own those actions.
6. Generate independent Evaluation and Adversarial reports before drawing a conclusion.

Knowledge can supply source-backed method evidence to the authoring path, but citations do not replace implementation
admission or demonstrate trading efficacy. A missing, stale, restricted, or mismatched reference remains a blocker.

## Learning path

1. Follow the [tutorial](docs/tutorial.md) to learn the result and artifact-reference vocabulary.
2. Read [architecture](docs/architecture.md) for context ownership and dependency direction.
3. Use the [research demonstration journeys](docs/demonstration_journeys.md) to distinguish Trader-owned evidence from researcher-owned E1–E8 work.
4. Use the [usage reference](docs/usage.md) to choose a public facade.
5. Continue into [artifacts and persistence](docs/artifacts_and_persistence.md), [data](docs/data.md),
   [knowledge](docs/knowledge.md), [methodology](docs/methodology.md), [coding](docs/coding.md),
   [experiments](docs/experiments.md), [review](docs/review.md), and [ML](docs/ml.md).
6. Execute the [research evidence notebook](docs/research_evidence_tutorial.ipynb) for an offline example.
7. Use the [session-return research notebook](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/session_return_research.ipynb) to inspect a hypothesis in Jupyter:
   read retained data through Trader, derive session returns, fit past-only regressions and compare forecast errors.
   Its [setup instructions](docs/tutorial.md#explore-session-returns-in-jupyter) describe the required data and environment.

8. Use the [continuation notebook](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/continuation_research.ipynb) to inspect a five-session long/cash idea
   through real Trader delayed-fill backtests and passive comparisons. See its explicit raw-price assumptions.

9. Use the [shock-response notebook](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/shock_response_research.ipynb) to inspect intraday events,
   matched responses and date-based uncertainty without placing trades.
10. Use the [factor-residual notebook](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/factor_residual_research.ipynb) to follow fitted exposures,
    residual forecasts and constrained conditional-short portfolios through Trader accounts.
11. Use the [allocation notebook](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/allocation_research.ipynb) to compare four sector-ETF allocation
    methods using the same funded account and execution assumptions.

Each notebook reads its own declared data and can run independently. The [tutorial](docs/tutorial.md) identifies
its required snapshot, scientific assumptions, verification and saved outputs.

For a cross-package workflow, read the repository [research workflow](../../docs/workflows/research.md) after the
tutorial. It shows how the same deterministic services are reached through MCP and how evidence moves between Data,
Strategy Engineering, Experiments, Evaluation, and Adversarial review.

Current availability and qualification are recorded centrally in [Product State](https://app.notion.com/p/3d0e5fade831812ab92cf6bfa1675418). The MCP
surface is documented by [`trader_mcp`](../trader_mcp/README.md); the model-backed coordinator is documented by
[`trader_agents`](../trader_agents/README.md).

Human decisions may instead cite `BlockedEvidenceBasis` when a canonical workflow outcome retains unresolved blockers
and no scientific review reports. The basis pins the terminal outcome and protocol input chain; missing reviews remain
`not_assessed`. Reject, refine and bounded continuation do not clear blockers or authorize execution.

Data also derives and retains [executable holding-return labels](docs/data.md#executable-holding-return-labels)
using the simulator's exact raw-open policy, action arithmetic, exclusions and explicit outcome maturity. This gives
E1–E8 model authors an execution-consistent target while keeping descriptive responses and net account returns distinct.

Experiments can [retain and replay supplied forecasts](docs/experiments.md#replay-supplied-forecasts-across-policies)
so allocation policies consume identical immutable inputs. This supplies E5/E6/E8 comparison infrastructure without
pretending engineering fixtures are validated forecasters.


The integrated [E1–E8 profile matrix](../trader/docs/backtesting.md#qualified-e1e8-public-extension-profiles) demonstrates
these services with actual runtime and retained/replayed PostgreSQL evidence. Study-specific estimators, historical
readiness, scientific robustness and Console authoring remain explicit subsequent work.

Custom Python is a first-class research authoring interface. The [authoring tutorial](docs/tutorial.md#author-a-custom-python-strategy)
covers closed strategy inputs and immutable multi-module bundles with pinned numerical environments. These engineering
contracts support the E1 author–validate–run journey. The explicit Linux Bubblewrap profile isolates strategy/risk
execution with pinned wall/output and per-process memory/CPU supervision; the complete scientific campaign remains separate.
The callback returns `StrategyOutput`; typed observations and finite diagnostics are retained by the host even when
there are no trades. The tutorial demonstrates source/fit provenance and explicit score/return semantics.

Researcher-written revisions can now use `BehaviorCase` and `submit_python_revision` for managed representative
admission and an immutable edit/check/fix history. Start with the
[editable revision tutorial](docs/tutorial.md#check-an-editable-revision-against-your-own-inputs).


The [runtime research narrative](docs/experiments.md#runtime-research-narrative) explains admission, execution and
persistence as they happen. Managed Python adds correlated lifecycle, bounded waiting and safe terminal causes;
waiting reports process presence rather than scientific progress. The tutorial commands share human/JSON stderr
settings while keeping stdout reserved for machine-readable results.

The [buffered authoring journey](docs/tutorial.md#run-the-authoring-journey-with-deferred-evidence) retains a core
completion receipt in each canonical result and verifies it during fresh-process reopen. Computed progress, committed
runtime evidence and saved research artifacts are separate, observable milestones.

The [account-policy journey](docs/tutorial.md#choose-and-observe-account-admission-policy) selects funded or finite-credit
admission in a retained research specification, executes actual managed strategy/risk code, and reopens policy and
financial evidence. Capacity assumptions are explicit experiment inputs; scientific acceptance remains separate.

Managed strategy workers use [bounded causal window deltas](docs/architecture.md#causal-managed-python-window-transport)
without changing `Strategy.evaluate(StrategyContext)`. Account/labels/risk facts remain fresh snapshots; source
or environment changes require deliberate readmission. The [integration evidence](../trader/docs/testing.md#managed-window-transport-integration)
distinguishes short-run startup cost, replay gains and unchanged financial evidence.

The [pairs portfolio notebook](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/pairs_research.ipynb) investigates relative-price relationships and forward correction before comparing statistical admission and costed pair portfolios.

The [cross-sectional momentum notebook](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/cross_sectional_momentum_research.ipynb) compares weekly lagged rankings with same-cohort passive allocations.

The [fixed-forecast allocation notebook](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/fixed_forecast_allocation_research.ipynb) compares three policies using identical retained forecasts and actual account holdings.

The [predictive-decay notebook](https://github.com/JaredTambala/Trader/blob/main/notebooks/research/signal_decay_research.ipynb) checks whether return-predictive persistence supports further dynamic allocation research and retains an explicit no-go when it does not.
