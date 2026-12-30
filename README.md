<!--
  ██████╗██╗   ██╗██████╗ ███████╗██████╗ ██████╗ ██╗      █████╗  ██████╗██╗  ██╗
 ██╔════╝╚██╗ ██╔╝██╔══██╗██╔════╝██╔══██╗██╔══██╗██║     ██╔══██╗██╔════╝██║ ██╔╝
 ██║      ╚████╔╝ ██████╔╝█████╗  ██████╔╝██████╔╝██║     ███████║██║     █████╔╝
 ██║       ╚██╔╝  ██╔══██╗██╔══╝  ██╔══██╗██╔══██╗██║     ██╔══██║██║     ██╔═██╗
 ╚██████╗   ██║   ██████╔╝███████╗██║  ██║██████╔╝███████╗██║  ██║╚██████╗██║  ██╗
  ╚═════╝   ╚═╝   ╚═════╝ ╚══════╝╚═╝  ╚═╝╚═════╝ ╚══════╝╚═╝  ╚═╝ ╚═════╝╚═╝  ╚═╝
-->

<div align="center">

```text
 ██████╗██╗   ██╗██████╗ ███████╗██████╗ ██████╗ ██╗      █████╗  ██████╗██╗  ██╗
██╔════╝╚██╗ ██╔╝██╔══██╗██╔════╝██╔══██╗██╔══██╗██║     ██╔══██╗██╔════╝██║ ██╔╝
██║      ╚████╔╝ ██████╔╝█████╗  ██████╔╝██████╔╝██║     ███████║██║     █████╔╝
██║       ╚██╔╝  ██╔══██╗██╔══╝  ██╔══██╗██╔══██╗██║     ██╔══██║██║     ██╔═██╗
╚██████╗   ██║   ██████╔╝███████╗██║  ██║██████╔╝███████╗██║  ██║╚██████╗██║  ██╗
 ╚═════╝   ╚═╝   ╚═════╝ ╚══════╝╚═╝  ╚═╝╚═════╝ ╚══════╝╚═╝  ╚═╝ ╚═════╝╚═╝  ╚═╝
```

**Voice-enabled desktop assistant with tool integrations**

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Gemini Live](https://img.shields.io/badge/Gemini-Live%20API-4285F4?style=flat-square&logo=google&logoColor=white)](https://ai.google.dev/)
[![PyQt](https://img.shields.io/badge/UI-PyQt-41CD52?style=flat-square&logo=qt&logoColor=white)](https://riverbankcomputing.com/software/pyqt/)
[![Platform](https://img.shields.io/badge/platform-coverage%20unverified-lightgrey?style=flat-square)](docs/platform-support.md)
[![License](https://img.shields.io/badge/license-CC--BY--NC%204.0-blue?style=flat-square)](LICENSE)

</div>

---

## Meet MAX — Your Desktop Assistant

> **MAX** *(Multi-Agent eXecution)* is the intelligent runtime that powers CyberBlack's autonomous desktop experience. Built on Google's **Gemini Live API**, MAX listens, understands, and acts — turning natural voice and text commands into real computer actions without writing a single line of code.

MAX combines a PyQt desktop interface, a Gemini Live voice session, discovered actions and plugins, direct Freefall desktop control, and an optional local dashboard. The voice model uses Google's hosted API; the desktop interface and most local tools run on the user's machine.

MAX routes declared tool calls through its live resolver and execution gateway. Complete desktop, calendar, email, and cross-platform acceptance has not been demonstrated in this checkout.

<div align="center">

| ⚡ Voice Interface | 🤖 Tool Integrations | 🔒 Gateway Controls | 🖥️ Desktop App |
|:---:|:---:|:---:|:---:|
| Gemini Live API path | Registered tools | Partial gateway controls | Platform coverage unverified |

</div>

---

## Quick Start

### Prerequisites

- Python **3.11** or newer
- A working **microphone and audio output** for the live voice interface
- **Windows** is the primary desktop target. Setup code includes platform-specific handling for Windows, macOS, and Linux; individual desktop capabilities vary by platform.

### 1 · Clone and set up

```powershell
git clone https://github.com/ANONYMOUSworld112/MAX-AGENT.git
cd MAX-AGENT
```

### 2 · Setup MAX
```
python setup.py
```

### 3 · Launch MAX

```powershell
python main.py
```

On first launch, the desktop UI prompts for your **Gemini API key** and OS selection. The key is written to `config/api_keys.json` (Git-ignored). **Never commit or share that file.**

---

## Table of Contents

1. [Meet MAX](#meet-max--your-desktop-assistant)
2. [Quick Start](#quick-start)
3. [Executive Overview](#executive-overview)
4. [Complete System Architecture](#complete-system-architecture)
   - [Live Application Flow](#live-application-flow)
   - [Tool Resolution](#tool-resolution)
   - [Core Runtime Modules](#core-runtime-modules)
   - [Perception and Verification](#perception-and-verification)
   - [User Interface and Dashboard](#user-interface-and-dashboard)
5. [VJIT · CodeArena](#vjit--codearena)
6. [Safety and Configuration](#safety-and-configuration)
7. [Dependencies and Validation](#dependencies-and-validation)
8. [Repository Map](#repository-map)

---

## Executive Overview

CyberBlack MAX is a Python desktop assistant for voice interaction and computer-based tasks. The current project combines a PyQt interface, a Gemini Live session, dynamically discovered actions and plugins, direct Freefall desktop control, and an optional local dashboard. The repository also contains modular systems for memory, perception, verification, and tool execution; not every module is used by every entry point.

The primary entry point is `main.py`. It creates the desktop UI, starts a Gemini Live session, registers built-in tools, and routes declared tools to gateway-backed inline handlers, discovered actions, plugins, or Freefall's local owner-control endpoint. Unknown tool names fail closed. The application can also start the local dashboard when its dependencies are available.

`ui.py` contains the PyQt interface and can be launched directly. Other top-level and package modules provide additional components for command handling, scheduling, safety, browser control, memory, and development workflows. Their presence in the repository does not imply that each component is active in the live voice path.

**Version 3 cleanup (2026-12-23):** Removed the 33-agent runtime, its tool declarations, direct dispatch, fallback routing, and dashboard endpoint. Unknown tool names now fail closed. Built-in inline tools, discovered action/plugin handlers, and direct Freefall control calls use MAX's execution gateway. There is no MCP layer. Freefall's Windows client is a separate upstream preview runtime and is not bundled here. No platform has passed MAX's full desktop acceptance suite. See the [Freefall integration](docs/architecture/FREEFALL_INTEGRATION.md), [execution pipeline](docs/architecture/EXECUTION_PIPELINE.md), and [platform evidence](docs/platform-support.md).

**Execution permissions:** Routine low- and medium-risk actions run without repeated confirmation by default. Set `MAX_FULL_ACCESS=0` before launch to restore routine confirmations. High-risk and critical actions remain gated, explicitly prohibited actions remain blocked, and Freefall still applies its own runtime safety rules.

Reminder persistence and its current delivery boundary are documented in [docs/architecture/REMINDERS.md](docs/architecture/REMINDERS.md). Reminders survive MAX restarts; the live MAX session must currently be running at delivery time.

---

## Complete System Architecture

### Live Application Flow

```mermaid
flowchart TD
    User[Voice or UI input] --> UI[PyQt interface in ui.py]
    UI --> Main[Live session coordinator in main.py]
    Main --> Gemini[Gemini Live session]
    Gemini --> Calls[Function/tool calls]
    Calls --> Gateway[Execution gateway]
    Gateway --> Inline[Built-in inline tools]
    Gateway --> Actions[Discovered actions and plugins]
    Gateway --> F[Direct Freefall control client]
    Main --> Dashboard[Optional local FastAPI dashboard]
```

`main.py` builds tool declarations from inline tools, `actions/*.py` modules, plugins, and direct Freefall capabilities. Freefall uses its owner-only local control API; MAX does not start or use an MCP server. The action loader expects modules to provide a `TOOL` declaration. The plugin loader scans the `plugins/` directory. The current working tree has no plugin package files, so plugin discovery has no bundled plugin implementation to load by default.

### Tool Resolution

`main.py` resolves calls only against declared inline tools, discovered actions/plugins, and the built-in Freefall tool set. Unknown names return an error; they do not trigger secondary agent dispatch or arbitrary fallback routing.

### Core Runtime Modules

The `core/` package contains several related subsystems:

| Module / Package | Purpose |
|---|---|
| `action_loader.py` | Discovers and dispatches action modules that expose `TOOL` metadata |
| `plugin_loader.py` | Discovers plugin modules and provides their tool declarations |
| `contracts.py`, `events.py`, `hooks.py` | Shared request, result, event, and hook types |
| `reflex/` | Triage, LAYA reasoning, and guardrail classes |
| `max_infra/` | Task lifecycle, queue, state database, locks, snapshots, vault, circuit breaker, watchdog, and data-boundary modules |
| `memory/` | Context heap and token-budget utilities |
| `perception/` | Screen capture, accessibility, browser DOM, text detection, UI detection |
| `verification/` | File, process, window, UI element, text, URL, and state-change checks |
| `providers/`, `llm/`, `llm_client.py` | Model provider and client code |
| `coding/`, `adapters/`, `scheduler.py`, `tool_registry.py` | Development, platform, scheduling, and modular-tool components |

These modules have their own APIs. The live `main.py` flow directly uses selected components, including the reflex router and task queue; it does not route every action through every core module.

### Perception and Verification

`core/perception/` contains screen capture, accessibility, browser DOM, text detection, UI detection, and state-building modules. `core/verification/` contains checks for files, processes, windows, UI elements, text, URLs, and state changes. These are repository components; this README does not claim that every action is verified at every level.

### User Interface and Dashboard

- `ui.py` contains the PyQt desktop interface; `ui/components/` contains task-list and task-progress widgets.
- `dashboard/server.py` defines an optional FastAPI server with HTTP and WebSocket routes. `main.py` attempts to start it and disables it if startup fails.
- The dashboard defaults to loopback host `127.0.0.1` on port `8000`. Its pages are `dashboard/static/login.html` and `dashboard/static/app.html`.
- Dashboard requirements include FastAPI, Uvicorn, and cryptography. Upload support depends on `python-multipart`.

> **⚠️ Warning:** Review the server configuration before changing the default host or exposing the dashboard to a network. This README does not claim that the dashboard uses TLS.

---

## VJIT · CodeArena

VJIT is CyberBlack's **live code-typing integration** — a dedicated arena where MAX can write and physically type code directly into any active editor or IDE window on your desktop, character by character, as if a developer were sitting at the keyboard.

### What VJIT Does

When you describe a coding problem, MAX will:

1. **Understand** the problem, constraints, and input/output format from the conversation or whatever is visible on screen.
2. **Generate** a complete solution — initially focused on Java, with the correct class structure and entry point for the target environment.
3. **Locate** the active editor window and confirm the caret is at the correct insertion point before touching anything.
4. **Type** the solution using `computer_control → action: type`, sending real keyboard events into the focused editor — preserving all existing content.
5. **Report** when typing is complete without claiming the code was compiled or tested unless you explicitly asked for that.

> **MAX never clears your editor, changes windows, saves files, runs code, or touches the clipboard unless you ask it to.**

### Skill Definition

The behaviour is declared in [`skills/vjit/SKILL.md`](skills/vjit/SKILL.md) and its keyboard rules in [`skills/vjit/KEYSTROKES.md`](skills/vjit/KEYSTROKES.md). Configuration lives in [`vjit/config.example.yaml`](vjit/config.example.yaml) — the integration is **disabled by default** and does not connect to any external service until explicitly configured.

### Activating VJIT

```text
# In conversation with MAX:
"Solve this Java problem and type the solution into my editor."
"Write a binary search in Java and type it for me."
"I need a solution for this LeetCode problem — type it into VSCode."
```

Ensure your editor is **focused** and the **caret is placed** at the insertion point before asking MAX to type.

---

## Safety and Configuration

### Safety-Related Components

The repository includes safety-related code in:

| File / Package | Behaviour |
|---|---|
| `core/reflex/guardrails.py` | Guardrail enforcement |
| `core/policy.py` | Policy definitions |
| `core/confirm.py` | Confirmation prompts |
| `core/max_infra/kill_switch.py` | Emergency halt |
| `core/max_infra/snapshot.py` | State snapshots |
| `core/max_infra/data_boundary.py` | Data-boundary enforcement |

These implement separate guardrail, confirmation, snapshot, credential, and input-control behaviours. Their presence should not be read as a guarantee that every operation passes through a single enforcement path.

### Configuration and Credentials

| File | Purpose |
|---|---|
| `config/config.yaml` | Structured application defaults |
| `config/api_keys.example.json` | Safe example — commit this, not the real one |
| `config/api_keys.json` | Live keys written by setup UI — **Git-ignored** |
| `vjit/config.example.yaml` | Disabled by default; no VJIT service integration |

`core.config_loader` supports `.env`, environment values, and legacy JSON. `memory/config_manager.py` includes OS credential-store support, but the live `main.py` key-loading path is a separate direct JSON read.

> **🔴 Caution:** Keep API keys, tokens, user memory, and private institutional data out of Git. Do not paste secrets into issues or documentation.

---

## Dependencies and Validation

`requirements.txt` lists the runtime packages, including PyQt and audio dependencies, `google-genai`, browser automation, desktop-control and image libraries, FastAPI/Uvicorn, and platform-specific Windows packages. `pyproject.toml` configures setuptools as the build backend and requires Python **3.11** or newer.

The GitHub Actions workflow in this checkout builds source and wheel distributions. The current tree includes focused gateway and direct Freefall control tests; see [TEST_STRATEGY.md](docs/testing/TEST_STRATEGY.md) and the [latest audit](docs/audit/FINAL_REPORT.md) for check results. Evaluation artifacts under `docs/evidence/` are stored records, not proof of results for the current working tree.

> **ℹ️ Note:** Application startup, real browser tasks, and full desktop acceptance remain unverified.

---

## Repository Map

```text
MAX-AGENT/
├── main.py                 # Live voice application coordinator and entry point
├── ui.py                   # PyQt desktop interface
├── setup.py                # Environment setup and setuptools packaging
├── pyproject.toml          # Build-system and package metadata
├── requirements.txt        # Runtime dependency list
├── actions/                # Built-in action handlers
├── config/                 # Shared defaults and safe configuration examples
├── core/                   # Shared runtime and infrastructure modules
├── dashboard/              # Optional local FastAPI dashboard
├── docs/evidence/          # Stored evaluation artifacts
├── core/freefall_runtime.py # Direct Freefall owner-control client and gateway adapter
├── memory/                 # File-backed memory and configuration helpers
├── scripts/                # Setup, demo, hardware, and report scripts
├── skills/                 # Declarative skills, including VJIT Java typing
├── tools/                  # Manifest-and-handler tool packages
├── ui/components/          # Reusable UI widgets
├── vjit/                   # VJIT-specific documentation and config template
└── workers/                # Calendar, reminder, and media workers
```

See the component guides in the relevant directories for more detail.

---

<div align="center">

Made by **CyberBlack** &nbsp;·&nbsp; Powered by **CyberBlack**

</div>
