"""Direct MAX integration with Freefall's owner-only control service.

This calls Freefall's local control operations directly. It does not use MCP,
launch a shell command, or accept a non-loopback TCP endpoint.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import socket
from pathlib import Path
from typing import Any, Callable

from core.contracts import ActionRequest, ChannelTrust, RiskLevel
from core.gateway import ConfirmationRequiredError, ExecutionGateway, PolicyRejectionError
from core.computer.router import ComputerProviderRouter
from core.security.sanitizer import sanitize_data, sanitize_text

logger = logging.getLogger("max.freefall")
MAX_REPLY_BYTES = 16 << 20
_SAFE_ADVERTISED_MODES = ("dry-run", "guide")


def _omit_image_bytes(value: Any) -> Any:
    """Keep frame blobs out of text tool output until native image delivery is safe."""
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            if str(key).lower() in {"jpeg", "image", "image_b64", "image_base64", "screenshot"}:
                cleaned[f"{key}_omitted"] = True
            else:
                cleaned[key] = _omit_image_bytes(item)
        return cleaned
    if isinstance(value, list):
        return [_omit_image_bytes(item) for item in value]
    return value


_FREEFALL_TOOLS: dict[str, tuple[str, dict[str, Any], RiskLevel]] = {
    "freefall_observe": ("Observe the current Freefall frame and mode.", {
        "type": "OBJECT", "properties": {},
    }, RiskLevel.MEDIUM),
    "freefall_run_task": ("Ask Freefall to plan and run a desktop task. Use its returned task_id to check status.", {
        "type": "OBJECT", "properties": {
            "text": {"type": "STRING"},
            "mode": {"type": "STRING", "enum": ["dry-run", "guide"]},
            "provider": {"type": "STRING"}, "decider": {"type": "STRING"},
        }, "required": ["text", "mode"],
    }, RiskLevel.MEDIUM),
    "freefall_task_status": ("Get the current state and outcome of one Freefall task.", {
        "type": "OBJECT", "properties": {"id": {"type": "INTEGER"}}, "required": ["id"],
    }, RiskLevel.LOW),
    "freefall_tasks": ("List Freefall tasks and their states.", {
        "type": "OBJECT", "properties": {},
    }, RiskLevel.LOW),
    "freefall_act": ("Send validated command lines through Freefall's safety gate.", {
        "type": "OBJECT", "properties": {"lines": {"type": "ARRAY", "items": {"type": "STRING"}}},
        "required": ["lines"],
    }, RiskLevel.MEDIUM),
    "freefall_point": ("Ask Freefall's pointer lane to perform one short mouse instruction.", {
        "type": "OBJECT", "properties": {"instruction": {"type": "STRING"}},
        "required": ["instruction"],
    }, RiskLevel.MEDIUM),
    "freefall_decide": ("Ask Freefall decision questions about the current desktop frame.", {
        "type": "OBJECT", "properties": {"questions": {"type": "ARRAY", "items": {
            "type": "OBJECT", "properties": {
                "name": {"type": "STRING"}, "kind": {"type": "STRING", "enum": ["predicate", "choice", "score"]},
                "instructions": {"type": "STRING"}, "options": {"type": "ARRAY", "items": {"type": "STRING"}},
                "levels": {"type": "INTEGER"},
            }, "required": ["name", "kind", "instructions"],
        }}}, "required": ["questions"],
    }, RiskLevel.MEDIUM),
    "freefall_stop": ("Stop Freefall's current task and pending commands.", {
        "type": "OBJECT", "properties": {},
    }, RiskLevel.LOW),
    "freefall_set_mode": ("Change Freefall's interaction mode while idle.", {
        "type": "OBJECT", "properties": {
            "mode": {"type": "STRING", "enum": ["dry-run", "guide"]},
        }, "required": ["mode"],
    }, RiskLevel.HIGH),
}


class FreefallControlClient:
    """Client for Freefall's local owner-only control endpoint."""

    def __init__(self, *, home: Path | None = None, port: int | None = None,
                 platform_name: str | None = None, timeout: float | None = None) -> None:
        self.home = home or Path.home()
        self.port = port or int(os.environ.get("FREEFALL_PORT", "8765"))
        if not 1 <= self.port <= 65535:
            raise ValueError("FREEFALL_PORT must be between 1 and 65535")
        self.platform_name = platform_name or os.name
        self.timeout = timeout or float(os.environ.get("FREEFALL_CTL_TIMEOUT", "120"))

    def _exchange(self, request: dict[str, Any], *, timeout: float | None = None) -> dict[str, Any]:
        """Send one JSON-line request over Freefall's local control channel."""
        if self.platform_name == "nt":
            path = self.home / ".freefall" / f"control-{self.port}.json"
            try:
                endpoint = json.loads(path.read_text(encoding="utf-8"))
                port, token = endpoint["port"], endpoint["token"]
                if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
                    raise ValueError("invalid Freefall control port")
                if not isinstance(token, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", token):
                    raise ValueError("invalid Freefall owner token")
            except FileNotFoundError as exc:
                raise ConnectionError("Freefall is not running (control endpoint is missing).") from exc
            except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
                raise ConnectionError("Freefall control endpoint is unreadable or invalid.") from exc
            address: Any = ("127.0.0.1", port)
            family = socket.AF_INET
            request = {**request, "token": token}
        else:
            address = str(self.home / ".freefall" / f"control-{self.port}.sock")
            token_path = self.home / ".freefall" / f"control-{self.port}.token"
            try:
                token = token_path.read_text(encoding="utf-8").strip()
            except FileNotFoundError as exc:
                raise ConnectionError("Freefall is not running (control token is missing).") from exc
            except OSError as exc:
                raise ConnectionError("Freefall control token is unreadable.") from exc
            if not re.fullmatch(r"[0-9a-fA-F]{64}", token):
                raise ValueError("invalid Freefall control token")
            request = {**request, "token": token}
            try:
                family = socket.AF_UNIX
            except AttributeError as exc:
                raise OSError("Unix-domain sockets are unavailable on this platform") from exc

        wire = (json.dumps(request, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        if len(wire) > MAX_REPLY_BYTES:
            raise ValueError("Freefall request exceeds the local protocol size limit")

        # Do not serialize separate control calls: the emergency `stop` request
        # must be able to reach Freefall while another operation is in flight.
        with socket.socket(family, socket.SOCK_STREAM) as connection:
            connection.settimeout(self.timeout if timeout is None else timeout)
            connection.connect(address)
            connection.sendall(wire)
            chunks: list[bytes] = []
            size = 0
            while True:
                chunk = connection.recv(min(65536, MAX_REPLY_BYTES - size + 1))
                if not chunk:
                    break
                line_end = chunk.find(b"\n")
                data = chunk[:line_end] if line_end >= 0 else chunk
                chunks.append(data)
                size += len(data)
                if size > MAX_REPLY_BYTES:
                    raise ValueError("Freefall reply exceeds the local protocol size limit")
                if line_end >= 0:
                    break

        try:
            response = json.loads(b"".join(chunks).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ConnectionError("Freefall returned an invalid control response.") from exc
        if not isinstance(response, dict):
            raise ConnectionError("Freefall returned an invalid control response.")
        if response.get("error") == "unauthorized":
            raise PermissionError("Freefall rejected MAX's owner proof; restart Freefall and MAX.")
        if response.get("error"):
            raise RuntimeError(str(response["error"]))
        return response

    def call(self, operation: str, *, timeout: float | None = None, **arguments: Any) -> Any:
        response = self._exchange({"op": operation, **arguments}, timeout=timeout)
        return response.get("value", response)

    def endpoint_path(self) -> Path:
        if self.platform_name == "nt":
            return self.home / ".freefall" / f"control-{self.port}.json"
        return self.home / ".freefall" / f"control-{self.port}.sock"

    def is_available(self) -> tuple[bool, str]:
        """Cheap non-blocking check whether a local Freefall endpoint descriptor exists."""
        ep = self.endpoint_path()
        if not ep.exists():
            return False, f"Freefall control endpoint is absent ({ep})."
        if self.platform_name == "nt":
            try:
                data = json.loads(ep.read_text(encoding="utf-8"))
                port, token = data.get("port"), data.get("token")
                if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
                    return False, "Freefall control port in endpoint file is invalid."
                if not isinstance(token, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", token):
                    return False, "Freefall owner token in endpoint file is invalid."
            except Exception as exc:
                return False, f"Freefall control endpoint unreadable: {exc}"
        return True, ""

    def status_snapshot(self, *, probe_live: bool = False) -> dict[str, Any]:
        """Return FREEFALL_STATUS structure without faking a live connection."""
        installed = bool(shutil.which("freefall")) or (self.home / ".freefall").exists()
        ep_ok, reason = self.is_available()
        service_running = ep_ok
        authenticated = False
        protocol_compatible = ep_ok
        last_error: str | None = reason or None

        if probe_live and ep_ok:
            try:
                self.call("tasks", timeout=1.5)
                service_running = True
                authenticated = True
                protocol_compatible = True
                last_error = None
            except PermissionError as exc:
                service_running = True
                authenticated = False
                last_error = str(exc)
            except Exception as exc:
                service_running = False
                authenticated = False
                protocol_compatible = False
                last_error = str(exc)

        return {
            "installed": installed,
            "service_running": service_running,
            "authenticated": authenticated,
            "protocol_compatible": protocol_compatible,
            "endpoint": str(self.endpoint_path()),
            "last_error": last_error,
        }


class FreefallGatewayAdapter:
    """Expose Freefall's built-in control operations as MAX capabilities."""

    def __init__(self, client: FreefallControlClient, gateway: ExecutionGateway,
                 confirm_request: Callable[[str, str, Callable[[], None]], str] | None = None,
                 computer_router: ComputerProviderRouter | None = None) -> None:
        self.client = client
        self.gateway = gateway
        self.confirm_request = confirm_request
        self.computer_router = computer_router
        self._names = set(_FREEFALL_TOOLS)
        for name, (_, _, risk) in _FREEFALL_TOOLS.items():
            self.gateway.register_action_risk(name, risk)
            if self.computer_router is not None:
                # Stop has its own Freefall control connection and must not wait
                # behind a long-running task's desktop resource lease.
                resource = "freefall_stop" if name == "freefall_stop" else "desktop"
                self.computer_router.bind(name, "freefall", resource)
            self.gateway.register_handler(
                name, lambda _n, args, tool=name: (
                    self.computer_router.execute(
                        tool, args, lambda action, params: self._call(action, params),
                    ) if self.computer_router is not None else self._call(tool, args)
                ),
            )

    def _call(self, name: str, arguments: dict[str, Any]) -> Any:
        operation = name.removeprefix("freefall_")
        if operation in {"run_task", "set_mode"}:
            requested_mode = arguments.get("mode")
            if requested_mode is not None and requested_mode not in _SAFE_ADVERTISED_MODES:
                raise ValueError(
                    f"Freefall mode '{requested_mode}' is not exposed by MAX's verified capability profile"
                )
        if operation == "point":
            instruction = str(arguments.get("instruction", "")).strip()
            if not instruction:
                raise ValueError("Freefall point needs an instruction")
            quoted = instruction.replace("\\", "\\\\").replace('"', '\\"')
            return self.client.call("act", lines=[f'point "{quoted}"'])
        result = self.client.call(operation, **arguments)
        if operation == "set_mode" and isinstance(result, dict) and "verified" not in result:
            requested_mode = arguments.get("mode")
            observed = self.client.call("observe")
            if isinstance(observed, dict):
                obs_mode = observed.get("mode")
                return {**result, "observed_mode": obs_mode, "verified": bool(requested_mode and obs_mode == requested_mode)}
        return result

    @property
    def count(self) -> int:
        return len(self._names)

    def has(self, name: str) -> bool:
        return name in self._names

    def declarations(self) -> list[dict[str, Any]]:
        return [{"name": name, "description": f"[{risk.name}] {description}", "parameters": schema}
                for name, (description, schema, risk) in _FREEFALL_TOOLS.items()]

    def status_snapshot(self, *, probe_live: bool = False) -> dict[str, Any]:
        snap = self.client.status_snapshot(probe_live=probe_live)
        snap["capabilities_available"] = (
            sorted(self._names) if snap.get("service_running") else []
        )
        return snap

    def execute(self, name: str, arguments: dict[str, Any], *, task_id: str = "") -> str:
        if name not in self._names:
            return f"FAILED: Freefall capability '{name}' is not available."
        request = ActionRequest(task_id=task_id, action=name, parameters=dict(arguments),
                                risk_level=self.gateway.get_action_risk(name),
                                timeout_seconds=self.client.timeout,
                                channel_trust=ChannelTrust.SEMI_TRUSTED)
        try:
            result = self.gateway.execute(request)
        except ConfirmationRequiredError as exc:
            if self.confirm_request is None:
                return f"FAILED: Approval UI unavailable; Freefall capability '{name}' was not called."
            safe_args = json.dumps(sanitize_data(arguments), ensure_ascii=False, default=str)

            def approved_run() -> None:
                self.gateway.confirm(request.id)
                confirmed = self.gateway.execute(request)
                if not confirmed.success:
                    raise RuntimeError(confirmed.error_message or "Freefall postcondition unverified")

            pending = self.confirm_request(
                name, f"{exc.decision.reason}\nArguments: {safe_args[:1200]}", approved_run,
            )
            return ("[CONFIRMATION_PENDING] Waiting for confirmation in MAX. Freefall has not run."
                    if pending.startswith("[CONFIRMATION_PENDING]")
                    else f"FAILED: Could not request confirmation; Freefall capability '{name}' has not run.")
        except PolicyRejectionError as exc:
            return f"FAILED: {exc}"
        except Exception as exc:
            logger.warning("Freefall call failed: %s", sanitize_text(str(exc)))
            return f"FAILED: Freefall control call failed: {sanitize_text(str(exc))}"

        payload = json.dumps(
            sanitize_data(_omit_image_bytes(result.output)),
            ensure_ascii=False,
            default=str,
        )
        if result.success:
            return f"SUCCESS: {payload}"
        return (f"{result.verification_outcome.value}: Freefall returned, but MAX did not verify "
                f"the requested postcondition. Response: {payload}")
