# Research API

The public Python services below take a research question from observation coverage to an evidence-backed decision. Each signature and contract comes from the implementation's docstring.

!!! note "Work In Progress"
    This reference follows data evidence through signal testing, replay and a recorded decision. The remaining gaps include the parameter-optimisation runner and audit reports, research-job submission and reconciliation, and the full knowledge-ingestion and method-card publication interfaces.

## Observations and source evidence

Establish the sample behind a measurement. Inventory and quality are separate reads. Retain their pairing when the result will be cited later.

::: trader_research.data.DataInventoryRequest
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.data.DataQualityRequest
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.data.get_data_inventory
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.data.data_summarize_quality
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.data.create_data_research_snapshot
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.knowledge.register_source
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.knowledge.retrieve_evidence
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.knowledge.validate_citations
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.knowledge.StoreBackedApprovedMethodCardReader
    options:
      show_root_heading: true
      show_source: false
      members: [get_approved_method_card]

## Signal measurements and comparisons

Apply a method to observations, or compare a declared family after measurements have been obtained.

::: trader_research.methodology.math_run_signal_diagnostics
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.methodology.math_run_multiple_testing_report
    options:
      show_root_heading: true
      show_source: false
      members: false

## Candidate implementations and replay

Bind a design to exact implementations and observations. Execution consumes a validated backtest specification.

::: trader_research.coding.CodingWorkspaceService
    options:
      show_root_heading: true
      show_source: false
      members: [create_workspace, write_candidate_file, get_candidate_write_status, run_check, package_candidate]

::: trader_research.experiments.submit_python_revision
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.experiments.freeze_study_protocol
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.ml.create_deployment_manifest
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.ml.validate_deployment
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.experiments.create_strategy_specification
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.experiments.validate_strategy_specification
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.experiments.create_risk_stack_specification
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.experiments.validate_risk_stack_specification
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.experiments.create_backtest_specification
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.experiments.validate_backtest_specification
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.experiments.run_backtest_specification
    options:
      show_root_heading: true
      show_source: false
      members: false

## Review and decision records

Retrieve the underlying execution record, compare outcomes and check that reviewed evidence belongs to the decision under consideration.

::: trader_research.experiments.get_backtest_results
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.experiments.compare_backtest_results
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.review.qualify_evidence_join
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.governance.create_next_research_decision
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_research.governance.get_next_research_decision
    options:
      show_root_heading: true
      show_source: false
      members: false

## Results and references

These types express the outcome of a service call and the identities of retained artifacts.

::: trader_research.foundation.ApplicationResult
    options:
      show_root_heading: true
      show_source: false
      members: [to_dict]

::: trader_research.foundation.ArtifactReference
    options:
      show_root_heading: true
      show_source: false
      members: [to_dict]
