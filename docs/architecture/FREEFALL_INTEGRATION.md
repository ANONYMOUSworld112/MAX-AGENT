# Direct Freefall Integration

MAX now calls Freefall's owner-only local control service directly through [core/freefall_runtime.py](../../core/freefall_runtime.py). It does not use MCP, start an MCP server, or launch the Freefall CLI for each request.

## Runtime path

MAX declares Freefall's observe, task, act, point, decide, stop, and mode operations as native Gemini tools. `FreefallGatewayAdapter` routes every operation through `ExecutionGateway`. Routine low- and medium-risk actions run autonomously by default. Set `MAX_FULL_ACCESS=0` to restore routine confirmations; high-risk and critical actions still require approval. Freefall continues to apply its own mode, consent, command validation, and desktop safety checks.

The direct client uses Freefall's local control endpoint:

- Windows: reads `~/.freefall/control-<port>.json`, connects only to `127.0.0.1`, and sends the owner token with the request.
- macOS/Linux: reads `~/.freefall/control-<port>.token` and sends it with each request over the local Unix control socket.
- The default port is `8765`; `FREEFALL_PORT` and `FREEFALL_CTL_TIMEOUT` may override it.
- If the owner endpoint or token is missing, malformed, unauthorized, or unreachable, the capability fails closed. MAX does not fall back to PyAutoGUI or another desktop backend for these Freefall operations.

MAX exposes nine operations: `freefall_observe`, `freefall_run_task`, `freefall_task_status`, `freefall_tasks`, `freefall_act`, `freefall_point`, `freefall_decide`, `freefall_stop`, and `freefall_set_mode`. Its current mode schema only exposes `dry-run` and `guide`; background and drive are rejected because MAX cannot verify the running client target app and consent through this protocol. Completion stays `UNKNOWN` unless MAX receives explicit postcondition evidence.

## Runtime requirement

Freefall must be installed and its app/brain must be running so the owner-only control endpoint exists. MAX uses the supported local owner-control API instead of an MCP server. The official v0.4.0 release is the latest release checked on 2026-12-30 and describes Windows and Linux as previews. This Windows environment has no Freefall control endpoint or `freefall` command, so live discovery, authentication, capture, and desktop actions have not been verified here. The direct connection is unit-tested against fake local endpoints.

The upstream Windows runtime owns capture, input injection, mode controls, cancellation, and safety. MAX does not replace those backends with its legacy PyAutoGUI path.

## Known integration boundary

Freefall's observe response contains a JPEG, but the owner-control result does not report a capture timestamp or a privacy-mask/exclusion state. The pinned server refuses observe while it knows frames are being held, but MAX cannot independently validate the underlying privacy and freshness contract. MAX omits JPEG bytes from plain-text tool output and does not forward the frame to Gemini yet. Native image delivery remains blocked until frame privacy and freshness can be established and tested; text-only state and sequence data remain available meanwhile.

## Upstream references

- [Official Freefall releases](https://github.com/walidboulanouar/freefall/releases)
- [Owner-only local control implementation](https://github.com/walidboulanouar/freefall/blob/v0.4.0/src/freefall/server/__init__.py)
- [Windows capture client](https://github.com/walidboulanouar/freefall/tree/v0.4.0/clients/windows)
- [Typed Freefall brain protocol](https://github.com/walidboulanouar/freefall/blob/v0.4.0/clients/protocol/src/brain.rs)

MAX does not bundle or modify Freefall source. Freefall is MIT licensed; MAX retains its existing CC BY-NC 4.0 license.
