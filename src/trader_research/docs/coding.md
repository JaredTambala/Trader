# Isolated Coding Workspaces

The Coding context provides an ephemeral, policy-bounded workspace for comparing, adapting, or authoring strategy
candidates. It exposes a pinned repository read-only and a separate candidate write area. Search, reads, writes,
dependency resolution, allowed checks, packaging, and destruction are explicit operations.

Checks execute in a digest-pinned container with network, privilege, filesystem, process, memory, CPU, deadline,
output, and cleanup limits. There is no host-execution fallback. The workspace receives no broker, Postgres, provider,
or model-service credentials.

Packaging creates source evidence; it does not admit the implementation. Strategy/risk validation and immutable
registration belong to the Experiments context. A failed admission may be repaired within an allowed revision budget,
but changing the research semantics requires a new brief or coordinator decision rather than a hidden patch.

The human Console receives only the resulting typed admission projection. Its authoring request includes the exact
implementation/version, source digest, validation report, specification identity, and reuse/adaptation/authorship
decision; it never accepts a module import path or opaque callable. The Console may use an application-composed
resolver to revalidate that the research-owned report and source digest are still current before persisting a
definition, while research remains the authority for registration and admission.

## Verification ownership

The package-owned contract at
`tests/trader_research/coding/test_workspace_lifecycle_and_isolation.py` follows the complete workspace lifecycle:
idempotent creation and writes, bounded read-only repository access, dependency policy, runner availability, digest
pinning, container-command isolation controls, output and deadline termination, inert packaging, and exact cleanup.
It uses temporary directories, an injected runner, and a fake Docker-compatible executable; it does not require or
claim real container-runtime qualification. Catalogue search, comparison, maintained templates, and admission are
verified under `tests/trader_research/experiments/`.

## Custom Python performance investigations

Custom strategy and risk code remains the researcher interface. The
[transport investigation](architecture.md#causal-managed-python-window-transport) uses the same source
bundle admission, pinned environment and actual Linux isolation as that interface. Its synthetic mean-reversion
fixtures exercise a one-symbol 32-bar window and an eight-symbol 256-bar window; these are engineering inputs, not
accepted E1/E4 scientific studies. A separate 64-terminal-order risk-history requirement ensures the profile includes
the cost of real bounded risk facts rather than a permanently empty context.

Managed workers now receive bounded causal bar deltas after a full first window. This is internal to the admitted
worker and does not change public authoring, grant additional filesystem/network authority, or permit strategy code
to preload future bars. Researchers continue to implement `DecisionStrategy.decide(DecisionContext)` and use normal
immutable revisions, representative admission and canonical backtests. Existing source/environment pins require
readmission after this runtime change. The preceding profile's go/no-go result qualified the implementation scope;
it was not a production speed claim. The
[test guide](../../trader/docs/testing.md#managed-python-transport-profile) records reproduction and verification.

The measured decision supports the bounded-bar-delta implementation for the eight-symbol/256-bar
engineering workload. The short E1 author/admit/run/reopen case did not meet the implementation gate; reused
admission and longer trials have not been qualified. Your custom Python strategy/risk interfaces remain unchanged.
See the [retained prototype measurements and scope](../../trader/docs/testing.md#managed-python-transport-profile)
before interpreting this as a delivered speedup or a limitation on E1–E8 research.
