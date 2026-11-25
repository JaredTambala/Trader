# Getting Started with Trader

Suppose you want to find out whether stocks that have risen recently tend to outperform over the following trading session. What does “recently” mean? You might rank stocks by their returns over 5, 10, 20 or 60 trading sessions. That gives you four plausible signals. It also gives you four chances to come away impressed by chance.

Your first task in Trader is to decide which of those candidates deserves another investigation. You will run a research service, inspect its evidence and make a decision. The four input measurements are synthetic. You can complete the exercise from a checkout with Python 3.12 and `uv`. Get the source by cloning or downloading the [Trader repository](https://github.com/JaredTambala/Trader), then open a terminal at the directory containing `pyproject.toml`. This first exercise needs no market-data credentials, broker account or database.

If you already have a connected Console and want to inspect a saved hypothesis, start with the [Trader Console manual](packages/trader_console/index.md). For a first decision you can reproduce locally, follow the Python exercise below.

## Screen the candidate family

For each lookback, imagine ranking a fixed set of eligible stocks at the close using only prices known by then. The quantity of interest is how well that ranking agrees with their ranking by subsequent return. A rank information coefficient measures that association. A p-value asks how surprising the measurement would be under the null hypothesis. Neither quantity tells you what a share would have cost to buy.

The example supplies four p-values for the same research question and a tutorial method record. Trader’s research service applies the Benjamini–Hochberg correction to the declared family. From the repository root, run the example into a fresh directory and keep the report it identifies.

<!-- verified: integration:local tests/trader_research/methodology/test_first_signal_review_example.py -->
```bash
uv run python -m examples.first_signal_review --output-dir .local/first-signal-review
```

The example prints the passing candidate and the path to a JSON report under `.local/first-signal-review/multiple_testing/`. Open that file. Its `candidate_family_manifest` identifies the supplied inputs and the one-session horizon. Read the four rows together. The adjusted values below are rounded for display.

| Lookback in trading sessions | Supplied p-value | Adjusted p-value | At a 0.05 threshold |
| --- | ---: | ---: | --- |
| 5 | 0.01 | 0.0400 | Advance to an independent test |
| 10 | 0.04 | 0.0533 | Hold back |
| 20 | 0.03 | 0.0533 | Hold back |
| 60 | 0.20 | 0.2000 | Hold back |

If you had looked only at the raw values, you might have taken three candidates forward. Open the saved JSON report and find `candidate_count`, `results` and `accepted_candidate_ids`. The count should be four and the accepted list should contain only `momentum_5d`. In an individual row, `rejected: true` means the method rejected that signal’s null hypothesis. The family-level `accepted_candidate_ids` list names the signal that passed. Keep all four rows together. Someone reviewing only the winner could never tell how many alternatives you tried. The [Research manual](packages/trader_research/index.md) explains the method record, service and evidence behind this decision.

## Decide what to test next

You now have a reason to investigate one lookback. To turn that decision into a study of real stocks, specify the eligible universe as of each date, how corporate actions affect the prices, the first time the ranking is available and a period you held back when choosing the lookback. Record the dataset identity and the comparison you intend to make before inspecting the new returns.

A tradable strategy needs further choices. Will you buy all the highest-ranked stocks or only those above a threshold? How much capital can any one holding use? At which later price can the order fill, and what will turnover cost? Those choices connect the [strategy and risk implementations](packages/trader_standard/index.md) to the [trading and backtesting contracts](packages/trader/index.md). An attractive association can disappear once you price the trades required to capture it.

## Inspect what execution evidence looks like

You can try this part separately if you have Docker and a POSIX shell. This second exercise uses a twelve-bar stock fixture and its own example strategy. It shows how to read execution evidence. The five-session momentum candidate would require its own implementation and an independent stock dataset before you could draw an economic conclusion about it.

Start a disposable PostgreSQL instance bound to your own machine. The commands assume local port 55432 is free. They use the same database settings for the loader and the replay.

<!-- verified: integration:postgres tests/cross_package/workflows/test_sample_data.py tests/trader/backtest/test_backtest.py -->
```bash
docker run --detach --rm --name trader-first-replay --publish 127.0.0.1:55432:5432 --env POSTGRES_DB=research --env POSTGRES_PASSWORD=tutorial pgvector/pgvector:pg16
docker exec trader-first-replay pg_isready -h 127.0.0.1 -U postgres -d research
```

Repeat the readiness check until it says `accepting connections`. From the repository root in the same shell, load the fixture and run the replay. Use a new output directory so the files all belong to this run.

<!-- verified: integration:postgres tests/cross_package/workflows/test_sample_data.py tests/trader/backtest/test_backtest.py -->
```bash
export PG_HOST=127.0.0.1 PG_PORT=55432 PG_DB=research PG_USER=postgres PG_PASSWORD=tutorial
uv run python examples/load_sample_market_data.py
replay_dir=$(mktemp -d)
uv run python examples/run_reproducible_backtest.py --output-dir "$replay_dir"
head -n 2 "$replay_dir/equity_curve.csv"
cat "$replay_dir/trades.csv"
```

The loader reports twelve rows. The replay reports eleven decision cycles and zero trades. A minute bar becomes observable when it closes, and the last close falls after the end of the decision window. The equity file records the account through those cycles. The trades file contains a header and no fills. Open `result.json` in the same directory to find the run identifier, assumptions and warnings. Eleven opportunities to decide with zero fills give you no observed return from holding this strategy’s position.

When you have finished inspecting the result, `docker stop trader-first-replay` removes the disposable container and its database. The exported files remain in the directory printed by the replay.

## Where to go from here

To take an idea further, keep the research decision and the execution evidence together. If your independent result weakens, record why you are revising or dropping the idea. If it survives, the next question is whether the orders, fills, costs and exposure observed in paper trading support its use. A change in data, execution convention or risk policy can justify another review.

The [Trader Console](packages/trader_console/index.md) gives a researcher a browser view of authorised work and its evidence. The [research tool interface](packages/trader_mcp/index.md) and [research agents](packages/trader_agents/index.md) support delegated work when you need it. A [model inference adapter](packages/trader_mlflow/index.md) is available for a strategy whose signal comes from a trained model. Choose the interface that fits your next research question.
