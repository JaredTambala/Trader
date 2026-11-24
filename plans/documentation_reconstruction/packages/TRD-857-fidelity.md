# Independent preservation and fidelity review of product status

On 24 November 2026 an agent with no authorship role compared the two published chapters at `b3a7e9b49ea8d589a3750ab6ef4e7a790ea12cd6` with the committed baseline `ef129b417fbd94277641c51f4b3b4d8e9056045d`. The comparison used the isolated checkout. The [work package](TRD-857.md) identifies the independently owned feature edits in the shared checkout. The first-time reader recorded the separate [expository decision](TRD-857-independent-review.md).

## What survived the move

| Baseline scope | Candidate disposition and evidence |
| --- | --- |
| Capability status entry | All six original destinations remain reachable. Current status now lands on the interpretation key and the reader can go directly to a row in the matrix. Product intent, documentation reconciliation, quality review, the superseded inventory and historical records each retain their own purpose. The distinction between Notion delivery status and repository evidence appears in both chapters. |
| Product classification and availability | All 17 capability rows are byte-for-byte identical to the baseline. Of the 90 table lines across the document, four changed in the interpretation key. Its header and three definitions now ask what exists, what was exercised and what the caller can reach. All enumerated values survive. The gate example supplies a concrete counterexample to inferring execution authority from registration. |
| Campaigns, ownership and limits | I compared paragraph multisets after normalizing line wrapping. Of 241 original Product State paragraphs, 233 survive intact, including the original rows, case histories, failures and numerical qualifications. I checked each of the eight rewritten paragraphs individually. The opening purpose, Notion/Git authority and prior review date are retained in the introduction, chooser and canonical references. The interpretation key, autonomy warning and research-foundation introduction now introduce a reader decision. The governance paragraph attributes the deterministic executor's provenance writes to the frozen runtime, consistent with the removed-baseline section and the accepted workflow chapter. |
| Identities and dated evidence | All seven backticked Git revisions still identify commits. All three source or evidence SHA-256 values survive. The 18 November 2026 product-baseline review date is preserved separately from the editorial review. The v6 parameter-optimisation release, the controlled but removed deterministic orchestration surface, and later focused or integration evidence retain their separate qualifications. The matrix identifies the initial Coordinator–Data–Strategy scope separately from subsequent production conversations and component adoption evidence. |
| Published routes | All 38 earlier Product State heading IDs and the chooser's original title ID resolve in the built pages. The candidate retains the full set of original Product State link destinations. Two duplicate outbound Notion links were consolidated. I checked all local article link occurrences, including section permalinks, in the rendered HTML. The chooser had 10 and the product guide 114. Every target and fragment resolved. Both GitHub source destinations were matched to files in the candidate. |

## Following the worked claim

The candidate links a parameter-optimisation request to three different authorities:

1. **Product behaviour.** The current optimisation tests exercise the built-in grid and seeded-random providers, resumption, tie handling, evidence identity and a separate Evaluation and audit. The in-process MCP evidence graph ran two trials, selected a configuration and reopened passing Evaluation and audit results for its controlled fixtures.
2. **Release qualification.** Git resolves `verification-57i-freeze-v6` to `3cd5928533bb678cd387955a0efd7dd19f6d046a` on 21 July 2026. The frozen profile and acceptance verifier name the built-in grid and seeded-random providers. The archived procedure distinguishes Optuna and MLflow tracking and gives the read-only query against `verification_control.acceptance_records`. The later deterministic orchestration tag resolves to `b1f49bd2e8f71bedc4bd66724df756a5935f3eca`; it names a different profile and receipt table. I checked the tags, repository acceptance procedures and verifier. This review did not access a retained acceptance database or rerun either historic campaign.
3. **Access on a particular server.** The current MCP handler checks for an event store and Trader configuration, then the backtest gate and the additional optimisation gate. With backtests enabled and optimisation disabled, the published tool returns `optimization_not_allowed` before running a trial. The excerpt matches `_runtime_error` in `src/trader_mcp/tools/experiments.py`. The current registration and runtime-policy checks also exercise the difference between registered Data inventory and gated loading. A reader can identify both the scope of the older release and the reason their present request stopped.

The following independent runs used the project Python environment with the committed candidate's source and tests.

```text
python -m pytest tests/trader_mcp/catalogue_policy/test_environment_and_registration.py tests/trader_mcp/tools/data/test_quality_and_loading.py tests/trader_research/experiments/test_parameter_optimization_workflow.py -q -o addopts=
python -m pytest tests/trader_mcp/tools/experiments/test_optimization_policy.py tests/cross_package/workflows/test_mcp_optimization_evidence_graph.py -q -o addopts=
```

The first run passed 20 checks and the second passed four. Each reported one upstream websockets deprecation warning.

**Decision.** Both chapters pass independent preservation and implementation fidelity at `b3a7e9b`. The scope covers the reader's route from support status to evidence and operating policy. The five full-estate journeys and the separately accepted Research manual integration retain their own gates.
