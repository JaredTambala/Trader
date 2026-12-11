# Establishment decision and methodology crosswalk

[TRD-828](https://app.notion.com/p/422e5fade8318166aacec1621c72fdae) establishes the programme for Jared as
Product Owner. Its assessed scope is contributor guidance, engineering and delivery conventions, publication
paths, record formats, phase authority and handoff. The pre-edit checkout was
`1bd823ffdccfdcecf2cdc8c6927a782bbc37474d` with concurrent research changes. This record concerns the
programme setup in that working tree. Inventory, estate diagnosis, pilot selection and product reconstruction
belong to later packages.

## Methodology coverage

The source reviewed was the supplied `docs/documentation-estate-review-and-expository-reconstruction.md`,
SHA-256 `58fc4010ab5fb02c997ced2a5dcfea8ff223e18f962478a84969e1c0192017b2`. Its sections describe the
whole programme. The initiating request authorises establishment in this session.

| Source sections | Where the requirement is implemented | Evidence due later |
| --- | --- | --- |
| 1–3. Objective, exposition, reference | [Contributor standard](https://app.notion.com/p/433e5fade831816585f7ede1b6f0b01a) orders concepts around the reader's task. The [pilot decision](README.md#human-pilot-decision) identifies the optional dissertation reference and required human calibration. | Accepted pilot with examples of reasoning, sequencing and limits. |
| 4–6. Scope, constraints, inventory | [Discovery specification](discovery.md) covers maintained sources, aliases, generated and historical material, required fields and conceptual edges. Review guidance defines claim types and authority limits. | Actual inventory, map, exclusions, initial assessment and coverage decision. |
| 7. Diagnosis | [Diagnostic method](https://github.com/JaredTambala/Trader/blob/0019f0c400edabf2c10a3e9425a8a468f4f666d1/docs/documentation_quality_gate.md#diagnostic-review) covers three review levels, D01–D15, three severities, strong passages and reader consequences. [Register](findings.md) preserves evidence, correction and acceptance condition. | Located and verified findings, reviewed coverage and strengths. |
| 8. Target design | [Phase III](README.md#phases-and-authority) requires evidence-led ownership, page functions and prerequisites, outlines, navigation, prioritisation and material decisions. | Reviewed design, package plan and representative pilot selection. |
| 9. Controlled reconstruction | [Claim matrix and package record](records.md) pins the baseline, records all seven dispositions and verifies destinations, qualifications and links. | Candidate revisions, claim trace and bounded corrections. |
| 10–11. Independent review and quality assessment | [Acceptance method](https://github.com/JaredTambala/Trader/blob/0019f0c400edabf2c10a3e9425a8a468f4f666d1/docs/documentation_quality_gate.md#independent-review-and-acceptance) separates the first reading, preservation and fidelity checks. Each of twelve dimensions needs evidence and a score of at least 3 or justified inapplicability. The package decision records every additional gate. | Independent evidence, findings, corrections, validation results and pass/return decisions for each candidate. |
| 12. Estate integration | [Phase VI](README.md#phases-and-authority) tests all five journeys across package boundaries and reconciles them with the complete coverage map. | Integrated reader evidence, validation and final estate-wide quality decision. |
| 13–14. Maintenance and deliverables | [Maintenance rule](https://app.notion.com/p/433e5fade831816585f7ede1b6f0b01a), [agent router](https://github.com/JaredTambala/Trader/blob/0019f0c400edabf2c10a3e9425a8a468f4f666d1/AGENTS.md#documentation-and-planning-rules), package handoff and closeout assign owners and preserve evidence. | Normal contributor decisions and final retained evidence linked from the initiative. |

## Execution boundary

Setup used existing Markdown, Notion relations and statuses, MkDocs exclusions and repository checks. The earlier
concept-first initiative describes a previous migration. The new initiative tracks this programme and links the
setup and discovery work items. Current assignment and delivery state remain in Notion.

## Verification evidence

The checks below ran in the repository's Ubuntu 22.04 WSL environment on 2026-11-24. The build used an isolated
temporary directory. The commands are recorded using the installed `uv` executable at `/home/jared/.local/bin/uv`.

| Check | Command or observation | Result |
| --- | --- | --- |
| Required documentation suites | `uv run pytest tests/cross_package/documentation/test_package_documentation.py tests/cross_package/documentation/test_agent_orchestration_docs.py tests/cross_package/documentation/test_controlled_qualification_docs.py tests/cross_package/documentation/test_research_capability_docs.py tests/cross_package/documentation/test_research_roadmap_docs.py -q` | Passed before and after the edits. The final run added `-o addopts=` to display the count. 47 passed. |
| Reader navigation and excerpt checks | `uv run pytest tests/cross_package/documentation/test_information_architecture.py tests/cross_package/documentation/test_source_excerpts.py -q -o addopts=` | 12 passed. Both pytest groups reported the existing websockets legacy deprecation warning. |
| Site build | `uv run mkdocs build --strict --clean --site-dir /tmp/trader-doc-governance-sk0JH3PQ` | Passed. The contributor standard and both diagnostic and independent review sections rendered. |
| Publication boundary | Enumerated all built paths, parsed the locations in `search/search_index.json` and the XML `loc` entries in `sitemap.xml`. Looked for the excluded programme subtree and both kickoff basenames. | Zero internal routes in 516 built paths, 3,913 search locations and 182 sitemap URLs. The public quality gate, agent designs plan and core architecture page were present in all three. |
| Repository handoff | Resolved relative Markdown paths and specified heading anchors in the five programme records, root agent instructions and diagnostic guide. Read the route from the agent instructions through the Notion item to the discovery stop condition. | Local links resolved. The discovery record supplies its own inputs, allowed writes, acceptance conditions and stop. |
| Scope and patch | `git diff --check`, `git status --short` and a scoped status including individual untracked programme files. Compared with the initial status. | Existing product, research, test and local attachment work was outside the setup edits. |

To repeat the publication check, use a fresh build directory. In it, run
`find . \( -iname '*documentation_reconstruction*' -o -iname '*documentation-estate-review-and-expository-reconstruction*' -o -iname '*codex-programme-infrastructure-kickoff*' \) -print`.
Expect no paths. Confirm the search index and sitemap exist and contain public control routes. Search both for
each excluded basename using `grep -Fl` with the basename and the two filenames. A valid absence returns exit
status 1. This checks actual publication, including pages that never appeared in navigation.

Package usage, tutorials, architecture, notebooks and distribution rules had no setup edits. Package examples ran
in the required suite. Separate notebook execution, wheel builds, application tests and deployment to Read the
Docs were outside this verification. The build establishes what the local production configuration emits.

## Decision and handoff

**2026-11-24 · Codex · establishment gate passed for programme setup only.** The seven requested governance
elements are present and the internal publication boundary passed inspection. The crosswalk assigns each later
deliverable to an evidence gate. No product passage, inventory entry, estate grade or pilot candidate was assessed.

The next authorised scope is [TRD-829 discovery](discovery.md), to be claimed in a subsequent session. No governance
decision blocks discovery. Pilot choice and any disputed structural or authority decisions depend on discovery,
diagnosis and design. Jared retains the pilot decision unless he records a human delegate. The pilot reference
and general reconstruction remain pending.
