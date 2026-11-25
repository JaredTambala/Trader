# Trader Console

The Console is the browser application a quantitative researcher uses to move from a question about a trading rule to an inspectable experiment. Its screens let you identify a retained equity sample, specify the rule and account assumptions, watch the execution and return to the result. The [Console API](../trader_console_api/index.md) supplies the records displayed by those screens.

## Core concepts

Start with a question that prices could answer. For example, does a positive signal at the close predict enough subsequent return to cover costs? In the hypothesis workspace, record what would count against the idea, the intended sample and the evidence you would need. Saving the brief gives that formulation a revision you can reopen after seeing the results.

Then specify the comparison. If two runs use different samples or starting accounts, a difference in return cannot be attributed to the rule alone. In **Data**, a chart helps you explore a sample. **Check and save dataset** takes an explicit capture, symbol set, timeframe and time window. Zooming the chart has no effect on that selection. When several retained captures fit, choose the intended source. Reopen the saved scope and inspect its counts, dates and limitations.

Strategy candidates give that hypothesis a concrete implementation. In the component library, open the exact version of a rule to inspect its definition and check evidence. In the candidate workspace, compare the admitted implementations against the selected data scope. Saving a candidate preserves the accepted choices. A protocol proposal takes those choices through human review. Approval records a decision about the proposed test. Starting the approved execution is a separate action.

A **named experiment** is the workspace for a question and its executions. It can be empty. **Use in experiment** carries the saved scope into run setup. Record the strategy and risk profiles, their parameters, starting positions, capital and costs before preflight. Capturing the definition revision is what makes a later change interpretable.

A **run** is a producer result. A **command** asks for work and can fail before any result exists. When the execution pane shows a failure without a producer run, it identifies the failed request, its definition and what the worker observed. A blank return in that state has no financial interpretation.

## Architecture

The frontend runs separately from the API. A feature screen calls a typed client using the browser's own origin. Next.js proxies declared API and health paths to the configured HTTP service. The checked OpenAPI contract supplies the client types. This keeps database credentials and worker execution out of the browser.

Consider a researcher who closes the tab after submission. A component's pending state disappears. The API's execution record survives. Reopening the named experiment lists the command, and **Execution details** polls its identity. When the command has a producer run, **Review execution** opens the result bound to that identity. If an interrupted producer requires reconciliation, the existing command is the place to investigate before submitting another request.

The same distinction matters during comparison. The server determines which selected runs belong to the experiment and which evidence is eligible. The browser presents the returned evidence, exclusions and per-run errors. A missing projection on one run should remain visible beside the other run's result.

## Functions

1. **Establish context.** Open **Connection** to identify the environment, principal and database readiness. A live process can still have an unavailable database. A ready environment can legitimately have no datasets. Sign in when an operation requires an owner.
2. **Fix the sample.** In **Data**, qualify the intended equity capture and reopen the resulting saved scope. If qualification fails, inspect its command and blockers. Shrinking the chart window does not repair the submitted scope.
3. **Describe the test.** In **Experiments**, create or reopen the question. Choose the saved scope and inputs in run setup, inspect preflight, then save the definition revision. A successful preflight says that the proposed inputs pass those checks. It says nothing yet about performance.
4. **Follow the request into evidence.** Submit the revision, retain its execution identity and reopen **Execution details**. Compare the reported command state with the actual run identity. A warning about final experiment membership can coexist with an available producer result.
5. **Interpret the account.** **Review execution** leads to performance, exposure, costs, warnings, charts, fills and risk evidence. Compare compatible runs. A completed cash account can have no fills and a valid zero result. A missing performance field needs its recorded reason. Save an observation on the exact experiment execution as a record of your interpretation.

The [frontend API reference](api.md) covers the browser request functions and the wire operations used by feature clients. The [Console API reference](../trader_console_api/api.md) gives the server contract, including operations outside this browser integration surface.
