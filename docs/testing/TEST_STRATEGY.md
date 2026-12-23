# Test Strategy

## Current automated evidence

The suite covers gateway policy, audit redaction, action/plugin adapters, and the direct Freefall control integration. Freefall transport tests use a fake local endpoint and never capture or control the real desktop.

Validated on Windows with Python 3.11:

- `python -m pytest -q tests` — run after the direct-control changes.
- `python -m compileall -q main.py core dashboard ui.py tests`.
- `python -c "import main; print('main import: ok')"`.
- `git diff --check`.

## Required test groups

1. Gateway contract and policy tests, including approval expiry, denial, and one-time request binding.
2. Action/plugin compatibility tests for discovery, enable flags, settings persistence, callbacks, and exception behavior.
3. Direct Freefall control tests for endpoint validation, owner-token submission, malformed frames, timeout, disconnect, and response limits.
4. Gateway tests proving desktop calls pass policy, unknown actions fail closed, and verified status requires evidence.
5. Desktop fake-backend tests for capture, accessibility, input, cancellation, key release, and user takeover.
6. Playwright fixture tests for semantic locators, ambiguous targets, malicious page instructions, and download containment.
7. Gemini Live mock tests for tool lifecycle, session resume, audio reconnect, barge-in, and invalid configuration.
8. Windows real-host tests for the Freefall app/brain, capture, desktop control, interrupt, kill switch, and upgrade/rollback.
9. CI checks for syntax/import, tests, security review, wheel/sdist, installer, and checksums.

Mocked and real desktop/provider results must be reported separately. Missing test infrastructure is a skipped test, never a pass.
