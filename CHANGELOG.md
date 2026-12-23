# Changelog

## Unreleased

- Replaced the Freefall MCP setup with a direct client for Freefall's local owner-only control endpoint. MAX does not use an MCP server or MCP package.
- Exposed Freefall desktop observe, task, action, mode, and stop capabilities through MAX's execution gateway.
- Added fake-endpoint tests for Windows owner-token transport, fail-closed endpoint handling, and gateway dispatch.
- Routed MAX action and plugin calls through the execution gateway while preserving loader interfaces.
- Routed built-in inline tool dispatch through the gateway.
- Removed the 33-agent runtime, tool catalogue, direct dispatch, fallback router, dashboard endpoint, and stale prompt instructions.
- Redacted gateway audit parameters and changed verification without postcondition evidence to `UNKNOWN`.
- Added source-based audits, migration notes, security/platform/test documentation, and startup measurements.
- Freefall still needs to be installed and running to provide its local control endpoint. The Windows client is preview upstream; no live Freefall desktop run was tested here.
- Included third-party notices in wheel and source-distribution builds.
