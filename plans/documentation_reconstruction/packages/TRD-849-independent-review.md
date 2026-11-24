# Independent review of maintained strategies

The integration reviewer read the front page, four chapter routes and offline composition notebook on 24 November 2026. The initial candidate was `f463c9f`. The complete accepted candidate is `ea7a283`. The original text is recoverable from `3fb9a01`. The [coverage manifest](TRD-849-coverage.json) identifies the seven source files and their section boundaries.

| Chapter | What the reader can work out on the final candidate | Decision |
| --- | --- | --- |
| Carry one signal into a decision | Four latest-first closes of 12, 10, 10 and 11 yield a two-bar average of 11 and a three-bar average of 32/3. The preceding short average was below the long one. I can predict the positive crossover, read its actual returned value from the doctest, and follow that value into a flat account's entry policy. The notebook then explains why its independently constructed factory uses different signals. | Pass |
| Choose a component by what it produces | From the catalogue a reader can choose an indicator for a price statistic, a signal for its interpretation or a target producer for desired holdings. Usage then supplies the identity, declared inputs and policy metadata needed to reproduce the selection. Cash and passive targets sit with the target producers; typed observations sit with signal evaluation. | Pass after the replay-feature handoff was reconciled with chapter 3. |
| Hand the result to core | A desired quantity can yield a persisted plan and zero orders. The maintained adapter transfers a plan once; the core host validates the output, then downstream risk and account rules govern orders. Entering at the prediction subsection now exposes the actual binding and provider at the bounded input clock. I can find the implementation and its retained-data qualification from the same passage. | Pass after correction. |
| Author and exercise a variant | A local YAML change raises the target from one share to two. The twelve-bar fixture still yields eleven cycles and no fills. The exported run ID and target show which variant executed. The adjacent injected wrapper shows that changing a Python instance affects only the invoking wrapper. The reader reaches canonical registration, comparison and their extra prerequisites after completing the local task. | Pass on revised ordering. |

### Returns, preservation and fidelity

1. On `f463c9f`, a local author was sent past canonical research admission and comparison before reaching the promised injection example. On `3f869aa`, the local result leads directly to the injected wrapper. Controlled Research is a distinct continuation. I checked the rendered section order and the three historical numbered fragments.
2. The initial rearrangement sent the reader to nearly identical architecture and usage paragraphs and lost the original names of the concrete host and provider. The final architecture identifies `RuntimePredictionBinding.build_strategy_inputs` and `BarFeatureProvider`. I verified the functions in `src/trader/predictions/runtime.py` and `src/trader_standard/predictions/features.py`. Usage now supplies a selection question and links to the causal explanation. The bounded context, requested decision instant, completed bars, no event-store callback and limit of the synthetic evidence survive.

The reviewer compared the seven paths against the stored baseline and verified the candidate hashes, including the notebook. Moved explanations, the retained contract and the qualified replay check were compared with the old tutorial. The concrete host method recovered in the second return is an example of a loss that passing links and doctests alone would have missed. `TargetRebalanceStrategy.evaluate`, `consume_rebalance_plan` and core's `StrategyHost._evaluate` confirm the transfer and admission boundary. The [author record](TRD-849.md) includes the actual local variant execution against a disposable PostgreSQL fixture.

- `python -m pytest -q -o addopts= tests/trader_standard tests/trader/portfolio/test_portfolio_mandate.py tests/cross_package/documentation/test_tutorial_notebooks.py` passed 284 tests.
- `python -m pytest -q -o addopts= tests/trader/predictions/test_predictions.py tests/trader/predictions/test_feature_clock.py tests/cross_package/documentation/test_source_excerpts.py` passed all 26 on the corrected account.
- Strict MkDocs output contained all three legacy wrapper and research fragments. The integration crawl resolved 220 local article-body links and anchors across both mounted manual routes.

### Rubric

Scores follow chapters 1–4 in order. The references in each row identify the passages that determined the grades.

| Dimension | Grades | Evidence |
| --- | --- | --- |
| Expository coherence | 4 / 3 / 4 / 4 | The crossover, output-led catalogue, plan/host example and two-share replay each follow one question to an answer. |
| Conceptual sequencing | 4 / 3 / 4 / 4 | Bars precede the policy; component type precedes metadata; plan precedes admission; both local mechanisms precede Research. |
| Explanatory purpose | 4 / 3 / 4 / 4 | The worked value, lookup categories, stored plan and exported variant support separate reader decisions. |
| Logical continuity | 4 / 3 / 4 / 4 | Each handoff carries a named value or identity into the next operation. The fixed wrapper link finishes the local sequence. |
| Motivational grounding | 4 / 3 / 4 / 4 | The arithmetic explains the signal, the consumer explains the choice, and the empty trade output motivates reading the run. |
| Abstraction discipline | 4 / 3 / 4 / 3 | Doctest and notebook expose a single calculation; the host/provider excerpt and real wrapper resolve the two implementation boundaries. |
| Context independence | 4 / 3 / 3 / 3 | The first task is offline. Direct entries name the replay lesson, database prerequisites and extra research identities. |
| Terminological precision | 4 / 4 / 4 / 4 | Indicator, signal, desired target, submitted order and fill remain distinct. The concrete feature method and provider are restored. |
| Epistemic precision | 4 / 3 / 4 / 4 | A positive entry is separate from an order, a persisted rejection from a fill, and a local run from governed research. |
| Information preservation | 3 / 3 / 3 / 3 | File/section comparison plus the second return retained concrete names, timing assumptions, public examples and qualification limits. |
| Estate coherence | 4 / 3 / 4 / 4 | Maintained implementations, core host and research admission link to their canonical responsibilities. |
| Navigability | 4 / 4 / 4 / 4 | Catalogue groups by output, duplicated feature exposition is consolidated, and both direct and historical authoring links resolve. |

**Phase V decision.** All four chapters and the complete maintained-strategies manual pass at `ea7a283`. Neither the direct tests nor the example replay establish strategy profitability.

### Register reconciliation and final decision

The acceptance check against F-831-002 exposed an omission in my earlier reading of the late allocation example. At `ea7a283` the reader still encountered a second policy and an infeasibility result before learning why a score of 0.2 produced a weight of 0.4. Chapter 1 returned to the author. On `5bd6854` the first doctest ends at equal weights of 0.4, 0 and 0.4 with cash of 0.2. The intervening prose explains the signed 60/40 combination, two positive scores, half allocations, 40% cap and retained cash. Only then does the second independently runnable block introduce proportional sizing. The reader can answer the original question without anticipating either later policy. Both example blocks passed (25 and 13 examples), and 33 score/allocation tests passed. The other chapter sources match `ea7a283`. I re-read the chapter and the handoff, confirmed the original finding's acceptance condition and retain its rubric grades on this revision.

**Final Phase V decision.** All four chapters and the complete manual pass at `5bd6854`. The earlier decisions remain evidence of the successive returns, including the omission found during register reconciliation.
