# Agent-To-MCP Integration

The code-side boundary is the `trader_agents.mcp` package: `catalogue.py` describes admitted tools, `policy.py`
authorizes proposals, `runtime.py` binds trusted context and normalizes observations, and `client.py` owns transport.
These modules consume the lower `trader_mcp` catalogue/protocol contracts; `trader_mcp` never imports Agents.

`RoleScopedMcpRuntime` is the sole capability execution route. Before the model sees tools, it intersects the code-owned
catalogue with role policy, session approvals, phase, current lifecycle, and remaining budget. It also loads live MCP
tool descriptions and requires exact compatible schemas.

Model-facing schemas also expose the active component scope. After Engineering verifies its canonical brief,
`research_search_implementations` requires `implementation_kinds` to be the singleton kind from that brief. The
transport retains its general catalogue schema, and authorization still rejects a missing or changed kind. A model
may change text, capability and admission filters within that scope; it cannot broaden the component category.

A model emits `ToolCallProposal`; it never holds a callable tool object. Runtime code binds trusted values the model
must not choose, including build-contract requirements, actor/requester attribution, and replay-safe operation IDs. The
policy returns an `AuthorizedToolCall`, the persistent stdio client dispatches it, and the returned envelope becomes a
bounded `ToolObservation`.

For component Engineering, `coding_create_workspace` excludes `attempt_id` and `build_contract_id` from the model
schema. Runtime binding uses the verified delegation and component request before normal policy and transport
validation. Any supplied identity, including a matching one, fails with `runtime_owned_workspace_custody`. The direct
MCP transport and general strategy-research contract retain their explicit fields. This projection changes custody
metadata only; it neither supplies source nor authorizes construction without the current human grant.

For `data_create_research_snapshot`, the model-facing schema excludes `requested_by` and `actor` and rejects
their presence. The model selects the scope and whether to retain evidence. `_bind_runtime_operation` adds
`requested_by=session.session_id` and `actor="Data Research Agent"` from trusted context before the existing
scope, delegation and mutation policy runs. The transport still requires both fields, so ordinary MCP clients
keep their explicit attribution contract. Agent proposals supplying either field fail with
`runtime_owned_attribution`, including values that happen to match; there is no second caller-owned mode.
This is metadata binding, not a correction of model-selected research scope or action. The original proposal and
cached transport schema remain unchanged. The model contract is pinned by Data-v8 and tool-policy-v8.

Tool observations retain command, owner, side effect, success, a bounded summary, canonical references, warnings, and
errors. Oversized or sensitive fields do not enter model context or checkpoints. Provider secrets remain in the MCP
server process.

Transport loss after a mutation is an ambiguous state, not proof of failure. The specialist must use a permitted
reconciliation read keyed by the runtime-bound operation ID. Accepted mutations are never replayed solely because a
LangGraph node restarted.

Diagnostic propagation uses the public `trader_mcp.protocol.diagnostics` contract, alongside the existing catalogue
and envelope contracts. Per-call metadata is captured by both stdio clients and validated by the server; it is never
part of a proposed tool argument or policy decision. See the MCP [metadata contract](../../trader_mcp/docs/contracts.md#diagnostic-request-metadata).
