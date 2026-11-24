# Independent reading of the published entry and first two tasks

The independent reviewer read the published site at `3a9dd6b` on 24 November 2026, returned the replay prerequisite row, and reread the revised hub and its destinations at **`6b3d718833c4a7b897e0c495c53d00d9f59c8873`**. The comparison baseline is `a33c8c9`. The reviewer had the approved tasks, prior programme decisions and a general description of the pilot. They had no authorship role in this change and read the published chapters before consulting the revision comparison, source or detailed verification results. This was a reading by an agent acting as a first-time developer. Human acceptance of the original Python pilot remains the calibration reference.

## Expository reading before comparison

| Reader chapter | What the reader could explain or do, including the end of the task |
| --- | --- |
| Understand Trader | Starting at the site root, I could follow the close of a bar into a strategy proposal, risk checks, simulated or paper execution and the event store. A quiet run can leave evidence of a decision. A run ID opens that execution. Research supplies the inputs and evidence needed to compare it with another. Python, the browser and a role-scoped research agent have different routes into the system. The link following the diagram invites a concrete first task. |
| Choose a first result | Getting Started gave me two independent outcomes and a destination for each. On my first reading its Python row led me to expect a host PostgreSQL database and client. The tutorial actually starts a container and uses its client. The chooser also omitted the shell prerequisite. I returned this passage before grading the corrected text. At the revised URL the row explicitly calls for Docker with Compose and a POSIX shell. I can now choose either lesson from a clean checkout. |
| Verify the Console connection | The dedicated database and bootstrap precede the API. The second terminal starts the frontend. I can identify the environment, use **Connection** to distinguish API liveness from database readiness, and then interpret the empty **Data** inventory as a successful query. If readiness fails while the API remains available, the page gives me the check to read and the recovery action. The shutdown sequence identifies both foreground processes and keeps the database volume. The direct-entry lesson gives its own setup. |
| Run and inspect the Python replay | The lesson declares its inputs, then asks me to reopen a specific run. Twelve source bars produce eleven decision cycles. The empty fills export alone cannot explain why. The SQL keeps the warm-up cycles visible, shows the three later signals and zero proposed quantities, then counts stored orders. Together these observations let me explain the empty export and distinguish success from missing evidence. |
| Follow a submission to durable evidence | The system architecture starts with an ordinary read and an ordinary backtest. I can identify the saved definition, the accepted execution ID, the separately started worker and the later producer run. The managed research walkthrough distinguishes the worker admitting code from the worker executing an approved request. A client can submit and read status. The executing worker claims and renews its lease and must still own it to finish. After an uncertain response I can reopen the same job and compare attempt, digest, producer and artifact references before deciding about retry. The direct API tutorial explains what to inspect while an accepted command still has no visible result. |
| Follow a completed bar into a strategy | I can distinguish the bar's label from the time the interval is complete. At the decision cutoff the host materializes only the available rows, then the strategy evaluates the resulting bounded context. A request for a longer window cannot expose a future row. The next question is what the returned proposal means for risk, orders and durable evidence. Qualification vocabulary appears later when the reader needs to interpret the strength of that evidence. |

## Preservation and fidelity after the first reading

| Surface compared with the baseline | Disposition and evidence inspected |
| --- | --- |
| Entry, diagram and contributor access | The old opening combined a short vocabulary list with destinations. The new prose introduces the terms at the first bar, run and research decision. The two first tasks live under Getting Started. Strategy authoring, research examples, environment setup, capability state and package ownership remain accessible from the hub, the contributor index or their subject owners. The diagram distinguishes API admission, worker claim, core execution and evidence reads. The root README directs a developer to the public entry. The site root and the existing Start Here address both render the technical introduction. The separate documentation index still presents publication, quality and package conventions. Source includes mount the same canonical prose at the public addresses. The changed quality and architecture governance links point to the contributor content. |
| Tutorials and runbook | The accepted Python lesson, its SQL and its runnable fixture have the same committed content as the baseline. Both its published package paths render the lesson. The new Console tutorial uses the dedicated demo on port 55432, explains the locked frontend versions and refers port overrides and recovery exercises to the demo owner. The revised demo instructions use the Console dependency extra and the current fixture schema version. The hub and published navigation provide a route to each tutorial without requiring completion of the other. Prior findings F-837-002 and F-837-004 retain their frontend manual decisions. F-837-003 and F-837-008 retain their API manual decisions. The new route leads to the live Connection screen and the API recovery handoff. |
| Managed operations and architecture | The existing workflow sections on code admission, MCP authority, agents, paper recovery, host differences, evidence readback and qualification remain. The command write and separate poller now appear beside the read path. Ordinary Console commands use the execution table and reference the saved revision. Formal studies admit a ResearchJob against pinned inputs. The workers in `src/trader_console_api/worker.py` claim separately through their respective stores. The research worker derives the producer ID from job ID and request digest, heartbeats with its worker and lease IDs, and rejects an unconfirmed terminal write. Its recorded outcome carries artifacts, warnings and blockers. The two branches and uncertainty rule resolve F-837-005 and F-837-006 within the documented workflows. |
| Concepts and evidence | The data-source table, live and replay distinctions, E1–E8 examples, E9 qualification, ownership, and failure limits survive. Their new order puts the strategy question immediately after availability. In `src/trader/strategies/decision.py`, context construction and restricted reads reject out-of-bound requests and exclude bars beyond the cutoff. In `src/trader/strategies/host.py`, context materialization precedes `self._strategy.evaluate(context)` and output validation. This resolves F-837-009. The pilot supplies a concrete run in which the distinction changes the observable cycle count. |

The reviewer inspected rendered root, Start Here, contributor index, hub, Console, both mounted Python tutorial URLs, concepts, system architecture and managed research workflow. The corrected published hub names the shell and container. The independent focused run used the candidate source tree and the project environment. Its 45 tests passed with one dependency deprecation warning.

```text
python -m pytest -q -o addopts= tests/trader_console_api/services/test_research_job_worker.py tests/trader_console_api/services/test_backtest_worker.py tests/trader_console_api/services/test_backtest_worker_admission.py tests/cross_package/documentation/test_information_architecture.py tests/trader/predictions/test_feature_clock.py tests/cross_package/documentation/test_source_excerpts.py
```

The delivery team's broader documentation run recorded 62 passes. The team also exercised the actual browser demo and PostgreSQL replay. Those live executions are separate verification evidence from the independent reading and focused run.

## Rubric and decision

Scores use the permanent 0–4 scale. Columns follow the six reader chapters above. Each entry refers to the concrete reading and source comparison in the corresponding chapter row.

| Dimension | Ecosystem | Choose | Console | Replay | Submission | Bar |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Expository coherence | 3 | 3 | 3 | 4 | 3 | 3 |
| Conceptual sequencing | 3 | 3 | 3 | 4 | 3 | 4 |
| Explanatory purpose | 3 | 3 | 4 | 4 | 3 | 3 |
| Logical continuity | 3 | 3 | 3 | 4 | 3 | 4 |
| Motivational grounding | 3 | 3 | 4 | 4 | 3 | 3 |
| Abstraction discipline | 3 | 3 | 3 | 3 | 3 | 3 |
| Context independence | 3 | 3 | 3 | 3 | 3 | 3 |
| Terminological precision | 3 | 3 | 3 | 3 | 3 | 3 |
| Epistemic precision | 3 | 3 | 4 | 4 | 3 | 3 |
| Information preservation | 3 | 3 | 3 | 3 | 3 | 3 |
| Estate coherence | 3 | 3 | 3 | 3 | 3 | 3 |
| Navigability | 3 | 3 | 3 | 3 | 3 | 3 |

**Accept all six reader chapters and the shared entry package at `6b3d718`.** The initial 2 for context independence in the chooser was resolved by the corrected prerequisite row and the published reread. This editorial decision covers the published first journeys and shared handoffs named above. Full-estate reading and separate research-guidance changes retain their own work packages.
