# Managed research, MCP, Console, and recovery journey

This page follows one research request from authored Python to a retained, reviewable result. It is deliberately a
cross-package workflow: package documents remain the authoritative reference for each contract, while this page shows
the hand-offs a contributor or Product Owner needs to understand. E1–E8 are illustrative demonstrations of these
capabilities, not shipped product features or scientific conclusions.

The boundary is simple: researcher code proposes bounded strategy or risk behaviour; Trader validates and runs that
behaviour; MCP and Console expose the operation with policy and durable lifecycle; agents may coordinate those tools
but cannot bypass them or acquire broker authority.

## Start with a task and an expected result

**Starting question:** can one named strategy/risk revision move from authored Python to a retained, reviewable
backtest without losing authority or evidence at a package boundary? **Expected result:** a source revision, admission
report, role-scoped request, durable job/run identity, terminal receipt, and reopenable artifacts—or a named blocker at
the first failed boundary.

The researcher supplies the question, data scope, source bundle, behavior cases, and interpretation. Trader supplies
bounded contexts, managed execution, immutable lineage, persistence, and failure states. A successful admission is not
an execution approval; a successful backtest is not paper/live approval. For the broader task map, see the
[task-led journeys](../journeys.md).

```mermaid
%% Source: docs/workflows/managed_research_operations.md; Scope: managed research request and recovery ownership
sequenceDiagram
    participant R as Researcher
    participant A as Agent or Console
    participant M as MCP envelope
    participant S as trader_research service
    participant W as Isolated worker
    participant J as Durable ResearchJob
    participant C as Core backtest / paper host
    R->>A: submit source, inputs, and bounded request
    A->>M: invoke role-scoped operation
    M->>S: validate owner, side effect, and payload
    S->>W: run behavior cases under resource bounds
    W-->>S: bounded output or blocker
    S->>J: retain immutable request and implementation lineage
    A->>J: claim with lease
    J->>C: execute admitted specification
    C-->>J: artifacts, events, metrics, or ambiguous outcome
    J-->>A: terminal receipt / reconciliation_required
    A-->>R: evidence and explicit limits
```

## 1. Author and admit custom Python

The authoring boundary accepts a source bundle, an entry-point name, representative behaviour cases, and resource
bounds. It stores the exact source and environment even when admission fails. A fix is a new immutable revision linked
to the prior one; the failed attempt is evidence rather than something silently overwritten.

The public service makes that policy explicit:

[`submit_python_revision`](https://github.com/JaredTambala/Trader/blob/main/src/trader_research/experiments/implementations/authoring.py)

<!-- verified: source-excerpt ../../src/trader_research/experiments/implementations/authoring.py -->
```python
@observed("research.admission")
def submit_python_revision(
    *,
    name: str,
    version: str,
    implementation_kind: str,
    bundle: PythonSourceBundle,
    factory_name: str,
    behavior_cases: Sequence[BehaviorCase] | None = None,
    artifact_store: ResearchArtifactStore,
```

For `strategy` and `risk_manager`, `behavior_cases` are normalized before source is registered. The service invokes
the isolated validator, which serializes the context and output, enforces the one-megabyte behaviour-output bound,
and compares repeated fresh-worker attempts. Pure `signal`, `composite` and `allocation` components instead require
exact retained meaning/formal/case references and a fresh authorized reservation. Their caller cannot supply a
replacement expected answer; the managed checker compares complete typed outputs with the independent case manifest.
The researcher owns the idea,
features, model fitting, and risk rationale. Trader owns bounded inputs, isolation, deterministic validation, and the
retained implementation report.

Admission is not execution. A passed validation reference is an input to a strategy/risk specification; it does not
place an order, prove alpha, or certify that a dataset is scientifically suitable.

## 2. Preserve MCP authority at the wire boundary

MCP does not expose arbitrary Python objects or an unscoped database handle. Every operation returns one envelope with
the command, owning agent identity, declared side-effect class, bounded data, artifact references, warnings, and
structured errors.

[`ToolEnvelope`](https://github.com/JaredTambala/Trader/blob/main/src/trader_mcp/protocol/contracts.py)

<!-- verified: source-excerpt ../../src/trader_mcp/protocol/contracts.py -->
```python
@dataclass(frozen=True)
class ToolEnvelope:
    """Stable MCP wire envelope around a research operation result."""

    ok: bool
    command: str
    agent_owner: str
    side_effect: SideEffect
    data: Mapping[str, Any] = field(default_factory=dict)
    artifacts: Mapping[str, Any] = field(default_factory=dict)
    warnings: Sequence[str] = field(default_factory=tuple)
    errors: Sequence[Mapping[str, Any]] = field(default_factory=tuple)
```

The operation registry resolves `agent_owner` and `side_effect` from the command. A caller cannot claim that a
broker-mutating or raw-SQL operation is a research read. The research configuration keeps broker mutation and raw SQL
disabled for the research surface. A tool failure remains an error in the envelope; it is not hidden in an agent
message or converted into a successful empty result.

## 3. Let Console and agents request durable work

Console and agent code submit an admitted research request rather than calling the backtest runner directly. The
durable job records the request digest, code and environment identities, idempotency key, attempt, lease, produced
artifacts, warnings, and blockers. It deliberately contains no prompts, credentials, hidden reasoning, or checkpoint
bytes.

[`ResearchJob`](https://github.com/JaredTambala/Trader/blob/main/src/trader_research/governance/orchestration/operations.py)

<!-- verified: source-excerpt ../../src/trader_research/governance/orchestration/operations.py -->
```python
@dataclass(frozen=True)
class ResearchJob:
    """Bounded public state for one durable operation attempt.

    Job state pins the immutable request and execution identities. It contains
    no prompts, credentials, provider payloads, hidden reasoning, or checkpoint
    bytes. A terminal or ambiguous record is append-only; a retry is represented
    by a new attempt under the same idempotency key after reconciliation.
    """

    job_id: str
    operation_kind: ResearchOperationKind
    request_ref: str
    request_digest: str
```

The Console worker claims queued work with a lease, derives a deterministic run identity from the job and request
digest, and renews the lease while the backtest runs. A lease loss is an ambiguous producer outcome, not permission to
retry blindly: the job becomes `reconciliation_required` until the operator establishes whether the run published
artifacts or broker effects.

[`ResearchJobWorker._prepare`](https://github.com/JaredTambala/Trader/blob/main/src/trader_console_api/worker.py)

<!-- verified: source-excerpt ../../src/trader_console_api/worker.py -->
```python
run_id = deterministic_research_run_id(job.job_id, job.request_digest)
identities = {"job_id": job.job_id, "attempt_id": str(job.attempt), "run_id": run_id}
```

This means a Console restart can inspect the same durable identity instead of silently creating a second run. A
successful terminal receipt is the hand-off to review; it is not an approval to deploy the strategy.

## 4. Keep agent authority below the platform boundary

The model-backed coordinator may choose which role-scoped MCP tool to call and may combine specialist artifacts. It
does not receive raw SQL, broker mutation, live-trading controls, or hidden scratchpad persistence. The agent docs and
MCP contracts are the detailed authority references; this workflow only describes the crossing point.

The practical rule for a new tool is: define its owner and side-effect class, expose a bounded request and response,
persist only reviewable artifacts, and test that an unallowed role cannot invoke it. If the operation is unavailable or
blocked, the coordinator returns the blocker to the human rather than inventing a result.

## 5. Recover paper execution before resuming

Paper execution has a separate recovery boundary from research admission. Startup and periodic reconciliation read the
broker account, open orders, fills, marks, and scoped local history until a stable baseline is available. Unknown or
moving evidence blocks readiness; no strategy evaluation or broker mutation occurs while the baseline is ambiguous.

The recovery function documents the invariant in its own contract:

[`recover_paper_account`](https://github.com/JaredTambala/Trader/blob/main/src/trader/runtime/account_recovery/core.py)

<!-- verified: source-excerpt ../../src/trader/runtime/account_recovery/core.py -->
```python
    """Build and persist a complete bounded startup baseline before strategy execution.

    Broker reads are repeated to detect moving account/order snapshots. Unknown
    outcomes and missing scope/history/marks block. Existing cumulative fills are
    installed over actual broker holdings, never applied to those holdings again.
    No broker mutation occurs. The caller owns subsequent lifecycle integration.
    """
```

If recovery finds an unknown order outcome, the operator reconciles it against broker truth and the durable event
history. A local clean-start or a newly created research run cannot certify that outcome. The evidence trail therefore
distinguishes `failed`, `ambiguous`, and `reconciliation_required` instead of flattening all three into “retry”.

## 6. Move the same strategy source through backtest, paper, and live hosts

The source boundary is portable, while the host evidence and authority differ:

| Host | Inputs and control | Persisted evidence | What a successful result means |
| --- | --- | --- | --- |
| Backtest | Cutoff-bound in-memory history, immutable specification, deterministic internal broker, declared costs and timing. | Signals, orders, fills, positions, metrics, assumptions, completion receipt, and research artifact lineage. | The declared simulation completed and can be reopened; it says nothing about venue fills. |
| Paper | Recovered scoped account, current marks/open orders, local history, operator controls, and the same `Strategy.evaluate` contract. | Broker order identity and responses, fills, portfolio snapshots, reconciliation and readiness events. | The account baseline was stable for the admitted cycle; it does not authorize live mutation. |
| Live | Separately configured live scope, broker authority, halt/reconciliation controls, and recovered account state. | The same causal order/fill/account evidence plus operator decisions and unresolved-outcome records. | The runtime observed and recorded broker effects; an uncertain response still blocks continuation. |

The strategy cannot choose a host or access its event store. `StrategyHost` validates the bounded context before risk;
the selected host owns broker and persistence behavior. A source that passes backtest admission must still pass the
paper/live account and control gates. See [the execution behavior atlas](../_packages/trader/behavior_atlas.md#scenario-3-strategyhost-is-the-authority-boundary-around-user-code)
for the source excerpt and [the operations runbook](../_packages/trader/operations.md) for operator commands.

## 7. Inspect, challenge, and reopen the evidence

**Starting question:** what can a reviewer establish from durable evidence without rerunning or silently widening the
study? **Expected result:** an exact artifact graph, explicit controls and limitations, and a human decision tied to the
same run identity.

Read the completion receipt only after the evidence drain reports success; `backtest.completed` alone does not prove the
research artifact was saved. Reopen the artifact and compare its source hash, data manifest, assumptions, implementation
revision, and event/run IDs. Challenge costs, delay, parameters, concentration, cohort membership, or estimator choice
using a declared comparison scope. Evaluation and Adversarial reports remain separate artifacts; `not_assessed` is a
visible state.

If a worker response is lost, inspect the durable job and producer evidence first. An expired lease, missing artifact,
or conflicting broker outcome stays `reconciliation_required`; a retry is a new attempt with the same request lineage.
The [E1–E8 profiles](../_packages/trader_research/demonstration_journeys.md) show the expected evidence and
researcher-owned limitation for each demonstration.

## What this journey proves, and what it does not

The complete journey proves that a named source revision can be admitted under bounded isolation, selected through a
role-scoped MCP or Console request, executed under a durable identity, and reopened through retained artifacts and
receipts. It gives an E1–E8 demonstration a teachable path from authored idea to reviewable run.

It does not prove a scientific result, realistic venue execution, calibrated forecasts, historical cohort validity, or
paper/live readiness. Those remain researcher-owned or explicitly qualified platform concerns. Read the [research
demonstration journeys](../_packages/trader_research/demonstration_journeys.md) and the [execution behaviour
atlas](../_packages/trader/behavior_atlas.md) alongside this page before interpreting a result.

## Verification references

- `tests/trader_research/experiments/implementations/` covers source admission, isolation, and bounded behaviour cases.
- `tests/trader_mcp/` covers envelope ownership, side-effect metadata, and rejected authority combinations.
- `tests/trader_console_api/` covers job claiming, lease renewal, terminal receipts, and reconciliation-required outcomes.
- `tests/trader/runtime/` covers paper startup recovery and fail-closed broker evidence.
- The strict MkDocs build and source-excerpt verifier are required when any cited contract changes.
