# MCP API

A Python host uses these interfaces to configure a server, bind the services behind its tools and interpret replies. An MCP client obtains the individual tool names and request schemas from its connected server.

!!! note "Work In Progress"
    The Python reference covers server construction, the result protocol, data operations and diagnostic context. The registration adapters for methodology, candidate coding, experiments and evaluation still need reference entries. To inspect a running server's callable tools and their argument schemas, initialise an MCP session and call `list_tools`.

## Server configuration and assembly

Resolve a local environment before choosing default service dependencies or injecting them into a host.

::: trader_mcp.catalogue.policy.load_local_environment
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_mcp.runtime.composition.compose_runtime_dependencies
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_mcp.runtime.server.create_server
    options:
      show_root_heading: true
      show_source: false
      members: false

## Inspecting the server and the data

These handlers show where the wire contract meets the research services. Health, inventory and data loading exercise different boundaries.

::: trader_mcp.runtime.server.build_health_envelope
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_mcp.runtime.server.build_config_envelope
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_mcp.runtime.server.build_data_symbol_discovery_envelope
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_mcp.runtime.server.build_data_inventory_envelope
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_mcp.runtime.server.build_data_quality_envelope
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_mcp.runtime.server.build_data_ensure_loaded_envelope
    options:
      show_root_heading: true
      show_source: false
      members: false

## Responses and side effects

Retain the structured envelope when forwarding a result or reporting an operation failure to another application.

::: trader_mcp.protocol.contracts.ToolEnvelope
    options:
      show_root_heading: true
      show_source: false
      members: [to_dict]

::: trader_mcp.protocol.contracts.SideEffect
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_mcp.protocol.contracts.side_effect_for_operation
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_mcp.protocol.contracts.result_to_envelope
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_mcp.protocol.adapters.result_to_mcp_result
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_mcp.protocol.adapters.mcp_result_json
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_mcp.protocol.diagnostics.diagnostic_context
    options:
      show_root_heading: true
      show_source: false
      members: false

::: trader_mcp.protocol.diagnostics.diagnostic_meta
    options:
      show_root_heading: true
      show_source: false
      members: false
