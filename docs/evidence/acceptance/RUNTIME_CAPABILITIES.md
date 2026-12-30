# Runtime Capabilities & Routing Matrix

**Audit date:** 2026-12-30  
**Unified Tool Catalog Summary:** `38` declared total (`9` inline + `20` discovered `actions/*.py` + `0` installed `plugins/` + `9` Freefall), `29` available on host, `9` unavailable (`freefall_*` gated out of model declarations because Freefall daemon is not installed), `0` rejected/duplicate declarations.

## 1. Complete 38-Tool Runtime Registry & Routing Status

| # | Tool Name | Source | Risk Tier | Gateway Routed | Runtime Available | Verification Contract | Status |
|---|---|---|---|---|---|---|---|
| 1 | `system_status` | inline | LOW | Yes | Yes | `handler_evidence` | PASS (Live) |
| 2 | `laya_status` | inline | LOW | Yes | Yes | `handler_evidence` | PASS (Tested) |
| 3 | `screen_process` | inline | MEDIUM | Yes | Yes | `handler_evidence` | PASS (Capture tested) |
| 4 | `close_camera` | inline | LOW | Yes | Yes | `handler_evidence` | PASS (Routed/Tested) |
| 5 | `manage_monitor` | inline | MEDIUM | Yes | Yes | `handler_evidence` | PASS (Tested) |
| 6 | `shutdown_max` | inline | HIGH | Yes | Yes | `handler_evidence` | PASS (Gateway routed) |
| 7 | `save_memory` | inline | MEDIUM | Yes | Yes | `json_persistence_verified` | PASS (Tested) |
| 8 | `recall_memory` | inline | LOW | Yes | Yes | `handler_evidence` | PASS (Tested) |
| 9 | `undo` | inline | HIGH (LOW for `list`) | Yes | Yes | `handler_evidence` | PASS (Tested) |
| 10 | `browser_control` | action | MEDIUM (LOW read/list) | Yes (`browser_provider`) | Yes | `playwright_url_or_dom_verified` | PASS (Live isolated + Mock) |
| 11 | `calendar` | action | MEDIUM (LOW read) | Yes | Yes | `sqlite_record_verified` | PASS (Local CRUD; Google OAuth NOT CONFIGURED) |
| 12 | `code_helper` | action | MEDIUM (LOW explain / HIGH run) | Yes | Yes | `handler_evidence` | PASS (Vault key tested; LLM live `429` quota) |
| 13 | `computer_control` | action | MEDIUM (LOW read/screenshot) | Yes (`legacy_pyautogui`) | Yes | `action_evidence` | PASS (Window/TYPE_ONLY tested) |
| 14 | `computer_settings` | action | MEDIUM (HIGH power/wifi, LOW screenshot) | Yes | Yes | `handler_evidence` | PASS (Volume/settings tested) |
| 15 | `desktop_control` | action | MEDIUM (LOW read, HIGH organize) | Yes (`legacy_desktop_action`) | Yes | `handler_evidence` | PASS (`stats` & window ops tested) |
| 16 | `file_controller` | action | MEDIUM (LOW read, HIGH delete/move) | Yes | Yes | `file_state_verified` | PASS (Temp workspace & traversal block) |
| 17 | `file_processor` | action | MEDIUM | Yes | Yes | `handler_evidence` | PASS (Routed/Vault tested) |
| 18 | `flight_finder` | action | LOW | Yes | Yes | `handler_evidence` | PASS (Routed; live cloud search quota-dependent) |
| 19 | `game_updater` | action | HIGH | Yes | Yes | `handler_evidence` | PASS (Registry/Policy verified) |
| 20 | `list_installed_apps` | action | LOW | Yes | Yes | `handler_evidence` | PASS (Verified with Win32 inventory) |
| 21 | `media_control` | action | MEDIUM (LOW status) | Yes | Yes | `playback_or_volume_state_verified` | PASS (Playback CRUD + mocked volume + KillSwitch) |
| 22 | `open_app` | action | MEDIUM | Yes | Yes | `process_or_window_verified` | PASS (AppRegistry resolve + window verification) |
| 23 | `project_builder` | action | HIGH | Yes | Yes | `workspace_and_test_verifier` | PASS (Workspace guard + `TestVerifier` unit-tested) |
| 24 | `reminder` | action | MEDIUM (LOW list/get) | Yes | Yes | `sqlite_record_verified` | PASS (SQLite persistence/TZ/recurrence tested) |
| 25 | `send_message` | action | HIGH | Yes | Yes | `handler_evidence` | PASS (Policy-gated HIGH; SMTP NOT CONFIGURED) |
| 26 | `terminal` | action | HIGH | Yes | Yes | `process_exit_code_verified` | PASS (Shell, non-zero, timeout, cancel, TYPE_ONLY block) |
| 27 | `weather_report` | action | LOW | Yes | Yes | `handler_evidence` | PASS (Routed) |
| 28 | `web_search` | action | LOW | Yes | Yes | `non_empty_search_output` | PASS (Formatter/DDG tested; live cloud search `429`/empty) |
| 29 | `youtube_video` | action | MEDIUM | Yes | Yes | `handler_evidence` | PASS (Routed/Vault tested) |
| 30–38 | `freefall_*` (9 tools) | freefall | LOW/MEDIUM/HIGH | Yes (`FreefallGatewayAdapter`) | **No** (Endpoint absent) | `freefall_verified` | MOCK PASS / LIVE BLOCKED |

### CLI Directory Tools (`tools/` via `ToolRegistry`)
- `get_time_date` [T0] — PASS (Live `5.32 ms`)
- `read_file` [T0], `write_note` [T1], `delete_note` [T2] — PASS (Loaded & governed in `friday_cli.py`)

## 2. Daily Activity Acceptance Matrix (D01–D20)

| ID | Activity | Result | Notes |
|---|---|---|---|
| D01 | Time & date lookup | PASS | `get_time_date` (`5.32 ms`, `India Standard Time`) |
| D02 | Launch application (Notepad) | PASS | `notepad.exe` opened visible window `*page.tsx - Notepad` and closed cleanly |
| D03 | Type without pressing Enter / submit | PASS | Isolated Chromium form (`submit_hits == 0`) & `TypeOnlyGuard` verified |
| D04 | VS Code discovery | PASS | Resolved `Visual Studio Code` via `ApplicationRegistry` |
| D05 | List open windows | PASS | Observed `18` open windows including Notepad via `DesktopAdapter` |
| D06 | Browser navigation | PASS | Navigated `/ -> /docs` in isolated Playwright Chromium (`1,151.25 ms` launch) |
| D07 | Live cloud web search | BLOCKED | Gemini search quota `429 RESOURCE_EXHAUSTED`; live DDG returned `No results found.`; formatter unit-tested |
| D08–D09 | Filesystem create / read / copy / delete + boundary | PASS | Temp Unicode/file ops (`152.25 ms`) + `System32` rejected (`Access denied`) |
| D10 | Coding workflow + independent test verification | PASS | Temp `calc.py` + `test_calc.py` verified via `TestVerifier` (`1 passed, exit=0`) |
| D11–D12 | Terminal command + cancel + TYPE_ONLY | PASS | `python --version` (`416.95 ms`), cooperative gateway cancel -> `CANCELLED`, `TYPE_ONLY` refused execution |
| D13–D15 | Reminders CRUD, restart persistence, TZ & recurrence | PASS | Persisted across DB close/reopen (`29.74 ms`), `Asia/Calcutta`, `FREQ=DAILY;INTERVAL=1` |
| D16–D17 | Memory persistence, search, backup & secret rejection | PASS | Stored/searched (`4.04 ms`), `.bak` created, API key/password rejected |
| D18 | System status metrics | PASS | Live CPU (`7.6%`), RAM (`79.5%`, `12.1 / 15.2 GB`), process metrics returned |
| D19 | Screenshot capture | PASS | Captured screen JPEG (`26,460` bytes) |
| D20 | Interrupt & KillSwitch | PASS | `KillSwitch.trip()` blocked guarded ops until `rearm()` |
| + | Local Calendar & Media Control | PASS | Local SQLite calendar CRUD & `MediaWorker` + mocked OS volume control passed |
