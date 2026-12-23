# MCP client

`mcp/client.py` implements a client and manager for configured Model Context Protocol servers. The client code supports `stdio`, `http`, and `sse` transports, expands `${ENV_NAME}` references in configured values, and exposes server tools with their input schemas and permission tiers.

Server definitions are read from `config/mcp_servers.yaml`. `main.py` discovers enabled MCP tools while assembling the Gemini Live tool list, then routes them through `core.mcp_gateway.MCPGatewayAdapter` and `core.gateway.ExecutionGateway`. Freefall v0.3.0 is configured by default as the `freefall mcp` stdio server with explicit per-tool risk tiers. The separately installed Freefall Python CLI must be on `PATH` or the config's `command` must be changed to its full path. When unavailable, MAX continues without exposing Freefall tools. See [Freefall integration](../docs/architecture/FREEFALL_INTEGRATION.md) for installation and limits.
