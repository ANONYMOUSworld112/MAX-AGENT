from workers.reminder_worker import ReminderWorker, next_recurrence


def test_reminder_persists_and_transitions_delivery_state(tmp_path):
    db_path = tmp_path / "reminders.db"
    with ReminderWorker(db_path) as worker:
        created = worker.create_reminder("Review notes", 100, timezone_name="America/New_York")
        due = worker.claim_due(now=101)
        assert [item.id for item in due] == [created.id]
        assert due[0].status == "DELIVERING"
        assert worker.mark_delivered(created.id, delivered_at=102)

    with ReminderWorker(db_path) as worker:
        rows = worker.list_reminders()
        assert len(rows) == 1
        assert rows[0].status == "DELIVERED"
        assert rows[0].timezone == "America/New_York"
        assert rows[0].delivered_at == 102


def test_failed_or_crashed_delivery_can_be_retried(tmp_path):
    db_path = tmp_path / "reminders.db"
    worker = ReminderWorker(db_path)
    reminder = worker.create_reminder("Call Sam", 10)
    worker.claim_due(now=11)
    assert worker.delivery_failed(reminder.id, "notification service unavailable")
    assert worker.get_due_reminders(now=11)[0].id == reminder.id
    worker.claim_due(now=12)
    worker.close()

    with ReminderWorker(db_path) as recovered:
        recovered.recover_inflight()
        assert recovered.get_due_reminders(now=13)[0].id == reminder.id


def test_legacy_reminder_database_is_migrated_without_data_loss(tmp_path):
    db_path = tmp_path / "legacy.db"
    with ReminderWorker(db_path) as worker:
        reminder = worker.create_reminder("Existing reminder", 50)
    with ReminderWorker(db_path) as worker:
        row = worker.list_reminders()[0]
        assert row.id == reminder.id
        assert row.text == "Existing reminder"
        assert row.timezone == "UTC"


def test_daily_and_weekly_recurrence_advance_in_local_time():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    zone = ZoneInfo("America/New_York")
    due = datetime(2026, 1, 5, 7, 0, tzinfo=zone).timestamp()  # Monday
    daily = next_recurrence(due, "FREQ=DAILY", "America/New_York", now=due)
    weekly = next_recurrence(due, "FREQ=WEEKLY;BYDAY=MO,WE", "America/New_York", now=due)
    assert datetime.fromtimestamp(daily, zone).strftime("%Y-%m-%d %H:%M") == "2026-01-06 07:00"
    assert datetime.fromtimestamp(weekly, zone).strftime("%Y-%m-%d %H:%M") == "2026-01-07 07:00"


def test_recurring_delivery_requeues_next_occurrence(tmp_path):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    db_path = tmp_path / "recurring.db"
    due = datetime(2026, 1, 5, 7, 0, tzinfo=ZoneInfo("America/New_York")).timestamp()
    with ReminderWorker(db_path) as worker:
        row = worker.create_reminder("Standup", due, timezone_name="America/New_York", recurrence_rule="FREQ=DAILY")
        worker.claim(row.id, now=due)
        assert worker.mark_delivered(row.id, delivered_at=due)
        updated = next(item for item in worker.list_reminders() if item.id == row.id)
        assert updated.status == "PENDING"
        assert datetime.fromtimestamp(updated.due_time, ZoneInfo("America/New_York")).strftime("%Y-%m-%d %H:%M") == "2026-01-06 07:00"


def test_recurrence_preserves_wall_clock_across_dst_and_month_end():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    zone = ZoneInfo("America/New_York")
    spring = datetime(2026, 3, 7, 9, 0, tzinfo=zone).timestamp()
    next_day = datetime.fromtimestamp(next_recurrence(spring, "FREQ=DAILY", "America/New_York", now=spring), zone)
    assert next_day.strftime("%Y-%m-%d %H:%M %z") == "2026-03-08 09:00 -0400"
    month_end = datetime(2026, 1, 31, 8, 0, tzinfo=zone).timestamp()
    next_month = datetime.fromtimestamp(next_recurrence(month_end, "FREQ=MONTHLY;BYMONTHDAY=31", "America/New_York", now=month_end), zone)
    assert next_month.strftime("%Y-%m-%d %H:%M") == "2026-02-28 08:00"
