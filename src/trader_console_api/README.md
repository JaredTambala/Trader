# Trader Console API

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

The Console API is the HTTP boundary between a person using Trader and the database, services and workers that own the work. One running API serves one configured environment through one bounded PostgreSQL connection pool. The [Console frontend](../../apps/trader-console/README.md) runs in a separate process. A client can discover a dataset, ask Trader to run a backtest against it, and later read the evidence from the same environment.

## Documentation

| Reader task | Start here |
| --- | --- |
| Identify the environment and decide whether it can serve a request | [Establish who is connected and what is ready](docs/usage.md#establish-who-is-connected-and-what-is-ready) |
| Understand where a displayed value comes from and how a failed read appears | [Follow a query through the application](docs/architecture.md#follow-a-query-through-the-application) |
| Submit a local experiment, recover its status and inspect the result | [Submit work and observe its outcome](docs/tutorial.md#submit-work-and-observe-its-outcome) |
| Implement a client against the exported wire contract | [Integrate a client](docs/usage.md#integrate-a-client) |

### From connection to evidence

Start the [dedicated demo](../../examples/console_demo/README.md) for an isolated fixture, or install the `console` extra (`uv sync --extra console`) for an existing local database. The `full` extra installs the complete development toolset. Use [local human authentication](docs/usage.md#supported-local-human-authentication) and choose **Connection → Sign in** to act as the configured person. Context identifies the environment. Liveness tells you whether the process responds. Readiness checks database reachability and compatibility. To establish that the environment contains data, query its inventory.

Suppose you select stored bars for a backtest. [Qualification](docs/tutorial.md#4-qualify-existing-data-and-reopen-its-exact-scope) records a durable command. The Data qualification worker publishes real Data artifacts and saves the exact scope on completion. A frozen equity capture preserves its source, calendar and action identity. Generic coverage and study eligibility have separate evidence. Carry the saved scope into preflight with an admitted, pinned implementation. Preflight reports coverage, warmup, budget and warnings. Saving the normalized definition gives you a revision you can cite again.

Submitting that revision to a named experiment creates an execution command. The response identifies what the API accepted. The separate `trader-console-worker` claims the job under a lease, uses the explicit core configuration and runs the canonical backtest producer. Follow the [request and worker diagnostics](docs/usage.md#runtime-request-and-worker-diagnostics) from receipt to terminal outcome and producer run. After a restart, the persisted status is the starting point for recovery. On success, open the exact run. Its [whole-run chart and paged fills](docs/usage.md#whole-run-charts-and-exact-fills) declare their coverage. The producer owns the underlying metrics and accounting. Comparisons preserve independent evidence and explain exclusions for incompatible inputs.

### Where human decisions enter

An ordinary experiment can retain observations and compare runs. For formal research, a person authors a hypothesis, inspects a source-free candidate with its admission lineage and reviews an exact proposed protocol. Approving the protocol records a prospective decision. A separate, explicitly authorised submission hands the pinned request to the ResearchJob service. Its worker resolves the inputs and publishes typed child evidence. At review, the human can inspect the original Data and implementation, terminal outcome, outstanding scientific questions and any linked agent review revision before recording a next decision. The [tutorial](docs/tutorial.md) follows both paths.

Other commands have different owners. The [usage reference](docs/usage.md) covers reusable-component Library reads, immutable revision receipts, component decisions, and the public turns retained by Signals and Capital allocation. The [conversation worker](docs/usage.md#serve-research-conversations) consumes those turns using an explicitly configured model and bounded host policy. Real-model qualification is separate. Agent-session control records admitted human intent for the agent-session worker. Paper operations expose a bounded runtime projection and authenticated, idempotent operator requests with audit receipts. The typed operator-control boundary passes those requests to the runtime.

The [architecture chapter](docs/architecture.md) identifies which router, service, repository or worker owns each transition. It also explains how a read can remain independent of trading and research execution while a command reaches its specifically authorised service.
