# MAX + Freefall Baseline Audit

**Date:** 2026-12-22 (Asia/Calcutta)
**Checkout:** `main`, `b6cf1b148c8f607255be7cd5df115706f73fd3c7`
**Purpose:** Read-only baseline before runtime migration. Findings are labeled **verified in code**, **documented but not verified**, **not currently active**, or **unknown**.

## Repository and host state

- **Verified in code:** The checkout is the public MAX repository's `main` at the revision above. `origin` points to `https://github.com/ANONYMOUSworld112/MAX-AGENT.git`; no credential-bearing URL was present.
- **Verified in code:** The working tree had one untracked file, `MAX_AGENT_Freefall_Master_Implementation_Prompt.md`, containing the supplied implementation prompt. It was left in place. There were 238 tracked files and one untracked file at audit start.
- **Verified in code:** The complete tracked path list at this revision is preserved in [BASELINE_FILE_INVENTORY.md](BASELINE_FILE_INVENTORY.md).
- **Verified in code:** Only the local `main` branch exists. Remote refs include `main`, `MAX---V3`, `MAX-AGENT-v2`, `max/p12-acceptance`, and `ANONYMOUSworld112-patch-1`.
- **Verified in code:** Host is Windows 10 build 26300, AMD64, Python 3.11.5. Python is system-installed, not a virtual environment. The queried Python packages `pytest`, `PyQt6`, `google.genai`, `sounddevice`, `numpy`, `playwright`, `jsonschema`, and `fastapi` are importable.
- **Verified in code:** `cmake` is present. `rustc` and `cargo` are unavailable. No MSVC compiler was found in PATH.
- **Verified in code:** A pre-migration backup of `memory/long_term.json` and `config/config.yaml` was written under the ignored `memory/backups/pre-freefall-20261222-232227/` directory and both copies matched their source SHA-256 values. `config/api_keys.json`, `.env`, `plugins/`, and `tests/` were absent at audit time. The untracked prompt remains untouched.

## Entry points and active runtime

- **Verified in code:** `main.py` is the PyQt + Gemini Live application entry point. `ui.py` defines the UI; `friday_cli.py` is a separate CLI that loads configured provider settings; `dashboard/server.py` provides an optional FastAPI dashboard. `setup.py` is an installer/setup entry point.
- **Verified in code:** `MaxLive.__init__` discovers actions and plugins and instantiates `AgentRegistry`, `ReflexIntentRouter`, and `TaskQueue`. Plugin discovery creates the `plugins/` directory if missing.
- **Verified in code:** The active voice model is the hardcoded `models/gemini-3.1-flash-live-preview` constant in `main.py`. A separate briefing call names `gemini-flash-latest`. The checked-in YAML provider settings do not configure this live model.
- **Unknown:** Live model access, current account compatibility, session resumption, and end-to-end voice behavior were not tested against Google's service. Official Gemini Live documentation was checked on 2026-12-22; it now documents distinct `gemini-live-1` and `gemini-live-duplex-1` tracks and a separate Live Interactions API. Migration compatibility needs a deliberate model/transport decision.

## Tool declaration and dispatch path

- **Verified in code:** `_build_config()` sends declarations in this order: inline `TOOL_DECLARATIONS`, discovered actions, enabled plugins, then every default and extension agent tool definition.
- **Verified in code:** `_execute_tool()` has special cases for memory, undo, swarm listing, screen/camera, status, monitoring, and shutdown; then dispatches to actions, directly to an agent, then plugins. Unknown tools pass to `ReflexIntentRouter`, which can directly invoke another agent before returning an unknown-tool message.
- **Verified in code:** Action and plugin handlers are called directly from `_execute_tool()`. The imported `core.gateway.ExecutionGateway` is not used by this live dispatch path. Confirmation uses a separate `core.confirm` mechanism; policy and kill-switch modules have independent implementations.
- **Verified in code:** `core/tool_registry.py` has a separate manifest-based tool registry with permission tiers, kill-switch checks, confirmation, timeout, and audit behavior. `mcp/client.py` and the manifest registry are not wired into `main.py`'s active declarations.
- **Verified in code:** A `save_memory` function call writes persistent memory directly before the normal dispatch try block. Action/plugin/agent calls and desktop actions do not uniformly traverse the gateway described by its module documentation.

## Agents and capabilities

- **Verified in code:** `agents/router.py` registers 33 default agent instances in five clusters. Their tool declarations are appended to Gemini Live declarations. `get_swarm_agents` is handled in `main.py`, and `core/prompt.txt` contains 33-agent instructions.
- **Verified in code:** The dashboard exposes `/api/agents` and reports the registry count. `main.py` also reports the registry size in a dashboard snapshot.
- **Verified in code:** The repository contains 41 Python files under `agents/` and 21 Python files under `actions/`. Action discovery accepts modules exporting a `TOOL` dictionary. Capability areas include desktop/browser control, files/code, reminders, weather, media, search, monitoring, and system state.
- **Unknown:** Every action's real behavior, pre/postconditions, and policy coverage has not yet been traced or tested. Agent-to-action capability migration remains to be mapped before retiring agent code.

## Plugins, settings, configuration, and persistence

- **Verified in code:** Plugin modules are intended to be discovered from `plugins/*.py` and expose `PLUGIN`, optional `PLUGIN_SETTINGS`, and `run`. Enable flags and namespace-keyed settings live in `config/api_keys.json`; the UI receives discovery and settings callbacks from `MaxLive`.
- **Verified in code:** There was no `plugins/` directory or `config/api_keys.json` at audit time, so this checkout contains no installed plugin modules or local plugin settings to compare. Plugin compatibility cannot be claimed from this checkout.
- **Verified in code:** The live app reads the API key directly from `config/api_keys.json`. `memory/config_manager.py` also provides a keyring/config path, so credential handling is split. Other runtime state includes `memory/long_term.json`, JSON files, state DBs, snapshots, and local dashboard/session data.
- **Verified in code:** `memory/long_term.json` was tracked and byte-for-byte identical to `memory/long_term.example.json` (8,523 bytes; same SHA-256). It contained no email-like string or credential assignment pattern. The phone-shaped regex match was also present in the generic example, so it is not evidence of personal data. Git history shows the memory file was absent before the sanitation commit that added it.
- **Unknown:** The full repository history has not received a complete secret-scanner review. No live credential file existed in this checkout, and this report does not reproduce any personal or secret values.

## Desktop and browser control

- **Verified in code:** MAX has desktop actions and Windows desktop/perception adapters, and `actions/browser_control.py` retains a Playwright path. `core/perception/browser_dom.py` also exists. These are separate paths from the unused gateway.
- **Verified in code:** Freefall is not present in the repository or dependency manifests. Its current upstream README identifies release `v0.3.0` (2026-12-17), MIT licensing, macOS as its established platform, and Windows/Linux as previews. No Freefall commit has yet been selected or pinned. This machine cannot build a Rust client because Rust/Cargo are unavailable.
- **Documented but not verified:** The MAX README claims Windows, macOS, and Linux support. It has not been backed by a current platform matrix or tests. The Freefall upstream also explicitly labels Windows/Linux preview.
- **Verified in code:** Playwright remains a separately installed Python dependency and is used by browser action code. Official Playwright documentation describes its Python API as general-purpose browser automation across Chromium, Firefox, and WebKit.

## Safety and verification

- **Verified in code:** `core/policy.py`, `core/confirm.py`, `core/kill_switch.py`, `core/gateway.py`, verification modules, and audit/event modules exist.
- **Verified in code:** The gateway is not authoritative for the main application's active action/plugin/agent execution. Existing file, process, desktop, network, plugin, and memory side effects therefore do not share one demonstrated policy/approval/audit boundary.
- **Verified in code:** Unknown model tool names can reach a deterministic intent router and agent execution branch. The desired fail-closed behavior is not met for every route.
- **Unknown:** Approval binding, prompt-injection defenses, process cleanup ownership, desktop cancellation/input release, and evidence quality have not been acceptance-tested in this checkout.

## Tests, CI, performance, and packaging

- **Verified in code:** `.github/workflows/ci.yml` has one Windows package job that builds sdist and wheel. It does not run syntax/import checks, tests, security checks, or platform integration tests.
- **Verified in code:** `tests/` is absent. `python -m pytest --collect-only -q` returned `no tests collected` (exit code 5).
- **Verified in code:** `requirements.txt` uses broad minimum-version ranges. There is no lock/constraints file. Python packaging is configured in both `pyproject.toml` and `setup.py`.
- **Unknown:** Startup time, idle resource use, task latency, package build output, installer behavior, and upgrade/rollback behavior were not measured in this audit.

## License and repository claims

- **Verified in code:** `LICENSE` identifies MAX as CC BY-NC 4.0. Freefall upstream identifies MIT. Combining Freefall code does not change MAX's license; commercial distribution requires review of MAX's existing restriction.
- **Verified in code:** README currently describes a 33-agent fleet, labels the package as MIT in a badge, and advertises Windows/macOS/Linux. The license badge and agent/platform claims do not match the checked-in license and evidence level.

## Migration plan and gates

1. **Baseline and preservation:** Keep the current branch and user changes; preserve configuration, memory, plugins, and local state; build a complete source/capability map and secret review. **Gate:** baseline and verified backups exist. (This audit starts that record; full history secret review remains open.)
2. **Contracts and gateway:** route all live side-effecting tools through the existing gateway or a consolidated adapter; keep legacy action/plugin contracts intact; add compatibility and policy tests. **Gate:** action, plugin, manifest-tool, worker, and MCP paths cannot bypass the gateway.
3. **One orchestrator and registry:** define one task contract and canonical capability registry; move genuine agent behavior into tools/services; remove model-visible agent tools, registry invocation, swarm UI/API, and fallback only after migration evidence. **Gate:** no default swarm registrations or agent-based dispatch remain; retained functions work.
4. **Freefall desktop runtime:** select and pin upstream code; inspect license and Windows implementation; add a validated local bridge, policy checks, dry-run/guide modes, cancellation, and fake backend tests. **Gate:** every desktop command crosses the gateway and has postcondition evidence. Windows preview status remains explicit until MAX's own smoke tests pass.
5. **Browser, plugins, workers, and voice:** preserve Playwright and plugin contracts; route browser and workers through task/gateway contracts; verify voice model/API with official docs and provider tests. **Gate:** UI, plugin/settings persistence, session continuity, interruption, and retained features pass tests.
6. **Hardening and release evidence:** build a threat model, redact audit data, add CI/tests, pin dependencies, measure performance, build packages, and update documentation/notices. **Gate:** acceptance suite and tested platform evidence support the readiness label.

No Freefall integration or swarm removal has been implemented as part of this baseline document. The working tree remains on `main`; no migration branch was created because the checkout contains a user-supplied untracked prompt and no branch workflow was provided.
