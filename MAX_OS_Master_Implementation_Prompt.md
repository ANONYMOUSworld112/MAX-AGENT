# MAX OS — Repository Implementation Prompt

Use this prompt to guide a staged implementation of MAX as a reliable desktop operating assistant. Work from the live repository state; this document is a plan, not evidence that the listed features already exist or work.

## Role and objective

Act as the senior engineer for the MAX repository. Inspect the current code, existing documentation, tests, and platform constraints before changing anything. Evolve MAX from a voice assistant with computer-control tools into a screen-aware assistant that can complete verified multi-application tasks and stop them safely.

Do not implement every phase in one change. Finish and validate P0 before starting P1. Keep each phase reviewable, preserve existing user changes, and report blockers instead of inventing capabilities or test results.

## Current repository baseline to verify

The current architecture includes:

- `main.py` as the Gemini Live coordinator and tool dispatcher.
- `ui.py` as the PyQt interface.
- `core/gateway.py` and `core/live_gateway.py` for execution policy, approvals, verification, and action/plugin routing.
- `core/freefall_runtime.py` for direct calls to Freefall's owner-only local control API. MAX does not use MCP for this integration.
- `actions/computer_control.py`, `actions/computer_settings.py`, `actions/desktop.py`, `actions/browser_control.py`, and `actions/screen_processor.py` as separate computer-control paths.
- `core/verification/` for postcondition checks.
- A default-secure access setting: MAX prompts for risky actions by default. `MAX_FULL_ACCESS=1` may skip confirmations for low- and medium-risk actions; high and critical actions still require approval, and prohibited actions remain blocked.
- Stop handling that interrupts Gemini Live, clears queues and pending approvals, cancels gateway work that has not started, cancels the active tool coroutine, and sends Freefall a concurrent stop request. A running Python handler cannot be forcibly killed without cooperative cancellation support.
- Targeted typing support: `computer_control` can locate a named visible field and click it before typing; it does nothing when the field cannot be found. Typing at an already-focused caret remains available.

Verify this baseline in source before relying on it. Update this section when implementation changes.

## Non-negotiable engineering rules

1. **Secure by default.** Read operations can run automatically. External actions and destructive operations require the appropriate approval. Critical actions require stronger approval or rejection. Prohibited actions must never execute. A blanket full-access flag must not silently turn model requests into authorization.
2. **Scoped trust.** If temporary trusted sessions are implemented, bind them to a narrow workspace, approved action classes, and an expiry. They must not authorize messaging, credentials, system settings, or unrelated files. Expiry and cancellation must be deterministic.
3. **Capability truth.** Never advertise a backend capability that has not been discovered or verified. If the upstream API has no capability-discovery operation, use a documented compatibility profile or fail closed; do not fabricate a response shape.
4. **Stop priority.** Stop dispatch must not queue behind a normal Freefall operation. Cancel queued actions, signal running cooperative tasks, stop Freefall, release held inputs, and prevent stale tool results from being reported as completed.
5. **No false success.** A handler returning without an exception is not proof that its side effect succeeded. Report `completed` only with action-specific postcondition evidence.
6. **Privacy.** Before sending screen data to a hosted model, enforce capture exclusions, password masking where available, least-capture, and clear user-facing disclosure.
7. **Preserve existing structure.** Reuse existing modules before adding parallel abstractions. Avoid bulk renames and speculative scaffolding.
8. **Evidence honesty.** Separate unit, integration, simulated desktop, and real-host results. Missing infrastructure is blocked or skipped, never passed.

## Phased roadmap

### P0 — Safety, Freefall integration, verification

Complete this phase before expanding autonomy.

#### P0.1 Permission policy

Inspect and improve `core/access_mode.py`, `core/policy.py`, `core/gateway.py`, `core/confirm.py`, `core/contracts.py`, and the actual live tool declarations in `main.py`.

- Classify operations by effect: read, safe write, reversible, external action, destructive, critical, prohibited.
- Keep risky actions on the approval path by default, including external sends/submissions, package installation, destructive file operations, and system changes.
- Do not let `MAX_FULL_ACCESS=1` authorize critical or prohibited actions.
- If adding a temporary trusted session, implement expiry, scope checks at execution time, audit events, explicit revocation, and tests for cross-scope denial.
- Keep the model unable to create or forge an approval token.

Acceptance: no external, destructive, critical, or prohibited action executes solely because the model requested it.

#### P0.2 Freefall platform capabilities

Inspect `core/freefall_runtime.py`, `main.py`, and the pinned Freefall release/API before changing declarations.

- Determine what the owner-control API actually exposes.
- Discover version, supported modes, target application, consent state, capture, and input support only when the running API returns those facts.
- If the protocol does not expose a field, do not guess it from an example JSON object. Use a conservative platform/release capability profile and state its limits.
- On Freefall Windows v0.3.0, do not advertise Drive mode: the upstream Windows client refuses it without its consent UI. Do not bypass that restriction. Background mode also depends on a selected target application.
- Build tool enums and descriptions from verified capability data, and reject unsupported requests before dispatch.
- Preserve Freefall's own safety and consent layer.

Acceptance: MAX never advertises or invokes an unsupported Freefall capability.

#### P0.3 Priority cancellation and emergency stop

Improve the Stop button, global cancellation, and offline emergency stop across `main.py`, `ui.py`, `core/gateway.py`, `core/kill_switch.py`, and backend actions.

- Keep a priority stop channel independent from regular Freefall calls.
- Cancel queued work and suppress stale results after the cancellation generation changes.
- Add cooperative cancellation hooks to long-running browser, desktop, file, and development operations where safe.
- Release keys and mouse buttons held by MAX on cancellation.
- Keep the emergency hotkey local and usable without Gemini, network access, or Freefall.
- Add user-takeover detection so physical mouse/keyboard input pauses or stops automation according to the active mode.
- Do not claim an already-running non-cooperative Python thread was terminated.

Acceptance: stop reaches the local backends promptly, no queued action starts after cancellation, cancelled work is never reported as completed, and held input is released.

#### P0.4 Native Freefall observation delivery

Inspect `core/freefall_runtime.py`, `main.py`, `actions/screen_processor.py`, and `core/perception/`.

- Validate image encoding, size, freshness, and metadata before attaching Freefall frames to Gemini as native image parts.
- Keep image bytes out of ordinary text serialization and logs.
- Apply privacy exclusions and password masking before hosted transmission.
- Avoid duplicate captures when the current frame is fresh.
- Preserve a text-only path when image delivery is unsupported.

Acceptance: a validated Freefall frame reaches Gemini as an image part, and image data is not leaked into logs or plain-text tool output.

#### P0.5 Execution results and verification

Inspect `core/live_gateway.py`, `core/freefall_runtime.py`, `core/contracts.py`, and `core/verification/`.

- Preserve structured handler output, including verification evidence, instead of converting it prematurely to generic text.
- Represent requested, accepted, running, completed, failed, cancelled, and unknown separately.
- Add action-specific preconditions and postconditions for file, window, browser, desktop, and external actions.
- Keep `UNKNOWN` when evidence is absent. Do not infer success from a handler's message.

Acceptance: each side-effecting action reports success only when its postcondition is verified; cancellation cannot become success.

#### P0.6 Regression tests and docs

Add tests for policy boundaries, approval denial and expiry, endpoint validation, cancellation, concurrent Freefall stop, structured results, image validation/privacy, and unsupported modes. Update `docs/security/`, `docs/architecture/`, and `docs/testing/` to match the live implementation.

### P1 — Unified computer runtime

After P0 passes, create a single computer-control interface that routes to existing providers rather than duplicating them.

Candidate modules (create only where existing code does not already cover the need):

- `core/computer/provider.py`: provider contract.
- `core/computer/router.py`: capability-aware provider selection.
- `core/computer/capabilities.py`: verified backend capability model.
- `core/computer/state.py`: active app, window, display, focus, and observation time.
- `core/computer/resource_lock.py`: exclusive desktop/input ownership.
- `core/computer/cancellation.py`: cancellation token and input-release coordination.

Integrate Freefall, Playwright, Windows accessibility, and the controlled fallback through this contract. Keep provider-specific safety and capability boundaries.

Acceptance: one supported request path selects one provider deterministically, reports the chosen provider, and has one cancellation/verification contract.

### P2 — Task orchestration

Create a task lifecycle around existing gateway and verification code rather than adding a second dispatcher.

Implement intent parsing, plan validation, sequential/parallel steps where safe, task IDs, state transitions, progress events, checkpoints, retries for idempotent transient failures only, cancellation, recovery, and task history.

Acceptance: a multi-step task can resume from a verified checkpoint without repeating a completed external side effect.

### P3 — Visual and browser intelligence

Improve `core/perception/`, `actions/browser_control.py`, and screen-aware tools.

- Prefer browser DOM and accessible labels for web pages.
- Use Windows UI Automation for native controls when available.
- Use OCR and screenshot reasoning as fallbacks.
- Ground actions in fresh observations, reject ambiguous targets, and detect stale frames.
- Support multiple windows and displays only with explicit, verified coordinates and privacy policy.

Acceptance: target selection uses semantic information where available and does not click an ambiguous or stale target.

### P4 — Memory, HUD, and recovery

Improve the HUD and memory only after safety and runtime foundations exist.

- Add a Computer Control Center with current task, provider, target app, access scope, cancellation, and verification state.
- Add workspace/project memory with explicit scope and retention rules.
- Show approval and recovery state without exposing secrets or raw screen data.
- Add reusable routines only when each step uses the same policy, cancellation, and verification pathways.

Acceptance: users can inspect, pause, stop, recover, and clear task context from the UI.

### P5 — Production acceptance

Build a real Windows, Linux, and macOS acceptance programme where each platform/backend is supported.

Cover computer control, browser tasks, file operations, Freefall modes, interruption, takeover, privacy, permissions, recovery, packaging, upgrades, and rollback. Add performance measurements for response, capture, planning, execution, verification, and stop latency. Treat performance numbers as targets until measured on actual hosts.

Acceptance: production claims have real-host evidence and a reproducible release checklist.

## Required workflow for every phase

1. Inspect repository instructions and relevant existing modules.
2. Write a short phase plan with exact files and acceptance criteria.
3. Identify platform/API uncertainties and verify them from pinned upstream source or live local evidence.
4. Implement the smallest complete slice without weakening security or duplicating existing services.
5. Add focused regression tests for the behavior changed.
6. Run relevant tests, syntax/import checks, and packaging checks where available.
7. Review the diff for secrets, unrelated files, stale docs, and unverified claims.
8. Commit only the phase-owned files when the user has authorized commits; push only when authorized.
9. Report changed files, commands run, results, limitations, and any remaining acceptance gaps.

## Final end-to-end acceptance scenario

Validate a safe multi-application task such as researching internship opportunities, creating and validating a spreadsheet, saving it to a user-approved folder, and opening it. The system must:

1. Build and show an explicit task plan.
2. Select browser/desktop providers based on verified capabilities.
3. Respect workspace and privacy scope.
4. Ask for approval before external, destructive, or critical actions.
5. Verify each important postcondition.
6. Keep the voice interface responsive and stop promptly on request.
7. Avoid duplicate side effects after retries or reconnects.
8. Report completion only from verified evidence.

The final result must be grounded in actual tests and host evidence. Do not describe a phase as production-ready because its code or documentation exists.
