# Computational Methodology

The Methodology context translates typed method contracts into validated computational evidence. Maintained contracts
describe parameters, input/output semantics, warm-up behavior, invariants, and fixtures. Callers may submit maintained
or externally authored Python implementations for static safety, provenance, registration, and deterministic fixture
validation. The context does not call an LLM or author Python. Template-restricted C++ kernel generation remains a
deterministic optimization operation over an already validated Python reference.

Research-backed authoring crosses two explicit handoffs: Quantitative Methods produces a source-backed implementation
brief, then Strategy Engineering uses the isolated Coding Workspace tools to author and check a candidate. Packaging
does not admit code; the Experiments context independently registers and validates strategy or risk implementations.

Signal diagnostics and multiple-testing reports preserve the distinction between implementing a method correctly and
finding a convincing trading result. Optional compiled kernels require parity evidence against the trusted reference.

Knowledge evidence may inform a method contract, but source provenance does not bypass implementation validation.
Likewise, a passed computational contract does not bypass independent strategy admission, prospective experiment
design, robustness, or evaluation.

## Method evidence lifecycle

```text
typed contract -> supplied implementation manifest -> static/provenance checks
       -> deterministic fixtures -> diagnostics and multiple-testing report
       -> optional kernel parity -> immutable method package
```

The contract defines what can be checked: parameter types and bounds, required inputs and outputs, warm-up behavior,
invariants, and fixture expectations. A passed fixture says that the implementation matches those declared examples;
it does not say that the method predicts returns or improves a strategy.

The package keeps three decisions separate:

- methodology validates a computational implementation;
- Experiments admits a strategy or risk implementation and binds it to a declared specification;
- Review evaluates the resulting experiment and records skeptical findings.

This separation makes a failure actionable. A contract error belongs to the implementation; a data or specification
error belongs to the experiment; an unsupported conclusion belongs to independent review.

## Verification ownership

Package-owned contracts live under `tests/trader_research/methodology/` and follow the computational pipeline rather
than execution environment. The method catalogue and validation suite protects typed contracts; implementation tests
protect registration, runtime conformance, and deterministic fixtures; package tests protect immutable validated
artifacts; signal diagnostics and multiple-testing suites protect statistical reports. The C++ kernel suite is the
only compiler-backed module and runs real local generation, successful compilation, missing-compiler, tamper, and
compiler-error cases. Knowledge candidate interpretation and method-card lifecycle remain under
`tests/trader_research/knowledge/`.

## Reusable component meaning

A `bar_signal_v1` definition describes a scalar signal on completed OHLCV bars. Python clients can import `BarExample` from `trader_research.methodology` to validate a literal worked case. Methods supplies the calculation, output units, required history, score comparison and labeled examples. Discrete decisions use exact equality. Continuous scores can use relative tolerance of one part in a trillion, with exact zero. Each fresh run must still reproduce the same result. The complete saved bar definition, including examples and attribution, must fit within 16,000 serialized bytes. Engineering receives those reviewed examples once in the definition. Each example records bars oldest first for the reader, with columns open, high, low, close and volume, and gives an expected score. Formal review checks that each history matches the declared window, freezes it into latest-first caller inputs and adds a short-history rejection. During implementation checking, the Trader caller evaluates that short history too. A signal that emits a score there fails the check. These cases test agreement with the reviewed rule. Predictive performance requires a separate study.

For a long synthetic history Methods can give a literal row or a positive repeat count and one row.
For example, `{"repeat":29,"row":["10","10","10","10","100"]}` followed by two distinct candles
describes 31 completed bars. The host expands each group in place before saving the proposal. Open
the definition to inspect all 31 chronological rows. Its frozen reference case contains the same bars
in caller order. Every row counts towards the 512-bar example limit and the full definition size limit.
A blocked formal report names each short or long example, its actual count and the declared count.
A correction creates a successor with its own report. An arithmetic error can survive a structural
check, so verify the expected scores independently before accepting meaning.

A numerical draft has two independent representations. Trader reads assignments in `definition.py`
as data and evaluates the selected raw and score expressions using the numerical review rules.
Use integer ratios, named observations, arithmetic, `sign()`, `simple_return()` and `acf1()`. A changed calculation flags unchanged
source notes as inherited. Review the interpretation again before attributing a new rule to the original source.

An explicit draft check sends the separate Python candidate and case inputs to a disposable local container.
The calling process computes expected values and compares the returned outputs for worked examples and
independent cases. A match establishes agreement on those inputs. Formal admission and predictive research
remain separate decisions.

`ComponentDefinition` is the single immutable semantic/configured record for an original signal, composite or
allocation method. `ComponentServices` binds the authenticated requester and authorized scope at composition;
a request cannot supply its own owner or retained identity. Names and purposes explain the research intention.
Operation, parameters, input/output units, completed-session timing, history, numerical/missingness rules and
exact child references determine the meaning. Per-field origins distinguish operator rules and Trader proposals
from claims about published sources. The `unresolved_fields` list records missing or undecided rules. A fully specified
Trader proposal records its origin in `field_origins` and can undergo formal validation while it awaits human acceptance.
If a material choice is missing and the agent lacks authority to propose a value, the agent asks the operator.

The canonical `component_definition_schema()` describes the model-facing field contract. `ComponentFieldOrigin` is a closed object
with `origin` (`operator_specified`, `source_supported` or `trader_proposed`) and `reference`. Field metadata explains
the supported operation names, exact parameter keys, input/output shapes and admitted numerical/missingness policies.
MCP derives this schema from the same type; it does not require a caller to infer these conventions from validation
errors. Incomplete and unsupported proposals remain retainable but cannot pass the unchanged formal checks. These
descriptions supply interface mechanics, not a chosen lookback, weights, cap or independent expected outputs. Schema
guidance is separate from numerical validator source so explanatory changes do not invalidate the frozen oracle.

For example, changing a momentum lookback from 63 to 5 intervals requires a new definition and a predecessor pin.
The old definition is still readable, along with its original formal report. A composite pins ordered child
versions, not names or a mutable latest pointer. Reads resolve each child under the same requester/scope, verify
its full payload digest and reject cycles, excessive graph size, incompatible horizons, clocks or universes.
A predecessor may have unresolved meaning; its successor must satisfy its own obligations.

A numerical signal proposal can describe a calculation over named observations before a dataset has been
qualified. In `numerical_signal_v1`, each observation describes its units and timing. Each variant gives a
raw expression and a score expression. A worked case supplies decimal inputs for a single instrument.
Arithmetic and the sign function use exact rational values. A zero denominator or missing required operand
makes its result unavailable. The case's raw value and score are rounded half-even to twelve decimal places
for display. Selecting another variant preserves the observations so differences in the outputs are inspectable.

For an ordered window of prices, `simple_return(a,b)` measures the change from a to b
as a fraction of a. `acf1(a,b,c,d,...)` accepts four to sixteen distinct named closes.
Both functions expect positive prices in chronological order. A missing or nonpositive
price makes the function unavailable. The caller supplies the dates and a consistent
price basis through the observation contract. The expression alone cannot verify them.

To calculate sample lag-one autocorrelation, form the simple returns between adjacent
closes and subtract their common mean. Add the products of successive centered returns
and divide by the sum of squares of **all** centered returns. A constant return series
has zero variance and produces no estimate. The independent evaluator expands the sums
using gross price ratios. The two calculations agree even when the sample mean is nonzero.
A named-observation signal may import the standard-library type with
`from fractions import Fraction` to keep price ratios exact. The source check
requires this caller and its matching validator and rejects a renamed or broader
import. The named-input limit is sixteen across the whole definition. A 252-session series
requires a different input contract.

The formal check requires a selected variant, a complete timing contract, attributed fields and at least one available example. The researcher can inspect the independently calculated answers before accepting the meaning and granting Engineering permission to implement it. Earlier meaning-only reports retain their illustrative examples. Run a fresh check to obtain implementation cases for that revision.

A calculation with an independently worked suite can proceed from meaning review to a bounded Engineering grant. A suite matches the exact selected expressions, observation definitions, timing, units and missing-value rules. The point-in-time volume suite includes opposing turnover and raw-volume directions, known turnover with an unknown return, repeating fractions, invalid numbers and information arriving after the close. Its case artifact binds the suite to the complete definition digest. For other bounded formulas a separate reference evaluator reads the selected raw and score expressions. It calculates exact fractions on its own synthetic challenges and recalculates one complete example from the proposal when available. The checker freezes the expected raw value, score and availability, the reference provenance and the definition digest before Engineering runs. Both final numbers must match exactly after half-even rounding to twelve decimal places. If the independent challenges yield no available score, formal review retains the blocker.

For example, a close of 102 in a range from 96 to 104 is three quarters of the way from low to high. With raw value `(close-low)/(high-low)` and signed score `2*raw-1`, the expected pair is `0.75` and `0.5`. An implementation that returns `0.75` for both fails the score check. A flat range has no defined location. Late observations are rejected before calculation. These checks establish what the implementation computes on the frozen inputs. Historical behavior requires separate data and research evidence.

The initial supported operations are `ranked_session_return`, `weighted_score_sum` and `capped_positive`.
Return leaves require lookback plus one completed total-return levels. Signed ranks are dimensionless, not expected
returns. Composite weights are finite decimal strings, nonnegative and exactly sum to one. Allocators support
capped equal or proportional sizing of strictly positive scores without redistributing capped excess. These
formal checks do not interpret arbitrary mathematical prose. Unknown operations remain blocked. A source-supported
field currently also remains blocked until a verified field binding exists; merely supplying a citation cannot
turn an original operator rule into a sourced method.

Formal validation creates a `component_formal_report` and, when structurally complete, a
`component_reference_cases` manifest. The independent oracle uses rational arithmetic and pairwise comparisons;
it does not call the candidate or the maintained implementation to manufacture expected answers. Complete synthetic
outputs include raw/ranked values, signed scores, provenance, status, cash and allocation explanations. Missing,
stale, insufficient-history, future-availability, tied, conflicting and incompatible inputs exercise explicit
outcomes. Failed composites preserve the attempted child digests while returning no consumable scores.
The manifest is reproducible engineering evidence, not a historical-data or predictive-quality claim.

When the human rechecks a Methods proposal, validation resolves the same definition, checks its current source
bindings, and computes the outcome again. If another actor already retained that exact report or case manifest in
the same owner and scope, the service returns the original evidence. If a cited field loses support, validation can
produce a new blocked report. The earlier report stays inspectable.

`get_brief` projects the definition and exact formal/case evidence. Its `operation_meaning` explains the selected
installed calculation, tie handling, missing-input behavior and rounding. The same Methodology explanations appear
in the discoverable definition schema. This prevents an agent from inferring a rule from an operation name or one
example: ranked returns use average normalized ranks, so a partially tied group can have a nonzero score even though
the all-tied reference case has zero scores. Composite scores are weighted sums without another ranking step;
capped positive allocation breaks selection ties by security identifier and retains capped excess as cash.
These explanations describe existing operations without choosing parameters or creating new expected answers.
The definition, formal report and full case manifest keep their original hashes. There is no second editable brief object.
It returns `authoring_allowed=False`: formal validity is neither human meaning acceptance nor bounded work
authorization, code conformance or adoption. Subsequent authoring services must enforce those distinct receipts.
The examples in the tutorial execute under `test_package_documentation.py`; definition and full-output oracle
checks are in `tests/trader_research/methodology/test_component_definitions.py` and
`tests/trader_research/methodology/test_component_reference_cases.py`.
