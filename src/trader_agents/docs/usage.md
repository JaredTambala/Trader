# Agent Runtime Usage Reference

## Public Python lifecycle

`runtime_from_environment()` builds the exact configured system. `AgenticResearchRuntime` provides asynchronous
`start(session)`, `resume(session, response)`, `inspect(session)`, and `cancel(session, cancellation)` methods. The
runtime also exposes `interrupt(session, interruption)` for an owning-operator pause at a checkpoint boundary. The
session is an immutable `trader_research.governance.ResearchSession`, normally loaded through its canonical MCP
reference rather than constructed ad hoc.

Application callers should import stable public types and lifecycle functions from `trader_agents`. Contributors who
need an internal extension seam should use its canonical responsibility path—for example,
`trader_agents.model_runtime.client.LlmClient` or `trader_agents.mcp.client.McpToolClient`. Flat implementation-module
imports are intentionally unsupported; source moves do not leave aliases behind.

### Competing workers and connection loss

Use `open_postgres_checkpointer()` when composing a PostgreSQL runtime yourself. `runtime_from_environment()`
already uses it. Each mutating call holds process ownership until the invocation finishes or reaches an operator
interrupt. `SessionWriterBusyError` means another process still owns the session: inspect it and wait for that owner
to stop. `SessionWriterLostError` means this invocation cannot continue; inspect from a new runtime before recovery.
Neither error grants permission to repeat an ambiguous provider mutation. A remote cancel/interrupt fails busy while
another process owns the session; it does not force ownership away from that process.

The public error types can be handled explicitly:

<!-- verified: doctest -->
```pycon
>>> from trader_agents import SessionWriterBusyError, SessionWriterLostError
>>> issubclass(SessionWriterBusyError, RuntimeError)
True
>>> issubclass(SessionWriterLostError, RuntimeError)
True
```

## CLI

<!-- verified: offline-shell tests/cross_package/documentation/test_package_documentation.py::test_declared_shell_examples -->
```bash
trader-agent --log-level INFO --log-format human --help
```

The CLI is lifecycle control, not a free-form chat shell. It emits public JSON-safe results or interrupts and never
prints hidden model reasoning. Final result JSON is written to `stdout`; runtime and child MCP events are written to
`stderr`. Preserve the same session, operator, model-profile, program, tool-catalogue, and checkpoint identities on
recovery.

After a lost response, reopen the exact session in a new runtime process and call `inspect` before deciding whether
to retry. The checkpoint must match the original session content and runtime pins. Retrying `start` against an already
terminal checkpoint returns the persisted result without a second terminal event; a changed operator, scope, budget,
or root branch is rejected before public state is returned.

`--log-level INFO` is the default narrative. `--log-level DEBUG` adds model receipt/schema, policy admission,
scheduling, budgets, and checkpoint saves. Select `--log-format human` for direct reading or `--log-format json` for
one common backend envelope per line. CLI values take precedence over `TRADER_LOG_LEVEL` and
`TRADER_LOG_FORMAT`; the runtime passes the resolved values to each MCP subprocess.

Keep machine results and diagnostic events separate during a real run:

```text
uv run trader-agent --log-level DEBUG --log-format json run \
  --session /absolute/path/to/session.json \
  > result.json 2> agent-events.jsonl
```

Use `pytest -s` for uncaptured live logs or `--capture=tee-sys` when contract-test output should be both displayed and
retained by pytest.

## Public observability contract

Use the event builder rather than assigning level or authority at a call site. The semantic event name fixes those
values, while the caller supplies the runtime clock, process-local sequence, and exact correlation identities.

<!-- verified: doctest -->
```pycon
>>> from datetime import UTC, datetime
>>> from trader_agents import (
...     AgentEventCorrelation,
...     AgentEventName,
...     build_agent_observability_event,
... )
>>> correlation = AgentEventCorrelation(
...     session_id="session-1",
...     branch_id="branch-1",
...     role="research_coordinator",
...     program_id="research-coordinator-v1",
...     model_profile_id="ollama-lfm25-8b-json-v1",
...     tool_catalog_id="first-agentic-slice-v1",
...     process_instance_id="worker-1",
... )
>>> event = build_agent_observability_event(
...     name=AgentEventName.SESSION_STARTED,
...     timestamp=datetime(2026, 9, 3, 12, tzinfo=UTC),
...     sequence=1,
...     correlation=correlation,
...     fields={"operation": "start"},
... )
>>> (event.name.value, event.level.value, event.authority.value)
('agent.session.started', 'info', 'diagnostic')
>>> event.to_dict()["timestamp"]
'2026-09-03T12:00:00Z'
```

For agent and MCP values, build `fields` with the matching `project_*` function rather than `model_dump()`. The
projectors accept `ProjectionDetail.INFO` or `ProjectionDetail.DEBUG`; both apply the same recursive redaction and size
limits. `NoOpObservabilityEventSink` and `RecordingObservabilityEventSink` are available for isolated composition and
tests. `ConsoleObservabilityEventSink` is the production console adapter. A shared `AgentEventEmitter` supplies the
process identity, event clock, and ordered sequence; callers supply semantic correlation and projector output.

For a controlled qualification fixture, compose `RetainedTrajectorySink` as the event sink and call
`retain_checkpoint(state, process_instance_id=...)` with each complete checkpoint read. The sink stores only detached
public projections. Pass `storage_path="/tmp/trajectory.json"` when the fixture must survive process replacement; each
successful append atomically replaces that JSON document, and a new process can construct another sink with the same
path. Query a session or branch with `query(...)`, then call `verify_retained_trajectory(...)` to check identity pins,
concurrent branch ownership, process-restart markers, redaction, and terminal decision lineage. This local retention
boundary is qualification evidence; it does not replace canonical artifact or decision persistence.

For UJ-09 review, compose a graph from those retained identities and exact
artifact revisions. The verifier keeps missing and negative evidence visible:

<!-- verified: doctest -->
```pycon
>>> from trader_agents import EvidenceNode, EvidenceStatus, SessionEvidenceGraph, verify_session_evidence_graph
>>> node = EvidenceNode(
...     artifact_type="backtest_run", artifact_id="run-1", revision=1,
...     status=EvidenceStatus.AVAILABLE,
...     uri="research://postgres/backtest_run/run-1", domain_owner="Experiments",
...     branch_id="branch-root", claim_scope={"run_id": "run-1"},
... )
>>> graph = SessionEvidenceGraph(
...     session_id="session-1", session_digest="a" * 64,
...     branch_ids=("branch-root",), nodes=(node,), run_id="run-1",
... )
>>> verify_session_evidence_graph(graph)["verdict"]
'complete'
```

For an exact review, pass the named `node.key` values and a trusted reader that
performs `load_artifact_record(type, id)` and normalizes the record's public
identity and assessment facts to `ResolvedReviewArtifact`. Pass the expected
scope and strategy version to `resolve_session_review_evidence`. A newer
canonical revision returns `stale`; it never replaces the named graph revision.
Keep complete artifact payloads in the research store. This qualification API
does not record a human decision.

After resolving the named nodes, a human decision may include
`SessionReviewLink(session_id, session_digest, graph_digest, review_node_keys)`
with those exact node keys. The research decision writer and Console adapter
then pin canonical review hashes and session/revision identity. `reject` has no
successor; `refine` and `continue` require a bounded next experiment. Reopen
the immutable decision by artifact ID and compare its graph digest before
using the retained graph as evidence for another action. Agent identities
cannot issue the human command.

## Required services

- Ollama serving the exact admitted `lfm2.5:8b` digest
- local stdio `trader_mcp` configured for the required capability flags
- canonical research Postgres with the required role separation
- separate LangGraph checkpoint Postgres/role
- digest-pinned Docker image for Strategy work when coding is permitted
- optional MLflow tracking sink for redacted lifecycle traces

See the root [environment guide](../../../docs/environment.md) and [research operations](../../../docs/workflows/research_operations.md).

## Safe embedding

Tests may inject a `StaticJsonLlmClient`, fake MCP client, in-memory checkpointer, and recording trace sink. Those are
explicit test compositions and never substitute for required production dependencies. Use them to prove contracts and
graph behavior, not provider behavior or controlled qualification.

### Following a tool call across processes

Join `correlation.call_id` (also the tool operation ID), session, branch and optional delegation/attempt across agent,
MCP and research records. Agent semantic names and typed recording/MLflow events are retained. Console uses
`trader_logging.LogConfig` and `resolve_config`; the old package-specific configuration classes and settings have
been removed. Standard severity thresholds are available in both environment and CLI settings.
The console projection carries bounded scalar facts, counts, up to four short evidence/code previews and an omitted-field count; it excludes model summaries,
argument/result payloads and exception prose. Full typed safe projections remain available in recording and trajectory
sinks. Logs do not replace retained research evidence or grant a tool authority.

Verification: `tests/cross_package/workflows/test_mcp_runtime_diagnostics.py` exercises admitted agent policy, a real
stdio subprocess and a real research inventory failure. `tests/trader_agents/observability/test_console_delivery.py`
checks common rendering and preserves the typed fan-out contract. This does not qualify model-driven research.
