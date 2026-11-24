# Documentation Estate Review and Expository Reconstruction

## 1. Objective

Conduct a systematic review and, where necessary, reconstruction of the entire Trader documentation estate.

The objective is to establish a technically rigorous, conceptually coherent, self-contained and maintainable body of documentation that progressively develops the reader's understanding of Trader as a product, SDK and software system.

The principal concern is not factual correctness alone, nor conventional readability. Existing documentation may contain individually correct technical statements whilst failing to communicate the relationships, motivations, dependencies and consequences through which those statements form a coherent explanation.

Treat this work as an editorial and information-architecture programme, not a copy-editing exercise.

## 2. Governing philosophy of technical exposition

Technical documentation should be constructed as a cumulative exposition of its subject rather than an aggregation of factually accurate statements.

The order in which information is presented should be governed by the conceptual and logical dependencies between ideas, rather than the chronology of implementation, the organisation of source code or the history of engineering discussions.

The reader should progressively acquire the conceptual foundations necessary to understand subsequent material.

Establish the purpose, meaning and significance of concepts before introducing mechanisms that rely upon them. Where a technical mechanism addresses an architectural requirement, establish that requirement and explain how the mechanism satisfies it.

Successive paragraphs and sections should have identifiable explanatory objectives. Their relationship should arise from the development of the subject rather than merely from topical association.

Do not confuse the presence of accurate information with the successful explanation of that information.

Maintain technical sophistication, precision and appropriate information density. Do not simplify material merely because it is complex.

## 3. Reference standard

Where the author's dissertation, *Optimal Execution Under Stochastic Volatility and Liquidity*, is available, use Chapters 2 and 3 as positive reference material for the desired expository approach.

Pay particular attention to:

- The introduction of concepts at their point of conceptual necessity.
- The cumulative construction of complex mathematical objects from previously established foundations.
- The explicit motivation for introducing new concepts and analytical mechanisms.
- The logical relationships between successive propositions, definitions and explanatory passages.
- The distinction between definitions, assumptions, established results, qualifications and procedures.
- The use of concluding passages to establish the significance of preceding material and motivate subsequent development.
- The preservation of technical detail within a coherent overarching intellectual objective.

Do not imitate superficial characteristics of academic prose. The objective is to reproduce its conceptual organisation and explanatory discipline, not its mathematical formatting, sentence constructions or academic conventions.

## 4. Scope

Discover and assess the entire documentation estate, including:

- Overarching product and SDK documentation.
- Read the Docs source material and navigation configuration.
- Module-level architecture documentation.
- Contract and glossary documentation.
- Implementation references and execution walkthroughs.
- Developer guides and operational instructions.
- Product capability and implementation-state documentation.
- Design rationale and verification documentation.
- Other maintained documentation discovered within the repository.

Do not assume that existing filenames, headings or directory structures represent the optimal organisation of knowledge.

Distinguish generated material, archival records and historical change documentation from maintained explanatory documentation. Do not indiscriminately rewrite historical or generated artifacts.

## 5. Non-negotiable constraints

This is a documentation programme. Do not modify application behaviour, interfaces, architecture, runtime policies or tests to make them conform to revised prose.

Preserve all materially relevant technical knowledge, including edge cases, limitations, invariants, authority boundaries, failure semantics, resource constraints and recovery behaviour.

Do not invent architectural motivations, guarantees, design decisions or capabilities. Where rationale cannot be established from repository evidence, identify it as unresolved rather than presenting a plausible explanation as fact.

Distinguish:

- Implemented behaviour.
- Enforced architectural guarantees.
- Design intentions.
- Assumptions and prerequisites.
- Observed or verified behaviour.
- Proposed or incomplete capabilities.

Do not strengthen claims during editorial revision.

Where documentation conflicts with source code or another authoritative source, record the discrepancy and its evidence. Resolve it only when the correct interpretation is demonstrable and within the authorised scope.

Do not treat reduced document length as evidence of improved quality.

## 6. Phase I — Documentation inventory

Before editing, construct an inventory of the documentation estate.

For every maintained document, record:

- Path and current title.
- Apparent document type and intended audience.
- Intended explanatory or reference purpose.
- Actual content and scope.
- Concepts introduced.
- Concepts assumed.
- Authoritative responsibilities.
- Dependencies on other documentation.
- Relevant implementation sources.
- Overlaps, gaps and potential conflicts.

Construct an estate-level dependency map showing how readers acquire the necessary concepts to understand progressively more specialised material.

Distinguish hyperlink relationships from actual conceptual dependencies.

Identify the canonical location of important definitions, architectural explanations and contractual specifications.

Do not begin substantive reconstruction until this inventory and initial estate-level assessment are complete.

## 7. Phase II — Diagnostic review

Assess the documentation at three levels:

### Estate level

Determine whether the documentation collectively provides a coherent account of Trader.

Identify fragmentation, duplication, missing conceptual foundations, inconsistent terminology, conflicting sources of authority and unsuitable navigation paths.

### Document level

Determine whether each document has a clear purpose, appropriate scope, coherent conceptual structure and suitable relationship to other documents.

Assess whether its sections collectively develop the intended understanding.

### Passage level

Identify instances where paragraphs and sentences fail to develop meaningful logical relationships, introduce information prematurely or assume implicit development context.

Classify findings using the following defect taxonomy:

| ID | Defect |
|--------|--------|
| D01 | Associative rather than dependency-ordered exposition |
| D02 | Premature introduction of concepts or mechanisms |
| D03 | Implicit conversational or historical dependency |
| D04 | Unmotivated transitions between abstraction levels |
| D05 | Missing explanatory rationale |
| D06 | Weak sentence-level or paragraph-level logical continuity |
| D07 | Documentation by accretion |
| D08 | Confusion between explanatory and reference modes |
| D09 | Unresolved or inconsistent terminology |
| D10 | Fragmented explanations |
| D11 | Misplaced information |
| D12 | Redundant or competing explanations |
| D13 | Unsupported technical assertions |
| D14 | Missing conceptual orientation |
| D15 | Excessive compression of distinct intellectual steps |

For each material finding, record:

1. A stable finding identifier.
2. Document location and supporting textual evidence.
3. Applicable defect classifications.
4. Severity.
5. An explanation of the deficiency.
6. Its effect on the reader's understanding.
7. The required conceptual or structural correction.
8. An explicit acceptance condition.

Use critical, major and minor severity classifications.

Critical findings include materially misleading claims, significant contradictions or loss of important technical guarantees.

Major findings materially impede the construction of a correct and coherent understanding.

Minor findings concern local deficiencies that do not substantially compromise the wider explanation.

Do not manufacture findings to satisfy a review quota. Identify strong existing passages and retain effective explanatory structures.

## 8. Phase III — Target documentation design

Develop a target documentation structure based on the diagnostic findings.

Establish:

- The intended intellectual function of each document.
- The authoritative location of each significant concept.
- Appropriate conceptual prerequisites.
- The progression from product-level understanding to module-level and implementation-level knowledge.
- The distinction between explanation, specification, reference, procedure, rationale and verification.
- Proposed relocations, consolidations and additions.
- Navigation and cross-reference changes.

For documents requiring substantial revision, produce a target conceptual outline before rewriting their prose.

For each section in such an outline, identify:

1. Its explanatory objective.
2. The knowledge it assumes.
3. The concepts or mechanisms it establishes.
4. Its contribution to the document's overall purpose.
5. Its relationship to subsequent material.

Do not impose an identical structural template on every document. The appropriate exposition depends on the document's intellectual function.

Produce a prioritised reconstruction plan grouping related documents into coherent work packages.

Where a material structural decision cannot be resolved from the established documentation purpose or repository evidence, record it explicitly for human consideration.

## 9. Phase IV — Controlled reconstruction

Execute the reconstruction plan in bounded, logically related work packages.

Before modifying a document or group of documents, identify the substantive technical claims, constraints and qualifications that must survive revision.

Reconstruct the material according to its target conceptual structure.

Apply the following editorial principles:

- Introduce concepts before depending upon them.
- Establish the purpose of mechanisms before describing their implementation.
- Make relationships between ideas explicit.
- Provide meaningful transitions between levels of abstraction.
- Give paragraphs coherent intellectual purposes.
- Contextualise qualifications and exceptional behaviour.
- Replace historical corrective assertions with self-contained explanations of current behaviour.
- Use stable terminology consistently.
- Allocate technical detail to its appropriate authoritative location.
- Preserve precise references to implementation sources where useful.
- Use tables, diagrams, code excerpts, formal definitions and lists where they serve a genuine explanatory or reference purpose.

Do not introduce artificial transitional prose merely to simulate coherence. A transition must convey a real relationship between the ideas being presented.

Do not expand every statement into a lengthy explanation. Appropriate concision remains desirable where the necessary conceptual foundations have already been established.

Maintain a semantic traceability record identifying the disposition of substantive original information:

- Retained.
- Re-expressed.
- Relocated.
- Consolidated with an authoritative equivalent.
- Corrected with supporting evidence.
- Removed as obsolete, with supporting justification.
- Unresolved.

Preserve or update affected links and references.

Avoid unrelated editorial changes.

## 10. Phase V — Independent review

Every reconstructed work package must undergo distinct verification activities.

### A. Expository review

Assess the revised documentation from the perspective of its intended reader.

Where possible, conduct the initial reading without access to the editorial decisions, original draft or implementation details beyond the declared prerequisites.

Determine whether the revised text independently establishes the intended conceptual understanding.

Evaluate whether:

- The purpose is evident.
- Concepts are introduced in a defensible order.
- The reader understands why mechanisms exist.
- Successive sections develop an identifiable intellectual progression.
- Technical details are appropriately situated.
- The text can be understood without undocumented development history.

Identify concrete remaining deficiencies and their locations.

### B. Semantic preservation review

Compare the revised documentation with the pre-edit baseline.

Verify that material facts, architectural constraints, guarantees, limitations, qualifications and exceptional behaviour remain represented.

For relocated or consolidated information, verify that its destination contains an equivalent explanation or specification and that readers can discover it.

Do not accept unexplained information loss.

### C. Implementation fidelity review

Verify substantive architectural and contractual claims against the relevant source code, configuration, schemas and available verification evidence.

Distinguish what is enforced by the implementation from what is merely requested of a model, expected by a design or observed in a particular test.

Do not interpret successful compilation or passing tests as proof of explanatory quality.

Similarly, do not interpret coherent prose as proof of implementation correctness.

## 11. Quality assessment

Assess each applicable quality dimension:

1. Expository coherence.
2. Conceptual sequencing.
3. Explanatory purpose.
4. Logical continuity.
5. Motivational grounding.
6. Abstraction discipline.
7. Context independence.
8. Terminological precision.
9. Epistemic precision.
10. Information preservation.
11. Estate coherence.
12. Navigability.

Use the following ordinal scale:

- 0: Deficient.
- 1: Weak.
- 2: Adequate, with identifiable shortcomings.
- 3: Strong and consistently satisfactory.
- 4: Exemplary.

Support every assessment with specific evidence. Where a criterion is genuinely inapplicable, record why rather than assigning a nominal passing grade.

The acceptance standard is a minimum grade of 3 across all applicable criteria.

In addition, the following are mandatory acceptance gates:

- No unresolved critical or major findings within the accepted scope.
- All material original information accounted for.
- Substantive technical claims verified.
- No invented design rationale or strengthened guarantees.
- No unaddressed cross-document contradictions introduced.
- Relevant links, navigation and documentation builds validated.

A work package that fails an acceptance gate must return to bounded reconstruction and review.

Do not repeatedly rewrite material without an identifiable finding, correction and measurable acceptance condition.

Escalate unresolved issues that cannot be addressed within the available evidence or authority.

## 12. Phase VI — Estate-wide integration review

After individual work packages have been accepted, conduct a further review of the documentation estate as a whole.

Evaluate complete reader journeys, including:

- A developer encountering Trader for the first time.
- A researcher seeking to understand the product's quantitative research model.
- An engineer seeking to understand a module's architecture and contracts.
- A maintainer investigating an implementation mechanism or operational failure.
- A contributor seeking to understand the current product state and supported capabilities.

Determine whether each journey provides appropriate conceptual prerequisites, coherent progression and discoverable authoritative material.

Check glossary consistency, cross-document references, navigation, duplication and documentation coverage.

Run the existing documentation build and applicable link, formatting and structural checks.

Do not declare estate-wide completion on the basis of individual document acceptance alone.

## 13. Phase VII — Maintenance and regression prevention

Establish a persistent documentation maintenance standard for subsequent engineering work.

When an implementation change requires a documentation update, the contributing agent must determine whether it:

- Changes an existing concept or contract.
- Introduces a new mechanism.
- Alters an architectural guarantee.
- Changes implementation state or verification evidence.
- Requires a local correction or a wider reconstruction of the relevant exposition.

Do not automatically append descriptions of completed engineering work to architecture documents.

Integrate changes into the appropriate conceptual location and reconsider surrounding material where necessary.

Keep historical development records separate from descriptions of current architecture, unless historical context has an explicit explanatory purpose.

Require documentation changes to satisfy the relevant quality criteria and semantic preservation checks.

## 14. Required deliverables

Maintain reviewable artifacts throughout the programme:

1. Documentation inventory.
2. Documentation dependency and authority map.
3. Diagnostic findings register.
4. Target documentation structure.
5. Prioritised reconstruction plan.
6. Revised documentation.
7. Semantic traceability records.
8. Independent review findings and dispositions.
9. Documentation build and validation results.
10. Final estate-wide quality assessment.
11. Ongoing documentation maintenance standard.

Each artifact must record the actual scope assessed and any outstanding limitations.

The programme is complete only when the documentation estate has been reviewed, necessary revisions have been independently assessed, and the acceptance conditions have been demonstrated.

The final objective is not merely a repository containing accurate technical information. It is a repository whose documentation enables a technically competent reader to develop a rigorous and coherent understanding of the system.

