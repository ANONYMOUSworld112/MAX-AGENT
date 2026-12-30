import subprocess
from datetime import datetime, timedelta, timezone

from workers.reminder_service import deliver_reminder, register_wakeup
from workers.reminder_worker import ReminderWorker


def test_windows_wakeup_uses_stable_runner_and_start_when_available(monkeypatch, tmp_path):
    captured = {}

    def fake_run(command, **kwargs):
        xml_path = command[command.index("/XML") + 1]
        captured["xml"] = open(xml_path, "rb").read().decode("utf-16")
        captured["command"] = command
        return subprocess.CompletedProcess(command, 0, "created", "")

    monkeypatch.setattr("workers.reminder_service.platform.system", lambda: "Windows")
    monkeypatch.setattr("workers.reminder_service.subprocess.run", fake_run)
    with ReminderWorker(tmp_path / "reminders.db") as worker:
        reminder = worker.create_reminder("Test scheduled toast", (datetime.now() + timedelta(hours=1)).timestamp())

    success, task_name = register_wakeup(reminder)

    assert success is True
    assert reminder.id in task_name
    assert "StartWhenAvailable" in captured["xml"]
    assert "RestartOnFailure" in captured["xml"]
    assert "reminder_runner.py" in captured["xml"]
    assert reminder.id in captured["xml"]


def test_standalone_delivery_claims_and_marks_one_row(monkeypatch, tmp_path):
    due = datetime.now(timezone.utc).timestamp() - 1
    with ReminderWorker(tmp_path / "reminders.db") as worker:
        row = worker.create_reminder("Outside MAX session", due)
    monkeypatch.setattr("workers.reminder_service.platform.system", lambda: "Windows")
    monkeypatch.setattr("workers.reminder_service.remove_wakeup", lambda _id: None)
    seen = []

    assert deliver_reminder(row.id, db_path=tmp_path / "reminders.db", notifier=seen.append)
    assert seen == ["Outside MAX session"]
    with ReminderWorker(tmp_path / "reminders.db") as worker:
        assert worker.list_reminders()[0].status == "DELIVERED"
        assert deliver_reminder(row.id, db_path=tmp_path / "reminders.db", notifier=seen.append) is False


def test_linux_wakeup_writes_persistent_systemd_user_units(monkeypatch, tmp_path):
    from workers import reminder_service
    due = (datetime.now(timezone.utc) + timedelta(hours=1)).timestamp()
    with ReminderWorker(tmp_path / "reminders.db") as worker:
        reminder = worker.create_reminder("Test timer", due)
    monkeypatch.setattr(reminder_service.platform, "system", lambda: "Linux")
    monkeypatch.setattr(reminder_service.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(reminder_service.shutil, "which", lambda _name: "/usr/bin/systemctl")
    monkeypatch.setattr(reminder_service.subprocess, "run", lambda *_a, **_kw: subprocess.CompletedProcess([], 0, "", ""))

    success, _ = reminder_service.register_wakeup(reminder)
    unit_dir = tmp_path / ".config" / "systemd" / "user"
    timer = next(unit_dir.glob("*.timer")).read_text(encoding="utf-8")

    assert success
    assert "Persistent=true" in timer
    assert f"max-reminder-{reminder.id}.service" in timer
