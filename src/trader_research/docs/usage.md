# Research Capability Usage Reference

## Import by bounded context

`trader_research` intentionally has no broad root re-export. Import from a public context facade:

<!-- verified: doctest -->
```pycon
>>> from trader_research.data import DATA_GET_INVENTORY
>>> from trader_research.foundation import stable_research_id
>>> from trader_research.governance import DATASET_MANIFEST
>>> DATA_GET_INVENTORY
'data_get_inventory'
>>> DATASET_MANIFEST
'dataset_manifest'
>>> stable_research_id("scope", {"symbols": ["AAPL", "MSFT"]}).startswith("scope_")
True
```

Choose the facade that owns the question. This keeps dependencies visible and makes the resulting artifact authority
unambiguous:

| Question | Start here | Durable evidence commonly returned |
| --- | --- | --- |
| Is a symbol or dataset available? | `trader_research.data` | dataset manifest, quality report, load evidence |
| What source-backed method claims exist? | `trader_research.knowledge` | source, evidence-unit, claim-span, or method-card refs |
| Does an implementation satisfy its contract? | `trader_research.methodology` or `experiments` | validation report and implementation version |
| What did a declared strategy/risk/backtest run do? | `trader_research.experiments` | immutable specifications and backtest run |
| What weakens the result? | `trader_research.review` | Evaluation or Adversarial report |
| Can a model identity be resolved for runtime use? | `trader_research.ml` | deployment manifest and validation report |

The root package intentionally has no broad re-export. Importing from a context facade makes it clear which context
owns the operation and which package must change when its contract changes.

## Common service shape

Application operations validate a typed request or normalized mapping, call injected ports, persist canonical evidence
when required, and return `ApplicationResult`. Check `ok` before consuming data. Treat warnings as part of the evidence,
not console decoration. On failure, inspect structured error codes and any bounded partial artifacts before deciding
whether a retry is safe.

The normal call sequence is:

1. Build a typed request or normalized mapping at the boundary.
2. Pass explicit stores, provider ports, policies, and clocks where the service requires them.
3. Inspect `ok`, `warnings`, and `errors` before following an artifact reference.
4. Re-read and validate canonical references before using them as input to a mutation or conclusion.

## Human next decision after agent review

For a human next decision after an agent-session review, pass a
`SessionReviewLink` with the exact session digest, retained graph digest, and
named review revisions into `build_next_research_decision`. Cite the same
review records as `review_refs`, with every cited artifact pinned by `payload_sha256` or `source_hash`.
`create_next_research_decision` checks human authority, canonical session and
revision metadata, hashes, and append-only lineage before writing. Reopen an
exact revision with `get_next_research_decision`; the graph link is retained
inside its immutable digest. A run-only human decision can still omit the
session link. The linked graph must be verified by its trusted composition;
research does not read the local agent qualification file.

## Human next decision against blocked evidence

Pass `blocked_evidence=BlockedEvidenceBasis(...)` and `review_refs=()` to
`build_next_research_decision` when the exact canonical workflow outcome is blocked and has no scientific review refs.
The basis fields are `outcome_ref`, complete structured `blockers`, optional explicitly linked `session_ref`, and
`scientific_review_status="not_assessed"`. All run, Data, implementation, terminal and nested protocol refs require
canonical `payload_sha256`. Obtain these by resolving persisted records; never invent a hash or substitute a latest
artifact. Use the same human-only `create_next_research_decision` and exact `get_next_research_decision` services.
Refine and continue require `BoundedNextExperiment` and retain the unresolved basis; neither starts an experiment.
The evaluation window is prospective and may request future data. Recording it does not admit execution or load data;
a separate execution admission must establish coverage and authority.

The following serialization example is verified by the package documentation doctest check. Canonical resolution and
negative cases are exercised in `tests/trader_research/governance/test_blocked_next_decisions.py`.

<!-- verified: doctest -->
```pycon
>>> from trader_research.governance import BlockedEvidenceBasis, ResearchIssue
>>> from trader_research.governance.handoffs import ArtifactReportRef
>>> from trader_research.foundation import json_payload_hash
>>> terminal_payload = {"status": "blocked", "blockers": ["review unavailable"]}
>>> outcome_ref = ArtifactReportRef("outcome-1", "workflow_outcome", "Orchestration", "research://postgres/workflow_outcome/outcome-1", metadata={"payload_sha256": json_payload_hash(terminal_payload)})
>>> basis = BlockedEvidenceBasis(outcome_ref, (ResearchIssue("review_unavailable", "Review unavailable"),))
>>> BlockedEvidenceBasis.from_dict(basis.to_dict()) == basis
True
>>> basis.scientific_review_status
'not_assessed'
```

## Paper-candidate admission

The governance facade provides a human-owned paper gate. Supply a complete
`PaperCandidateAdmission` payload with exact candidate/evidence references, strategy/risk/data versions, risk limits,
broker scope, monitoring policy, unresolved limitations, and a decision. Pass a configured
`ResearchArtifactStore` to `create_paper_candidate_admission`; the service resolves and pins every evidence digest
before persisting `research://postgres/paper_candidate_admission/...`. Use `validate_paper_candidate_admission` before
paper startup to re-read those references. Rejection, expiry, revocation, missing evidence, changed versions, and
agent/MCP principals fail closed. Admission identities are immutable; a later admission for the same candidate must
name its predecessor with `supersedes_admission_id`, so material changes remain auditable. The service records
governance evidence only; it does not construct a broker or submit an order.

Context services return transport-neutral results. MCP ownership, side-effect classification, schema metadata, and
JSON-RPC conversion are added only by `trader_mcp`.

### Persisting a hypothesis brief

`trader_research.governance.HypothesisBrief` is the intent boundary before Data or Strategy work. It requires a
question, mechanism, falsifier, intended universe/timeframe, typed data requirements, strategy intent, risk intent,
expected evidence, assumptions, and outcome-to-decision rules. `persist_hypothesis_brief` stores one immutable
`hypothesis_card` revision through the injected artifact store
and returns a digest-pinned `HypothesisBriefHandoff` for Data, Strategy Engineering, and Evaluation. Retrying the same
brief ID and revision is idempotent; changing that payload or skipping the immediately preceding revision fails closed.
Before constructing a downstream request, the recipient calls `resolve_hypothesis_brief_handoff` with its registered
role. Resolution re-reads the canonical artifact, checks the payload digest and decision-rule projection, and rejects
unknown recipients or stale references. The service does not expose a Console or MCP mutation and does not grant
approval or execution authority.

## Persistence choices

`InMemoryResearchArtifactStore` is appropriate for deterministic unit tests. `PostgresResearchArtifactStore` in the
infrastructure layer is the canonical runtime adapter. `UnavailableResearchArtifactStore` makes an absent dependency
explicit and prevents accidental fallback to memory in a production workflow.

Knowledge services accept the `KnowledgeStore` port from `trader_research.knowledge`. Runtime composition uses the
concrete adapter from the outer infrastructure package:

<!-- verified: doctest -->
```pycon
>>> from trader_research.infrastructure.postgres import PostgresKnowledgeStore
>>> PostgresKnowledgeStore.__name__
'PostgresKnowledgeStore'
```

Constructing this adapter opens a Postgres connection and may initialize the knowledge schema and pgvector extension;
the executable example therefore verifies the import boundary without constructing it. Inject the adapter into
knowledge services or the MCP composition root and close it with the owning process. Do not import it from
`trader_research.knowledge` or `trader`.

Research persistence is explicit. An unavailable store is a visible dependency failure; it is never silently replaced
with an in-memory store. This matters for reproducibility: an in-memory result can support a unit test, while a durable
artifact is required for a cross-process workflow or later review.

### Qualifying durable research jobs

Run the retained deterministic recovery campaign with:

<!-- verified: integration:qualification tests/cross_package/qualification/test_postgres_research_job_recovery.py -->
```bash
uv run pytest tests/cross_package/qualification/test_postgres_research_job_recovery.py -q
```

The campaign always exercises the typed command contract in memory and writes a
credential-free JSON report naming its fixture, contract, checkout, command,
assertions, and blocker states. When the guarded `PG_TEST_*` verification
environment is configured, the Postgres case also reloads a leased projection
from a fresh Python process and verifies terminal reconciliation. Without that
environment the Postgres case is skipped; the offline evidence does not claim
durability, model-backed behavior, or scientific validity.

## Provider choices

Provider adapters are optional and injected. Alpaca symbol discovery/data loading, embedding providers, Optuna, and
MLflow projections are not activated merely by importing the package. Environment policy and the MCP composition root
must both admit their side effects.

## Error and retry rules

- Validation errors require a changed request, not repetition.
- Read-only operations may be retried within their deadline.
- A provider-backed mutation with ambiguous terminal state must be reconciled by its stable operation identity.
- A canonical record with the same identity and different content is an integrity error.
- Missing protected evidence or authority blocks the workflow; it is never converted to a warning-only success.
- If a mutating response is lost, reconcile by stable operation or artifact identity before retrying.
- A provider or Postgres failure that leaves terminal state unknown returns a reconciliation-required outcome.

`create_experiment_protocol_proposal(..., session_ref=...)` accepts an optional canonical session reference. Its
`metadata` must contain both `payload_sha256` and `session_digest`; requester and approver must match the session ID
and operator respectively. The reference is approved as part of the immutable protocol design. The following
serialization example is verified by `tests/cross_package/documentation/test_package_documentation.py`:

<!-- verified: doctest -->
```pycon
>>> from trader_research.governance import ArtifactReportRef
>>> session_ref = ArtifactReportRef("session-example", "research_session", "Orchestration",
...     "research://postgres/research_session/session-example",
...     metadata={"payload_sha256": "a" * 64, "session_digest": "b" * 64})
>>> session_ref.to_dict()["metadata"]["session_digest"] == "b" * 64
True
```

These example digests illustrate shape only; actual calls must use canonical session evidence. The public-producer
PostgreSQL qualification in [Experiments](experiments.md#session-associated-experiment-execution) verifies resolution.

## Human candidate and experiment adapter

The Experiments facade exposes `create_strategy_candidate_handoff`, `create_human_experiment_protocol_proposal`,
`submit_approved_experiment_job` and `publish_manual_experiment_outcome`. Candidate creation requires the accepted brief,
independent specification/admission checks, retained comparison and pinned manifest/quality references. The human
proposal accepts explicit assumptions, preserves human attribution and derives the question and parameters from the
canonical candidate. Approval remains a separate governance action.

<!-- verified: doctest -->
```pycon
>>> from trader_research.experiments import HumanProtocolAssumptions
>>> assumptions = HumanProtocolAssumptions(10000, "USD", 1, 2, 1000, 7, 1, "exploratory_single_backtest")
>>> (assumptions.max_runs, assumptions.max_bars, assumptions.claim_scope)
(1, 1000, 'exploratory_single_backtest')
```

These values are explicit example assumptions, not inferred economic defaults. The canonical service requires exact
owner-bound candidate/Data refs and rejects unsupported claims, source-filtered replay and multi-symbol human baselines.
Actual persisted creation, approval and execution examples are exercised in
`tests/trader_console_api/repositories/test_protocol_proposals_postgres.py` and
`tests/cross_package/workflows/test_candidate_execution_worker.py`. See [Experiments](experiments.md) for lineage and
[the Console tutorial](../../trader_console_api/docs/tutorial.md) for the human workflow.
