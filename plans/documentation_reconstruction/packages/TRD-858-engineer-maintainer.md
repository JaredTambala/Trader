# Independent engineer and maintainer journey decisions

24–25 November 2026. The independent reader followed two of the five [discovery journeys](../authority-map.md#five-reader-journeys) on the strict site built from `44393e871827a33a91b639f7d4a91f45723b84e6`. This is the combined documentation review tree. The first reading used the rendered site, its menus, body links and source passages. The reader then compared the answers with the implementation, the Phase II revision `1bd823f`, and the [human-accepted Python replay](TRD-839.md). The reader had no authorship role in these candidate chapters. These are agent readings, not trials with human contributors.

## Engineer integrating a strategy

**Task.** I have a Python strategy and want to establish what it may observe, what it may return, and where to check the exact types before integrating it.

From the homepage, “a bar into a strategy decision” took me to Concepts. The bar's label can precede its availability. When the host constructs the context at a decision time it bounds the observations by symbol, asset class, timeframe and lookback. The strategy sees the materialised account and bars. Asking for a longer window cannot reveal future prices. The [strategy and risk chapter](../../../src/trader/docs/strategy_and_risk.md) applies that boundary to a replay with a signal and no trade. The strategy can return an observation without an order. An actual proposal still goes through output validation and risk before it can change the account. That distinction tells me whether to look for a missing proposal, a rejected order or a fill.

The chapter's “public signatures” link lands on the four generated exports. I found `Strategy.evaluate(context)`, `StrategyContext.read(request)`, `StrategyOutput` and the host entry points. The output's orders, signals, observations and diagnostics have distinct meanings and limits. Core owns this interface and evaluates the supplied instance. The maintained package provides implementations. The wrapper configures and injects the selected strategy and risk objects. The account and broker remain outside the user's calculation. I could trace this division through [the selector](../../../docs/reference/api/strategies.md), [public exports](../../../src/trader/strategies/__init__.py), [bounded reads](../../../src/trader/strategies/decision.py) and [host evaluation](../../../src/trader/strategies/host.py). The maintained usage reference is separately reachable from the published Reference menu.

**Return the discovery entry.** The [existing Reference index](../../../docs/reference.md) has the exact chooser I needed. Its contract lookup points one way to the generated signature and another to the behavioural explanation. The page is in the search index at `/reference/`. However, opening **Reference** from the homepage exposes the contributor index and generated selectors without offering this chooser. A scan of rendered hyperlinks found no other published page linking to the index. Direct navigation through Concepts works, as does opening the generated API when one already knows the symbol. A first-time engineer cannot follow the named discovery route using the navigation provided. Add a visible route to the existing index, preserve the direct API selectors, then have a new reader start at the homepage and choose the conceptual and signature routes independently.

## Maintainer investigating completion or recovery

**Task.** A replay reports completed computation while durable evidence is in doubt. I need to know what survived and which action is appropriate.

From the published Operations menu, I followed “runtime recovery walkthrough” to the worked seven-share fill. The producer may see that fill in its working position after sequence 12 is accepted. A separate PostgreSQL reader can still be at 11. The shared example carried me through reservation, the writer's queue and the database transaction. `FOR UPDATE` protects the stream watermark while the transaction is open. The in-memory committed prefix advances after the sink returns from commitment. An empty queue can therefore coexist with an in-flight write. The final fill receipt still precedes the later lifecycle barrier, owned-store closure and research artifact publication. I could explain precisely why a computed percentage, a log event or a visible position alone cannot certify a successful run.

The linked [event-store guide](../../../src/trader/docs/event_store.md#ordered-evidence-writer) and [core operations](../../../src/trader/docs/operations.md#evidence-writer-failure-response) identify the state to reopen after a timeout. A late commit can extend the durable prefix. It cannot create a missing research result. The [runtime walkthrough](../../../src/trader/docs/runtime_hot_path_and_reconciliation.md) follows the same ownership boundary through shutdown. The writer owns its connection until it exits. A sticky error or drain timeout prevents a successful completion. This has the same explanatory sequence as the replay pilot: an observation creates the question, a named record resolves it, and the example ends where its evidence ends.

**Return the shared operator instructions.** Two sequences on the [cross-package runbook](../../../docs/operations.md) undo an operator's intended result. Both passages already existed unchanged at the Phase II baseline. They are retained handoffs that the estate reading must address.

| Published location | What happens when the instructions are followed | Required reread |
| --- | --- | --- |
| “Stop, halt, and cancel”, under “To block new trading decisions” | A single shell block sets and immediately clears the global halt. The core runbook requires understanding event-store, broker-account and open-order state before clearance. The shared passage describes the storage mechanism after the commands but never establishes that the operator has resolved the incident. | Given a suspected mismatch, a reader sets the halt and uses a read-only inspection that leaves it set. Only after the cause is understood and clearance is intended should the reader reach the separate clear procedure. Check the final stored state for both cases. |
| “Failure and recovery decision tree”, under “For local order repair” | The block reconciles against broker reality and then performs local clean-start. Reconciliation can adopt an in-scope broker-open order. Clean-start can then close that local record while the order remains open at the broker. A comment about a fresh start does not make these branches independent commands for a reader following the block. | Begin with `report`. A reader repairing divergence chooses `reconcile` and inspects the adopted order. A reader deliberately preparing a fresh start chooses local cleanup as a separate action with its broker limitation explained beforehand. Demonstrate both paths against an open broker order. |

## Independent checks

I tested fourteen visible navigation or article handoffs and their destination fragments. A fifteenth expected handoff, from the site root to the Reference index, was absent. MkDocs search did include that page. The supported strategy and writer contracts were independently exercised on the candidate source.

```text
python -m pytest tests/trader/backtest/test_completed_information.py tests/trader/cycle/test_external_strategy_demo.py tests/trader/predictions/test_feature_clock.py -q -o addopts=
python -m pytest tests/trader/event_store/test_evidence_writer.py tests/trader/event_store/test_evidence_writer_limits.py tests/trader/runtime/test_order_recovery.py tests/trader/operator/test_operator_cli.py tests/trader_research/experiments/test_backtest_completion.py -q -o addopts=
```

The first command passed 18 tests, the second 54. Both emitted the upstream websockets deprecation warning. The engineering checks exercise actual replay chronology and the external strategy example. The recovery checks use real writer logic and controlled collaborators. They do not qualify an external broker or a production database.

To test the disputed command sequences together, I called [the operator CLI handler](../../../run_operator.py) against an in-memory DuckDB event store. Set, status and clear yielded `halted=True`, `True` and `False`. I then used the real recovery functions and the fake paper client from [the recovery tests](../../../tests/trader/runtime/test_order_recovery.py). I supplied one accepted BTC/USD broker order, ran resume reconciliation and then local clean-start. The same client order gained the local rows `accepted / adopted_from_broker` and `canceled / local_clean_start`. The broker still showed the order as accepted and its cancellation list was empty. No external account was used.

## Rubric and decision

| Dimension | Module engineer | Maintainer |
| --- | --- | --- |
| Expository coherence | **3**. The market observation leads to a bounded value, an output and an admission decision. | **2**. The evidence explanation reaches a conclusion. The shared runbook's purported halt procedure ends in the opposite state. |
| Conceptual sequencing | **3**. Availability and the scope of a bar precede the strategy contract. | **2**. Required clearance and cleanup decisions are absent before their commands. |
| Explanatory purpose | **3**. The host chapter explains why a signal can leave the account unchanged. | **2**. The stop and repair blocks each serve two incompatible operator intentions. |
| Logical continuity | **3**. Host validation connects the observation to the correct risk or account owner. | **2**. Neither the change from stopping to clearance nor from repair to fresh-start cleanup has been motivated. |
| Motivational grounding | **3**. An unchanged account gives the engineer a reason to inspect signals and proposals separately. | **3**. The accepted-versus-committed fill explains the need for an independent receipt. |
| Abstraction discipline | **4**. The context, concrete host call and actual generated members meet different parts of the same question. | **3**. The seven-share example stays identifiable in the queue, transaction, receipt and shutdown account. |
| Context independence | **3**. A Python contributor can follow the concept route before learning the class names. | **2**. A novice would need prior operational knowledge to avoid executing both mutations together. |
| Terminological precision | **3**. Signal, proposal, rejection and fill identify distinct objects and owners. | **3**. Ticket, committed prefix, terminal result and publication are explicitly distinguished. |
| Epistemic precision | **4**. The scoped decision read and the host's validation are supported; claims about training data and live promotion remain bounded. | **3**. The completion walkthrough bounds what each record can prove and explicitly treats ambiguous publication as unresolved. |
| Information preservation | **3**. The behavioural manual, source exports and signatures survive. | **3**. Commit, failure and local/broker distinctions remain recoverable in the owning manual and runtime. |
| Estate coherence | **3**. Core owns evaluation and risk; the maintained package supplies implementations and the wrapper selects them. | **2**. The shared runbook conflicts with the conditional actions in the owning package manual. |
| Navigability | **2**. Both end destinations work; the promised Reference chooser has no incoming hyperlink. | **3**. The Operations entry, runtime walkthrough, event store, result and operator chapters all resolve. |

**Decision on `44393e8`.** Return the engineer journey for its missing Reference entry. Return the maintainer journey for the shared runbook's action sequencing. Preserve the strategy-contract and recovery-mechanism teaching during correction. The hyperlink finding F-833-001 and the cross-page exposition finding F-833-002 require independent rereading against a new combined candidate before these two journeys can support closure.
