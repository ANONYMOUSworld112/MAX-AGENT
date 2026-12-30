# MAX Runtime Capability Audit

**Audit date:** 2026-12-30  
Audit scope: `F:\MAX-AGENT-main` repository runtime plus the Windows 11 Build 26300 x64 host environment. Code registration, mock tests, and real provider execution are reported separately.

## Active runtime path

`main.py` resolves `PROMPT_PATH` to `core/prompt.txt`, calls `_load_system_prompt()`, builds `UnifiedToolCatalog` (`38` declared total: `9` inline + `20` discovered `actions/*.py` + `0` installed `plugins/` + `9` Freefall; `29` host-ready, `9` Freefall gated until active), and supplies `system_instruction` and available declarations to Gemini Live (`models/gemini-3.1-flash-live-preview`). All UI event callbacks (`on_text_command`, `on_interrupt`, `on_mic_toggle`, `on_remote_clicked`, `on_voice_change`, `on_audio_device_change`, `wake_*`), live Runtime/Tools status cards, and the emergency hotkey watchdog are wired at initialization and released by `shutdown_cleanup()`.

`_execute_tool` runs `TypeOnlyGuard.authorize()`, logs task lifecycle state into `StateDB`, assigns triage priority via `ReflexTriage`, and dispatches Freefall tools through `FreefallGatewayAdapter` and all inline/action/plugin tools through `LiveGatewayAdapter` + `ExecutionGateway`. Unknown tool names fail closed.

Live Gemini Live (`models/gemini-3.1-flash-live-preview`) text/tool/audio round-trips and `generate_content` (`gemini-3.5-flash-lite` over `v1beta` using the Windows DPAPI vault key) were executed and verified on 2026-12-30.

## LAYA status

| Check | Result | Evidence |
|---|---|---|
| Installed | No | `importlib.util.find_spec("laya")` returns `None`; external `temp_laya` does not exist on this machine. |
| Initialized | Deterministic fallback active | `LAYA_ONLINE` is unset by default -> `LayaReflexEngine.status == "LAYA_FALLBACK_ACTIVE"`, `fallback_mode=True`. With `LAYA_ONLINE=1`, status cleanly degrades to `"LAYA_UNAVAILABLE"` (`reason: No module named 'laya'`). |
| Neural inference works | Blocked (no package or weights) | Real model weights/package are absent. Deterministic fallback and fake-Router tests verify parsing, metrics, and fallback transitions. |
| Integrated into MAX workflow | Yes | `main.py` wires `ReflexTriage` into `_execute_tool` task creation and exposes live metrics via `laya_status` (verified live through Gemini Live tool execution). |
| Browser orchestrator & guardrails | Dormant / not authoritative | `core/reflex/laya_browser.py` and `core/reflex/guardrails.py` are not placed ahead of `ExecutionGateway`'s authoritative `PolicyEngine`. |

## Freefall status

| Check | Result | Evidence |
|---|---|---|
| Adapter exists | Yes | `core/freefall_runtime.py` implements authenticated local owner-control requests (`AF_INET` 127.0.0.1 JSON on Windows, `AF_UNIX` + token on POSIX) and `ExecutionGateway` routing. |
| Tools registered | Yes (9/9) | Declared and routed in `MaxLive`: `freefall_observe`, `freefall_run_task`, `freefall_task_status`, `freefall_tasks`, `freefall_act`, `freefall_point`, `freefall_decide`, `freefall_stop`, `freefall_set_mode`. |
| Service discovered | No (Live **BLOCKED**) | No `%USERPROFILE%\.freefall` endpoint files or `freefall` binary exist on this Windows host. Adapter fails closed with `ConnectionError("Freefall is not running (control endpoint is missing).")`. |
| Authentication & loopback transport | Mock-tested over real TCP loopback | End-to-end test against a local loopback server with 64-hex owner token exercised all 9 capabilities, JPEG frame omission, independent `freefall_stop`, HUD confirmation gate + `observe` verification on `freefall_set_mode`. |
| Safe modes enforced | Yes | Adapter restricts `run_task` and `set_mode` to `dry-run` and `guide` (`drive` is rejected). |
| Upstream compatibility note | v0.4.0 reference retained; live unverified | Upstream release v0.4.0 (2026-12-29) could not be live-tested without a local Freefall installation. |

## TYPE_ONLY behavior

`TypeOnlyGuard` (`core/type_only.py`) supports imperative typing leads (`type`, `write`, `enter`, `fill` with optional `just` / `only` / `simply` / polite prefixes) while blocking subsequent `press`, `hotkey`, click/submit, or extra actions until a new explicit instruction arrives. Multiline terminal `TYPE_ONLY` payloads remain blocked.

Verified both via unit regression suite (8-case Phase 4 matrix) and live isolated Playwright Chromium forms (`page.keyboard.insert_text` preserves `\n` and `\t` without triggering form submission).

## Reminders, memory, calendar, and email

- **Reminders (`actions/reminder.py`, `workers/reminder_worker.py`):** SQLite CRUD (`create`, `list`, `get`, `snooze`, `reschedule`, `complete`, `dismiss`, `cancel`), timezone storage, RFC 5545 recurrence (`DAILY`/`WEEKLY`/`MONTHLY`), and interrupted-delivery recovery (`recover_inflight`) pass across DB close/reopen. OS scheduler registration uses `workers/reminder_service.py` (stubbed in unit tests; not triggered against live OS Task Scheduler to avoid mutating host tasks).
- **Memory (`memory/memory_manager.py`):** Snake_case key search (`search_memory("acceptance_pref")`), JSON persistence/reload, update, and invalid-write safety verified (`0.484 ms` recall latency).
- **Calendar (`workers/calendar_worker.py`):** SQLite connection leak fixed with `@contextlib.contextmanager` + `__enter__/__exit__/close`; interval conflict/CRUD verified in isolated DB. External Google Calendar OAuth (`credentials.json`/`token.json`) is **NOT CONFIGURED**.
- **Email (`actions/send_message.py`):** SMTP/email credentials are **NOT CONFIGURED**; high-risk external message sending fails closed without HUD confirmation.

## Full acceptance metrics & remaining gaps

See the full 35-tool + 4-CLI routing matrix, daily activity acceptance table, and latency/resource benchmarks in [FINAL_ACCEPTANCE_REPORT.md](../evidence/acceptance/FINAL_ACCEPTANCE_REPORT.md).
