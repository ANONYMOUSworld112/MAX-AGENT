"""
MAX-AGENT Policy Engine
========================

Deterministic risk classification and confirmation rules.

Every ActionRequest is assigned a RiskLevel based on a lookup table.
The PolicyEngine then determines whether the action can auto-execute
or requires human confirmation, and on which channel.

Design decisions:
  - Pure deterministic logic — no LLM calls.
  - Risk table is a dict keyed by canonical action name.
  - Unknown actions default to HIGH (fail-safe).
  - Confirmation requirements depend on (risk_level, channel_trust).
  - PROHIBITED actions are always rejected.

Master Spec references:
  - Section 13 (risk classification table)
  - Section 5  (channel trust levels)
"""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from typing import Any, Optional

from core.contracts import (
    ActionRequest,
    RiskLevel,
    ChannelTrust,
    IdempotencyClass,
)


class ConfirmationType(enum.Enum):
    """What kind of human confirmation is needed."""
    NONE = "NONE"                    # Auto-execute
    HUD_BUTTON = "HUD_BUTTON"       # Click confirm in HUD
    TYPED_PHRASE = "TYPED_PHRASE"    # Type a specific phrase
    REJECTED = "REJECTED"           # Action is prohibited


@dataclass(frozen=True)
class PolicyDecision:
    """Result of policy evaluation for an ActionRequest."""
    action: str
    risk_level: RiskLevel
    confirmation: ConfirmationType
    reason: str
    requires_resource_lease: bool = False
    required_resources: list[str] | None = None
    max_timeout_seconds: float = 30.0

    @property
    def is_allowed(self) -> bool:
        return self.confirmation != ConfirmationType.REJECTED


# ---------------------------------------------------------------------------
# Risk Classification Table
# ---------------------------------------------------------------------------

# Maps canonical action names to their base risk levels.
# Actions not in this table default to HIGH.
_RISK_TABLE: dict[str, RiskLevel] = {
    # LOW — Read-only, no side effects
    "web_search": RiskLevel.LOW,
    "get_time": RiskLevel.LOW,
    "get_weather": RiskLevel.LOW,
    "weather_report": RiskLevel.LOW,
    "system_info": RiskLevel.LOW,
    "system_status": RiskLevel.LOW,
    "laya_status": RiskLevel.LOW,
    "screenshot": RiskLevel.LOW,
    "list_files": RiskLevel.LOW,
    "read_file": RiskLevel.LOW,
    "search_memory": RiskLevel.LOW,
    "recall_memory": RiskLevel.LOW,
    "list_installed_apps": RiskLevel.LOW,
    "flight_finder": RiskLevel.LOW,
    "close_camera": RiskLevel.LOW,
    "freefall_task_status": RiskLevel.LOW,
    "freefall_tasks": RiskLevel.LOW,
    "freefall_stop": RiskLevel.LOW,

    # MEDIUM — Reversible or routine authorized modifications
    "open_app": RiskLevel.MEDIUM,
    "create_file": RiskLevel.MEDIUM,
    "write_file": RiskLevel.MEDIUM,
    "save_memory": RiskLevel.MEDIUM,
    "set_reminder": RiskLevel.MEDIUM,
    "reminder": RiskLevel.MEDIUM,
    "play_music": RiskLevel.MEDIUM,
    "youtube_video": RiskLevel.MEDIUM,
    "git_commit": RiskLevel.MEDIUM,
    "create_project": RiskLevel.MEDIUM,
    "close_app": RiskLevel.MEDIUM,
    "screen_process": RiskLevel.MEDIUM,
    "manage_monitor": RiskLevel.MEDIUM,
    "file_controller": RiskLevel.MEDIUM,
    "file_processor": RiskLevel.MEDIUM,
    "code_helper": RiskLevel.MEDIUM,
    "computer_settings": RiskLevel.MEDIUM,
    "computer_control": RiskLevel.MEDIUM,
    "browser_control": RiskLevel.MEDIUM,
    "desktop_control": RiskLevel.MEDIUM,
    "desktop_automation": RiskLevel.MEDIUM,
    "freefall_observe": RiskLevel.MEDIUM,
    "freefall_run_task": RiskLevel.MEDIUM,
    "freefall_act": RiskLevel.MEDIUM,
    "freefall_point": RiskLevel.MEDIUM,
    "freefall_decide": RiskLevel.MEDIUM,

    # HIGH — Destructive, external side effects, or hard to reverse
    "delete_file": RiskLevel.HIGH,
    "move_file": RiskLevel.HIGH,
    "send_message": RiskLevel.HIGH,
    "send_email": RiskLevel.HIGH,
    "kill_process": RiskLevel.HIGH,
    "system_setting": RiskLevel.HIGH,
    "run_code": RiskLevel.HIGH,
    "dev_agent": RiskLevel.HIGH,
    "project_builder": RiskLevel.HIGH,
    "terminal": RiskLevel.HIGH,
    "calendar": RiskLevel.MEDIUM,
    "media_control": RiskLevel.MEDIUM,
    "game_updater": RiskLevel.HIGH,
    "undo": RiskLevel.HIGH,
    "shutdown_max": RiskLevel.HIGH,
    "freefall_set_mode": RiskLevel.HIGH,
    # Package installation changes the executable software environment and
    # can run installer hooks; keep it behind the high-risk approval gate.
    "pip_install": RiskLevel.HIGH,

    # CRITICAL / PROHIBITED — Irreversible system-level changes
    "format_drive": RiskLevel.PROHIBITED,
    "delete_system_file": RiskLevel.PROHIBITED,
    "modify_registry": RiskLevel.CRITICAL,
    "change_firewall": RiskLevel.CRITICAL,
    "install_service": RiskLevel.CRITICAL,
    "elevated_command": RiskLevel.CRITICAL,
}

_SENSITIVE_FIELD_RE = re.compile(
    r"\b(?:password|passcode|pin\s*code|otp|one[- ]time|2fa|auth(?:entication)?\s*code|"
    r"verification\s*code|security\s*code|cvv|cvc|card\s*number|credit\s*card|debit\s*card|"
    r"bank\s*account|routing\s*number|iban|ssn|social\s*security|passport|driver.?s?\s*licen[sc]e|"
    r"national\s*id|tax\s*id|government\s*id|secret\s*key|api[-_ ]?key|private[-_ ]?key)\b",
    re.IGNORECASE,
)
_SENSITIVE_VALUE_RE = re.compile(
    r"(?:\bAIza[0-9A-Za-z\-_]{20,}\b|\bsk-(?:ant-)?[0-9A-Za-z\-_]{16,}\b|"
    r"\bgh[pousr]_[0-9A-Za-z_]{20,}\b|\bAKIA[0-9A-Z]{16}\b|"
    r"\b(?:\d[ -]*?){13,19}\b|\b\d{3}-\d{2}-\d{4}\b)",
)


# ---------------------------------------------------------------------------
# Confirmation Matrix
# ---------------------------------------------------------------------------

# Maps (risk_level, channel_trust) → required confirmation.
_CONFIRMATION_MATRIX: dict[tuple[RiskLevel, ChannelTrust], ConfirmationType] = {
    # LOW — always auto-execute regardless of channel
    (RiskLevel.LOW, ChannelTrust.TRUSTED): ConfirmationType.NONE,
    (RiskLevel.LOW, ChannelTrust.SEMI_TRUSTED): ConfirmationType.NONE,
    (RiskLevel.LOW, ChannelTrust.UNTRUSTED): ConfirmationType.NONE,

    # MEDIUM — auto from trusted, confirm from semi/untrusted
    (RiskLevel.MEDIUM, ChannelTrust.TRUSTED): ConfirmationType.NONE,
    (RiskLevel.MEDIUM, ChannelTrust.SEMI_TRUSTED): ConfirmationType.HUD_BUTTON,
    (RiskLevel.MEDIUM, ChannelTrust.UNTRUSTED): ConfirmationType.HUD_BUTTON,

    # HIGH — confirm from trusted, confirm from semi, reject from untrusted
    (RiskLevel.HIGH, ChannelTrust.TRUSTED): ConfirmationType.HUD_BUTTON,
    (RiskLevel.HIGH, ChannelTrust.SEMI_TRUSTED): ConfirmationType.HUD_BUTTON,
    (RiskLevel.HIGH, ChannelTrust.UNTRUSTED): ConfirmationType.REJECTED,

    # CRITICAL — typed phrase from trusted only
    (RiskLevel.CRITICAL, ChannelTrust.TRUSTED): ConfirmationType.TYPED_PHRASE,
    (RiskLevel.CRITICAL, ChannelTrust.SEMI_TRUSTED): ConfirmationType.REJECTED,
    (RiskLevel.CRITICAL, ChannelTrust.UNTRUSTED): ConfirmationType.REJECTED,

    # PROHIBITED — always rejected
    (RiskLevel.PROHIBITED, ChannelTrust.TRUSTED): ConfirmationType.REJECTED,
    (RiskLevel.PROHIBITED, ChannelTrust.SEMI_TRUSTED): ConfirmationType.REJECTED,
    (RiskLevel.PROHIBITED, ChannelTrust.UNTRUSTED): ConfirmationType.REJECTED,
}


class PolicyEngine:
    """
    Deterministic policy engine for risk classification and confirmation.

    Evaluates an ActionRequest and returns a PolicyDecision indicating
    the risk level, required confirmation type, and resource requirements.
    """

    def __init__(
        self,
        risk_table: dict[str, RiskLevel] | None = None,
        confirmation_matrix: dict[tuple[RiskLevel, ChannelTrust], ConfirmationType] | None = None,
    ):
        self._risk_table = risk_table or dict(_RISK_TABLE)
        self._confirmation_matrix = confirmation_matrix or dict(_CONFIRMATION_MATRIX)

    # Ordinal severity for risk comparison
    _RISK_SEVERITY: dict[RiskLevel, int] = {
        RiskLevel.LOW: 0,
        RiskLevel.MEDIUM: 1,
        RiskLevel.HIGH: 2,
        RiskLevel.CRITICAL: 3,
        RiskLevel.PROHIBITED: 4,
    }

    def evaluate(self, request: ActionRequest) -> PolicyDecision:
        """
        Evaluate an ActionRequest and return a PolicyDecision.

        Unknown actions default to HIGH risk.
        """
        action = request.action
        params = request.parameters or {}
        channel_trust = request.channel_trust

        # Look up risk level (default to HIGH for unknown actions)
        table_risk = self._resolve_effective_risk(action, params)

        # Use the higher of table risk vs request-declared risk
        table_sev = self._RISK_SEVERITY.get(table_risk, 2)
        req_sev = self._RISK_SEVERITY.get(request.risk_level, 0)
        risk = table_risk if table_sev >= req_sev else request.risk_level

        # Look up confirmation requirement
        confirmation = self._confirmation_matrix.get(
            (risk, channel_trust),
            ConfirmationType.REJECTED,  # fail-safe default
        )

        # Build reason string
        if confirmation == ConfirmationType.REJECTED:
            reason = (
                f"Action '{action}' with risk={risk.value} is not permitted "
                f"from channel trust={channel_trust.value}"
            )
        elif confirmation == ConfirmationType.NONE:
            reason = f"Action '{action}' auto-approved (risk={risk.value}, trust={channel_trust.value})"
        elif confirmation == ConfirmationType.HUD_BUTTON:
            reason = f"Action '{action}' requires HUD confirmation (risk={risk.value})"
        elif confirmation == ConfirmationType.TYPED_PHRASE:
            reason = f"Action '{action}' requires typed confirmation phrase (risk={risk.value})"
        else:
            reason = f"Unknown confirmation type for '{action}'"

        return PolicyDecision(
            action=action,
            risk_level=risk,
            confirmation=confirmation,
            reason=reason,
            requires_resource_lease=len(request.required_resources) > 0,
            required_resources=list(request.required_resources),
            max_timeout_seconds=request.timeout_seconds,
        )

    def _resolve_effective_risk(self, action: str, params: dict[str, Any]) -> RiskLevel:
        """Refine base risk for multi-operation tools and sensitive data input."""
        base_risk = self._risk_table.get(action, RiskLevel.HIGH)
        sub_action = str(params.get("action", "")).strip().lower().replace("-", "_").replace(" ", "_")

        if action == "file_controller":
            if sub_action in {"list", "read", "find", "largest", "disk_usage", "info"}:
                return RiskLevel.LOW
            if sub_action in {"delete", "move", "organize_desktop"}:
                return RiskLevel.HIGH
            if sub_action in {"create_file", "create_folder", "write", "copy", "rename"}:
                return RiskLevel.MEDIUM
        elif action == "computer_settings":
            if sub_action in {"shutdown", "restart", "toggle_wifi"}:
                return RiskLevel.HIGH
            if sub_action == "screenshot":
                return RiskLevel.LOW
        elif action == "code_helper":
            if sub_action == "explain":
                return RiskLevel.LOW
            if sub_action in {"run", "build"}:
                return RiskLevel.HIGH
        elif action == "reminder":
            if sub_action in {"list", "get"}:
                return RiskLevel.LOW
        elif action == "calendar":
            if sub_action in {"list", "get", "free_time", "check_conflicts", "status"}:
                return RiskLevel.LOW
            return RiskLevel.MEDIUM
        elif action == "media_control":
            if sub_action == "status":
                return RiskLevel.LOW
            return RiskLevel.MEDIUM
        elif action == "terminal":
            return RiskLevel.HIGH
        elif action == "desktop_control":
            if sub_action in {"list", "stats", "current_wallpaper"}:
                return RiskLevel.LOW
            if sub_action in {"clean", "organize"}:
                return RiskLevel.HIGH
        elif action == "computer_control":
            if sub_action in {"screenshot", "copy", "wait", "screen_find", "active_window", "list_windows"}:
                return RiskLevel.LOW
        elif action == "browser_control":
            if sub_action in {"get_text", "get_url", "list_browsers", "screenshot"}:
                return RiskLevel.LOW
        elif action == "undo":
            if sub_action == "list":
                return RiskLevel.LOW

        if self._contains_sensitive_entry(action, sub_action, params):
            return RiskLevel.HIGH

        return base_risk

    @staticmethod
    def _contains_sensitive_entry(action: str, sub_action: str, params: dict[str, Any]) -> bool:
        """Require explicit confirmation before typing/sending sensitive data externally."""
        if action in {"browser_control", "computer_control", "desktop_control", "computer_settings"}:
            if sub_action in {"type", "smart_type", "fill_form", "paste", "type_text", "write_on_screen", "write"}:
                field_hints = " ".join(
                    str(params.get(k, ""))
                    for k in ("selector", "description", "field", "title")
                )
                if _SENSITIVE_FIELD_RE.search(field_hints):
                    return True
                text_parts = [str(params.get("text", "")), str(params.get("value", ""))]
                if isinstance(params.get("fields"), dict):
                    for k, v in params["fields"].items():
                        text_parts.append(f"{k} {v}")
                combined = " ".join(text_parts)
                if _SENSITIVE_FIELD_RE.search(combined) or _SENSITIVE_VALUE_RE.search(combined):
                    return True
        return False

    def get_risk_level(self, action: str, parameters: dict[str, Any] | None = None) -> RiskLevel:
        """Look up the risk level for an action name (and optional parameters)."""
        if parameters is None:
            return self._risk_table.get(action, RiskLevel.HIGH)
        return self._resolve_effective_risk(action, parameters)

    def register_action_risk(self, action: str, risk: RiskLevel) -> None:
        """Register or update the risk level for an action."""
        self._risk_table[action] = risk
