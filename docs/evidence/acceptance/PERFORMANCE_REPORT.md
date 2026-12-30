# Performance & Stability Report

**Measurement date:** 2026-12-30  
**Hardware:** Windows 11 Build 26300 x64, 12 logical CPUs, 15.23 GB RAM, Python `3.11.5`  
**Note:** All figures below were directly measured on this host; unmeasured hardware targets are omitted.

## 1. Startup & Initialization Latency

| Stage | Measured Value | Notes |
|---|---|---|
| Live `main.py` PyQt6 window visible | **`0.500 s`** (`500 ms`) | Deferred heavy SDK imports keep HUD responsive quickly |
| Headless `MaxLive.__init__` (`_StubUI`) | **`1,350.50 ms`** | Discovers 20 actions, binds gateway & router |
| `UnifiedToolCatalog.build` (full probe) | **`117.07 ms`** | Includes OS binary & Freefall descriptor checks |
| Cold Browser Startup (Playwright Chromium headless) | **`1,151.25 ms`** | Launch isolated Chromium instance |

## 2. Selected Tool Execution Latency

| Operation | Measured Latency |
|---|---|
| `get_time_date` (via `ToolRegistry`) | `5.32 ms` |
| `memory_write_and_search` (temp JSON + SQLite) | `4.04 ms` |
| `reminder_crud_restart` (create + close + reopen + snooze + complete) | `29.74 ms` |
| `file_create_and_read` (`file_controller` temp workspace) | `152.25 ms` |
| `terminal` (`python --version` in PowerShell `-EncodedCommand`) | `416.95 ms` |

## 3. Resource Usage & Optimization Impact

- **Live Desktop Process Tree (`main.py` + Dashboard + Gemini Live + Audio):**
  - Total RSS: **`244.45 MB`**
  - Total OS Threads: **`36`**
  - Clean `WM_CLOSE` exit code: **`0`**, orphaned child processes: **`0`**
- **Dashboard Snapshot Caching Optimization (`main.py:_dashboard_snapshot`):**
  - Before caching `UnifiedToolCatalog` specs (30 repeated cycles): **`5,003.85 ms`** (`~166.8 ms/cycle`)
  - After caching catalog specs with dynamic Freefall/LAYA probe (30 repeated cycles): **`278.06 ms`** (**`9.269 ms/cycle` — 18x speedup**)
- **30-Cycle Repeated-Action Stability:**
  - Process RSS: `142.07 MB -> 141.42 MB` (`-0.65 MB` delta; zero memory growth)
  - Process Threads: `22 -> 22` (`0` thread leak)
  - SQLite locks / duplicate errors: `0`
