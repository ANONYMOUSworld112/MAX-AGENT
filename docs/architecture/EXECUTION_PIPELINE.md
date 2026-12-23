# Execution Pipeline

## Live path

```text
User voice / text
       -> Gemini Live function call
       -> main.py tool resolver
          -> MAX action/plugin gateway adapter
          -> direct Freefall control adapter
          -> MAX inline-tool gateway adapter
          -> unknown tool rejection
       -> policy -> one-time HUD approval when required -> handler
       -> verification -> truthful status
```

`core/live_gateway.py` retains action and plugin loader signatures while registering handlers with `ExecutionGateway`. `core/freefall_runtime.py` sends direct JSON-line operations to Freefall's owner-only local endpoint. It does not use an MCP client or server. Risky actions require HUD confirmation by default. `MAX_FULL_ACCESS=1` opts into prompt-free execution for allowed actions; prohibited actions remain blocked.

MAX callers are classified as `SEMI_TRUSTED`. Low-risk calls can run without a prompt. Medium and high-risk calls require HUD approval by default. Critical calls require the trusted-channel typed confirmation unless full-access mode is explicitly enabled; prohibited calls are always rejected. Unknown capability names default to HIGH.

The Stop button clears queued text and audio, declines pending confirmations, cancels gateway jobs that have not started, interrupts the Gemini Live response, cancels the active tool coroutine, and sends a concurrent stop request to Freefall. Python cannot forcibly terminate a handler thread after that handler has started; those handlers must implement their own cancellation hooks. The gateway stop is best-effort for already-running local handlers.

Gateway audit events sanitize arguments, risk, trust, decision reason, status, duration, and error classification. Tool output is not copied into gateway audit events.

## Verification semantics

An exception-free handler return does not prove a side effect's postcondition. `core/verification/engine.py` returns `UNKNOWN` unless the handler supplies explicit verified evidence, the request supplies a verifiable postcondition, or an action-specific verifier confirms the result.

## Remaining work

- Desktop actions still need specific preconditions, postconditions, cooperative cancellation hooks, and held-input release handling.
- The Freefall direct control client is fake-endpoint tested; no live Freefall process was available for desktop acceptance.
- Freefall observation JPEGs are not yet attached to Gemini as native image parts.
- Interactive HUD approval, denial, and expiry paths still need UI tests.
- Dashboard-only side effects and some legacy tool paths need a gateway review.

Unknown tool names fail closed. Playwright remains MAX's preferred browser automation path.
