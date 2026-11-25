# MLflow Prediction Tutorial

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

The [offline notebook](mlflow_prediction_tutorial.ipynb) supplies two feature rows at one decision time. The first symbol has a one-bar return of 0.01 and the second has −0.02. Its already-loaded model doubles each input. Before running the prediction, expect two observations named `alpha`, with values 0.02 and −0.04 in input-symbol order. No tracking server, trained model or broker is needed for this exercise.

## 1. Keep identity immutable

Record the registered model name, version and version ID, model and signature digests, source training run, adapter profile and adapter version. Separately, the `FeatureBatch` identifies the feature set, decision time, schema and ordered rows. Its content hash lets you trace a returned prediction to those exact inputs. The example identities and data are fixtures.

## 2. Predict through the provider-neutral contract

In the notebook the real `MLflowPyfuncPredictor` arranges each row in feature-schema order and passes those rows and column names to the supplied frame factory. Its local model receives that frame. It returns a one-column vector for each input row. The predictor assigns the requested output name to that column and looks up its declared meaning, horizon and units.

Read the first observation back. It belongs to the first requested symbol and means expected return over one bar. Its value is a model output. The enclosing batch retains the identity, decision timestamp, feature hash and coverage needed to assess it. Run the maintained normalisation test with:

<!-- verified: integration:repository tests/trader_mlflow/inference/test_pyfunc_inference_adapter.py -->
```bash
uv run pytest tests/trader_mlflow/inference/test_pyfunc_inference_adapter.py -q
```

The final notebook exercise supplies a model that returns just one row. Both input rows still reach that model. Normalisation detects the inconsistent count, returns an error batch with zero observations and keeps the input identity for diagnosis.

## 3. Use real MLflow only at composition

To replace the fixture model, install the optional dependencies and configure `MLflowLocalPyfuncAdapter(profile_name=..., tracking_uri=...)` in the Research inference registry. Research selects the immutable deployment. The adapter loads its exact model URI and predicts on the deployment's parity fixture. Research uses the validation outcome when deciding admission. The [architecture](architecture.md) walks the transfer, including what an incorrect parity result leaves behind.

<!-- verified: integration:mlflow tests/cross_package/workflows/test_mlflow_inference_adapter.py -->
```bash
uv run pytest tests/cross_package/workflows/test_mlflow_inference_adapter.py -q
```

## 4. Handle failure

Start by asking which call ran. If the optional imports are absent, the adapter profile reports unavailable. A direct build raises before loading the model and there is no prediction. If a parity fixture yields a different digest, the model **has** predicted on the validation fixture. The returned validation report is blocked and contains expected and actual digests. A runtime strategy has yet to receive a prediction from that deployment.

A wrong row count in an ordinary prediction is different again. The model was called with the runtime request, and the caller receives a `PredictionBatch` with status `error`, zero observations and a reason. A model exception also produces an error batch. A completed call that exceeds the elapsed-time budget returns `timeout`. Check the [output and failure reference](usage.md#output-contract) for other malformed shapes and errors that can escape before the model call.

## 5. Inspect, compose, and extend

First inspect status and error, then model identity, feature hash, timestamp, requested output names, symbol coverage, semantics and units. Only a usable batch can be passed to the [maintained prediction mapper](../../trader_standard/docs/usage.md#prediction-meaning-and-producer-evidence). A failed request cannot supply an earlier prediction or authorise silently switching models. New loaders must satisfy the same core contract and deployment parity checks. Research retains authority for training and deployment governance.

Follow the [runtime diagnostics](usage.md#runtime-diagnostics) to distinguish a local prediction from a load failure. The fake-model diagnostic test exercises success, error and timeout without provider credentials. The returned batch is the evidence the caller uses to decide what it may consume.
