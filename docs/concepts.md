# Concepts

**Reader question:** which objects and data rules control a Trader run?

- [Strategy, risk, and execution contracts](../src/trader/docs/strategy_and_risk.md)
- [Information time, market data, and lookback](../src/trader/docs/market_data.md)
- [Orders, fills, brokers, and portfolio state](../src/trader/docs/broker_and_portfolio.md)
- [Events, evidence, and result metrics](../src/trader/docs/event_store.md)
- [Cross-package system boundary](system_architecture.md)
- [Managed research and authority boundaries](../src/trader_research/docs/architecture.md)

The canonical authoring boundary is
`StrategyContext → Strategy.evaluate() → StrategyOutput`, called by
`StrategyHost`. The host owns persistence, risk, broker interaction, and
lifecycle policy. See the [full information architecture](documentation_information_architecture.md)
for vocabulary and ownership rules.

