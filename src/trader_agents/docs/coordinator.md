# Research Coordinator

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

The Research Coordinator is the only default user-facing model identity. It interprets the approved brief, selects the
smallest relevant specialist set, constructs a dependency-aware agenda, reviews every selected return, independently
re-reads cited evidence, and chooses a bounded next action.

A researcher can continue a reviewed specialist result. Trader identifies the original assignment by its first request and issues a new request for the follow-up. Methods receives the selected component version and its formal evidence. Data Research receives the approved data scope and its prior coverage findings. The Coordinator can present either result and its evidence. Only the owning specialist receives its operational tools.

Consider a strategy investigation that needs both trustworthy bars and a checked strategy implementation. A Data
return can establish the first condition. It leaves the implementation requirement open. The Coordinator must
keep these obligations attached to their agenda tasks as evidence changes.

## Exploring a question

A conceptual question can end in a direct reply. When an answer depends on a book,
the Coordinator gives Methods a read-only investigation. Methods can browse the
permitted editions, search and read the exact passages. Its findings and the
checked page references let the Coordinator compare editions. Passage excerpts
stay out of the Coordinator prompt and the durable conversation checkpoint.

The Coordinator returns a public answer through `AuthoringDecision` and identifies
the investigations it reviewed. A researcher can defer or decline an idea without
dispatching further work. A separate proposal can select the pages for a new
definition. Engineering still requires an explicit grant for the accepted revision.

## Decisions it may make

It may delegate, revise the current task, revisit an earlier specialist through a new attempt, fork a new approved
research branch, ask the operator, conclude, cancel, or fail closed. It can treat poor results as evidence for an
in-scope prospective revision and promising results as evidence for the next approved evaluation stage.

It may not expand asset/hyperparameter scope beyond the session, approve its own out-of-envelope change, invent missing
evidence, overwrite a specialist artifact or independent verdict, admit code/models, control a broker, or reuse
protected outcomes as fresh confirmation after tuning.

## Evidence review

Specialist prose is advisory. The coordinator verifies exact canonical references and presents bounded, normalized
evidence to its model program. Its accepted decision cites the evidence it relied upon and records unresolved warnings,
blockers, dissent, and budget usage. Missing, mismatched, or unreadable evidence blocks the transition.

The join retains each task's terminal specialist return, including conditional, partial, blocked, and failed results.
Only the latest ready return for a task satisfies a dependent agenda task; a terminal but non-ready return remains
reviewable and cannot silently unlock downstream work. A conclusion requires every current agenda task, rather than
merely every specialist role, to be ready. A later partial revision revokes eligibility from an earlier ready attempt.
The coordinator records a fail-closed decision when its canonical reread cannot verify exact evidence; the specialist
outcomes remain visible for review. A verified historical Data load receipt inferred from coverage has
`status=data_load_reconciliation_required` in the Coordinator review. Its `stored_status` and pinned digest
identify the original journal record.

For example, suppose the first Data attempt returns ready and the operator's next in-scope revision requires a
new quality check. If that attempt returns partial, the first return remains part of the record. A dependent task
checks the current Data result and waits. The Supervisor can revise that task within the grant, ask the operator
for a missing decision or stop with the partial evidence. Concluding from the old ready result would hide an open
agenda obligation.

Strategy interpretation receives `data_evidence_retention` from the phase- and approval-narrowed catalogue, including
the exact snapshot tool and its side effect. This is distinct from `data_loading_within_scope_authorized`: saving
manifest/quality evidence from existing bars writes a research artifact but does not load or alter those bars.
The Supervisor's `mutation_requested` flag must cover such required authorized local writes. Read-only investigations
remain valid and are not automatically rewritten. A snapshot call without delegated local mutation is denied;
loading still needs its own immutable approval and acquisition checks. Revision/revisit preserve the agenda's
permissions rather than silently granting more authority.

## Loop control

Code fingerprints semantically equivalent transitions while ignoring paraphrase and disposable identifiers. A repeated
decision with no material evidence gain terminates as a low-information loop. Revision, tool, model, token, duration,
and mutation budgets impose independent ceilings. The coordinator cannot narrate its way around them.

To investigate a stop, compare the latest result for each agenda task with the evidence the Coordinator reread.
The specialist owns its findings. The Coordinator owns the decision about what those findings permit the session
to do next. The [authority map](roles_and_authority.md#canonical-artifact-authority) explains the attribution
fields on both records.

## Assignment observations

```mermaid
sequenceDiagram
    %% Source: src/trader_agents/coordination/coordinator.py; src/trader_agents/coordination/authoring.py; src/trader_agents/observability/supervision.py; Scope: public observations of agenda revisions, specialist assignments, execution and return admission within one session
    participant C as Coordinator
    participant E as Existing event stream
    participant S as Specialist
    participant R as Authorised reader
    C->>E: Accepted agenda revision and task identities
    C->>E: Assigned grant, parent branch and specialist attempt
    C->>S: Invoke the admitted assignment
    S->>E: Started after validation, before graph execution
    alt Return available
        S->>E: Returned status and evidence references
        S->>C: Structured return
        C->>E: Admission result
    else Execution interrupted
        C->>E: Session interruption when confirmed by runtime
    end
    opt Plan changes
        C->>E: New agenda revision, retaining earlier observations
    end
    E->>R: Session-scoped public observations
```

An accepted agenda describes intended work. In strategy sessions it precedes scheduling.
During component authoring each sealed specialist request extends the current agenda.
The Coordinator may fail before it names a specialist. An empty observation history for
specialists then means no delegation was observed. It gives no evidence of a search.

The Coordinator owns the agenda revision and the submitted delegation. The specialist
owns its actual start and return. Recovering a finished checkpoint supplies a result
without reporting a new start. Return admission and subsequent evidence verification
are separate. A stopped session alone cannot confirm that an individual tool stopped.

### Reading the public stream

The existing runtime emitter allocates a process identity and increasing sequence.
A consumer first resolves an authorised investigation to a session. Pass its typed
observations, in delivery order, to
`trader_agents.observability.supervision.supervision_observations`. The version 1
projection carries the original event name, observation time and correlation.
A null field means unavailable. An empty evidence list means the producer reported
none. A positive omitted count signals that only the first references were exposed.

| Observation | Origin and identity |
| --- | --- |
| Session start | Component authoring supplies the conversation, turn and parent attempt. Other sessions retain their own session ID. |
| Accepted agenda | The revision fingerprints the accepted plan. Each task identifies the intended role and work kind. |
| Assigned | The Coordinator links that revision and parent branch to the original assignment, current delegation and attempt. The original assignment survives follow-up. |
| Started | The specialist has passed admission and is entering its graph. A recovered terminal checkpoint does not start it again. |
| Operation | The event correlation identifies the caller, branch and model or tool call. Each genuine retry has its own call ID. |
| Returned | The specialist reports its outcome. A separate Coordinator observation records admission. Evidence references are subject to the reader's existing access checks. |
| Session outcome | The runtime reports completion, cancellation, failure or interruption. No branch result is inferred from it. |

A specialist reopening a terminal checkpoint reports the saved result again
without another start. In authoring, if a reply fails decoding or admission,
the Coordinator identifies the rejected attempt from the original grant.
The rejection carries a fixed error code and no evidence from the untrusted reply.

The projection drops identical redeliveries, rejects conflicting returns and
rejects events from another session. Sequence is local to a process. A consumer
cannot rank observations from different workers by sequence alone.
`tests/trader_agents/observability/support/supervision_v1.py` provides a deterministic
fixture for two sessions with overlapping work and a changed plan. Real authoring
currently extends its agenda one delegation at a time. The fixture exercises the
consumer contract without implying concurrent authoring support.

The Console's existing role summary remains a last-observation view. It cannot
identify two different assignments with the same role. The stream projection is
independent of that summary and of diagnostic log verbosity. The Console still
needs an authorised snapshot and delivery mechanism to show the full history.
