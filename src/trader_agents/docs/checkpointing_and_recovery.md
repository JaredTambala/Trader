# Checkpointing And Recovery

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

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

## After a candidate write loses its reply

An Engineering worker disappears while writing a candidate file. Its checkpoint identifies which file and digest the host admitted. The replacement still has to establish whether those bytes are present. The coding service can compare its operation journal with the current contents of the workspace.

1. Reopen the same session, branch, delegation and attempt. Validate the session and programme pins against the retained checkpoint. Recheck the live human grant and writer authority before asking the owner for evidence. A stopped conversation or revoked grant ends the recovery path.
2. Recover the original workspace, operation identity, relative path and content digest. The host calls `coding_get_candidate_write_status` under that custody. The tool is available to deterministic recovery and excluded from the model menu. A new operation ID would ask about a different write.
3. Ask what the service saw. It reopens the operation journal and checks the request identity. For a matching record it also hashes the current file. This read leaves the journal untouched.
4. Use the returned status to decide whether the candidate still supports the next step.

| Status returned by the coding service | Evidence at the time of the lookup | Permitted conclusion |
| --- | --- | --- |
| `accepted` | The matching journal entry is accepted and the file has the expected digest. | Continue in the retained workspace. |
| `materialized` | The journal was prepared, and the file already contains the exact bytes. | Continue using those verified bytes. The lookup leaves the journal prepared. |
| `prepared` | The matching prepared entry exists, but the file is absent or its bytes do not match. | Intent alone cannot support continuation. Stop candidate work. |
| `missing` | The owner has no operation entry for that identity. | There is no attributable write to recover. Stop. |
| `conflict` | The operation belongs to a different request, or its accepted record no longer matches the file. | Stop. An earlier acknowledgement cannot certify a file that has since been replaced. |

The status lookup makes the file comparison at the point where the two crash histories diverge.

<!-- verified: source-excerpt ../../trader_research/coding/workspace.py -->
```python
            elif target.is_file() and _candidate_digest_matches(target, content_sha256, self.policy.max_file_bytes):
                status = "accepted" if operation["status"] == "accepted" else "materialized"
            else:
                status = "prepared" if operation["status"] == "prepared" else "conflict"
```

Two crashes on opposite sides of the same file write illustrate the distinction. In the first, the journal is prepared but the bytes have yet to reach the path. In the second, the bytes reached it before the journal was marked accepted. The retained command and journal state can be identical. Checking the file separates `prepared` from `materialized`. An unavailable workspace or failed status read also supplies no permission to continue.

Evidence for a write answers only the question about the candidate bytes. Compilation and independent admission have their own results. If an isolated check loses its result without durable evidence, its allowance remains charged. Reopening a validated terminal session instead returns its saved result. The sections below explain Data loads, Methods' immutable writes and Coordinator decision receipts.

The mutation rule is checkpoint-before-effect where possible and reconcile-after-ambiguity where not. Coordinator
decision application checkpoints the validated decision before append-only receipt mutation. Tool mutations use stable
operation records in their owning service. A fresh process reads the last public checkpoint and canonical operation
state, then continues without replaying accepted work.

At a specialist join, a replacement process can recover a response lost after the specialist terminal checkpoint was
saved. It validates the terminal return against the exact active delegation and current attempt, then admits that
return once. The coordinator retains prior negative and partial returns, but computes downstream eligibility from
the latest ready return for each task; a stale retry cannot requalify an older revision.

## Operator lifecycle

`inspect` exposes a redacted projection. `resume` requires an actual pending interrupt and the owning operator identity.
`cancel` stops an in-flight task owned by the runtime, records a terminal cancelled decision, and leaves ambiguous
provider operations to their reconciliation contracts.

The runtime also exposes `interrupt`, which cancels only the active in-process task after its last completed
checkpoint and persists a synthetic `operator_pause` boundary. A fresh runtime process materializes the normal
LangGraph `await_operator` edge before applying a typed `OperatorResponse`; the pause therefore remains resumable
without replaying provider work. An expired Console worker lease becomes ambiguous and is never retried automatically.

A pause during planning or evidence review retires the interrupted allowance and keeps its full charge. Resuming
reserves the next authorized step from the remaining budget. A pending canonical write or active specialist dispatch
must be reconciled before the host can record this pause. An exact already committed decision receipt, including a
cancellation receipt, can be recovered without creating a second canonical transition.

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

## What the replacement process can spend

The right to acquire the writer lock and the right to spend more are independent. First establish which
invocation owns the session. Then read the allowance retained for its incomplete operation. Even when nothing
reached the caller, the original process may already have used provider time or issued an MCP request.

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
`tests/trader_agents/model_runtime/test_native_provider_models.py` and the native agent and conversation recovery tests.
These deterministic checks do not establish model judgment or complete cross-process qualification.

The Data recovery walkthrough distinguishes funding from replay safety. Inventory succeeds, the next model call is
interrupted, and a new graph loads the same session and delegation. The unobserved call's allowance remains charged.
With an original 24,000-token grant the graph can complete quality and snapshot work without repeating inventory;
with an original 6,000-token grant it stops before a new model or MCP call. Neither variant changes its grant during
recovery. `test_state_projection.py` proves both token cases. The guarded PostgreSQL tests exercise lost load
acknowledgement with a terminal receipt, a prepared operation that remains uncertain, and an exhausted original
tool grant. They also prove exact Coordinator receipt replay without another model call.

The database module now requires the verified `TRADER_DEVELOPMENT_PG_MANIFEST` fixture and creates its own disposable
checkpoint schema. It no longer accepts an arbitrary operational checkpoint DSN. The schema is dropped only after
rechecking the owned database identity; no production or release database fallback is allowed.

## Native agent checkpoints

The native LangChain role graph stores an invocation version, exact session/program/profile/catalogue pins, the bounded
public role state, a pending command, and accumulated budget use. The separate role thread can reopen independently
under the parent session writer. The host validates its checkpoint and current authority before it accepts an existing
terminal response or resumes external work.

The runtime admits model-derived prose and typed values before adding them to a checkpoint. The persisted
final answer or pending command contains only the projection that passed
[model output admission](model_runtime.md#reasoning-ownership). The raw message remains transient.

For component definition review, the selected guide's version and SHA-256 are the only skill fields retained.
The pending read can reopen under its original grant because it identifies the same reviewed package file and
has no external mutation. Once settled, the Supervisor checks the retained identity against the package before
resuming and prepares the guide from those exact bytes for an applicable model request. Missing or changed
bytes fail closed with a specific blocker. See [reviewed definition guidance](model_runtime.md#reviewed-definition-guidance).

<!-- verified: source-excerpt ../model_runtime/definition_review_skill.py -->
```python
        if pin is not None:
            self._validate_pin(invocation, pin)
            _package_bytes()
```

The saved pin binds the guide to that turn. The first check verifies the current turn can still use the skill and
the pin names the reviewed version. The package read verifies the installed bytes before preparation or recovery.

### Follow the saved command across the native graph

Native choices use LangChain's model and tool nodes. Trader middleware reserves work in the preceding hook and the
caller invokes the graph with synchronous LangGraph durability. The tool message retained by the model transition
carries the command digest and a host-generated identity. The middleware checks the retained hash and uses its
public command arguments to rehydrate the call. The role decides whether a command can be replayed exactly or requires
reconciliation with the effect owner. After validation and funding, rehydration passes the arguments to the native tool
through the existing scoped boundary.

<!-- verified: source-excerpt ../model_runtime/middleware.py -->
```python
    def _reserve_tool(self, state: ResearchAgentState, command: PendingCommand) -> dict[str, Any]:
        requested = self.lifecycle.tool_allowance(command, state["role_state"])
        return self._reserve(state, command.call_id, requested)
```

Context preparation runs first under a saved duration-only allowance: it may discover scoped MCP tools, but
cannot call a model. It renders the exact role input transiently, including the accepted meaning and actual tool
schemas. The next native model transition saves an input-plus-output allowance for that prepared request before
calling the provider. No prompt, generated source or raw message is added to checkpoint state. If preparation is
interrupted, its uncertain time remains charged and a new process prepares the context again. If a physical model
call is interrupted, its complete saved token allowance remains charged until an acknowledged settlement exists.

The physical HTTP hook checks the actual serialized request against that saved allowance and verifies that the
request carries a finite output limit. Oversized requests fail before dispatch. A provider rejection before submission
costs no model call; a submitted request with unknown usage retains its full allowance. Native provider retries remain
disabled, and each permitted schema correction requires its own newly prepared and checkpointed allowance.

Only the process that issued a reservation may consume it. A replacement graph keeps the old allowance charged and
uses a fresh grant from the original budget. For a pending tool, it returns through the native tool node before another
model call. If no grant remains, the attempt stops with the pending identity available for reconciliation. Once a tool
acknowledges, the graph retains the projected result and measured use and clears the pending command.

A Supervisor delegation binds an independent specialist grant before the child runs. If the Supervisor loses the
return, it reopens the child against that original allowance and reserves only its own remaining verification work.
The exact specialist return settles the held funding once. An exhausted child returns its retained blocker, and the
Supervisor can record that outcome using its own receipt budget without asking either model to reconsider the work.

Provider responses and raw MCP envelopes stay transient. A completed role-approved read can replace its scheduler
marker with one native assistant call and its matching tool result. The saved pair uses the exact approved
model-facing arguments and the role's bounded checkpoint observation. The next turn can move its current observation
into that tool result after verifying that it projects to the saved observation. A fresh process uses the retained
projection and can reread immutable evidence if it needs additional detail. Reopening a completed interaction does
not dispatch it again. Raw messages, hidden reasoning, tool attachments and raw errors are excluded from checkpoint
channels and pending writes.

Native checkpoint version 3 distinguishes the digest marker for a pending command from a completed message pair.
Schema correction records a count and one of two closed reasons, `tool_schema` or `final_schema`. An out-of-menu selection is structurally correctable before tool dispatch. The runtime must have accounted for the model call, have an unused correction, pass the live guard and fund the next model call. Nine ordinary proposals and a final mixed with extra proposals fail whole-response validation without that correction. A valid ordinary batch follows the single-command admission rule.
When an offered tool or native final fails shape validation, the native agent can enter its model node again
if the program and remaining budget permit. The role's advertised MCP schema is checked before tool sealing or
dispatch, including declared field types, required fields and length bounds. The running middleware can give the
next request the schema field names and fixed error types from the rejection event. A replacement process builds a
fixed instruction from the saved reason. The invalid response never creates a pending tool command. The correction
consumes a fresh model allowance and increments the count before dispatch. A replacement process can complete a
correction that was scheduled but
unfunded. If the correction's funded call was interrupted, its full allowance remains charged and recovery stops
without sending another correction. Authority failures stop the work. For multiple ordinary proposals, apply [the current admission rule](model_runtime.md#multiple-tool-proposals-in-one-response) before reasoning about the pending command.
The host rejects earlier native checkpoint versions.

`tests/trader_agents/checkpointing/test_native_agent_recovery.py` covers unknown model usage with an in-memory saver
and reopens committed semantic effects on independent PostgreSQL connections. It also verifies writer exclusion,
writer backend termination, and the contents of checkpoint, blob, and pending-write rows. The tests use scripted
provider choices and an inert effect owner.

## Component source submission recovery

Engineering checkpoints the exact inert package ID, source hash, canonical pins, human authorization receipt,
expected working revision, predecessor and stable source-operation key before asking MCP to execute a component.
Complete generated source and raw tool outputs remain outside the checkpoint. The owning service reserves and consumes
human source budget before its worker starts; recovering the graph cannot replenish that budget.

On reopen, the same graph validates the complete invocation digest and resolves the pending operation before asking
the model another question. Explicit absence permits dispatch of the retained command. A completed or failed operation
supplies its actual retained results, followed by an implementation reread that checks source hash and pins. An
unavailable read, mismatched identity or reserved/ambiguous operation never becomes permission to repeat execution.
A lost source-submission response raises `NativeEffectUncertain` with source reconciliation required, leaving the
pending checkpoint resumable. Cancellation
or process loss before acknowledgement likewise leaves the service's reservation as the effect authority.

A recovered failed source may be repaired only through a new bounded operation after cleanup, with the original
meaning and cases unchanged. An ambiguous effect must first be reconciled outside that retry path. A terminal graph
return is historical evidence. The Coordinator and subsequent adoption service validate current authority and meaning.
An unacknowledged grant remains charged. Durable source-attempt limits are enforced by the owning service independently.

While an authoring specialist is running, its result has yet to enter the Supervisor's list of joined delegations.
The conversation worker reads the Supervisor checkpoint for the exact session and turn. It verifies the program,
model and catalogue pins, the authoring invocation, and the argument digest of the pending command. A command
marked for reconciliation must contain the admitted choice, matching delegation and reserved review allowances.
That sealed grant identifies Engineering even while its native task is still waiting for an acknowledgement.
The worker can use the retained attempt ID to look up that child's checkpoint and match its submission to the human
authorization, working revision, operation and evidence pins. A mismatched grant fails before it can identify a writer.

The saved scheduler message carries a second copy of the digest. The native checkpoint reader checks its command
name and call ID alongside that digest before returning any pending assignment.

<!-- verified: source-excerpt ../model_runtime/middleware.py -->
```python
    if pending is not None and (assistant.id == _COMPLETED_MESSAGE or
            (call["name"], call["id"], call["args"]) != (
                pending.tool_name, pending.call_id, {"digest": pending.argument_hash},
            )):
        raise ValueError("native agent checkpoint tool message differs from the pending command")
```

For candidate-file writes the native checkpoint contains workspace, operation, path and content digest. The fresh
process asks `coding_get_candidate_write_status` for that exact identity. Accepted or materialized bytes let the agent
continue with the retained workspace. Missing, conflicting or still-prepared status blocks further candidate work.
The status query does not modify the journal. A check without a durable result is unavailable on recovery and its
allowance remains charged, so the agent cannot silently repeat isolated execution.

The offline PostgreSQL qualification in `tests/cross_package/qualification/test_postgres_supervisor_task_recovery.py`
kills the worker before child dispatch, after a candidate write, and after the decision service commits its receipt.
Separate cases replace the file, revoke the grant or stop the conversation while the worker is down. Each replacement
process opens the same conversation through the actual Console host and compares model and MCP calls, child identity
and resulting receipts.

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

### Recover an explanation or close a stopped turn

An explanation uses its own deterministic writer identity. `explain_snapshot` normally asks for a
`SnapshotExplanation`. When the researcher selects a saved Methods proposal after a failed review,
Trader finds the verified returns behind that turn and checks the definition, formal report and reference cases
against the selection. The Supervisor receives the attempt history and returns a `ProposalAssessment`;
Trader supplies the evidence references and the accept-or-revise question. Both paths use an empty research
tool set. The checkpoint pins a digest of
the immutable public turn, its saved revision and the original budget. The worker reconstructs model context from
that turn on reopen. Calls, context tokens and deadline are reserved before invoking the provider. An uncertain
invocation keeps its charge, and a new call requires a fresh grant from the remaining budget. A retained final
answer can be published after a lost acknowledgement using the existing exact reply operation key.

<!-- verified: source-excerpt ../application/explanation.py -->
```python
    graph = create_supervisor_agent(
        model=worker.model, tools=(), final_schema=ProposalAssessment if review else SnapshotExplanation,
        middleware=middleware, checkpointer=worker.checkpointer, name="snapshot_explanation",
    )
```

The agent checks the exact revision and public answer before retaining the typed final. It never starts specialist
work. Framework middleware removes provider messages and hidden reasoning before checkpointing.

`test_conversation_recovery.py` exercises committed semantic reply loss, public reply loss, queued answers, stop,
malformed reads, corrupt returned pins and competing explanation workers over actual SDK transport. Its model choices
are scripted and do not qualify the local model's judgment.


Provider, structure or budget failure retains a bounded code under the same explanation identity. The worker
publishes a `system` reply that preserves the original snapshot. A fresh worker sees the retained failure and
can continue queued research without calling the provider for that explanation again.

`test_conversation_engineering.py` additionally follows the genuine Engineering graph through actual SDK transport and
managed source checking, loses a successful source acknowledgement, and recovers its exact retained result through a
fresh worker with one source dispatch, one final decision receipt and no human adoption.

When stop or a newer human decision prevents continuation, the worker can still close the old conversation fence once
the exact checkpointed source reservations have proven terminal outcomes. It publishes a `system` note with their real
completed/failed status and exact historical source/report refs, then records cancellation or supersession of the
conversation attempt. It neither rewrites a successful source check as failed nor calls another model/tool or changes
the current selection. Unresolved source effects keep their fence. Historical evidence resolution is separate from
the stricter unchanged-authority check required to resume research.

## Cross-role failure matrix

Run recovery and authority checks from one frozen source and test inventory. Retain the dependency lock digest,
test selectors, result log and JUnit report with the run. The matrix covers interruption before dispatch, lost
acknowledgement, restart before result persistence, stale and duplicate returns, human revisions and rejection,
provider and tool failures, context and output limits, cancellation, exhaustion, and concurrent writer loss.

LangGraph supplies durable state and interrupted graph position. Trader supplies exact authority pins, charge
settlement, role admission, atomic Data operation claims, semantic artifact replay, source reconciliation, and
writer fencing. The matrix uses scripted model responses, controlled effects, actual MCP and guarded PostgreSQL
where the case requires them. Hosted model judgment and release acceptance remain separate checks.

## Release cutover

1. Pause new research admissions and queued worker consumption on the outgoing runtime. Take a read-only inventory of
   interrupted sessions, outstanding Console writer attempts and unresolved Data or source operations. Record their exact
   session, attempt, operation and available receipt identities in the release evidence.
2. Before changing the running release, let each admitted attempt settle or have its owning operator stop it through the
   outgoing release. Reconcile each uncertain effect using its original operation and the canonical service receipt.
   Keep unresolved attempts fenced and defer the switch while any remain. A stopped worker alone leaves uncertainty
   about writes whose acknowledgements were lost.
3. Verify terminal outcomes, conversation history, human receipts and Library artifacts through the public readers.
   Preserve canonical storage and identities. Activate the new dependency lock, program registry, model profile and
   tool catalogue together. The runtime checks immutable session pins before loading a strategy checkpoint, and the
   native agent checks its checkpoint version and exact invocation pins before reopening role work. Start new work
   with a fresh session and invocation. Historic conversations and artifacts remain available through their canonical
   readers, independently of the retired execution checkpoints.
4. Record the final old-attempt inventory, clean deployment identity, successful readback and a new-session smoke
   result. Keep research admissions paused until the release's model and Console qualification evidence has passed.

For a single lost candidate write, return to the [operation-status
table](#after-a-candidate-write-loses-its-reply). For a service upgrade, use the release inventory above. The
former settles one operation in its original session. The latter establishes which sessions and checkpoints an
incoming runtime can safely open.
