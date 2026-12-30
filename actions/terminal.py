"""Governed terminal command execution action with cancellation, timeout, and output bounds."""
from __future__ import annotations

import base64
import logging
import os
import platform
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from core.max_infra.kill_switch import KillSwitch
from core.security.sanitizer import sanitize_text

logger = logging.getLogger("max.actions.terminal")

_MAX_OUTPUT_CHARS = 16_000


def _base_dir() -> Path:
    return Path(__file__).resolve().parent.parent


def _resolve_safe_cwd(raw_cwd: str | None) -> Path:
    if not raw_cwd or not str(raw_cwd).strip():
        return _base_dir()
    candidate = Path(str(raw_cwd).strip()).expanduser().resolve()
    allowed = [_base_dir().resolve(), Path.home().resolve(), Path(tempfile.gettempdir()).resolve(), Path.cwd().resolve()]
    if not any(candidate == root or candidate.is_relative_to(root) for root in allowed):
        raise ValueError(f"Working directory '{candidate}' is outside permitted workspace roots.")
    if not candidate.exists() or not candidate.is_dir():
        raise ValueError(f"Working directory '{candidate}' does not exist.")
    return candidate


def _build_shell_argv(command: str, shell_kind: str) -> tuple[list[str], str]:
    system = platform.system()
    choice = (shell_kind or "default").strip().lower()
    if system == "Windows":
        if choice in {"cmd", "cmd.exe"}:
            exe = shutil.which("cmd.exe") or shutil.which("cmd") or "cmd.exe"
            return [exe, "/c", command], "cmd"
        exe = shutil.which("pwsh") if choice == "pwsh" else (shutil.which("powershell.exe") or shutil.which("powershell") or "powershell.exe")
        ps_cmd = (
            f"& {command}"
            if (command.startswith(('"', "'")) and not command.lstrip().startswith("&"))
            else command
        )
        script = (
            "$ProgressPreference = 'SilentlyContinue'; $ErrorActionPreference = 'Continue'\n"
            f"{ps_cmd}\n"
            "if (-not $?) { if ((Test-Path variable:LASTEXITCODE) -and $LASTEXITCODE) { exit $LASTEXITCODE } else { exit 1 } }\n"
            "if ((Test-Path variable:LASTEXITCODE) -and ($null -ne $LASTEXITCODE)) { exit $LASTEXITCODE }\n"
        )
        encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
        return [exe, "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded], "powershell"
    if choice == "sh":
        exe = shutil.which("sh") or "/bin/sh"
        return [exe, "-c", command], "sh"
    exe = shutil.which("bash") or shutil.which("sh") or "/bin/sh"
    return [exe, "-lc", command], Path(exe).name


def _terminate_process_tree(proc: subprocess.Popen[str]) -> None:
    try:
        if platform.system() == "Windows":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True,
                timeout=5,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        else:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def _trim_output(text: str) -> str:
    cleaned = sanitize_text(text or "")
    if len(cleaned) > _MAX_OUTPUT_CHARS:
        return cleaned[:_MAX_OUTPUT_CHARS] + "\n...[TRUNCATED]"
    return cleaned


def terminal(
    parameters: dict[str, Any] | None = None,
    response=None,
    player=None,
    session_memory=None,
) -> dict[str, Any]:
    params = dict(parameters or {})
    if params.get("type_only") is True or params.get("execute") is False:
        return {
            "verified": False,
            "error": "TYPE_ONLY / execute=False set: terminal command was not executed.",
        }

    command = str(params.get("command") or "").strip()
    if not command:
        return {"verified": False, "error": "Terminal execution requires a non-empty 'command'."}

    try:
        KillSwitch.get_instance().guard()
    except Exception as exc:
        return {"verified": False, "error": str(exc)}

    try:
        cwd = _resolve_safe_cwd(params.get("cwd"))
    except ValueError as exc:
        return {"verified": False, "error": str(exc)}

    timeout = max(1.0, min(120.0, float(params.get("timeout", 30.0) or 30.0)))
    argv, shell_name = _build_shell_argv(command, str(params.get("shell") or "default"))

    if player:
        player.write_log(f"[Terminal:{shell_name}] running command in {cwd.name}")

    popen_kwargs: dict[str, Any] = {
        "cwd": str(cwd),
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
    }
    if platform.system() == "Windows":
        popen_kwargs["creationflags"] = (
            subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
        )
    else:
        popen_kwargs["start_new_session"] = True

    started = time.monotonic()
    try:
        proc = subprocess.Popen(argv, **popen_kwargs)
    except Exception as exc:
        return {"verified": False, "error": f"Failed to start {shell_name}: {exc}", "shell": shell_name}

    stdout_chunks: list[str] = []
    stderr_chunks: list[str] = []

    def _drain(stream, bucket: list[str]) -> None:
        if stream is None:
            return
        try:
            bucket.append(stream.read())
        except Exception:
            pass

    t_out = threading.Thread(target=_drain, args=(proc.stdout, stdout_chunks), daemon=True)
    t_err = threading.Thread(target=_drain, args=(proc.stderr, stderr_chunks), daemon=True)
    t_out.start()
    t_err.start()

    cancelled = False
    timed_out = False
    cancel_reason = ""
    from core.gateway import action_cancelled

    while proc.poll() is None:
        if action_cancelled():
            cancelled = True
            cancel_reason = "Action cancelled by Stop"
            _terminate_process_tree(proc)
            break
        try:
            KillSwitch.get_instance().guard()
        except Exception as exc:
            cancelled = True
            cancel_reason = str(exc)
            _terminate_process_tree(proc)
            break
        if (time.monotonic() - started) >= timeout:
            timed_out = True
            _terminate_process_tree(proc)
            break
        time.sleep(0.05)

    t_out.join(timeout=2.0)
    t_err.join(timeout=2.0)
    exit_code = proc.poll()
    duration_ms = round((time.monotonic() - started) * 1000.0, 1)
    stdout_text = _trim_output("".join(stdout_chunks))
    stderr_text = _trim_output("".join(stderr_chunks))

    payload: dict[str, Any] = {
        "exit_code": exit_code,
        "stdout": stdout_text,
        "stderr": stderr_text,
        "shell": shell_name,
        "cwd": str(cwd),
        "duration_ms": duration_ms,
        "timed_out": timed_out,
        "cancelled": cancelled,
    }
    if cancelled:
        payload["verified"] = False
        payload["error"] = cancel_reason or "Terminal command cancelled."
    elif timed_out:
        payload["verified"] = False
        payload["error"] = f"Terminal command timed out after {timeout:.1f}s."
    elif exit_code == 0:
        payload["verified"] = True
    else:
        payload["verified"] = False
        payload["error"] = f"Process exited with code {exit_code}."
    return payload


TOOL = {
    "name": "terminal",
    "description": "Execute a shell command explicitly requested by the user (PowerShell, CMD, or bash/sh) with workspace cwd validation, timeout, cancellation, and exit-code verification. Never use this to merely type text into a terminal window.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "command": {"type": "STRING", "description": "Shell command to execute."},
            "shell": {"type": "STRING", "description": "default | powershell | cmd | pwsh | bash | sh"},
            "cwd": {"type": "STRING", "description": "Optional working directory inside permitted workspace roots."},
            "timeout": {"type": "NUMBER", "description": "Timeout in seconds (1-120, default 30)."},
        },
        "required": ["command"],
    },
    "handler": terminal,
}
