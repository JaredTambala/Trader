# Trader Console frontend API reference

> **Work In Progress** — All HTTP operations used by these feature clients are listed. Function-level JSDoc currently covers selected clients. The market-data and hypothesis clients, for example, still need function descriptions.

The Console is a Next.js application. Its feature clients call the HTTP service through the browser's origin. Each section below shows the operations a feature client calls directly. Where the TypeScript module documents an exported function, its signature and JSDoc appear before the operations. Argument and result names such as `PreflightRequest` and `ExecutionRecord` refer to types in the client module.

## Browser integration by feature

For a replay, **Backtest authoring** covers the definition and execution receipt. **Backtest review** covers the resulting run. The API owns each response and command outcome. The descriptions beside the routes come from the HTTP router docstrings in the checked contract. See the [Console API reference](../trader_console_api/api.md) for request and response models and the [Console manual](index.md) for the research workflow.

<!-- console-browser-reference -->
