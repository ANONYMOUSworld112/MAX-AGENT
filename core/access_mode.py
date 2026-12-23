"""Runtime access mode shared by gateway and legacy confirmation hooks."""
from __future__ import annotations

import os


def full_access_enabled() -> bool:
    """Return whether MAX should execute allowed actions without prompts.

    Full access is enabled by default. Set ``MAX_FULL_ACCESS=0`` (or ``false``/
    ``no``/``off``) before starting MAX to restore confirmation prompts.
    Explicit prohibitions in the policy engine remain in force.
    """
    value = os.environ.get("MAX_FULL_ACCESS", "true").strip().lower()
    return value not in {"0", "false", "no", "off"}
