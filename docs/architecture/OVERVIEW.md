# MAX Runtime Architecture

## Current implementation

```mermaid
flowchart TD
    U[Voice or UI text] --> C[MaxLive and Gemini Live]
    C --> R[Tool resolver in main.py]
    R --> G[ExecutionGateway]
    G --> A[MAX actions]
    G --> P[MAX plugins]
    G --> M[Configured MCP tools, including optional Freefall]
    G --> I[Built-in inline tools]
    A --> V[Verification engine]
    P --> V
    M --> V
    V --> O[Tool result]
    O --> C
```

MAX remains the product and UI owner. The existing Playwright browser action remains the preferred browser backend. The Freefall integration point is an optional external MCP server, so the Freefall brain/client does not replace MAX's Gemini Live voice session or plugin manager.

## Implemented in this migration

- Existing action and plugin loader contracts remain in place.
- Action, plugin, and configured MCP calls are registered with `core.gateway.ExecutionGateway`.
- MCP declarations are namespaced and T3 tools are hidden and rejected.
- Policy-required approvals use the existing MAX HUD and are bound to a one-time request ID.
- Audit arguments, reasons, and errors are sanitized.
- Verification without postcondition evidence returns UNKNOWN.
- No extra Freefall package or Rust toolchain is required by MAX for the MCP adapter.

## Not yet implemented

- One canonical capability registry and typed task orchestrator for every entry point.
- Gateway routing for dashboard operations and any side effects outside the registered tool set.
- Full platform acceptance and safety testing for desktop actions.
- Real Freefall installation, Windows bridge smoke tests, desktop observation/action evidence, and cancellation/input release tests.
- A tested Gemini Live model/API migration and session/audio acceptance suite.
- Proven plugin/settings preservation against installed user plugins; no plugin directory or local plugin config existed at baseline.

The old agent catalogue and fallback dispatch have been removed. The gateway now handles all declared live tool calls. The application still needs real platform acceptance tests and must not be described as production ready.
