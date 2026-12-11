# `trader_standard`

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

A maintained indicator can tell you that a short moving average has crossed a long one. A signal represents the crossing as a value, an entry policy decides what it means for a flat account and a strategy can propose a buy. Only then does core evaluate risk and handle execution. `trader_standard` supplies those first-party calculations and policies as Python objects. A wrapper chooses which ones to inject into the engine.

The dependency runs from the maintained package to `trader`. Core can execute a strategy without knowing which trading ideas are installed. Research owns experiment protocols and artifacts, MCP and agents own their respective interfaces, and model loading lives outside the maintained package.

## Public surface

The root facade exports common indicators (SMA, EMA, RSI, MACD, Bollinger, volatility, and z-score), their signal
implementations, maintained risk controls, minimal deterministic strategies, the policy-driven long/flat engine, and
builders for trend-following, mean-reversion, pairs, and Bollinger compositions. Prediction feature providers, mappers,
and the prediction-driven strategy live under `trader_standard.predictions` and `trader_standard.strategies`.
Pure session-return ranking, weighted score composition and capped positive-score allocation are also public Python
components. The [momentum and reversal walkthrough](docs/tutorial.md#compose-momentum-and-reversal-before-allocation)
shows their complete inputs, inspectable stages and retained cash; it does not execute orders.

## Learning path

1. [Carry one signal into a decision](docs/tutorial.md). Calculate one crossing and ask an entry policy to consume it. The [composition notebook](docs/strategy_composition_tutorial.ipynb) lets you change the window and inspect the result offline.
2. [Choose a component by what it produces](docs/catalogue.md). Find the indicator, signal, target producer or risk manager for your task, then use the [usage reference](docs/usage.md) to identify its configuration and reproducibility metadata.
3. [Hand the result to core](docs/architecture.md). Follow a target that fails its mandate to find who retains the plan and who writes it, even when no orders leave the strategy.
4. [Author and exercise a variant](docs/strategy_authoring.md). Change a local configuration, run the wrapper that actually consumes it and identify the resulting run before moving into controlled research comparisons.

For engine lifecycle and persistence, use the [`trader` documentation](../trader/README.md). For implementation
catalogue search and candidate admission exposed to agents, use [`trader_research`](../trader_research/README.md) and
[`trader_mcp`](../trader_mcp/README.md).

For overlapping ideas, `trader_standard.strategies.TargetRebalanceStrategy` converts a supplied target book into net
security trades against actual holdings. See the [target tutorial](docs/tutorial.md#combine-overlapping-ideas-in-one-account).


The supplied-target adapter accepts an optional paired `mandate` and `exposure_provider`. It retains the requested book, the policy decision and the full assessment. An explicitly selected per-name cap may yield a permitted book after a whole-account recheck. See [usage](docs/usage.md#supplied-mandate-checks).


Maintained cash/passive target producers support [charged baseline comparisons](docs/usage.md#cash-and-passive-target-producers)
through the same strategy/risk/account path as supplied research targets.

Scalar signals use `Signal.evaluate(bars) -> SignalEvaluation` from `trader.signals`. The returned `.value` and
`.observations` share one calculation; see the [maintained signal tutorial](../trader_standard/docs/tutorial.md#evaluate-a-signal-once).
