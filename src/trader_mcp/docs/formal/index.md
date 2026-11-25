# MCP

A researcher wants to know whether a missing week in a signal study reflects weak coverage or a mistake in the calculation. A tool client can ask Trader which bars are present, inspect their quality, then retain the evidence it used. `trader_mcp` gives clients a common Model Context Protocol (MCP) interface for these calls. The research services supply the answers. This package makes the operations discoverable and carries their inputs, results and failures across the process boundary.

## Core concepts

A **tool** is a named operation with a published input schema. `data_get_inventory` asks what observations already exist for a scope. `data_summarize_quality` examines their integrity. Both can answer the original question without changing the data. `data_create_research_snapshot` has a different consequence. It retains the inventory and quality pair as research evidence that another reader can retrieve. Loading missing observations would change the dataset itself and requires a separate, explicitly enabled operation.

A **tool envelope** tells the client how to read the answer. `command` identifies the operation, `agent_owner` identifies the role responsible for that tool, and `side_effect` describes the kind of change it can make. The owner's label alone grants a caller no authority. `ok`, `data`, `artifacts`, `warnings` and `errors` distinguish the result, reusable references and qualifications. A successful inventory showing zero observations is an answer to the query. An error opening the store means the inventory question is still unanswered.

## Architecture

`create_server` builds the local MCP server. It binds tool handlers to a resolved environment and dependencies. Configuration controls operations such as provider discovery, data loading, backtest execution and external research writes separately. The research service owns the domain calculation and stored evidence. The server turns the request into that service's input and its result into a transport response.

A client connects over standard input and output, initialises an MCP session and lists tools to read the names and input schemas. `mcp_health` can answer without connecting to a research store. `mcp_get_config` reports the resolved policy and runtime information safe to expose. A successful health call therefore establishes that the client can reach the server. The inventory request exercises the configured data-store boundary.

On the return path a research `ApplicationResult` becomes a `ToolEnvelope`. Its structured representation is available as `structuredContent` in the MCP result mapping, with the same envelope as JSON in text content. `isError` reflects whether the operation succeeded. A consuming application can retain the artifact references and surface warnings without extracting identifiers from a paragraph of generated text.

## Functions

Call `list_tools` on the client session and select the schema for `data_get_inventory`. Supply the intended instrument and interval. Follow with `data_summarize_quality` for the same scope before deciding whether the sample can support the study. If the evidence needs to be shared, request `data_create_research_snapshot` and keep its returned references. A later research session can resolve retained evidence independently of the connection on which the client requested it.

For a Python host, `load_local_environment` resolves the server settings, `compose_runtime_dependencies` binds its service dependencies and `create_server` constructs the MCP application. `result_to_envelope` supplies the wire metadata for a registered research operation. `result_to_mcp_result` produces a mapping suitable for a client-facing reply.

Distinguish a received failure from a lost reply. A structured error can explain an invalid request or missing configuration. A broken connection after a mutating request leaves the outcome uncertain. For a candidate-file write, the recovery client can query `coding_get_candidate_write_status` with the original operation identity and expected content digest before continuing.

[MCP API reference](api.md)
