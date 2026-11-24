# Discover the estate and map reader prerequisites

[TRD-829](https://app.notion.com/p/422e5fade8318151a35fe5ffcb443d4f) is the first post-establishment package
under the [programme initiative](https://app.notion.com/p/422e5fade831810fb9d5c2138f3f1b44). Its reader is the
next diagnostic reviewer. They need to know which sources are maintained, what each teaches or assumes, where
important definitions and contracts live, and which paths or authorities remain uncertain.

**Entry.** In a subsequent authorised session, read the [establishment decision](establishment.md), confirm
TRD-828 is Done and TRD-829 is eligible in Notion, then record the owner, checkout revision and working-tree
differences relevant to what will be assessed. Follow the [handoff convention](records.md). The setup session
specified the work only. Source coverage, document count, canonical map and final structure await investigation.

## Discovery procedure

1. Enumerate candidates from the actual checkout. Reconcile versioned sources with package indexes, MkDocs
   navigation, the Read the Docs configuration, symlinks, generated inputs, and other maintained documentation
   reached through repository searches, examples or developer/operator entry points. Identify local-only inputs
   separately. Record queries, roots, revision, date and exclusions so a second reader can reproduce coverage.
   Existing migration and reconciliation records can suggest candidates. Verify each against current sources.
2. Distinguish maintained explanatory or reference material, generated output and its source, archived/history,
   and internal governance or programme records. Follow mirrors back to their canonical paths and record aliases.
   Document classification uncertainty, omitted surfaces and why. Use a linked register when the inventory
   needs several files.
3. Inspect each maintained source. Record path and title, type, audience and intended purpose, actual contents
   and scope, concepts introduced and assumed, authoritative responsibilities, documentation dependencies,
   relevant implementation sources, overlaps, gaps and potential conflicts. Identify dependencies on a glossary,
   contract or operational fact even where no hyperlink exists.
4. Build a map with consumer/source section, concept required, supplying definition or contract, reason for
   dependency and evidence of authority. Record hyperlink/navigation routes separately. Mark missing or competing
   providers as open questions. Trace representative routes from product orientation into SDK, module and
   implementation detail and write the initial estate-level assessment.

## Outputs and exit decision

Write the inventory, map and coverage assessment under this directory as `inventory.md`, `authority-map.md`
and a checkpoint/decision in this record. Add subordinate evidence only when the observed size warrants it.
The assigned verifier should be able to reproduce the candidate set, reconcile each candidate with a classified
entry or documented exclusion, follow the aliases, and trace conceptual edges to supporting passages. Check
field coverage for every maintained document and list outstanding uncertainties and their effect on diagnosis.
Return gaps material to coverage for further discovery. On passage of this gate, record the reviewed revision,
scope, limitations and evidence, reconcile the item and initiative, and specify the bounded diagnostic work item.

Allowed writes are the internal discovery records and their Notion evidence/status. Stop before diagnostic defect
classification, target design, pilot selection or product prose edits.

## Discovery gate

**2026-11-24 · Codex · discovery evidence review.** TRD-828 was Done when TRD-829 was claimed. The checked
revision was `1bd823ffdccfdcecf2cdc8c6927a782bbc37474d` on `main`, with 2,418 tracked paths and 35
non-ignored untracked files at entry. The [inventory](inventory.md) records the working-copy delta relevant to
documentation. The [source register](discovery-sources.jsonl) retains the actual bytes' digests, locators,
document roles, sources, prerequisites and aliases. The [authority map](authority-map.md) records the initial
estate assessment, five reader routes and outstanding authority questions.

### Coverage decision

The inventory reconciles 234 canonical candidates. Of these, 156 carry individual reader, purpose, concept,
authority and source assessments. The other 78 have a recorded class and disposition. All 145 earlier migration-map
paths were found in the register. The current navigation's 121 placements resolve to 100 paths. Inspection of both
file and directory mirrors accounts for the duplicate package routes. The map distinguishes a conceptual requirement
from a relative hyperlink at 18 named consumer passages and locates 21 concept providers in their source documents.

**Pass for entry to bounded diagnosis.** The reviewer can recover the candidate set, follow the named providers
and inspect the limitations on current authority. The unknown continuing status of the local Console design,
older planning language, and in-flight research updates are bounded and recorded. They require care in a future
claim about those materials. The first-run diagnosis can proceed using the identified public route. Reader trials,
defect severity, estate quality grades, target design and pilot selection were outside the discovery review.

### Reproducing the coverage check

From the repository root in WSL use `uv run python -m doctest plans/documentation_reconstruction/discovery.md`.
The check is tied to the recorded snapshot. Changed source bytes or new unclassified documentation warrant a
fresh comparison. The decision below the original package specification is later evidence, so the fingerprint of
this file uses the entry text preceding this section. Future programme outputs are outside the source denominator.

```pycon
>>> from pathlib import Path
>>> from hashlib import sha256
>>> import json, subprocess
>>> root = Path.cwd()
>>> programme = Path("plans/documentation_reconstruction")
>>> rows = [json.loads(line) for line in (programme / "discovery-sources.jsonl").read_text().splitlines()]
>>> by_path = {r["path"]: r for r in rows}
>>> len(rows), len(by_path), sum("reader_record" in r for r in rows)
(234, 234, 156)
>>> def source_bytes(path):
...     data = Path(path).read_bytes()
...     return data.partition(b"\n## Discovery gate")[0] if path == str(programme / "discovery.md") else data
>>> all(sha256(source_bytes(p)).hexdigest() == r["sha256"] for p, r in by_path.items())
True
>>> paths = subprocess.check_output(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"]).decode().split(chr(0))
>>> formats = {".md", ".ipynb", ".mmd", ".pdf", ".docx", ".rst", ".adoc", ".qmd", ".tex"}
>>> candidates = {str(Path(p).resolve().relative_to(root)) for p in paths if p and Path(p).suffix.lower() in formats and not Path(p).is_relative_to(programme)}
>>> sorted(candidates - by_path.keys())
[]
>>> fields = {"type", "audience", "purpose_and_concepts_introduced", "assumed_concepts", "concept_suppliers", "authority_and_overlap", "selected_source_or_governance_evidence"}
>>> all(fields == v.keys() and Path(v["selected_source_or_governance_evidence"]).exists() for r in rows if (v := r.get("reader_record")))
True
>>> def supplied(edge):
...     return edge["section"] in {heading for _, _, heading in by_path[edge["path"]]["sections"]}
>>> all(supplied(e) for r in rows for e in r.get("reader_record", {}).get("concept_suppliers", []))
True
>>> all((root / "docs" / route["input"]).resolve() == (root / r["path"]).resolve() for r in rows for route in r["site_inputs"])
True
>>> sum(len(route["navigation"]) for r in rows for route in r["site_inputs"])
121

```

### Verification and successor

- `uv run python -m doctest -v plans/documentation_reconstruction/discovery.md` passed all 20 examples. The
  additional source and path inspection confirmed the 21 provider and 18 consumer locators, 7 direct links to
  the selected providers, 418 internal Markdown destinations/anchors and the unchanged empty findings register.
- `uv run pytest tests/cross_package/documentation/test_package_documentation.py tests/cross_package/documentation/test_agent_orchestration_docs.py tests/cross_package/documentation/test_controlled_qualification_docs.py tests/cross_package/documentation/test_research_capability_docs.py tests/cross_package/documentation/test_research_roadmap_docs.py -q -o addopts=` passed all 47 checks with one existing websockets deprecation warning.
- `uv run mkdocs build --strict --clean --site-dir /tmp/trd829-ut1skj4_/site` passed. Inspection found zero
  programme routes among 516 built paths, 3,913 search locations and 182 sitemap URLs. The public backtesting
  and contributor quality pages appeared in all three. The local-only Console design DOCX was copied. The
  publication check concerns local build output only.
- `git status --short` and `git diff --check` were reviewed. The only discovery writes were the records under this
  directory. No package API, example, notebook, packaging rule or product page was edited. Separate application,
  notebook execution, wheel and PostgreSQL qualification suites were outside this package.

The next bounded assignment is [TRD-830, first-time developer replay diagnosis](packages/TRD-830.md).
Only that diagnostic slice becomes eligible. The remaining estate journeys, design decisions and human-accepted
pilot retain their own gates.
