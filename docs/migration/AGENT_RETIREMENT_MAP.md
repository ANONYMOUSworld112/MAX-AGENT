# Agent Runtime Removal and Capability Map

**Completed:** 2026-12-23
**Baseline:** MAX `b6cf1b148c8f607255be7cd5df115706f73fd3c7`

## Removed from the active codebase

- All 33 default agent registrations and their model-facing declarations.
- `agents/` package and its registry, base contracts, and per-agent wrappers.
- Direct `agent.run()` dispatch and the `ReflexIntentRouter` agent fallback.
- The `get_swarm_agents` tool and prompt instructions that advertised the catalogue.
- Dashboard `/api/agents` endpoint and agent-count dashboard metric.
- Agent registry ingestion from `CapabilityRegistry` and packaging discovery of the `agents` package.

Unknown tool calls now return `Unknown tool: <name>` and do not route to a secondary agent or arbitrary handler.

## Capabilities that remain available through their existing surfaces

| Former agent area | Remaining implementation surface | Evidence state |
|---|---|---|
| Browser automation | `actions/browser_control.py` (Playwright) | Retained in source; not end-to-end tested in this cleanup. |
| System monitoring | Inline `system_status`, `actions/system_monitor.py` | Retained and gateway registered; live desktop behavior not tested. |
| Notes and files | Existing file and note tools/actions | Retained; no agent wrapper is needed for these tools. |
| Reminders and calendar | Existing reminder action and worker modules | Retained as separate components; worker integration was not changed here. |
| Coding and development | Existing `actions/code_helper.py`, `actions/dev_agent.py`, VJIT | Retained as existing tools; no claim of isolated agent orchestration. |
| Desktop and computer control | Existing actions, Playwright/browser components, and direct Freefall owner-control adapter | Retained and Freefall control is gateway-wired; no live Freefall endpoint was available for desktop acceptance. |
| Backup, health, network, and update agents | No direct one-to-one agent wrappers remain | Any desired behavior needs a concrete tool/worker implementation and tests before it is advertised. |

The former wrappers were removed because they did not provide an independently wired live capability. This cleanup preserves the existing tool and worker surfaces without maintaining idle duplicate agent objects.

## Verification still needed

- The current 8-test suite passed after the removal and direct Freefall integration.
- Exercise each retained action, plugin, worker, browser, and UI flow on a configured machine.
- Confirm old user workflows that depended on unimplemented agent-only capabilities have an explicit replacement or are no longer advertised.
