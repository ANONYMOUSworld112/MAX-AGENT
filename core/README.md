# Core runtime

`core/` holds shared runtime infrastructure used by the desktop assistant, actions, and supporting modules.

## Key modules

- `action_loader.py` discovers action modules that export `TOOL` declarations.
- `plugin_loader.py` discovers plugin modules; `tool_registry.py` loads manifest-and-handler packages under `tools/`.
- `contracts.py`, `events.py`, and `hooks.py` define shared data structures and event hooks.
- `config_loader.py` loads structured settings, environment values, and legacy JSON credentials.
- `llm/`, `llm_client.py`, and `providers/` contain model clients, provider abstractions, and routing support.
- `task_graph.py` and `scheduler.py` provide task planning and scheduling components. These are not all connected to the live voice path.
- `max_infra/` contains state, lifecycle, lock, snapshot, vault, and recovery-related modules.
- `adapters/`, `perception/`, `verification/`, and `reflex/` provide platform adapters and supporting UI state, verification, and intent modules.
- `coding/`, `memory/`, `audio/`, and `security/` contain focused subsystems.

The presence of a module does not mean it is used by every entry point. `main.py` uses action and plugin registries, inline tools, and the direct Freefall control adapter to assemble its live tools.
