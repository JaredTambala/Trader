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

The same handoff applies to pure signal, composite and allocation source. Packaging does not mint acceptance or
authorize execution. `experiments.submit_python_revision` requires the exact reviewed meaning, independent case
manifest and a real bounded authoring receipt. It reserves budget before using the existing managed worker and
retains complete score/allocation checks in the canonical implementation validation report. A candidate cannot
replace the oracle with its own examples. Failed source can be repaired against the same oracle as a new immutable
revision; changed semantics need a new human decision. See the
[public component submission contract](usage.md#pure-signal-composite-and-allocation-revisions).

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

The actual image/runtime boundary is checked by
`tests/cross_package/qualification/test_agentic_sandbox_qualification.py`. In addition to isolation and cleanup, it
executes compile and Ruff against the read-only candidate mount. Ruff runs with `--no-cache`: its default cache would
otherwise try to write into that protected directory and fail before inspecting code. The source mount remains
read-only, and no host execution fallback is introduced. Image identity and explicit opt-in settings are described
in the [environment guide](../../../docs/environment.md#engineerings-isolated-coding-workspace).

## Custom Python performance investigations

Custom strategy and risk code remains the researcher interface. The
[transport investigation](architecture.md#causal-managed-python-window-transport) uses the same source
bundle admission, pinned environment and actual Linux isolation as that interface. Its synthetic mean-reversion
fixtures exercise a one-symbol 32-bar window and an eight-symbol 256-bar window; these are engineering inputs, not
accepted E1/E4 scientific studies. A separate 64-terminal-order risk-history requirement ensures the profile includes
the cost of real bounded risk facts rather than a permanently empty context.

Managed workers now receive bounded causal bar deltas after a full first window. This is internal to the admitted
worker and does not change public authoring, grant additional filesystem/network authority, or permit strategy code
to preload future bars. Researchers implement `Strategy.evaluate(StrategyContext)` and use normal
immutable revisions, representative admission and canonical backtests. Existing source/environment pins require
readmission after this runtime change. The preceding profile's go/no-go result qualified the implementation scope;
it was not a production speed claim. The
[test guide](../../trader/docs/testing.md#managed-python-transport-profile) records reproduction and verification.

The original profile selected the eight-symbol/256-bar engineering workload as the optimization target; short E1
remains a regression guard, not the justification for the transport change. The
[current integration measurements](../../trader/docs/testing.md#managed-window-transport-integration) include full
admission, replay, publication, close and fresh-process readback. They do not establish scientific E1–E8 acceptance
or performance for every custom strategy. The authoring interface remains unchanged.
