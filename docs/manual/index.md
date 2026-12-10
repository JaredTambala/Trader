# Trader as a research ecosystem

Trader is an ecosystem for the discovery, research and exploitation of stock trading strategies. It is built for a quantitative researcher deciding whether an observation about stocks can support a trading decision. A researcher can also begin with a dataset and finish with a chart or an inconclusive observation. The broader product aim includes operating a supported strategy in live markets with real capital. A strategy begins as a conjecture. It earns a place in a portfolio only if the evidence survives scrutiny and the resulting trades are feasible.

Consider a stock that falls sharply late in the day. You suspect that part of the fall tends to reverse. Before writing a strategy, you have several choices to make. Which stocks could you have selected at the time? When was the fall observable? At what price could you first have bought? Which other stocks or periods would make a fair comparison? Each choice changes what your result means.

## From observation to a decision

**Discovery** gives the idea a testable form. Define the eligible stocks, the observations available at the decision time, the proposed signal and an outcome that would count against it. In the reversal example, comparing next-period returns across stocks with and without the fall tests a different claim from showing that one stock later recovered. The research services can retain a dataset identity, a hypothesis, methods and diagnostics so a second researcher can reconstruct the comparison.

**Research** asks whether the signal survives contact with alternatives. Hold the inputs fixed while changing one part of the rule. Reserve observations you did not use to choose the rule. If you screened many variants, account for that selection when interpreting the strongest result. Historical replay then lets you ask a further question. Given the information, prices, costs and risk constraints in your specification, what position could the account actually have held?

**Exploitation** is the work of turning a supported idea into a repeatable trading rule and deciding under what conditions to use it. A forecast must become a position, a position must fit the risk policy, and orders must produce fills before the account has the intended exposure. Trader supports historical execution and Alpaca paper trading. In paper trading the brokerage reports positions and fills, so you can investigate how the account diverged from the backtest. The intended next step is an explicit user decision to commit real capital. Once activated, the strategy would manage its own portfolio at one brokerage and the engine would place individual orders automatically. The researcher retains the choice to adopt, revise or retire it.

PostgreSQL connects these activities. Dataset, validation and run identifiers let you return to the inputs and decisions behind a result. A similar looking equity curve from a later run is a different piece of evidence. The [Getting Started guide](getting-started.md) walks through that distinction with a research question you can test, challenge and reopen yourself.

## How the packages fit together

| When you need to… | Open this manual |
| --- | --- |
| Qualify observations, specify a study, validate an implementation or retrieve its evidence | [Quantitative research (`trader_research`)](packages/trader_research/index.md) |
| Understand what a strategy could observe, which orders filled and how the account changed | [Trading and backtesting (`trader`)](packages/trader/index.md) |
| Compose maintained indicators, signals, strategies or risk controls | [Standard strategies and risk (`trader_standard`)](packages/trader_standard/index.md) |
| Use a registered model to turn features into a prediction the strategy can consume | [Model inference (`trader_mlflow`)](packages/trader_mlflow/index.md) |
| Call research services through a tool interface | [Research tools (`trader_mcp`)](packages/trader_mcp/index.md) |
| Delegate research work to specialists and inspect their evidence and authority | [Research agents (`trader_agents`)](packages/trader_agents/index.md) |
| Inspect work through the browser | [Trader Console](packages/trader_console/index.md) |
| Build a client for the same authorised HTTP operations | [Console API (`trader_console_api`)](packages/trader_console_api/index.md) |

In the intended local code workspace, a researcher can open a blank notebook, import a personal dataset and join it to Trader observations. For example, align an earnings calendar with trading volume and save the plot. A formal hypothesis and a strategy can follow if the pattern warrants investigation.

A researcher can use the Python services directly. The tool and agent packages provide another route to those services, with explicit limits on what each specialist can do. Research agents return inspectable artifacts. Broker operations belong to the trading runtime and its operator.
