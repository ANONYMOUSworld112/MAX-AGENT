# Configuration and Plugin Preservation

## Baseline evidence

- `config/api_keys.json` was absent at baseline. The credential example remains unchanged.
- `plugins/` was absent at baseline. MAX's plugin loader creates an empty directory during app initialization, but no installed plugin modules were available to inventory or test.
- The obsolete `config/mcp_servers.yaml` file was removed when Freefall moved to MAX's direct owner-control client; no credential or plugin settings were stored there.
- `memory/long_term.json` was tracked and byte-identical to `memory/long_term.example.json`. Both were backed up before implementation changes.
- `config/config.yaml` was backed up before implementation changes.
- Verified backup directory: `memory/backups/pre-freefall-20261222-232227/`. Source and copy SHA-256 hashes matched for both files.
- The untracked user-supplied prompt file was left in place.

## Changes made

The action and plugin loaders remain the source of model declarations and runtime callbacks. The new adapter registers legacy action/plugin handlers with `ExecutionGateway`; it does not rename plugin identities, change enable flags, mutate namespaces, write plugin config, or edit plugin modules. No live plugin settings existed to compare before/after.

The implementation does not change API-key config or plugin settings. It removes only the obsolete Freefall MCP server map. This does not prove compatibility with external user plugins or absent local configuration; a test fixture suite is still required before claiming it.

## Remaining preservation tests

On a checkout with real plugin fixtures and local configuration, compare plugin names, enabled state, namespace keys, settings values, callback signatures, and rendered forms before/after. Keep secret values out of test output; compare a keyed digest or structural equality in memory and report only pass/fail counts.
