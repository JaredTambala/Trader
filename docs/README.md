# Trader documentation and contributor index

For a technical introduction, read [What is Trader?](start_here.md). To open the Console or run a local replay, choose a [Getting Started tutorial](workflows/getting_started.md).

Documentation is owned at the same boundary as the code it explains. Package internals live beside and ship with their
package; repository docs cover only relationships and workflows that cross package boundaries.

## Published documentation site

The MkDocs site is built from this repository and the package-owned Markdown under `src/*/docs`, plus each package README. `docs/_packages/` exposes those canonical files through symlinks so the site has one source for every package page. Build it locally with `uv run mkdocs build --strict`; Read the Docs uses [`.readthedocs.yaml`](https://github.com/JaredTambala/Trader/blob/main/.readthedocs.yaml) and the pinned [documentation requirements](requirements.txt). Because package Markdown keeps repository-relative links, the CI job follows the build with `uv run pytest tests/cross_package/documentation/test_package_documentation.py -q`. Its link/anchor verifier resolves local paths and Markdown headings from the canonical root and package sources without rewriting or copying prose.

## Planning and delivery

Notion is the source of truth for development work intake, assignment, priority, dependencies, and progress. Trader
uses continuous flow rather than required sprints:

- [Trader Development Hub](https://app.notion.com/p/3d0e5fade83181129bdcd5d08f1e3e1b)
- [Trader Development Roadmap](https://app.notion.com/p/d1453b7a4da6468babead2a5cda7ef84)
- [Trader Work Items](https://app.notion.com/p/31131085ffc54c329f25445843e9ac52)

The repository remains authoritative for architecture, technical design, functional behavior, contracts,
implementation documentation, tests, and executable evidence. Notion records the work and its delivery state without
replacing those technical sources.

## Documentation quality gate

The documentation contract is enforced in CI by the [quality-gate workflow](documentation_quality_gate.md). Every
check runs against the current source rather than a copied site tree: MkDocs builds the navigation and generated API
pages, the package suite resolves links and anchors and executes declared examples, the Mermaid verifier checks source
diagrams, notebook tests execute tutorials from temporary copies, and the wheel verifier checks the packaged docs.
The pull-request guard also requires a changed owning page, README, notebook, diagram, or executable example when
Python behavior under `src/` changes. This records the documentation decision at the same boundary as the code.

Exploratory studies live in the repository’s [research notebook directory](https://github.com/JaredTambala/Trader/tree/main/notebooks/research). They are run from a checkout and are separate from the package tutorials shipped in the wheel.

## Package documentation

- [`trader`](_packages/trader/README.md): core platform and runtime
- [`trader_standard`](_packages/trader_standard/README.md): maintained implementations
- [`trader_research`](_packages/trader_research/README.md): deterministic research capabilities
- [`trader_mcp`](_packages/trader_mcp/README.md): MCP tools and contracts
- [`trader_agents`](_packages/trader_agents/README.md): multi-agent coordination
- [`trader_mlflow`](_packages/trader_mlflow/README.md): MLflow inference adapter
- [`trader_console_api`](_packages/trader_console_api/README.md): Trader Console HTTP application boundary

Each package provides a README, architecture, tutorial, and usage reference. Focused pages are linked from its README.
Runnable Python examples use doctest-compatible form; executable shell fences name their verifier; selected notebooks are
output-free and executed in temporary copies during documentation tests.

## Exposition standard

Write for a reader with a particular question. Decide what they should be able to explain, predict, find or do
after reading the page. Name the prerequisites for that task and introduce each new idea at the point the reader
needs it. For example, a recovery procedure needs to establish what evidence survives a failure before asking the
operator to interpret that evidence. The order in which the software was built rarely supplies that sequence.

A section should advance the reader from one state of understanding to another. Explain why a mechanism is needed,
what it depends on and what consequence leads to the next idea. A paragraph that jumps from a requirement to a class
name may be missing the decision that connects them. Supply that decision when evidence establishes it. Where the
rationale is unknown, say so. Keep meaningful qualifications beside the claims they limit. Preserve the technical
steps a competent reader needs, even when that requires more space.

Match the form to the task. An explanation develops a mental model, a specification defines a contract, a reference
supports lookup, a procedure guides action, a rationale explains a documented choice and a verification record
states what was checked. Link to the canonical owner when the reader changes tasks. Use diagrams, tables, examples
and definitions when they expose a relationship, decision or rule more clearly. The
[documentation information architecture](documentation_information_architecture.md) describes Trader's reader model.

Separate implemented behaviour, enforced guarantees, design intent, assumptions or prerequisites, observations
verified under stated conditions, and proposed or incomplete capabilities. For example, a test of one recovery
path supports a claim about that case. A guarantee covering every caller needs evidence of enforcement at the
relevant boundary. Preserve authority limits, resource bounds, edge cases, failure and recovery semantics when
moving or shortening material. Record conflicting sources and uncertainties for review.

### Explaining an implementation

Implementation documentation must teach a contributor and the Product Owner how the system works. Assume the reader
knows Python but has not seen Trader's abstractions. Start with the user outcome and a concrete situation, introduce
the relevant objects, and follow the actual control flow. Explain a technical term when it first becomes necessary.
Maintain that level of explanation through persistence, failure handling, recovery and shutdown; these are often the
parts where an incorrect mental model causes the most damage.

For each important mechanism, introduce the problem it solves, show a short relevant excerpt from the actual source,
then explain what the reader should notice. Identify the inputs and meaningful variables, who owns or mutates state,
the order of calls, and what the caller receives. Explain consequential branches, waits and failures using a concrete
example. Connect a performance claim to the work eliminated and the work that still happens. A list of class names,
guarantees or source links is a navigation aid, not an explanation of their implementation. A code dump without this
exposition is also insufficient.

Keep excerpts small enough to discuss in full. Quote contiguous production statements verbatim, preserving internal
indentation; common leading indentation may be removed for readability. Link the source file visibly and name the
enclosing function or class. If two separated passages matter, quote them separately and explain the intervening work.
Do not insert ellipses or rewrite production code and present it as a real excerpt. Label arithmetic examples,
schematic pseudocode and runnable user examples according to what they actually are.

Source excerpts use a `python` fence immediately preceded by `<!-- verified: source-excerpt relative/source.py -->`,
where the source path is relative to the document. They are reading material, not standalone programs.
`test_executable_fences_are_declared` in `tests/cross_package/documentation/test_package_documentation.py` checks that
each quoted passage still occurs in its named source. The verifier's negative cases live in
`tests/cross_package/documentation/test_source_excerpts.py`. Runnable Python examples still use `pycon` and `doctest`;
this distinction must not be used to exempt invented examples from execution.

Review the explanation alongside the code whenever behavior changes. Check the middle and end of the document as
carefully as its introduction, and replace stale explanations in place. A passing excerpt check proves quotation
fidelity, not that the excerpt is representative, the prose is correct, or a newcomer can follow it. Reviewers must
also ask whether the reader can predict a normal outcome, explain a failure, and locate the implementing code.
Use the [runtime walkthrough](_packages/trader/runtime_hot_path_and_reconciliation.md#hot-path-overview) as the
worked application of this standard; other pages are not certified by that example.

### Maintaining an explanation

When behaviour or evidence changes, identify the affected concept, contract, mechanism, guarantee or qualification.
Read the surrounding argument and the dependent reader paths. Decide whether a local correction suffices or whether
the new prerequisite changes the sequence of the explanation. Integrate the change where the reader first needs it.
Keep delivery chronology in history unless it explains a current decision. Check both the old qualifications and the
new claims against their sources. Record the scope, semantic changes, evidence and limitations on the work item.
Use the [diagnostic and independent review method](documentation_quality_gate.md#diagnostic-review) for substantial
revision and the applicable criteria for routine changes.

## Cross-package documentation

- [Documentation information architecture](documentation_information_architecture.md)
- [Documentation migration map](documentation_migration_map.md)
- [Historical documentation surface inventory (superseded)](documentation_surface.md)
- [Documentation reconciliation report](documentation_reconciliation.md)
- [Documentation quality gate](documentation_quality_gate.md)

- [System architecture](system_architecture.md)
- [Repository and test architecture](test_architecture.md)
- [Product state](product_state.md)
- [Product intent](product_intent.md)
- [Environment and local services](environment.md)
- [Console local demo](_examples/console_demo/README.md) and [frontend application](_packages/trader_console/README.md)
- [Apache Superset local evaluation](_examples/superset_demo/README.md)
- [Getting started workflow](workflows/getting_started.md)
- [Research workflows](workflows/research.md)
- [Research and agent operations](workflows/research_operations.md)
- [Concurrent development harness](development_harness.md)
- [Python code quality](python_code_quality.md)
- [Functional refactoring control](functional_refactoring_control_document.md)
- [History](history/README.md)

## Ownership rule

A topic has one canonical owner. Root pages link to package details instead of copying them. New behavior is incomplete
until its owning usage guide and executable examples are updated, its tutorial reflects changes to the normal user
journey, and its architecture records changes to boundaries, dependencies, state, persistence, or control flow.
Architectural elements are named by responsibility, never by delivery checkpoint codes.

For each platform work item, name the owning documentation sections before implementation and review them alongside
the code. Completion evidence must identify the changed reference and executable examples, the tutorial changes for
any new normal workflow, and the architecture/schema changes for new boundaries or persisted state. If a category is
unaffected, record the specific reason. Run the documentation and example checks required by `AGENTS.md` and record
their exact commands and results on the work item before marking it Done. Documentation is part of the feature's
acceptance, not deferred cleanup. Keep implemented behaviour, known limitations and proposed capabilities distinct.
