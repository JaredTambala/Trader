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

1. **Establish context.** Open **Connection** to identify the environment, principal and database readiness. A live process can still have an unavailable database. A ready environment can legitimately have no datasets. If you open a saved link to Signal research or Capital allocation, choose **Sign in** there. The Console opens the same conversation, version and view after sign-in.
2. **Fix the sample.** In **Data**, qualify the intended equity capture and reopen the resulting saved scope. If qualification fails, inspect its command and blockers. Shrinking the chart window does not repair the submitted scope.
3. **Describe the test.** In **Experiments**, create or reopen the question. Choose the saved scope and inputs in run setup, inspect preflight, then save the definition revision. A successful preflight says that the proposed inputs pass those checks. It says nothing yet about performance.
4. **Follow the request into evidence.** Submit the revision, retain its execution identity and reopen **Execution details**. Compare the reported command state with the actual run identity. A warning about final experiment membership can coexist with an available producer result.
5. **Interpret the account.** **Review execution** leads to performance, exposure, costs, warnings, charts, fills and risk evidence. Compare compatible runs. A completed cash account can have no fills and a valid zero result. A missing performance field needs its recorded reason. Save an observation on the exact experiment execution as a record of your interpretation.

To revisit a rule you have already adopted, open **Library**, select the adopted version, then choose **Open in Signal research** or **Open in Capital allocation**. The workspace reopens the version alongside the conversation in which Engineering or Trader’s saved-candidate checker returned its checked implementation. Refreshing keeps both in view. If the saved evidence does not identify one accessible conversation, you can still inspect the adoption and its check. Sending a message there starts a new conversation.

### Try a different signal calculation

Open **Research review** to see how Trader calls the signal. A sector ranking receives
completed session data and returns a score for each instrument. Daily EMA distance
receives observations that the caller must already know, including yesterday’s EMA.
Its calculation check cannot establish how a strategy obtains that history. If a saved
version names the wrong interface, the review keeps your adoption and explains why
managed execution needs a newly checked revision.

After you authorize Engineering, the status under the tabs follows your request in either view.
**Engineering queued** means the worker has yet to start. During the run, the latest agent activity
appears here. **Engineering checks passed** means a checked implementation is available for review.
If the request fails before a check, expand **Agent report** when available. Choose **Retry Engineering**
to use the saved permission again. Reopening the investigation does not start another run.

When a check fails, open **Research review** to compare the expected answer with the result.
If the request has stopped and the grant has checks left, choose **Correct and recheck**.
Engineering writes a separate candidate for the same definition. In **Code workspace**, expand
**Implementation and test command**. The command follows the latest workspace. Append
`--workspace` and the workspace folder name to compare an earlier submission. You decide
whether to adopt a passing version.

If the model stops after writing a correction, choose **Check saved candidate**. Trader compares the file with Engineering’s recorded write before running the remaining check. If the file is missing or has changed, Trader stops. A local terminal rerun alone does not record an official result.

Select a signal in **Library**, then **Open in Signal research**. For a draft written by Quantitative Methods, return to **Code workspace → Working draft** to open `definition.py`. When the connected editor has an exact checked implementation, **Code workspace** opens `implementation.py` in code-server. **Saved version** opens the file you adopted, even if a more recent check used different code. Explorer shows this definition’s folders. Expand **Implementation and test command** to rerun that attempt in the terminal. **Research review** takes you back to the calculation and worked examples. Without a connected editor or a matching file, you can still review the definition.

If Engineering is authorized and its work awaits adoption, you see **Engineering revision** first. Choose **Working draft** from the version menu to work on your own copy. The two files in Explorer let you ask separate questions about a proposed change.

1. What should the signal return? Save a revised expression in `definition.py`. **Research review** updates the formula and worked examples. For a close of 110 and a previous EMA of 100, reducing the weight on today's close from 30% to 20% changes the expected EMA from 103 to 102.
2. What does the code return? Choose **Run checks**. If the Python still uses 30%, the row shows 103 alongside the expected 102. Update `implementation.py` and check again, or leave the implementation to Engineering. For a historical series, yesterday's EMA must also have been computed with the revised weight.
3. Do you want to keep the change? Give a reason and choose **Save as new revision**. Accept its meaning and authorize Engineering when ready. Engineering starts with your edited Python if you supplied it. The earlier version retains its original decisions.

Switch between **Code workspace** and **Research review** to see the same draft as code or worked examples. Your existing local Console sign-in opens the editor. Saving a file updates the working draft only. Select **Saved version** from the version menu to inspect the adopted rule or choose **Propose a change** in the conversation to ask about another source. Your saved draft remains available. To reload the editor or open it in a separate tab, use **Editor options** (⋯) beside the version menu.

### Revise a definition from a failed check

Open **View formal report** on the Methods reply and inspect the blockers. If a later check exists,
this view still shows the report cited by that reply. Choose **Revise from this report**, describe
the change and select **Send revision request**. The composer identifies the definition and report.
Cancel the revision to return to the ordinary message composer.

Methods receives the selected result, definition and failed check. Opening the report alone starts
no work. A revision request gives no permission to implement the proposal or adopt it.

### Prepare a study from an adopted signal

Open the signal in **Library** or **Signal research** and choose **Next-study handoff**. Bookmark the handoff to reopen the same signal revision and adoption. Its independent report and implementation follow the original human decision even if another implementation is checked or rejected later.

For a signal over six closing prices with a one-session horizon, inspect the observation definitions, timing and agreed calculation. Use **Source check** to return to the cited edition and **Inspect checks and reference cases** to compare saved results with their expectations. **Open adopted implementation** opens the matching investigation file when the Console can identify one verified copy. A missing or ambiguous investigation is shown on the handoff.

The handoff proposes a question about subsequent returns. Select the historical universe, data sample and statistical method for that study. The implementation report records how the code performed on its reference cases.

### Ask about a document

1. In **Signal research**, draft a question such as “Which lookback does the author use for momentum?”
   Use **Add document** to save a PDF in your private Library. You can also choose **Choose from Library**,
   open an edition and select **Use this edition**.
2. Check the selected title and the first twelve characters of its SHA-256 digest. If indexing fails,
   correct the reported problem and select **Retry indexing**. If indexing was interrupted, select **Resume interrupted indexing**. The message stays in the composer.
   Once every selected edition is indexed, choose **Send**. Uploading alone never sends the draft.
3. Select the page beside a verified reading to inspect the exact saved PDF. Close the reader to
   continue drafting a follow-up. An unavailable edition cannot be replaced with a newer one automatically.
4. Ask a follow-up in **Explore books**. Select another edition to compare texts, or remove an edition
   from this question. Removing the last selection restores search across all available sources.
   Removing a selection leaves the saved PDF intact.
5. To ask a separate question, open **Library → Library sources**, choose the saved title and select
   **Ask about this document**. A fresh investigation starts when you send the new question.

### Attach and find a source

From **Library**, choose **Add document**. Select a text-bearing PDF up to 32 MiB and check its title.
The original remains available to your account in the current research scope. The configured embedding
provider receives document text for indexing. Check that this provider is appropriate for the material
before you choose **Upload PDF**. The import check verifies local settings without contacting the provider.

Open **Library sources** to find the edition by title later. Uploading the same bytes again returns the
existing current edition, even under another filename. A saved original can be readable before its text
is searchable. Check for **Indexed** on the current edition and the exact source ID before relying on it.
Saving a document does not submit a question or restrict a conversation to that document.

Open the saved edition’s receipt to check page coverage. If the indexer found no text on a physical PDF page, the receipt lists that page. **Open original PDF** starts at the first such page. Use the reader’s page control to inspect others. Pages with searchable text remain available for research. If extraction coverage is unavailable, the receipt says so and the original still opens.

Open **Source attachments** in the Research dialogue, choose **Attach a PDF**, select a nonempty PDF up to 32 MiB and enter its title. **Upload PDF** opens the receipt. It shows whether the edition is queued, indexing, indexed or failed. An indexed edition shows its source ID and file digest. If indexing fails, read the reason before choosing **Retry indexing**.

In another signed-in session, open **Source attachments** and search by title. Choose a result to inspect its edition. **Replace edition** submits a new PDF against the selected current edition. The previous edition stays available for earlier citations after its replacement is indexed. Use **Source check** on a saved definition to see which passage or researcher choice supports a particular rule.

### Check where a rule came from

Choose **Source check** beside the definition name in **Research review**. The heading identifies
the saved revision, even while you preview a different calculation. Read the interpretation and
inspect each rule. A researcher may have chosen a smoothing rate while Trader proposed how to
turn the result into a score. Neither choice requires a book.

When a draft draws on a book in your library, choose **Open document**. The viewer starts
at the cited PDF page once the book has loaded. Scroll straight through a page break
to follow a derivation. To jump elsewhere, enter a page number and choose **Go**.
**Cited page** returns to the bookmark, which stays with
the revision when you reopen it. The page number counts from the start of the PDF.

Saving your own edit keeps the book under **Research context**. Review the changed
calculation separately. To use a different reading, ask the advisor to find it and
propose a new revision.

**Open passage** means access is limited to the linked passage. **Edition** identifies
the original used. A reading under **Research context** provides background. A citation under an
individual rule records a claim about that rule. Compare it with the passage yourself. An
unavailable original or unverified citation leaves a gap. Choose **Back to sources** to inspect
another document or close the window to return to the same revision and examples.

### Read a price-based calculation

Suppose Research review shows `acf1(p0,p1,p2,p3,p4)` as the raw value and
`raw * simple_return(p4,p5)` as the score. Check the dates first. If p5 is
today's completed close, the estimate ends yesterday.

For closes of 100, 110, 121, 108.9 and 98.01, the four returns are +10%, +10%,
-10% and -10%. Their mean is zero. The three adjacent products sum to 0.01
and the four squares sum to 0.04. The lag-one autocorrelation is 0.25.
Today's close of 96.0498 gives a return of -2% and a score of -0.005.
Positive autocorrelation follows today's direction. Here the score points down.
Negative autocorrelation would point up for the same move. A worked example
checks the calculation. Predictive value needs a separate study.

The [frontend API reference](api.md) covers the browser request functions and the wire operations used by feature clients. The [Console API reference](../trader_console_api/api.md) gives the server contract, including operations outside this browser integration surface.
