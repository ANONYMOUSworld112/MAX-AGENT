from actions import reminder as reminder_module


def test_reminder_tool_accepts_relative_delay_and_reports_runtime_limit(monkeypatch, tmp_path):
    monkeypatch.setattr(reminder_module.Path, "home", lambda: tmp_path)
    monkeypatch.setattr("workers.reminder_service.register_wakeup", lambda _record: (False, "test unavailable"))
    result = reminder_module.reminder({"minutes": 5, "message": "Take a break"})

    assert "Reminder saved persistently (ID " in result
    assert "OS wake-up registration failed" in result
    assert reminder_module.TOOL["parameters"]["required"] == ["action"]


def test_reminder_tool_rejects_invalid_relative_delay():
    result = reminder_module.reminder({"minutes": -1, "message": "Check"})
    assert "Invalid reminder time" in result


def test_reminder_tool_lists_saved_rows(monkeypatch, tmp_path):
    monkeypatch.setattr(reminder_module.Path, "home", lambda: tmp_path)
    monkeypatch.setattr("workers.reminder_service.register_wakeup", lambda _record: (False, "test unavailable"))
    created = reminder_module.reminder({"action": "create", "minutes": 5, "message": "Take a break"})
    reminder_id = created.split("ID ", 1)[1].split(")", 1)[0]

    listed = reminder_module.reminder({"action": "get", "reminder_id": reminder_id})

    assert reminder_id in listed
    assert "Take a break" in listed
