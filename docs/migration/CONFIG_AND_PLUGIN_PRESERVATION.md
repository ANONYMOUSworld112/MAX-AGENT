# Configuration and Plugin Preservation

## Baseline evidence

- `config/api_keys.json` was absent at baseline. The credential example remains unchanged.
- `plugins/` was absent at baseline. MAX's plugin loader creates an empty directory during app initialization, but no installed plugin modules were available to inventory or test.
- `config/mcp_servers.yaml` was the tracked empty MCP server mapping. It has not been edited.
- `memory/long_term.json` was tracked and byte-identical to `memory/long_term.example.json`. Both were backed up before implementation changes.
- `config/config.yaml` was backed up before implementation changes.
- Verified backup directory: `memory/backups/pre-freefall-20261222-232227/`. Source and copy SHA-256 hashes matched for both files.
- The untracked user-supplied prompt file was left in place.

## Changes made

The action and plugin loaders remain the source of model declarations and runtime callbacks. The new adapter registers legacy action/plugin handlers with `ExecutionGateway`; it does not rename plugin identities, change enable flags, mutate namespaces, write plugin config, or edit plugin modules. No live plugin settings existed to compare before/after.

No files in `config/`, `memory/`, or `plugins/` were changed by the implementation. This does not prove compatibility with external user plugins or absent local configuration; a test fixture suite is still required before claiming it.

## Remaining preservation tests

On a checkout with real plugin fixtures and local configuration, compare plugin names, enabled state, namespace keys, settings values, callback signatures, and rendered forms before/after. Keep secret values out of test output; compare a keyed digest or structural equality in memory and report only pass/fail counts.
