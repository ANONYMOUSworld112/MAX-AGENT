"""Local persistent calendar management backed by workers.calendar_worker.

Provides event creation, conflict checking, listing, updating, deletion,
free-slot discovery, and honest external Google Calendar configuration checks.
"""
from __future__ import annotations

import logging
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from workers.calendar_worker import CalendarWorker

logger = logging.getLogger("max.actions.calendar")


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def _resolve_db_path(raw: str | None) -> Path:
    default_dir = Path.home() / ".MAX"
    if not raw or not str(raw).strip():
        default_dir.mkdir(parents=True, exist_ok=True)
        return default_dir / "calendar.db"
    candidate = Path(str(raw).strip()).expanduser().resolve()
    allowed = [Path.home().resolve(), Path(tempfile.gettempdir()).resolve(), _base_dir().resolve()]
    if not any(candidate == root or candidate.is_relative_to(root) for root in allowed):
        raise ValueError(f"Calendar database path '{candidate}' is outside permitted roots.")
    candidate.parent.mkdir(parents=True, exist_ok=True)
    return candidate


def _local_tz():
    return datetime.now().astimezone().tzinfo


def _local_tz_name() -> str:
    try:
        from tzlocal import get_localzone_name
        return str(get_localzone_name())
    except Exception:
        return str(datetime.now().astimezone().tzname() or "local")


def _parse_dt(value: Any) -> datetime:
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz=_local_tz())
    text = str(value or "").strip()
    if not text:
        raise ValueError("Datetime string is required (ISO 8601, e.g. 2026-12-30T15:00).")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=_local_tz())
    return parsed.astimezone(_local_tz())


def _format_event(ev) -> dict[str, Any]:
    tz = _local_tz()
    start_dt = datetime.fromtimestamp(ev.start_time, tz=tz)
    end_dt = datetime.fromtimestamp(ev.end_time, tz=tz)
    return {
        "id": ev.id,
        "summary": ev.summary,
        "start": start_dt.isoformat(),
        "end": end_dt.isoformat(),
        "start_time": ev.start_time,
        "end_time": ev.end_time,
        "timezone": _local_tz_name(),
        "location": ev.location,
        "description": ev.description,
        "recurrence": ev.recurrence,
    }


def external_calendar_status() -> dict[str, Any]:
    cfg_dir = _base_dir() / "config"
    oauth_client = cfg_dir / "credentials.json"
    oauth_token = cfg_dir / "google_token.json"
    configured = oauth_client.exists() and oauth_token.exists()
    return {
        "provider": "google_calendar",
        "configured": configured,
        "status": "configured" if configured else "not_configured",
        "detail": (
            "Google Calendar OAuth credentials present."
            if configured
            else "Google Calendar OAuth is not configured; using local SQLite calendar (~/.MAX/calendar.db)."
        ),
    }


def calendar(
    parameters: dict[str, Any] | None = None,
    response=None,
    player=None,
    session_memory=None,
) -> dict[str, Any]:
    params = dict(parameters or {})
    op = str(params.get("action", "list")).strip().lower().replace("-", "_")

    try:
        db_path = _resolve_db_path(params.get("db_path"))
    except ValueError as exc:
        return {"verified": False, "error": str(exc)}

    ext_status = external_calendar_status()
    if op == "status":
        return {
            "verified": True,
            "local_calendar": {"db_path": str(db_path), "timezone": _local_tz_name(), "available": True},
            "external_google_calendar": ext_status,
        }

    try:
        with CalendarWorker(db_path) as worker:
            if op == "create":
                summary = str(params.get("summary") or params.get("title") or "").strip()
                if not summary:
                    return {"verified": False, "error": "Calendar create requires 'summary' or 'title'."}
                start_dt = _parse_dt(params.get("start"))
                if params.get("end") is not None:
                    end_dt = _parse_dt(params.get("end"))
                else:
                    mins = float(params.get("duration_minutes") or 30)
                    if mins <= 0:
                        return {"verified": False, "error": "duration_minutes must be positive."}
                    end_dt = start_dt + timedelta(minutes=mins)
                ev = worker.create_event(
                    summary=summary,
                    start_time=start_dt.timestamp(),
                    end_time=end_dt.timestamp(),
                    location=str(params.get("location") or ""),
                    description=str(params.get("description") or ""),
                    recurrence=str(params.get("recurrence") or ""),
                    allow_conflicts=bool(params.get("allow_conflicts", False)),
                )
                persisted = [e for e in worker.list_events() if e.id == ev.id]
                if player:
                    player.write_log(f"[Calendar] created {ev.summary} ({start_dt.strftime('%Y-%m-%d %H:%M %Z')})")
                return {
                    "verified": len(persisted) == 1,
                    "action": "create",
                    "event": _format_event(ev),
                    "external_google_calendar": ext_status,
                }

            if op == "get":
                event_id = str(params.get("event_id") or "").strip()
                if not event_id:
                    return {"verified": False, "error": "Calendar get requires 'event_id'."}
                found = [e for e in worker.list_events() if e.id == event_id]
                if not found:
                    return {"verified": False, "error": f"Calendar event '{event_id}' not found."}
                return {"verified": True, "action": "get", "event": _format_event(found[0])}

            if op == "list":
                start_ts = _parse_dt(params["start"]).timestamp() if params.get("start") is not None else None
                end_ts = _parse_dt(params["end"]).timestamp() if params.get("end") is not None else None
                events = worker.list_events(start_range=start_ts, end_range=end_ts)
                return {
                    "verified": True,
                    "action": "list",
                    "count": len(events),
                    "timezone": _local_tz_name(),
                    "events": [_format_event(e) for e in events[:50]],
                    "external_google_calendar": ext_status,
                }

            if op == "update":
                event_id = str(params.get("event_id") or "").strip()
                if not event_id:
                    return {"verified": False, "error": "Calendar update requires 'event_id'."}
                existing = [e for e in worker.list_events() if e.id == event_id]
                if not existing:
                    return {"verified": False, "error": f"Calendar event '{event_id}' not found."}
                cur = existing[0]
                start_ts = _parse_dt(params["start"]).timestamp() if params.get("start") is not None else cur.start_time
                if params.get("end") is not None:
                    end_ts = _parse_dt(params["end"]).timestamp()
                elif params.get("start") is not None:
                    end_ts = start_ts + max(60.0, cur.end_time - cur.start_time)
                else:
                    end_ts = cur.end_time
                new_summary = str(params["summary"]).strip() if params.get("summary") is not None else None
                updated = worker.update_event(
                    event_id,
                    start_ts,
                    end_ts,
                    summary=new_summary,
                    allow_conflicts=bool(params.get("allow_conflicts", False)),
                )
                if updated is None:
                    return {"verified": False, "error": f"Failed to update event '{event_id}'."}
                return {"verified": True, "action": "update", "event": _format_event(updated)}

            if op == "delete":
                event_id = str(params.get("event_id") or "").strip()
                if not event_id:
                    return {"verified": False, "error": "Calendar delete requires 'event_id'."}
                deleted = worker.delete_event(event_id)
                still_there = any(e.id == event_id for e in worker.list_events())
                return {
                    "verified": bool(deleted and not still_there),
                    "action": "delete",
                    "deleted": deleted,
                    "event_id": event_id,
                }

            if op == "check_conflicts":
                start_dt = _parse_dt(params.get("start"))
                end_dt = _parse_dt(params.get("end"))
                conflicts = worker.check_conflicts(
                    start_dt.timestamp(),
                    end_dt.timestamp(),
                    exclude_id=str(params.get("event_id") or "") or None,
                )
                return {
                    "verified": True,
                    "action": "check_conflicts",
                    "conflict_count": len(conflicts),
                    "conflicts": [_format_event(c) for c in conflicts],
                }

            if op == "free_time":
                start_dt = _parse_dt(params.get("start"))
                end_dt = _parse_dt(params.get("end"))
                mins = float(params.get("duration_minutes") or 30)
                slots = worker.find_free_time(start_dt.timestamp(), end_dt.timestamp(), slot_duration_seconds=mins * 60.0)
                tz = _local_tz()
                return {
                    "verified": True,
                    "action": "free_time",
                    "timezone": _local_tz_name(),
                    "slots": [
                        {
                            "start": datetime.fromtimestamp(s, tz=tz).isoformat(),
                            "end": datetime.fromtimestamp(e, tz=tz).isoformat(),
                        }
                        for s, e in slots
                    ],
                }

            return {
                "verified": False,
                "error": f"Unsupported calendar action '{op}'. Use create, get, list, update, delete, check_conflicts, free_time, or status.",
            }
    except Exception as exc:
        return {"verified": False, "error": str(exc)}


TOOL = {
    "name": "calendar",
    "description": "Manage local calendar events with conflict detection and timezone formatting (create, get, list, update, delete, check_conflicts, free_time, status). Reports external Google Calendar status honestly when OAuth is not configured.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "enum": ["create", "get", "list", "update", "delete", "check_conflicts", "free_time", "status"],
            },
            "event_id": {"type": "STRING", "description": "Event UUID for get, update, or delete"},
            "summary": {"type": "STRING", "description": "Event title/summary"},
            "start": {"type": "STRING", "description": "ISO 8601 start date-time (e.g. 2026-12-31T10:00)"},
            "end": {"type": "STRING", "description": "ISO 8601 end date-time"},
            "duration_minutes": {"type": "NUMBER", "description": "Duration in minutes when end is omitted (default 30)"},
            "location": {"type": "STRING", "description": "Optional event location"},
            "description": {"type": "STRING", "description": "Optional event description"},
            "recurrence": {"type": "STRING", "description": "Optional RRULE recurrence"},
            "allow_conflicts": {"type": "BOOLEAN", "description": "Allow overlapping events (default false)"},
        },
        "required": ["action"],
    },
    "handler": calendar,
}
