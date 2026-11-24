# Console API independent review

## First reading of 565f612

On 24 November 2026 the independent MCP manual author read the public Console API README and the four assigned chapter routes at `565f612dcfb91fa8ee24c53f122b7bd5183dd0ab`. The task assumes familiarity with HTTP, SQL reads and a local checkout. The initial reading used the candidate prose before the implementation and pre-edit text comparison.

| Chapter | Reader's result and located observation |
| --- | --- |
| Connection | The human signs in as the configured principal. Context identifies the deployment, liveness reports the process and readiness reports database compatibility. An empty inventory after a successful read is a legitimate observation. A storage failure may preserve context and returns issues. The first-screen table and synthetic example support this distinction on their own. |
| Query | Starting at `GET /api/runs/{run_id}/comparison-evidence`, follow the exact ID through router, bounded service and producer run, then the left-joined scope. No run yields 404; failed storage yields 503; an available run with a missing assessment has a response describing the gap. The two short excerpts expose the row and scope decisions. |
| Submission | An approved Data scope and saved definition are prerequisites. From the experiment, reopen the accepted execution command, inspect lease and persisted progress, and follow its published run when available. Reconciliation is required for an uncertain claim. A new idempotency key requests another execution. Tutorial lines 379–403 explain this sequence well. |
| Client | The exported `/health/ready` GET operation names one schema for success and unavailability. A client can display the returned issues alongside the configured scope or display a transport failure when it received no server payload. The readiness excerpt establishes who selects the 503. |

**Return for chapter 3, IV-845-R1 (structural, major).** In the submitted text, “8. Install saved comparison storage when needed” (tutorial line 467) appears before “7. Inspect and govern an agent research session” (712). The install section contains a substantial, independently useful chart-and-fill walkthrough before the optional-workflow handoff. A reader already holding a published run has no corresponding heading for that walkthrough. Give the operator sequence consistent ordering, explicitly mark optional paths and make chart/fill review independently findable. Preserve existing inbound links or migrate their consumers. Re-read the affected chapter on the revised candidate before acceptance.

## Independent preservation and fidelity

Compared baseline `5854d42` with corrected candidate `2ea42c4d0b1501facb6dcb19fba73ab256099814`. A whitespace-normalized check of each baseline paragraph found 239/240 exact matches in usage, 207/210 in architecture and 162/166 in the tutorial. The changed usage paragraph corrects the scope of read-only transactions. The three architecture replacements distinguish the existing read, command and worker branches. The four tutorial changes are the comparison, agent-session and shutdown headings and the chart opener. Their existing destinations survive. Commands, fixtures, authority exceptions, recovery, human receipts and failure qualifications survived.

The old README capability list is consolidated in Usage's first-screen, local authentication, admission, named command, comparison, paper, agent, formal decision, Library, conversation and worker references. From each new README route one can recover the owning constraints. The revised chart section now starts from an exact producer ID, declares that saved comparison storage is optional, and retains the limits on reduced series and exact fills.

| Chapter | Independent implementation check |
| --- | --- |
| Connection | The configured context and `routers/health.py` match the described 200/503 distinction. A successful readiness response still needs a separate inventory read for any data claim. |
| Query | Traced the exact request through `routers/resources.py`, `services/resources.py` and `repositories/resources.py`. The bounded left-join projection preserves an old producer run without scope. A missing run and a failed query take distinct router branches. |
| Submission | Read the ordinary execution service, worker diagnostic checks, and the amended chart/fill path through readback. The receipt, claim and producer evidence have separate owners and conditions. Named-experiment execution remains distinct from the formal ResearchJob route. |
| Client | Independently resolved both readiness responses in the actual OpenAPI JSON. Both point to `#/components/schemas/ReadinessResponse`. The router returns 503 with its structured issues. A transport failure provides no such payload. |

The independent run of `uv run pytest tests/trader_console_api/contracts/test_openapi.py tests/trader_console_api/routers/test_health_router.py tests/trader_console_api/services/test_comparison_evidence.py tests/trader_console_api/services/test_execution_service.py tests/trader_console_api/services/test_console_worker_diagnostics.py -q -o addopts= --basetemp=/tmp/trd845-independent` passed all 23 cases with one dependency warning. The publication owner separately checked all rendered Console API article targets and fragments.

## Rubric and manual decision

Scores are in chapter order (connection, query, submission, client). Chapter 3 initially scored 2 for sequencing and navigation under IV-845-R1.

| Dimension | Chapter scores | Evidence |
| --- | --- | --- |
| Expository coherence | 3 / 4 / 3 / 3 | The environment, exact query, ordinary experiment and wire response each reach an observable conclusion. |
| Conceptual sequencing | 4 / 4 / 3 / 3 | Context precedes readiness, row precedes optional scope, command precedes producer result and exported schema precedes client response. |
| Explanatory purpose | 3 / 3 / 3 / 3 | First-screen table, two query excerpts, amended chart section and readiness operation answer identifiable tasks. |
| Logical continuity | 3 / 4 / 3 / 3 | The connection route qualifies data, SQL and HTTP branches correspond, same-command recovery leads to review, and the live response unfolds from the schema. |
| Motivational grounding | 3 / 3 / 3 / 3 | Empty inventory, old unscoped run, absent producer and server outage explain the points of each mechanism. |
| Abstraction discipline | 3 / 4 / 3 / 3 | Human versus environment, router versus producer, operator versus worker and typed payload versus transport each have concrete examples. |
| Context independence | 3 / 3 / 3 / 3 | Demo and local database, exact request argument, worker prerequisites and relative OpenAPI source are findable from their chapter. |
| Terminological precision | 3 / 3 / 4 / 3 | Configured human scope, producer scope, immutable Data and command/run identities and shared readiness model have distinct meanings. |
| Epistemic precision | 4 / 4 / 4 / 4 | Empty versus unavailable, missing record versus assessment, admission versus execution and actual 503 versus lost transport. |
| Information preservation | 3 / 3 / 3 / 3 | The comparison retained original public examples, scope boundaries, non-default controls, chart limits and the detailed reference. |
| Estate coherence | 3 / 3 / 3 / 3 | Dedicated demo, core producer, named worker and exported contract link to their canonical owners. |
| Navigability | 3 / 3 / 3 / 3 | Four README routes, direct query section, separate comparison/standalone charts with old fragments, and exported wire schema. |

**Phase V pass, 24 November 2026.** Independent reviewer `manual_agents_mcp` re-read chapter 3, its neighbours and the complete manual at `2ea42c4d0b1501facb6dcb19fba73ab256099814`. IV-845-R1 is resolved. All four chapters and the whole manual pass. The lowest applicable grade is 3. The estate integration owner may take this candidate forward subject to the other manual decisions.

### Publication recheck

Combined verification found five existing architecture diagrams missing the required Mermaid ownership comments. The source/scope annotations in `8a76c5d` name the implementing owners. The integration reviewer compared the complete architecture file to `2ea42c4` after removing only those five comment lines. All visible prose, Mermaid declarations, edges, labels, section anchors and handoffs were byte-identical. The complete site's Mermaid check passed all 18 blocks, and the strict render passed. All four chapter decisions apply to this final publication candidate.
