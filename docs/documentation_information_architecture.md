# Trader documentation information architecture

> **Historical documentation decision.** This design governed the earlier documentation rewrite. The reader model and vocabulary record that decision. The current publication structure is the [formal manual](manual/index.md).

This document defines the reader model, canonical vocabulary, page types, and
ownership rules for the Trader documentation site. It is a design record for the
documentation rewrite. It does not change runtime behavior or Python contracts.

The site should let a reader answer five questions in order:

1. What can Trader do for the task I have?
2. Which objects and data rules control that behavior?
3. Which steps do I follow to complete the task?
4. Where can I inspect the result, failure, and persisted evidence?
5. Which claims remain unqualified or unsupported?

E1–E8 are example research demonstrations used to show and qualify platform
capabilities. They are documented under journeys and research examples. They do
not define the top-level site structure.

## Reader model

The site has four primary readers. A page may have secondary readers, but each
page must name one primary reader and one question that the page answers.

| Reader | Immediate question | Evidence they need |
| --- | --- | --- |
| Product Owner | What user outcome does this capability support, and how strong is the evidence? | Current behavior, qualification level, limitations, and a path to the implementing source |
| Strategy researcher | How do I express an idea, run it, and inspect whether the result is useful? | Authoring example, input/output contract, timing rules, result evidence, and failure handling |
| Platform contributor | Which object owns this state and where does the call flow go? | Source excerpt, data structures, control flow, persistence boundary, and tests |
| Operator | How do I start, observe, stop, recover, or reconcile a run? | Commands, state transitions, logs, recovery conditions, and operational limits |

The reader model is task-led. Package ownership explains where an implementation
lives after the reader understands the task. It is not the first navigation
choice for a product or research question.

## Trader mental model

Trader accepts bounded market information, strategy code, account state, risk
configuration, and an execution host. A host evaluates the strategy at an
information cutoff, validates the returned output, applies risk and portfolio
rules, sends accepted orders to a broker implementation, and records evidence.
Backtest, paper, live, streaming, managed Python, and console paths use this
same sequence with different data and broker adapters.

```mermaid
%% Source: src/trader/strategies/decision.py; src/trader/strategies/result.py; src/trader/strategies/host.py; src/trader/risk; src/trader/event_store
%% Scope: bounded strategy evaluation through risk, broker execution, portfolio accounting, and persisted evidence
flowchart LR
    A[Market data and account snapshot] --> B[StrategyContext]
    C[Strategy source] --> D[StrategyHost]
    B --> D
    D --> E[StrategyOutput]
    E --> F[Risk admission]
    F --> G[Order and broker execution]
    G --> H[Portfolio state]
    D --> I[Signal and indicator evidence]
    F --> J[Risk evidence]
    G --> K[Order and fill evidence]
    H --> L[Run result and metrics]
```

The documentation must preserve these ownership boundaries:

- **Strategy code** reads the immutable context and returns bounded output.
- **StrategyHost** materializes context, validates output, persists strategy
  evidence, and attaches strategy evidence to candidate orders.
- **Risk** decides whether candidate orders may proceed and records its input
  and decision.
- **Broker and portfolio** apply execution, fills, fees, and account changes.
- **Event store and result readers** retain and expose the run lineage.
- **Operations** controls lifecycle, cancellation, restart, and reconciliation.

The host boundary is an authority boundary. A strategy does not receive an
`EventStore`, broker, mutable portfolio, SQL connection, or raw replay reader.

The current source implements this boundary in
[`StrategyContext`](https://github.com/JaredTambala/Trader/blob/main/src/trader/strategies/decision.py),
[`StrategyOutput`](https://github.com/JaredTambala/Trader/blob/main/src/trader/strategies/result.py), and
[`StrategyHost`](https://github.com/JaredTambala/Trader/blob/main/src/trader/strategies/host.py). The documentation rewrite
must describe those objects by their data and control responsibilities before
listing their package paths.

### Information time

`StrategyContext.as_of_ts` is the latest timestamp whose information may be
visible to strategy code. Bars, training labels, and prediction observations
must be available at or before this timestamp. The persisted event model uses
`decision_ts` for the cycle and audit timestamp. These names describe the same
clock at different boundaries:

- `as_of_ts`: researcher-facing input cutoff;
- `decision_ts`: persisted cycle, order, fill, and audit field.

The distinction must appear wherever a page discusses lookback, labels,
predictions, replay, or future-data rejection.

### Scope and account

`evaluation_scope` is either `per_symbol` or `universe_snapshot`.

- `per_symbol` evaluates one symbol for each eligible event. The strategy sees
  one-symbol windows and the account remains shared across the run.
- `universe_snapshot` evaluates the configured symbols together only when the
  required synchronized coverage exists. One output may contain orders for
  multiple symbols and uses the same shared account snapshot.

`required_lookback` describes the maximum historical window the host may expose
for one evaluation. It does not grant access to an unbounded reader.

## Canonical vocabulary

The following terms have one meaning in active documentation. A page may use a
shorter phrase after defining the term, but it must not introduce a competing
name for the same object.

| Term | Meaning | Owner or source |
| --- | --- | --- |
| Strategy | A run-scoped object with `strategy_id`, `evaluation_scope`, `required_lookback`, and `evaluate(context)` | User code and maintained implementations; `src/trader/strategies/decision.py` |
| StrategyContext | Immutable bounded input for one evaluation: cutoff, symbols, scope data, account snapshot, labels, and provider inputs | `StrategyHost` materialization |
| StrategyOutput | Validated bounded result containing candidate orders, signals, prediction observations, and diagnostics | Strategy returns it; host revalidates it |
| SignalObservation | One finite signal value with optional symbol, target quantity, provenance, and indicator observations | Strategy output; host persistence |
| StrategyHost | Execution boundary that builds context, calls `Strategy.evaluate`, validates output, and hands candidate orders to risk | Core runtime |
| evaluation scope | The symbol grouping used for one strategy evaluation: `per_symbol` or `universe_snapshot` | Strategy declaration and host |
| information cutoff | The latest timestamp visible to strategy code | `StrategyContext.as_of_ts` |
| candidate order | An order intent returned by a strategy before risk admission | `StrategyOutput.orders` |
| risk admission | The risk pipeline's decision to accept, modify, or reject candidate orders | Risk managers and risk pipeline |
| order | An accepted or submitted broker instruction with lifecycle state | Broker and event store |
| fill | A broker execution result applied to portfolio accounting | Broker, portfolio, and event store |
| portfolio state | Account cash and positions used as an immutable strategy input or mutable host-owned accounting state | `PortfolioState` and `Portfolio` |
| run | One configured execution lifecycle with stable strategy, risk, and broker configuration | Runtime and event store |
| cycle | One timestamped strategy/risk/execution evaluation inside a run | Cycle coordinator and run events |
| evidence | Persisted, inspectable records that connect inputs, strategy output, risk decisions, orders, fills, positions, and metrics | Event store and result readers |
| recovery | Reconciliation and restart behavior that restores a run from persisted state and external broker evidence | Runtime operations |
| qualification | The strongest evidence level established for a behavior: none, focused, integration, or controlled | Product state and qualification docs |

### Terms that require context

`signal`, `order`, and `decision` are overloaded in the repository. Active pages
must qualify them when the distinction matters:

- use **signal observation** for a bounded strategy-produced value;
- use **candidate order** before risk admission and **order** after admission or
  submission;
- use **strategy evaluation** for the call to `Strategy.evaluate`;
- use **risk decision** for a risk manager's accept/reject/modify result;
- use **cycle** for the persisted runtime event that groups the evaluation and
  execution work.

`DecisionStrategy`, `DecisionContext`, and `DecisionResult` are historical names
from the migration. They must not appear in new supported authoring or journey
documentation. Historical pages may mention them only when explaining a dated
migration and must link to the current contract.

## Page types and contracts

Each canonical page has one page type, one primary reader, one reader question,
one owning source boundary, and one defined relationship to journeys.

### Start here

**Reader:** new contributor, researcher, or Product Owner.

**Question:** What is Trader and where should I begin?

**Must contain:** a technical account of the ecosystem, the execution foundation, research and its access points. End with the two task-based tutorials in [Getting Started](workflows/getting_started.md). One reader verifies the Console connection; another reopens the stored signals from a Python replay. The [source index](documentation_index.md) retains contributor and publication conventions.

**Must not contain:** a package inventory or a full API listing.

### Concept

**Reader:** anyone who needs a stable meaning for an object or rule.

**Question:** What does this object mean and who owns its state?

**Must contain:** purpose, data fields, invariants, ownership, source excerpt,
normal call sequence, failure behavior, and links to affected journeys.

**Must not contain:** a step-by-step operational procedure or a complete module
reference.

### Journey

**Reader:** a person trying to complete a task.

**Question:** What do I do, what should happen, and where do I inspect it?

**Must contain:** trigger, prerequisites, concrete inputs, ordered steps, code
or command example, expected outputs and evidence, failure and recovery path,
limitations, and links to concepts and implementation sources.

### Architecture

**Reader:** contributor or reviewer of system behavior.

**Question:** How do components exchange data and authority across a path?

**Must contain:** component diagram, ownership, control flow, state changes,
persistence writes, concurrency or waiting points, restart behavior, and source
links. Each diagram must be followed by prose that names the data crossing each
edge.

### Reference

**Reader:** someone who already understands the concept and needs exact syntax.

**Question:** What are the fields, options, signatures, and schemas?

**Must contain:** exact contract, defaults, validation, examples, and generated
or source-owned reference links.

### Operations

**Reader:** operator or developer running a service.

**Question:** How do I start, observe, stop, recover, or reconcile this path?

**Must contain:** prerequisites, commands, state transitions, structured log
fields, health checks, failure conditions, recovery procedure, and data-loss or
duplicate-work limits.

### Research method and example

**Reader:** researcher or reviewer of a demonstrated method.

**Question:** What research question does this example address, and what does
the evidence establish?

**Must contain:** hypothesis or question, data and timing assumptions, strategy
and risk construction, execution path, result artifacts, robustness limits,
reproducibility instructions, and a clear statement that the example does not
establish unsupported scientific or deployment claims.

### Capability status and history

**Reader:** Product Owner, reviewer, or maintainer checking current truth.

**Question:** What is implemented, qualified, partial, deferred, or retired?

**Must contain:** status dimensions, date reviewed, evidence links, known
limitations, and migration or retirement references. Historical descriptions
must be separated from current behavior.

## Reader-task acceptance scenarios

These scenarios will become the validation targets for the later rewrite. D1
defines the expected answer; D8 will test whether a reader can find it.

| Task | Entry page | Reader can identify | Required evidence | Failure or limit |
| --- | --- | --- | --- | --- |
| Author a strategy | Start here → Strategy journey | `StrategyContext`, `evaluate`, scope, bounded output | Runnable strategy example and source contract | Future data, invalid output, and unsupported scope |
| Run a backtest | Start here → Backtest journey | run, cycle, timing, risk, broker, portfolio | Run ID, orders, fills, positions, metrics, logs | Missing bars, rejected orders, failed persistence |
| Inspect a result | Backtest journey → Evidence concept | event lineage from strategy output to account state | Signal, indicator, risk, order, fill, position, and metric records | Partial evidence or unavailable result reader |
| Challenge a result | Research methods → Robustness journey | control, held-out boundary, trial identity, claim limit | Reproducible comparison and review artifact | Not assessed, unsupported model, or insufficient data |
| Recover a run | Operations → Recovery journey | persisted state, broker reconciliation, restart boundary | Logs, reconciliation decision, resumed or failed state | Duplicate work, stale broker state, or missing evidence |
| Use managed Python | Strategy journey → Managed execution | serialized context/output and authority boundary | Admission record, worker result, host evidence | Resource limit, cancellation, validation failure |
| Understand E1–E8 | Research methods → Demonstration profiles | which platform capability the example exercises | Example-specific inputs, artifacts, and qualification | Example does not prove full programme readiness |

## Canonical ownership and migration rules

Repository content remains the technical authority. Notion records work status,
dependencies, and delivery evidence. The rendered MkDocs site is a view over
repository sources.

Ownership follows the boundary that controls the behavior:

- root `docs/` owns cross-package concepts, workflows, product state, and
  repository-wide standards;
- `src/<package>/docs/` owns package internals, package APIs, and package
  tutorials;
- `examples/` owns runnable example code, with its explanation in the closest
  journey or package tutorial;
- generated API pages expose signatures and docstrings but do not replace
  concept or journey explanations;
- `docs/history/` owns retired descriptions and migration records.

For each existing page, the migration map must choose one disposition:

1. retain as the canonical page when its reader question and ownership are
   correct;
2. merge into a concept or journey page when it duplicates an explanation;
3. split when one page serves multiple reader questions;
4. rehome to reference or operations when its content is exact syntax or
   operational procedure;
5. label as history when it explains a retired implementation;
6. retire when no supported claim or navigation need remains.

The rewrite preserves verified source excerpts, runnable examples, diagrams,
anchors, and package ownership. It moves those evidence assets after deciding
which reader question they answer. It does not copy prose into a second source.

## Evidence required for a complete page

A page is complete when a reader can:

- state the normal input and expected output;
- name the object that owns each mutable state change;
- follow the call order through the relevant source;
- explain one meaningful validation or runtime failure;
- locate persisted evidence and the test or example that supports the claim;
- identify the current limitation and qualification level.

The repository documentation checks prove syntax, links, source-excerpt fidelity,
diagram validity, executable examples, notebooks, packaging, and wheel contents.
The architecture initiative adds reader-task checks to prove that the navigation
and page composition answer the scenarios above.

## Design decisions recorded by D1

- Reader intent is the primary navigation key; package boundaries remain
  ownership metadata and reference destinations.
- The Strategy/StrategyContext/StrategyOutput/StrategyHost contract is the
  vocabulary for authoring and execution documentation.
- `as_of_ts` describes the strategy information cutoff; `decision_ts` describes
  the persisted runtime event timestamp.
- E1–E8 are research demonstrations and examples of capability.
- Current behavior, qualification, limitations, proposals, and history use
  separate page sections and navigation destinations.
- A page requires both source-backed explanation and reader-task evidence.

