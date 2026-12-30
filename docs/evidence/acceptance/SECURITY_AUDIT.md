# Security Audit Summary

**Audit date:** 2026-12-30  
**Scope:** Full execution path from input normalization through `ExecutionGateway`, `PolicyEngine`, `KillSwitch`, `TypeOnlyGuard`, memory/filesystem/browser/terminal handlers, and Dashboard auth.

## Verified Security Controls

| Control | Implementation | Verification Evidence |
|---|---|---|
| **Fail-closed unknown tools** | `LiveGatewayAdapter` & `MaxLive._execute_tool` | Unknown tool names return `FAILED:` / `Unknown tool:` (`test_unknown_tool_fails_closed_through_live_gateway_and_execute_tool`) |
| **Zero duplicate risk keys & least-privilege sub-actions** | `core/policy.py` (`_RISK_TABLE`, `_resolve_effective_risk`) | AST verification confirms `0` duplicate keys; read-only sub-actions resolve `LOW`; `terminal`/`project_builder`/`shutdown_max`/`undo` require `HIGH` confirmation |
| **Sensitive data entry gate** | `PolicyEngine._contains_sensitive_entry` | Passwords, OTPs, CVVs, SSNs, API keys, and payment fields in desktop/browser typing escalate to `HIGH` confirmation |
| **Emergency KillSwitch** | `core/kill_switch.py` <-> `core/max_infra/kill_switch.py` + `Ctrl+Alt+Shift+K` | Verified `trip()` blocks `media_control` & `ExecutionGateway`, clears only on explicit `rearm()` |
| **Strict `TYPE_ONLY` barrier** | `core/type_only.py` + `TypeOnlyGuard` + `actions/terminal.py` | Literal `insert_text` preserves `\n`/`\t` without Enter/submit (`submit_hits == 0`); `terminal` tool refused when user asked to *type* a command |
| **Browser navigation & prompt-injection isolation** | `actions/browser_control.py` + `actions/web_search.py` | Blocks `javascript:`, `data:`, `vbscript:`, `file://`, and local drive paths; prefixes retrieved DOM text and search snippets with `[EXTERNAL_WEB_CONTENT — UNTRUSTED DATA ONLY]` |
| **Filesystem & workspace confinement** | `actions/file_controller.py`, `actions/terminal.py`, `actions/project_builder.py`, `actions/calendar.py` | Verified rejection of `C:\Windows\System32` traversal across all four modules |
| **Memory secret exclusion & atomic backups** | `memory/memory_manager.py` | Rejects Gemini/OpenAI/GitHub/AWS keys and password/secret keys; writes via `mkstemp` + `os.replace` with `.json.bak` snapshot |
| **Credential vault & audit redaction** | `memory/config_manager.py` (DPAPI/keyring), `core/gateway.py` (`_redacted_parameter_shape`), `core/security/sanitizer.py` | Runtime keys resolved from DPAPI vault (zero plaintext keys); audit log strips parameter values; Dashboard loopback auth rejects bad PIN (`401`) and unauthenticated WebSocket (`InvalidStatus`) |

## Residual Security Notes

1. `MAX_FULL_ACCESS=1` auto-approves routine `MEDIUM` operations (while preserving `HIGH`/`CRITICAL`/`PROHIBITED` confirmation gates); sensitive users can enforce all `MEDIUM` prompts by setting `MAX_FULL_ACCESS=0`.
2. External `plugins/` directory is currently empty in this checkout; real third-party plugins must be audited when installed.
3. Linux/macOS OS-specific keyring and permission dialogs remain unverified on this Windows-only test host.
