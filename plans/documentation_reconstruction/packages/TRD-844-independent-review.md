# Independent reading of the MCP manual

24 November 2026. The integration reviewer read the four chapters as an SDK client developer. The first reading used the front page and canonical guides on `161cea1`. The reviewer subsequently compared the baseline with the complete revised text and checked the implementation. The final candidate is `3035377`. Git retains the returned candidate and its author trace.

| Chapter | Reading from entry, through the decision, to the handoff | Decision |
| --- | --- | --- |
| Make a first read-only call | From the front page I expect a health reply over stdio. The tutorial first constructs a local envelope, then opens an actual child server. The same initialized SDK session lists the tool and reads the reply. I can predict what happens if the name is absent and identify the command, returned status and side effect if it is present. The configuration deep link explains what the health result leaves untested. | Pass on revised text. |
| Read the reply | Starting in Usage with a missing response, I first check whether the SDK returned an envelope at all. Its decision table keeps a structured refusal with warnings or artifacts distinct from an inconsistent envelope and from transport loss after a mutation. I can now decide whether to report the refusal or reconcile the original operation identity. The contracts page gives the exact fields. | Pass. |
| Find a permitted operation | Starting at the Data tables, I can distinguish reading inventory, writing a snapshot and acquiring bars. Registration alone does not authorise any of these. The role, session and policy limit the caller. The final reference leads into Research to inspect the actual producer and digest. The historical and future headings isolate those lookup records from today's commands. | Pass on revised text. |
| Trace or extend an adapter | From an exact session reference I can follow the registered coordination adapter through its composed store into Governance. The source excerpt identifies the function that constructs the MCP result. Invalid inputs and service refusals remain observable at different boundaries from a lost connection. The extension sequence finishes with a direct service check and a real SDK check. | Pass on revised text. |

### Returned observation and implementation evidence

The initial architecture called capability flags registration policy. I compared this with `src/trader_mcp/tools/experiments.py`. The experiment adapter registers the runner, checks its providers and evaluates `environment.allow_backtests` at invocation. Component registration also accepts absent authoring providers, with access resolved per call. A user could follow the original description and misdiagnose a visible, denied operation as a deployment defect. The revised tutorial, configuration, catalogue and architecture explain the disabled runner, earlier missing-provider result and role-specific dispatch separately. The earlier exposure of the approved job submission and the limits of the deferred protocols survive. No new runtime authority is implied.

### Preservation and checks

I compared the seven sources with their pre-edit text, including the detailed contract appendix and the catalogue's deferred families. The [passage map](TRD-844-preservation.md) locates moved historical contracts, renamed headings and re-expressed paragraphs. An independent scan for backtick-delimited underscored command/field identifiers across each before/after document found none lost. The concrete service conversion, role labels, version pins, receipt identities, partial failures and uncertainty on transport loss remain attributable to their owners. Historically removed orchestration records and planned MLflow/WFO tools have their own destinations.

- `python -m pytest -q -o addopts= tests/trader_mcp tests/cross_package/documentation/test_source_excerpts.py` passed 105 checks.
- `python -m pytest -q -o addopts= tests/trader_mcp/runtime/test_server_lifecycle.py tests/trader_mcp/tools/experiments/test_optimization_policy.py tests/cross_package/documentation/test_source_excerpts.py` passed all 15 on the revised candidate. The author's separate invocation and configured-provider checks are in the [manual record](TRD-844.md).
- The package landing page, checkout source excerpts and rendered links to the Research and agent manuals were checked. The strict site build and article-body path and fragment audit are included in the integration record. This reading qualifies the documented interface and recovery decisions. Optional live provider operations have their own deployment requirements.

### Rubric

Scores are ordered by chapters 1–4. Each cited observation applies to the graded passages in the chapter table.

| Dimension | Grades | Basis |
| --- | --- | --- |
| Expository coherence | 4 / 4 / 3 / 4 | One observed health exchange, one reply decision table, a catalogue lookup, one exact-reference service trace. |
| Conceptual sequencing | 4 / 4 / 3 / 4 | Local construction precedes connection. Envelope presence precedes field inspection. Discovery precedes invocation and role checks. |
| Explanatory purpose | 4 / 4 / 3 / 4 | Each chapter ends with an observable result or a caller action. Extensive contract sections serve explicit lookup tasks. |
| Logical continuity | 4 / 4 / 3 / 4 | The same client, request, owner and canonical reference can be followed across handoffs. |
| Motivational grounding | 3 / 4 / 3 / 3 | Temporary config makes the first call reproducible. Loss of a reply motivates retaining the operation identity. |
| Abstraction discipline | 4 / 4 / 3 / 4 | The SDK block, envelope, capability table and short adapter excerpt show distinct layers. |
| Context independence | 4 / 4 / 3 / 3 | Entry prerequisites and direct-entry questions are explicit. Deep tables assume an integration developer. |
| Terminological precision | 4 / 4 / 4 / 4 | Corrected registration, call-time gate, model allowlist and domain ownership are distinguished at the decision point. |
| Epistemic precision | 4 / 4 / 4 / 4 | Health, technical availability, authentication and scientific validity have different evidence. |
| Information preservation | 3 / 3 / 3 / 3 | The seven-source comparison preserves public names, the service contracts, historical support status and exceptions. |
| Estate coherence | 4 / 4 / 3 / 4 | Research owns canonical artifacts, MCP owns transport and agent runtime owns tool selection. |
| Navigability | 4 / 4 / 3 / 4 | The four routes, working direct entries and source/store links support both new and returning readers. |

**Phase V decision.** All four chapters and the whole MCP manual pass on `3035377`. The first reading's capability-gate defect is closed on this candidate.
