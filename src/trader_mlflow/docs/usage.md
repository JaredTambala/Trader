# MLflow Adapter Usage Reference

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

Use `MLflowLocalPyfuncAdapter` when your input is an immutable deployment manifest. Use `MLflowPyfuncPredictor` when you already hold the loaded model, its identity, the frame factory and its output contract. A caller that receives only a returned batch can start at the [output contract](#output-contract).

## Public classes

| Entry point | What you give it | What you get back |
| --- | --- | --- |
| `MLflowLocalPyfuncAdapter(profile_name=..., tracking_uri=...).profile()` | A configured profile name and local tracking location | A core `InferenceAdapterProfile` with availability, version, capabilities, configuration digest and any reason for unavailability. |
| `adapter.build_predictor(manifest)` | The selected immutable model-version payload and output contract | A core-compatible predictor for that exact local model, or an exception if the prerequisites or load fail. |
| `adapter.validate_deployment(manifest)` | The same pinned model, a fixed parity fixture and an inference policy | A passed or blocked parity report after prediction. A build failure can raise before that report exists. |
| `MLflowPyfuncPredictor(model=..., dataframe_factory=..., identity=..., output_contract=...).predict(request)` | An already-loaded model, typed schema, ordered feature rows and requested outputs | A `PredictionBatch` tying successful observations or a typed failure to the input identity. |

## Optional dependency

<!-- verified: integration:mlflow tests/cross_package/workflows/test_mlflow_inference_adapter.py -->
```bash
uv sync --extra ml
```

Importing the adapter leaves MLflow and pandas unloaded. An unavailable profile gives the reason. Calling `build_predictor` in that environment raises. Installing the extra belongs in the environment that will load the model and run parity.

## Output contract

Each requested output must be declared by name, semantics, horizon and optional units. For two input symbols and one output, successful normalisation yields two observations. For two requested outputs on each of those symbols it yields four observations, still with two returned feature rows in coverage.

| Model output | How the adapter aligns it |
| --- | --- |
| Sequence of named records or a dataframe converted to records | One record per feature row. Every requested name must appear in the corresponding record. |
| Mapping of column names to values | Each column must contain one value per input row. The adapter reconstructs records by position. |
| Sequence of row vectors | Vector width must match the number of requested outputs. Values take their names in request order. |
| One scalar or a sequence of scalars | Requires exactly one requested output, and the number of values must match the feature rows. |

Check status before inspecting observations. Missing outputs, wrong width or row count, model exceptions and normalisation failures return `error` with no observations. Elapsed time is measured around the model call and normalisation. A successful calculation that exceeds the request budget returns `timeout` with no observations. This timing check runs after the model call returns. The model identity, feature hash and decision instant survive both statuses, and coverage reports zero returned rows. Frame construction happens earlier; a schema access or dataframe-factory exception can propagate without creating a batch.

## Operational rule

Use the approved immutable deployment version and verify its parity fixture in the target environment. During validation an incorrect expected digest blocks the deployment even when the model produced well-formed values. Preserve the validation report as the reason to stop. For a runtime error, examine the returned batch and the caller's declared failure policy. Tracking configuration and credentials belong in the adapter process. The [architecture](architecture.md#why-parity-invokes-the-model) identifies exactly which comparison occurred.

## Runtime diagnostics

`mlflow.model.loading`, `mlflow.model.loaded` and `mlflow.model.failed` identify loading. Prediction emits `mlflow.inference.started` at DEBUG. A returned result emits `mlflow.inference.completed`, DEBUG for success and WARNING for an error or timeout. An escaping exception emits `mlflow.inference.failed` at ERROR and is raised again.

Inspect run/cycle identity, elapsed time, status and row counts in the shared operation sink. Its diagnostic row count on completion is the number of observations; the batch's own `coverage.returned_rows` describes normalised input rows. Tracking and model URIs, feature frames, raw outputs and provider exception text stay out of the safe event envelope. The [diagnostic test](../../../tests/trader_mlflow/inference/test_pyfunc_runtime_diagnostics.py) exercises the distinction with a fixture model. A prediction observation still needs an explicit [strategy-owned mapper](../../trader_standard/docs/usage.md#prediction-meaning-and-producer-evidence) before it can influence a decision.
