# Documentation quality gate

The quality gate protects the contributor and Product Owner journeys that the documentation initiative has assembled.
It is a set of executable checks, each covering a different failure mode. The checks are deliberately separate so a
failure says whether the problem is navigation, source fidelity, runnable learning material, package distribution, or
an undocumented public change.

## What CI proves

The `test` job in [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) performs these checks in order:

1. `mkdocs build --strict --clean` renders the versioned site and generated `mkdocstrings` API pages. A missing nav
   page, broken configuration, or API import fails the build.
2. `validate_mermaid.py` parses editable `.mmd` files and fenced Mermaid blocks, checking declarations, IDs, and
   delimiters.
3. The documentation quality pytest command runs package link/anchor and executable-fence checks, source-excerpt
   drift tests, temporary-copy notebook execution, research/agent/qualification/roadmap contracts, and the development
   harness contract.
4. The wheel is built and both installation-profile and packaged-documentation verifiers check that package-owned
   README, Markdown, and notebook files survive distribution.
5. On pull requests, `verify_journey_updates.py` compares the base and head revisions. A Python change under `src/`
   must include a Markdown, notebook, Mermaid, README, or executable example change in the same pull request.

The last rule is intentionally a change-level guard rather than a prose-quality score. It prevents a public behavior
change from silently bypassing the owning documentation review; the documentation suites still determine whether the
changed material is linked, faithful, executable, and consistent with the implemented contracts.

## Running the gate locally

Install notebook dependencies with `uv sync --group docs --group notebooks`. The session-return notebook's
dedicated suite injects clearly identified controlled inputs for offline execution; its PostgreSQL loader test uses
the guarded test database. This keeps notebook execution checks independent of historical-data availability.

Run the same checks before opening a pull request:

```bash
uv run mkdocs build --strict --clean --site-dir /tmp/trader-mkdocs
uv run python tests/cross_package/documentation/support/validate_mermaid.py
uv run pytest \
  tests/cross_package/documentation/test_package_documentation.py \
  tests/cross_package/documentation/test_source_excerpts.py \
  tests/cross_package/documentation/test_tutorial_notebooks.py \
  tests/cross_package/documentation/test_session_return_notebook.py \
  tests/cross_package/documentation/test_agent_orchestration_docs.py \
  tests/cross_package/documentation/test_controlled_qualification_docs.py \
  tests/cross_package/documentation/test_research_capability_docs.py \
  tests/cross_package/documentation/test_research_roadmap_docs.py \
  tests/cross_package/documentation/test_development_harness.py -q
uv build --out-dir /tmp/trader-dist
uv run python tests/cross_package/documentation/support/verify_installation_profiles.py /tmp/trader-dist/*.whl
uv run python tests/cross_package/documentation/support/verify_wheel_documentation.py /tmp/trader-dist/*.whl
```

For a pull-request diff, run the change-level guard with the target branch's
revision:

```bash
uv run python tests/cross_package/documentation/support/verify_journey_updates.py --base origin/main
```

This policy treats E1–E8 as illustrative demonstrations. A documentation update records what a demonstration proves,
what remains researcher-owned, and which platform limitation still applies; it does not turn an example into a product
guarantee or scientific qualification claim.
