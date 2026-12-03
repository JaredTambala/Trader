# Research

A quantitative researcher who tests four signals on the same equity history has four opportunities to find an attractive result. Which signal deserves another test? Answering that question requires the complete candidate family, the measurements for each member and the rule used to compare them. `trader_research` owns the Python services that turn those inputs into inspectable evidence. The same package can carry a hypothesis forward to a validated strategy specification, a historical replay and a recorded human decision.

## Core concepts

A **candidate family** sets the denominator for a comparison. Suppose the candidates have raw p-values of 0.01, 0.04, 0.03 and 0.20 for a rank information coefficient, a measure of association between signal rankings and subsequent returns. At a nominal threshold of 0.05, three would pass when judged individually. Apply the approved Benjamini–Hochberg method to the four declared candidates at a false discovery rate of 0.05. Their adjusted values, in the original order, are 0.04, about 0.0533, about 0.0533 and 0.20. Only the first clears the family-level threshold. The researcher now has a reason to test that candidate on fresh observations. Profit after costs remains a separate question.

The family and the method determine what that result means. Dropping a weak candidate changes the calculation. A duplicate candidate ID makes the supplied measurement ambiguous. The multiple-testing report retains the family and identifies blockers so a reader can distinguish a negative result from an invalid comparison.

Data evidence answers a different question. An inventory records which observations exist for a requested scope. A quality report examines whether those observations are suitable for the intended measurement. Coverage alone can hide a duplicate timestamp. A retained research snapshot binds the exact inventory and quality pair, so a later comparison can identify the observations on which the researcher relied.

When defining a signal, the first question is whether the code computes the quantity you selected. Suppose you measure where the closing price sits between the day’s low and high. A close of 102 in a range from 96 to 104 puts it three quarters of the way up. If the score maps that range onto −1 to +1, the expected score is 0.5. Research freezes both numbers before Engineering writes code. In Signal Research you can inspect the expected outputs, the candidate’s actual outputs and cases where a missing price or a late observation prevents a result. Whether that score helps predict later returns is a separate research question.

## Architecture

The Python entry points are organised around the evidence they produce. `data` reads the event store and can retain a snapshot. `knowledge` retrieves supporting source material. `methodology` applies the chosen methods to supplied observations or metrics. Its multiple-testing service takes an artifact directory and an approved-card reader, so this calculation can run on a local matrix without a broker, market-data download or database.

`experiments` connects a research design to executable implementations. A frozen study protocol records the choices and admitted code identities before data acquisition. A backtest specification binds strategy, risk, data and assumptions. After validation, Research resolves the passed specification and asks the core Trader engine to replay it. The engine owns order handling, fills, cash and positions. Research publishes the canonical backtest result after confirming completion. A returned research artifact reference identifies the record a reviewer can retrieve later.

## Functions

Use `data_summarize_quality` alongside `get_data_inventory` to examine the observation window. Use `create_data_research_snapshot` when another step needs to cite the pair. For a signal question, `math_run_signal_diagnostics` takes observations, forward-return labels, the family and method contracts. Once candidate measurements exist, `math_run_multiple_testing_report` accepts the family manifest, metric matrix, method contract and threshold. Read the report's blockers and the accepted candidate IDs before selecting a follow-up.

For a trading comparison, `validate_backtest_specification` produces the validation record required by `run_backtest_specification`. Retrieve the canonical record with `get_backtest_results`. Before interpreting a ranking from `compare_backtest_results`, check that differences in dates, sizing or costs can support the comparison you intended.

`qualify_evidence_join` checks the identities linking a proposal, execution, review and decision. `create_next_research_decision` validates the submitted evidence and records a human-owned decision revision. This preserves the reasoning behind advancing, revising or stopping a line of research.

[Research API reference](api.md)
