"""Stable per-user OS scheduler entry point for a persisted reminder ID."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from workers.reminder_service import deliver_reminder


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        return 2
    return 0 if deliver_reminder(args[0]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
