# MLflow inference adapter API

The [package manual](index.md) explains how the interfaces fit together. Signatures and descriptions below come from the Python source.

## Model loading and parity

Construct the local adapter to check availability, load a pinned model and reproduce a manifest's parity fixture.

::: trader_mlflow.MLflowLocalPyfuncAdapter

## Prediction

Use the predictor to convert a bounded feature request into a batch with the model identity and named observations.

::: trader_mlflow.MLflowPyfuncPredictor
