# Changelog

## Unreleased

- Configured Freefall v0.3.0's stdio MCP server by default, with explicit tool risk tiers and a MAX gateway approval path. The separately installed Freefall CLI/client and live desktop session are still required.
- Routed discovered MAX action and plugin calls through the execution gateway while preserving their existing loader interfaces.
- Routed built-in inline tool dispatch through the gateway.
- Removed the 33-agent runtime package, tool catalogue, direct dispatch, fallback router, dashboard endpoint, and stale prompt instructions. Unknown tools fail closed.
- Redacted gateway audit parameters and changed verification without postcondition evidence to `UNKNOWN`.
- Added a source-based baseline audit, an agent capability migration map, and initial Freefall, security, platform, and test documentation.
- Added seven regression tests for gateway redaction, verification status, policy approval, MCP declarations, and action/plugin routing.
- Documented the upstream Windows MCP install path, dry-run/consent boundaries, preview status, native image-response limitation, and unverified live client behavior.
- Freefall itself is not bundled or installed by MAX. Its live Windows MCP session and desktop control remain unverified in this environment.
- Included `THIRD_PARTY_NOTICES.md` in wheel and source-distribution builds.
