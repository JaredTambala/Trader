# Work packages, claims and decisions

One independently assignable package corresponds to one Trader Work Item and one Markdown record here. Use the
Notion ID in later filenames, for example `packages/TRD-<number>.md`. The Source path on the item resolves the
record. Split work where a reader task, authority or result can be accepted independently. Keep shared moves and
their inbound links together. Large matrices can be sibling files linked from the record. Every artifact identifies
its actual scope, source revision and outstanding limitations.

## Package specification and handoff

| Field | What to record |
| --- | --- |
| Identity and authority | Work-item and initiative links, phase, accountable owner or claiming session, verifier and human decision authority where applicable. |
| Reader outcome | Reader, prerequisites and a concrete task or question they should be able to answer after this package. |
| Boundary | Included and excluded paths, allowed operations, dependencies, upstream gate evidence and specific stop conditions. Distinguish planned scope from assessed scope. |
| Inputs | Source revisions, relevant inventory, dependency map, finding IDs, approved outline and accepted pilot reference as applicable. Identify strong material to preserve. |
| Deliverables | Relative paths, canonical owner, acceptance criteria and tests or reader checks that demonstrate each one. Include cross-page effects and inbound links. |
| Checkpoint | Date and author, last completed step, actual scope, exact candidate identity, partial outputs, unresolved questions, blockers, evidence locations and next permitted action. |
| Decision | Reviewed revision, reviewer, date, pass/return/escalate with reasons, criteria and finding dispositions, commands/results, limits and successor package or stop. Preserve superseded decisions. |

Use the existing Notion states. **Backlog** holds proposed work. **Ready** requires a bounded specification,
satisfied dependencies and the relevant predecessor decision. **In progress** begins when a session takes the
work. An interrupted session leaves a checkpoint for its successor. **In review** identifies a specific candidate
awaiting verification or human acceptance. A returned candidate goes back to **In progress** with findings.
Use **Blocked** for a named dependency or decision the owner cannot resolve and record what would unblock it.
Use **Done** only for the verified scope after the required decision. **Not doing** records deliberate retirement
and its reason. A phase gate aggregates package evidence and identifies its successor. Finishing one package
does not open all work in a phase.

The work item holds live assignment and delivery state. The repository records what was inspected, changed and
verified at a point in time. Before handoff reconcile the two, including open findings and affected neighbour
packages. Date corrections and link to superseded evidence. If underlying sources or the reviewed candidate
change materially, identify which observations are stale and rerun the affected checks.

## Semantic trace

Before prose edits, pin the baseline and enumerate its substantive information at claim-level granularity. Include
invariants, qualifications, scope of authority, preconditions, resource limits, exceptional paths and recovery.
Identify source and destination by repository path plus heading, symbol or short quotation. Use a commit when it
reproduces the reviewed text. For uncommitted material retain a recoverable scoped snapshot or patch and content
digest alongside the evidence. A hash by itself cannot recover a missing draft. Respect unrelated edits.

Use this table in each reconstruction package. Give claims stable package-local IDs. Preserve the pre-edit entries
and fill the remaining fields as changes are reviewed. Multiple claims can point to the same canonical destination.

| Claim ID | Baseline locator, substantive claim and qualifications | Claim type and supporting source | Disposition and reason | Candidate locator and route from reader entry | Reviewer, evidence and result |
| --- | --- | --- | --- | --- | --- |

Use **retained**, **re-expressed**, **relocated**, **consolidated with an authoritative equivalent**,
**corrected with supporting evidence**, **removed as obsolete with justification**, or **unresolved**. For a move
or consolidation, follow the route and compare meaning including qualifications. For a correction or removal, cite
the evidence and what it supersedes. For unresolved meaning, preserve the uncertainty, open a finding and escalate
where authority is needed. An unresolved material loss or unverified substantive claim fails acceptance.

## Review evidence and decision

Freeze the candidate and link it to the baseline. Record independent reviewer identity/session, date, intended
reader, files and revisions inspected and limitations. Keep three labelled results, even when one reviewer performs
them all. Follow the [independent review method](https://github.com/JaredTambala/Trader/blob/0019f0c400edabf2c10a3e9425a8a468f4f666d1/docs/documentation_quality_gate.md#independent-review-and-acceptance).

| Evidence record | Required contents |
| --- | --- |
| Expository reading | Declared prerequisites, material visible on first reading, reader's explanation of the outcome and sequence, points of confusion, strong passages and located findings. Capture this result before baseline comparison. |
| Semantic preservation | Complete claim matrix, independent reconciliation to the original, destination and discoverability checks, losses or changes with their evidence, resulting findings. |
| Implementation fidelity | For each substantive claim give the candidate passage, claim strength, source/configuration/schema/test locator at revision, conditions, observed result and discrepancy or limit. |
| Scoring | One row per permanent rubric dimension with score or justified inapplicability, specific evidence and finding IDs. Keep the lowest applicable score visible. |
| Validation | Exact commands, inputs/environment/revision, outcomes including failures or skips, reason and affected scope. Include build, links, navigation and applicable executable examples. |
| Gate | Check every mandatory condition against the records. Give the decision, authority, date, approved scope and revision, residual minors and next action. For the pilot attach the attributable human decision and reference locators. |

When a review fails, record the specific finding and measurable correction. Revisit the affected checks against the
next candidate. Preserve earlier observations so a later session can distinguish an attempted fix from verified
closure. A reviewer can use a later independent session. If independence is unavailable, keep the item in review.
