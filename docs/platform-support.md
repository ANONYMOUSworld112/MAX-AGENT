# Platform Support

**Evidence date:** 2026-12-30

| Platform | MAX source/build evidence | Freefall upstream status | MAX readiness |
|---|---|---|---|
| Windows 10/11, x64 | Verified on Windows 11 Home Single Language 10.0.26300 x64 (Python 3.11.5): real PyQt6 GUI (`main.py`) + audio init + Gemini Live connection (`models/gemini-3.1-flash-live-preview`), CLI (`friday_cli.py`), loopback FastAPI Dashboard (`127.0.0.1:8000` + WebSocket), isolated Playwright Chromium browser workflow, Notepad launch/window tracking, filesystem/terminal/coding sandbox, reminder/calendar/media/memory SQLite persistence, 130-test pytest suite, and wheel build (`3.1.0`) passed. External Freefall, LAYA neural inference, Google Calendar OAuth, and SMTP/IMAP email remain blocked/unconfigured on this host. | Upstream v0.4.0 (2026-12-29) labels Windows as preview; not installed on host. | **Functional — needs hardening** (core Windows desktop flows verified; optional external integrations blocked/unconfigured). |
| Linux | No Linux environment or MAX CI job was used in this audit. | Upstream labels Linux as preview. | Unverified. |
| macOS | No macOS environment or MAX CI job was used in this audit. | Upstream describes macOS 14+ Apple silicon as established; Intel is unsupported. | Unverified for MAX. |

Playwright's Python library documents Windows, Linux, and macOS support, but that does not establish MAX's overall platform support. Browser backend support must be tested separately from native desktop control, audio, packaging, and UI behavior.

Multi-platform production certification requires running full install, upgrade, rollback, audio, browser, gateway, and native desktop acceptance suites independently on macOS and Linux.
