# Research Agents API

The public interfaces below cover session admission, dispatch, recovery and evidence review. A host opens a runtime around the original approved session and preserves its identity throughout that lifecycle.

!!! note "Work In Progress"
    The session lifecycle, operator responses, tool policy and specialist handoff contracts appear below. Separate reference entries are still needed for model and program registries, budget reservations, and the event and trace sinks used to follow a running session.

## Opening and controlling a session

Inspect the profile and programs, then open a runtime whose lifecycle methods operate on a saved session.

::: trader_agents.runtime_manifest
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_agents.runtime_from_environment
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_agents.AgenticResearchRuntime
    options:
      show_root_heading: true
      show_source: false
      members: [start, inspect, interrupt, resume, cancel]

::: trader_agents.OperatorInterrupt
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_agents.OperatorResponse
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_agents.OperatorInterruption
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_agents.OperatorCancellation
    options:
      show_root_heading: true
      show_source: false
      members: false

## Authority and specialist returns

These functions check pinned configuration, authorise the proposed operation and assemble a return using evidence the host can verify.

::: trader_agents.validate_runtime_pins
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_agents.PolicyContext
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_agents.PolicyViolation
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_agents.ToolPolicy
    options:
      show_root_heading: true
      show_source: false
      members: [authorize]

::: trader_agents.SpecialistDelegation
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_agents.SpecialistConclusion
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_agents.SpecialistReturn
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_agents.build_specialist_return
    options:
      show_root_heading: true
      show_source: false
      members: false

## Recovery and inspection

A caller can distinguish an occupied session from lost writer ownership and inspect only the public projection of a checkpoint.

::: trader_agents.SessionWriterBusyError
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_agents.SessionWriterLostError
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_agents.agent_public_state
    options:
      show_root_heading: true
      show_source: false
      members: false

## Evidence review

Resolve the session's review evidence and verify the expected branches and nodes of a retained graph.

::: trader_agents.resolve_session_review_evidence
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_agents.verify_session_evidence_graph
    options:
      show_root_heading: true
      show_source: false
      members: false
