# MLflow inference adapter (`trader_mlflow`)

A model returns 0.02 and −0.04 for two stocks. Before using those numbers to rank the stocks, a researcher needs to know which number belongs to which stock, what quantity the model predicted, when the inputs were available, and which model produced them. This package takes an MLflow Python-function model and returns predictions in the format that Trader's strategies can consume. Training, the research decision to admit a model version, and the rule that turns a prediction into a desired position belong to the surrounding ecosystem.

## Core concepts

An input to prediction is a `FeatureBatch` with an ordered schema and ordered feature rows. Its feature hash identifies the input. A `PredictionRequest` specifies which named outputs the caller wants at this decision, a run and cycle identity, and a time budget. A model identity accompanies the predictions. The output contract gives each name its semantics, horizon and optional units. A value of 0.02 interpreted as a predicted return has a different meaning from a score of 0.02 used only to rank a universe.

Suppose the feature rows contain one-bar returns of 0.01 and −0.02 and an already-loaded test model doubles its input. For one requested output, `alpha`, the expected observations are 0.02 for the first symbol and −0.04 for the second. This checks row order and the association of each value with its symbol. Two outputs per row would produce four observations from the same two rows. A profitable ordering in a later portfolio comparison would need separate evidence about the model and the account.

## Architecture

### Load one model version

Research supplies a deployment manifest identifying the model version, its output contract, inference policy and a parity fixture. `MLflowLocalPyfuncAdapter.profile()` reports whether MLflow and pandas are available to the adapter. The package itself can be imported without either dependency. The profile also identifies the local adapter configuration without exposing the tracking connection.

`build_predictor(manifest)` sets the configured MLflow tracking URI and loads the exact model URI in the manifest. The resulting predictor holds the loaded object, the model identity, a dataframe factory and the output contract. An unavailable installation or model-load failure can raise before a prediction batch exists. A caller with an already-loaded model can instead supply those components directly to `MLflowPyfuncPredictor`. That is how the two-row example can exercise the real normalisation path with an offline model.

### Validate a known result, then predict

`validate_deployment(manifest)` rebuilds the predictor, reconstructs the fixture's feature batch and calls the model through the same prediction interface. The validation compares the actual normalised output, including the symbol and output associations, with the fixture digest.

<!-- verified: source-excerpt ../../inference.py -->
```python
actual = [item.to_dict() for item in batch.observations]
actual_digest = f"sha256:{canonical_json_hash(actual)}"
expected_digest = str(fixture["expected_outputs_digest"])
```

A successful call with a different digest yields a blocked parity report. Agreement shows that this loaded version reproduced the specified fixture in this environment. The researcher still needs to establish whether the predictions generalise and whether a strategy can exploit them after costs.

For an ordinary decision, the predictor constructs a frame with columns in declared schema order, calls the model, normalises the output rows, and returns a `PredictionBatch`. Each observation retains its symbol, named output and model provenance. The strategy's prediction mapper determines what the observation means for exposure. No broker or account operation runs inside the adapter.

## Functions

| Entry point | What the caller supplies | What to inspect |
| --- | --- | --- |
| `MLflowLocalPyfuncAdapter.profile()` | A configured adapter with its profile name and tracking location | Availability, provider identity and the reported reason when a dependency is missing. |
| `MLflowLocalPyfuncAdapter.build_predictor(manifest)` | A selected deployment manifest with an immutable model identity and output contract | A predictor for that version, or a loading exception. |
| `MLflowLocalPyfuncAdapter.validate_deployment(manifest)` | The model plus its fixed input and expected output digest | A passed or blocked parity report after the check. A load or malformed-input failure may raise earlier. |
| `MLflowPyfuncPredictor.predict(request)` | A feature batch, requested outputs, run and cycle identity, and time budget | Batch status, identity, feature hash, coverage and observations. Check status before passing an output to a strategy. |

If the model returns the wrong row count or output shape, the predictor reports an error with no observations. A successful calculation that exceeded the time budget returns a timeout with no observations. This is a measured overrun after the call returns. Frame construction happens before that protected call, so a dataframe-factory exception can propagate. Keep the status or exception with the run identity when investigating a missing prediction. An absent prediction cannot supply evidence for a zero-valued forecast.

The [generated API reference](api.md) documents both public classes and their methods.
