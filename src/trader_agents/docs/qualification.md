# Agent Qualification

Qualification is layered because a scripted graph pass cannot prove model behavior and a good model transcript cannot
prove security or recovery.

## Evidence layers

- contract tests: strict schemas, policy, budgets, identities, envelope normalization, and graph invariants using
  deterministic fakes
- model-choice tests: the exact local model must choose appropriate specialists and stop on materially ambiguous briefs
- production-boundary tests: real stdio MCP, Postgres roles, Docker isolation, failure injection, recovery, idempotency,
  redacted traces, and retained public trajectory verification
- vertical behavioral scenarios: natural-language briefs exercise Data and Strategy selection, evidence review,
  revision, interruption, loop termination, and prohibited actions
- bounded scale and final acceptance: repeated runs against one immutable code/model/tool/environment freeze

## Current status

The implementation passes its focused scripted, security, isolation, observation, persistence, and recovery checks.
The active LFM profile selected Data correctly for equivalent readiness briefs but returned executable work for a brief
with material ambiguity. A later diagnostic execution of the still-gated Data contract failed twice at strict
turn-schema validation before any MCP call. The combined model gate therefore remains failed and the broader campaign
was not promoted. No fallback or post-hoc output rewrite counts as acceptance.

TRD-315 retains this boundary in a revisioned `UJ04QualificationEvidence` record. The record names fixture
`uj04-public-session-completed-v1` (fixture version 1), verifier version 1, the `AgentSessionProjection`, `RetainedTrajectory`, and evidence contracts, the
exact qualification command, checkout commit, admitted model/program/tool identities, and separate gate verdicts. The
deterministic lifecycle gate is `passed`; the active model-profile gate is `failed` and the repeated real-model gate is
`not_run` because the model gate is not promoted. `controlled_acceptance` is structurally fixed to `not_claimed`, so a
rerun cannot turn unavailable evidence into a product-acceptance claim. Each rerun writes a new immutable evidence
revision and leaves earlier JSON unchanged. The focused verifier is:

`uv run pytest tests/cross_package/qualification/test_uj04_model_gate_evidence.py -q --basetemp=/tmp/trader-trd315-model-gate`

The report contains only bounded public identities, assertions, and blockers; it does not retain prompts, model
messages, hidden reasoning, tool payloads, credentials, or provider responses.

The canonical current statement is in [Product State](../../../docs/product_state.md). When qualification resumes, all
mandatory phases must run against the same clean revision, exact model digest, isolated Postgres profile, tool catalogue,
program identities, and container image before a canonical acceptance record can be written.

The deterministic retained trajectory fixture uses `RetainedTrajectorySink` with the existing event and checkpoint
projections. Its optional atomic JSON `storage_path` is reloaded by a fresh Python process in the qualification test,
so process replacement proves recovery from retained public evidence rather than only changing an in-memory process ID.
It also proves concurrent Data and Strategy branch attribution, terminal decision receipt lineage, recursive redaction,
duplicate rejection, and fail-closed sink outage handling. The UJ-04 session qualification fixture runs isolated completed,
failed, and cancelled cases with stable session, branch, run, and artifact identities; it includes a missing-checkpoint
case whose recovery and terminal-lineage verdicts remain false. This fixture qualifies the public evidence boundary; it
does not promote a model profile or make diagnostic events canonical research artifacts.

The UJ-09 evidence-graph fixture composes those retained identities with exact
revisioned artifact references. `SessionEvidenceGraph` preserves branch and
edge identity while `verify_session_evidence_graph` reports complete, partial,
or blocked evidence without converting missing, incompatible, or negative
producer results into a positive claim. Its atomic JSON store is reopened in a
fresh process by `tests/trader_agents/observability/test_evidence_graph.py`;
the resulting projection is deterministic for Console rendering and contains
no prompts, hidden reasoning, or raw tool payloads.

The UJ-04 lifecycle qualification exercises the actual Coordinator runtime with
two concurrent sessions sharing one checkpointer. It covers the legal creation,
inspection, operator response, cancellation, and terminal-replay transitions;
uncreated and foreign-operator commands fail with named checkpoint or authority
errors. A replacement runtime instance recovers a lost cancellation response
without another terminal event or canonical receipt. Tampered session content or
root-branch identity is rejected before inspection or terminal replay. The
in-process tests use static model and MCP collaborators. A guarded Postgres
test opens a new operating-system process after a lost cancellation response,
inspects the exact persisted terminal state, and proves start/cancel retries
execute no model call, decision write, or terminal event.

`tests/trader_agents/application_runtime/test_postgres_session_writer.py` separately qualifies process writer
ownership against isolated PostgreSQL. Independent processes contend through real runtime start/resume/interrupt/
cancel calls while another session completes. Crash recovery uses a verified committed checkpoint. Terminating the
actual lock backend while its process remains alive proves that obsolete tool admission, checkpoint writes and a
delayed model result cannot continue after replacement. The fixture records accepted MCP-double calls in SQL without
deduplication and verifies one terminal receipt across retries. It does not prove exactly-once effects already in
flight or qualify a third-party model; those remain governed by service journals and the controlled model gates.

The UJ-07 handoff-lineage qualification uses the public two-specialist fixture to exercise the coordinator's actual
join and checkpoint validators. It rejects run/session, task scope/branch, role, delegation, attempt, and artifact
revision drift; exact duplicate delivery remains idempotent and changed content conflicts. A fresh Python process
reconstructs both branch identities and verifies retained return digests from public checkpoint state. These checks
qualify deterministic admission and recovery, not model judgment or a live canonical-store campaign.

The UJ-07 mixed-outcome qualifier retains ready, partial, failed, blocked, and conditional returns while testing the
task-level dependency gate. A second task owned by the same specialist role cannot hide a non-ready sibling, and a
later partial attempt removes eligibility from an earlier ready attempt. A fresh Python process reconstructs a lost
Strategy response from its validated terminal specialist checkpoint, admits it exactly once, and keeps the partial
branch ineligible. The generated verifier JSON names the fixture, contract digest, checkout commit, evidence source
hash, and verdict. Run `uv run pytest tests/trader_agents/coordination/test_uj07_mixed_outcomes.py -q --basetemp=/tmp/trader-uj07-mixed`;
the report is written beneath that test's temporary directory. This deterministic
fixture does not prove third-party-model choices, Console presentation, or live MCP/Postgres recovery.

The exact-resolution qualification uses a separately supplied canonical reader
against each named graph revision. It checks session, branch, run, scope,
strategy version, URI, owner, hash, and revision before exposing assessment
facts. The retained graph is reopened, then the cross-package test reads a
canonical research artifact record; replacing revision one with revision two
returns `stale` rather than silently using the newer report. Missing,
incompatible, redacted, and negative evidence remain separate, and review
uncertainty, exclusions, statistical/robustness status, and blockers remain
visible. This test does not substitute for independent scientific review or a
real-model qualification gate.

Run the retained exact-resolution verifier with
`uv run pytest tests/cross_package/qualification/test_session_review_resolution.py -q --basetemp=/tmp/trader-uj09-resolution`.

The test writes

`/tmp/trader-uj09-resolution/test_retained_graph_resolves_e0/uj09-review-resolution-verifier.json`.
The bounded JSON names fixture `uj09-exact-review-resolution-v1`, the
`SessionReviewResolution` contract version, the checkout commit, the named
artifact revision, and the initial and stale-after-replacement verdicts. It is
qualification output from the actual retained graph and canonical-store read,
not a product artifact. Existing Evaluation/Robustness producers do not all
carry the complete session/branch/scope/strategy attribution required by this
resolver; they fail closed until a trusted product composition supplies it.

The UJ-09 human-decision campaign records reject and then a bounded refine
revision against the same exact retained graph and canonical review record.
It proves actor authority, rationale and successor bounds, changed
implementation and review revision blockers, idempotent retries, contiguous
append-only lineage, and a fresh Python process reopening both revisions from
isolated PostgreSQL. The verifier report names fixture
`uj09-human-next-decision-v1`, contract `NextResearchDecision/SessionReviewLink`,
checkout commit, graph digest, and review revision. Run it with
`TRD326_DECISION_TESTS=1 uv run pytest tests/cross_package/qualification/test_session_review_decision.py -q --basetemp=/tmp/trader-trd326-decision`.
The retained file appears at
`/tmp/trader-trd326-decision/test_human_decision_reopens_ex0/uj09-human-next-decision-verifier.json`.
This qualifies the decision seam; the local graph fixture is not durable
product graph storage or independent scientific review.

## Governed experiment control qualification

The deterministic public Postgres experiment campaign under
`tests/cross_package/qualification/test_uj08_postgres_campaign.py` also exercises
the current Coordinator's public interruption and resume methods against real
MCP and Postgres checkpoints. The owning operator interrupts an active scripted
model call; a new process checks the same session and branch before applying a
typed operator response. A foreign operator cannot resume it. The experiment
job remains a separate durable operation, so pausing the session does not
suspend an executing backtest. This evidence qualifies lifecycle mechanics and
blocked-evidence handling, not an admitted third-party model or an implemented
Experiment Design/Evaluation/Adversarial agent loop.

## Persisted specialist Console seam

`tests/cross_package/qualification/test_specialist_console_postgres_browser.py`
qualifies real Data snapshot and implementation-admission artifacts, canonical
public branch receipts, API reads and Chromium rendering through fresh-process
recovery. The seven deterministic receipt cases preserve ready, partial, blocked,
reused, adapted, authored and failed-admission distinctions. Canonical owner,
producer, requester, actor, type, identity, source hash and payload hash mutations
fail closed; altered branch/attempt receipt projections are rejected. Nullable
artifact attribution/source hashes stay explicitly absent and are never invented.
The verifier identifies the checkout plus every tracked and untracked source hash
when the checkout is dirty. Five browser phases cover available, stale, missing and incompatible
evidence and reopening after API restart. These deterministic receipt fixtures do
not qualify model scheduling, autonomous construction choices, scientific judgment
or deployment authentication. Existing model campaigns retain those gates.
