# Checkpointing And Recovery

Operational checkpoints use `langgraph-checkpoint-postgres` through a dedicated DSN and role. They are distinct from
canonical research artifacts: checkpoints answer where execution can resume, while canonical records answer what
research evidence and decisions exist.

Coordinator and specialist threads have deterministic identities derived from session, branch, role, delegation, and
attempt. Every state validates the immutable session/program/model/catalogue pins on load. A mismatch stops recovery
instead of migrating or silently starting again.

The application runtime validates the complete checkpoint shape and the session digest, root branch, Coordinator
program, model profile, and tool catalogue before it returns an interrupted or terminal result, exposes an inspection,
or applies a lifecycle command. This includes terminal replay: changing the operator, scope, budget, or other immutable
session content under an existing session ID fails closed. A retry of `start` after a lost terminal response returns the
persisted result without emitting a second terminal event or recording a second decision receipt. The checkpoint and
canonical decision receipt remain the recovery authority; the diagnostic event stream is not a transactional outbox.

The mutation rule is checkpoint-before-effect where possible and reconcile-after-ambiguity where not. Coordinator
decision application checkpoints the validated decision before append-only receipt mutation. Tool mutations use stable
operation records in their owning service. A fresh process reads the last public checkpoint and canonical operation
state, then continues without replaying accepted work.

At a specialist join, a replacement process can recover a response lost after the specialist terminal checkpoint was
saved. It validates the terminal return against the exact active delegation and current attempt, then admits that
return once. The coordinator retains prior negative and partial returns, but computes downstream eligibility from
the latest ready return for each task; a stale retry cannot requalify an older revision.

## Accumulated execution allowance

Execution time counts model and MCP work, including supporting identity and capability reads. It excludes waiting
for a human and idle time between processes. Concurrent specialists consume the sum of their work. A delegation
pins its remaining time in milliseconds, as well as model/tool calls, tokens, mutations and revisions. The
whole-second `AgentBudget` representation is rounded up only for representation; the exact millisecond grant is
still enforced. A handoff cannot discard the fractional remainder or grant a fresh session allowance.

Reserve and execute are separate graph transitions. The existing writer saves the bounded operation allowance
before external execution starts. Known completion settles measured use; a lost acknowledgement keeps the full
uncertain reservation charged. Reopening therefore may exhaust a small original grant even when the server was
quick. An immutable semantic write can be retried with identical content only if its effect contract permits that
retry and the original grant still has room. Source submission retains its separate exact-operation reconciliation
rules below. Budget recovery is never permission to repeat an uncertain source execution.

Focused checks are `tests/trader_agents/checkpointing/test_budget_reservations.py`,
`tests/trader_agents/model_runtime/test_deadline_accounting.py` and the conversation/Methods recovery tests.
These deterministic checks do not establish model judgment or complete cross-process qualification.

The Data recovery walkthrough distinguishes funding from replay safety. Inventory succeeds, the next model call is
interrupted, and a new graph loads the same session and delegation. Its lost two-call allowance remains charged.
With an original 24,000-token grant the graph can complete quality and snapshot work without repeating inventory;
with an original 6,000-token grant it stops before a new model or MCP call. Neither variant changes its grant during
recovery. `test_state_projection.py` proves both cases with an in-memory saver, and `test_postgres_recovery.py` proves
them across fresh database connections and writer ownership. The latter also proves exact Coordinator receipt replay
without another model call. These are scripted-model durability checks, not real-model behavioral qualification.

The database module now requires the verified `TRADER_DEVELOPMENT_PG_MANIFEST` fixture and creates its own disposable
checkpoint schema. It no longer accepts an arbitrary operational checkpoint DSN. The schema is dropped only after
rechecking the owned database identity; no production or release database fallback is allowed.

`inspect` exposes a redacted projection. `resume` requires an actual pending interrupt and the owning operator identity.
`cancel` stops an in-flight task owned by the runtime, records a terminal cancelled decision, and leaves ambiguous
provider operations to their reconciliation contracts.

The runtime also exposes `interrupt`, which cancels only the active in-process task after its last completed
checkpoint and persists a synthetic `operator_pause` boundary. A fresh runtime process materializes the normal
LangGraph `await_operator` edge before applying a typed `OperatorResponse`; the pause therefore remains resumable
without replaying provider work. An expired Console worker lease becomes ambiguous and is never retried automatically.

The human Console workspace reads the public session and decision projections rather than checkpoint blobs. Its
operator actions are durable command intents, scoped to the session owner and idempotency key; runtime composition
consumes those intents and applies the same interrupt, resume, or cancellation checks described above. Missing or
incompatible producer projections fail closed, and a Console command never grants an agent additional authority.

## Cross-process writer ownership

`open_postgres_checkpointer` supplies the session-aware saver required by the application runtime. Each `start`,
`resume`, `interrupt`, or `cancel` invocation acquires a fail-fast PostgreSQL session advisory lock for the checkpoint
table and session ID on a dedicated connection. Alternate search paths resolving the same checkpoint table share
the same lock. All coordinator and specialist checkpoint SQL in that invocation
uses that same connection. Different sessions use separate connections and may progress concurrently. A raw
third-party Postgres saver is rejected at the runtime mutation boundary; in-memory component fixtures remain local.

The lock has no timeout, lease expiry or automatic takeover. Another process receives `SessionWriterBusyError`;
it may inspect public state but cannot cancel a remote task or steal ownership. A pause or cancellation can stop
an active task owned by the same runtime instance, wait for its connection to close, then acquire ownership itself.
A worker intent lease does not replace this checkpoint ownership boundary.

Backend loss or context exit irrevocably invalidates the invocation. `SessionWriterLostError` stops subsequent MCP
admission and rejects a late response; checkpoint SQL cannot reconnect through the base inspection connection.
Closing or crashing the owning process releases its lock. Recover in a new runtime invocation after inspecting the
last committed checkpoint. An external mutation dispatched before connection loss may already have been accepted;
its owning service's stable operation journal and reconciliation remain authoritative. This is not an exactly-once
network transport guarantee.

## Component source submission recovery

Engineering checkpoints the exact inert package ID, source hash, canonical pins, human authorization receipt,
expected working revision, predecessor and stable source-operation key before asking MCP to execute a component.
Complete generated source and raw tool outputs remain outside the checkpoint. The owning service reserves and consumes
human source budget before its worker starts; recovering the graph cannot replenish that budget.

On reopen, the same graph validates the complete invocation digest and resolves the pending operation before asking
the model another question. Explicit absence permits dispatch of the retained command. A completed or failed operation
supplies its actual retained results, followed by an implementation reread that checks source hash and pins. An
unavailable read, mismatched identity or reserved/ambiguous operation never becomes permission to repeat execution.
A lost transport response raises `ComponentSubmissionUncertain`, leaving the pending checkpoint resumable. Cancellation
or process loss before acknowledgement likewise leaves the service's reservation as the effect authority.

A recovered failed source may be repaired only through a new bounded operation after cleanup, with the original
meaning and cases unchanged. An ambiguous effect must first be reconciled outside that retry path. A terminal graph
return is historical evidence; the Coordinator and subsequent adoption service must still validate current authority
and meaning. Usage includes acknowledged model/tool observations; a lost network acknowledgement cannot reconstruct
unreported remote elapsed time. Durable source-attempt limits are enforced by the owning service independently.

## Methods semantic-write recovery

Definitions, formal reports and independent cases are immutable, content-addressed records. Their operation identity
is authenticated owner/scope plus canonical request content; the exact same write returns the retained record.
They do not have the human/source-command ledger's separate operation key or receipt state. Changed meaning, provenance
or validator identity creates distinct immutable evidence.

Methods checkpoints the bounded public semantic command and its argument digest before dispatch. This temporary
recovery payload may contain a proposed definition, but it is not the authoritative definition record and is cleared
once the exact result is observed. After a process crash, reopening the same invocation verifies every request/session/
program/profile/catalogue pin and current host authority, then replays the identical immutable operation within the
remaining budget. An uncertain previous dispatch remains charged; replay consumes another call. There is no new model
choice before reconciling that pending content. A changed validator or stale authority stops recovery instead.

A live transport error yields a named blocked return; a process interruption before that terminal checkpoint leaves
pending work resumable. Actual committed refs are preserved if a later guard or validator check fails. A terminal
reopen returns its exact historical result without model or tool work, after invocation/host checks. Reusing the same
checkpoint with a changed request is a conflict. These semantics apply only to pure immutable proposal/formal writes;
authoring execution still requires its explicit-key reservation and unresolved effects cannot be blindly retried.


## Continuing conversation recovery

The public conversation is durable human history; the existing session/specialist checkpoints are execution recovery.
Before external work, the worker links the actual bounded session and checkpoints its immutable `AuthoringInvocation`.
The same session writer covers host connection setup, graph execution, public publication and release of the attempt
fence. A stopped or stale turn discovered while opening its tool connection therefore finishes deliberately instead
of leaving an unexplained reserved attempt. Loss of the writer itself is rethrown and never converted into permission
for a replacement process to resolve the old writer's work.

A Methods question is a completed bounded attempt awaiting a later human answer. Its public question retains the actual
role, delegation, semantic field and conversation revision. The answer becomes a new request only after the old attempt
has finished; queued answers do not resume or mutate the historical question's graph. Exact public reply operation keys
prevent duplicate publication after acknowledgement loss. The worker also compares the retained reply's role, content,
context and attribution before accepting replay.

A lost semantic write reply replays exact immutable content and recovers the same definition and working root. A lost
source acknowledgement follows a different rule: the conversation becomes ambiguous and keeps its fence. Automatic
inspection performs no model or MCP work while the actual source reservation is unresolved. Recovery is admitted only
when the same checkpointed Engineering actor/operation has terminal actual evidence, all intervening reservations are
attributable, and human meaning/authority remain unchanged. That same session can then read the retained outcome,
clean up its workspace and publish verified results; it cannot launch a new delegation or a new source attempt.

Explanation checkpoints use their own deterministic writer identity and exact saved snapshot. Calls, context tokens
and deadline are conservatively reserved before invoking the provider. An uncertain invocation is charged again on
retry rather than silently resetting the ledger; exhaustion requires a new deliberate request. An already retained
public answer is reused without another provider call. Hidden reasoning, provider messages and source text are absent
from these checkpoints.

`test_conversation_recovery.py` exercises committed semantic reply loss, public reply loss, queued answers, stop,
malformed reads, corrupt returned pins and competing explanation workers over actual SDK transport. Its model choices
are scripted and do not qualify the local model's judgment.


Provider, structure or budget failure in an explanation produces a checkpointed `system` reply with a safe named
failure and the original snapshot. It is explicitly not a Supervisor answer. Charged usage remains retained; a fresh
worker sees that the failed explanation has been handled and can continue queued research without repeatedly calling
the provider.

`test_conversation_engineering.py` additionally follows the genuine Engineering graph through actual SDK transport and
managed source checking, loses a successful source acknowledgement, and recovers its exact retained result through a
fresh worker with one source dispatch, one final decision receipt and no human adoption.

When stop or a newer human decision prevents continuation, the worker can still close the old conversation fence once
the exact checkpointed source reservations have proven terminal outcomes. It publishes a `system` note with their real
completed/failed status and exact historical source/report refs, then records cancellation or supersession of the
conversation attempt. It neither rewrites a successful source check as failed nor calls another model/tool or changes
the current selection. Unresolved source effects keep their fence. Historical evidence resolution is separate from
the stricter unchanged-authority check required to resume research.
