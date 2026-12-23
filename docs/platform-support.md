# Platform Support

**Evidence date:** 2026-12-22

| Platform | MAX source/build evidence | Freefall upstream status | MAX readiness |
|---|---|---|---|
| Windows 10/11, x64 | Source checkout and Python import/test checks run on Windows 10 build 26300 x64. No MAX UI, installer, audio, browser, accessibility, or real desktop smoke test has run. | Upstream v0.3.0 labels its Windows MSI as preview and unsigned. | Development environment only; desktop readiness unverified. |
| Linux | No Linux environment or MAX CI job was used in this audit. | Upstream v0.3.0 labels Linux as preview. | Unverified. |
| macOS | No macOS environment or MAX CI job was used in this audit. | Upstream describes macOS 14+ Apple silicon as established; Intel is unsupported. | Unverified for MAX. |

Playwright's Python library documents Windows, Linux, and macOS support, but that does not establish MAX's overall platform support. Browser backend support must be tested separately from native desktop control, audio, packaging, and UI behavior.

No platform is described as production-ready until MAX's own install, upgrade, rollback, audio, browser, gateway, and desktop acceptance tests pass on that platform.
