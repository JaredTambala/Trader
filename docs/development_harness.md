# Development harness

## Development loop

Start with the Trader Work Item and its initiative. Notion owns the outcome, acceptance criteria, dependencies
and delivery decision. The [repository instructions](../AGENTS.md#mandatory-sdlc-loop) give the engineering rules
and required checks. Use this guide to run the parts of that workflow that need an isolated checkout or a
record of which revision passed.

1. [Protect main and start isolated work](#protect-main-and-start-isolated-work). Create a dedicated branch and linked
   worktree before editing a new item. Use the harness `start` command when the item already has a manifest entry.
2. Implement the accepted scope, update the owning documentation and run focused checks. Apply the
   [verification policy](../AGENTS.md#verification-policy) for the changed surfaces. A database check needs
   [a private database pair](#run-parallel-work-on-one-local-postgresql-server). A paid model trial needs
   [a separately authorised campaign](#model-qualification).
3. Record the source revision, focused checks and review decision on the work item. Integrate reviewed work on
   `develop`. For release, the integration owner follows [the main landing procedure](#land-a-tested-combination)
   for the selected revision and verifies the landed journey before recording release in Notion.

The local manifest describes executable worktree setup and checks. Its `status` and `report` commands can
help an owner inspect progress across several worktrees. Use the existing Notion item for handoff and resume.

## Development and release checks

`develop` is the shared integration branch. Start each work item in its own worktree from the current `develop` tip. Review the item and merge it into `develop` after its focused checks pass. The primary checkout stays on `main`. In a fresh clone, fetch the shared branch and create a local tracking branch before starting the first work item.

| Event | GitHub checks |
| --- | --- |
| Task branch push, pull request into `develop`, or push to `develop` | Documentation and distribution checks. Application changes also run Ruff, Mypy, package-boundary tests, changed test modules, and tests for matching package contexts. The Console runs lint, type checks, unit tests and API contract checks. |
| Promotion pull request targeting `main`, push to `main`, release tag, or manual **Run workflow** | Full offline suite, documentation and packaging, Console browser workflows and both retained PostgreSQL qualification campaigns. |

For task pushes, CI compares the whole branch with its common ancestor with `origin/develop`. For a pull request it checks the merge result against the event's base. On `develop` it examines the update since the previous tip. An unavailable or empty comparison still runs development checks. For example, a change to `src/trader/portfolio/` includes `tests/trader/portfolio/`; a later README edit on that task branch keeps those tests in scope. The work item supplies any further tests for a cross-package change. A change confined to ordinary Markdown guides can use the documentation checks alone.

To promote a significant update, select the exact `develop` revision, run full qualification on the release candidate, and follow the [protected main landing](#land-a-tested-combination). Record the CI event, profile and results in the landing evidence. Keep the same revision through approval, publication and post-landing verification.

## Protect main and start isolated work

Keep the primary checkout on `main` so its history shows reviewed outcomes. Each new work item gets a branch
and a linked worktree before the first edit. A linked worktree has its own files and staging area, while its
commits are available to the other worktrees in the clone.

**Activate the guard once per clone.** From a checkout containing the reviewed guard, run
`uv run python tools/development_harness.py install-main-guard`. The command copies
`tools/prepare-commit-msg` into the shared Git hooks directory and prints the installed path. It works from
a linked worktree even before the change reaches `main`. Run the command again to check the installed copy.
If a different hook or custom `core.hooksPath` is present, installation stops. Review the existing setup
and preserve its checks before changing it. Recheck after a hook update or Git configuration change.

The hook rejects ordinary commits and amendments on `main`, including with `--no-verify`. Staged changes
remain in place. Fast-forwards and merge commits still work. The hook cannot verify human approval, prevent
editing files or protect remote branches. Other clones need their own installation. A changed hooks path or
a direct Git reference update can bypass the guard.

1. Check the Notion item, agreed base and `git worktree list`. Resume an existing item in its recorded
   worktree. For a new item in the manifest, use the harness [start command](#local-commands).
   For an unlisted item, use `git worktree add -b` with a unique branch such as
   `codex/trd-123-description`, a matching path under `.worktrees/` and the agreed base commit.
2. In that directory, confirm `git rev-parse --show-toplevel`, `git branch --show-current`,
   `git rev-parse HEAD` and `git status --short`. Leave unrelated work intact. Record the path, branch,
   base, owner, scope, checks and dependencies in Notion.
3. Give each parallel writer a separate work item and worktree. Assign disjoint files and a single owner
   for each shared contract. Run checks against that worktree's source. Give concurrent services distinct
   ports and each database check its item's disposable database. Verify the database identity before use.
   If isolation is unavailable, stop the affected check.
4. Keep commits small enough to review and name the item and outcome. Record the candidate and checks.
   Prepare any squash or conflict resolution on an integration branch. Recheck the combined revision and
   obtain the required review before advancing `main`. A push or history rewrite needs separate authority.

## Capabilities, work items, and merge strategy

The six entries in the initial manifest are capability lanes for product intent and attention. A worktree belongs to a
unique work-item ID, not to a capability. Multiple work items can therefore share one `capability_id` while keeping
separate branches, checks, evidence, and disposable test databases. The capability is the roll-up used to explain why
the work matters; the work item is the unit that can be started, tested, reviewed, and merged.

Each work item declares a merge strategy:

- `independent` has no prerequisite. Include it in a landing even when it is the only source.
- `contract-first` lands a shared contract before dependent work proceeds.
- `stacked` records an ordered branch relationship; the dependent item is rebased and rechecked after its predecessor.
- `integration` is used when overlapping changes need one explicit integration branch before landing.

The harness records this strategy and order in reports. It does not merge branches automatically, because conflict
resolution and the decision to preserve or redirect a product change remain human decisions.

Delivery includes accounting for the branch and worktree. Before removing either, record the source commit, target
integration commit, associated Notion item, verification evidence, and disposition of every pending change. An ancestor
check proves that commits reached the target; rebased, cherry-picked, or squashed work also needs patch, tree, or reviewed
content comparisons. A dirty worktree requires a separate comparison of its staged, unstaged, and untracked work.
Successful tests in an isolated branch and a task marked Done do not prove integration.

Retain a recoverable copy before cleanup, but do not use a backup as evidence that work was delivered or intentionally
superseded. Unresolved changes stay visible in Notion with their exact source identity, recovery location, and outstanding
integration or disposition work. Close a delivered work item only after its tested integration is identified; then retire
its disposable branch and worktree in the same delivery step. Completion reports identify any retained work and explain
why it remains. These are delivery responsibilities; the harness advances local `main` only through the landing procedure below.

## Land a tested combination

The integration owner runs the harness from the primary checkout. Use the same reviewed manifest
throughout. A short-lived batch can use `--manifest .trader-development/batch.yaml` before each
subcommand. Copy the development manifest there, set the release batch’s `repository.base_branch` to `main`, and declare the reviewed sources and one integration item targeting `main`. For a promotion from `develop`, pin its accepted revision as the source. Keep that copy with the evidence. Each item needs its own ID, branch, worktree and checks.
The owner may run the harness from a candidate script by absolute path while keeping the working
directory at the primary checkout. The manifest contains trusted shell commands. Review them and
the source code before running them. Use the linked checkout's code and leave credentials out of commands.

1. **Choose the order.** Give the integration item `merge.mode: integration`, `merge.target: main`
   and an ordered `merge.after` list with every source item ID. Include shared contracts before their
   consumers. Put at least one check for the combined user journey in the candidate's `journey`
   profile. For schema changes, test a fresh installation and an upgrade with representative data.
   Declare the required CI checks under `ci`. The harness treats each declared profile as required.
   The owner checks the profile against the repository workflows. The harness cannot tell whether a
   shell command covers CI or authenticate a human decision. Keep the reviewed plan, command results,
   base, ordered source SHAs, candidate SHA and decision reference in the Notion handoff.
2. **Build and assemble.** Start the release candidate on current `main`. Use the reviewed source commits from `develop` and confirm that each includes the release base. Review each writer's
   commit and run `check ITEM --profile PROFILE` for every profile. In the integration worktree,
   merge each reviewed SHA separately in the declared order using `git merge --no-ff SHA`. Resolve
   conflicts there. The gate checks ancestry and order. Prepare any squashes on the source branches
   before testing. Move only code and migrations. Keep working data, credentials and logs isolated.
3. **Rehearse.** Run `landing-check BATCH`. The harness pins the base, ordered source commits and
   their evidence, the manifest and the candidate SHA. It reruns every source check in the candidate
   worktree, using the candidate's test database for database checks, then runs the combined checks.
   The report shows which item's check failed. A rehearsal needs no human approval. Even a successful
   rehearsal needs a passing `ci` profile before it can land.
4. **Review.** Show the Product Owner the exact SHA, changes, results and remaining limitations.
   After explicit approval, record `landing-approve BATCH --commit FULL_SHA --notes REFERENCE`.
   Use the Notion decision as the reference. The candidate's product intent must be accepted and
   its current-state evidence fresh. A changed commit, plan, source verdict or rerun requires new
   checks and approval. A pause or redirect blocks landing.
5. **Integrate locally.** Use `land BATCH --commit FULL_SHA`. The harness revalidates the evidence,
   serializes landings across this clone and fast-forwards clean local `main`. This command never
   pushes. If `main` or a writer has advanced, rebuild the batch and retest. Coordinate other Git
   users too. The lock covers harness operations only.
6. **Verify.** Keep the integration worktree and its database. Run `landing-verify BATCH --commit FULL_SHA`.
   The harness checks that `main` and the candidate still match and reruns the journey on those
   contents using the isolated candidate environment. A failed or interrupted verification keeps
   other landings on hold. Correct an environmental failure and retry the same verification.
   For a code defect, stop, preserve the evidence and obtain a recovery decision before changing
   the integrated revision. Publish only with separate authorization, verify the remote SHA and CI,
   then record the outcome and retire the completed worktrees and databases.

The check and approval records reside in the candidate's local state file. After a crash, inspect
`trader-pending-landing.json` in the common Git directory against the current main SHA. Confirm no owner
is running before clearing a stale lock directory. If Git advanced main, resume verification. If it
did not, record the interrupted attempt before clearing the pending file and rebuilding the candidate.

The harness checks the declared CI commands' exit codes. It does not authenticate the reviewer or
poll GitHub. The integration owner must verify that the commands cover the required jobs and inspect
remote results at the exact revision. Failed or missing checks block approval. There is no automatic
exception for pre-existing failures.

The [landing tests](../tests/cross_package/workflows/test_worktree_landing.py) reproduce two independent
passes followed by a combined failure, a corrected fast-forward and a failed verification that pauses
the next landing. They operate in disposable repositories.

## Boundary contract discipline

Create a shared contract only when a capability crosses a process, trust, package-ownership, persistence, recovery, or
external API boundary, or when a concrete failure mode requires an explicit schema. The work item and branch evidence
must name the boundary, the canonical semantic owner, the adapter consumers, the identity or version and provenance
fields, and the contract tests that prove the failure behavior.

The owning domain package defines the meaning. MCP, Console, persistence, and other adapters validate and translate
that meaning into their wire or storage representations; they do not create competing domain truth. When several
items in one capability need the same semantic contract, land the contract-owning change first and rebase or merge
the consumers against it. If the work does not cross a boundary, keep the type local and do not create a DTO merely to
make layers look symmetrical.

Hard cutover is the default for an internal process, contract, schema, import surface, or persisted state that the new
work replaces. The work item must update active callers, tests, fixtures, and documentation together and remove the
obsolete path. A compatibility reader, alias, shim, fallback, dual write, or silent translation is allowed only when
an explicitly approved work item names a currently supported consumer or bounded migration, an owner, a removal
condition, and verification that prevents old and new semantics from being confused.

## Product intent baseline

The [product vision](https://app.notion.com/p/432e5fade83181db8348f4d6b556bbb5) and [functional requirements](https://app.notion.com/p/432e5fade83181b9b2b1f8b7714707e2) live in Notion. The harness reads the [local baseline](product_intent.md) named in the manifest to resolve journey and requirement IDs. It fingerprints the local content for its human-review check. It does not read Notion or detect changes to a Notion page.

Inspect the exact local baseline with `intent`. Once the Product Owner records acceptance of that baseline in Notion, use the command below to create the corresponding local review receipt. Reference the Notion decision in the receipt.

<!-- verified: integration:repository tests/cross_package/documentation/test_development_harness.py -->
```bash
uv run python tools/development_harness.py intent
uv run python tools/development_harness.py review-intent accept --notes "<Notion decision URL for this baseline>"
```

Use `review-intent revisit` when the interpretation is wrong or incomplete. A source track cannot report `ready-for-integration`
until its checks pass, its own human review says `merge`, and the product-intent artifact has been explicitly accepted.
Changing the intent document invalidates the recorded acceptance and requires another human review.

The manifest also names the canonical [Trader Product State](product_state.md) document and checks its review date,
required evidence markers, and forbidden contradictory markers. Inspect it with:

<!-- verified: integration:repository tests/cross_package/documentation/test_development_harness.py -->
```bash
uv run python tools/development_harness.py current-state
```

The command exits successfully only when the source is present, recently reviewed, and consistent with its declared
markers. A stale, incomplete, future-dated, or contradictory product-state document blocks merge readiness and makes
the report show the reason.

## Track contract

Completion reports begin with the user outcome and explain what Jared can now do or trust as Product Owner. Name the
journey and requirement, the evidence supporting the change, and the remaining limitation. Foundational work names
the next user-facing capability it enables. Passing tests, commits and closed tickets support the explanation; they
do not by themselves establish product value or completion of a journey.

Each manifest entry connects its executable checks to the following review information.

- **User outcome** — what the human should be able to do or decide.
- **Instrumental purpose** — why the implementation matters to the product path.
- **Product alignment** — which human product decisions this track serves.
- **Intent traceability** — which user journeys and functional requirements this work advances.
- **Acceptance scenarios** — the situations, desired outcomes, and evidence that make product alignment reviewable.
- **Scope** — the bounded surface for this branch.
- **Evidence** — what must be inspectable before a merge decision.
- **Human review** — the question and decision point that keep the track aligned.

The manifest is [plans/development_tracks.yaml](_plans/development_tracks.yaml). It is deliberately declarative so the
same track definition can drive a worktree, focused checks, and a progress report.

## Local commands

From the repository root:

<!-- verified: integration:repository tests/cross_package/documentation/test_development_harness.py -->
```bash
uv run python tools/development_harness.py validate
uv run python tools/development_harness.py current-state
uv run python tools/development_harness.py status
uv run python tools/development_harness.py report
uv run python tools/development_harness.py start mcp-capabilities
uv run python tools/development_harness.py prepare mcp-capabilities
uv run python tools/development_harness.py check mcp-capabilities --profile focused
uv run python tools/development_harness.py review mcp-capabilities continue --notes "The tool contract is clear enough to continue."
```

`start` creates `.worktrees/<track-id>` from the configured base branch, gives it the declared branch name, and copies
only the track's declared tracked templates into missing worktree files (for example, `env.template` to the ignored
`local.env`). It refuses to overwrite existing local files or reuse an existing path. `prepare` repeats that safe
non-overwriting preparation for an existing worktree. See [parallel database setup](#run-parallel-work-on-one-local-postgresql-server)
for provisioning and checks that require database access.

`check` runs only the selected profile in that worktree
and records the commit-bound results under `.trader-development/state/`. `review` records your local decision as
`continue`, `merge`, `pause`, or `redirect`; it does not merge or publish anything. `report` explains each track's
product purpose, local phase, product decisions, acceptance scenarios, evidence obligations, and human review question.

The Git-ignored state retains the last result of each required profile on a clean worktree commit.
A changed worktree commit or track definition invalidates the previous check set. A rerun clears that
profile's previous result and merge decision before execution, so interruption cannot preserve a pass.
Use one pytest invocation per database or journey check. For these pytest commands the harness requires
a report with executed cases and no skips. Other commands must return a failure for omitted checks.

A track marked `ready-for-integration` has passed all declared checks and received an item review on
its current commit. The source status requires accepted product intent and, when configured, fresh
current-state evidence. Combined landing approval always requires fresh current-state evidence.
This status helps the owner find reviewed sources. The landing check independently requires complete source
checks and rejects a pause or redirect. The integration owner reviews each source and obtains explicit
approval of the combined revision.

## Model qualification

Model qualification adds a declared campaign before any paid execution. The
[agent qualification contract](_packages/trader_agents/qualification.md#declared-campaigns-and-stopping) names the
deliverable, frozen inputs/oracle, permitted repairs, total resource limits and stop conditions. Its evidence uses the
existing physical-request journal across retries, delegations and resumed processes. Keep failed outcomes and report
cost per independently correct delivery, with unmeasured coding-agent and compute cost explicit. A changed run label,
model choice or source revision is not permission to replenish a budget. The operator must review the outcome and
obtain explicit authorization before any further tranche beyond the existing allowance.

## Run parallel work on one local PostgreSQL server

Suppose the API and Console owners each create a table called `public.runs`. On a shared database, the two
branches would read and change the same rows. On the shared development server each registered worktree
gets **two databases**. One holds the application state you are inspecting. The other is disposable for
automated tests. Each has a restricted login that can connect only to that database. The integration
worktree gets its own pair. Start from migrations and approved fixtures there. Do not merge database files.

1. The integration owner follows the [local binary preparation](environment.md#disposable-postgres-for-development-tests)
   once in the controlling checkout. Add `--shared` to the development server's `provision` command and choose
   a new run root under `artifacts/`. Use this checkout's script and the absolute path to its `runtime.json`
   throughout the session. Provisioning creates a dedicated loopback server with a private administrator
   credential. Never point the harness at an existing operator or release database.
2. Start each registered worktree first. In the controlling checkout, run the harness command
   `provision-db ITEM --server PATH` for each work item, substituting its identifier and the server manifest path.
   Repeat the command to verify an existing allocation. `test-env ITEM` checks both connections and prints
   only names. No existing database is adopted on the strength of its name.
3. Declare `ports` in the item's manifest with four different integers for `dev_api`, `dev_console`,
   `test_api` and `test_console`. The manifest rejects repeated ports across items. Use one manifest
   for simultaneous work. This check does not reserve a socket. Services must bind explicitly to
   loopback on the assigned ports and stop on a conflict. Use `PORT` for the Console, `UVICORN_PORT`
   for the API and `TRADER_CONSOLE_API_ORIGIN` for its proxy. Give editors and workers their own
   endpoints and storage. Serialise builds that share a worktree's frontend build directory.
   Use `run-dev ITEM -- COMMAND` to launch each local service or worker from the item's directory with
   its application login. The Console database URL and synthetic scope, libpq defaults and Trader's `PG_*`
   settings select the same database. Initialise the required schema and configure any additional local
   authentication explicitly. The launcher does not install schemas or import personal service settings.
4. Run `check ITEM --profile PROFILE`. Each check marked `requires_database: true` receives only the test
   login. The `development_postgres_settings` fixture and cleanup verifier use `TRADER_WORKTREE_TEST_FILE`
   to confirm the linked checkout, branch and actual server identity. Frozen-release `PG_TEST_*` fixtures
   still need their separate guarded environment. A skipped release test supplies no development evidence.
5. For a fresh test database, close its connections and repeat `provision-db ITEM --server PATH --reset`.
   An active test connection blocks the reset. The worktree's application session and every peer database
   stay intact. To test an upgrade, seed the disposable database at the agreed base and apply the candidate
   migrations to those rows.
6. After landing, preserve any needed application data and verification evidence, close both sets of
   connections and use `retire-db ITEM --server PATH --discard-dev` **before** removing the worktree.
   This deletes both databases and logins. After all items have retired, stop the shared server with the
   original manifest. If provisioning or retirement was interrupted, inspect the private receipts and
   server together. Never guess a database name or force a reset to repair a mismatch.

The administrator owns each database and its identity marker. The harness checks the local process, cluster,
marker, role and connection rights before changing databases. Application and test credentials live in
private files in the linked worktree's Git directory. Neither command receives the administrator login.
The checks set `PYTHONPATH` to the active checkout and separate `HOME`, `TMPDIR` and `TRADER_DEV_OUTPUT_DIR`
by worktree and purpose. Commands must use those locations and must not load shared operator configuration.
The server shares CPU, storage and connection capacity. Processes running as the same OS user can read
each other's private files. This arrangement isolates cooperative development and test sessions.

For a combined Console journey, select the
[Source check browser test](../tests/cross_package/workflows/test_source_check_browser.py)
in the integration item's database-backed `journey` profile. Set `TRADER_SOURCE_BROWSER=1`
and `PLAYWRIGHT_BROWSERS_PATH` to the installed browser directory in the check command.
Prepare the worktree's Console dependencies and the PDF reader first. The test starts the
API and Console on the assigned test ports. Chromium opens a saved research record and
two originals. It returns to the same revision and saves screenshots under
`TRADER_DEV_OUTPUT_DIR`. The test supplies its own documents and human identity.

To verify the boundary independently, set `TRADER_SHARED_PG_BIN` to the extracted PostgreSQL binary
directory under this checkout's `artifacts/` and run the
[isolation test](../tests/cross_package/qualification/test_worktree_postgres.py). It starts a new
server, creates the same table in four databases, checks all twelve denied cross-connections, rejects
wrong receipts and proves one reset preserves the other three tables and a peer's open connection.
