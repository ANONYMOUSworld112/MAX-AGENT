# Execution Pipeline

## Live path

```text
User voice / text
       -> Gemini Live function call
       -> main.py tool resolver
          -> MAX action/plugin gateway adapter -> computer provider router
          -> direct Freefall control adapter -> computer provider router
          -> MAX inline-tool gateway adapter
          -> unknown tool rejection
       -> policy -> one-time HUD approval when required -> handler
       -> verification -> truthful status
```

`core/live_gateway.py` retains action and plugin loader signatures while registering handlers with `ExecutionGateway`. `core/freefall_runtime.py` sends direct JSON-line operations to Freefall's owner-only local endpoint. It does not use an MCP client or server. Routine low- and medium-risk actions run autonomously by default; `MAX_FULL_ACCESS=0` restores routine confirmations. High and critical actions remain gated, and prohibited actions remain blocked. Package installation is classified HIGH because installer hooks can change the host environment.

Computer capability handlers share `core/computer/router.py`. The live runtime binds Freefall tools to the Freefall provider, `browser_control` to a deterministic native-browser / Firecrawl / Playwright selector, and legacy desktop action names to their current handlers. The router serializes operations sharing a named resource, checks the gateway cancellation token before and after the handler, and adds the selected `provider` to structured output so normal gateway verification and audit lifecycle still apply. Freefall stop uses a separate resource because its independent control connection must not wait behind a long task. This is a shared routing boundary; existing handlers remain provider implementations, and platform-specific Windows UI Automation is still used only where the legacy handler already calls it.

MAX callers are classified as `SEMI_TRUSTED`. Low-risk calls can run without a prompt. Medium-risk calls run without a prompt in default autonomous mode, with `MAX_FULL_ACCESS=0` restoring HUD approval. High-risk calls require HUD approval. Critical calls require typed confirmation; autonomous mode does not bypass that gate. Prohibited calls are always rejected. Unknown capability names default to HIGH.

Each live tool invocation is recorded in `~/.MAX/max_state.db` with its tool name and lifecycle status. On the first invocation after a restart, records left in RUNNING, VERIFYING, or RETRYING become INTERRUPTED. MAX does not resume those actions automatically. The journal records tool-call lifecycle; multi-step user plans and UI task history are not yet represented as a single durable graph.

The Stop button clears queued text and audio, declines pending confirmations, advances the gateway cancellation generation, signals running handler cancellation tokens, interrupts the Gemini Live response, cancels the active tool coroutine, releases common held input, and sends a concurrent stop request to Freefall. Queued work cannot start after its cancellation generation changes. A running handler result is marked `CANCELLED` and discarded if its generation became stale. Playwright waits cancel their coroutine when the token is raised; file search and desktop organization poll at item boundaries. Python cannot forcibly terminate a non-cooperative handler thread. The local emergency hotkey disarms new gateway actions before invoking the stop path.

Gateway audit events sanitize arguments, risk, trust, decision reason, status, duration, and error classification. Tool output is not copied into gateway audit events.

## Verification semantics

An exception-free handler return does not prove a side effect's postcondition. `core/verification/engine.py` returns `UNKNOWN` unless the handler supplies explicit verified evidence, the request supplies a verifiable postcondition, or an action-specific verifier confirms the result.

File-controller create/write/delete/copy/move/rename actions are checked against their exact resolved path and content or existence state. `open_app` returns structured evidence only after its visible-window check succeeds. Playwright navigation carries the resulting `page.url` as structured evidence and is checked against the requested domain. Model-provided generic `verify_file`, `verify_process`, and `verify_window` fields cannot verify an unrelated action. External message delivery and most native desktop mutations remain `UNKNOWN` unless a backend returns structured evidence.

## Remaining work

- Desktop actions still need specific preconditions, postconditions, cooperative cancellation hooks, and user-takeover detection. Common key and mouse releases are attempted on stop.
- The Freefall direct control client is fake-endpoint tested; no live Freefall process was available for desktop acceptance.
- Freefall observation JPEGs are not yet attached to Gemini as native image parts.
- Interactive HUD approval, denial, and expiry paths still need UI tests.
- Dashboard-only side effects and some legacy tool paths need a gateway review.

Unknown tool names fail closed. Playwright remains MAX's preferred browser automation path.
