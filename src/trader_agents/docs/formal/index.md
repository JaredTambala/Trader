# Research Agents

A quantitative researcher asks whether a proposed stock signal can be defined from information available at the time of a decision. The question has two parts. Someone must establish what observations are available, and someone must specify precisely how to measure the signal. `trader_agents` coordinates that work. Its Supervisor receives the question, specialists work within delegated scopes, and the runtime returns conclusions tied to inspectable evidence.

## Core concepts

A **research session** is the operator-approved boundary for the investigation. It fixes identities and limits that the runtime will enforce, including the model profiles, agent programs and tool catalogue. A **delegation** narrows a task further. For the signal question, the Data Agent can establish which observations exist and return data evidence. The Quantitative Methods Agent can specify the formula, timing assumptions and checks needed to interpret it. Strategy Engineering needs its own granted implementation scope to turn a definition into a candidate.

A specialist return combines a model's conclusion with evidence references, trusted identities and measured budget use. A missing observation can be a sound reason to stop. The Supervisor can explain that obstacle to the researcher using the returned evidence. A persuasive model reply cannot supply missing data, enlarge the grant or establish that the signal works.

## Architecture

The Supervisor is the user-facing coordinator. Role programs present each model with a bounded menu of actions. When a model proposes a tool call, the runtime checks the offered name and argument schema. For a response containing several proposals, it checks every proposal before admitting an ordinary call. An invalid second proposal can therefore prevent the first from being dispatched.

`ToolPolicy.authorize` applies deterministic checks at the tool boundary. The session, role, phase, tool permissions, budget and scope govern what may proceed. Authorised research calls travel through MCP to their owning services. Research Agents owns coordination and checkpoints. Data evidence, implementation records and scientific results retain their domain owners. Broker mutations, live orders and direct SQL writes sit outside research-agent authority.

The runtime stores session progress in PostgreSQL so the operator can return after an interruption. A checkpoint records where execution stopped, pinned identities and bounded observations. It does not establish that a requested external write finished. If Strategy Engineering lost its reply after proposing a candidate-file write, the recovery path reuses the original workspace, operation identity, relative path and expected content digest. The owning tool consults its journal and the bytes on disk. A prepared entry with matching bytes can be reported as `materialized`. A prepared entry with absent or different bytes leaves the write unconfirmed and candidate work stops.

## Functions

`runtime_manifest` identifies the configured evaluation profile and its bound programs. `runtime_from_environment` opens a runtime using the configured model, MCP clients and checkpoint store. `AgenticResearchRuntime.start` takes a saved session. `inspect` returns public state that the operator can examine before responding to an interruption. `resume` applies the response to that same session, while `cancel` records an explicit stop. Keep the original session identity when investigating a lost reply.

Only one process may drive the session at a time. `SessionWriterBusyError` means another writer still holds it. `SessionWriterLostError` means the current invocation has lost ownership. Inspect from a fresh invocation before pursuing recovery. `validate_runtime_pins` checks that the recovered model, programs and tools match those approved for the session.

For review, `build_specialist_return` joins the specialist's conclusion to the identities and evidence actually available to the runtime. `verify_session_evidence_graph` checks a retained graph against the required branches and nodes. These checks let a reviewer follow a claim to its evidence and identify an incomplete handoff before relying on it.

[Research Agents API reference](api.md)
