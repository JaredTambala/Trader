# Research capability dependencies and evidence

A supplied implementation can enter an experiment with a qualified dataset, an admitted strategy and risk specification, and explicit execution assumptions. Knowledge-backed authoring adds a different dependency. The source material must support the rule before Engineering can implement it. For role ownership and the artifact boundaries, read the [research agent contracts](agent_designs.md) and the [research architecture](../src/trader_research/docs/architecture.md).

Knowledge remains optional for an externally supplied implementation, but a claim of research-backed implementation
must traverse structural ingestion, a validated research dossier, and an accepted implementation brief before Strategy
Engineering authors code.

## Historical qualification scope

The deterministic orchestration freeze remains valid historical evidence:

- Tag: `verification-orchestration-v1-freeze`
- Revision: `b1f49bd2e8f71bedc4bd66724df756a5935f3eca`
- Profile: `controlled_orchestration_v1`
- Authority: `verification_control.orchestration_acceptance_records`
- Scope: caller-built Data and Experiment Design tasks, explicit approvals, and the fixed
  `supplied_implementation_to_evidence` workflow
- Exclusion: model planning, model-selected delegation/tools, free-form brief interpretation, dynamic replanning, ML,
  general robustness, walk-forward analysis, paper trading, and live trading

The separate `verification-57i-freeze-v6` tag covers bounded implementation admission, experiment specifications, Data evidence and the built-in optimisation providers. The ML prediction path at `577c774` has separate integration evidence. An optional optimisation provider or a different model profile requires its own evidence.

Find dated capability assessments in [Product State](https://app.notion.com/p/3d0e5fade831812ab92cf6bfa1675418) and work ordering, migration records and backlog dependencies in the [research capability roadmap](https://app.notion.com/p/3d0e5fade831819fa43de845d060e46b).
