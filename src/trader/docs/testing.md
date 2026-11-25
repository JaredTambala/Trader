# Testing

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

A contributor changing strategy logic first needs to demonstrate the calculation on known inputs. A contributor changing the host must also demonstrate which inputs became visible, which proposals reached risk and what the account recorded. Select the test by the boundary it has to exercise. The [usage guide](usage.md#extension-rules) walks from a public extension to its host-level conformance test.

## Standards

- Use `uv` for dependency management and all local quality commands.
- Keep unit tests fast and deterministic.
- Use Postgres-backed integration tests for runtime-store behavior that DuckDB cannot prove.
- Keep deferred UI/interface tests green, but do not let them reshape the core-engine test strategy.

## Test Ownership

Core-owned tests live under `tests/trader/<bounded-context>/`; repository-wide seams live under
`tests/cross_package/`. The backtest suite, for example, separates runner orchestration, HTTP compatibility, broker
isolation, export payloads, portfolio state, replay data, trade accounting, result assembly, and statistical
performance into focused modules under `tests/trader/backtest/`. These modules share an owner but remain separate
because each protects a different production contract. The cross-repository placement and narrative rules are defined
in [Repository And Test Architecture](../../../docs/test_architecture.md).

The cycle suite follows the same rule under `tests/trader/cycle/`: whole-pipeline behavior is distinct from pure
market-data, lifecycle, order-recording, broker-state, risk, metrics, stream, configuration, and event-persistence
contracts. Package-owned factories centralize only the configuration and market-event values shared across those
cycle modules.

The event-store suite lives under `tests/trader/event_store/`. Its deterministic modules separately protect the base
interface, filtering, buffering, lifecycle builders, record normalization, SQL shapes, factory configuration, schema
metadata, adapter wiring, and the shared DuckDB adapter used by deterministic workflows. The guarded Postgres modules
then prove the behavior that fakes cannot: real schema bootstrap, lifecycle persistence, natural-key idempotency,
append-only records, status queries, notifications, and the Console read contract's installed projections and
compatibility metadata. The word `postgres` in a module name identifies the production subject; only tests marked
`postgres` require the guarded database environment. The Console contract uses the standard guarded `PG_TEST_*`
owner. The bounded scope-migration ACL qualification additionally requires a superuser disposable test profile;
it creates random temporary roles inside a force-rollback transaction to prove owner and delegated-grant restoration,
then rolls them back. Other contract tests do not require cluster role creation.

The market-data suite lives under `tests/trader/market_data/` and separates ingestion, backfill, gap analysis, quality
summaries, stable quality-report export, query execution, pure query shaping, and streaming. Provider behavior is
exercised through injected fakes; the stream import contracts use bounded fresh Python processes to prove that optional
Alpaca dependencies remain lazy and their upstream warning is contained. Research symbol discovery and catalogue
providers are not core market-data tests: their contracts belong to `tests/trader_research/data/` because
`trader_research` owns that service boundary.

The portfolio suite lives under `tests/trader/portfolio/`. It distinguishes the public state-flow contract from model
validation, raw order normalization, arithmetic, event persistence, row reconstruction, snapshot construction,
snapshot query planning, and immutable multi-order transitions. DuckDB is used only where the public reconstruction
flow needs a real queryable store; the other modules keep persistence planning and domain decisions deterministic.

Provider-neutral inference contracts live under `tests/trader/predictions/`; optional MLflow loading and maintained
strategy mapping are tested by their owning outer packages. Runtime tests live under `tests/trader/runtime/` and
separate order-recovery decisions and shell behavior, broker construction, metrics, broker-portfolio synchronization,
service configuration and scheduling, operator status projections, event-store-backed status, and the long-lived
service shell. Provider and broker interactions use bounded fakes; temporary DuckDB is used only where recovery or
status behavior requires executable event history.

Core architecture contracts follow the same ownership rule. Portfolio export and persistence boundaries live in
`tests/trader/portfolio/test_architecture_boundaries.py`; deterministic/effect separation across the core execution
modules lives in `tests/trader/runtime/test_side_effect_boundaries.py`; and the explicit cycle order-policy contract
lives in `tests/trader/cycle/test_open_order_policy.py`. Only the public `trader`/`trader_standard` extension seam lives
under `tests/cross_package/boundaries/`.

## Python Code Quality

Use [Python Code Quality](../../../docs/python_code_quality.md) for cross-codebase guidance on readable, testable,
observable Python, including comments, docstrings, error handling, typing, and PR review expectations.

## Required Local Checks

Core development baseline:

<!-- verified: integration:repository tests/cross_package/documentation/test_package_documentation.py -->
```bash
uv sync --dev --extra ml --group docs
uv run ruff check src tests examples run_*.py external_strategy_demo.py
uv run mypy
uv run pytest -m 'not postgres'
```

## Postgres Integration Coverage

The active runtime store is Postgres. DuckDB remains test support only.

Start local Postgres with:

<!-- verified: integration:repository tests/cross_package/documentation/test_package_documentation.py -->
```bash
docker compose -f docker-compose.postgres.yml up -d
```

Postgres integration tests require:

- `PG_TEST_HOST`
- `PG_TEST_PORT`
- `PG_TEST_DB` (must end in `_test` or `_testing`)
- `PG_TEST_USER`
- `PG_TEST_PASSWORD`

The configured role must be able to own or alter the runtime tables in its isolated test database because event-store
initialization normalizes existing constraints as well as creating missing objects. Granting only data-manipulation
privileges is insufficient for this adapter contract.

Example local env:

<!-- verified: integration:repository tests/cross_package/documentation/test_package_documentation.py -->
```bash
export PG_TEST_HOST=127.0.0.1
export PG_TEST_PORT=5432
export PG_TEST_DB=trader_orchestration_test
export PG_TEST_USER=trader_verification_runner
export PG_TEST_PASSWORD='<isolated-test-role-password>'
```

Run the Postgres subset with:

<!-- verified: integration:repository tests/cross_package/documentation/test_package_documentation.py -->
```bash
uv run pytest tests/trader tests/trader_standard tests/trader_research tests/trader_mlflow tests/trader_mcp tests/trader_agents tests/cross_package/workflows -m postgres
```

When the Postgres test variables are absent, Postgres-marked tests skip explicitly. The guarded qualification suites
also require their profile, admin, operator, checkpoint, provider, and locale variables; follow
[historical controlled qualification runbook](../../../docs/history/research_agents/research_operations_before_package_ownership.md#isolated-postgres-runtime) rather than
deriving them from the runtime `.env`.

## Coverage Expectations

- Unit tests should cover contracts, deterministic identifiers, risk logic, strategy behavior, and non-network runtime helpers.
- Postgres tests should cover schema bootstrap, lifecycle upserts, event-store idempotency, `session_id` propagation, metrics writes, and notification behavior.
- External broker/network behavior should stay isolated behind fakes or dedicated integration boundaries.

## CI

GitHub Actions runs the repository baseline:

<!-- verified: integration:repository tests/cross_package/documentation/test_package_documentation.py -->
```bash
uv sync --dev --extra ml --group docs
uv run ruff check src tests examples run_*.py external_strategy_demo.py
uv run mypy
uv run pytest -m 'not postgres'
```

## Earlier Console scope migration qualification

The procedure and results below concern the bounded version 9 to version 11 repair. Use the current [migration impact report](event_store.md#migration-impact-report) to establish the version and environmental requirements for a new installation.

`test_console_scope_migration_postgres.py` installs the retained historical version 9 scope/dependent definitions
from `support/console_scope_version9.sql` over guarded runtime tables. It proves the exact version 11 layout,
unchanged source records, preserved existing access rights, canonical per-view security options, and reinstall
stability. External view consumers and functions accepting the old composite row type must block replacement;
a later unrelated installer error must also restore old view OIDs, definitions, and version metadata. The
[producer migration reference](event_store.md#upgrading-an-installed-version-9-scope) explains operational boundaries.

The bounded upgrade qualification ran with an isolated, randomly named database and the standard verification
marker. The focused Console migration/read-contract/status/API-admission checks passed 41 cases; the five mandatory
documentation modules passed 45 cases, and touched Python passed Ruff. The optional repository boundary group passed
15 cases and found two pre-existing short test docstrings in `test_fixed_forecast_allocation_notebook.py` and
`test_information_architecture.py`; those unrelated files were left unchanged. No general performance campaign or
full non-Postgres suite was run for this bounded DDL repair.

## Independent equity account qualification

`tests/trader/backtest/fixtures/account_oracles.json` is the inspectable hand-calculation authority for eleven bounded
engineering cases. `account_qualification.py` reconstructs cash and signed shares with Decimal arithmetic directly
from actual fill/action/charge journals and checks the latest complete snapshot without calling production portfolio
arithmetic or recovery helpers. It covers long/short split-dividend cash, conditional one-day borrow, unavailable
borrow, overlapping names, missing legs, gap rejection, funded liquidation, successive target rebalances and positive/
negative idle cash financing. A deliberately changed fill charge must fail the independent audit.

`test_account_qualification_postgres.py` runs every case in an owned schema, starts a fresh interpreter, rechecks each
retained ledger, reruns each fixture and compares economic digests independent of generated run/order IDs. This is
account correctness qualification; isolated netting fixtures without borrowing policy do not qualify short economics.
No experiment estimator, alpha conclusion or full-cohort data readiness is implied.

<!-- verified: integration:postgres tests/trader/backtest/test_account_qualification_postgres.py -->
```bash
uv run pytest tests/trader/backtest/test_account_qualification.py tests/trader/backtest/test_account_qualification_postgres.py -q
```

Set `TRADER_ACCOUNT_QUALIFICATION_OUTPUT` to a local JSON path when retaining the actual campaign report. It contains
manual calculations, observed economics, run IDs, recovery/replay results and economic digests; it contains no credentials.
The operator database is not a test target. The E1–E8 public-extension campaign is a separate acceptance gate.

## Equity programme extension campaign

The [per-profile matrix](backtesting.md#qualified-e1e8-public-extension-profiles) identifies each public seam, exact
known-answer input, observed result, negative case, data boundary and future scientific work. The campaign includes
sixteen positive/negative in-process cases and one real PostgreSQL campaign for all eight profiles. PostgreSQL retains
and reloads source captures and actual producer output, then reruns the canonical runtime in a fresh process. A skipped
PostgreSQL test cannot satisfy this gate. Set `TRADER_EQUITY_QUALIFICATION_OUTPUT` to retain the real JSON report.

<!-- verified: integration:postgres tests/cross_package/qualification/test_equity_programme_extension_points.py tests/trader/backtest/test_account_qualification_postgres.py -->
```bash
uv run pytest tests/cross_package/qualification/test_equity_programme_extension_points.py tests/trader/backtest/test_account_qualification.py tests/trader/backtest/test_account_qualification_postgres.py -q
```

## Hot-path performance and equivalence

### Development checks and release qualification

Match verification cost to the change. A design decision needs executable examples and documentation checks, not a
full performance campaign. During implementation, use focused behavior tests, small real-store query-count and parity
checks, and measurements of the affected phase. These are development evidence, not substitutes for the frozen release
budgets below. Run the full paired campaign when qualifying a substantive runtime tranche or the release; report its
expected cost first. The retained order workload alone takes about 17 minutes per sample on the measured host, so ten
measured samples cost roughly 2.8 hours before warmup and other workloads.

The accepted account-admission decision and historical characterization are checked with:

<!-- verified: integration:repository tests/trader/cycle/test_risk_admission_baseline.py tests/trader/cycle/test_risk_admission_proposal.py tests/trader/cycle/test_risk.py tests/trader/backtest/test_complete_baskets.py -->
```bash
uv run pytest tests/trader/cycle/test_risk_admission_baseline.py tests/trader/cycle/test_risk_admission_proposal.py tests/trader/cycle/test_risk.py tests/trader/backtest/test_complete_baskets.py -q --tb=short
```

These checks retain the decision table and known complete-basket economics. Historical assertions are replaced with
accepted outcomes at implementation cutover: downstream rejection releases tentative slots, quantities cannot increase,
and incomplete required proposals never submit a prefix. Production gather/admission qualification is documented below;
these policy examples alone do not establish PostgreSQL durability, managed-worker transport or performance gains.
Notion records delivery state; the canonical contract is in [strategy and risk](strategy_and_risk.md#gathered-strategy-admission-in-actual-replay).

### Gathered admission qualification

The retained evidence under `artifacts/qualification/gathered_admission/` compares the actual production baseline
`85db5db` with gathered admission. `baseline.json` and `candidate.json` include imported source roots, complete Python
source SHA-256 manifests and the identical harness hash. `comparison.json` records exact equality for `per_symbol` and
`universe_snapshot`, each with immediate and delayed execution. The comparator retains cash/positions, realized P&L,
fees, slippage, equity curves, trades, strategy performance and semantic order/fill/individual-manager rows. It excludes
wall-clock timing and the deliberately added policy/admission metadata. This is bounded economic equivalence, not a
performance result. Known-answer financed, short, complete-basket and account-oracle tests remain required separately.

Funded competition, complete-basket rejection before submission, release after downstream rejection, session order
counts and invalid/stale callback rejection are intentional accepted outcome changes; they are not claimed as old
behavior parity. The public funded example holds a commitment across an intervening decision and verifies actual open
price gaps before changing the account. Real PostgreSQL tests reopen manager/proposal evidence and trace zero replay
order-history reads. A real Linux/Bubblewrap worker imports the current worktree runtime and receives the immutable
typed account and admitted-count contract. This qualification originally exposed funded selection through the Python runner. Subsequent retained specification
selection is qualified by the [research account-policy journey](../../trader_research/docs/tutorial.md#choose-and-observe-account-admission-policy);
omitted new requests preserve the labelled unconstrained convention.

These commands were run from the admission worktree; the baseline checkout's production source was independently
hashed against `85db5db`. Use the corresponding checkout locations when reproducing the paired comparison.

<!-- verified: integration:repository tests/trader/backtest/test_funded_replay_admission.py -->
```bash
PYTHONPATH=/home/jared/.codex/worktrees/python-transport-profile/Trader/src:/home/jared/.codex/worktrees/python-transport-profile/Trader .venv/bin/python tests/trader/backtest/admission_parity.py artifacts/qualification/gathered_admission/baseline.json
PYTHONPATH=$PWD/src:$PWD .venv/bin/python tests/trader/backtest/admission_parity.py artifacts/qualification/gathered_admission/candidate.json
PYTHONPATH=$PWD/src:$PWD .venv/bin/python tests/trader/backtest/admission_parity.py --compare artifacts/qualification/gathered_admission/baseline.json artifacts/qualification/gathered_admission/candidate.json artifacts/qualification/gathered_admission/comparison.json
uv run --no-sync pytest tests/trader/cycle tests/trader_standard/risk tests/trader/backtest tests/trader/portfolio tests/trader_research/experiments/test_risk_admission_attribution.py -m 'not postgres' -q -o addopts='' --tb=short
uv run --no-sync pytest tests/trader_research/experiments/test_managed_risk_history_linux.py -q -o addopts='' --tb=short
```

<!-- verified: integration:postgres tests/trader/backtest/test_admission_postgres.py tests/trader/backtest/test_risk_history_postgres.py -->
```bash
uv run --no-sync pytest tests/trader/backtest/test_admission_postgres.py tests/trader/backtest/test_risk_history_postgres.py -k 'not history_size_independence' -q -o addopts='' --tb=short
```

Recorded results (2026-10-19): 472 core/cycle/backtest/portfolio/research-attribution tests passed (51 PostgreSQL cases deselected); 4 managed history/account tests passed; 5 real PostgreSQL cases passed (one large measurement deselected); 7 research completion/diagnostic tests passed; and all 45 required documentation checks passed. Touched Python passed Ruff and the final diff passed whitespace checks. The isolated environment was prepared with `uv sync --frozen --group docs --extra full`.

The large historical-size benchmark is intentionally excluded: this tranche changes admission correctness and does not
claim new throughput gains. Existing useful structured logs and their diagnostics checks remain in the regression suite.

### Controlled campaign

The controlled campaign is `tests/cross_package/qualification/hot_path_suite.py`, with the real runner in
`hot_path_campaign.py`. Use an explicit disposable `PG_TEST_*` profile from this guide, Linux/Bubblewrap for the
managed case, and two immutable source directories. Reference source is clean commit `0da86ec`; candidate source
must contain only the intended changes. The shared virtual environment and database settings must be unchanged.
Run no other tests or benchmarks during retained samples. The suite records complete source/harness SHA-256 manifests,
Python/platform/CPU and PostgreSQL settings, and pins native numerical library threads to one. Synthetic input
generation has no random draw; managed researcher bundles pin the `research` seed to 7. Credentials are never artifacts.

| Workload | Frozen scale and scope | What it proves |
| --- | --- | --- |
| `orders` | 100,000 decisions, 10,000 alternating orders/fills, actual PostgreSQL | Order-bearing full-run cost and complete retained accounting |
| `managed` | 10,000 decisions, actual public custom-Python admission and isolated strategy/risk workers | Researcher code, delayed fills, IPC and canonical research execution |
| `universe` | 10,000 aligned decisions, two symbols sharing one account | Universe scheduling and multi-symbol economic parity |
| `signals` | 10,000 real replay decisions with SMA/EMA/RSI and indicator writes | End-to-end impact when the optimized maintained helper is used |
| `phase` | 10,000 signal-map evaluations over fixed 257-bar windows | Compute plus exact observation construction; explicitly excludes database durability |
| `history` | 0 / 10,000 / 100,000 terminal order rows in PostgreSQL | Current risk-history scaling; no in-memory-buffer speedup is claimed |

Full-run timing starts before runner construction (or managed admission), includes canonical result persistence and
store close/drain, and stops after a new process reads committed evidence. Schema/input preparation is reported as
`setup_seconds` outside that interval. Five pairs alternate reference/candidate order after warmup; raw samples,
medians, cycle p50/p95, CPU, RSS, child CPU/RSS, and every verdict are retained. Phase measurements are inclusive and
overlap: managed roundtrip includes serialization, worker compute and scheduling, not pure worker CPU. Host payload
construction and worker startup are separate counters. SQL counts/waits cover the execution event-store connection;
research admission's separate connections and readback contribute to full time but not those query counters.
Synchronous autocommit write time includes commit waits; queue bytes/lag and enqueue time are zero.

The exact oracle hashes ordered decision, signal, indicator, order, risk, fill, account, action/financing and curve
evidence. Only declared wall-time fields and random surrogate IDs are normalized; ID relationships are preserved.
For private append-only tables with random primary keys, physical append order (`ctid`) is read without rewriting or
vacuum-full operations between execution and readback. Financial timestamps and float values are never rounded.
Managed bundle and admission identities are revalidated against each checkout; their expected runtime-code identities
are retained separately while researcher sources, seeds, parameters, dependency versions and admission evidence must
match. The independent E1–E8 public-extension suite must also pass, including nontrading E3, delayed execution,
corporate actions, E8 state and future-input rejection. These are engineering fixtures, not scientific E1–E8 studies.

The frozen first-tranche gate requires at least 20% less signal/evidence construction time and no more than 5% median
full-run regression. A paired ratio spread above 0.15 or fewer than five pairs is inconclusive. The later initiative's
25% full-run gain is recorded as a future target, not a first-tranche claim. Changed fills, missing risk facts, altered
event order and false completion must fail the oracle. Do not loosen budgets or shrink workloads after seeing results.

After exporting the guarded database profile and selecting source directories:

<!-- verified: integration:postgres tests/cross_package/qualification/test_hot_path_evidence.py -->
```bash
uv run python tests/cross_package/qualification/hot_path_suite.py --reference-root /tmp/trader-hotpath-baseline --candidate-root /tmp/trader-hotpath-candidate --output artifacts/qualification/hot_path/local-comparison
```

The runner refuses an existing output directory with a retained manifest. Choose a fresh output directory for each
campaign; `paired/` contains the retained first-tranche evidence and is not a new-run destination. Preserve unsuccessful and noisy attempts.
Each sample retains its owned PostgreSQL schema for independent readback and its structured runtime log; only
campaign-owned schemas may be removed after investigation. Unit/smoke tests prove the harness boundaries but cannot
substitute for the actual full-size campaign. The committed `artifacts/qualification/hot_path/paired/summary.json`
contains the retained raw measurements and verdicts; `paired/manifest.json` pins runtime and harness source files.
`source-provenance.json` also verifies the unchanged researcher journey and dependency files against the clean
reference. `equity-parity.json` records the eight independent programme-profile comparisons, and `verification.json`
records the exact check commands and results. Individual sample JSON files and structured JSONL logs remain local
for diagnosis; the committed summary retains every measured sample, including the terminal-history series.

### Retained first-tranche measurements

The 2026-10-18 campaign against clean `0da86ec` passed every frozen first-tranche gate. Each row below is the median
of five alternating reference/candidate pairs after warmup. Replay rows include real PostgreSQL persistence and
fresh-process readback; the calculation row is explicitly a compute/evidence-construction measurement.

| Workload | Reference seconds | Candidate seconds | Interpretation |
| --- | ---: | ---: | --- |
| Signal calculation and observation construction, 10,000 evaluations | 7.810 | 5.017 | 35.8% reduction; exceeds the 20% phase target |
| Maintained-signal replay, 10,000 decisions | 131.970 | 128.757 | 2.4% observed full-run reduction |
| Order-bearing replay, 100,000 decisions / 10,000 fills | 1007.827 | 1003.760 | No-regression gate passed |
| Admitted custom Python, 10,000 decisions | 61.574 | 61.411 | No-regression gate passed |
| Universe replay, 10,000 decisions / two symbols | 88.678 | 83.372 | No-regression gate passed |

All replay pairs have exact economic and retained-evidence parity under the declared volatile-field rules. The
independent E1–E8 campaign's eight economic digests also match, and 168 pre-change signal cases retain exact scalar,
observation and warmup/error behavior. Only elapsed metadata and expected runtime-source identities change.
Terminal-history measurements at 0/10,000/100,000 rows retain identical row fingerprints; no history speedup is claimed.

The signal phase is the demonstrated optimization. Timing differences in the unchanged order, managed and universe
paths establish the regression gate, not additional causal speedup claims. At this recorded first-tranche baseline, synchronous writes and repeated history
reads dominated substantial workloads: each large replay records 400,005 writes, 130,002 reads and 200,040,000
returned rows, including 10,000 risk-history queries. Those counts describe this historical baseline; current whole-run
results are in [indicative integrated development evidence](#indicative-integrated-development-evidence).
These synthetic engineering inputs qualify runtime changes; they do not establish scientific E1–E8 results.


## Risk-history development evidence

The bounded replay-history change has focused evidence in `artifacts/qualification/risk_history/`. This is a
subsequent development check against `0c6a86a`, not a replacement for the frozen full-scale release campaign above.

- Real PostgreSQL risk-context construction plus manager evaluation, with four active orders and eight retained
  terminal summaries: p95 **207,821 ns at 10,000 rows; 206,792 ns at 100,000 rows** (ratio 0.9950, within 1.10).
  ABBA blocks retain 5,000 raw samples per size. Both phases execute zero SQL. The unchanged historical SQL reader
  alone has median 43.46 ms / 522.46 ms, respectively; this is a phase comparison, not full-run speedup.
- Working records remain 12. Separately measured temporary Python allocation peaks are 7,754 / 7,604 bytes;
  these are phase allocations, not whole-process RSS. `scaling.json` retains raw samples, block distributions and bounds.
- Three 200-decision real PostgreSQL reference/candidate replays (orders, universe, managed Python) reopen with
  exact economic digests and unchanged ordered event evidence. History queries fall from 20/40/1 to 0/0/0.
  `parity.json` records the comparisons. One pair per workload is insufficient for a release speedup claim.
- Two intentional metadata changes are checked separately: `runs.config_snapshot.risk_history`, and the managed
  admission case's `history=null` field with its correctly derived case identity. Runtime-source identities also
  change as declared by the original managed oracle. Researcher source, parameters, other environment facts,
  admission outputs and all unchanged evidence remain exact; no economic timestamp or numeric tolerance is relaxed.
- All eight E1–E8 profile economic digests match the retained first-tranche oracle (`equity-parity.json`). Actual
  PostgreSQL fresh-process recovery/replay also passed. These prove engineering mechanics, not fitted alpha models.

Verification commands for this tranche (from repository root, guarded `PG_TEST_*` profile for PostgreSQL):

- `uv run pytest tests/trader/cycle tests/trader/backtest tests/trader_standard/risk tests/trader_research/experiments/test_managed_risk_history_linux.py tests/trader_research/experiments/test_managed_python_linux.py -m 'not postgres' -q --tb=short` — 316 passed.
- `uv run pytest tests/trader_research/experiments/test_managed_risk_history_linux.py tests/trader/backtest/test_complete_baskets_postgres.py tests/cross_package/qualification/test_equity_programme_extension_points.py -q --tb=short` — 22 passed.
- `TRADER_RISK_HISTORY_EVIDENCE=artifacts/qualification/risk_history/scaling.json uv run pytest tests/trader/backtest/test_risk_history_postgres.py -q --tb=short` — 5 passed.
- `TRADER_EQUITY_QUALIFICATION_OUTPUT=artifacts/qualification/risk_history/equity-candidate.json uv run pytest tests/cross_package/qualification/test_equity_programme_extension_points.py -m postgres -q --tb=short` — 1 passed, 16 deselected; captures digests for exact comparison.
- For each of `orders`, `universe`, `managed`, run `hot_path_campaign.py run --count 200 --workload WORKLOAD --output artifacts/qualification/risk_history/LABEL-WORKLOAD.json`, with the selected reference or candidate root first on `PYTHONPATH` and the same Python executable. Reference was an archive of `0c6a86a`; labels are `reference` and `candidate`. The actual command entry point is `tests/cross_package/qualification/hot_path_campaign.py`.
- `uv run python tests/cross_package/qualification/risk_history_parity.py artifacts/qualification/risk_history` — passed; it reads only campaign-owned schemas, comparing the separately verified metadata changes above.
- `uv run ruff check src/trader/backtest/core.py src/trader/cycle/{core,pipeline,recording,risk,risk_history,stream,stream_pipeline}.py src/trader/risk/history/{models,state}.py src/trader_research/experiments/implementations/runtime.py tests/trader/backtest/test_risk_history*.py tests/trader_research/experiments/test_managed_risk_history_linux.py tests/cross_package/qualification/risk_history_parity.py` — passed.
- `uv run pytest tests/cross_package/documentation/test_package_documentation.py tests/cross_package/documentation/test_agent_orchestration_docs.py tests/cross_package/documentation/test_controlled_qualification_docs.py tests/cross_package/documentation/test_research_capability_docs.py tests/cross_package/documentation/test_research_roadmap_docs.py -q` — 45 passed, including the history tutorial doctest.

Existing logs remain intact. New state/capacity failures propagate to the existing failed-cycle/run diagnostics.
The accepted run-scope, immutable-input and host-clock corrections have separate tests; they are not described as
unchanged behavior. At that history-only checkpoint, SQL history remained on paper and halt reads awaited control
snapshot work; the subsequent control evidence is recorded below. No notebook or packaging changed. The whole-repository suite and full five-pair 100,000-decision
campaign are intentionally deferred to release qualification; relevant runtime, real PostgreSQL, isolated-worker
and documentation checks cover this tranche.


## Control snapshot development evidence

`artifacts/qualification/control_snapshots/` retains short real PostgreSQL replays against the prior `04498d2`
evidence in `artifacts/qualification/risk_history/`. Three 200-decision workloads compare exact economics and ordered
event facts after fresh-process reopen. SQL reads fall **222 → 2 (orders), 242 → 2 (universe), 204 → 3 (managed)**.
Actual PostgreSQL tests also assert zero halt/history queries in both decision scopes and immediate/delayed policies,
even when global paper control is halted. The remaining reads belong to other lifecycle/result operations.

The comparator explicitly verifies the managed run's two added configuration defaults (refresh interval 1.0 seconds,
maximum age 5.0 seconds); every other run field follows the unchanged oracle. Managed researcher intent and all
other ordered evidence remain exact. Existing event-name counts are unchanged (130/210/76 observations). All eight
E1–E8 engineering economic digests match the retained reference, including fresh-process PostgreSQL recovery/replay.
These are controlled development checks, not five-pair full-size release timing qualification or scientific results.

Verification commands, executed from repository root (use the explicit guarded `PG_TEST_*` profile for PostgreSQL):

- `uv run pytest tests/trader/cycle tests/trader/backtest tests/trader/runtime tests/trader/config tests/trader_console_api/services/test_paper_operator_commands.py -m 'not postgres' -q --tb=short` — 417 passed at the implementation checkpoint.
- `uv run pytest tests/trader/runtime/test_control_snapshots_postgres.py tests/trader/runtime/test_control_snapshots.py tests/trader/cycle/test_control_admission.py -q --tb=short` — 33 passed, including eight actual PostgreSQL cases. Coverage includes startup, stale state, failed SQL, terminated connection/reconnect, periodic refresh without notifications, multiple sessions, mid-strategy halt, service lifecycle and final executor admission.
- `uv run pytest tests/trader/runtime/test_control_snapshots.py tests/trader_console_api/services/test_paper_operator_commands.py -q --tb=short` — 25 passed after adding background-log correlation/redaction and explicit human/agent clear-halt authorization cases.
- `uv run pytest tests/trader/runtime/test_trader_service.py tests/trader/runtime/test_control_snapshots.py tests/trader/cycle/test_control_admission.py tests/trader_console_api/services/test_paper_operator_commands.py -q --tb=short` — final focused check: 36 passed.
- `TRADER_EQUITY_QUALIFICATION_OUTPUT=artifacts/qualification/control_snapshots/equity-candidate.json uv run pytest tests/cross_package/qualification/test_equity_programme_extension_points.py -q --tb=short` — 17 passed.
- For each of `orders`, `universe`, `managed`: `PYTHONPATH=/home/jared/Trader/src:/home/jared/Trader uv run python tests/cross_package/qualification/hot_path_campaign.py run --count 200 --workload WORKLOAD --output artifacts/qualification/control_snapshots/WORKLOAD.json` — each completed and reopened. The previous retained candidate reports are the reference; raw current reports/logs are retained alongside `parity.json`.
- `uv run python tests/cross_package/qualification/control_snapshot_parity.py` — passed; verifies exact retained semantics and the explicit configuration additions, log event counts and all eight economic digests.
- `uv run ruff check src/trader/control src/trader/cycle src/trader/runtime/service.py src/trader/backtest/core.py src/trader/config/core.py src/trader/operational.py tests/trader/runtime/test_control_snapshots*.py tests/trader/cycle/test_control_admission.py tests/trader/cycle/test_open_order_policy.py tests/trader/cycle/test_stream.py tests/trader/cycle/test_lifecycle.py tests/trader_console_api/services/test_paper_operator_commands.py tests/cross_package/qualification/control_snapshot_parity.py` — passed.
- `uv run pytest tests/cross_package/documentation/test_package_documentation.py tests/cross_package/documentation/test_agent_orchestration_docs.py tests/cross_package/documentation/test_controlled_qualification_docs.py tests/cross_package/documentation/test_research_capability_docs.py tests/cross_package/documentation/test_research_roadmap_docs.py -q` — 45 passed, including both new control doctests.

Intentional behavior changes are separately tested: failed reads no longer mean unhalted; stale paper authority blocks;
queued orders cannot bypass an observed halt; backtest risk no longer consumes a global paper halt. No economic
fixture was regenerated. The entire repository and full-scale performance campaign were not rerun for this bounded
tranche. No notebooks or packaging changed. Actual external broker mutation was not performed; the final local check
cannot promise atomic distributed halt revocation or cancel already-sent orders.

## Durability decision evidence

The [asynchronous durability contract](event_store.md#asynchronous-durability-contract) has 16 executable
review examples in `tests/trader/event_store/test_durability_proposal.py`. These use a test-only ledger model to make
atomic-group, ambiguous-commit, bounded-admission, incomplete-prefix and publication decisions concrete. They do not
prove database durability, thread safety, measured memory bounds, real crash recovery or paper broker idempotency.
No production Python, runtime settings or economic fixtures changed in this tranche; useful logs are untouched.
The PO subsequently accepted the working-ahead/crash-tail tradeoff; implementation evidence follows below.

Checks run from the repository root:

- `uv run pytest tests/trader/event_store/test_durability_proposal.py -q --tb=short` — 16 passed.
- `uv run ruff check tests/trader/event_store/test_durability_proposal.py` — passed.
- `uv run pytest tests/cross_package/documentation/test_package_documentation.py tests/cross_package/documentation/test_agent_orchestration_docs.py tests/cross_package/documentation/test_controlled_qualification_docs.py tests/cross_package/documentation/test_research_capability_docs.py tests/cross_package/documentation/test_research_roadmap_docs.py -q` — 45 passed.
- `git diff --check` — passed. `git status --short` reviewed before explicit staging; unrelated Console projection,
  scale test, trajectory and product-design document files remain outside this commit.

Real PostgreSQL fault tests, replay parity and performance campaigns were intentionally not rerun: this is a design
contract with illustrative tests, not a runtime cutover. Later production tasks require those checks against real APIs
and must include final drain/publication in elapsed measurements. No notebook, public runtime entry point or packaging
changed, so their example/tutorial/build checks are not applicable; existing package documentation checks still run.

## Ordered evidence writer verification

The group/receipt core has real threaded and PostgreSQL evidence. This qualifies the storage primitive, not the full
accepted resource policy, asynchronous account mutation or successful research/job/paper publication boundaries.

- Frozen values survive caller mutation; nested scopes preserve operation order and discard on body/encoding errors.
- Concurrent producers receive contiguous identities; flush and close wait when a dequeued batch is still in flight.
  Count capacity includes that work, failed admission consumes no identity, and sticky writer failures wake waiters.
- Actual PostgreSQL transactions publish all order/fill/account rows and ledger together or none. Independent readers
  see no half-group. A lost acknowledgment after COMMIT and a rollback before COMMIT both resolve by exact retry;
  fresh-process reopening finds one fill/account and the contiguous watermark. Conflicting content, sequence gaps
  and a second writer owner fail. Schema bootstrap is repeatable and preserves existing evidence.
- Lifecycle upserts and experiment metadata execute through the real factory/worker without bypassing ordering.
  Existing storage diagnostic event names and safe payload handling are preserved.

Checks from repository root (PostgreSQL commands use the guarded `PG_TEST_*` profile):

- `uv run pytest tests/trader/event_store tests/trader/cycle tests/trader/backtest tests/trader/runtime -m 'not postgres' -q --tb=short` — 517 passed at the implementation checkpoint.
- `uv run pytest tests/trader/event_store/test_evidence_groups_postgres.py tests/trader/event_store/test_evidence_writer.py -q --tb=short` — 22 passed after the final group validation/visibility cases.
- `uv run pytest tests/trader/event_store/test_evidence_groups_postgres.py tests/trader/backtest/test_complete_baskets_postgres.py tests/cross_package/qualification/test_equity_programme_extension_points.py -q --tb=short` — 27 passed, including actual PostgreSQL writer, existing complete-basket rollback/reopen, and all E1–E8 extension profiles.
- `uv run pytest tests/trader/event_store/test_evidence_writer.py tests/trader/runtime/test_operational_diagnostics.py -q --tb=short` — final focused check: 24 passed, including a later blocked group outside the captured flush prefix and worker startup failure.
- `uv run ruff check src/trader/event_store/evidence src/trader/event_store/{buffered,factory,schema}.py tests/trader/event_store/test_evidence*.py tests/trader/runtime/test_operational_diagnostics.py` — passed.
- `uv run pytest tests/cross_package/documentation/test_package_documentation.py tests/cross_package/documentation/test_agent_orchestration_docs.py tests/cross_package/documentation/test_controlled_qualification_docs.py tests/cross_package/documentation/test_research_capability_docs.py tests/cross_package/documentation/test_research_roadmap_docs.py -q` — 45 passed, including the new immutable-value doctest. An initial run found the not-yet-written verification-section anchor; adding this section repairs that link.
- `git diff --check` — passed; Git status reviewed before explicit staging.

Default synchronous replay/account behavior and economic fixtures are unchanged. The full five-pair timing campaign,
whole-repository suite and external paper broker checks are intentionally deferred: this task does not integrate the
new writer into those account/result paths or claim a speedup. At that checkpoint, byte/age budgets, forced
process-kill/stall qualification and bounded shutdown were still pending; their subsequent evidence follows below. No notebook or packaging changes require their extra checks.


## Bounded writer lifecycle verification

This tranche qualifies the storage failure/resource boundary required before overlapping E1–E8 computation and
persistence. Builder reservations, encoded byte/count bounds including in-flight work, oldest-age admission gating,
independent startup/builder/writer stall detection, and cancellation/deadlines now have threaded proofs. Failed
batches remain retained within the capacity budget; enqueue/barrier/close share a latched failure. A slow synchronous
receipt caller no longer retains handed-off payloads in its group builder.

Real PostgreSQL tests terminate the owned backend after domain writes, exercise statement cancellation without an
inappropriate reconnect, and kill a child inside its completion transaction. A fresh process sees the earlier
`started` run and committed prefix, with no partial fill or false success. Existing ambiguous-acknowledgment retry,
permanent constraint rollback, mixed-group atomicity and independent-reader tests continue to pass. Existing
basket and all E1–E8 known-answer tests pass without changing economic fixtures or tolerances. This verifies the
existing supported journey; deferred account mutation and result/job/paper completion integration remain separate.

The [raw paired summary](../../../artifacts/qualification/writer_lifecycle/summary.json), its twelve warmup/sample
files and [memory soak](../../../artifacts/qualification/writer_lifecycle/memory-soak.json) are retained. The summary
records the baseline commit, candidate source hashes, every paired change and medians. Each sample records Python,
platform, PostgreSQL version, process peak RSS, elapsed/admission/drain distributions, candidate wait/queue health,
reopened row counts and the canonical ledger digest. There are five alternating pairs after one warmup per version,
500 four-operation order/fill/account groups plus start/completion. Every persisted group digest matches the clean
`c4c3575` baseline exactly. The candidate adds an 8 KiB byte budget, 2 KiB group reservation and 8 KiB batch budget;
both versions have eight outstanding groups and four groups per batch as count maxima. The byte reservation can
bind before the count maximum, intentionally applying tighter capacity to the candidate. This is a development
measurement of bounded storage behavior, not the large replay release workload or an isolated estimate of watchdog
CPU cost. Setup/schema/start receipt and subsequent fresh-connection verification are outside the timed section;
producer blocking, completion admission and final close/drain are inside it. Whole-process RSS includes imports and is not an encoded-queue measurement.

| Median metric | Baseline | Bounded candidate |
| --- | --- | --- |
| Producer + final drain | 1.174 s | 1.289 s |
| Producer including capacity wait | 1.162 s | 1.273 s |
| Final drain/close | 11.85 ms | 15.66 ms |
| Per-group admission p50 | 0.202 ms | 0.327 ms |
| Per-group admission p95 | 9.102 ms | 9.134 ms |

The observed median **paired** elapsed change is **+9.49%** (slower).
These safeguards have a cost; this task claims no throughput improvement. The comparison also includes the tighter
candidate byte bound, so it cannot isolate CPU overhead from extra backpressure. Timing is indicative development
evidence: lightweight final lint/architecture checks overlapped part of the campaign. It is not a controlled release
qualification or proof of the exact overhead percentage. Candidate health ends at 502 admitted/committed groups with
zero pending/reserved bytes, and all reopened ledger digests agree. This bounds-only checkpoint preceded batching;
its overhead is not the current whole-replay verdict. Later batching and integrated measurements are retained below.

Retained memory-soak peaks are 174,424 and 300,860 traced bytes. Assertions use broad
bounded-memory tolerances, not an exact allocation count tied to the current allocator.

The memory soak uses the actual writer and codec with a non-retaining controlled sink, 64 KiB total payload capacity,
4 KiB group reservations and sixteen groups. Increasing completed groups from 500 to 5,000 passes both a 2 MB traced
allocation ceiling and a 500 KB peak-growth allowance; payload/receipt state does not grow with lifetime throughput.
A separate 5 MB caller string is rejected under a 1 KiB encoding budget with under 100 KB temporary traced allocation.
These tests establish bounded retained writer payloads, not an exact process-RSS ceiling.

Exact checks from the repository root; PostgreSQL uses the guarded `PG_TEST_*` profile in `/tmp/trader-hotpath.env`
(the private profile and credentials are not committed):

- `uv run pytest tests/trader/event_store tests/trader/cycle tests/trader/backtest tests/trader/runtime tests/trader/config -m 'not postgres' -q --tb=short` — 546 passed at the implementation checkpoint.
- `uv run pytest tests/trader/event_store/test_writer_lifecycle_postgres.py tests/trader/event_store/test_evidence_groups_postgres.py tests/trader/backtest/test_complete_baskets_postgres.py tests/cross_package/qualification/test_equity_programme_extension_points.py -q --tb=short` — 30 passed.
- `uv run pytest tests/trader/event_store/test_writer_lifecycle_postgres.py -q --tb=short` — final SQLSTATE diagnostic check: 3 passed.
- `TRADER_WRITER_SOAK_OUTPUT=artifacts/qualification/writer_lifecycle/memory-soak.json uv run pytest tests/trader/event_store/test_evidence_writer_limits.py tests/trader/event_store/test_evidence_writer.py tests/trader/runtime/test_operational_diagnostics.py -q --tb=short` — final threaded/group/logging and memory check: 49 passed.
- `uv run pytest tests/cross_package/boundaries/test_repository_test_architecture.py -q` — 10 passed.
- `uv run ruff check src/trader/event_store/evidence src/trader/event_store/{buffered,factory,factory_config,postgres}.py src/trader/config/core.py src/trader/operational.py tests/trader/event_store/{test_evidence_writer_limits,test_writer_lifecycle_postgres,writer_lifecycle_campaign}.py` — passed.
- `uv run pytest tests/cross_package/documentation/test_package_documentation.py tests/cross_package/documentation/test_agent_orchestration_docs.py tests/cross_package/documentation/test_controlled_qualification_docs.py tests/cross_package/documentation/test_research_capability_docs.py tests/cross_package/documentation/test_research_roadmap_docs.py -q` — 45 passed, including executable examples and anchors. An intermediate run found the pending verification-section anchor; this section supplies it.
- Baseline preparation: `mkdir -p /tmp/trader-writer-baseline-c4c3575`, then `git archive c4c3575 | tar -x -C /tmp/trader-writer-baseline-c4c3575`.
- With the guarded PostgreSQL profile loaded: `PYTHONPATH=/home/jared/Trader/src:/home/jared/Trader uv run python tests/trader/event_store/writer_lifecycle_campaign.py --baseline-root /tmp/trader-writer-baseline-c4c3575 --baseline-label c4c3575918e58b82d682a6a82a34fecebd173dae --output artifacts/qualification/writer_lifecycle` — twelve successful runs, exact reopened ledger parity. The retained final campaign follows the final payload-handoff fix; earlier development measurements are superseded.
- `git diff --check` and staged whitespace checks passed; `git status --short` reviewed before explicit staging.

Intentionally skipped: the full 100,000-decision five-pair research release campaign, whole-repository/full-PostgreSQL
suites, external broker mutations, notebook and wheel checks. This task does not change strategy/risk/account
calculation, enable asynchronous replay/account publication, alter notebooks or packaging, or claim the initiative's
25% speed target. Buffering remains off by default. New serialized configuration budgets are intentional metadata.
Useful existing storage logs remain; safe health/wait/retry/drain observations and SQLSTATE enrich them. The next
batching task must reduce database round trips and measure its own throughput gains before the replay cutover.

## PostgreSQL batching qualification

Frozen development protocol before changing the writer: compare clean `d9de235` with the candidate using
`tests/trader/event_store/writer_batch_campaign.py`. Each sample uses 256 deterministic four-operation
order/fill/position/account groups, batch limits of 8 and 32, one warmup and five alternating pairs per batch size.
Direct sink drain includes actual commit acknowledgments and close; a separate producer run includes immutable
admission, capacity waits and final close/drain. Both use the same queue/byte limits and zero optional coalescing delay.
Setup is measured separately. Actual libpq trace counts `ReadyForQuery` synchronization boundaries in an **untimed**
extra batch; these are protocol round-trip boundaries, not execute-call or TCP-packet counts. Fresh connections compare
all domain row values in insertion order and canonical group digests, ignoring only generated stream IDs and ledger
commit timestamps. Run timings without other validation jobs.

Frozen gates at both batch sizes: at least 80% fewer round trips per 1,000 domain events, at least 20% lower median
direct drain, no more than 5% regression in median producer-plus-final-drain time. Median sample admission p95 must
be no greater than max(baseline p95 × 1.10, 25 ms); commit p95 no greater than max(baseline p95 × 1.10, 50 ms).
The absolute floors avoid treating sub-millisecond host scheduling differences as latency failures. Sparse flush and
shutdown must bypass optional coalescing delay; fault tests must preserve receipts and full transaction rollback.
These are storage-development gates, not the full 100,000-decision research release qualification.


### Measured storage outcome

The final isolated five-pair campaign passes every frozen gate at both batch sizes. Values below are medians
across the five measured samples; each sample's commit/admission p95 uses the frozen rank convention (with eight
32-group commits, that sample's p95 is its maximum). Setup and the extra protocol trace are excluded from timed
work; final drain and actual COMMIT acknowledgment are included.

| Metric | Batch 8 baseline → candidate | Batch 32 baseline → candidate |
| --- | --- | --- |
| Protocol round trips / 1,000 domain events | 1562.5 → 156.25 (90.0% fewer) | 1328.125 → 39.0625 (97.1% fewer) |
| Direct writer drain | 0.863544s → 0.397311s (54.0% lower) | 0.793818s → 0.315430s (60.3% lower) |
| Producer plus final drain | 0.960512s → 0.475429s | 0.923739s → 0.413945s |
| Commit p95 | 32.375ms → 15.769ms | 113.465ms → 44.500ms |
| Admission p95 | 27.428ms → 12.252ms | 0.814ms → 0.721ms |

Every measured baseline/candidate has identical durable domain rows, insertion order and canonical group digests.
The independent reader checks committed prefixes and fill-to-order identity. Trigger/foreign-key tests additionally
prove interleaved statement order, full rollback after a mid-pipeline error and exact duplicate/reconnect behavior.
A held-COMMIT test proves pipeline synchronization cannot release a receipt or expose rows to another connection.
Psycopg 3.3.2 / libpq 18.0 / PostgreSQL 16.11 ran with `synchronous_commit`, `fsync` and `full_page_writes` on;
Python 3.12.9 ran on the 24-CPU WSL2 host with OMP/OpenBLAS/MKL thread counts fixed to one.

The first campaign is retained, not discarded: its 32-group commit-p95 gate failed (131.284ms versus a 115.391ms
budget). Profiling located the spike in cursor allocation; GC callbacks recorded a 65.3ms full collection within a
100.6ms direct commit. Reusing one write cursor inside the pipeline scope removed that collection in the retained
diagnostic sample. The final campaign changes neither the workload nor the thresholds, does not disable or schedule
GC outside the measurement, and retains all per-commit durations. This is measured storage improvement, not a claim
that the full research journey is already asynchronous or meets the initiative's whole-run release target.

Evidence lives under `artifacts/qualification/writer_batching/`: `summary.json`, raw paired JSON, actual untimed
protocol traces, source hashes, `attempt-1/` with the failed campaign, and the cursor-allocation diagnostic/script.
The preliminary baseline sample is also retained. No credentials or real trading data are present in these artifacts.

Benchmark command (private environment file supplies the disposable database and fixed native-thread settings):

```text
source /tmp/trader-hotpath.env
PYTHONPATH=/home/jared/Trader/src:/home/jared/Trader uv run python tests/trader/event_store/writer_batch_campaign.py --baseline-root /tmp/trader-writer-baseline-d9de235 --output artifacts/qualification/writer_batching
```

The clean baseline directory was populated with `git archive d9de235`; both processes use their selected checkout
through `PYTHONPATH`. The harness asserts the imported writer path. No other validation jobs ran during either
campaign. Tests below ran separately from timing. This storage-only checkpoint preceded the now-implemented replay
admission and canonical result-publication paths. Buffering remains opt-in. Full 100,000-decision release campaigns,
the full repository/PostgreSQL suite, external broker tests, notebook execution and wheel builds were intentionally not run:
this task changes the storage primitive, with no notebook, packaging, broker or strategy-model changes.

### Batching verification commands

Final regression: **562 passed / 59 deselected** in the non-PostgreSQL runtime suite; **44 passed** in real
PostgreSQL/event-store/basket/E1–E8 checks; **45 passed** in documentation and executable examples; **10 passed**
in test ownership/architecture. Ruff and whitespace checks passed. Counts overlap with earlier focused runs.
Exact earlier checkpoints and intentional skips are retained in `artifacts/qualification/writer_batching/verification.json`.

```text
uv run pytest tests/trader/event_store tests/trader/cycle tests/trader/backtest tests/trader/runtime tests/trader/config -m 'not postgres' -q --tb=short -o addopts=''
```

```text
source /tmp/trader-hotpath.env
uv run pytest tests/trader/event_store/test_writer_batching_postgres.py tests/trader/event_store/test_evidence_groups_postgres.py tests/trader/event_store/test_writer_lifecycle_postgres.py tests/trader/event_store/test_postgres_event_store.py tests/trader/backtest/test_complete_baskets_postgres.py tests/cross_package/qualification/test_equity_programme_extension_points.py -q --tb=short -o addopts=''
```

```text
uv run pytest tests/cross_package/documentation/test_package_documentation.py tests/cross_package/documentation/test_agent_orchestration_docs.py tests/cross_package/documentation/test_controlled_qualification_docs.py tests/cross_package/documentation/test_research_capability_docs.py tests/cross_package/documentation/test_research_roadmap_docs.py -q -o addopts=''
```

```text
uv run pytest tests/cross_package/boundaries/test_repository_test_architecture.py -q -o addopts=''
```

```text
uv run ruff check src/trader/event_store/evidence src/trader/event_store/postgres.py src/trader/config/core.py tests/trader/event_store/test_writer_batching.py tests/trader/event_store/test_writer_batching_postgres.py tests/trader/event_store/test_postgres_event_store_unit.py tests/trader/event_store/writer_batch_campaign.py
```

```text
git diff --check
```

## Asynchronous replay development qualification

Freeze before the replay cutover: compare clean `5254183` synchronous replay with the candidate's opt-in buffered
PostgreSQL writer on the existing order-bearing fixture, unchanged prices/strategy/costs/evidence/log level. Use
2,000 decisions (200 fills), one warmup followed by five serial alternating pairs, with a 128-group queue,
32-group batches and the established byte/deadline defaults. Include run-start, replay, final drain, result persistence,
close and fresh-process readback. Measure startup separately and retain every sample. No other validation jobs run
concurrently with measured pairs. Require at least 80% less producer database-write waiting inside cycles (including bounded capacity and
barrier waits), no greater than 5% median full-completion regression, exact existing economic/evidence-oracle parity,
and no hot-loop reads of just-written account/order/plan/charge evidence. Report cycle p50/p95 and final drain rather
than moving unmeasured work into shutdown. Real recorded-open/action/financing/basket/terminal/short and E1–E8
known-answer fixtures exercise correctness separately. The 100,000-decision, managed-worker and universe full-scale
release campaign remains the dedicated release qualification; this bounded campaign proves the integration task's
producer-wait target without claiming the initiative's full-run release target.


The shared readback oracle now orders `run_events` lifecycle upserts by `(decision_ts, cycle_id)`, rather than `ctid`:
PostgreSQL can relocate updated heap tuples when batching changes. Every retained field and economic timestamp is
still hashed; append-only order/account journals retain append-order comparison. An initial 200-decision smoke pair
had identical economic digests and a `run_events` hash mismatch under heap ordering. The correction is applied to
both checkouts, has a mutation-sensitive contract test, and is recorded with those initial reports. No numerical
values, decisions, risk outcomes or tolerances were normalized to pass a comparison. Qualification imports the same
harness/oracle for both variants and asserts production code came from the selected checkout.

A final identity review also requires every SQL-backed replay using fresh working facts to reject a previously retained
run ID, including the synchronous path. Otherwise that cache could miss an old policy/charge from the same identity.
This is an explicit fresh-attempt safety restriction, tested to leave prior success unchanged, not a change to valid
backtest financial results. The first passing campaign is retained under `before-identity-guard/`; the final campaign
is rerun after that guard. The existing paired-ratio spread rule (maximum minus minimum no greater than 0.15) also
rejects inconclusive timing rather than accepting a noisy median.


### Delivered replay measurements and checks

Final five-pair medians against clean `5254183` on Python 3.12.9, PostgreSQL 16.11 and the 24-CPU WSL2 host, with
native-thread settings fixed to one:

| Measurement | Synchronous baseline | Buffered candidate |
| --- | ---: | ---: |
| Producer database-write wait inside cycles | 12.984 s | 0.406 s |
| Full completion, persistence, close and fresh-process read | 20.095 s | 13.036 s |
| Core replay including its final accounting/status barriers | 18.050 s | 10.638 s |
| Cycle p50 | 5.948 ms | 3.223 ms |
| Cycle p95 | 31.511 ms | 15.000 ms |
| Post-result flush/close | 0.107 ms | 19.311 ms |

Producer waiting falls **96.9%** and full completion **35.1%** on this bounded fixture. All five pairs have exact
canonical economics and all fifteen retained-table fingerprints; candidate cycles issue no SQL reads or writes on
the producer connection. All 7,204 accepted groups are committed on return from the campaign, with zero pending
bytes/groups. Queue capacity reaches 128 groups, so measured producer waiting includes real backpressure. The
paired full-time ratios range 0.608–0.675 (spread 0.067); the repeatability gate passes. Setup is measured separately.
Post-result flush is not the total core barrier cost: the core drains before final SQL accounting and success, already
included in core/full elapsed time. Raw reports expose cumulative writer barrier and SQL-connection timing as well.

Evidence lives in `artifacts/qualification/async_replay/`: every measured/warmup JSON, source hashes, shared economic
oracle identity, the earlier campaign, initial smoke and `verification.json`. Per-sample JSONL files remain local.
The final baseline warmup overlapped the tail of the final test process; both warmups are excluded and all measured
pairs ran alone. No 100,000-decision, managed E1 or universe-scale release result is inferred from this prefix.

From the repository root with the guarded PostgreSQL profile configured and a clean archive of `5254183` at the
named baseline path, the executed campaign command was:

<!-- verified: integration:postgres tests/trader/backtest/async_replay_campaign.py -->
```bash
PYTHONPATH=/home/jared/Trader/src:/home/jared/Trader uv run python tests/trader/backtest/async_replay_campaign.py --baseline-root /tmp/trader-replay-baseline-5254183 --output artifacts/qualification/async_replay
```

The exact development commands, results and intentional skips are retained in
`artifacts/qualification/async_replay/verification.json`. The broader checkpoint passed 651 runtime/storage/account
checks; the actual-PostgreSQL and E1–E8 profile selection passed 49. Final identity-guard regressions passed 201 core
backtest checks; the asynchronous PostgreSQL workflow passed 18, including held commits, rejected admission, partial
and rejected fills, action/financing/short/basket accounts, result-construction failure, failed writes, unchanged prior
success and honest admission logs. Fifteen retention/oracle tests and 44 architecture/logging checks also pass. These
counts overlap and must not be summed. Documentation/example checks and touched-Python Ruff are required before
commit. No notebook, package distribution, external broker or managed-publication changes are qualified here.

### Completion and publication qualification

`tests/trader/backtest/test_completion_postgres.py` holds final commits, injects failure/deadline expiry, verifies
independent prefix inspection and fresh-process receipts, rejects an enclosing SQL transaction, and checks delayed
progress plus funded daily/matched report publication. `tests/trader/event_store/test_console_completion_postgres.py`
proves the existing read view cannot display core success before the final commit. Research receipt-shape/identity
failures are checked by `tests/trader_research/experiments/test_backtest_completion.py`.

The managed authoring journey runs both synchronous and buffered PostgreSQL, human and JSON logs, actual isolated
strategy/risk code, failed publication and same-identity retry rejection, idempotent saved-result reuse, and fresh-process
readback. Freeze the runtime Python source throughout this test: admission pins its digest, so editing it during the
run correctly invalidates that qualification attempt. These are bounded correctness checks, not the release-scale
performance campaign. Core elapsed time includes final drain and owned-store shutdown; research logs include artifact
publication time.

<!-- verified: integration:postgres tests/cross_package/workflows/test_python_research_journey_postgres.py -->
```bash
uv run pytest tests/cross_package/workflows/test_python_research_journey_postgres.py -q
```


## Reservation transition verification

The pure account commitment API is verified by production known-answer and sequence tests. These cover the accepted
funded decision table, interleaved partial fills, fee budgets/overruns, confirmed cancellations versus uncertainty,
late reconciled fills, stale account versions, bounded terminal retention, original basket membership, explicit credit,
borrow/collateral/mark coverage and conservative independent-fill exposure. Existing portfolio, complete-basket and
short-execution checks guard the reusable arithmetic boundary. No runtime coordinator or broker adapter changes here;
there is no new speedup or full backtest-equivalence claim. Accepted changed admission examples remain separate.

<!-- verified: manual development qualification; pure deterministic tests, no external services -->
```text
uv run pytest tests/trader/portfolio tests/trader/cycle/test_risk_admission_baseline.py tests/trader/cycle/test_risk_admission_proposal.py tests/trader/cycle/test_risk.py tests/trader/backtest/test_complete_baskets.py tests/trader/backtest/test_short_account_execution.py -m 'not postgres' -q --tb=short --junitxml=/tmp/trd540-domain.xml
uv run pytest tests/cross_package/documentation/test_package_documentation.py tests/cross_package/documentation/test_agent_orchestration_docs.py tests/cross_package/documentation/test_controlled_qualification_docs.py tests/cross_package/documentation/test_research_capability_docs.py tests/cross_package/documentation/test_research_roadmap_docs.py tests/cross_package/boundaries/test_distribution_dependency_direction.py tests/cross_package/boundaries/test_core_extension_surface.py tests/cross_package/boundaries/test_repository_test_architecture.py -q --tb=short --junitxml=/tmp/trd540-docs.xml
uv run ruff check src/trader/portfolio/reservations tests/trader/portfolio/test_reservations.py tests/trader/portfolio/test_reservation_capacity.py
git diff --check
```

PostgreSQL/managed-worker/performance/paper campaigns are intentionally deferred to coordinator integration and release
qualification: this tranche changes a standalone pure state machine, without persistence, broker calls, cycle wiring or
managed transport. The executable public usage example runs in the package documentation check. The normal strategy
research tutorial is unchanged because no researcher execution workflow changed. No notebook or packaging change needs
additional qualification.

### Managed Python transport profile

The qualification-only `tests/trader_research/experiments/transport_profile/campaign.py` compares full bounded-window
JSON transport with a causal delta prototype using actual admitted Linux Bubblewrap workers. That historical spike
left production unchanged; the integrated production protocol is qualified below. The runtime was staged once, including two inspectable test worker modules, and its full source/environment
identity is pinned before admission. Both variants use identical strategy/risk code and the same pinned runtime.
Read [the proposed boundary](../../trader_research/docs/architecture.md#measuring-custom-python-transport-before-changing-it)
before interpreting the numbers as an implementation recommendation.

The frozen scope is 1,000 decisions per run: one symbol with 32-bar windows for an E1 mean-reversion engineering case,
and eight symbols with 256-bar windows for a universe case. Both use real maintained account/execution behavior,
one-minute delayed fills, fees/slippage, declared 64-terminal-order risk history, synchronous PostgreSQL evidence and canonical
research publication. The window sizes are not total replay lengths. Five alternating pairs follow one excluded
warmup pair per workload. Run the campaign without other tests or benchmarks on the host. A replay is complete only
after writer close and fresh-process evidence readback; cold worker startups and admission are retained separately.
Every sample includes source admission, matching the frozen author/admit/run journey. It does not model an
optimisation campaign reusing an already-admitted implementation. Startup can dominate a short-window trial;
workload-specific no-go results must not be generalized to longer trials or reused admission.

The unchanged exact economic oracle compares result economics, ordered hashes of fifteen evidence tables, admitted
researcher intent and source/environment identities. It normalizes only its already-declared wall clocks and random
surrogate IDs. The profile keeps bytes, host payload-copy/JSON/pipe time, worker decode/context/user CPU and wall time,
RSS, bounded history size, and context materialization. Detailed nested timers overlap. The transport estimate is
host payload copying plus request wall time minus worker callback time; pipe/scheduling/supervision residual is not
claimed as pure kernel wait. JSON byte counting and timing add measurement overhead to both variants. The candidate
still rebuilds the closed worker context; it changes transport, not researcher computation or mathematical order.
RSS values are process high-water marks, not an aggregate concurrent process-tree memory measurement. The staged
runtime reproduces the baseline before coordinator/reservation integration; it does not qualify later merged code,
buffered persistence, a larger managed release campaign, or every possible researcher computation.

The predeclared go gate requires at least 15% transport share and at least 10% predicted complete-run improvement.
This harness additionally requires at least 10% observed paired improvement and paired-ratio spread at most 0.15;
fewer than five pairs are inconclusive. No new production protocol or release-scale speedup follows from a spike.

Reproduction uses a frozen checkout, Linux/Bubblewrap, a qualified numerical environment (including SciPy), and the
explicit guarded disposable `PG_TEST_*` database profile. Run
`.venv/bin/python -m tests.trader_research.experiments.transport_profile.campaign campaign --count 1000 --pairs 5 --output artifacts/qualification/python_transport/retained`
from repository root, choosing a fresh output directory. Existing evidence is never overwritten. Source hashes,
qualification overlays, environment, raw per-run counters, warmups, exact comparisons and the decision are retained.
The accompanying `check` operation performs real admitted-worker revision/reset/failure probes without PostgreSQL.

Verification includes
`.venv/bin/python -m pytest tests/trader_research/experiments/test_transport_profile.py -q --tb=short` for causal
revision/eviction, scope/reset, stale/missing versions, future perturbations and fresh account/label values. Actual
worker probes confirm revised outputs, fresh reset and terminal rejection of missing/skipped/future/restart deltas.
Existing Linux authority, source/environment and risk-history tests are run separately, together with the mandatory
documentation checks and Ruff. Public examples/tutorials need no API change: this delivers profiling evidence only.


The retained 2026-10-18 campaign ran alone on an AMD Ryzen 9 5900X (24 logical CPUs), WSL2/Linux, Python 3.12.9,
PostgreSQL 16.11 with synchronous commit and fsync enabled, and native numerical thread counts fixed to one.
Production source was `85db5dbfe065cdb9bde7bf28edfee960c1170a4f`; the admitted staged runtime digest was
`fa06b03c43b80878bc47daad47f4c0b5e4be37141ba8a6910cf93b1b20166db3`. The source/overlay/harness/lock hashes,
24 raw reports (including four warmups), fault probes and decision are committed under
`artifacts/qualification/python_transport/retained/`. `verification.json` records exact checks and local runtime-log
hashes. All twenty measured replays completed 1,000 decisions with zero failed cycles and fresh-process readback;
each full/delta pair matched economics, admitted intent and all fifteen ordered evidence-table hashes exactly.

| Workload | Full median | Delta median | Transport share | Predicted improvement | Median paired improvement | Decision |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| E1 engineering: 1 symbol, 32 bars | 23.77 s | 21.44 s | 12.59% | 8.40% | 8.68% | Defer for this scope |
| Universe engineering: 8 symbols, 256 bars | 209.17 s | 70.34 s | 81.34% | 65.49% | 66.29% | Proceed to bounded-delta implementation |

Median paired improvement is the median of five paired ratios, not a ratio of the two median durations. Paired
ratio spreads were 7.56 and 4.05 percentage points respectively. Every run included six cold worker starts: four
for admission and two for execution. Their median summed time was 12.52 s for full E1 and 13.89 s for full universe.
This explains the short E1 result; longer E1 runs and already-admitted reuse remain unqualified.

For the universe case, median strategy payload-copy time fell from 112.84 s to 5.41 s, host JSON encoding from
23.35 s to 0.43 s, and request traffic from 612.39 MB to 61.23 MB (decimal MB, including reset). Worker context
construction remained 23.69 s versus 24.77 s. User strategy computation was only 0.37 s versus 0.21 s; these are
small wall-time counters, not evidence of changed mathematics. The original economic oracle proves equivalent
outputs. Peak strategy requests were 612,870 bytes full and 669,643 bytes delta: reset metadata can make the first
delta request larger even while cumulative traffic falls. E1 request traffic fell from 9.84 MB to 1.55 MB.

The full bounded risk-history path is unchanged: 64 terminal rows plus active orders, reaching 65 rows for E1 and
72 for the universe. Universe risk requests totalled 19.27 MB with a maximum 39,653-byte request in either variant;
median risk payload-copy time was about 0.77 s. This evidence supports optimizing repeated bar detachment and JSON
transport, not risk-history deltas or strategy threading. Host CPU fell from 153.25 s to 21.03 s in the universe
profile; host maximum RSS medians were 144,012 and 142,792 KiB. Worker CPU/RSS and all nested phase counters remain
in each raw report; these process high-water figures do not establish a memory-performance improvement.

The decision enables a subsequent production transport change for the measured universe scope, subject to source
admission, authority, reset/revision/cutoff checks, unchanged economics and new measurements on integrated code.
No production speedup ships in this profiling tranche. It does not qualify buffered persistence, later coordinator
changes, the larger release campaign, E1–E8 scientific acceptance, or all researcher workloads. The mandatory docs
and test-architecture checks passed (55), the pure protocol/gate suite passed (15), existing real Linux isolation and
bounded-history tests passed (11), and six actual staged-worker fault/reset probes passed. Ruff and whitespace checks
also passed. Full non-Postgres, notebook, packaging and release-scale suites were intentionally not repeated: no
production Python, package surface, notebook or release qualification changed.

## Scoped paper account recovery development qualification

The retained [verification manifest](../../../artifacts/qualification/paper_account_recovery/verification.json)
records the exact environment setup, commands, results and Python source fingerprint for the 2026-10-19 development
qualification. It integrates gathered admission with scoped service recovery. A dedicated guarded PostgreSQL database
supplied durable facts; broker fixtures supplied read-only observations and local acknowledgments. No provider credentials
or external order calls were used.

The focused 66 cases prove account/coverage isolation, bounded raw reads and retained history, partial-fill and
fresh-session idempotence, original source provenance, fresh completed marks, uncertainty refusal, SQL deadlines and
atomic publication. The actual-service test executes two real cycles: managers see scoped recovered history, admission
counts zero then one and, at that recovery-only checkpoint, the `scoped_history` authority label. The integrated
execution-owner test now expects `reserved_account`. A real psycopg cursor tracer observes order inserts but
rejects any cycle `SELECT`/`WITH` against `order_events`. This proves removal of per-risk history queries without claiming
a measured throughput improvement.

<!-- verified: integration:postgres tests/trader/runtime/test_paper_account_recovery_postgres.py tests/trader/runtime/test_paper_recovered_cycle_postgres.py tests/trader/runtime/test_paper_recovery_settings.py tests/trader/broker/test_alpaca_recovery_boundary.py -->
```bash
uv run --no-sync pytest tests/trader/runtime/test_paper_account_recovery_postgres.py tests/trader/runtime/test_paper_recovered_cycle_postgres.py tests/trader/runtime/test_paper_recovery_settings.py tests/trader/broker/test_alpaca_recovery_boundary.py -q --tb=short
```

Use the repository's guarded PostgreSQL verification environment. The recorded isolated environment was created with
the agents, console, knowledge and optimization extras plus the docs group; SciPy 1.18.0 from the lockfile was installed
explicitly for the qualified numerical environment. Documentation subprocess checks require that environment's `bin`
directory on `PATH`.

The broader runtime/broker/PostgreSQL schema run passed 234 tests and found one stale boundary assertion naming the
removed cycle order-state module. Removing that obsolete list entry made all 12 tests in its owning boundary module
pass. The combined package-documentation and distribution/core/test-architecture group passed 59 cases, including
the new settings doctest and real managed Python admission examples. Initial documentation failures were missing SciPy
and an incomplete shell `PATH`; the completed environment passed the whole group. Scoped Ruff and `git diff --check`
also passed. No notebooks or distribution metadata changed.

This historical qualification establishes the startup/reconciliation baseline and scoped risk handoff. Confirmed
execution-owner integration is now covered below; changed periodic refresh policy and full paper release qualification
remain separate. Bounded raw-history overflow fails explicitly; this is not a scalable latest-order projection. The integrated
public research journey and transport measurements retain their own qualification evidence and scientific limitations.


### Cycle coordinator qualification

`tests/trader/cycle/coordination_campaign.py` runs the frozen protocol retained in
`artifacts/qualification/cycle_coordinator/protocol.json`. It compares archived production source `5bda01a` with the
candidate using one excluded warmup and five alternating pairs. The 5,000-cycle no-order/no-op-store control isolates
the same market-event pipeline span plus run lifetime, preparation and cleanup; whole-cycle/full-run time is reported
separately. Its repeated fixed input is an overhead control, not durable throughput. The coordination gate is at
least 50% reduction, with no more than 5% median complete-run regression in real PostgreSQL cohorts: 2,000 order-heavy,
1,000 maintained-signal, 1,000 universe and 512 admitted managed-Python decisions. Pair spread above 0.15 is inconclusive.

Use a frozen source tree and exclusive host, the guarded disposable `PG_TEST_*` profile, and fixed native thread
counts. Full timings include source admission/worker startup when relevant, execution, final writer close/publication
and fresh-process readback. Existing exact economics, fifteen ordered evidence-table hashes and admitted researcher
intent are compared; only documented volatile IDs/wall time and source-derived admission identity are normalized.
Raw reports retain the actual before/after source/harness/lock hashes, environment and p50/p95 cycle timings.
This is bounded development qualification; the larger 100,000-decision/10,000-managed release campaign remains separate.

The direct `test_coordinator.py` and `test_coordinator_completion.py` checks cover custom async streams, gathered
ordering, owner-thread broker calls, current correlation contexts, immutable composition, invalid resource reuse,
child-task/generator cleanup and failed close before terminal publication. Existing core/cycle/runtime tests cover
scopes, delayed fills, risk rejection/resizing, baskets, no orders, missing/future data and snapshot/evidence cadence.
Actual PostgreSQL and Linux managed-worker checks exercise the retained durable and isolated boundaries. No managed
transport optimization or paper broker refresh policy changes here.

The 2026-10-19 retained campaign compared clean `5bda01a` against the coordinator source hashes in
`artifacts/qualification/cycle_coordinator/retained-final/manifest.json`. Five paired medians passed:

| Cohort | Decisions | Baseline full run | Coordinator full run | Change |
| --- | ---: | ---: | ---: | ---: |
| Minimal non-durable control | 5,000 | 3.073 s | 1.877 s | 38.92% faster |
| Order-bearing PostgreSQL | 2,000 | 11.944 s | 11.096 s | 7.10% faster |
| Maintained signals | 1,000 | 14.253 s | 13.576 s | 4.75% faster |
| Complete universe | 1,000 | 7.465 s | 7.049 s | 5.58% faster |
| Admitted Python | 512 | 17.718 s | 17.724 s | 0.036% slower |

The separately measured minimal coordination span, including resource construction/preparation/close, fell **52.17%**,
passing its 50% gate. Every real cohort stayed within its 5% regression bound. Median cycle p50/p95 changed from
0.601/0.696 ms to 0.365/0.441 ms in the control, 3.827/15.650 to 3.502/14.445 ms for orders,
11.925/22.624 to 11.297/21.131 ms for signals, 3.791/23.374 to 3.523/22.137 ms for universe and
4.135/4.796 to 3.954/4.621 ms for managed Python. These are medians of each retained sample's percentiles.
Managed timing includes six cold starts for admission and execution; their inclusive startup span was 12.151 versus
12.191 seconds. Startup and roundtrip counters overlap and must not be added. This short author/admit/run/reopen
cohort establishes no material end-to-end speedup; it does not qualify amortization across longer trials.

The measured environment was Ryzen 9 5900X, Python 3.12.9, WSL2 Linux and PostgreSQL 16.11 with `fsync` and
`synchronous_commit` enabled and numerical thread counts fixed at one. All raw samples, CPU/RSS, SQL counts,
source/lock/harness hashes and pair spreads remain in `retained-final/`. Runtime JSONL files remain at the paths
and SHA-256 digests listed in `verification.json`; the compact measurement JSON is committed.

Orders, signals and universe have exact economic and ordered fifteen-table parity. The original generic comparison
stopped on two managed risk tables: re-admitting the same code under a changed platform correctly produces a different
implementation ID, composition fingerprint and composition record ID. The frozen protocol permitted this verified
source-derived difference. The separate readback-only `coordination_identity_audit.py` reopens every original paired
schema under its original source tree, revalidates admissions, reproduces all original raw hashes and retains the raw
risk rows. It verifies derived IDs before substituting only the admitted manager identity and composition derivatives.
All five pairs then match exactly, including every quantity, order body, risk outcome, manager parameter and evidence
sequence. `managed-identity-audit-summary.json` supplements the unchanged original reports; it does not rewrite timings
or silently exclude risk evidence. Eight focused audit tests reject tampered identities and retain economic/configuration
differences. The initial mismatch and the earlier relative-output launcher failure are retained as diagnostics.

`verification.json` retains exact commands and test cases: the 455-test core checkpoint, 24 final coordinator/cleanup
checks, PostgreSQL and actual Linux managed journeys, 18 final paper/E1–E8 cases, docs/boundary checks, Ruff and mypy.
An initial recovered-paper fixture failure used bars older than its one-day freshness window; freezing the fixture's
clocks fixed that test without relaxing production policy. No notebook, distribution or normal research tutorial flow
changed. This evidence compares the named baseline with the coordinator alone; combined research-policy integration
and release-scale performance require their own checks.


## Integrated research release qualification

This section retains the original release protocol and revision-labelled checkpoints. The PO later reduced delivery
to [indicative development evidence](#indicative-integrated-development-evidence); the exhaustive matrix is deferred.
Those historical requirements do not turn unrun cohorts into passing results.

The original campaign compared runtime `0da86ec` with production source `488e6a4` using
`tests/cross_package/qualification/research_release_suite.py`. This is an engineering gate for faster,
durable E1–E8 execution, separate from scientific experiment acceptance and paper trading release.
The candidate uses buffered PostgreSQL with 128 pending groups and batches of 32, with explicit
32 MiB group/batch budgets inside the 64 MiB total bound; the original baseline uses synchronous
PostgreSQL. Other writer limits retain their documented defaults. The 8 MiB group default cannot
publish the full 100,000-point portfolio/benchmark curves as one aggregate metrics event.
`research_publication_capacity.py` proves this representation limit without pretending to run a
strategy; retained full replay must additionally prove that the complete actual result fits the profile. No production tuning
is performed during measurement.

The frozen matrix is 100,000 order-heavy decisions/10,000 fills, 10,000 managed Python decisions,
10,000 aligned-universe decisions, 10,000 maintained-signal decisions and 10,000 signal-phase evaluations.
Each full workload has excluded 1,000-decision warmups and five alternating baseline/candidate pairs.
Every retained sample is a fresh process; database caches are warmed, not artificially cleared. Setup is
reported separately. Complete timing includes construction/admission, execution, result publication,
writer drain, fresh-process SQL readback and evidence authentication. Retained measurements must run
without competing tests or benchmarks.

Acceptance requires at least 25% lower order-heavy median, no greater than 5% representative regression,
paired-ratio spread at most 0.15, zero candidate risk-history SQL, and at least 80% lower order-heavy
producer database-write wait (SQL writes and transaction completion plus writer admission/barrier waits;
read execution/fetch and background-writer SQL are excluded). Writer health must show a complete drain, no more than 128 accounted groups or
64 MiB accounted bytes. Parent and child peak RSS each have a 2 GiB ceiling. The phase gate remains
20% lower signal/evidence construction time. The history check now measures the same 4-active/8-terminal
working state over 0/10,000/100,000 stored rows; SQL elimination is asserted and p95 growth from 10,000
to 100,000 must remain at most 10% for delivery. Timing failures remain failures, even when economics match.

`research_release_evidence.py` retains original hashes alongside semantic hashes. Its comparison is
explicit about previously delivered contract changes:

| Changed evidence | Authentication before comparison |
| --- | --- |
| Durable completion and writer binding | Public completion verifier checks the persisted run binding and committed stream prefix in a new process. |
| Account admission and review identity | Require the labelled unconstrained policy, exact configured fees/slippage and current defaults; reconstruct both original scope fingerprints. |
| Order admission metadata | Check proposal identity/order, reserved quantity, monotone admission ordinal, policy, control version, costs and consistent lifecycle evidence; retain a separate admission digest. |
| Risk quantity JSON representation | Verify each original decision ID, then normalize only exactly equal integer/float quantities and regenerate comparison IDs. |
| Managed risk attribution | Verify both admitted source bundles, original composition fingerprints and known old wrapper/new manager descriptors; preserve manager position, before/after orders, outcome and reason. |
| Expanded managed admission fixture | Verify original fixture IDs, remove only the newly explicit empty history/account and zero admission count, and compare all researcher code, parameters, dependencies, seeds and actual/expected fixture outcomes. |

All financial values, fills, fees, positions, market timestamps and producer journal ordering remain exact.
The producer captures each order/portfolio event identity once, before persistence. Fresh readback requires
a complete, unique one-to-one join of those identities to committed rows and compares every field in that
actual emission order. PostgreSQL `ctid` is retained only in original diagnostic hashes: heap page space can
be reused for later small rows, so physical address cannot stand in for execution order. The real PostgreSQL
`test_research_release_postgres.py` contract clusters the table by another key, proves unchanged logical
evidence and rejects missing/reversed producer facts.
Risk traces compare in decision/cycle/order/manager order rather than source-dependent hash order. New or
unexplained fields fail comparison; no risk table or financial outcome is discarded. The 20 oracle
contracts in `test_research_release_evidence.py` prove that altered economics/provenance, false completion,
resource excess or missed performance gates cannot pass. These contracts are not measured speed evidence.

Run the serial campaign with the guarded `PG_TEST_*` profile and the same locked interpreter for both trees:
`uv run python tests/cross_package/qualification/research_release_suite.py --baseline-root /tmp/trader-release-baseline-0da86ec --candidate-root "$PWD" --output /tmp/trader-release-qualification`.
The output directory must not exist. Its manifest pins imported production and harness content; raw JSON,
JSONL/log files, excluded warmups, all five pairs and the verdict remain retained. Follow with the actual
Python author/validate/backtest/inspect/reopen workflow in both human/JSON and synchronous/buffered modes,
the E1–E8 independent known answers, and writer failure/backpressure/crash checks. Exact execution receipts
and final release verdict belong in the retained qualification record. At this documentation checkpoint,
the release-scale measurements are not yet complete; earlier component gains are not a release claim.

Regression fixtures now supply explicit host-owned control/history inputs and an isolated MCP environment.
The reproducible sample checks completion-to-run identity independently before comparing economics across
separate run IDs. These test corrections preserve rejection, ingestion ordering and diagnostic-lineage
assertions; they do not alter production behavior or relax completion verification.

The first full-size order candidate was stopped for a separate production scaling diagnosis: account refresh
revalidated every retained completed reservation, and unrelated evidence events scanned that history before
checking their kind. At 10,000 terminal records, isolated mean costs were 12.93 ms and 208.9 microseconds
respectively. These are operation diagnostics, not release timings. The retained checkpoint and exclusion
records are in `artifacts/qualification/research_release/verification.json`; TRD-554 and TRD-555 were required
before the refreshed candidate freeze and full matrix described below. No performance or economic acceptance threshold is relaxed.

### Account refresh scaling verification

`tests/trader/portfolio/test_reservation_refresh.py` proves exact state/capacity equivalence to fully
validated replacement, unchanged constructor rejection, detached inputs, zero terminal validations and
host rollback. Run `uv run pytest tests/trader/portfolio/test_reservation_refresh.py -q`.
The production-operation diagnostic is `tests/trader/portfolio/reservation_scaling.py --output PATH`,
run with the same interpreter and the chosen source root on `PYTHONPATH`. It records 100 samples after
five warmups at 0/1,000/10,000 completed orders. The retained baseline and refresh records are under
`artifacts/qualification/reservation_scaling/`; this is not an end-to-end release speed claim.

`tests/trader/cycle/test_admission_observation_filter.py` uses adversarial payload/book objects to prove
non-lifecycle evidence cannot inspect either. Gathered admission and reservation sequence tests continue
to own partial fills, duplicates, uncertainty, terminal repair and rollback. The same scaling diagnostic
records unrelated-observation cost at 0/1,000/10,000 retained terminal records.

The reservation scaling corrections are committed in `b1a033f` and `72a12ac`. The refreshed release
candidate at this checkpoint was `72a12ac`, compared with original `0da86ec` using unchanged acceptance gates. Earlier
interrupted attempts remain excluded; their checkpoint evidence applies to its named `488e6a4` source.

Measured production-operation means (100 samples after five warmups; same retained-history fixture):

| Completed reservations | Refresh before / after | Unrelated observation before / after |
| --- | --- | --- |
| 0 | 20.37 / 21.14 µs | 0.997 / 0.255 µs |
| 1,000 | 1308.21 / 20.58 µs | 21.311 / 0.290 µs |
| 10,000 | 12700.47 / 20.40 µs | 215.583 / 0.257 µs |

At 10,000 completed reservations, these are 99.84% and 99.88% lower operation costs.
Actual order/fill transitions still validate their lifecycle changes. The measurements establish neither
a whole-backtest speedup nor scientific acceptance. The five-pair release campaign retained at that checkpoint
was subsequently deferred by the PO; the completed development scope and its limitations are recorded below.

### Full-scale checkpoint and remaining writer admission pressure

The first corrected `72a12ac` / original `0da86ec` pair completed 100,000 decisions and 10,000 fills:
full replay, publication, drain and fresh-process readback fell from **1,044.97 s to 744.38 s (28.77%)**.
Exact economics and authenticated metadata match. Candidate cycle SQL is zero; all 340,004 admitted groups
are committed, with no pending groups/bytes. Peak accounted groups/bytes are 128 / 33,648,575; parent/child
RSS are 547,964 KiB. The complete serialized result is 17,773,051 bytes, within the declared 32 MiB profile.

The separate producer database-write-wait reduction is **73.91%, below the 80% target**. Writer health records
96.18 s of actual admission-condition waiting; the producer made no cycle SQL calls. The campaign was
stopped during baseline sample 2 to investigate this backpressure. This is one measured pair, not a
five-pair median or a completed release verdict. The raw reports, frozen manifest, interruption and hash
inventory are under `artifacts/qualification/research_release/retained-corrected/`; `checkpoint.json`
records the comparison. Existing phase, resource and economic gates remain unchanged.

At that checkpoint the PostgreSQL sink emitted one ledger INSERT for every new group: 340,004 groups
contributed to 761,267 worker write statements. The subsequent ledger consolidation is documented below.
It does not regroup financial events, remove diagnostics, increase queue bounds or change durability.
That checkpoint retained the original five-pair release gate; the current development scope is documented below.

## Ledger insert consolidation

The sink inserts each batch's new ledger identities with one bounded SQL statement, while domain
writes retain their original ordering and each group retains its digest/event count. Same-batch
retries validate against the pending map; committed retries validate against durable rows. Actual
PostgreSQL tests cover mixed old/new retries, conflicting pending duplicates, foreign ownership,
sequence gaps, whole-batch rollback, lost acknowledgment, killed writers and withheld receipts.
No writer limits, durability settings, useful log events or research-facing APIs change.

Direct measurements compare `aac041b` with the ledger-consolidated source. The initial existing
256-group/four-events-per-group stress cohort gave **10.66%** lower median drain (0.167121 to
0.149312 seconds), below the 20% target. Its initial SQL counter mistakenly counted Parse messages;
prepared-statement reuse requires counting Execute messages through their Bind/Parse identities.
Original results remain in `artifacts/qualification/ledger_batching/initial/`; the corrected trace
interpretation is retained separately. Neither timings nor the failed drain gate are overwritten.

A read-only query of the retained full release run found group sizes `{1: 310003, 2: 10001,
3: 10000, 4: 10000}`. Before the second campaign, the direct workload was frozen at 1,700 groups,
with a repeated 31:1:1:1 mix of one/two/three/four domain writes and batches of 32. This is a
representative **group-size** workload, not a replay of the actual strategy or its event-family mix.
Five alternating pairs after excluded warmups reduced median direct drain from **0.550958 to
0.413782 seconds (24.90%)**. Real protocol execution counts fell from **32 to 1 ledger INSERT
per full batch (96.875%)**. Every domain-row and per-group ledger digest matches exactly.
Sparse final batches retain all rows. Evidence is in `ledger_batching/release-mix-verified/`.
The 20% direct-drain target passes for this release-size mix; it does not pass for the four-event
stress case. The separate whole-run 25% elapsed and 80% producer-wait targets are evaluated in the indicative
integrated cohort below; this component measurement cannot establish either target by itself.

Run `uv run --no-sync python tests/trader/event_store/ledger_batch_campaign.py --baseline-root
/tmp/trader-ledger-baseline-aac041b --output /tmp/trader-ledger-measurement` with the guarded
`PG_TEST_*` profile; the output directory must not exist. `ledger_batch_workload.py` authenticates
the selected import tree, checks the guarded database and retains fresh durable rows/digests and
actual protocol traces. `test_ledger_batch_evidence.py` verifies prepared-statement counting.
Exact verification commands and results are retained in
`artifacts/qualification/ledger_batching/verification.json`. No notebook, packaging or public
usage change is involved; the existing Python author/validate/run/inspect/reopen journey is rechecked.


## Indicative integrated development evidence

The PO revised this tranche to indicative development evidence, not release qualification. The earlier
release protocol remains reproducible and its historical thresholds are unchanged; finishing every
cohort is deferred. The campaign was stopped during the fourth universe pair. Incomplete samples
are excluded from performance claims and no whole-matrix pass is asserted.

Measured source `3d94f71` is compared with original `0da86ec` using real PostgreSQL, alternating
baseline/candidate processes and excluded warmups. Full time includes execution, publication, drain
and fresh-process readback, not merely queue admission. Completed cohorts each contain five pairs:

| Workload | Baseline median | Candidate median | Indicative improvement |
| --- | --- | --- | --- |
| 100,000 order-heavy decisions / 10,000 fills | 1,089.84 s | 758.44 s | 30.4% |
| 10,000 admitted custom-Python decisions | 67.39 s | 40.13 s | 40.5% |

Every completed cohort passes exact economic and authenticated metadata comparison, bounded writer/RSS
and complete-drain checks. Order-heavy producer write wait falls about 80.5%; cycle risk-history SQL
is zero. These are local synthetic workload observations, not a promise for every strategy. Universe
has three complete pairs but no final cohort verdict; maintained-signal and phase cohorts were not
run in this campaign. All eight independent E1–E8 economic known answers match the original baseline,
and the real public Python journey is separately tested in human/JSON and synchronous/buffered modes.

The buffered profile is opt-in: 128 pending groups, batches of 32, 32 MiB atomic group/batch limits
and 64 MiB total accounted bytes. The 100,000-point result requires the enlarged atomic limit; the
8 MiB default is insufficient for that publication. Existing useful logs and durability remain intact.
The measured gains cover the accumulated refactor versus the original runtime; they are not the
incremental ledger-only improvement documented above. No scientific strategy or robustness acceptance
is implied, and no full paper release is claimed.

Retained compact reports and the frozen manifest are in
`artifacts/qualification/research_release/retained-ledger/`. The final
`artifacts/qualification/research_release/development-evidence.json` records exact verification
commands/results, the PO scope revision, raw evidence inventory and intentional exclusions.
The harness remains available as `tests/cross_package/qualification/research_release_suite.py`;
resuming full release qualification requires a fresh exclusive campaign, not relabelling these partial
reports as a complete matrix. Public APIs and tutorial steps are unchanged.


## Hot-path documentation contract map

The [implementation walkthrough](runtime_hot_path_and_reconciliation.md#hot-path-overview) follows the integrated
research, confirmed paper execution and causal worker transport paths. It teaches the control flow with verbatim
source excerpts and a concrete account example through persistence, recovery and shutdown. The repository
[exposition standard](../../../docs/README.md#exposition-standard) applies to the whole explanation, including its
later sections. This table is a review aid: source behavior and executable contracts substantiate the prose; a
link/anchor check alone does not.

`test_executable_fences_are_declared` checks each `source-excerpt` passage against its named Python source, allowing
only common indentation removal. The focused `test_source_excerpts.py` cases exercise acceptance and rejection of
drift, editorial omissions, missing/external sources and checkout-specific absolute paths. Source quotations are
reading material; runnable user examples retain their separate execution checks. Quotation fidelity cannot establish
that the explanation is complete or correct: review the surrounding prose and its examples against the implementing
branches, including failure paths.

| Claim | Implementation | Existing behavior checks |
| --- | --- | --- |
| One finite-window signal evaluation supplies value/evidence | `trader_standard.bar_signals`, `trader.signals` | `tests/trader_standard/strategies/test_signal_evaluation.py` |
| Run-owned loop, complete gather and ordered mutation | `cycle.coordinator`, `cycle.proposals`, `cycle.stream_pipeline` | `tests/trader/cycle/test_coordinator.py`, `test_coordinator_completion.py`, `test_gathered_admission.py` |
| Bounded history and immutable view; no replay risk SQL | `risk.history`, `cycle.risk_history` | `tests/trader/cycle/test_risk_history.py`, `tests/trader/backtest/test_risk_history_postgres.py` |
| Fresh host control blocks before submission | `control`, `cycle.stream_pipeline` | `tests/trader/cycle/test_control_admission.py`, `tests/trader/runtime/test_control_snapshots.py` |
| Validated reservation refresh avoids terminal rescans | `portfolio.reservations`, `cycle.admission` | `tests/trader/portfolio/test_reservation_refresh.py`, `tests/trader/cycle/test_gathered_admission.py` |
| Whole-group admission, sticky errors and real receipt barrier | `event_store.evidence`, `backtest.evidence` | `tests/trader/event_store/test_evidence_writer.py`, `test_evidence_writer_limits.py`, `test_evidence_groups_postgres.py` |
| Ledger batching preserves transaction/digest order | `event_store.evidence.postgres` | `tests/trader/event_store/test_writer_batching_postgres.py` |
| Final drain/status precede publication | `backtest.core`, `backtest.completion`, research backtest execution | `tests/trader/backtest/test_completion_postgres.py`, `tests/cross_package/workflows/test_python_research_journey_postgres.py` |
| Uncertain statuses are not terminal confirmation | `broker.alpaca_domain`, `runtime.account_recovery` | `tests/trader/broker/test_alpaca_broker.py`, `tests/trader/runtime/test_paper_account_recovery_postgres.py` |
| Bounded delta windows and fresh account/risk facts remain isolated | research `implementations.isolation` | `tests/trader_research/experiments/test_managed_python_linux.py`, `test_managed_risk_history_linux.py` |

For a documentation-only reconciliation, run the five mandatory documentation modules; when changing source-excerpt
verification also run `tests/cross_package/documentation/test_source_excerpts.py`. The focused behavior command below
supports review of the described runtime branches. PostgreSQL fault/reopen and actual isolation checks above remain
separate implementation evidence, not a claim that a prose change reran every suite. No benchmark, notebook or
packaging run is required when those surfaces are unchanged. Preserve their original evidence rather than inventing
a new release verdict.

<!-- verified: integration:repository tests/trader/cycle/test_coordinator.py tests/trader/cycle/test_gathered_admission.py -->
```bash
uv run --no-sync pytest tests/trader/cycle/test_coordinator.py tests/trader/cycle/test_coordinator_completion.py tests/trader/cycle/test_gathered_admission.py tests/trader/cycle/test_control_admission.py tests/trader/runtime/test_control_snapshots.py tests/trader/portfolio/test_reservation_refresh.py tests/trader/broker/test_alpaca_broker.py tests/trader_standard/strategies/test_signal_evaluation.py -q
```

When changing one of these boundaries, review the walkthrough, its diagram/modality table and focused references
together. Replace the obsolete current-behavior explanation; do not append a second conflicting description. Keep
measurements with source identity in this testing guide and live delivery status in Notion.


## Confirmed paper execution integration

The integrated owner applies unseen cumulative broker quantity, notional and fees, and publishes the complete actual
account with its fill evidence. Duplicate/late updates cannot charge twice; uncertainty retains exposure and requires
recovery. Both service portfolio-source modes use this account without broad per-cycle/per-fill balance reads. The
external delivery entry adds no streaming subscription. Direct external cycles require the recovered execution owner
before submission, and even unchanged observations with new execution IDs obey the retention bound.

The controlled PostgreSQL tests exercise recovery, partial/final fills, changed average price, cancellation carrying
a fill, duplicates/conflicts, bounded identities, stale proposal refusal and actual service handoff. Runtime/broker and
paper-admission fixture checks cover unchanged paths. Existing order/fill logs remain, while the removed REST refresh
logs no longer claim a poll occurred. No live broker action or exhaustive performance campaign is needed to establish
this boundary. Exact integration commands/results are retained in
`artifacts/qualification/paper_execution/integration.json`.


## Managed window transport integration

Managed strategy workers now use one bounded causal window protocol. This integration compares baseline `4dca309`
(full windows, including confirmed paper execution ownership) with the production transport from `9ff5e65` merged
with that baseline. Source hashes pin both trees. The same Python interpreter, guarded PostgreSQL database,
native-thread limits and serial timing window are used for both variants. Each sample includes actual source and
behavior admission, cold worker starts, canonical trial replay, publication, store close and fresh-process readback.
Neither source is replaced with the earlier qualification prototype.

The indicative plan was fixed before measurement: one excluded short warmup per source, three alternating
100-decision E1 pairs, one 1,000-decision E1 pair and two alternating eight-symbol/256-bar/1,000-decision pairs.
The thresholds remain at least 10% full-run median improvement for the approved universe workload and at most 5%
regression elsewhere. The smaller number of repetitions follows the development measurement scope; these are not
five-pair release certification or scientific acceptance of E1–E8.

| Workload | Retained pairs | Full-window median | Delta median | Median paired improvement |
| --- | --- | --- | --- | --- |
| E1: 1 symbol, 32 bars, 100 decisions | 3 | 17.23s | 16.89s | 1.96% faster |
| E1: 1 symbol, 32 bars, 1,000 decisions | 1 | 23.51s | 22.11s | 5.93% faster |
| Universe: 8 symbols, 256 bars, 1,000 decisions | 2 | 160.96s | 57.23s | 64.44% faster |

The original short E1 regression is retained under `artifacts/qualification/python_transport/production/`.
Its delta replay was faster in both pairs (1.722→1.192s and 1.503→1.220s), but behavior admission was slower
(19.905→23.812s and 20.430→21.802s). The matched serial comparisons resolve that guardrail without a further
speculative runtime optimization. Startup stays in the denominator, no failed sample is discarded, and the short E1
threshold is not weakened. Absolute times from different campaigns/environments are not an additional product gain.

All compared inputs, researcher intent, economics and ordered evidence match. Only source-derived risk-manager and
composition identities are normalized; their references and remaining facts are verified. The first universe pair
exposed a qualification-reader defect: raw `ctid` order differed because PostgreSQL reused free space on earlier
heap pages. All 2,600 order facts match in insertion order. The production comparator now reads that order explicitly
using transaction and command identity in its fresh, serially written schemas. It rejects frozen/wrapped IDs and
ambiguous duplicate command identities; it never sorts financial events into an expected lifecycle or drops fields.
This narrow reader is not suitable for arbitrary concurrent, rewritten or long-lived databases. Original row hashes,
failed comparison, diagnostic rows and corrected comparison are retained. Sample execution and its timing boundary
are unchanged; the corrected order verification runs outside timing for both sources.

Exact commands/results, frozen source hashes, paired reports, phase totals and raw-log hashes are retained under
`artifacts/qualification/python_transport/integration/`, with `verification.json` as the entry point. Protocol tests
cover movement, revisions, eviction, future inputs, missing/replayed sequences and reset; real Bubblewrap tests cover
isolation, termination and fresh account/risk context. The public research journey exercises buffered execution and
reopen. Existing structured lifecycle logs are preserved. Worker context construction, admission/startup and fresh
risk snapshots remain costs. Existing managed environment pins require recapture and readmission; researchers keep
implementing `Strategy.evaluate(StrategyContext)`.
