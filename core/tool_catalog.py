"""Single model-facing Tool Catalog for MAX.

Unifies declarations, risk permissions, timeouts, capability tags,
verification contracts, and live runtime availability checks across:
  - inline tools (main.py TOOL_DECLARATIONS)
  - built-in action modules (core.action_loader.ActionRegistry)
  - enabled plugins (core.plugin_loader.PluginRegistry)
  - optional Freefall adapter (core.freefall_runtime.FreefallGatewayAdapter)
  - optional directory tools (core.tool_registry.ToolRegistry)
"""
from __future__ import annotations

import logging
import platform
import shutil
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Iterable, Optional

from core.policy import PolicyEngine

logger = logging.getLogger("max.tool_catalog")


_DEFAULT_CAPABILITIES: dict[str, tuple[str, ...]] = {
    "system_status": ("system", "monitoring", "read_only"),
    "laya_status": ("reflex", "status", "read_only"),
    "screen_process": ("vision", "screen", "camera"),
    "close_camera": ("vision", "camera"),
    "manage_monitor": ("monitoring", "background"),
    "shutdown_max": ("lifecycle", "shutdown"),
    "save_memory": ("memory", "write"),
    "recall_memory": ("memory", "read_only"),
    "undo": ("rollback", "state"),
    "open_app": ("applications", "desktop"),
    "list_installed_apps": ("applications", "discovery", "read_only"),
    "computer_control": ("desktop", "keyboard", "mouse", "windows"),
    "computer_settings": ("system", "settings", "media"),
    "desktop_control": ("desktop", "windows", "files"),
    "browser_control": ("browser", "web", "automation"),
    "web_search": ("web", "research", "read_only"),
    "file_controller": ("filesystem", "files"),
    "file_processor": ("filesystem", "documents"),
    "code_helper": ("development", "code"),
    "project_builder": ("development", "coding", "workspace"),
    "terminal": ("terminal", "shell", "development"),
    "reminder": ("productivity", "reminders", "persistence"),
    "calendar": ("productivity", "calendar", "persistence"),
    "media_control": ("media", "audio", "playback"),
    "weather_report": ("web", "weather", "read_only"),
    "flight_finder": ("web", "travel", "read_only"),
    "send_message": ("communication", "messaging"),
    "youtube_video": ("media", "web"),
    "screen_processor": ("vision", "screen"),
    "game_updater": ("applications", "updates"),
    "proactive": ("productivity", "briefing"),
}

_VERIFICATION_CONTRACTS: dict[str, str] = {
    "open_app": "process_or_window_verified",
    "file_controller": "file_state_verified",
    "browser_control": "playwright_url_or_dom_verified",
    "terminal": "process_exit_code_verified",
    "reminder": "sqlite_record_verified",
    "calendar": "sqlite_record_verified",
    "save_memory": "json_persistence_verified",
    "project_builder": "workspace_and_test_verifier",
    "media_control": "playback_or_volume_state_verified",
    "computer_control": "action_evidence",
    "web_search": "non_empty_search_output",
}


@dataclass(frozen=True)
class ToolSpec:
    """Validated model-facing specification for one registered tool."""

    name: str
    description: str
    parameters: dict[str, Any]
    permission: str
    timeout: float = 30.0
    capabilities: tuple[str, ...] = field(default_factory=tuple)
    verification: str = "handler_evidence"
    source: str = "action"
    available: bool = True
    unavailable_reason: str = ""

    def to_declaration(self) -> dict[str, Any]:
        """Return the Gemini-compatible function declaration mapping."""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
        }

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["capabilities"] = list(self.capabilities)
        return data


def _default_availability_probe(
    name: str,
    *,
    freefall_available: Optional[Callable[[], tuple[bool, str]]] = None,
) -> tuple[bool, str]:
    """Inspect runtime environment to determine if a tool can actually run."""
    if name.startswith("freefall_"):
        if freefall_available is not None:
            try:
                return freefall_available()
            except Exception as exc:
                return False, f"Freefall probe failed: {exc}"
        return False, "Freefall local control service not verified."

    if name == "terminal":
        if platform.system() == "Windows":
            if shutil.which("powershell") or shutil.which("cmd") or shutil.which("pwsh"):
                return True, ""
            return False, "No Windows shell executable (powershell/cmd) found on PATH."
        if shutil.which("bash") or shutil.which("sh"):
            return True, ""
        return False, "No POSIX shell executable found on PATH."

    if name == "browser_control":
        try:
            import playwright  # noqa: F401
            has_pw = True
        except ImportError:
            has_pw = False
        has_native = any(
            shutil.which(b)
            for b in ("msedge", "chrome", "google-chrome", "firefox", "brave")
        ) or platform.system() == "Windows"
        if has_pw or has_native:
            return True, ""
        return False, "Neither Playwright nor a supported native browser was detected."

    if name == "computer_control":
        try:
            import pyautogui  # noqa: F401
            return True, ""
        except ImportError:
            return False, "pyautogui dependency is not installed."

    return True, ""


class UnifiedToolCatalog:
    """Single canonical catalog of all model-facing MAX capabilities."""

    def __init__(self, policy: Optional[PolicyEngine] = None) -> None:
        self._policy = policy or PolicyEngine()
        self._specs: dict[str, ToolSpec] = {}
        self._rejected: list[tuple[str, str]] = []

    @classmethod
    def build(
        cls,
        *,
        inline_declarations: Iterable[dict[str, Any]] = (),
        action_registry: Any = None,
        plugin_registry: Any = None,
        freefall_adapter: Any = None,
        tool_registry: Any = None,
        policy: Optional[PolicyEngine] = None,
        freefall_probe: Optional[Callable[[], tuple[bool, str]]] = None,
        default_timeout: float = 30.0,
    ) -> "UnifiedToolCatalog":
        catalog = cls(policy=policy)

        if freefall_probe is None and freefall_adapter is not None:
            client = getattr(freefall_adapter, "client", None)
            if client is not None and hasattr(client, "is_available"):
                def _client_probe() -> tuple[bool, str]:
                    ok, detail = client.is_available()
                    return bool(ok), str(detail or "")
                freefall_probe = _client_probe

        for decl in inline_declarations:
            catalog.register_declaration(
                decl,
                source="inline",
                timeout=default_timeout,
                probe=freefall_probe,
            )

        if action_registry is not None and hasattr(action_registry, "get_tool_declarations"):
            for decl in action_registry.get_tool_declarations():
                catalog.register_declaration(
                    decl,
                    source="action",
                    timeout=120.0 if decl.get("name") == "project_builder" else default_timeout,
                    probe=freefall_probe,
                )

        if plugin_registry is not None:
            # Include disabled plugins with available=False for accurate diagnostics
            plugins_map = getattr(plugin_registry, "_plugins", {}) or {}
            if plugins_map:
                from memory.config_manager import get_plugin_enabled
                for name, rec in plugins_map.items():
                    if not getattr(rec, "valid", False):
                        continue
                    enabled = bool(get_plugin_enabled(name))
                    catalog.register_declaration(
                        {
                            "name": rec.name,
                            "description": rec.description,
                            "parameters": rec.parameters,
                        },
                        source="plugin",
                        timeout=default_timeout,
                        forced_available=enabled,
                        forced_reason="" if enabled else f"Plugin '{name}' is disabled in configuration.",
                    )
            elif hasattr(plugin_registry, "get_tool_declarations"):
                for decl in plugin_registry.get_tool_declarations():
                    catalog.register_declaration(decl, source="plugin", timeout=default_timeout)

        if freefall_adapter is not None and hasattr(freefall_adapter, "declarations"):
            for decl in freefall_adapter.declarations():
                catalog.register_declaration(
                    decl,
                    source="freefall",
                    timeout=float(getattr(getattr(freefall_adapter, "client", None), "timeout", default_timeout)),
                    probe=freefall_probe,
                )

        if tool_registry is not None and (
            hasattr(tool_registry, "get_tool_declarations") or hasattr(tool_registry, "get_gemini_declarations")
        ):
            decls = (
                tool_registry.get_tool_declarations()
                if hasattr(tool_registry, "get_tool_declarations")
                else tool_registry.get_gemini_declarations()
            )
            for decl in decls:
                name = str(decl.get("name", ""))
                if catalog.has(name):
                    continue
                rec = tool_registry.get_tool(name) if hasattr(tool_registry, "get_tool") else None
                catalog.register_declaration(
                    decl,
                    source="tool_dir",
                    timeout=float(getattr(rec, "timeout_seconds", default_timeout) if rec else default_timeout),
                    probe=freefall_probe,
                )

        return catalog

    def register_declaration(
        self,
        decl: dict[str, Any],
        *,
        source: str,
        timeout: float = 30.0,
        probe: Optional[Callable[[], tuple[bool, str]]] = None,
        forced_available: Optional[bool] = None,
        forced_reason: str = "",
    ) -> Optional[ToolSpec]:
        if not isinstance(decl, dict):
            self._rejected.append(("<invalid>", "Declaration must be a dict"))
            return None
        name = str(decl.get("name", "")).strip()
        desc = str(decl.get("description", "")).strip()
        params = decl.get("parameters")
        if not name or not desc or not isinstance(params, dict) or params.get("type") != "OBJECT":
            reason = f"Malformed declaration for '{name or '<unnamed>'}'"
            self._rejected.append((name or "<unnamed>", reason))
            logger.warning("Rejected invalid tool declaration: %s", reason)
            return None
        if name in self._specs:
            existing = self._specs[name]
            reason = f"Duplicate tool '{name}' from '{source}' ignored (already registered by '{existing.source}')"
            self._rejected.append((name, reason))
            logger.warning(reason)
            return None

        risk = self._policy.get_risk_level(name)
        caps = _DEFAULT_CAPABILITIES.get(name, (source,))
        verification = _VERIFICATION_CONTRACTS.get(
            name,
            "freefall_verified" if source == "freefall" else "handler_evidence",
        )
        if forced_available is not None:
            available, reason = forced_available, forced_reason
        else:
            available, reason = _default_availability_probe(name, freefall_available=probe)

        spec = ToolSpec(
            name=name,
            description=desc,
            parameters=params,
            permission=risk.value,
            timeout=float(timeout),
            capabilities=caps,
            verification=verification,
            source=source,
            available=bool(available),
            unavailable_reason=str(reason or ""),
        )
        self._specs[name] = spec
        return spec

    def has(self, name: str) -> bool:
        return name in self._specs

    def get(self, name: str) -> Optional[ToolSpec]:
        return self._specs.get(name)

    def all_specs(self) -> list[ToolSpec]:
        return list(self._specs.values())

    def available_specs(self) -> list[ToolSpec]:
        return [s for s in self._specs.values() if s.available]

    def unavailable_specs(self) -> list[ToolSpec]:
        return [s for s in self._specs.values() if not s.available]

    @property
    def rejected(self) -> list[tuple[str, str]]:
        return list(self._rejected)

    def declarations(self, *, include_unavailable: bool = False) -> list[dict[str, Any]]:
        specs = self._specs.values() if include_unavailable else self.available_specs()
        return [spec.to_declaration() for spec in specs]

    def summary(self) -> dict[str, Any]:
        all_items = self.all_specs()
        avail = [s for s in all_items if s.available]
        unavail = [s for s in all_items if not s.available]
        return {
            "total": len(all_items),
            "available": len(avail),
            "unavailable": len(unavail),
            "rejected": len(self._rejected),
            "by_source": {
                src: sum(1 for s in avail if s.source == src)
                for src in sorted({s.source for s in all_items})
            },
            "unavailable_tools": [
                {"name": s.name, "source": s.source, "reason": s.unavailable_reason}
                for s in unavail
            ],
        }
