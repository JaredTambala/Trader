# Reference

**Reader question:** what are the exact fields, options, signatures, and schemas
after I understand the behavior I need?

Reference pages answer syntax questions. They do not replace the concept pages
that explain ownership and invariants or the journey pages that explain what to
do in sequence.

## Generated Python API

These pages are generated from the public Python modules configured in
`mkdocs.yml`. The generated page is the only reference source for each listed
contract; prose pages link here instead of copying signatures.

- [Strategy contracts](reference/api/strategies.md)
- [Risk contracts](reference/api/risk.md)
- [Backtest contracts](reference/api/backtest.md)
- [Research implementation and evidence](reference/api/research.md)

The generated pages expose public names, signatures, type information, and
docstrings. The source package owns the implementation and its docstrings.

## Package-owned reference

Package documentation stays beside the code that owns the behavior. The links
below are the canonical package pages; the root site provides the entry point.

| Boundary | Exact reference | Use it for |
| --- | --- | --- |
| `trader` | [Usage](../src/trader/docs/usage.md), [Configuration](../src/trader/docs/configuration.md), [Data model](../src/trader/docs/data_model.md), [Schema](../src/trader/docs/schema.md) | Core configuration, value shapes, persistence schema, and public runtime ports |
| `trader_standard` | [Usage](../src/trader_standard/docs/usage.md), [Catalogue](../src/trader_standard/docs/catalogue.md) | Maintained strategy, signal, indicator, and risk names and parameters |
| `trader_research` | [Usage](../src/trader_research/docs/usage.md), [Artifacts and persistence](../src/trader_research/docs/artifacts_and_persistence.md), [Data](../src/trader_research/docs/data.md) | Deterministic research service inputs, artifacts, and data-quality contracts |
| `trader_mcp` | [Contracts](../src/trader_mcp/docs/contracts.md), [Tools](../src/trader_mcp/docs/tools.md), [Configuration](../src/trader_mcp/docs/configuration.md) | Tool envelopes, registration, side effects, and transport configuration |
| `trader_agents` | [Contracts](../src/trader_agents/docs/contracts.md), [Usage](../src/trader_agents/docs/usage.md) | Agent state, tool permissions, and invocation contracts |
| `trader_mlflow` | [Usage](../src/trader_mlflow/docs/usage.md) | Optional model loading and prediction normalization |
| `trader_console_api` | [Usage](../src/trader_console_api/docs/usage.md) | HTTP request, response, and API operation contracts |

## Contract lookup

Use the first matching question:

| Question | Reference destination |
| --- | --- |
| What does a strategy receive and return? | [Strategy API](reference/api/strategies.md) and [strategy concepts](concepts.md) |
| Which fields can a backtest specification contain? | [Backtest API](reference/api/backtest.md) and [backtesting journey](journeys.md) |
| How are risk decisions represented? | [Risk API](reference/api/risk.md) and [risk concepts](../src/trader/docs/strategy_and_risk.md) |
| Which events and payloads are persisted? | [Core data model](../src/trader/docs/data_model.md) and [event store](../src/trader/docs/event_store.md) |
| Which MCP tool envelope should a client send? | [MCP contracts](../src/trader_mcp/docs/contracts.md) |
| Which Console endpoint or schema is available? | [Console usage](../src/trader_console_api/docs/usage.md) |

## Source and verification rules

- Public signatures come from source or generated API output, never a manually
  maintained duplicate table.
- Behavioral claims link to a concept, journey, or architecture page that
  explains inputs, control flow, state changes, output, and failure behavior.
- Runnable examples remain with their owning package or under `examples/`; the
  reference page links to them and does not duplicate their implementation.
- API, link, source-excerpt, executable-example, notebook, packaging, and wheel
  checks remain part of the documentation quality gate.
- A package page is rehomed only after its canonical source path, links, and
  examples pass the same checks from the new navigation.

This page is the root reference index. It contains navigation and ownership
rules; package-specific technical content remains in the linked package source.

