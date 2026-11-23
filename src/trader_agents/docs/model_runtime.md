# Model Runtime

## Profiles and programs

The canonical implementation is under `trader_agents.model_runtime`: `client.py` defines provider-neutral clients,
`profiles.py` defines admitted model/program registries, `programs.py` supplies the current programs, and
`structured.py` owns schema-bound invocation.

`ModelProfile` fixes provider, model name, revision identity, endpoint, temperature, context/output limits, timeout,
and thinking mode. Closed `OllamaRuntimeOptions` additionally pins GPU layer count and post-request residency when
specified; both participate in `profile_digest` and the registry identity. Integers are bounded and never coerced from
strings or booleans. `None` records an unspecified daemon setting, while zero residency explicitly requests unload.
There is no arbitrary provider-options dictionary. `AgentProgram` fixes role, version, system instruction, named operation instructions, output
contracts, tool-policy version, and schema-repair limit. Registries reject duplicate roles/identities and publish
content-derived manifests. Changing any operation text changes the programme digest; `instruction_for` rejects a
missing operation with no fallback. The Supervisor remains one registered identity.

Coordinator-v14's authoring-delegation schema exposes complete role-specific alternatives. Methods must provide
`component_kind`; Engineering can provide neither a kind nor unresolved semantic fields. These are the same rules
the runtime already enforces. Omitting them from provider schemas previously allowed responses that required a
structural repair and could still fail before dispatch. No adapter fills a missing kind or changes the chosen role.

The active development profile uses local Ollama `lfm2.5:8b` with an exact content digest, an 8,192-token context, a
2,048-token output ceiling, zero temperature, and provider thinking disabled. This is a selected evaluation identity,
not a claim that every model with the same display name behaves equivalently.

The registry also exposes `ollama-qwen35-27b-gpu22-keep60-json-eval-v1` for explicit evaluation: exact Qwen 3.5 27B bytes,
22 GPU layers, 60-second keep-alive, an 8,192-token context, 2,048 output tokens, 300-second request cap, temperature zero
and thinking disabled. It remains unqualified and does not replace the LFM default. `first_slice_programs` accepts
the selected `model_profile_id` and binds all roles consistently; the content-derived programme manifests therefore
record that binding. Runtime and Console composition use this factory, and session entry rejects a mismatched role
before work. A session cannot select one model while its specialist quietly uses another. Profile options reach the
provider through the typed request from the structured runner, never a diagnostic transport wrapper.

This unqualified candidate replaces the initial 16-layer/zero-residency evaluation configuration with no registry
alias. Earlier measurements remain historical evidence. The revised offload and short residency are a reviewed
performance hypothesis: extra GPU capacity may reduce decoding work on the CPU, and residency may avoid repeated
loading between nearby turns. Actual allocation, speed and complete-session behavior must be measured anew.

Local and hosted profiles use the same runtime and qualification contracts. The operator has authorized hosted
inference for normal work as well as evaluation. Selection is explicit: failed calls never switch provider or model.
Retain model identity, endpoint, execution settings and bounded public usage evidence, never hidden thinking traces.
Diagnostic overrides are not an admitted profile; accepted settings must be represented by the production client.

### Direct OpenAI

`openai-gpt61-sol-medium-json-v1` selects `gpt-6.1-sol` at medium reasoning effort, with a 32,768-token admitted context,
8,192 generated tokens and a 120-second aggregate invocation deadline. Output includes the provider's reasoning-token
allowance; it is not an additional 8,192 tokens of visible text. Existing session and delegation budgets remain
independent limits. This candidate does not replace the default or establish behavioral qualification.

The `openai` provider uses `https://api.openai.com/v1/chat/completions` and requires `TRADER_AGENTS_LLM_API_KEY` from
trusted process configuration. Profile settings override environment model/endpoint values but preserve that secret.
Profiles, manifests and checkpoints contain no credential; configuration repr also excludes it. Use the process
launcher's `--env-file .env` option as described in [usage](usage.md#direct-openai-configuration); the MCP `--env-file`
option configures MCP services and does not load model credentials into the parent process.

The adapter sends `max_completion_tokens`, `reasoning_effort` and `store: false`, omitting temperature for this
reasoning profile. It uses JSON mode, with the full canonical schema in the prompt and strict application validation.
It does not claim provider-enforced JSON Schema support. Trader receives structured proposals and executes MCP through
its own authority boundary; it does not use native provider tool calling. See the official
[GPT-6 settings](https://developers.openai.com/api/docs/guides/latest-model) and
[Chat Completions contract](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create).

Closed reasoning settings participate in `profile_digest`. Unknown effort, conflicting temperature, Ollama-specific
settings and an incoherent direct endpoint/model identity are rejected. A successful response must name the exact
requested provider model, end normally, include integer token counts and contain a strict JSON object. Refusal,
truncation, filtering, missing identity/usage, HTTP failure and deadline expiry fail without automatic provider retry.
Existing structural validation permits at most one repair; it never repairs a semantic choice. Completion usage
already includes reasoning tokens and is counted once. Hidden reasoning is neither requested as public evidence nor
retained. An unsuccessful provider call does not establish zero billable usage; interrupted-call reservations remain
governed by the [recovery contract](checkpointing_and_recovery.md).

For this hosted profile, `model_revision` is the published provider model identifier, not a locally verified weight
digest. OpenAI currently lists `gpt-6.1-sol` itself as the available snapshot. Returned identity is checked and retained,
but Trader cannot prove that hosted weights are immutable. Qualification belongs to the recorded profile/program and
observation period; it does not transfer to a local substitute. The former `openai` alias for arbitrary compatible
servers is removed: those servers must explicitly select `openai_compatible`.

`tests/trader_agents/model_runtime/test_openai_client.py` exercises the real runner/client with scripted HTTP responses;
profile selection and both application composition tests verify shared binding and credential precedence. These
offline checks prove the connection contract, not service availability or model judgment.

The initial actual OpenAI check subsequently passed all four existing Supervisor choice cases with no repairs;
The bounded real Data loop and fresh-process terminal reopening have also passed on Coordinator-v12/Data-v8.
See [qualification](qualification.md#current-status) for exact scope and usage; Methods/Engineering, broader scenarios
and Console acceptance remain.
Adding the explicit reasoning field changes profile/registry digests, including profiles that record `None`.
Old checkpoint identities are not silently translated; keep historical evidence with its original identity.

No tested local configuration currently satisfies the complete Coordinator choice gate. The latest Qwen 9B
thinking/neutral-penalty diagnostic passed the missing-policy question but failed the first Data-readiness decision;
its settings remain diagnostic overrides, not an admitted runtime configuration. The active LFM evaluation profile
is unchanged. See [qualification](qualification.md) for the separate judgment and implementation evidence gates.

## Structured invocation

`StructuredModelRunner` serializes only bounded public context and the requested Pydantic JSON schema. It accounts for
every physical provider call, including errors and invalid outputs. It permits at most one structural repair carrying
bounded validation messages. It does not repair semantic decisions, strip permissive fenced JSON, rewrite agendas, or
substitute a canned answer.

The Coordinator agenda schema exposes the same mutually exclusive alternatives as execution policy: a nonempty
list of material questions with no executable tasks, or a nonempty task list with no material questions. The
provider receives this constraint as JSON Schema `oneOf`. Each generated branch retains the complete field schema,
required summary and unknown-field denial; providers that compile a selected union branch must not lose those common
constraints. Schema-constrained generation cannot legitimately combine both alternatives. The runtime still
validates the agenda before dispatch. This restricts output structure;
the model remains responsible for noticing missing semantics and choosing the correct alternative. A valid shape
alone does not establish that its choice is correct.

The current `research-coordinator-v14` narrows provider choices to the admitted purpose and distinguishes bounded
Data content review from identity-only verification of other artifact types. Strategy agenda calls
request `StrategyResearchAgenda`, whose tasks expose only Data and Engineering. Component turns expose only Methods
and Engineering. The actual graph selects its operation instruction from the same Supervisor programme; generic
system text contains shared trust/evidence rules, not both workflows' clarification procedures. Public responsibilities,
task JSON Schema alternatives and deterministic role/work admission use one code-owned definition. The canonical
retained task shape is unchanged. This is an authority correction, not a semantic repair or model promotion.

Its strategy instruction covers every required authorized local effect, including retaining canonical Data evidence
from existing bars. `data_evidence_retention` exposes the actual catalogue capability and side effect separately from
loading authority. The model still chooses whether its task needs that effect; runtime policy neither rewrites the
flag nor turns retention permission into acquisition permission. The v9 narrow role-choice pass remains historical
evidence. Current programme changes require fresh affected model checks.

Component turns separately expose `definition_work_authorized`. When true, Methods may retain canonical definitions,
formal reports and reference cases before human acceptance. The v13 component instruction tells the model to request
local mutation for these semantic writes, even when human meaning and Engineering work receipts are absent. A question
alone can remain read-only. The runtime continues to enforce the actual chosen delegation; it never inserts a missing
mutation flag or treats a saved proposal as human approval.

## Reasoning ownership

Models decide interpretations and next actions inside their role. Code decides whether those outputs are safe and
contract-valid. Deterministic policy does not prescribe which specialist must be selected for every phrase; equally,
model reasoning cannot override authority, evidence, scheduling, or budget invariants.
