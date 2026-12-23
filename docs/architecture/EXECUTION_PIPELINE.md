# Execution Pipeline

## Live path in this checkout

```text
User voice / text
       -> Gemini Live function call
       -> main.py tool resolver
          -> MAX action/plugin gateway adapter
          -> configured MCP gateway adapter
          -> MAX inline-tool gateway adapter
          -> unknown tool rejection
       -> policy -> one-time HUD approval when required -> handler
       -> verification -> truthful status
```

`core/live_gateway.py` retains existing action and plugin loader signatures while registering their handlers with `core.gateway.ExecutionGateway`. `core/mcp_gateway.py` prefixes MCP tools with their server name and puts MCP calls behind the same gateway. The model cannot provide an approval token. Approval is initiated by MAX's HUD and consumed once for the exact `ActionRequest` ID.

The main application currently classifies the caller as `SEMI_TRUSTED`. Low-risk capability calls can run without a prompt. Medium and high risk calls require HUD approval. Critical and prohibited calls are rejected by the policy matrix. Unknown capability names default to HIGH. MCP T3 tools are omitted from declarations and rejected if called directly.

Gateway audit events include the action, a recursively sanitized argument map, risk, trust, decision reason, status, duration, and error classification. Secret-like fields and known credential formats are redacted before audit storage. Tool output is not copied into gateway audit events.

## Verification semantics

An exception-free handler return does not prove a side effect's postcondition. `core/verification/engine.py` now returns `UNKNOWN` unless the handler supplies explicit verified evidence, a request supplies a verifiable postcondition, or an action-specific verifier confirms the result. This means the current action/plugin/MCP adapters can report that a handler returned while still reporting the task outcome as UNKNOWN. They do not claim completion based only on output text.

## Migration still required

- Built-in inline tools, monitoring changes, undo, screen/camera, shutdown, and `save_memory` now enter the gateway. Screen/camera, monitor management, memory writes, and shutdown require HUD approval; undo is high risk and requires HUD approval.
- Agent registrations, direct dispatch, and the unknown-tool fallback have been removed. Unknown tool names fail closed.
- Desktop actions have not all been assigned specific preconditions, postconditions, risk tiers, or cancellation hooks.
- Configured MCP tools have fake-backend tests only; no MCP server is configured in this checkout.
- Gateway approval and verification are tested in isolation, not through an interactive Qt HUD or a real Freefall installation.

The gateway is the authoritative path for declared inline tools, discovered actions/plugins, and configured MCP tools. Unknown names are rejected before execution.
