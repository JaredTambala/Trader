# Core platform API

The [package manual](index.md) explains how the interfaces fit together. Signatures and descriptions below come from the Python source.

!!! note "Work In Progress"
    This reference covers the strategy-to-replay path, its records and recovery. The stored-bar query and coverage-checking interfaces, the operator controls for reading halt state and the no-op broker and store adapters still need entries.

## Configuration and identity

Record the settings and identifiers shared by a run, its cycles and its orders.

::: trader.config.Config

::: trader.config.build_config

::: trader.config.load_yaml_config

::: trader.identifiers.deterministic_run_session_id

::: trader.identifiers.deterministic_cycle_id

::: trader.identifiers.deterministic_client_order_id

::: trader.strategy_metadata.StrategyInfo

::: trader.strategy_metadata.resolve_strategy_info

## Market data and signals

These interfaces carry timestamped market data into ingestion, transform completed bars into observations and expose those observations to a decision.

::: trader.market_data.MarketDataSource

::: trader.market_data.MarketDataEvent

::: trader.market_data.StockBarEvent

::: trader.market_data.StaticMarketDataSource

::: trader.market_data.MarketDataIngestor

::: trader.market_data.RecentBarReader

::: trader.market_data.RecentBarRequest

::: trader.market_data.ingestion.alpaca.AlpacaMarketDataSource

::: trader.market_data.ingestion.backfill.MarketDataBackfillRunner

::: trader.market_data.ingestion.sample.load_sample_market_data_csv

::: trader.signals.Bar

::: trader.signals.BarTiming

::: trader.signals.Signal

::: trader.signals.SignalEvaluation

::: trader.indicators.Indicator

::: trader.indicators.IndicatorObservation

::: trader.signal_generators.SignalGenerator

## Strategy and prediction

Start with the context and output to understand the information a strategy receives and the proposals and observations it can return.

::: trader.strategies.StrategyContext

::: trader.strategies.Strategy

::: trader.strategies.StrategyOutput

::: trader.strategies.StrategyDiagnostic

::: trader.strategies.StrategyHost

::: trader.strategies.TrainingLabel

::: trader.predictions.FeatureBatch

::: trader.predictions.FeatureRow

::: trader.predictions.ModelIdentity

::: trader.predictions.PredictionRequest

::: trader.predictions.PredictionBatch

::: trader.predictions.PredictionObservation

::: trader.predictions.Predictor

::: trader.predictions.PredictionMapper

## Risk, brokerage and accounts

Inspect how risk evaluates a proposed order, which operations a broker accepts, and how fills contribute to the portfolio.

::: trader.risk.RiskManager

::: trader.risk.RiskContext

::: trader.risk.RiskPipeline

::: trader.risk.RiskEvaluation

::: trader.risk.RiskDecisionTrace

::: trader.broker.Broker

::: trader.broker.InternalPaperBroker

::: trader.broker.AlpacaPaperBroker

::: trader.portfolio.Portfolio

::: trader.portfolio.Position

::: trader.portfolio.PortfolioSnapshot

::: trader.portfolio.PortfolioState

::: trader.portfolio.AllocationPolicy

## Historical replay and result inspection

Follow the assumptions and run result through to exports and retained completion evidence.

::: trader.backtest.BacktestRunner

::: trader.backtest.BacktestAssumptions

::: trader.backtest.FeeAssumptions

::: trader.backtest.SlippageAssumptions

::: trader.backtest.DataAssumptions

::: trader.backtest.build_backtest_assumptions

::: trader.backtest.BacktestResult

::: trader.backtest.BacktestEvidenceCoverage

::: trader.backtest.PositionSummary

::: trader.backtest.TradeRecord

::: trader.backtest.serialize_backtest_result

::: trader.backtest.export_backtest_result_json

::: trader.backtest.export_backtest_equity_curve_csv

::: trader.backtest.export_backtest_trades_csv

::: trader.backtest.load_backtest_completion

::: trader.backtest.BacktestCompletion

## Event storage and runtime

The declared store and service operations define where a caller persists events, drives a paper session or inspects a recovery state.

::: trader.event_store.EventStore

::: trader.event_store.PostgresEventStore

::: trader.runtime.TraderService

::: trader.runtime.RecoveryReport

::: trader.runtime.inspect_recovery_state
