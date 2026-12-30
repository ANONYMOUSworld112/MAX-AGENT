```text
CYBERBLACK-MAX // HUD EDITION
 ██████╗██╗   ██╗██████╗ ███████╗██████╗ ██████╗ ██╗      █████╗  ██████╗██╗  ██╗
██╔════╝╚██╗ ██╔╝██╔══██╗██╔════╝██╔══██╗██╔══██╗██║     ██╔══██╗██╔════╝██║ ██╔╝
██║      ╚████╔╝ ██████╔╝█████╗  ██████╔╝██████╔╝██║     ███████║██║     █████╔╝
██║       ╚██╔╝  ██╔══██╗██╔══╝  ██╔══██╗██╔══██╗██║     ██╔══██║██║     ██╔═██╗
╚██████╗   ██║   ██████╔╝███████╗██║  ██║██████╔╝███████╗██║  ██║╚██████╗██║  ██╗
 ╚═════╝   ╚═╝   ╚═════╝ ╚══════╝╚═╝  ╚═╝╚═════╝ ╚══════╝╚═╝  ╚═╝ ╚═════╝╚═╝  ╚═╝
                                                                CYBERBLACK-MAX v3.0
```

# CyberBlack MAX

<div align="center">
  <img src="docs/assets/screenshots/max-desktop-ui-2026-10-10.jpg" alt="MAX desktop interface preview" width="900" />
  <p><strong>A voice-enabled desktop AI assistant with browser, computer-control and developer workflows.</strong></p>
  <p>
    <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.11+" /></a>
    <a href="https://ai.google.dev/gemini-api/docs/live"><img src="https://img.shields.io/badge/Model-Gemini%20Live-4285F4?style=flat-square&logo=google&logoColor=white" alt="Gemini Live" /></a>
    <a href="https://riverbankcomputing.com/software/pyqt/"><img src="https://img.shields.io/badge/Desktop-PyQt6-41CD52?style=flat-square&logo=qt&logoColor=white" alt="PyQt6" /></a>
    <a href="docs/platform-support.md"><img src="https://img.shields.io/badge/Platform-readiness%20under%20validation-lightgrey?style=flat-square" alt="Platform readiness under validation" /></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-CC%20BY--NC%204.0-blue?style=flat-square" alt="CC BY-NC 4.0" /></a>
  </p>
  <p><a href="#run-max">Run MAX</a> · <a href="#features">Features</a> · <a href="#architecture">Architecture</a> · <a href="#installation">Installation</a> · <a href="#integrations-and-verified-status">Integration status</a> · <a href="#screenshots">Screenshots</a></p>
</div>

> **MAX is built to turn natural-language instructions into useful desktop and development workflows.** It combines a PyQt desktop interface, a Gemini Live session, a tool execution gateway, discovered actions, browser automation and an optional direct integration with Freefall.

**Repository:** [ANONYMOUSworld112/MAX-AGENT](https://github.com/ANONYMOUSworld112/MAX-AGENT)  
**Organization:** CyberBlack  
**Documentation snapshot:** 30 December 2026

---

## Table of contents

- [Run MAX](#run-max)
  - [Quick start](#quick-start)
- [Project overview](#project-overview)
- [Features](#features)
- [Screenshots](#screenshots)
- [Architecture](#architecture)
- [Integrations and verified status](#integrations-and-verified-status)
- [Safety and execution model](#safety-and-execution-model)
- [Installation](#installation)
- [Configuration](#configuration)
- [Tests and development](#tests-and-development)
- [Repository structure](#repository-structure)
- [Known limitations](#known-limitations)
- [Documentation](#documentation)
- [License and third-party software](#license-and-third-party-software)

---

## Run MAX

### Quick start

With Python 3.11 or newer installed:

```bash
git clone https://github.com/ANONYMOUSworld112/MAX-AGENT.git
cd MAX-AGENT
python setup.py
python main.py
```

`python setup.py` handles the full one-step setup automatically: it creates `.venv` (unless a virtual environment is already active), upgrades `pip`, installs all dependencies from `requirements.txt`, installs Playwright's `chromium` and `firefox` browsers, and initializes `config/api_keys.json` and `.env` from their templates. `main.py` automatically switches into `.venv` when launched. On Windows, if `python` is not Python 3.11+, use `py -3.11 setup.py` and `py -3.11 main.py` (or `python3.11` on macOS/Linux).

Configure your Gemini API key when MAX asks for setup. Detailed and manual setup instructions are in [Installation](#installation). Keep `config/api_keys.json` private; Git ignores it.

### Desktop / voice application

```bash
python main.py
```

### CLI

Activate `.venv` first (or use `.venv\Scripts\python.exe` on Windows / `.venv/bin/python` on macOS/Linux):

```bash
python friday_cli.py
```

### Optional dashboard

The main runtime can start the local dashboard when its dependencies and configuration permit. The documented default is loopback at <code>127.0.0.1:8000</code>. Do not expose it to a network without reviewing authentication, transport security and deployment configuration.

---

## Project overview

CyberBlack MAX is a Python desktop assistant designed for voice-first and text-driven interaction with a local computer. The main application uses Google's Gemini Live API for its live model session, while the desktop interface and local action handlers run on the user's machine.

MAX is organized around explicit tool declarations and a shared execution gateway. A model response is not itself a computer action: the runtime resolves a declared tool, applies the relevant policy, invokes its handler, and reports the evidence available from that handler. Unknown tool names fail closed.

This repository is an actively developed software project, not a claim of completed, production-certified autonomous computer control. The presence of a module, tool declaration or adapter is not proof that its external service or real desktop workflow is available. The integration status below separates code wiring, mock-based tests and live-provider verification.

### Current direction

- Keep the active runtime focused on real tools rather than a large catalogue of placeholder agents.
- Preserve the existing PyQt application, action and plugin loader contracts, memory, reminders and browser pathways.
- Route supported side effects through an execution gateway with policy, cancellation, audit and verification.
- Prefer evidence-based completion: when a postcondition cannot be established, MAX should not claim that the task is verified.
- Keep experimental and optional integrations identifiable as such.

The former 33-agent runtime and its fallback dispatch were removed during the Version 3 cleanup. MAX's current architecture is tool- and gateway-oriented; it is not a 33-agent swarm.

---

## Features

### Desktop and voice interface

- PyQt6 desktop application with a chat-oriented interface.
- Gemini Live integration path for voice and conversational interaction.
- Text interaction through the desktop application and a separate CLI entry point.
- Optional local FastAPI dashboard.

### Tool execution

- Built-in inline tools and discovered action modules.
- Existing plugin discovery and handler contracts.
- Execution gateway for registered inline, action, plugin and Freefall operations.
- Explicit computer-provider routing with per-resource serialization.
- Cancellation propagation, stale-result suppression and a stop pathway.
- Audit metadata that redacts tool argument values.

### Browser and computer workflows

- Playwright browser automation remains part of the MAX action layer.
- Browser provider selection is explicit; the computer router does not silently fall back to a different provider.
- Legacy native desktop actions remain available where their dependencies and platform support permit.
- Freefall can be connected through its local owner-control endpoint when its separate application/runtime is installed and running.

### Memory and reminders

- File-backed conversational memory with retrieval and persistence handlers.
- Persistent SQLite reminder records, recurrence and reminder lifecycle operations.
- OS wake-up registration is implemented for supported platforms, but actual scheduler delivery still requires platform-specific testing.

### Developer and learning workflows

MAX's prompt and tool architecture are intended to support coding assistance, debugging, software research and step-by-step teaching. The exact computer actions MAX can execute depend on the tools that are registered and configured in the running application. Do not assume that every package under <code>core/</code>, <code>skills/</code> or <code>workers/</code> is active in every runtime path.

---

## Screenshots

The following captures show the current PyQt UI shell rendered offline on 30 December 2026. They are screenshots of the real interface, but no Gemini session was connected; the `STARTING` and `Tool registry connecting` labels are expected in this offline preview.

<div align="center">
  <img src="docs/assets/screenshots/max-desktop-ui.png" alt="Current CyberBlack MAX desktop interface showing the workspace overview and message composer" width="900" />
  <p><em>Current MAX workspace — offline UI preview, 30 December 2026.</em></p>
</div>

<div align="center">
  <img src="docs/assets/screenshots/max-controls-ui.png" alt="Current CyberBlack MAX desktop interface with its controls drawer open" width="900" />
  <p><em>Controls drawer — offline UI preview, 30 December 2026.</em></p>
</div>

---

## Architecture

### Runtime flow

```mermaid
flowchart TD
    U[Voice or text input] --> M[main.py / live session]
    M --> G[Gemini Live model session]
    G --> T[Declared tool call]
    T --> R[Runtime resolver and TYPE_ONLY guard]
    R --> X[ExecutionGateway]
    X --> I[Inline tools]
    X --> A[Discovered actions and plugins]
    X --> F[Freefall gateway adapter]
    A --> C[Computer provider router]
    F --> V[Verification and result handling]
    I --> V
    C --> V
    V --> O[Tool result and response]
    O --> G
```

### Main runtime components

| Component | Responsibility |
|---|---|
| <code>main.py</code> | Desktop/live-session coordinator, system prompt loading and tool resolution |
| <code>ui.py</code> and <code>ui/</code> | PyQt6 desktop interface and UI components |
| <code>core/prompt.txt</code> | Active system prompt loaded by the main runtime |
| <code>core/live_gateway.py</code> | Adapter layer for existing action/plugin handler contracts |
| <code>core/gateway/</code> and <code>core/policy.py</code> | Execution lifecycle, policy decisions, confirmation, cancellation and audit |
| <code>core/computer/router.py</code> | Explicit provider binding and serialized computer-resource access |
| <code>core/freefall_runtime.py</code> | Direct Freefall local owner-control client and gateway adapter |
| <code>actions/</code> | Discoverable action implementations |
| <code>workers/</code> | Background and persistent worker services |
| <code>memory/</code> | Memory loading, retrieval and persistence |
| <code>dashboard/</code> | Optional local FastAPI dashboard |
| <code>tests/</code> | Focused regression and integration-adapter tests |

### Tool execution lifecycle

1. The user submits a voice or text instruction.
2. The active model may request one of the tools declared to it.
3. MAX resolves the tool name against registered inline tools, discovered actions/plugins or the Freefall capability set.
4. The TYPE_ONLY guard applies when the request is classified as a type-only operation.
5. The execution gateway evaluates the action and applies its policy and confirmation requirements.
6. The selected handler/provider executes the operation.
7. MAX evaluates returned evidence. A handler returning without an exception is not automatically proof that a requested postcondition was achieved.
8. MAX reports the result using the available verification status.

The computer router uses explicit bindings and named resource locks. An unavailable provider does not trigger an implicit switch to another computer backend.

---

## Integrations and verified status

The following reflects the repository audit and the environment inspected on **30 December 2026**. “Registered” or “mock-tested” is deliberately distinguished from “live-tested.”

### LAYA

| Check | Current status |
|---|---|
| LAYA code | Present under <code>core/reflex/</code> |
| Package dependency | Not declared as a MAX project dependency |
| Default mode | Deterministic fallback; neural mode is opt-in with <code>LAYA_ONLINE=1</code> |
| Active use | Reflex priority triage is connected to task records; default decisions use deterministic rules |
| Real model inference | Not verified with actual model weights/resources |
| Browser orchestrator and guardrails | Present as modules but not wired into the active browser/gateway path |
| Live acceptance | Not completed |

The local audit environment reported a user-site LAYA distribution, but that does not establish that a clean MAX installation includes a compatible package or model. Do not describe LAYA as a verified neural decision engine by default. Runtime counters and status are available through the LAYA status pathway; see [Runtime Capability Audit](docs/audit/RUNTIME_CAPABILITY_MATRIX.md).

### Freefall

MAX includes a direct adapter for Freefall's local owner-control service. It does not use an MCP server in this integration.

Nine capabilities are declared:

- <code>freefall_observe</code>
- <code>freefall_run_task</code>
- <code>freefall_task_status</code>
- <code>freefall_tasks</code>
- <code>freefall_act</code>
- <code>freefall_point</code>
- <code>freefall_decide</code>
- <code>freefall_stop</code>
- <code>freefall_set_mode</code>

**Verified boundary from the audit:**

| Check | Current status |
|---|---|
| MAX adapter and gateway routing | Implemented |
| Capability declarations and dispatch | Mock-tested against fake local endpoints |
| Live Freefall discovery on the audited machine | Not available; no local endpoint/runtime was present |
| Live authentication | Not verified |
| Live screen observation or desktop action | Not verified |
| Real postcondition verification | Not verified |

Freefall must be separately installed and running to provide its local owner-control endpoint. The adapter fails closed when endpoint or authentication data is unavailable. MAX currently exposes only its supported <code>dry-run</code> and <code>guide</code> modes; it does not bypass Freefall's own safety or consent checks. Screenshot JPEG bytes are not forwarded to Gemini because the current response does not provide the privacy/freshness evidence MAX requires.

The latest upstream Freefall release checked for this README is [v0.4.0](https://github.com/walidboulanouar/freefall/releases/tag/v0.4.0), published 29 December 2026. Upstream describes Windows and Linux builds as previews. This upstream release status does not establish MAX's live compatibility.

See [Direct Freefall Integration](docs/architecture/FREEFALL_INTEGRATION.md).

### TYPE_ONLY behaviour

When MAX recognizes a type-only request, its deterministic guard is intended to insert the requested text and stop rather than submit, send, search or execute it. The current implementation separates literal text insertion from Enter/Tab key events; terminal multiline TYPE_ONLY input is rejected because pasted lines could execute.

Local tests cover the guard and mocked provider behaviour. **A real desktop/browser session was not used for the audit**, so actual OS focus and text-rendering behaviour still need live acceptance testing.

### Reminders

Reminders are stored in <code>~/.MAX/reminders.db</code> using SQLite. The reminder worker manages reminder state, recurrence and recovery from interrupted delivery. User-scoped OS wake-up tasks are registered for Windows, macOS and Linux.

The record and service logic have automated test coverage. Actual OS scheduler registration, notification delivery and live voice delivery have not been verified on every platform. See [Reminder Storage and Delivery](docs/architecture/REMINDERS.md).

---

## Safety and execution model

MAX uses deterministic policy and gateway controls. The current execution documentation describes the following operating model:

| Risk category | Behaviour |
|---|---|
| Low | Normally auto-executed |
| Routine medium | Auto-executed in the default full-access mode; routine confirmations can be restored |
| High | Requires HUD confirmation |
| Critical | Requires stronger confirmation for trusted callers; rejected for semi-trusted/untrusted callers |
| Prohibited | Rejected |

Set <code>MAX_FULL_ACCESS=0</code> before launching MAX to restore routine confirmations. This setting does not bypass high/critical policy, prohibited actions, operating-system permissions or Freefall's own safeguards.

Additional protections include:

- Unknown tool names fail closed.
- Gateway audit events redact argument values.
- Missing postcondition evidence is reported as <code>UNKNOWN</code>, not success.
- Cancellation tokens are checked around registered handler execution.
- The Stop pathway propagates cancellation to active handlers and Freefall where supported.
- Computer operations sharing a resource are serialized by the provider router.

**Important:** These controls are not proof that every side-effect pathway has completed a security review. Before using MAX with credentials, payments, personal records or sensitive website forms, review the exact tool path and confirmation behaviour. Never put secrets in source files, screenshots, issues or commits.

---

## Installation

### Requirements

- Python **3.11 or newer**.
- A supported desktop OS and its native permissions/dependencies for the actions you intend to use.
- A Gemini API key for the live Gemini session.
- Microphone and audio output for voice interaction.
- Playwright browser binaries for browser actions that use Playwright.

MAX's full platform readiness has not been established. Windows is the environment used for the latest source/test audit; Linux and macOS require their own acceptance testing. Refer to [Platform Support](docs/platform-support.md).

### 1. Clone the repository

```bash
git clone https://github.com/ANONYMOUSworld112/MAX-AGENT.git
cd MAX-AGENT
```

### 2. One-command setup (recommended)

```bash
python setup.py
```

On Windows, use `py -3.11 setup.py` if your default `python` command is older than 3.11 (or `python3.11 setup.py` on Linux/macOS). This single command creates `.venv` if you are not already inside a virtual environment, upgrades `pip`, installs `requirements.txt`, downloads Playwright's `chromium` and `firefox` browsers, verifies core imports, and creates `config/api_keys.json` and `.env` from their templates if missing.

Some native desktop actions require additional OS packages, permissions or runtime applications. Installing Python packages alone does not enable every platform-specific capability.

### 3. Manual setup (alternative)

If you prefer to create and populate the environment manually instead of running `python setup.py`:

**Windows PowerShell**

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m playwright install chromium firefox
```

**Linux / macOS**

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m playwright install chromium firefox
```

### 4. Prepare the API configuration

`python setup.py` creates `config/api_keys.json` automatically if it does not exist. For manual setups, copy the safe example configuration:

**Windows PowerShell**

```powershell
Copy-Item config/api_keys.example.json config/api_keys.json
```

**Linux / macOS**

```bash
cp config/api_keys.example.json config/api_keys.json
```

Add your Gemini API key using the key name expected by the example file. The live application reads <code>config/api_keys.json</code>. This file is intended for local credentials and must remain untracked.

---

## Configuration

| Setting or file | Purpose |
|---|---|
| <code>config/api_keys.json</code> | Local API key configuration; do not commit |
| <code>config/api_keys.example.json</code> | Safe configuration template |
| <code>core/prompt.txt</code> | Active MAX system prompt |
| <code>MAX_FULL_ACCESS</code> | Set to <code>0</code> to restore routine confirmations |
| <code>LAYA_ONLINE</code> | Set to <code>1</code> only when the compatible LAYA package and resources have been installed and validated |
| <code>FREEFALL_PORT</code> | Optional Freefall local-control port override; default is <code>8765</code> |
| <code>FREEFALL_CTL_TIMEOUT</code> | Optional Freefall local-control timeout override |

Do not copy real API keys, Freefall control tokens or other credentials into documentation or version control.

### Optional Freefall setup

Freefall is a separate upstream application/runtime. Install it using the [official Freefall releases](https://github.com/walidboulanouar/freefall), start its application/brain, and confirm its owner-only local endpoint is available before trying MAX's Freefall tools. Keep Freefall's native authentication, consent and safety controls enabled.

MAX does not bundle Freefall or install it as part of the default MAX dependency set.

---

## Tests and development

Run the repository test suite from the project root inside `.venv` (or activate `.venv` first):

```bash
python -m pytest -q
```

Run a syntax compilation check:

```bash
python -m compileall -q main.py core actions dashboard ui.py tests
```

The current test tree includes focused tests for:

- Gateway safety and live gateway routing.
- TYPE_ONLY behaviour for browser, computer-control and tool-dispatch paths.
- Computer provider selection.
- Freefall adapter transport and dispatch using fake local endpoints.
- LAYA engine parsing and fallback behaviour.
- Reminder actions, persistence and worker lifecycle.
- Cancellation and task state recovery.
- Action verification.

Tests that use mocked providers validate the MAX adapter logic; they do not prove that a live Gemini session, browser, physical desktop, Freefall service or OS scheduler works. The GitHub Actions workflow currently validates source/wheel package builds; do not assume it runs the full local test suite.

For a deeper account of what was inspected, read the [Runtime Capability Audit](docs/audit/RUNTIME_CAPABILITY_MATRIX.md) and [Final Implementation Report](docs/audit/FINAL_REPORT.md).

---

## Repository structure

```text
MAX-AGENT/
├── main.py
├── friday_cli.py
├── ui.py
├── ui/
├── actions/
├── core/
│   ├── computer/
│   ├── gateway/
│   ├── reflex/
│   ├── verification/
│   ├── live_gateway.py
│   ├── freefall_runtime.py
│   └── prompt.txt
├── dashboard/
├── memory/
├── workers/
├── skills/
├── tools/
├── vjit/
├── config/
├── tests/
├── docs/
│   ├── architecture/
│   ├── audit/
│   ├── evidence/
│   ├── migration/
│   ├── performance/
│   ├── security/
│   └── testing/
├── requirements.txt
├── setup.py
└── pyproject.toml
```

---

## Known limitations

The following are explicit project boundaries in the latest audit:

1. **Not production-certified:** full install, upgrade, rollback, audio, browser, UI and native desktop acceptance still needs to be completed per platform.
2. **Gemini Live not live-tested in the audit:** the prompt-loading and tool wiring were inspected, but no real Gemini Live session was started.
3. **Freefall is not live-verified:** the MAX adapter is tested with fake endpoints, but the Freefall service was not available on the audited machine.
4. **LAYA neural inference is unverified:** deterministic fallback is active by default; real model resources and inference were not validated.
5. **Screenshot-to-model delivery is withheld:** Freefall JPEG observations are not passed into Gemini until freshness and privacy metadata can be verified.
6. **Platform readiness varies:** Windows was the audit environment; macOS/Linux MAX desktop acceptance remains incomplete.
7. **Some modules are not active integrations:** the LAYA browser orchestrator and guardrails module are not wired into the current active browser/gateway path.
8. **External side effects need their own proof:** an exception-free handler result is not enough to confirm that a message, form submission or other external change succeeded.

The project audit documents additional gaps and evidence in [docs/audit/](docs/audit/).

---

## Documentation

| Document | Description |
|---|---|
| [Architecture Overview](docs/architecture/OVERVIEW.md) | Current runtime structure |
| [Execution Pipeline](docs/architecture/EXECUTION_PIPELINE.md) | Tool routing, cancellation and verification |
| [Freefall Integration](docs/architecture/FREEFALL_INTEGRATION.md) | Direct local control API and limitations |
| [Reminder Architecture](docs/architecture/REMINDERS.md) | Persistent storage and delivery |
| [Runtime Capability Audit](docs/audit/RUNTIME_CAPABILITY_MATRIX.md) | LAYA, Freefall and live-path evidence |
| [Final Implementation Report](docs/audit/FINAL_REPORT.md) | Cleanup history, tests and remaining work |
| [Platform Support](docs/platform-support.md) | OS-specific readiness |
| [Security Threat Model](docs/security/THREAT_MODEL.md) | Security assumptions and threat boundaries |
| [Test Strategy](docs/testing/TEST_STRATEGY.md) | Testing approach |
| [Changelog](CHANGELOG.md) | Project changes |

---

## License and third-party software

MAX is licensed under **Creative Commons Attribution-NonCommercial 4.0 International (CC BY-NC 4.0)**. See [LICENSE](LICENSE) for the full terms.

Freefall is a separate upstream project and is MIT licensed. MAX does not bundle or modify its source in this integration. Third-party notices are recorded in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

---

<div align="center">
  <strong>CyberBlack · MAX</strong><br />
  <sub>Build carefully. Verify honestly. Keep improving.</sub>
</div>
