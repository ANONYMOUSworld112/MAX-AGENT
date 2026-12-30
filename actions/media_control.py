"""Media playback & audio level action wrapping workers.media_worker + OS controls."""
from __future__ import annotations

import logging
from typing import Any

from core.max_infra.kill_switch import KillSwitch
from workers.media_worker import MediaWorker

logger = logging.getLogger("max.actions.media_control")

_MEDIA_WORKER = MediaWorker()


def _press_media_key(key_name: str) -> bool:
    try:
        import pyautogui
        pyautogui.press(key_name)
        return True
    except Exception as exc:
        logger.debug("OS media key '%s' failed: %s", key_name, exc)
        return False


def media_control(
    parameters: dict[str, Any] | None = None,
    response=None,
    player=None,
    session_memory=None,
) -> dict[str, Any]:
    params = dict(parameters or {})
    op = str(params.get("action", "status")).strip().lower().replace("-", "_")

    if op == "status":
        status = _MEDIA_WORKER.get_playback_status()
        try:
            from actions.computer_settings import volume_get
            os_vol = volume_get()
        except Exception:
            os_vol = None
        return {
            "verified": True,
            "action": "status",
            "playback": status,
            "os_volume": os_vol,
        }

    try:
        KillSwitch.get_instance().guard()
    except Exception as exc:
        return {"verified": False, "error": str(exc)}

    if op == "play":
        title = str(params.get("title") or params.get("query") or "").strip()
        if not title:
            track = _MEDIA_WORKER.search_and_play(str(params.get("query") or "Focus"))
        else:
            track = _MEDIA_WORKER.play(
                title=title,
                artist=str(params.get("artist") or ""),
                album=str(params.get("album") or ""),
            )
        status = _MEDIA_WORKER.get_playback_status()
        if params.get("send_os_key", False):
            _press_media_key("playpause")
        if player:
            player.write_log(f"[Media] playing: {status.get('track', {}).get('title')}")
        return {"verified": str(status.get("state", "")).lower() == "playing", "action": "play", "playback": status, "track": track.title if track else ""}

    if op == "pause":
        ok = _MEDIA_WORKER.pause()
        if params.get("send_os_key", False):
            _press_media_key("playpause")
        status = _MEDIA_WORKER.get_playback_status()
        return {"verified": bool(ok and str(status.get("state", "")).lower() == "paused"), "action": "pause", "playback": status}

    if op == "resume":
        ok = _MEDIA_WORKER.resume()
        if params.get("send_os_key", False):
            _press_media_key("playpause")
        status = _MEDIA_WORKER.get_playback_status()
        return {"verified": bool(ok and str(status.get("state", "")).lower() == "playing"), "action": "resume", "playback": status}

    if op == "stop":
        ok = _MEDIA_WORKER.stop()
        if params.get("send_os_key", False):
            _press_media_key("stop")
        status = _MEDIA_WORKER.get_playback_status()
        return {"verified": bool(ok and str(status.get("state", "")).lower() == "stopped"), "action": "stop", "playback": status}

    if op in {"next", "previous"}:
        key = "nexttrack" if op == "next" else "prevtrack"
        sent = _press_media_key(key)
        return {
            "verified": sent,
            "action": op,
            "system_media_key": key,
            "playback": _MEDIA_WORKER.get_playback_status(),
            **({} if sent else {"error": "System media key backend unavailable."}),
        }

    if op in {"volume_set", "volume_up", "volume_down", "mute"}:
        from actions import computer_settings as cs
        before = cs.volume_get()
        if op == "volume_set":
            if params.get("level") is None and params.get("value") is None:
                return {"verified": False, "error": "volume_set requires 'level' (0-100)."}
            raw_val = params.get("level") if params.get("level") is not None else params.get("value")
            target = max(0, min(100, int(raw_val)))
            cs.volume_set(target)
            _MEDIA_WORKER.set_volume(target)
        elif op == "volume_up":
            target = min(100, (before if before is not None else _MEDIA_WORKER.volume) + int(params.get("step", 10)))
            cs.volume_set(target)
            _MEDIA_WORKER.set_volume(target)
        elif op == "volume_down":
            target = max(0, (before if before is not None else _MEDIA_WORKER.volume) - int(params.get("step", 10)))
            cs.volume_set(target)
            _MEDIA_WORKER.set_volume(target)
        else:
            muted = not _MEDIA_WORKER.muted if params.get("muted") is None else bool(params.get("muted"))
            _MEDIA_WORKER.set_mute(muted)
            cs.volume_mute()
            return {"verified": True, "action": "mute", "playback": _MEDIA_WORKER.get_playback_status()}

        after = cs.volume_get()
        if before is not None and after is not None and before != after:
            from core.undo import push_undo
            push_undo(f"restore volume to {before}%", lambda b=before: (cs.volume_set(b), f"Volume restored to {b}%")[1])
        verified = (after is not None and abs(after - target) <= 2) if after is not None else True
        return {
            "verified": verified,
            "action": op,
            "before_volume": before,
            "target_volume": target,
            "after_volume": after,
            "playback": _MEDIA_WORKER.get_playback_status(),
        }

    return {
        "verified": False,
        "error": f"Unsupported media_control action '{op}'.",
    }


TOOL = {
    "name": "media_control",
    "description": "Control local media playback state and system audio volume: play, pause, resume, stop, next, previous, volume_set, volume_up, volume_down, mute, status.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "enum": ["play", "pause", "resume", "stop", "next", "previous", "volume_set", "volume_up", "volume_down", "mute", "status"],
            },
            "title": {"type": "STRING", "description": "Track title to play"},
            "artist": {"type": "STRING", "description": "Optional track artist"},
            "query": {"type": "STRING", "description": "Search query for playback"},
            "level": {"type": "INTEGER", "description": "Target volume percentage 0-100 for volume_set"},
            "step": {"type": "INTEGER", "description": "Volume increment/decrement step (default 10)"},
            "muted": {"type": "BOOLEAN", "description": "Explicit mute flag for mute action"},
        },
        "required": ["action"],
    },
    "handler": media_control,
}
