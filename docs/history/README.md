# Historical Documentation

This directory contains historical audits, sprint plans, and superseded implementation notes.

These documents are useful for understanding why the platform evolved, but active documentation should live in:

- [`trader`](../_packages/trader/README.md) for the core trading platform
- [`trader_agents`](../_packages/trader_agents/README.md) and [`trader_mcp`](../_packages/trader_mcp/README.md) for active agent and MCP behavior

When historical links point at old paths, prefer the active bounded-context docs above.

The [pre-package-ownership research operations record](research_agents/research_operations_before_package_ownership.md)
retains the frozen deterministic qualification runbooks that no longer belong in the active operations tutorial.

## Archived branch delivery accounting

The October 2026 local-branch cleanup has an 84-entry source-to-delivery ledger. Of these, 82 entries are traced to
integrations: 21 ancestor tips, 26 patch-equivalent branches, 17 identical trees, 15 reviewed combined integrations,
and three integrated dirty worksets. This is delivery accounting, not renewed runtime qualification.

The remaining sources are retained in the recoverable bundle at
`artifacts/worktree_cleanup/2026-10-19-repository/all-local-branches.bundle`; `RESTORE.txt` and `RECONCILIATION.txt`
beside it describe recovery and individual integrations. No archive is required to run the current platform.

`feature/orchestration-foundation-freeze` at `35d8a9c438a16890c1761efa46ff5a66f57ae107` contains historical
freeze documentation. Its product commits `b1f49bd` and `5fe5b58` reached main. Preserve the document as historical
evidence; do not restore its deterministic-orchestration description as current architecture.

`experiments/agent-research` at `112627f358e132c70b176ccfda8045c5f097a644` contains a real singular
`trader_agent` prototype. Its `capabilities.py`, registered handlers in `tools.py`, `workflow.py` and
`docs/ai/trader_agent.md` establish the following disposition. “Replacement” names the current supported boundary;
it does not assert byte-for-byte or complete workflow parity.

| Archived capability | Disposition and current boundary |
| --- | --- |
| `prepare_data` | Replace the wrapper with Research Data services and role-scoped MCP loading/quality tools. |
| `inspect_quant_contracts` | Replace the old inventory with methodology contracts and maintained Python interface documentation. |
| `write_quant_code` | Retire the host-side starter-file writer; Python authoring and methodology validation remain available. No equivalent autonomous quant-code workflow is claimed. |
| `inspect_strategy_contracts` | Replace with the portable Strategy contract and implementation catalogue. |
| `write_strategy_code` | Replace host package writes with isolated Coding Workspace authoring and admission. |
| `verify_generated_code` | Replace host imports/subprocess checks with workspace checks and managed candidate validation. |
| `backtest_external_strategy` | Replace arbitrary external factory loading with admitted Strategy execution and canonical backtest specifications/results. |
| `research_discovery` | Preserve the family/suite discovery requirement as an explicit backlog item; individual backtest/optimisation tools do not complete this workflow. |
| `research_recommendations` | Preserve quality, warning, drawdown, turnover and trade-count screening requirements under recommendation synthesis. |
| `load_operator_context` | Retire arbitrary JSON-file context as an authority input. Preserve relevant review information in the paper-preparation follow-up. |
| `prepare_paper_promotion` | Preserve proposed configuration, strategy artifact and dry-run validation outputs as a paper-preparation requirement. Existing paper commands are not equivalent. |
| `inspect_dataset_registry` | The prototype declared this planned, with no implemented handler. Current data inventory is the supported entry point. |

The prototype's experiment runner was plan-only. Its registry, role policy, audit storage and CLI are superseded by
Research/MCP governance and the `trader_agents` runtime; they should not be reintroduced as competing authority paths.
Current service ownership is described in the [MCP catalogue](../../src/trader_mcp/docs/tools.md).

Three explicit follow-ups preserve the outstanding workflows:
[family discovery](https://app.notion.com/p/404e5fade83181e1a0d5fd2d020b45b0),
[recommendation screening](https://app.notion.com/p/404e5fade831815cbefee11e77c19fc2), and
[dry-run paper preparation](https://app.notion.com/p/404e5fade83181bd92ccdf933552bd5c).
Closing the archival accounting records these gaps; it does not declare them delivered. The old source remains
recoverable for implementation reference, without restoring obsolete branches or merging the prototype wholesale.
