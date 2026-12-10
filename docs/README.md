# Trader documentation and contributor index

Read [Trader as a research ecosystem](manual/index.md) and [Getting Started](manual/getting-started.md) for the formal manual. This checkout index also serves contributors.

## Published documentation site

MkDocs and Read the Docs publish only `docs/manual/`. Its package directories mount the owning package’s `docs/formal/` sources. The site contains the ecosystem introduction, a researcher’s Getting Started guide and eight package manuals. Each manual explains concepts, architecture and functions, then links to an API reference generated from the public source. Build with `uv run --group docs mkdocs build --strict`. The publication test checks the actual HTML, local links, search and sitemap.

Older pages remain available for engineering and research in the checkout. The [page disposition register](../plans/documentation_reconstruction/packages/TRD-873-page-status.tsv) identifies the former public pages that are Work In Progress and those outside the formal scope. Plans, capability status and the numbered experimental campaigns belong outside the published manual.

## Planning and delivery

Notion holds the [product vision](https://app.notion.com/p/432e5fade83181db8348f4d6b556bbb5), [functional requirements](https://app.notion.com/p/432e5fade83181b9b2b1f8b7714707e2), delivery timelines and Product Owner decisions. Use the development hub, roadmap and work items to find priorities, dependencies and progress. Work proceeds in continuous flow without a required sprint assignment.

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
When a pull request changes Python source under `src/` outside docs and tests, the guard looks for a qualifying Markdown, notebook, Mermaid or reStructuredText path in the diff. Reviewers check that the change explains the behavior in the owning documentation.

Exploratory studies live in the repository’s [research notebook directory](https://github.com/JaredTambala/Trader/tree/main/notebooks/research). Run these studies and the package tutorial notebooks from a checkout. The wheel includes formal Markdown for the seven Python packages and selected runtime resources, including the agent glossary and reviewed skill.

## Package documentation

- [`trader`](../src/trader/README.md): core platform and runtime
- [`trader_standard`](../src/trader_standard/README.md): maintained implementations
- [`trader_research`](../src/trader_research/README.md): deterministic research capabilities
- [`trader_mcp`](../src/trader_mcp/README.md): MCP tools and contracts
- [`trader_agents`](../src/trader_agents/README.md): multi-agent coordination
- [`trader_mlflow`](../src/trader_mlflow/README.md): MLflow inference adapter
- [`trader_console_api`](../src/trader_console_api/README.md): Trader Console HTTP application boundary
- [Trader Console](../apps/trader-console/README.md): browser application

Each Python package provides a README, architecture, tutorial and usage reference. Console contributors can use the [browser manual](../apps/trader-console/docs/formal/index.md) and [generated client reference](../apps/trader-console/docs/formal/api.md).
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
Use the [runtime walkthrough](../src/trader/docs/runtime_hot_path_and_reconciliation.md#hot-path-overview) as the
worked application of this standard; other pages are not certified by that example.

### Maintaining an explanation

When behaviour or evidence changes, identify the affected concept, contract, mechanism, guarantee or qualification.
Read the surrounding argument and the dependent reader paths. Decide whether a local correction suffices or whether
the new prerequisite changes the sequence of the explanation. Integrate the change where the reader first needs it.
Keep delivery chronology in Notion. Date technical evidence when the date identifies the revision or run it describes. Check both the old qualifications and the
new claims against their sources. Record the scope, semantic changes, evidence and limitations on the work item.
Use the [diagnostic and independent review method](documentation_quality_gate.md#diagnostic-review) for substantial
revision and the applicable criteria for routine changes.

## Cross-package documentation

Start with [System architecture](system_architecture.md) for package boundaries and [Product State](product_state.md) for implementation, qualification and availability. Each capability claim has a scope and evidence revision. The [environment guide](environment.md) covers local services. The [Console demo](../examples/console_demo/README.md) and [Superset evaluation](../examples/superset_demo/README.md) describe their own setups.

Contributors use the [development harness](development_harness.md), [test architecture](test_architecture.md), [Python contributor standard](python_code_quality.md), [refactoring control](functional_refactoring_control_document.md) and [documentation quality gate](documentation_quality_gate.md). The [research agent designs](../plans/agent_designs.md) identify accepted responsibilities and proposals. Each design records its own decision status.

The earlier [Getting Started workflow](workflows/getting_started.md), [research workflows](workflows/research.md) and [research operations](workflows/research_operations.md) remain available for checkout work. Before reusing an earlier passage in the manual, check its [editorial disposition](../plans/documentation_reconstruction/packages/TRD-873-page-status.tsv) and the owning implementation.

## Historical decisions and open reviews

The [history index](history/README.md) collects earlier platform and research decisions. The [documentation estate inventory](../plans/documentation_reconstruction/inventory.md#december-2026-checkout-dispositions) distinguishes active sources, design, drafts and historical records. It links the earlier migration evidence and identifies open reader reviews.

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
acceptance, not deferred cleanup. Document implemented behaviour and its known limitations. Link to Notion for proposed product capabilities.
