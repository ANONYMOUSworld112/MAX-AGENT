# MAX Runtime Threat Model

**Scope:** Current MAX Live runtime and direct Freefall control integration.

**Status:** Initial source-based model; not a production security assessment.

## Assets

- User files, configuration, plugin settings, memory, and local databases.
- Gemini and third-party API credentials.
- Browser sessions, desktop input, microphone, camera, and screen contents.
- Messages, purchases, form submissions, installs, process control, and system settings.
- Integrity of task status, verification evidence, and audit history.

## Trust boundaries

| Source or component | Trust | Current treatment |
|---|---|---|
| Local UI user input | Trusted for intent, subject to approval policy | Existing UI/HUD and confirmation banner |
| Microphone/voice | Semi-trusted | Gateway calls use `ChannelTrust.SEMI_TRUSTED` |
| Gemini tool arguments | Model-generated | Inline, action, plugin, and direct Freefall calls enter the gateway; unknown names fail closed |
| Web pages and screen text | Untrusted content | Taint and prompt defenses exist in supporting modules but are not proven across the active path |
| Plugins | Untrusted extension code | Plugin/action handlers use the gateway; plugin source itself remains arbitrary local code |
| Freefall owner-control endpoint | Local service authenticated by Freefall owner token | MAX uses loopback TCP plus the owner token on Windows, or a Unix socket on macOS/Linux |

## Abuse cases and current controls

| Abuse case | Control | Gap |
|---|---|---|
| Model forges a user's approval | MAX creates and consumes one-time gateway request IDs; model arguments cannot mark a request confirmed | Qt confirmation and expiry behavior need interactive tests |
| Model connects to an untrusted Freefall endpoint | Windows client only connects to loopback and requires the 64-hex owner token; non-Windows uses the local Unix socket | Endpoint-file ACL and stale endpoint handling need live Windows validation |
| Secret values enter audit records | Recursive sanitizer runs before gateway audit storage | Legacy logs still need complete redaction review |
| Tool result is mistaken for task success | Missing postcondition evidence becomes UNKNOWN; file mutations and Playwright navigation use action-bound state checks | External delivery and most native desktop handlers lack independent postcondition evidence |
| Prompt injection asks MAX to send, delete, or modify | High-risk actions require approval even in default autonomous mode; unknown tools fail closed | Taint integration and prompt-injection tests are incomplete; this remains an application-level trust boundary |
| Desktop control continues after interruption | Gateway cancellation generation suppresses stale results; emergency hotkey disarms new gateway actions; common held keys and mouse buttons are released; cooperative browser, file search, and desktop-organize handlers check cancellation | A running non-cooperative handler or OS/provider call may continue its side effect. Immediate process termination is not guaranteed. Freefall and user-takeover behavior still need real-host validation |
| Freefall frame reveals private content or is stale | MAX removes JPEG/image blobs from the text tool response and does not forward them as native image content | The pinned Freefall observe response does not give MAX enough verifiable frame-freshness and privacy metadata to safely forward the image. Native image delivery is disabled pending a protocol contract |
| Plugin settings are reset during migration | Existing config store and plugin loader are retained | No installed plugins/settings were available for comparison |

## Required next controls

1. Test direct Freefall protocol behavior against a live Windows runtime.
2. Add a Freefall frame privacy and freshness contract before enabling native JPEG delivery to Gemini.
3. Test cancellation, key/mouse release, shutdown cleanup, and user takeover on a real Windows host. The existing `GetLastInputInfo` monitor cannot be treated as physical-input-only because automation-generated input can update system last-input state.
4. Add prompt-injection fixtures for web, screen, and plugin content.
5. Scan repository history and remaining logging paths without exposing detected values.

## Licensing and distribution

MAX is CC BY-NC 4.0. Freefall is MIT and is not bundled in this checkout. Any commercial MAX distribution requires separate review of MAX's existing license.
