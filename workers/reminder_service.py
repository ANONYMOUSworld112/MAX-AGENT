"""OS wake-up registration and standalone notification delivery for reminders."""
from __future__ import annotations

import os
import platform
import plistlib
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from workers.reminder_worker import ReminderRecord, ReminderWorker

WINDOWS_NS = "http://schemas.microsoft.com/windows/2004/02/mit/task"
ET.register_namespace("", WINDOWS_NS)


def _runner_path() -> Path:
    return Path(__file__).with_name("reminder_runner.py").resolve()


def _windows_xml(reminder: ReminderRecord) -> bytes:
    due = datetime.fromtimestamp(reminder.effective_due_time).astimezone()
    root = ET.Element(f"{{{WINDOWS_NS}}}Task", {"version": "1.2"})
    registration = ET.SubElement(root, f"{{{WINDOWS_NS}}}RegistrationInfo")
    ET.SubElement(registration, f"{{{WINDOWS_NS}}}Description").text = f"MAX reminder {reminder.id}"
    triggers = ET.SubElement(root, f"{{{WINDOWS_NS}}}Triggers")
    time_trigger = ET.SubElement(triggers, f"{{{WINDOWS_NS}}}TimeTrigger")
    ET.SubElement(time_trigger, f"{{{WINDOWS_NS}}}StartBoundary").text = due.isoformat(timespec="seconds")
    ET.SubElement(time_trigger, f"{{{WINDOWS_NS}}}Enabled").text = "true"
    settings = ET.SubElement(root, f"{{{WINDOWS_NS}}}Settings")
    ET.SubElement(settings, f"{{{WINDOWS_NS}}}StartWhenAvailable").text = "true"
    ET.SubElement(settings, f"{{{WINDOWS_NS}}}MultipleInstancesPolicy").text = "IgnoreNew"
    ET.SubElement(settings, f"{{{WINDOWS_NS}}}ExecutionTimeLimit").text = "PT5M"
    retry = ET.SubElement(settings, f"{{{WINDOWS_NS}}}RestartOnFailure")
    ET.SubElement(retry, f"{{{WINDOWS_NS}}}Interval").text = "PT1M"
    ET.SubElement(retry, f"{{{WINDOWS_NS}}}Count").text = "3"
    principals = ET.SubElement(root, f"{{{WINDOWS_NS}}}Principals")
    principal = ET.SubElement(principals, f"{{{WINDOWS_NS}}}Principal", {"id": "Author"})
    ET.SubElement(principal, f"{{{WINDOWS_NS}}}LogonType").text = "InteractiveToken"
    ET.SubElement(principal, f"{{{WINDOWS_NS}}}RunLevel").text = "LeastPrivilege"
    actions = ET.SubElement(root, f"{{{WINDOWS_NS}}}Actions", {"Context": "Author"})
    action = ET.SubElement(actions, f"{{{WINDOWS_NS}}}Exec")
    ET.SubElement(action, f"{{{WINDOWS_NS}}}Command").text = sys.executable
    ET.SubElement(action, f"{{{WINDOWS_NS}}}Arguments").text = f'"{_runner_path()}" "{reminder.id}"'
    ET.SubElement(action, f"{{{WINDOWS_NS}}}WorkingDirectory").text = str(_runner_path().parent.parent)
    return ET.tostring(root, encoding="utf-16", xml_declaration=True)


def register_wakeup(reminder: ReminderRecord) -> tuple[bool, str]:
    """Register the saved row with the current user's OS scheduler."""
    system = platform.system()
    if system == "Windows":
        task_name = f"MAXReminder_{reminder.id}"
        task_file = Path(tempfile.gettempdir()) / f"max-reminder-{reminder.id}.xml"
        try:
            task_file.write_bytes(_windows_xml(reminder))
            result = subprocess.run(
                ["schtasks", "/Create", "/TN", task_name, "/XML", str(task_file), "/F"],
                capture_output=True, text=True, timeout=20,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if result.returncode:
                return False, (result.stderr or result.stdout).strip()[:300]
            return True, task_name
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, str(exc)
        finally:
            task_file.unlink(missing_ok=True)

    if system == "Darwin":
        label = f"com.max.reminder.{reminder.id}"
        agent_dir = Path.home() / "Library" / "LaunchAgents"
        agent_dir.mkdir(parents=True, exist_ok=True)
        due = datetime.fromtimestamp(reminder.effective_due_time).astimezone()
        plist = {
            "Label": label,
            "ProgramArguments": [sys.executable, str(_runner_path()), reminder.id],
            "StartCalendarInterval": {"Year": due.year, "Month": due.month, "Day": due.day, "Hour": due.hour, "Minute": due.minute},
            "RunAtLoad": True,
        }
        target = agent_dir / f"{label}.plist"
        try:
            with target.open("wb") as stream:
                plistlib.dump(plist, stream)
            result = subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(target)], capture_output=True, text=True, timeout=20)
            if result.returncode and "already bootstrapped" not in result.stderr.lower():
                return False, (result.stderr or result.stdout).strip()[:300]
            return True, label
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, str(exc)

    if system == "Linux":
        if not shutil.which("systemctl"):
            return False, "systemctl is unavailable; a systemd user timer is required for background delivery"
        unit = f"max-reminder-{reminder.id}"
        unit_dir = Path.home() / ".config" / "systemd" / "user"
        unit_dir.mkdir(parents=True, exist_ok=True)
        service_path = unit_dir / f"{unit}.service"
        timer_path = unit_dir / f"{unit}.timer"
        due_utc = datetime.fromtimestamp(reminder.effective_due_time, tz=timezone.utc)
        def escape_arg(value: str) -> str:
            return value.replace("%", "%%").replace("$", "$$").replace(" ", r"\x20")
        service_path.write_text(
            "[Unit]\nDescription=MAX reminder delivery\n\n[Service]\nType=oneshot\n"
            f"WorkingDirectory={escape_arg(str(_runner_path().parent.parent))}\n"
            f"ExecStart={escape_arg(sys.executable)} {escape_arg(str(_runner_path()))} {reminder.id}\n",
            encoding="utf-8",
        )
        timer_path.write_text(
            "[Unit]\nDescription=MAX reminder timer\n\n[Timer]\n"
            f"OnCalendar={due_utc.strftime('%Y-%m-%d %H:%M:%S UTC')}\n"
            "Persistent=true\nAccuracySec=1s\n"
            f"Unit={unit}.service\n\n[Install]\nWantedBy=timers.target\n",
            encoding="utf-8",
        )
        result = subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True, text=True, timeout=20)
        if result.returncode:
            return False, (result.stderr or result.stdout).strip()[:300]
        result = subprocess.run(["systemctl", "--user", "enable", "--now", f"{unit}.timer"], capture_output=True, text=True, timeout=20)
        if result.returncode:
            return False, (result.stderr or result.stdout).strip()[:300]
        return True, unit

    return False, f"Unsupported operating system: {system}"


def remove_wakeup(reminder_id: str) -> None:
    system = platform.system()
    if system == "Windows":
        subprocess.run(["schtasks", "/Delete", "/TN", f"MAXReminder_{reminder_id}", "/F"], capture_output=True, timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    elif system == "Darwin":
        label = f"com.max.reminder.{reminder_id}"
        target = Path.home() / "Library" / "LaunchAgents" / f"{label}.plist"
        subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", str(target)], capture_output=True, timeout=10)
        target.unlink(missing_ok=True)
    elif system == "Linux" and shutil.which("systemctl"):
        unit = f"max-reminder-{reminder_id}"
        subprocess.run(["systemctl", "--user", "disable", "--now", f"{unit}.timer"], capture_output=True, timeout=10)
        unit_dir = Path.home() / ".config" / "systemd" / "user"
        (unit_dir / f"{unit}.timer").unlink(missing_ok=True)
        (unit_dir / f"{unit}.service").unlink(missing_ok=True)
        subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True, timeout=10)


def ensure_pending_wakeups(worker: ReminderWorker) -> list[tuple[str, bool, str]]:
    results = []
    for reminder in worker.list_reminders("PENDING") + worker.list_reminders("SNOOZED"):
        success, detail = register_wakeup(reminder)
        results.append((reminder.id, success, detail))
    return results


def refresh_wakeup(reminder_id: str, worker: ReminderWorker) -> tuple[bool, str]:
    reminder = next((item for item in worker.list_reminders() if item.id == reminder_id), None)
    if reminder is None or reminder.status in {"CANCELLED", "COMPLETED", "DISMISSED", "DELIVERED"}:
        remove_wakeup(reminder_id)
        return True, "removed"
    return register_wakeup(reminder)


def deliver_reminder(reminder_id: str, *, db_path: Path | None = None,
                     notifier: Callable[[str], None] | None = None) -> bool:
    """Claim and deliver one due reminder; scheduler retries are idempotent."""
    path = db_path or (Path.home() / ".MAX" / "reminders.db")
    with ReminderWorker(path) as worker:
        reminder = worker.claim(reminder_id)
        if reminder is None:
            return False
        try:
            if notifier:
                notifier(reminder.text)
            elif platform.system() == "Windows":
                from win10toast import ToastNotifier
                if not ToastNotifier().show_toast("MAX Reminder", reminder.text, duration=15, threaded=False):
                    raise RuntimeError("Windows notification did not report delivery")
            elif platform.system() == "Darwin":
                escaped = reminder.text.replace("\\", "\\\\").replace('"', '\\"')
                result = subprocess.run(["osascript", "-e", f'display notification "{escaped}" with title "MAX Reminder"'], capture_output=True, timeout=15)
                if result.returncode:
                    raise RuntimeError("macOS notification failed")
            else:
                result = subprocess.run(["notify-send", "MAX Reminder", reminder.text], capture_output=True, timeout=15)
                if result.returncode:
                    raise RuntimeError("notify-send failed")
            worker.mark_delivered(reminder.id)
            updated = next((item for item in worker.list_reminders() if item.id == reminder.id), None)
            if updated and updated.status == "PENDING":
                ok, detail = register_wakeup(updated)
                if not ok:
                    logger_msg = f"Could not register next recurring reminder: {detail}"
                    worker.set_error(reminder.id, logger_msg)
            else:
                remove_wakeup(reminder.id)
            return True
        except Exception as exc:
            worker.delivery_failed(reminder.id, str(exc))
            return False
