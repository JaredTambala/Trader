# `trader_mlflow`

> **Work In Progress** — This checkout page awaits review for the formal quantitative research manual.

A model returns two numbers. To use them, a strategy needs to know which instrument each belongs to, what was predicted, when the input became available and which model produced it. `trader_mlflow` adapts an MLflow Python-function model to the core `Predictor` contract. It returns a typed batch of observations tied to the input hash and model identity.

1. [Normalise a prediction](docs/tutorial.md). Follow two feature rows into the real adapter with an already-loaded, offline model. The [notebook](docs/mlflow_prediction_tutorial.ipynb) lets you test the row-to-symbol mapping yourself.
2. [Load the pinned model and check parity](docs/architecture.md). Follow a Research deployment into the optional loader and see why a validation call must reproduce the expected output before runtime prediction.
3. [Interpret or diagnose the returned batch](docs/usage.md). Locate an unavailable dependency, blocked parity check, malformed response or timeout, then decide what can be handed to a caller.

Importing the package needs neither MLflow nor pandas. Real model loading brings those optional dependencies into the adapter process. Core owns feature and prediction contracts. Research owns model-training and deployment governance and experiment tracking, while a maintained mapper interprets observations for a strategy. Agent decisions stay with the agent package.

The package's own tests exercise real normalisation against core contracts. A separate cross-package workflow loads a local MLflow model through a Research deployment and verifies parity. The two exercises answer different questions about the same model boundary.
