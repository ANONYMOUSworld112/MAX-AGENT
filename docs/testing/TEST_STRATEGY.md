# Test Strategy

## Current automated evidence

The repository had no `tests/` directory at baseline. This migration has added seven unit tests across `test_gateway_safety.py`, `test_mcp_gateway.py`, and `test_live_gateway.py`.

The 2026-12-23 cleanup and Freefall MCP configuration have now been checked with the current suite.

Validated on Windows 10 build 26300 x64 with Python 3.11.5:

- `python -m pytest -q tests` — 8 passed (2026-12-23).
- `python -m compileall -q main.py core tests` — completed successfully.
- `python -c "import main; print('main import: ok')"` — completed successfully.
- `git diff --check` — completed successfully.

These checks cover gateway audit redaction, UNKNOWN verification, namespaced MCP declarations, T3 rejection, approval-before-call behavior, and legacy action/plugin gateway routing. They use fake registries and do not exercise a real Freefall process or UI approval button.

## Required test groups

1. Contract and policy unit tests, including approval expiry, denial, and one-time request binding.
2. Action/plugin compatibility tests for discovery, enable flags, settings namespace/value persistence, callbacks, and exception behavior.
3. MCP protocol tests for malformed frames, deadlines, disconnects, tool schemas, secret redaction, and cancellation.
4. Gateway tests proving all side effects pass policy, unknown actions fail closed, and verified status requires evidence.
5. Desktop fake backend tests for observation, accessibility selection, click/type/scroll, cancellation, key release, and user takeover.
6. Playwright fixture tests for semantic locators, ambiguous targets, malicious page instructions, and download containment.
7. Gemini Live mock tests for tool lifecycle, session resume, audio reconnect, barge-in, model/API compatibility, and invalid configuration.
8. Windows real-host smoke tests for packaging, Freefall, audio, desktop control, interrupt, kill switch, and upgrade/rollback.
9. CI checks for syntax/import, tests, lint/type tools if adopted, dependency/security review, wheel/sdist, installer, and checksums.

The real desktop and provider tests must be reported separately from mocked tests. A missing test environment is a skipped test, never a pass.
