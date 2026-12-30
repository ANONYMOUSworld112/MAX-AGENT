"""Deterministic provider selection and exclusive computer-resource ownership."""
from __future__ import annotations

import threading
from typing import Any, Callable

from core.computer.provider import ProviderBinding
from core.gateway import raise_if_action_cancelled


class ComputerProviderRouter:
    """Routes registered computer capabilities through one serialized boundary.

    Provider bindings are explicit per capability. There is no implicit backend
    fallback: unavailable provider behavior is handled by the registered action.
    The gateway remains the owner of policy, cancellation, and verification.
    """

    def __init__(self) -> None:
        self._bindings: dict[str, ProviderBinding] = {}
        self._locks: dict[str, threading.RLock] = {}
        self._lock = threading.RLock()

    def bind(self, action: str, provider_id: str | Callable[[str, dict[str, Any]], str], resource: str = "desktop",
             supports: Callable[[str, dict[str, Any]], bool] | None = None) -> None:
        if not action or not provider_id or not resource:
            raise ValueError("action, provider_id, and resource are required")
        with self._lock:
            if action in self._bindings:
                raise ValueError(f"Computer capability '{action}' is already routed")
            self._bindings[action] = ProviderBinding(
                provider_id, resource, supports or (lambda _action, _arguments: True),
            )
            self._locks.setdefault(resource, threading.RLock())

    def provider_for(self, action: str, arguments: dict[str, Any] | None = None) -> str:
        with self._lock:
            binding = self._bindings.get(action)
        if binding is None or not binding.supports(action, arguments or {}):
            raise LookupError(f"No computer provider supports capability '{action}'")
        if callable(binding.provider_id):
            return binding.provider_id(action, arguments or {})
        return binding.provider_id

    def execute(self, action: str, arguments: dict[str, Any],
                handler: Callable[[str, dict[str, Any]], Any]) -> dict[str, Any]:
        with self._lock:
            binding = self._bindings.get(action)
            if binding is None or not binding.supports(action, arguments):
                raise LookupError(f"No computer provider supports capability '{action}'")
            resource_lock = self._locks[binding.resource]

        raise_if_action_cancelled()
        with resource_lock:
            raise_if_action_cancelled()
            provider_id = (binding.provider_id(action, arguments)
                           if callable(binding.provider_id) else binding.provider_id)
            output = handler(action, arguments)
            raise_if_action_cancelled()

        if isinstance(output, dict):
            return {**output, "provider": provider_id}
        return {"result": output, "provider": provider_id}


def browser_provider(_action: str, arguments: dict[str, Any]) -> str:
    """Return the selected browser backend from the same selector as the action."""
    verb = str(arguments.get("action", "")).lower()
    if verb in {"open", "search", "go_to", "new_tab"}:
        from actions.browser_control import _registry
        if _registry.has(arguments.get("browser")):
            return "playwright"
        return "native_browser"
    if verb in {"click", "smart_click"}:
        from core.firecrawl_client import FirecrawlClient
        if FirecrawlClient().configured:
            return "firecrawl"
    return "playwright"
