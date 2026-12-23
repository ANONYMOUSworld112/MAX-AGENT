# MAX-AGENT Version 3 — Changes and Improvements

**Date:** 2026-12-23

**Compared with:** the repository baseline before gateway and runtime cleanup

## What changed

- Routed built-in, action, and plugin tool calls through MAX's execution gateway.
- Added direct Freefall control integration in `core/freefall_runtime.py`. It connects to Freefall's local owner-only endpoint and does not use MCP or launch an MCP server.
- Exposed Freefall observe, task lifecycle, act, point, decide, stop, and mode controls as MAX tools behind the execution gateway.
- Routed persistent memory writes through the gateway and added explicit intent/approval behavior.
- Redacted gateway audit parameter values and made missing postcondition evidence report as `UNKNOWN`.
- Removed the 33-agent package, dispatch/fallback paths, dashboard endpoint, and stale prompt text.
- Removed unused intent routing and fabricated evaluation-report generation.
- Deferred expensive provider/audio/screen imports until after the setup gate.
- Added tests and architecture, security, migration, startup, and Freefall documentation.

## Improvements over the previous version

| Area | Previous behavior | Version 3 improvement |
|---|---|---|
| Desktop integration | Freefall was an optional configured MCP server. | MAX now calls Freefall's local owner-control API directly; there is no MCP client/server in the runtime. |
| Tool execution | Live actions and plugins could execute outside `core.gateway`. | Inline, action, plugin, and Freefall calls use a shared policy, approval, audit, and verification path. |
| Memory writes | `save_memory` wrote persistent data directly from the tool path. | Memory writes use the gateway and require HUD approval. |
| Verification | A handler return could be treated as success without evidence. | Missing postcondition evidence is reported as `UNKNOWN`. |
| Audit privacy | Audit events could retain raw parameter values. | Audit events keep parameter names and redaction markers, not values. |
| Agent startup | `MaxLive` imported and constructed 33 agent wrappers. | The agent registration and initialization path is removed; isolated pre-change initialization took 1.667 seconds. |
| Cold module startup | `import main` baseline sample was 3.325 seconds. | Five post-change samples had a 1.574-second median; this measures import, not full UI launch. |

## Validation

- `python -m pytest -q tests` — 8 tests passed after direct Freefall-control changes.
- `python -m compileall -q main.py core dashboard ui.py tests` and `git diff --check` passed.
- MAX's main window launched and showed its first-run setup screen; no API key was entered.
- Freefall's Windows app/brain was not installed or available for live testing. Its Windows client is preview upstream. Screen JPEG delivery as native Gemini image content and full live desktop acceptance remain unfinished.

See the [direct Freefall integration](docs/architecture/FREEFALL_INTEGRATION.md), [final audit](docs/audit/FINAL_REPORT.md), and [startup measurements](docs/performance/BASELINE_AND_RESULTS.md) for details and limits.
