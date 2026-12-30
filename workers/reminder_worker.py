"""
Reminder Worker (Task 10.3)
===========================

Provides persistent SQLite-backed reminders, due queries, snoozing,
and priority management integrated with the task scheduling pipeline.
"""

from __future__ import annotations

import contextlib
import logging
import sqlite3
import time
import uuid
import calendar
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

logger = logging.getLogger("max.workers.reminder")

_WEEKDAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


def next_recurrence(due_time: float, rule: str, timezone_name: str, *, now: Optional[float] = None) -> float:
    """Return the next DAILY, WEEKLY, or MONTHLY RRULE occurrence."""
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        zone = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError):
        zone = datetime.now().astimezone().tzinfo
    fields = {}
    for part in rule.upper().removeprefix("RRULE:").split(";"):
        if "=" not in part:
            raise ValueError("Invalid recurrence rule")
        key, value = part.split("=", 1)
        fields[key] = value
    freq = fields.get("FREQ")
    interval = int(fields.get("INTERVAL", "1"))
    if interval < 1 or interval > 365:
        raise ValueError("Recurrence interval must be between 1 and 365")
    local_due = datetime.fromtimestamp(due_time, zone)
    current = datetime.fromtimestamp(now if now is not None else time.time(), zone)
    candidate = local_due
    if freq == "DAILY":
        while candidate.timestamp() <= current.timestamp():
            candidate += timedelta(days=interval)
    elif freq == "WEEKLY":
        days = [_WEEKDAYS[item.strip()] for item in fields.get("BYDAY", local_due.strftime("%a").upper()[:2]).split(",")]
        for _ in range(366 * 5):
            candidate += timedelta(days=1)
            weeks = (candidate.date() - local_due.date()).days // 7
            if candidate.weekday() in days and weeks % interval == 0 and candidate.timestamp() > current.timestamp():
                break
        else:
            raise ValueError("Could not calculate weekly recurrence")
    elif freq == "MONTHLY":
        day = int(fields.get("BYMONTHDAY", str(local_due.day)))
        if not 1 <= day <= 31:
            raise ValueError("BYMONTHDAY must be between 1 and 31")
        year, month = local_due.year, local_due.month
        for _ in range(1200):
            month += interval
            year += (month - 1) // 12
            month = (month - 1) % 12 + 1
            selected_day = min(day, calendar.monthrange(year, month)[1])
            candidate = local_due.replace(year=year, month=month, day=selected_day)
            if candidate.timestamp() > current.timestamp():
                break
        else:
            raise ValueError("Could not calculate monthly recurrence")
    else:
        raise ValueError("Supported recurrence frequencies are DAILY, WEEKLY, and MONTHLY")
    return candidate.timestamp()


@dataclass
class ReminderRecord:
    id: str
    text: str
    due_time: float
    priority: str = "NORMAL"
    status: str = "PENDING"
    created_at: float = field(default_factory=time.time)
    snooze_until: Optional[float] = None
    timezone: str = "UTC"
    recurrence_rule: Optional[str] = None
    delivery_attempts: int = 0
    last_delivery_attempt: Optional[float] = None
    delivered_at: Optional[float] = None
    completed_at: Optional[float] = None
    error_details: Optional[str] = None

    @property
    def effective_due_time(self) -> float:
        return self.snooze_until if self.snooze_until is not None else self.due_time


class ReminderWorker:
    """
    Manages reminders, due time tracking, and snoozing.
    """

    def __init__(self, db_path: Optional[Union[str, Path]] = None) -> None:
        self.db_path = str(db_path) if db_path else ":memory:"
        self._shared_conn: Optional[sqlite3.Connection] = None
        if self.db_path == ":memory:":
            self._shared_conn = sqlite3.connect(":memory:")
            self._shared_conn.row_factory = sqlite3.Row
        self._init_db()

    @contextlib.contextmanager
    def _get_connection(self):
        if self._shared_conn is not None:
            try:
                yield self._shared_conn
                self._shared_conn.commit()
            except Exception:
                self._shared_conn.rollback()
                raise
            return
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA busy_timeout=30000")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def close(self) -> None:
        if self._shared_conn is not None:
            self._shared_conn.close()
            self._shared_conn = None

    def __enter__(self) -> "ReminderWorker":
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()

    def _init_db(self) -> None:
        with self._get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS reminders (
                    id TEXT PRIMARY KEY,
                    text TEXT NOT NULL,
                    due_time REAL NOT NULL,
                    priority TEXT DEFAULT 'NORMAL',
                    status TEXT DEFAULT 'PENDING',
                    created_at REAL NOT NULL,
                    snooze_until REAL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_rem_due ON reminders (status, due_time, snooze_until)")
            existing = {row[1] for row in conn.execute("PRAGMA table_info(reminders)")}
            additions = {
                "timezone": "TEXT NOT NULL DEFAULT 'UTC'",
                "recurrence_rule": "TEXT",
                "delivery_attempts": "INTEGER NOT NULL DEFAULT 0",
                "last_delivery_attempt": "REAL",
                "delivered_at": "REAL",
                "completed_at": "REAL",
                "error_details": "TEXT",
            }
            for column, declaration in additions.items():
                if column not in existing:
                    conn.execute(f"ALTER TABLE reminders ADD COLUMN {column} {declaration}")

    def recover_inflight(self) -> int:
        """Return abandoned delivery claims to pending during service startup."""
        with self._get_connection() as conn:
            cur = conn.execute("UPDATE reminders SET status='PENDING' WHERE status='DELIVERING'")
            return cur.rowcount

    def create_reminder(
        self,
        text: str,
        due_time: float,
        priority: str = "NORMAL",
        timezone_name: str = "UTC",
        recurrence_rule: Optional[str] = None,
    ) -> ReminderRecord:
        rem_id = str(uuid.uuid4())
        created_at = time.time()
        record = ReminderRecord(
            id=rem_id,
            text=text,
            due_time=due_time,
            priority=priority.upper(),
            status="PENDING",
            created_at=created_at,
            timezone=timezone_name,
            recurrence_rule=recurrence_rule,
        )

        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO reminders (id, text, due_time, priority, status, created_at, snooze_until,
                                       timezone, recurrence_rule)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (record.id, record.text, record.due_time, record.priority, record.status, record.created_at,
                 None, record.timezone, record.recurrence_rule),
            )

        logger.info("Created reminder '%s' due at %s", text, due_time)
        return record

    def get_due_reminders(self, now: Optional[float] = None) -> List[ReminderRecord]:
        t = now if now is not None else time.time()
        query = """
            SELECT *
            FROM reminders
            WHERE status IN ('PENDING', 'SNOOZED')
              AND (
                  (status = 'PENDING' AND due_time <= ?)
                  OR (status = 'SNOOZED' AND snooze_until <= ?)
              )
            ORDER BY due_time ASC
        """
        results = []
        with self._get_connection() as conn:
            cur = conn.execute(query, (t, t))
            for row in cur.fetchall():
                results.append(ReminderRecord(**dict(row)))
        return results

    def snooze(self, reminder_id: str, minutes: float, now: Optional[float] = None) -> bool:
        t = now if now is not None else time.time()
        new_due = t + (minutes * 60.0)
        with self._get_connection() as conn:
            cur = conn.execute(
                """
                UPDATE reminders
                SET status = 'SNOOZED', snooze_until = ?
                WHERE id = ?
                """,
                (new_due, reminder_id),
            )
            return cur.rowcount > 0

    def reschedule(self, reminder_id: str, due_time: float, timezone_name: Optional[str] = None) -> bool:
        with self._get_connection() as conn:
            if timezone_name:
                cur = conn.execute("UPDATE reminders SET due_time=?, snooze_until=NULL, status='PENDING', timezone=?, error_details=NULL WHERE id=? AND status NOT IN ('CANCELLED','DISMISSED','COMPLETED')", (due_time, timezone_name, reminder_id))
            else:
                cur = conn.execute("UPDATE reminders SET due_time=?, snooze_until=NULL, status='PENDING', error_details=NULL WHERE id=? AND status NOT IN ('CANCELLED','DISMISSED','COMPLETED')", (due_time, reminder_id))
            return cur.rowcount > 0

    def cancel(self, reminder_id: str) -> bool:
        with self._get_connection() as conn:
            cur = conn.execute("UPDATE reminders SET status='CANCELLED' WHERE id=? AND status NOT IN ('CANCELLED','COMPLETED','DISMISSED')", (reminder_id,))
            return cur.rowcount > 0

    def complete(self, reminder_id: str) -> bool:
        with self._get_connection() as conn:
            cur = conn.execute("UPDATE reminders SET status = 'COMPLETED', completed_at = ? WHERE id = ?", (time.time(), reminder_id))
            return cur.rowcount > 0

    def mark_delivered(self, reminder_id: str, *, delivered_at: Optional[float] = None) -> bool:
        """Record successful notification delivery without discarding history."""
        now = delivered_at if delivered_at is not None else time.time()
        with self._get_connection() as conn:
            row = conn.execute("SELECT due_time, recurrence_rule, timezone FROM reminders WHERE id=?", (reminder_id,)).fetchone()
            if row is None:
                return False
            next_due = None
            if row["recurrence_rule"]:
                next_due = next_recurrence(row["due_time"], row["recurrence_rule"], row["timezone"], now=now)
            if next_due is None:
                cur = conn.execute("UPDATE reminders SET status='DELIVERED', delivered_at=?, error_details=NULL WHERE id=? AND status IN ('PENDING','SNOOZED','DELIVERING')", (now, reminder_id))
            else:
                cur = conn.execute("UPDATE reminders SET status='PENDING', due_time=?, snooze_until=NULL, delivered_at=?, error_details=NULL WHERE id=? AND status IN ('PENDING','SNOOZED','DELIVERING')", (next_due, now, reminder_id))
            return cur.rowcount > 0

    def claim_due(self, now: Optional[float] = None) -> List[ReminderRecord]:
        """Atomically claim due rows so concurrent pollers cannot deliver twice."""
        t = now if now is not None else time.time()
        with self._get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute(
                "SELECT * FROM reminders WHERE status IN ('PENDING','SNOOZED') AND ((status='PENDING' AND due_time<=?) OR (status='SNOOZED' AND snooze_until<=?)) ORDER BY due_time",
                (t, t),
            ).fetchall()
            ids = [row["id"] for row in rows]
            if ids:
                conn.executemany("UPDATE reminders SET status='DELIVERING', delivery_attempts=delivery_attempts+1, last_delivery_attempt=? WHERE id=?", [(t, rem_id) for rem_id in ids])
            claimed = []
            for row in rows:
                values = dict(row)
                values.update(status="DELIVERING", delivery_attempts=row["delivery_attempts"] + 1, last_delivery_attempt=t)
                claimed.append(ReminderRecord(**values))
            return claimed

    def claim(self, reminder_id: str, now: Optional[float] = None) -> Optional[ReminderRecord]:
        """Atomically claim one due reminder by its stable ID."""
        t = now if now is not None else time.time()
        with self._get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM reminders WHERE id=? AND status IN ('PENDING','SNOOZED') AND ((status='PENDING' AND due_time<=?) OR (status='SNOOZED' AND snooze_until<=?))",
                (reminder_id, t, t),
            ).fetchone()
            if row is None:
                return None
            cur = conn.execute(
                "UPDATE reminders SET status='DELIVERING', delivery_attempts=delivery_attempts+1, last_delivery_attempt=? WHERE id=? AND status IN ('PENDING','SNOOZED')",
                (t, reminder_id),
            )
            if not cur.rowcount:
                return None
            values = dict(row)
            values.update(status="DELIVERING", delivery_attempts=row["delivery_attempts"] + 1, last_delivery_attempt=t)
            return ReminderRecord(**values)

    def delivery_failed(self, reminder_id: str, error: str) -> bool:
        with self._get_connection() as conn:
            cur = conn.execute("UPDATE reminders SET status='PENDING', error_details=? WHERE id=? AND status='DELIVERING'", (error[:500], reminder_id))
            return cur.rowcount > 0

    def set_error(self, reminder_id: str, error: str) -> bool:
        with self._get_connection() as conn:
            cur = conn.execute("UPDATE reminders SET error_details=? WHERE id=?", (error[:500], reminder_id))
            return cur.rowcount > 0

    def dismiss(self, reminder_id: str) -> bool:
        with self._get_connection() as conn:
            cur = conn.execute("UPDATE reminders SET status = 'DISMISSED' WHERE id = ?", (reminder_id,))
            return cur.rowcount > 0

    def list_reminders(self, status: Optional[str] = None) -> List[ReminderRecord]:
        query = "SELECT * FROM reminders"
        params: list[Any] = []
        if status:
            query += " WHERE status = ?"
            params.append(status.upper())
        query += " ORDER BY due_time ASC"

        results = []
        with self._get_connection() as conn:
            cur = conn.execute(query, params)
            for row in cur.fetchall():
                results.append(ReminderRecord(**dict(row)))
        return results
