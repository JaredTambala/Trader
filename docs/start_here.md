# What is Trader?

> **Work In Progress** — Earlier checkout guide. Read the [formal Trader manual](manual/index.md) for the current researcher journey.


<a id="start-here"></a>
<a id="what-trader-is"></a>
<a id="trader-documentation"></a>

Trader is a Python and PostgreSQL platform for running trading strategies against market data and inspecting the decisions they produce. The same strategy interface can drive a historical replay or an Alpaca paper-trading session. What changes between those runs is where prices come from, how orders are filled and which records you need to explain the account afterwards.

## How the platform is arranged

<a id="the-small-set-of-terms-used-here"></a>

Consider the close of a price bar. The core package, `trader`, prepares the bars available at the decision time and a snapshot of the account. A strategy reads that bounded view and returns a proposal. A maintained strategy from `trader_standard` plugs into the same interface as one supplied by a Python caller. Risk checks the proposed orders before the broker sees them. A historical replay uses a simulated broker; in a paper session, the external broker reports what happened to the order. Fills change cash and positions.

The event store records the run's decisions and their consequences. That distinction matters even for a quiet session. If a strategy requests no orders, the account may finish with no trades, yet its recorded signals can still explain the outcome. A researcher chooses the strategy, inputs and assumptions under which that result can be interpreted.

## Research around a run

A run ID tells you which execution to inspect. Comparing two runs also requires knowing which data, code and assumptions each used. `trader_research` records experiment specifications and validation evidence, can request a backtest through core, and retains results, comparisons and reviews. When a strategy uses a model, the optional `trader_mlflow` adapter supplies predictions through the core prediction interface. The strategy determines what a prediction means for its next decision.

## How people and tools reach the system

A Python application can build a strategy, supply its collaborators and run it locally. In the browser, the Console frontend sends requests to the Console HTTP API. For a read such as connection readiness, the API can return the answer in that request. For a queued execution, the API records the submission. A separately started worker claims the job, performs the work and publishes the outcome that the Console can later reopen.

Research tools use another interface. `trader_mcp` exposes bounded operations supplied by Research, and `trader_agents` uses tools available to the agent's role and session. Broker operations remain with the execution system. An agent's research result supplies evidence for a subsequent decision.

--8<-- "diagrams/trader_overview.mmd"

<a id="select-a-purpose"></a>

Choose a first task in [Getting Started](workflows/getting_started.md). You can open the Console to check its API and database connection, or run the Python replay and explain its empty trades export.

For a closer look, follow [a bar into a strategy decision](concepts.md#where-market-data-comes-from), trace [the API and its worker](system_architecture.md#console-application-boundary), or check [product state and qualification](product_state.md). The [research guide](research.md) explains how E1–E8 illustrate research capabilities and how E9 exercises validation.

??? info "Documentation index and contributor reference"

    - [Published documentation site](documentation_index.md#published-documentation-site){ #published-documentation-site }
    - [Planning and delivery](documentation_index.md#planning-and-delivery){ #planning-and-delivery }
    - [Documentation quality gate](documentation_index.md#documentation-quality-gate){ #documentation-quality-gate }
    - [Package documentation](documentation_index.md#package-documentation){ #package-documentation }
    - [Exposition standard](documentation_index.md#exposition-standard){ #exposition-standard }
    - [Explaining an implementation](documentation_index.md#explaining-an-implementation){ #explaining-an-implementation }
    - [Maintaining an explanation](documentation_index.md#maintaining-an-explanation){ #maintaining-an-explanation }
    - [Cross-package documentation](documentation_index.md#cross-package-documentation){ #cross-package-documentation }
    - [Ownership rule](documentation_index.md#ownership-rule){ #ownership-rule }
