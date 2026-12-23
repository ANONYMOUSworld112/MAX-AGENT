"""Expose configured MCP tools through MAX's execution gateway.

MCP servers are untrusted extension code. Their tools receive namespaced
aliases, and mutating/unknown tools require a UI-owned confirmation before the
MCP client is called. Tool results stay UNKNOWN unless the gateway verifier has
postcondition evidence.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Callable

from core.contracts import ActionRequest, ChannelTrust, RiskLevel
from core.gateway import ConfirmationRequiredError, ExecutionGateway, PolicyRejectionError
from core.security.sanitizer import sanitize_data, sanitize_text

logger = logging.getLogger("max.mcp_gateway")
ConfirmRequest = Callable[[str, str, Callable[[], None]], str]


class MCPGatewayAdapter:
    """Register discovered MCP tools behind the MAX gateway."""

    def __init__(self, manager: Any, gateway: ExecutionGateway,
                 confirm_request: ConfirmRequest | None = None) -> None:
        self.manager = manager
        self.gateway = gateway
        self.confirm_request = confirm_request
        self._tools: dict[str, Any] = {}

    def has(self, alias: str) -> bool:
        return alias in self._tools

    @property
    def count(self) -> int:
        return sum(1 for tool in self._tools.values() if str(tool.permission_tier).upper() != "T3")

    def refresh(self) -> list[dict[str, Any]]:
        """Refresh namespaced model declarations and gateway handlers."""
        declarations: list[dict[str, Any]] = []
        bindings: dict[str, Any] = {}
        try:
            discovered = self.manager.list_tools()
        except Exception as exc:
            logger.warning("MCP tool discovery failed: %s", sanitize_text(str(exc)))
            self._tools = {}
            return declarations

        for tool in discovered:
            alias = f"mcp_{tool.server}_{tool.name}".replace("-", "_")
            if alias in bindings:
                raise ValueError(f"MCP tool alias collision: {alias}")
            tier = str(tool.permission_tier).upper()
            risk = {
                "T0": RiskLevel.LOW,
                "T1": RiskLevel.MEDIUM,
                "T2": RiskLevel.HIGH,
                "T3": RiskLevel.PROHIBITED,
            }.get(tier, RiskLevel.HIGH)
            self.gateway.register_action_risk(alias, risk)
            self.gateway.register_handler(
                alias,
                lambda _name, arguments, server=tool.server, name=tool.name:
                    self.manager.call(server, name, arguments),
            )
            bindings[alias] = tool
            if tier != "T3":
                declarations.append({
                    "name": alias,
                    "description": f"[{tier}] {tool.description}",
                    "parameters": _to_gemini_schema(tool.input_schema),
                })

        self._tools = bindings
        return declarations

    def execute(self, alias: str, arguments: dict[str, Any], *, task_id: str = "") -> str:
        """Execute an MCP call via gateway, requesting UI confirmation as needed."""
        tool = self._tools.get(alias)
        if tool is None or str(tool.permission_tier).upper() == "T3":
            return f"FAILED: MCP tool '{alias}' is not available."
        request = ActionRequest(
            task_id=task_id,
            action=alias,
            parameters=dict(arguments),
            risk_level=self.gateway.get_action_risk(alias),
            channel_trust=ChannelTrust.SEMI_TRUSTED,
        )
        try:
            result = self.gateway.execute(request)
        except ConfirmationRequiredError as exc:
            if self.confirm_request is None:
                return f"FAILED: Approval UI unavailable; MCP tool '{alias}' was not called."
            safe_args = json.dumps(sanitize_data(arguments), ensure_ascii=False, default=str)

            def approved_run() -> None:
                self.gateway.confirm(request.id)
                confirmed = self.gateway.execute(request)
                if not confirmed.success:
                    raise RuntimeError(confirmed.error_message or "MCP tool postcondition unverified")

            pending = self.confirm_request(
                alias, f"{exc.decision.reason}\nArguments: {safe_args[:1200]}", approved_run,
            )
            if pending.startswith("[CONFIRMATION_PENDING]"):
                return "[CONFIRMATION_PENDING] Waiting for confirmation in MAX. The MCP tool has not run."
            return "FAILED: Could not request confirmation; the MCP tool has not run."
        except PolicyRejectionError as exc:
            return f"FAILED: {exc}"
        except Exception as exc:
            return f"FAILED: MCP gateway error: {exc}"

        payload = json.dumps(sanitize_data(result.output), ensure_ascii=False, default=str)
        if result.success:
            return f"SUCCESS: {payload}"
        return (
            f"{result.verification_outcome.value}: MCP returned, but MAX did not verify "
            f"the requested postcondition. Response: {payload}"
        )


def _to_gemini_schema(schema: Any) -> dict[str, Any]:
    """Normalize standard JSON Schema type names for Gemini declarations."""
    if not isinstance(schema, dict):
        return {"type": "OBJECT", "properties": {}}
    converted = dict(schema)
    schema_type = converted.get("type")
    if isinstance(schema_type, str):
        converted["type"] = schema_type.upper()
    if isinstance(converted.get("properties"), dict):
        converted["properties"] = {
            str(name): _to_gemini_schema(value)
            for name, value in converted["properties"].items()
        }
    if isinstance(converted.get("items"), dict):
        converted["items"] = _to_gemini_schema(converted["items"])
    for key in ("anyOf", "oneOf", "allOf"):
        if isinstance(converted.get(key), list):
            converted[key] = [_to_gemini_schema(item) for item in converted[key]]
    return converted
