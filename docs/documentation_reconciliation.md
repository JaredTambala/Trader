# Documentation reconciliation report

> **Historical documentation decision.** TRD-577 assessed the revision and sources described below. For current engineering ownership use the [contributor index](README.md). The [formal manual](manual/index.md) serves the current published journey.

This report is the delivery record for TRD-577. It answers a practical question: after the documentation-site work,
which pages describe the current implementation, which pages deliberately describe history or design intent, and which
claims still need an owner decision? The repository is authoritative for behavior. Notion records task status and
delivery evidence; it does not replace source code, tests, or package documentation.

## Review scope and method

The review covered active Markdown under `docs/`, `src/*/docs/`, package READMEs, examples and plans, plus the
documentation validators. `docs/history/` was inspected separately and remains historical context. The review used
the following evidence in this checkout:

| Question | Evidence | Result |
|---|---|---|
| Is there one discoverable site and navigation? | [`mkdocs.yml`](https://github.com/JaredTambala/Trader/blob/main/mkdocs.yml), `.readthedocs.yaml`, strict build | Current site configuration is implemented. |
| Are package pages canonical rather than copied? | `docs/_packages/` symlinks and package-documentation verifier | Package Markdown remains the source of truth. |
| Do public strategy names match code? | `trader.strategies` exports and `src/trader/strategies/{decision,result,host}.py` | `Strategy`, `StrategyContext`, `StrategyOutput`, `SignalObservation`, and `StrategyHost` are current names. |
| Are behavior diagrams source-backed? | `docs/diagrams/*.mmd`, Mermaid validator, linked architecture pages | Runtime, state, evidence, and component diagrams are checked in and validated. |
| Are E1–E8 and E9 claims bounded? | [`product_state.md`](product_state.md), [`demonstration_journeys.md`](_packages/trader_research/demonstration_journeys.md), profile matrix | E1–E8 are illustrative research examples and E9 is the reusable validation demonstration; no page may imply scientific qualification or complete WFO/robustness support. |
| Are historical plans distinguishable from implementation? | `plans/`, `docs/history/`, current package docs | Plans and history remain separate navigation sections. |

## Corrections made in this tranche

The TRD-569 inventory still contained the pre-site wording that no MkDocs configuration, Mermaid validator, or generated
API pages existed. That statement was true at the earlier audit point and became false after TRD-570–TRD-573. It is now
marked resolved in [`documentation_surface.md`](documentation_surface.md), and the journey row and navigation proposal
refer to the implemented site.

The current strategy documentation now uses the public `Strategy.evaluate(StrategyContext) -> StrategyOutput` contract.
The implementation still exposes host-owned `generate_orders*` and `order_stream*` methods because runtime callers use
those methods to request bounded evaluation. They belong to `StrategyHost`, not to researcher strategy classes. The
reconciliation therefore does not claim that every host adapter method has already been removed; removal belongs to the
separate strategy-contract migration and must be verified against callers before changing the API.

The E1–E8 wording is consistently scoped to demonstrations and engineering fixtures. E9 is scoped to the validation
process and its current partial implementation. A profile digest, synthetic label,
or managed-worker journey is evidence that a platform boundary behaves as documented; it is not evidence that a model,
data cohort, robustness procedure, or trading result is scientifically accepted.

## Current-state rules for contributors

1. Describe implemented behavior from the owning source and tests. Link to `docs/product_state.md` for current product
   qualification and to `docs/product_intent.md` for desired behavior.
2. Label design-only material in `plans/` as proposed. Do not copy future-tense plan text into a current usage guide.
3. Keep `docs/history/` discoverable but never use it as the procedure for a current run.
4. When a contract changes, update the package tutorial, usage/reference page, architecture explanation, executable
   example, and any affected diagram in the same tranche.
5. Treat the generated API pages as signature reference. Human-authored pages explain purpose, control flow, state,
   persistence, failure and limits around those signatures.

## Unresolved claims and owners

These are deliberately recorded rather than guessed away. They are not blockers for the documentation-site foundation,
but they must be resolved when the owning implementation changes.

| Claim or ambiguity | Why it remains unresolved | Owner / next evidence |
|---|---|---|
| `StrategyHost.generate_orders*` and `order_stream*` remain public adapter methods. | Runtime and tests still call them; deleting them would be an API migration, not a documentation correction. | Core strategy-contract owner; remove only after all callers migrate and parity tests pass. |
| `docs/product_state.md` contains many historical TRD status entries. | Those entries preserve delivery history and cannot be safely rewritten from Git alone. | Product owner/Notion status reconciliation; update the specific record when its work item is reviewed. |
| Several Console and ML pages describe planned capabilities alongside implemented slices. | The distinction is intentional, but the exact delivery status belongs to their active work items. | Console/ML owners; retain “planned” labels until implementation evidence exists. |
| Historical pages use imperative language. | They document prior operating models and are explicitly under `docs/history/`. | Documentation owner; add a stronger historical banner if a page is linked into a current journey. |
| Read the Docs rendering itself is external to this checkout. | CI proves strict build and source validators, not a remote deployment or theme rendering in the hosted service. | Release/operations owner; verify the configured Read the Docs project when publishing. |

## Verification record

The reconciliation tranche is complete when these checks pass against the committed source:

```text
uv run mkdocs build --strict --clean --site-dir /tmp/trader-mkdocs-reconciliation
uv run python tests/cross_package/documentation/support/validate_mermaid.py
uv run pytest tests/cross_package/documentation/test_package_documentation.py \
  tests/cross_package/documentation/test_agent_orchestration_docs.py \
  tests/cross_package/documentation/test_controlled_qualification_docs.py \
  tests/cross_package/documentation/test_research_capability_docs.py \
  tests/cross_package/documentation/test_research_roadmap_docs.py -q
git diff --check
```

The report intentionally records limitations as claims requiring future evidence. It does not turn a passing build into
proof that an E1–E8 scientific experiment, a remote Read the Docs deployment, or an unimplemented Console/ML feature is
complete.
