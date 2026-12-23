"""Gateway adapter for MAX's legacy action and plugin loader contracts."""
from __future__ import annotations

import json
import re
from typing import Any, Callable

from core.contracts import ActionRequest, ChannelTrust, RiskLevel
from core.gateway import ConfirmationRequiredError, ExecutionGateway, PolicyRejectionError
from core.security.sanitizer import sanitize_data


class LiveGatewayAdapter:
    """Keep existing action/plugin schemas while gating their live execution."""

    def __init__(self, gateway: ExecutionGateway,
                 confirm_request: Callable[[str, str, Callable[[], None]], str] | None = None) -> None:
        self.gateway = gateway
        self.confirm_request = confirm_request
        self._names: set[str] = set()

    def register_handler(self, name: str, handler: Callable[[str, dict[str, Any]], dict[str, Any]],
                         risk: RiskLevel) -> None:
        self._names.add(name)
        self.gateway.register_action_risk(name, risk)
        self.gateway.register_handler(name, handler)

    def register_action_registry(self, registry: Any,
                                 context_factory: Callable[[], dict[str, Any]]) -> None:
        for name in registry.names():
            self.register_handler(
                name,
                lambda action, args, source=registry:
                    _result_payload(source.run(action, args, context_factory())),
                self.gateway.get_action_risk(name),
            )

    def register_plugin_registry(self, registry: Any,
                                 context_factory: Callable[[], dict[str, Any]]) -> None:
        for name in registry._plugins:
            self.register_handler(
                name,
                lambda action, args, source=registry: _run_plugin(
                    source, action, args, context_factory,
                ),
                RiskLevel.HIGH,
            )

    def has(self, name: str) -> bool:
        return name in self._names

    @property
    def count(self) -> int:
        return len(self._names)

    def execute(self, name: str, arguments: dict[str, Any], *, task_id: str = "") -> str:
        if name not in self._names:
            return f"FAILED: Capability '{name}' is not registered."
        request = ActionRequest(
            task_id=task_id,
            action=name,
            parameters=dict(arguments),
            risk_level=self.gateway.get_action_risk(name),
            channel_trust=ChannelTrust.SEMI_TRUSTED,
        )
        try:
            result = self.gateway.execute(request)
        except ConfirmationRequiredError as exc:
            if self.confirm_request is None:
                return f"FAILED: Approval UI unavailable; '{name}' was not executed."
            detail = json.dumps(sanitize_data(arguments), ensure_ascii=False, default=str)

            def approved_run() -> None:
                self.gateway.confirm(request.id)
                confirmed = self.gateway.execute(request)
                if not confirmed.success:
                    raise RuntimeError(confirmed.error_message or "Postcondition not verified")

            pending = self.confirm_request(
                name, f"{exc.decision.reason}\nArguments: {detail[:1200]}", approved_run,
            )
            return ("[CONFIRMATION_PENDING] The capability has not run; confirm it in MAX."
                    if pending.startswith("[CONFIRMATION_PENDING]")
                    else f"FAILED: Could not request confirmation for '{name}'.")
        except PolicyRejectionError as exc:
            return f"FAILED: {exc}"
        except Exception as exc:
            return f"FAILED: Gateway error for '{name}': {exc}"

        output = json.dumps(sanitize_data(result.output), ensure_ascii=False, default=str)
        if result.success:
            return f"SUCCESS: {output}"
        return f"{result.verification_outcome.value}: Capability returned, but MAX did not verify its postcondition. Output: {output}"


def _run_plugin(registry: Any, action: str, arguments: dict[str, Any],
                context_factory: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    context = context_factory()
    result = registry.run(
        action, arguments, player=context.get("player"),
        session_memory=context.get("session_memory"),
    )
    return _result_payload(result)


def _result_payload(result: Any) -> dict[str, Any]:
    if isinstance(result, dict):
        # Keep machine-readable status and verification evidence intact for
        # the gateway; stringifying here used to turn an explicit verified
        # result into an unverifiable message.
        return dict(result)
    if isinstance(result, (list, tuple)):
        return {"result": list(result)}
    value = str(result or "")
    if re.match(r"(?is)^\s*(?:tool|action)\b.*\b(?:failed|not available)\b|^\s*Sir, the .* plugin failed\b|^\s*The '.*' plugin is currently disabled\b", value):
        return {"error": value, "result": value}
    return {"result": value}
