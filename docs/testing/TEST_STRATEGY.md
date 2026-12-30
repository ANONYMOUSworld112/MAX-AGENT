# Test Strategy

## Current automated evidence

The suite covers gateway policy, audit redaction, action/plugin adapters, direct Freefall control, deterministic computer-provider routing and resource serialization, cancellation generations, emergency-stop denial, and common input release. Freefall transport tests use a fake local endpoint and never capture or control the real desktop.

Latest local validation:

- `py -m pytest -q` — 50 passed.
- `py -m compileall -q core actions main.py` — passed.
- `git diff --check`.

These are unit and syntax results. The gateway tests cover full-access restrictions for external and destructive operations, confirmation expiry, cancellation generations, and concurrent Freefall stop. Freefall transport tests use a fake local endpoint. No live Freefall runtime, held-input desktop session, real emergency-hotkey session, or user-takeover test was available in this environment.

## Required test groups

1. Gateway contract and policy tests, including approval expiry, denial, and one-time request binding.
2. Action/plugin compatibility tests for discovery, enable flags, settings persistence, callbacks, and exception behavior.
3. Direct Freefall control tests for endpoint validation, owner-token submission, malformed frames, timeout, disconnect, and response limits.
4. Gateway tests proving desktop calls pass policy, unknown actions fail closed, model-supplied unrelated verification targets are ignored, and verified status requires evidence.
5. Desktop fake-backend tests for capture, accessibility, input, cooperative cancellation, and key release. User takeover remains unverified until physical input can be distinguished from MAX-generated input on the Windows host.
6. Playwright fixture tests for semantic locators, ambiguous targets, malicious page instructions, and download containment.
7. Gemini Live mock tests for tool lifecycle, session resume, audio reconnect, barge-in, and invalid configuration.
8. Windows real-host tests for the Freefall app/brain, capture, desktop control, interrupt, kill switch, and upgrade/rollback.
9. CI checks for syntax/import, tests, security review, wheel/sdist, installer, and checksums.

Mocked and real desktop/provider results must be reported separately. Missing test infrastructure is a skipped test, never a pass.
