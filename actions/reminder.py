from datetime import datetime
from pathlib import Path

def reminder(
    parameters: dict,
    response=None,
    player=None,
    session_memory=None,
) -> str:
    operation = str(parameters.get("action", "create")).strip().lower()
    reminder_id = str(parameters.get("reminder_id", "")).strip()
    target_dt = None
    if operation in {"create", "reschedule"}:
        try:
            target_dt = _parse_target(parameters)
        except (TypeError, ValueError, OverflowError) as err:
            return f"Invalid reminder time: {err}"
    from workers.reminder_worker import ReminderWorker
    from workers.reminder_service import refresh_wakeup, register_wakeup, remove_wakeup
    db_dir = Path.home() / ".MAX"
    db_dir.mkdir(parents=True, exist_ok=True)
    try:
        with ReminderWorker(db_dir / "reminders.db") as rem_worker:
            if operation in {"list", "get"}:
                records = rem_worker.list_reminders(str(parameters.get("status") or "") or None)
                if operation == "get":
                    records = [item for item in records if item.id == reminder_id]
                if not records:
                    return "No matching reminders were found."
                return "\n".join(
                    f"{item.id} | {item.status} | {datetime.fromtimestamp(item.effective_due_time).astimezone().strftime('%Y-%m-%d %H:%M %Z')} | {item.text}"
                    for item in records[:100]
                )
            if operation == "snooze":
                minutes = float(parameters.get("minutes", 0))
                if not reminder_id or minutes <= 0:
                    return "Snooze requires a reminder_id and positive minutes."
                if not rem_worker.snooze(reminder_id, minutes):
                    return "That reminder could not be snoozed. Check its ID and status."
                record = next(item for item in rem_worker.list_reminders() if item.id == reminder_id)
                ok, detail = refresh_wakeup(reminder_id, rem_worker)
                return f"Reminder snoozed until {datetime.fromtimestamp(record.effective_due_time).astimezone().strftime('%Y-%m-%d %H:%M %Z')}." + ("" if ok else f" OS wake-up registration failed: {detail}")
            if operation == "reschedule":
                if not reminder_id or not rem_worker.reschedule(reminder_id, target_dt.timestamp()):
                    return "That reminder could not be rescheduled. Check its ID and status."
                ok, detail = refresh_wakeup(reminder_id, rem_worker)
                return f"Reminder moved to {target_dt.strftime('%Y-%m-%d %H:%M %Z')}." + ("" if ok else f" OS wake-up registration failed: {detail}")
            if operation in {"complete", "dismiss", "cancel"}:
                if not reminder_id:
                    return f"{operation.title()} requires a reminder_id."
                changed = (rem_worker.complete(reminder_id) if operation == "complete" else
                           rem_worker.dismiss(reminder_id) if operation == "dismiss" else rem_worker.cancel(reminder_id))
                if not changed:
                    return "That reminder could not be updated. Check its ID and status."
                remove_wakeup(reminder_id)
                label = "cancelled" if operation == "cancel" else f"{operation}d"
                return f"Reminder {label}: {reminder_id}."
            if operation != "create":
                return "Supported reminder actions are create, list, get, snooze, reschedule, complete, dismiss, and cancel."

            message = str(parameters.get("message", "")).strip()
            if not message:
                return "Please provide reminder text."
            recurrence = str(parameters.get("recurrence_rule") or "").strip() or None
            if recurrence:
                from workers.reminder_worker import next_recurrence
                next_recurrence(target_dt.timestamp(), recurrence, str(getattr(target_dt.tzinfo, "key", "UTC")), now=target_dt.timestamp() - 1)
            record = rem_worker.create_reminder(
                text=message[:500], due_time=target_dt.timestamp(),
                timezone_name=_local_timezone_name(target_dt),
                recurrence_rule=recurrence,
            )
            ok, detail = register_wakeup(record)
    except Exception as err:
        return f"Reminder operation failed: {err}"

    if player:
        player.write_log(f"[Reminder] saved {record.id} — {message[:40]}")

    friendly_time = target_dt.strftime("%A, %B %d at %I:%M %p %Z")
    if ok:
        return f"Reminder saved and OS wake-up registered (ID {record.id}) for {friendly_time}: {message[:120]}"
    return (f"Reminder saved persistently (ID {record.id}) for {friendly_time}: {message[:120]}, "
            f"but OS wake-up registration failed ({detail}); MAX must be running for delivery.")


def _parse_target(parameters: dict) -> datetime:
    from datetime import timedelta
    local_tz = datetime.now().astimezone().tzinfo
    now = datetime.now(local_tz)
    minutes = float(parameters.get("minutes") or 0)
    seconds = float(parameters.get("seconds") or 0)
    if minutes or seconds:
        if minutes < 0 or seconds < 0:
            raise ValueError("Relative reminder time must be positive")
        target = now + timedelta(seconds=minutes * 60 + seconds)
    else:
        date_str = str(parameters.get("date", "")).strip()
        time_str = str(parameters.get("time", "")).strip()
        if not date_str or not time_str:
            raise ValueError("Provide a date and time or a positive delay")
        parsed_date = now.date() if date_str.lower() == "today" else datetime.strptime(date_str, "%Y-%m-%d").date()
        target = datetime.combine(parsed_date, datetime.strptime(time_str, "%H:%M").time(), tzinfo=local_tz)
    if target <= now:
        raise ValueError("Reminder time must be in the future")
    return target


def _local_timezone_name(target: datetime) -> str:
    zone_key = getattr(target.tzinfo, "key", None)
    if zone_key:
        return zone_key
    try:
        from tzlocal import get_localzone_name
        return get_localzone_name()
    except Exception:
        return target.tzname() or "local"


# ── Tool declaration (auto-discovered by core/action_loader.py) ──────────────
TOOL = {
    "name": "reminder",
    "description": "Create and manage persistent reminders with OS delivery and recurrence. Use action create, list, get, snooze, reschedule, complete, dismiss, or cancel.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "enum": ["create", "list", "get", "snooze", "reschedule", "complete", "dismiss", "cancel"]},
            "reminder_id": {"type": "STRING", "description": "ID returned when the reminder was created"},
            "status": {"type": "STRING", "description": "Optional filter for list, such as PENDING, DELIVERED, COMPLETED, DISMISSED"},
            "date": {
                "type": "STRING",
                "description": "Optional date in YYYY-MM-DD format (or today)"
            },
            "time": {
                "type": "STRING",
                "description": "Optional time in HH:MM 24-hour format"
            },
            "message": {
                "type": "STRING",
                "description": "Reminder message text"
            },
            "minutes": {"type": "NUMBER", "description": "Optional positive delay in minutes"},
            "seconds": {"type": "NUMBER", "description": "Optional positive delay in seconds"},
            "recurrence_rule": {"type": "STRING", "description": "Optional RRULE, e.g. FREQ=DAILY;INTERVAL=1 or FREQ=WEEKLY;BYDAY=MO"}
        },
        "required": ["action"]
    },
    "handler": reminder,
}


