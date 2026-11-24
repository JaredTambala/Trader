# Core platform manual independent review

## First reading

On 24 November 2026 the independent reviewer `manual_agents_mcp` read the six advertised routes from the package README at `cb6433a`. The reader knows Python, can inspect a local database and can distinguish a venue from a simulator. The first questions below came from the public manual before the preservation and implementation comparison.

| Chapter | Reader outcome |
| --- | --- |
| 1. Replay | The configuration and wrapper pick the DEMO fixture and construct the real strategy/risk pair. Twelve one-minute bars produce eleven eligible decision times. A successful run and a header-only trades file call for inspection of signal and target rows under that run’s ID. Eight warmup rows lack a signal; the non-null primary EMA values accompany three zero targets. |
| 2. Decision cycle | A bar's timestamp alone cannot place it in a strategy’s inputs. The host advances to the decision clock, assembles available observations for the declared scope, collects the complete proposal, applies risk and rechecks control before submission. A required computation failure cannot authorize the yielded prefix. The atlas distinguishes this from waiting for complete aligned multi-symbol input. |
| 3. Account | In the funded example a 700 commitment leaves cash 1,000 and spendable cash 300. A confirmed fill of 200 leaves cash 800, reserve 500 and spendable 300 before fees. The gross price benchmark, fill-derived account curve and notebook’s three supplied values answer different questions. The notebook’s arithmetic yields 1% maximum drawdown and 2% total return. Original qualification of the remaining reserve required correction (R1 below). |
| 4. Evidence | Start with the run, then the cycle and the signal, risk, order and fill facts that actually exist. A queued group or ticket establishes admission to the writer. A commit receipt establishes a durable prefix identified by stream, sequence and digest. The receipt and Console publication have different authorities. |
| 5. Recovery | A stopped paper cycle can leave external obligations. Start from committed state, inspect the broker account and order evidence, and reconcile the configured universe before choosing repair. An open-order-list omission or quiet log is insufficient to assume cancellation. The deep link for the external account check implied an unrelated replay step (R2 below). |
| 6. Extension | Choose the public host, implement a typed strategy evaluation, return an ordered proposal and check it through the host. The local external strategy example submits one AAPL buy through risk to the no-op broker; zero broker responses distinguish actual submission from a fill. The long testing reference distinguishes local checks, retained indicative campaigns and still-deferred exhaustive release claims. |

**Returned at the first candidate.** R1 (major fidelity, chapter 3): the opening of Broker and portfolio said only a confirmed cancellation could release the remaining 500. Terminal expiry or rejection also releases unfilled capacity. R2 (structural, chapter 5): the only Startup Path subheading was numbered step 4 after a distinct seven-step replay path. A reader entering at the recovery link could infer missing paper prerequisites. Scope the example, name the relevant terminal outcomes, remove the misleading step number and preserve the historical anchor.

## Independent preservation and implementation

The reviewer independently reconstructed the sorted 23-path content-hash map. It matched the initial digest `fd741dff65c19e1c51447f173acfa84bafeba327655f20619d53d975241d482c` and the replacement digest `56163dac8dec2d6e68df72e1eb337d253b3282c822de4b95e8d5ccf44549a270` for Git revision `97f2c1e5b00d89a25cec3e9f78b5c76b00169a71`. All published source files, the notebook, external example, its configuration and test are included. The [section manifest](TRD-847-coverage.json) recovers individual paths and pre/post locators against baseline `5854d42`.

The counts below compare complete baseline Markdown paragraphs with the corrected text after whitespace normalization. They supplement the semantic check of the exceptions. The notebook, example and configuration were checked separately.

| Chapter | Exact-text paragraphs | Comparison and independent fidelity checks |
| --- | --- | --- |
| Replay | 111/121 | The tutorial is byte-identical to the human-approved pilot. The front page and configuration replace the feature list and setup opening with the actual fixture, host boundaries and routed references. Ran the normal loader and replay wrapper and reopened the selected run separately. |
| Cycle | 518/547 | Compared the old component lists, strategy and risk surfaces, broker identity and replay/publication qualifiers with the new guided host sequence. The scoped portfolio and aligned-universe regressions check complete proposal handling and input visibility; the forecast observation alone provides no order or fill evidence. |
| Account | 275/290 | Compared the broker, accounting, backtest and metrics introductions/continuations with the retained fee, financing, mandate, matched-baseline, predeclared liquidation and conditional short references. `portfolio/reservations/models.py`, `state.py` and `risk/history/models.py` confirm terminal status, remaining quantity and active-book release. At the replacement freeze the example distinguishes release, actual further fills and unresolved outcomes. The offline notebook uses supplied values rather than running an account. |
| Evidence | 281/301 | The identity/relationship changes now route an incomplete result through the decision and available evidence instead of presupposing an order. The ledger table and writer wait contract distinguish accepted group from atomic commit, include the digest/sequence check and preserve the separate publisher. The same-run SQL above exercised the absent-order case. |
| Recovery | 295/306 | Checked open-order, halt, local repair and remote reconciliation qualifications against runtime, broker recovery and operations; the changed article preserves the old explicit fragment and adds the unnumbered canonical destination. Runtime restart, cancellation and final publication retain distinct guards. |
| Extension | 333/334 | The old ownership and testing obligations remain. Usage now exercises the actual cycle. The checked-in example, exact config and subprocess test show a validated submitted order with no broker response. Source and prediction-clock tests keep the host boundary separate from feature computation and downstream order admission. |

**Verification.** Provisioned a uniquely owned local PostgreSQL fixture using the checked-in development helper and packaged PostgreSQL 14 binaries. Ran `uv run python examples/load_sample_market_data.py` and `uv run python examples/run_reproducible_backtest.py --output-dir <temporary-output>`. Read the run ID from its result JSON and independently queried that same run in PostgreSQL. The result was success, 11 cycles, 3 non-null signals, 3 explicit zero targets and 0 orders. Its trades CSV contained only the header. Both commands succeeded and the owned fixture stopped successfully. This exercised the tutorial's actual loader, wrapper and data with local fixture provisioning in place of Docker Compose.

The following independent suite gave **76 passed**, with one upstream deprecation warning:

```text
uv run pytest tests/trader/portfolio/test_reservations.py tests/trader/portfolio/test_portfolio_mandate.py tests/trader/runtime/test_order_recovery.py tests/trader/cycle/test_external_strategy_demo.py tests/trader/predictions/test_feature_clock.py tests/trader/backtest/test_backtest.py::test_universe_backtest_runs_once_only_at_complete_aligned_timestamps tests/cross_package/documentation/test_tutorial_notebooks.py tests/cross_package/documentation/test_source_excerpts.py -q -o addopts= --basetemp=/tmp/trd847-independent-checks
```

The publication check resolved 688 article links in the 19 rendered core pages, with both old and new recovery fragments present once. The Python-host, funding, ordered evidence and paper-recovery seams are readable from checkout and from their publication routes. No external broker call or production inference was needed to assess the manual.

## Rubric and decision

Scores follow the six chapters in order. For the first candidate, chapter 3 epistemic precision and chapter 5 navigability scored 2 under R1 and R2 respectively.

| Dimension | Chapter scores | Passage or reader evidence |
| --- | --- | --- |
| Expository coherence | 4 / 4 / 4 / 3 / 3 / 3 | Replay through readback, one decision before any broker call, worked commitment through valuation, committed cycle, operator recovery, and injected extension. |
| Conceptual sequencing | 4 / 4 / 3 / 3 / 3 / 3 | All six introduce input/configuration, observation cutoff, reserved capacity, run/cycle key, persisted state or host signature before requiring it. |
| Explanatory purpose | 4 / 3 / 4 / 3 / 3 / 3 | Explain empty trades, admission, spendable cash, durable evidence, next safe operator action, and verifiable extension output. |
| Logical continuity | 4 / 4 / 3 / 3 / 3 / 3 | The sample SQL completes its forecast; provider timestamps lead to risk; fills feed account; tickets become receipts; remote reconciliation precedes repair; example output maps to test. |
| Motivational grounding | 4 / 3 / 4 / 3 / 4 / 3 | Empty exports, missing aligned bar, unchanged spendable cash, empty fill stream, unanswered broker request and no-op broker motivate distinct checks. |
| Abstraction discipline | 4 / 4 / 3 / 3 / 3 / 3 | Actual wrapper, host ordering, account quantities, committed-prefix schema, paper-service procedure and external Python implementation each anchor the higher-level narrative. |
| Context independence | 4 / 3 / 3 / 3 / 3 / 3 | Named local fixture, phase-ordered atlas, explicit no-fee assumption, key vocabulary, local and remote evidence, and the entrypoint and setup in Usage. |
| Terminological precision | 4 / 3 / 4 / 4 / 3 / 3 | Cycle, admitted proposal, fill versus release, ticket versus receipt, uncertain order versus confirmed cancellation, no-op submission versus execution. |
| Epistemic precision | 4 / 4 / 3 / 4 / 4 / 3 | Fresh run result, complete proposal guard, corrected terminal branches, confirmed commit, remote evidence requirement, scripted demo and qualified historical scope. |
| Information preservation | 4 / 3 / 3 / 3 / 3 / 3 | Accepted tutorial bytes, archived contract/coverage map, notebook assumptions, stored identity and release constraints, old recovery anchor, script and test all verified. |
| Estate coherence | 3 / 4 / 3 / 3 / 3 / 3 | Distinct maintained strategy, host authority, benchmark ownership, Console publisher, broker truth and external implementation owners. |
| Navigability | 4 / 3 / 3 / 3 / 3 / 3 | Six README routes, atlas, worked arithmetic, schema deep link, corrected paper-recovery heading and source-to-test extension link. |

**Phase V pass, 24 November 2026.** The reviewer re-read the corrected chapters and affected neighbours at `97f2c1e5b00d89a25cec3e9f78b5c76b00169a71`. R1 and R2 are resolved. The six chapters and whole-manual route pass, with lowest applicable grade 3. This decision applies to the recorded core candidate. The estate-wide integration decision remains separate.
