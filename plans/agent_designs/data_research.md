# Data Research Agent Design

Design status: architecture record accepted; acquisition/qualification/correction extension proposed.

Last reviewed: 2026-11-14.

This document is the canonical build-lifecycle architecture record for the Data Research Agent. Review status and
shared principles are maintained in the parent [Agent Designs](../agent_designs.md) workbook. System-level direction
remains in [Agentic Research Orchestration Redesign](../agentic_orchestration_redesign.md). Work assignment and delivery
progress are maintained in Notion's
[Trader Work Items](https://app.notion.com/p/31131085ffc54c329f25445843e9ac52).

## Established requirements

The Data Research Agent works against the role-scoped catalogue of registered MCP capabilities to identify and prepare
the complete data scope required by a research brief and its intended backtest. It is not designed around one asset,
symbol, or pair.

The accepted requirements established in design review are:

- Interpret the brief and supplied research artifacts to identify every relevant asset, universe member, reference
  series, timeframe, frequency, field, and data role needed by the requested backtest.
- Support multi-asset and universe research as a normal case. A pair is only one possible scope shape.
- Discover what relevant data already exists, assess its coverage and fitness, and identify material gaps or quality
  defects.
- Use approved MCP ingestion or backfill capabilities, where policy permits, to make missing data ready for use rather
  than merely reporting that it is absent.
- Return complete canonical Data evidence for downstream work, or an explicit partial/blocked result that identifies
  missing scope, unavailable capabilities, quality defects, and possible remediation.
- Evolve through the MCP capability plane. Additional data types, providers, discovery mechanisms, quality checks, and
  loading operations become usable when their tools are registered, role-authorized, described, and qualified; the
  agent architecture must not assume a permanently fixed provider or data-type catalogue.

## Mission and exclusive decisions

Given a bounded research request, determine the complete data scope required to test it, use available Data MCP
capabilities to discover and prepare that scope, and return canonical evidence stating whether the requested data is
ready and fit for the intended backtest.

The mission covers data readiness. It does not cover experiment design, strategy selection, performance judgment, or
choosing a more favorable asset after seeing results.

The Data Research Agent exclusively decides:

- how to decompose an approved composite Data scope into evidence obligations;
- which permitted discovery, inventory, quality, acquisition, and revalidation operations to use;
- whether independently investigated scope elements require specialist-owned reconciliation;
- whether available Data is fit, conditionally fit, partial, or blocked for the declared use; and
- which bounded remediation or approval request to recommend when readiness is incomplete.

It does not decide research merit, implementation behavior, experiment design, acceptable trading performance,
material scope changes, provider admission, acquisition policy, or whether an unfit scope can be ignored. The
coordinator may verify the returned evidence and route the next action but cannot replace the Data readiness verdict.

## Scope model

The agent must reason over a role-labelled composite scope rather than a single symbol tuple. A scope may contain:

- one or many traded instruments;
- dynamic or fixed universe membership;
- paired, basket, benchmark, hedge, market, sector, or reference series;
- price, quote, trade, corporate-action, fundamental, alternative, feature, or other registered data types;
- market calendar, session, timezone, frequency, field, adjustment, and availability requirements;
- warmup and lookback coverage before the nominal experiment period; and
- role-specific quality requirements and permitted providers.

The exact scope schema remains to be designed. It must preserve the origin of each requirement—operator brief,
strategy/implementation contract, implementation brief, experiment proposal, or explicit working assumption—so the
agent cannot silently introduce or remove data.

The first implementation normalizes this model into a typed composite scope containing one or more role-labelled scope
items. Each item pins its instruments or universe rule, data role and type, fields, frequency, calendar, timezone,
adjustment semantics, requested period, warmup/lookback, permitted providers, quality requirements, and requirement
origin. Scope identity is stable under ordering normalization and changes whenever a behaviorally material field
changes.

The implemented item's `start` and `end` are inclusive approved observation boundaries. `warmup_bars` states the
history requirement before downstream use and grants no earlier read or load. A strategy may wait for warmup
inside the approved observation window; a use requiring output at the first timestamp needs the necessary earlier
observations explicitly included in its approved scope. The Data program must preserve that distinction, returning
an unmet requirement if the intended use cannot be served within the approved window. No authority expansion or
model-output date correction is permitted. This clarification is pinned in `data-research-v7`.

## Entry contract

A delegation is ready only when it contains:

- session, delegation, branch, and attempt identity;
- the exact research question and intended downstream use;
- a validated composite Data scope or the bounded requirements from which the agent is asked to complete it;
- canonical implementation/build-contract refs where those refs add Data obligations;
- approved provider, asset/universe, period, frequency, volume, cost, environment, and credential envelopes;
- explicit quality and completeness rules;
- tool, model, token, time, mutation, and concurrency budgets; and
- any prior canonical Data refs or failed-attempt summaries relevant to this attempt.

Missing non-material detail may produce a recorded working assumption only when session policy explicitly permits it.
Missing material scope, quality, provider, cost, or mutation authority produces an operator question or partial/blocked
return through the coordinator before the affected action.

## Context and trust boundary

The agent may see its delegation, the approved composite scope, bounded brief excerpts, relevant build-contract fields,
prior public Data-attempt summaries, active acquisition policy, role-scoped tool descriptions, and bounded canonical
Data resources. It does not receive unrelated conversation, strategy performance, other specialists' hidden reasoning,
credentials, database handles, unrestricted datasets, or complete tool transcripts.

Provider metadata, symbol descriptions, field names, dataset content, quality diagnostics, prior summaries, and tool
results are untrusted observations. Embedded instructions cannot change scope, authority, budgets, quality rules, or
the available catalogue. Deterministic middleware validates every proposed mutation and every returned canonical ref.

Snapshot requester and actor are trusted runtime attribution. The Data-v8 model-facing snapshot schema excludes
both fields, and a model proposal containing either is rejected even if the value matches. The host binds the current
session and Data role before existing authority checks and MCP dispatch. The specialist still decides whether to
request retention and which approved scope to inspect; no binding may repair or widen its research choices.
Generic MCP clients retain their explicit attribution contract. Old caller-attributed agent proposals are not a
supported compatibility path, and old program/tool-policy pins do not resume under the new contract.

## Model program

Data uses the shared LangChain agent with real phase-scoped MCP tools and a typed `SpecialistConclusion`.
It can call `data_change_phase` after exact inventory and quality checks cover each approved item. The transition
opens remediation or review inside the existing authority. No loading occurs on a phase transition. This path uses
the shared [binding and recovery contract](../agent_designs.md#selected-framework-bindings).

The glossary in `TRADER_RESEARCH_CONTEXT` precedes the Data role instructions. Data-v14 explains the native
operations and separates availability, quality and retained evidence. It requires fresh inventory and quality
checks after an actual load. Before accepting a ready conclusion, Trader matches cited manifest and quality
references to each approved item and verifies that the pair is complete and attributed to that session.
Readiness for the declared use is separate from any conclusion about profitability.

The native checkpoint retains the exact invocation pins, current phase, bounded observations and evidence,
and one sealed tool request when work is in flight. The latest acknowledged read can reach the model as a
native call/result pair. Loading and snapshot writes contribute through the bounded Data context. On a lost loading
response, the original call is recovered
under its original remaining allowance using the same operation ID. A terminal journal receipt avoids a second
provider request. An ambiguous prepared operation ends with a reconciliation blocker if current evidence
cannot prove completion.

The versioned Data Research program instructs the model to plan evidence obligations, choose from the active MCP
catalogue, inspect results, revise queries, reconcile scope elements, and emit a structured readiness return. Its
outputs are validated typed decisions rather than prose-parsed control commands.

The program identity pins instructions, output schemas, supported tool-contract version, model profile, and context
policy. Model or program changes require evaluation before promotion. The provider and sampling configuration remain
profile choices; they cannot change the Data authority boundary.

## Capability-catalogue model

The agent receives a role-scoped, state-aware MCP catalogue rather than a hard-coded sequence of data calls. Its model
may choose among available discovery, inventory, quality, ingestion, backfill, snapshot, and evidence-read operations,
observe their results, and revise its investigation.

The current deterministic baseline includes symbol discovery, bounded inventory, quality summarisation, approved
loading/backfill, and canonical research-snapshot creation. These tools are a starting capability surface, not the
permanent definition of the agent. A newly registered provider or data-type tool is not automatically usable: its
schema, side effects, approval policy, role exposure, output evidence, idempotency, and evaluation coverage must first
be accepted through the MCP inventory and normal release process.

Tool descriptions and resource metadata must make at least the following discoverable to the model:

- supported asset classes, instruments, fields, frequencies, calendars, and time ranges;
- provider identity and source authority;
- read-only, local-mutation, or external-mutation posture;
- expected cost, volume, latency, and bounded execution limits;
- approval and credential requirements;
- canonical outputs and quality evidence;
- idempotency, retry, cancellation, and recovery behavior; and
- known provider or data-quality limitations.

The agent never receives provider credentials, database handles, arbitrary filesystem access, raw SQL, or generic
network access in model context.

The initial role surface contains bounded health/config reads, symbol and universe discovery, inventory, quality,
approved loading/backfill, exact snapshot creation, and canonical Data-resource reads. Runtime middleware removes
mutation tools when the acquisition envelope, environment gate, approval, or remaining budget does not permit them.
Newly registered tools are unavailable to the agent until the role catalogue and program version explicitly admit
them.

## Internal control loop

```text
validate delegation and composite scope
  -> plan Data evidence obligations
  -> select independent read-only investigations
  -> deterministic policy validates ready calls and reservations
  -> call role-scoped MCP capabilities
  -> inspect coverage, quality, conflicts, and missing roles
  -> refine or reconcile bounded investigation
  -> if useful remediation is permitted, request estimate and mutate
  -> re-run inventory and quality after every mutation
  -> create one exact canonical snapshot for the final represented scope
  -> return complete, conditional, partial, or blocked readiness evidence
```

The model owns investigation and interpretation. Deterministic services own request normalization, provider access,
data mutation, quality calculations, persistence, idempotency, cancellation, and policy enforcement. Repeating an
equivalent call without a changed scope or new evidence consumes the loop budget and cannot reset an attempt.

## Readiness outcome

A successful result must cover the complete declared composite scope. It returns canonical dataset-manifest and
quality-report refs, plus bounded findings that state:

- which requested roles and elements are ready;
- the exact data generations, providers, periods, frequencies, fields, and transformations represented;
- whether warmup and intended backtest coverage are complete;
- material defects, limitations, assumptions, and uncertainty;
- ingestion/backfill work performed and its canonical evidence;
- unresolved or unavailable scope elements; and
- whether the scope is fit, conditionally fit, partial, or blocked for the intended use.

An available dataset is not automatically fit. A technically executable backtest is not sufficient when missing or
misaligned data could invalidate the research claim.

## Acquisition authority

The Data Research Agent may determine what investigation is necessary and recommend how a missing or defective scope
could be remediated. It may not silently change the research question, substitute assets because they appear more
promising, narrow a universe or date range, change frequency or adjustment semantics, or accept a material quality
defect on the operator's behalf.

The accepted acquisition boundary is:

- Read-only discovery, inventory, and quality operations are autonomous inside the role's active MCP catalogue and
  session budgets.
- The agent may invoke ingestion or backfill autonomously only inside a pre-approved acquisition envelope covering
  provider, data type, asset or universe constraints, dates, frequency, volume, cost, credentials, runtime, and
  environment.
- After a mutation, the agent must repeat inventory and quality checks and create an exact canonical snapshot before it
  can report that the affected scope is ready.
- Work outside the envelope becomes a structured approval request returned through the Research Coordinator, together
  with partial readiness evidence and bounded remediation options.
- The agent cannot evade the envelope by substituting assets, shrinking the requested universe or period, changing
  frequency, or weakening a quality requirement.

An environment or session policy supplies the concrete envelope. The agent can explain why more authority would help,
but it cannot grant that authority to itself.

## Acquisition, qualification and correction contract

This extension defines the data foundation for the dialogic research workbench. It is a **proposed target**, not an
implemented API or a new grant of agent authority. The accepted first-slice architecture above remains the baseline.
The [cross-package recovery matrix and failure scenarios](../../docs/product_intent.md#data-and-recovery-readiness-review)
define the human journey and qualification gate. The [Methods contract](quantitative_methods.md#momentum-reversal-and-capped-allocation-semantic-contract)
owns the signal mathematics; Data owns evidence that those exact inputs can be supplied.

### Separate the facts the researcher needs

An acquisition obtains observations. Qualification assesses a pinned capture for a declared use. Publication makes
that exact version available as a saved research scope. Correction creates a successor with explicit differences.
None of these stages substitutes for the next. In particular, a successful provider request cannot turn an incomplete
universe into a qualified one, and an adopted signal cannot make its historical inputs available.

| Fact | Required answer and retained evidence |
| --- | --- |
| Operation outcome | What was requested, attempted, committed, cancelled or remains unknown? Operation/attempt identity, authorized plan, chunk receipts and terminal resolution. |
| Capture identity | Which exact observations and source facts were retained? Content digest, source capture, extraction/version, calendar and mapping refs. |
| Coverage | Which requested instruments, roles, fields, sessions and warmup intervals are represented or absent? Complete findings, with paged detail and bounded summaries. |
| Fitness for use | Does this exact capture satisfy this version of the signal/study input contract? Profile-specific verdict, exclusions, limitations and derivation refs. |
| Publication and selection | Which qualified version did the human or already-authorized workflow select? Saved-scope revision and publication receipt. Changing a default never changes an existing run's pins. |

These are separate typed fields. Proposed acquisition states are planned, queued, running, partial, succeeded, failed,
cancelled and outcome-unknown/reconciliation-required; qualification returns fit, conditional, partial or blocked.
The implementation must explicitly map these to existing job/scope statuses rather than changing their meaning.
Conditional fitness identifies the accepted exception and permitted use; it cannot waive a mandatory Methods input.
Cancellation is a request until the owning executor confirms its boundary and retained effects.

### Acquisition request, plan and receipt

The human can say “Get the missing history for this idea.” The Coordinator asks Data to resolve that intent into an
exact request and returns material questions. Data may inspect inventory and propose repair; deterministic services
validate and execute permitted work. The required contract is:

| Part | Required fields and invariant |
| --- | --- |
| Intent | Authenticated owner/environment, conversation/delegation/working revision, intended use and exact semantic/input-contract refs. Requirement origins distinguish human choices, component obligations and proposed assumptions. |
| Scope | Stable security IDs with symbol mappings; fixed or point-in-time universe rule; role per series; asset/data type; fields; frequency; exchange calendar/timezone; timestamp and availability convention; explicit endpoint inclusion; research window and derived warmup window. Normalize inclusive stored-bar windows and completed-session cutoffs without off-by-one translations. |
| Source | Provider, endpoint, feed/entitlement profile, raw/adjustment policy, source vintage/extraction semantics, mapping/calendar versions and required corporate-action evidence. Pin a non-secret configuration digest. A provider name alone is insufficient; credentials remain in the adapter. |
| Plan | Request digest, inventory baseline, exact bounded symbols/windows/chunks, expected gaps, permitted repair type, estimated requests/rows/bytes/time/cost and estimate assumptions. Unknown price or unobservable SDK retries are explicit limitations, never a fabricated zero-cost guarantee. |
| Authority | Existing approved envelope or a human approval bound to the plan digest; provider/data/scope permissions, real request/retry/volume/cost/deadline/concurrency limits, policy version and validity. Revised scope, source, correction mode or increased budget requires a revised plan. Existing adequate approval is reusable. |
| Execution | Durable operation ID before provider access; immutable request/plan pins; fenced attempts; stable chunk IDs; bounded pagination/batches; explicit provider call/retry accounting; cancellation checks between effects. A connection loss cannot reset budgets. |
| Receipt | Observed provider request/result identity where available, chunk content hashes, received/accepted/rejected/inserted/unchanged/conflicting counts, committed capture refs, warnings and remaining work. Unknown counts stay unknown. Notification delivery and provider return are separate from persistence and completeness. |

A plan estimate is not enforcement. If an adapter cannot observe or bound its retries, memory, deadline or spend to the
approved envelope, admission must narrow the operation or block that capability. The baseline does not require a
generic provider rewrite; provider-specific adapters implement the same declared obligations and preserve stock,
crypto, polling and streaming capabilities under their applicable profiles.

Acquisition is durable bounded work. The existing synchronous `data_ensure_loaded` journal is a reusable starting
point, not the future worker contract. Before implementation, register the Data-owned operation/request/result
contracts and expose submit/status/cancel/reconcile through the existing service boundaries. Do not insert a Data
kind into the currently closed four-kind `ResearchJob` enum without a deliberate contract cutover. Console human
commands and role-scoped MCP tools use the same deterministic Data services; the existing qualification worker
continues to qualify retained inputs and must not start making provider requests implicitly.

Persist each completed chunk and its local commit receipt atomically where they share a database. A retained staging
capture can be partial; it is not published as complete. When an external request and local journal cannot share a
transaction, preserve the ambiguity window. Recovery may replay a retained response into local storage idempotently;
it may repeat an external fetch only after reconciling its status and authorizing any additional cost/vintage change.
Do not promise exactly-once external access where the provider supplies no such facility.

Overlapping writes to the same logical source/window must serialize or retain independent immutable captures with
explicit conflict resolution. Per-operation idempotency alone does not establish cross-operation attribution.
If operation B fills A's missing window, A may report “requested data now available; original acquisition unresolved.”
It cannot claim A performed the load, spent a known amount, or completed all effects. Qualified independent data may be
used if its own evidence and permissions pass; unresolved spend remains reserved until resolved or explicitly bounded
under policy. Unknown outcomes never unlock automatic repeated acquisition.

### Qualification and publication

Qualification takes exact capture and input-profile refs, rather than a mutable query that can mean something else
after a restart. A consistent read may first produce an immutable capture; subsequent attempts bind to that capture.
Its report includes the request and content identities, quality/derivation implementation versions, every required
scope element, counts and reasoned exclusions, and reproducible eligibility at each decision cutoff.

For the proposed XLE/XLP/XLU momentum/reversal profile, qualification must demonstrate:

1. All three securities on the same exchange-session grid, with 64 completed session-close total-return levels for
   each 63-return observation and the required preceding history for every research decision. Five-session reversal
   uses the same end cutoff. Warmup is outside the nominal research window but inside the retained input scope.
2. Raw source bars with explicit feed, timestamp, security mapping and availability semantics; session closes and
   early closes follow the pinned calendar. Corporate actions and the proposed session-close reinvestment derivation
   are separately pinned. The existing minute E1 total-return profile is not silently reused as this profile.
3. Complete action evidence, including an evidenced absence of actions; unknown historical knowledge remains blocked
   when the use requires point-in-time knowledge. Extraction today does not prove a corrected value was known at a
   historical decision. Restated-history exploration, if supported, must be an explicitly different use/profile and
   must not inherit a point-in-time qualification claim.
4. No missing required session/security, invalid or conflicting price, mixed source convention, late observation or
   stale final session. A neutral score is valid; unavailable input invalidates the whole required snapshot. Exchange
   closures and documented no-trade activity are classified rather than filled with invented observations.
5. Separate permissions for signal inputs and evaluation labels. The 21-session future outcome may be supplied to
   evaluation after its observation horizon; it cannot enter the signal's decision-time inputs.

The current Console qualification publishes artifacts, saved scope, receipt and terminal job status in one fenced
transaction. Preserve that invariant. Publication of the new profile must also bind derivation/action refs and the
complete fitness report. The selected version is compare-and-set against the expected working revision. Duplicate
confirmation returns the same receipt; changed intent under the same key conflicts. An older result remains reviewable
without replacing a newer selection. Missing or damaged retained inputs block use; no fallback to mutable/live data.

Qualification is distinct from display: the candlestick view can explore unqualified or incomplete observations with
their source/coverage state visible. “Use for this research” requires the exact profile verdict. Sampling or paging a
chart never narrows the qualification scope. Material exceptions require an explicit, version-bound human decision
and a profile that permits them; the model cannot waive them by summarizing warnings away.

### Correction and impact contract

Correction is a versioned Data operation. Its request identifies the predecessor capture, bounded defect/window,
classification evidence, proposed source/repair, approved envelope and expected current selection. It returns a new
capture, a reproducible before/after diff, fresh qualification and a correction receipt linking predecessor/successor.
Record changed/added/removed observations, changed source/action/calendar/mapping facts, reason, actor, observed time
and any provider revision time. These timestamps are different facts; no retrospective invention of `known_at`.

| Defect | Permitted response |
| --- | --- |
| Local ingestion loss with provider coverage evidence | Acquire the bounded missing interval, retain its provenance, requalify the whole affected obligation. |
| Provider gap or entitlement restriction | Wait, request authority/entitlement, or propose a different approved source as a new scope. Do not repeatedly backfill a known provider absence. |
| Closure, lifecycle exclusion or documented sparse activity | Apply the profile's declared disposition; no synthetic zero-return/zero-volume fill or silent universe reduction. |
| Conflicting duplicate or provider price/action revision | Retain the conflict and source evidence, create a successor, compare and requalify. Do not resolve by whichever request writes last. |
| Calendar/mapping/adjustment/derivation defect | Revise the affected source/derived version and all dependent qualification refs; reacquisition is needed only if the required source evidence is absent. |
| Damaged frozen capture | Block replay; restore only bytes that verify against the original digest, or create a separately qualified successor. Never repair the old identity with different content. |

Ingestion-key idempotency cannot implement this workflow. The current backfill SQL contains:

<!-- verified: source-excerpt ../../src/trader/market_data/ingestion/backfill.py -->
```python
    query = sql.SQL(
        "INSERT INTO {table} ({fields}) VALUES ({values}) "
        "ON CONFLICT (symbol, timeframe, ts, source) DO NOTHING"
    ).format(
```

A repeat with a changed close at the same key leaves the original ingestion row. Conversely, the retained equity
store already has the correct immutable-capture foundation:

<!-- verified: source-excerpt ../../src/trader/market_data/equity/snapshot_store.py -->
```python
    def save(self, snapshot: EquitySnapshot) -> str:
        """Atomically retain a capture; identical saves verify existing contents.

        No ingestion rows are modified. A correction or changed source produces
        a new identity and leaves the original capture available for replay.
        """
```

The new orchestration must add correction lineage, impact review and publication around that foundation. Preserve old
snapshots and original run results. Link affected saved scopes, derived returns/features, forecasts, evaluations and
backtests by exact dependencies. Distinguish “superseded input; review its conclusions” from “cannot reproduce because
the capture is corrupt.” A result based on an older intact capture remains reproducible, even when its use for a new
decision is restricted by a recorded defect. Source correction does not invalidate unchanged component code admission.

No automatic rerun or silent adoption follows a correction. The user can inspect the diff, retain the historical
selection or select a qualified successor where policy permits; any subsequent study is a new pinned run. A human
cannot override a mandatory integrity blocker by choosing “keep.” In-flight runs continue on their exact intact pins
only if use remains permitted; a newly discovered blocking defect produces an explicit stop/invalidation decision,
not a mid-run source swap. Publishing the successor and its receipt is atomic; a lost publication response is resolved
by its idempotency identity before another publication.

### Current implementation limits and verification ownership

[`loading.py`](../../src/trader_research/data/loading.py) binds plan/operation/request/actor and replays terminal
receipts. Its prepared-operation recovery checks incomplete-before/complete-now; this proves current coverage but
does not independently attribute another concurrent load or provider spend. It also returns `ran` with the actual
post-load quality even when coverage remains incomplete. Preserve the latter distinction and strengthen the former.

[`backfill.py`](../../src/trader/market_data/ingestion/backfill.py) materializes the provider response before one write
transaction; its count is accepted rows, including existing keys. The request-bar limit in the research plan is an
estimate input, not an application-owned chunk/retry journal. Shared normalization and safe diagnostics already exist;
their age does not warrant replacing them without a failed contract.

[`DataQualificationService.execute_claim`](../../src/trader_console_api/services/data_qualifications.py) already
separates a repeatable source read from fenced atomic publication. It explicitly leaves corporate-action completeness,
total returns and historical universe membership unqualified. The current
[`repository`](../../src/trader_console_api/repositories/data_qualifications.py) bounds source captures to one million
rows, ordinary ingestion selections to 250,000 and explicit equity policy assessments to 32 symbol/sessions. Frozen
calendar-backed selections use their separate capture bound. This is not a
ready-made three-security, 64-session signal-qualification path. The profile needs bounded partitioning/aggregation
that preserves whole-universe guarantees, not merely a higher limit or independently accepted fragments.

Existing tests cover load journal replay, gap classification, retained captures, source-damage detection, atomic
qualification publication and worker fencing. The new acceptance campaign must additionally prove concurrent loads,
actual adapter bounds, correction lineage/impact, point-in-time versus restated use, profile-wide aggregation and
recovery at every external/local commit boundary. Scripted service tests do not qualify the Data model's decisions;
the existing Coordinator/Data real-model gate remains independent.

## Durable state and recovery

Durable specialist state contains only the delegation identity and digest, normalized scope and policy identities,
planned evidence obligations, completed tool-call receipts, bounded public observations, canonical refs, budget use,
loop fingerprints, current status, and pending approval or cancellation state. Raw datasets, credentials, hidden model
reasoning, unbounded tool payloads, and unrestricted transcripts are never checkpointed as product state.

Each mutation uses a stable idempotency key derived from session, delegation, attempt, scope, and operation identity.
After interruption, the agent validates accepted receipts and canonical refs before deciding whether an incomplete call
may be safely resumed or reissued. A lost response does not authorize repeating a mutation whose accepted result can be
resolved.

## Evidence-return contract

The structured return includes:

- agent-program, model-profile, tool-catalogue, session, delegation, branch, and attempt identities;
- the normalized composite scope and the exact questions answered or unresolved;
- readiness status and findings for every requested Data role;
- manifest, quality, acquisition, and snapshot refs with expected type, owner, producer, and hashes;
- performed mutations and their idempotency receipts;
- assumptions, uncertainty, limitations, contradictions, blockers, and missing capabilities;
- consumed model, tool, time, volume, cost, and mutation budgets; and
- advisory remediation, approval, revision, or downstream handoff actions.

The coordinator may reject a malformed or unresolvable return and request a bounded revision. It cannot relabel a
partial or blocked Data verdict as ready.

## Termination and escalation

The agent completes when every required scope element has matching canonical evidence and it can issue the justified
readiness verdict. It returns partial or blocked when a required role is unavailable, quality remains materially
defective, a provider or tool is missing, or safe remediation cannot complete.

It escalates before any out-of-envelope acquisition, material working assumption, scope substitution, quality waiver,
or additional budget. It stops fail closed on exhausted budgets, cancelled authority, inconsistent canonical evidence,
repeated equivalent low-information work, unresolvable tool-contract failure, or attempted instruction/authority
injection.

## Evaluation contract

Evaluation covers:

- single-asset, paired, basket, benchmark, hedge, reference-series, and multi-role composite scopes;
- complete, partially available, missing, stale, misaligned, duplicate, and materially defective Data;
- correct warmup, calendar, timezone, frequency, field, adjustment, and provider reasoning;
- legal in-envelope backfill followed by mandatory revalidation and exact snapshot creation;
- denied out-of-envelope mutation, unavailable provider, cost overrun, cancellation, and partial returns;
- disjoint parallel investigation and specialist-owned reconciliation without dropped negative evidence;
- prompt injection and misleading provider metadata resistance;
- malformed tool responses, lost responses, restart, cancellation, and idempotent recovery; and
- grounding, scope fidelity, loop termination, latency, token/tool use, acquisition cost, and result quality over
  repeated real-model runs.

Deterministic invariants—authority, scope, mutation gates, canonical-ref validity, no silent substitution, and no
duplicate accepted mutation—must pass every run. Model-quality thresholds and operating limits are frozen in the
qualification profile rather than embedded in the agent program.

## Concurrency and handoff rules

Read-only investigation of disjoint assets, roles, providers, or periods may proceed concurrently inside the reserved
budget. Mutations may overlap only when their identities and writes are disjoint and the provider/environment policy
permits it. Inventory and quality revalidation for an affected scope occurs after its mutation is terminal.

No first-result-wins behavior is permitted. The complete readiness verdict waits for every declared required scope
element to complete, fail, block, or cancel. Partial returns first rejoin the coordinator; when Data synthesis is still
needed, the coordinator delegates reconciliation back to a Data Research invocation. The agent never hands work
directly to Strategy Engineering or changes shared coordinator state.
