# Documentation quality gate

Acceptance answers two questions for the contributor and Product Owner. Can the intended reader build an accurate
understanding from the text? Can the evidence substantiate what the text promises? Diagnostic reading identifies
where understanding breaks down. Independent review checks the proposed correction against the baseline and
implementation. CI exercises the links, quoted source, runnable examples and distribution that readers depend on.

## Diagnostic review

Begin with the reader, their question and the [exposition standard](documentation_index.md#exposition-standard). Record the
revision, scope actually read, prerequisites, sources and limitations. Follow a complete reader task, including
its later failure or recovery steps. Three scales reveal different defects.

| Scale | What the reviewer does | Evidence to retain |
| --- | --- | --- |
| Estate | Walk from an entry page to the authoritative explanation, contract and evidence. Compare the route with the order in which the reader acquires the concepts. | Missing foundations, conflicting owners, duplicate definitions, vocabulary and navigation breaks, plus routes that already work. |
| Document | State the page's purpose in the reader's terms. For each section, identify the knowledge it assumes and the understanding it adds. | Section locations where scope, sequence, mode or handoff breaks down. Identify strong sections to retain. |
| Passage | Read successive sentences and paragraphs. Identify the premise, relationship or change of abstraction the reader must infer. | A short quotation with a stable locator, the missing logical step and its consequence for this reader. |

Record material findings as they arise. Give each a stable ID, level, source location and quotation at the reviewed
revision, applicable codes, severity, explanation, reader impact, required correction and a verifiable acceptance
condition. Link its owner, disposition and closure evidence. **Critical** means a materially misleading claim,
significant contradiction or loss of an important guarantee. **Major** means a reader cannot reliably construct the
required understanding. **Minor** means the shortcoming is local and the larger explanation still works.

| Code | Defect | Code | Defect |
| --- | --- | --- | --- |
| D01 | Ideas associated by topic instead of ordered by dependency | D09 | Unresolved or inconsistent terminology |
| D02 | Concept or mechanism introduced prematurely | D10 | Explanation fragmented across passages or pages |
| D03 | Undeclared conversational or historical context | D11 | Material placed outside its appropriate location |
| D04 | Unmotivated transition between abstraction levels | D12 | Redundant or competing explanations |
| D05 | Missing explanatory rationale | D13 | Unsupported technical assertion |
| D06 | Weak logical continuity between sentences or paragraphs | D14 | Missing conceptual orientation |
| D07 | Accumulated amendments obscure the argument | D15 | Distinct intellectual steps compressed together |
| D08 | Explanation and reference modes confused | | |

For example, if a procedure asks a reader to choose a recovery action before defining the states that distinguish
those actions, locate the instruction and the late definition (D02). Record what choice the reader cannot make.
A testable correction lets the reader distinguish the states at the decision point and choose the documented action
using only the declared prerequisites. Use this reasoning for actual findings. Retain strong passages without a
defect quota.

## Independent review and acceptance

Substantial reconstruction needs three distinct reviews of the same candidate revision. Use a reviewer independent
of the author for each activity. One independent reviewer can undertake all three in the order below. Record who
reviewed, what they saw, their observations and outstanding limitations.

1. **Expository reading.** Give the reviewer the intended reader, question, prerequisites and candidate text. Where
   possible withhold the original, edit rationale and implementation details for the first reading. Capture the
   reviewer's account of the sequence, mechanism, reason and consequence, including where they got stuck, before
   revealing the baseline. Record any prior exposure.
2. **Semantic preservation.** Compare the full pre-edit scope with the candidate. Trace each material claim and
   qualification to its final location or evidenced disposition. Follow links for relocations and consolidations
   and read the destination to confirm equivalence and discoverability. Unexplained loss requires rework.
3. **Implementation fidelity.** Check each substantive claim against the relevant implementation, configuration,
   schema and verification evidence. Record locators, revisions, applicable conditions and the strength of claim
   they support. Investigate discrepancies. Escalate an indeterminate rationale or conflict with the relevant
   owner. Editorial authority covers prose, links and navigation. Changes to runtime behaviour, APIs, architectural
   policy or test expectations require their own engineering decision.

Grade each dimension separately. Use **0 deficient, 1 weak, 2 adequate with identifiable shortcomings, 3 strong
and consistently satisfactory, 4 exemplary**. Cite a specific passage, reader observation, source or comparison
for every grade. For an inapplicable dimension record the reason.

| Dimension | Question the evidence must answer |
| --- | --- |
| Expository coherence | Can the reader reconstruct the central explanation from beginning to end? |
| Conceptual sequencing | Is each prerequisite available when it is first needed? |
| Explanatory purpose | Does each section advance a specific reader task or understanding? |
| Logical continuity | Can the reader explain the relationship between successive ideas? |
| Motivational grounding | Is the need for each mechanism established with supported reasoning? |
| Abstraction discipline | Does the move between concept, contract and implementation have an intelligible purpose? |
| Context independence | Can someone with the declared prerequisites follow the text without project history? |
| Terminological precision | Do terms have stable meanings and identifiable canonical definitions? |
| Epistemic precision | Can the reader distinguish an enforced guarantee from intent, an assumption or a bounded observation? |
| Information preservation | Can the reviewer account for the original constraints, exceptions and qualifications? |
| Estate coherence | Does the candidate fit the related pages without competing authority or contradictions? |
| Navigability | Can the reader find the prerequisite, next step and authoritative detail from relevant entry points? |

Accept a reconstructed scope only when **every applicable grade is at least 3**, all critical and major findings
are resolved, every material original claim is accounted for, and substantive claims are verified. Reject a candidate
that invents rationale, strengthens a guarantee through editorial revision or introduces an unaddressed cross-document
contradiction. Validate affected links, anchors, navigation, build and applicable examples. Record minor residuals
and their disposition. Attach the
three reviews and exact check results to the decision. A failed gate returns the affected scope to its author with
a specific finding, correction and acceptance condition. Review the revised candidate and any affected neighbours.

## What CI proves

The `test` job in [`.github/workflows/ci.yml`](https://github.com/JaredTambala/Trader/blob/main/.github/workflows/ci.yml) performs these checks in order:

1. `mkdocs build --strict --clean` renders the versioned site and generated `mkdocstrings` API pages. A missing nav
   page, broken configuration, or API import fails the build. The rendered-site verifier follows article links to local files and fragments
   and checks repository source paths against the checkout. The publication tests compare the formal routes with search and sitemap entries and verify the menu from each article and the 404 page.
2. `validate_mermaid.py` parses editable `.mmd` files and fenced Mermaid blocks, checking declarations, IDs, and
   delimiters.
3. The documentation quality pytest command runs package link/anchor and executable-fence checks, source-excerpt
   drift tests, temporary-copy notebook execution, research/agent/qualification/roadmap contracts, and the development
   harness contract.
4. The installation-profile verifier exercises fresh wheel installations. The packaged-documentation verifier checks that each of the seven Python packages ships its formal `index.md` and `api.md`. It also checks the bytes of the runtime glossary and reviewed Supervisor skill. Package READMEs and tutorial notebooks are checkout material.
5. On pull requests, `verify_journey_updates.py` compares the base and checked-out revisions. Changes to Python files under `src/` outside tests and docs require a qualifying path in the same diff. Eligible paths are the root README and Markdown, notebook, Mermaid or reStructuredText files under `docs/`, `examples/` or package `src/…/docs/` directories.

The guard checks the presence of a qualifying path. The reviewer checks that the owning documentation explains the changed behavior and its qualifications. The documentation tests exercise links, excerpts and declared examples.

## Running the gate locally

Install notebook dependencies with `uv sync --group docs --group notebooks`. The session-return notebook's
dedicated suite injects clearly identified controlled inputs for offline execution; its PostgreSQL loader test uses
the guarded test database. This keeps notebook execution checks independent of historical-data availability.

Run the same checks before opening a pull request:

```bash
uv run mkdocs build --strict --clean --site-dir /tmp/trader-mkdocs
uv run python tests/cross_package/documentation/support/verify_site_links.py /tmp/trader-mkdocs
uv run python tests/cross_package/documentation/support/validate_mermaid.py
uv run pytest \
  tests/cross_package/documentation/test_package_documentation.py \
  tests/cross_package/documentation/test_published_site_links.py \
  tests/cross_package/documentation/test_source_excerpts.py \
  tests/cross_package/documentation/test_tutorial_notebooks.py \
  tests/cross_package/documentation/test_session_return_notebook.py \
  tests/cross_package/documentation/test_agent_orchestration_docs.py \
  tests/cross_package/documentation/test_controlled_qualification_docs.py \
  tests/cross_package/documentation/test_research_capability_docs.py \
  tests/cross_package/documentation/test_research_roadmap_docs.py \
  tests/cross_package/documentation/test_development_harness.py -q
uv build --out-dir /tmp/trader-dist
uv run python tests/cross_package/documentation/support/verify_installation_profiles.py /tmp/trader-dist/*.whl
uv run python tests/cross_package/documentation/support/verify_wheel_documentation.py /tmp/trader-dist/*.whl
```

For a pull-request diff, run the change-level guard with the target branch's
revision:

```bash
uv run python tests/cross_package/documentation/support/verify_journey_updates.py --base origin/main
```

This policy treats E1–E8 as illustrative demonstrations. A documentation update records what a demonstration proves,
what remains researcher-owned, and which platform limitation still applies; it does not turn an example into a product
guarantee or scientific qualification claim.
