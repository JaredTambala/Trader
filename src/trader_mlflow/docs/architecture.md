# MLflow Adapter Architecture

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

A successful offline prediction demonstrates that two input rows can be normalised into two observations. Deployment asks another question. If Research resolves a particular registered version in this environment, does its loaded model still produce the expected observations from a known fixture? A different output must stop admission before a strategy relies on it.

## Resolving a deployment

Research owns deployment manifests, admission and the adapter registry. Core owns `ModelIdentity`, `InferenceAdapterProfile`, feature batches and the `Predictor` protocol. The registry can ask `MLflowLocalPyfuncAdapter` for a profile without importing MLflow or pandas. It receives availability, adapter/provider versions, supported capabilities and a digest of the tracking configuration. The digest can identify a configuration change without publishing its connection details.

When a predictor is requested, the adapter checks availability before importing the optional libraries. It reads the model-version payload from the selected manifest, configures the local MLflow tracking URI, and loads the manifest's exact model URI. A load exception propagates to the caller. No runtime prediction batch exists at that point. The adapter wraps the loaded object with the declared output contract, a pandas frame factory and the core model identity. Maintained feature providers and prediction-to-strategy mapping live in `trader_standard`. The adapter depends only on core.

## Why parity invokes the model

`validate_deployment` builds that predictor, reconstructs the fixed parity feature batch and predicts with the manifest's output names and time budget. The request carries `run_id="deployment_validation"` and uses the deployment ID for its cycle. The comparison uses the normalised observation records, including their association with outputs and symbols:

<!-- verified: source-excerpt ../inference.py -->
```python
        actual = [item.to_dict() for item in batch.observations]
        actual_digest = f"sha256:{canonical_json_hash(actual)}"
        expected_digest = str(fixture["expected_outputs_digest"])
```

A failed fixture prediction returns a blocked report with its reason and latency. A successful prediction whose digest differs returns a blocked report with both digests and latency. When the digests agree, the adapter reports `passed`. Research remains responsible for accepting a deployment. This qualification establishes agreement with a fixed fixture. It does not evaluate the predictive quality of a model.

## Runtime prediction

The runtime gives the predictor a fresh `PredictionRequest` with an ordered `FeatureBatch`. The frame uses schema order for columns. The adapter calls `model.predict(frame)`, checks the returned shape and emits observations in request-row and requested-output order. The batch carries feature hash, decision time, model identity, status and coverage. The [usage reference](usage.md#output-contract) describes records, columns, vectors and scalars as well as the failures that leave no observations. A supplied in-memory model and frame factory exercise this exact conversion without an MLflow installation.

## Verification ownership

The package tests under `tests/trader_mlflow/inference/` use core contracts and a fixture model. They cover mapping output rows to observations and the difference between successful, failed and over-budget responses. Research is outside this test boundary. The [cross-package parity workflow](../../../tests/cross_package/workflows/test_mlflow_inference_adapter.py) instead builds a real local pyfunc model and a Research deployment, then compares the observed parity result with its fixed expectation.

Model loading and prediction report bounded operational events through core's logging shell. The pure normalisation helpers need no logger. The adapter keeps tracking URIs, credentials, feature values, provider messages and MLflow's own internal logs out of these events; the [diagnostic fields](usage.md#runtime-diagnostics) identify the stage reached.
