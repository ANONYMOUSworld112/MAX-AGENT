# MAX Runtime Architecture

## Current implementation

```mermaid
flowchart TD
    U[Voice or UI text] --> C[MaxLive and Gemini Live]
    C --> R[Tool resolver in main.py]
    R --> G[ExecutionGateway]
    G --> A[MAX actions]
    G --> P[MAX plugins]
    G --> F[Direct Freefall owner-control client]
    G --> I[Built-in inline tools]
    A --> V[Verification engine]
    P --> V
    F --> V
    V --> O[Tool result]
    O --> C
```

MAX owns the product, voice session, UI, and task interaction. Playwright remains the preferred browser backend. The Freefall adapter talks to Freefall's local owner-only control endpoint directly; there is no MCP server in this path.

## Implemented

- Existing action and plugin loader contracts remain in place.
- Action, plugin, and direct Freefall calls enter `core.gateway.ExecutionGateway`.
- Freefall has fixed tool declarations and explicit MAX risk levels.
- Policy-required approvals use the existing HUD and one-time request IDs.
- Audit arguments, reasons, and errors are sanitized.
- Verification without postcondition evidence returns `UNKNOWN`.

## Remaining

- A canonical orchestrator and capability registry for every entry point.
- Gateway routing for dashboard operations and every side effect outside the registered tools.
- Live Freefall runtime testing, native image delivery, cancellation, and Windows acceptance.
- Gemini Live API and session/audio acceptance testing.
- Plugin/settings validation against real installed user plugins.

The 33-agent catalogue and fallback dispatch are removed. MAX is not production-ready until platform and safety acceptance tests pass.
