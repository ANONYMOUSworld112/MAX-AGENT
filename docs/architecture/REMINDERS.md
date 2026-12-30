# Reminder storage and delivery

Reminder records live in `~/.MAX/reminders.db`. `ReminderWorker` uses SQLite WAL and adds new lifecycle columns with `ALTER TABLE`, preserving rows created by the earlier schema. The action writes directly to this database; it does not create a second reminder database or disposable per-reminder scripts.

The live monitor claims due records transactionally. A reminder moves to `DELIVERING` before MAX sends the event and becomes `DELIVERED` only after the live session accepts it. A delivery error returns it to `PENDING`. At monitor startup, abandoned `DELIVERING` records return to `PENDING`. Delivered, completed, and dismissed rows remain in the database.

Each saved reminder also registers a user-scoped OS wake-up. Windows uses Task Scheduler with the stable `workers/reminder_runner.py` entry point and the reminder ID. macOS uses a per-user LaunchAgent; Linux uses a systemd user timer. The runner claims the same SQLite row, sends an OS notification, and updates the same record. Recurrence supports `FREQ=DAILY`, `WEEKLY`, and `MONTHLY`, with `INTERVAL`, `BYDAY`, and `BYMONTHDAY` where applicable. A recurring row advances to the next due time after successful delivery. MAX startup re-registers pending and snoozed rows to recover jobs after restarts.

Reminder creation accepts an absolute local date and 24-hour time, or a positive delay in minutes or seconds. Each record stores the local timezone label. The action supports list, get, snooze, reschedule, complete, dismiss, cancel, and recurring schedules. Natural language is converted to the structured tool arguments by MAX; recurrence itself is validated by the worker.

Tests cover persistent records, additive schema migration, atomic claiming, recovery after a failed or interrupted delivery, recurrence calculation, and management operations. OS scheduling and native notifications require platform integration testing; live voice delivery still requires an active MAX session.
