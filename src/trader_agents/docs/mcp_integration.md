# Agent-To-MCP Integration

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

An agent receives the research tools registered by its MCP server that it can use in its current role and phase. Trader
checks live authority before dispatch and interprets the returned evidence. LangChain converts the discovered tools and
runs the model/tool exchange. The MCP server remains the execution boundary for Research operations.

## Connect and discover

The application opens an initialized SDK `ClientSession` and gives Agents an `McpSessionBinding`. The stdio binding
sets the server role in the process environment supplied by the host and preserves those environment values literally.
Console authoring uses SDK memory streams. Each authoring connection retains the exact conversation and delegation
authority supplied by its host, guarded during discovery and dispatch. The authoring server checks that authority again
before selecting its services.

`load_role_tools` calls the pinned LangChain MCP adapter's `load_mcp_tools` on the session. It checks the bounded
discovery deadline, rejects duplicate registered names and filters native tools by the role's code-owned catalogue.
`RoleTools.tools` registers the role's tools with the agent. For each model call, `RoleTools.for_context` projects the
actual server schemas and filters them against the current phase, delegation and session approvals. A currently
required tool missing from actual registration produces a blocker.

The host-only candidate-write status lookup is excluded from model planning and selection. Deterministic recovery
still invokes that registered MCP tool under the exact role, custody and operation identity.

The Coordinator uses `RoleTools.specialist_capabilities` as a planning view. It groups registered and absent tools by
the specialists for the admitted purpose, with phases and approval facts. This view allows planning for later phases.
A specialist's own session and current policy establish its actual authority.

## Model choice to real MCP execution

The provider produces a native tool call with the actual MCP operation name and public arguments. The tool middleware
rechecks the current role, phase, scope, session identity, permitted effects and execution allowance. Required
`_trader_mutation_reason` values record the public justification attached to a mutating request. Trader removes that
field before dispatch. Deterministic host commands use `invoke_role_tool` with an approved justification where
required, through the same `ToolNode`, middleware and SDK path.

The schema leaves custody and attribution out of the model's choice. For a Data snapshot, Trader binds
`requested_by` to the actual session and sets the actor to the Data Research Agent. For component workspace
creation, it uses the exact delegation attempt and approved component contract. In strategy research, it uses the
approved candidate attempt and strategy contract. Engineering supplies the selected canonical component kind when
looking for an implementation. For source submission, the model chooses only the version, factory name and timeout.
The approved lifecycle state binds the exact pending submission. Supplied runtime fields are rejected even when the
values match current authority.

Consider `data_create_research_snapshot`. Discovering its name tells the host that this server implements it. On an eligible Data turn the model supplies the public scope and mutation justification. Trader checks the approved scope, binds the session requester and Data actor, and removes the justification field from the SDK payload. A request that supplies its own custody fields fails before the client is called. Later, the returned snapshot reference names the domain that owns the evidence. These checks answer three different questions: who requested this call, which role may make it now, and whose durable result can be cited.

### What can still stop an admitted action?

A repeated Engineering action also needs an unspent revision allowance before dispatch. The native adapter checks the
admitted action fingerprint against prior observations and asks the same budget ledger to verify both the delegated
limit and the checkpoint's reserved ceiling. A denied repeat performs no MCP call and consumes no revision. This
keeps the terminal cleanup reservation usable and preserves the original `revision_budget_exhausted` result rather
than discovering an overrun after a successful tool effect. The component Engineering regression repeats distinct
repository reads until that allowance is spent, verifies no extra read, and reopens the terminal result without
another model call or cleanup effect.
If cleanup independently fails, Engineering retains the original blocker first and reports cleanup as an additional
blocker; it never replaces the reason the authoring work stopped.
Data already charges its repeats before dispatch; Methods uses its existing per-action loop limit. This fence does
not add a second revision charge to either specialist.

For a mutation with a durable operation ID, the role retains that ID before opening the SDK request. The host-generated native call ID pairs the tool message with the admitted command. The owner uses the operation identity to look up a write even after the process that sent it has gone. Diagnostic correlation metadata helps locate the turn. The last two checks before the SDK call belong to the live host guard and the dispatch authority:

<!-- verified: source-excerpt ../mcp/client.py -->
```python
        if self.guard is not None:
            await self.guard()
        await dispatch.check_authority()
        dispatch.started = True
        return await self.session.call_tool(
            name,
            arguments,
            meta=diagnostic_meta(),
            read_timeout_seconds=timedelta(seconds=self.read_timeout_seconds),
            progress_callback=progress_callback,
        )
```

The server uses the initialized channel's authority and registered tool schema. Diagnostic metadata correlates the
call with its existing session, branch, delegation and operation. It grants no additional authority. See the MCP
[metadata contract](../../trader_mcp/docs/contracts.md#diagnostic-request-metadata).

## Observe and recover

Immediately before the awaited SDK call, the bridge sets `dispatch.started`. A refusal at either preceding guard leaves this request unsent. Once the flag is set, cancellation or loss of the connection can hide a completed service operation. The flag establishes the point of uncertainty. A matching canonical result or owner record can settle it.

For a lost reply, inspect the last boundary you can establish. The host may have refused the action before the
SDK, the server may have returned an application error with a valid artifact, or the transport may have failed
after the service wrote it. Treating all three as a failed tool call would discard evidence in the second case
and risk repeating a write in the third.

At the adapter's raw-result interceptor, Trader reads the structured MCP result and validates its version, matching
command, stewardship label, effect, status and canonical references. The reference carries the exact artifact URI,
registered domain owner and complete payload digest. A structured application error can still contain canonical
evidence. Malformed results and transport interruption are separate public failure classes.

The adapter emits an artifact-free native `ToolMessage` with the matching call ID, bounded public evidence and safe
issue summaries. Role logic may consume bounded transient facts needed to advance the lifecycle. Checkpoints retain
the projected message and admitted public state. Sensitive fields such as source and command output stay out of
checkpoint history and public diagnostics.

A cancellation, timeout or unusable response after dispatch consumes the tool allocation. For a mutating operation,
that boundary means the effect may already have been accepted. Recovery rechecks authority and uses the exact
operation or receipt to reconcile the effect. The model cannot substitute an invented success or ask the runtime to
retry under a new operation identity.

For the two proposed Engineering writes, only the first can cross this boundary. If the reply to that write disappears, carry its workspace, operation, path and content digest into [candidate-write recovery](checkpointing_and_recovery.md#after-a-candidate-write-loses-its-reply). There is no second command waiting to run.

`tests/trader_agents/mcp/test_native_role_tools.py` verifies the actual SDK-to-adapter path, native tool binding and
in-memory and stdio dispatch with scripted model selection. It checks role, phase and scope denial, runtime attribution,
public evidence on success and application error, and possible effect accounting after cancellation or invalid results.
Model judgment and production checkpoint recovery have separate qualification checks.
