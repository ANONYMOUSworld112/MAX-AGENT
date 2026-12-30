# MAX Runtime Capability Audit

Audit scope: the checked-out MAX repository plus the local machine environment. Code registration, mock tests, and real provider execution are reported separately.

## Active runtime path

`main.py` resolves `PROMPT_PATH` to the repository's `core/prompt.txt`, calls `_load_system_prompt()`, then passes it in the Gemini Live `system_instruction`. Tool declarations combine inline tools, discovered `actions/*.py`, discovered plugins, and the Freefall adapter. `_execute_tool` enforces TYPE_ONLY before dispatch, then routes Freefall operations through `FreefallGatewayAdapter` and other registered operations through `LiveGatewayAdapter` and `ExecutionGateway`.

The application falls back to a small, logged safe prompt if the active prompt cannot be read. Prompt loading itself was validated by source inspection; a Gemini Live connection was not started.

## LAYA status

| Check | Result | Evidence |
|---|---|---|
| Installed | Yes, user-site distribution 0.3.21; not declared as a MAX dependency | Python metadata reports `laya` 0.3.21 under the user site. Import resolution also points at another checkout's `temp_laya` source. No LAYA dependency or bundled package is present in this MAX checkout, so compatibility with MAX's Router use is not established. |
| Initialized | Disabled by default | `LAYA_ONLINE` is unset on this machine; `LayaReflexEngine` therefore uses deterministic fallback without constructing the external Router. Enabling the environment option was not attempted. |
| Neural inference works | Not verified against a real model | Fake Router tests verify output parsing/use, invalid/failure fallback, and metrics. Real weights and resources were not inspected or loaded. |
| Used by active MAX workflow | Priority triage is connected to task records; actual default decisions are deterministic | `main.py` calls `ReflexTriage.assign_priority` before creating persistent tool-task records. Band 0 emergency rules are deterministic. Neural priority is conditional on `LAYA_ONLINE=1` and successful Router predictions. |
| Fallback status | Active by default | Runtime status reports `LAYA_FALLBACK_ACTIVE`; ordinary priority bands use deterministic rules. `laya_status` exposes decision/failure/latency counters. |
| Browser orchestrator | Not integrated | `core/reflex/laya_browser.py` is not referenced by the active browser path. Its default policy can report DONE without verification. |
| Guardrails | Not integrated | `core/reflex/guardrails.py` is not wired into the active gateway. Existing gateway policy remains authoritative. |
| Live test completed | No | No neural model was loaded and no Gemini Live session was started. |

## Freefall status

| Check | Result | Evidence |
|---|---|---|
| Adapter exists | Yes | `core/freefall_runtime.py` implements authenticated local owner-control requests and gateway routing. |
| Tools registered | Yes, nine | Declarations and dispatch are tested against fake clients: observe, run_task, task_status, tasks, act, point, decide, stop, set_mode. |
| Service discovered | No | This Windows machine has no `%USERPROFILE%\\.freefall` endpoint directory or `freefall` executable. The adapter fails closed when endpoint files are absent. |
| Authentication works | Mock-tested only | Fake endpoint tests verify Windows loopback plus token and POSIX Unix socket plus token. No live authentication occurred. |
| Live observation works | Not verified | No service was available. JPEG bytes are omitted from text output and are not forwarded to Gemini. |
| Harmless desktop action works | Not verified | No service was available; the adapter only advertises `dry-run` and `guide`, not `drive`. |
| Result verified | Mock-gateway paths only | Fake tests cover `UNKNOWN` when a result lacks evidence and verify safe output handling. No real postcondition was observed. |
| Upstream version | v0.4.0 latest release observed 2026-12-29; local installation absent | [Official Freefall releases](https://github.com/walidboulanouar/freefall/releases) identify v0.4.0 as latest. Its release notes describe Windows and Linux as previews. |

The adapter's Windows JSON endpoint and POSIX Unix-socket token path are implemented separately and both have mock tests. The current environment is Windows, but no real Freefall endpoint exists here. Freefall's own safety, authentication and consent mechanisms remain in the call path.

## TYPE_ONLY behavior

The deterministic guard is called from typed and voice input paths before tool dispatch. It substitutes the parsed user payload for model-generated text, permits only the destination-opening/focus operation and one text insertion, then blocks later calls. Explicit fill requests may replace only the named field. Separate Enter/press operations remain available outside TYPE_ONLY.

`computer_control._type` now uses literal clipboard text insertion when content contains newlines or tabs. It does not map those characters to Enter or Tab keypresses and fails closed if clipboard text insertion is unavailable. `browser_control` focuses the locator and uses Playwright `keyboard.insert_text`, which inserts text without Enter/Tab key events. Terminal multiline input is rejected by TYPE_ONLY because a terminal may execute pasted lines. No real desktop or browser interaction was performed.

## Reminders and memory

Reminders are stored in persistent SQLite by the active reminder action and worker, with recurrence, status management and OS wake-up registration. Tests cover persistence and service behavior. Windows/macOS/Linux scheduled wake-up registration and delivery were not exercised on real schedulers. The generic `core/scheduler.py` exists but is not the reminder action's active storage path.

Memory is loaded into the active prompt, retrieval is exposed through `recall_memory`, and writes go through a gateway handler that reports whether the requested value persisted. The prompt now directs MAX not to invent memory or store sensitive information without explicit permission.

## Remaining evidence gaps

- No live Gemini, website, physical desktop, webcam, OS scheduler or Freefall service session was exercised.
- LAYA real-model inference, latency, weights and resource requirements remain unverified; deterministic fallback is active by default.
- LAYA browser and guardrail modules remain dormant.
- Sensitive-information confirmation before website entry remains out of scope by the user's earlier instruction.
- TYPE_ONLY behavior was tested with local mocked providers; model tool selection and actual OS text rendering remain unverified.

## Test evidence

The full local suite and syntax checks are reported in the final response. Mock-based tests are identified as such; they are not counted as live-provider verification.
