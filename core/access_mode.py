"""Runtime access mode shared by gateway and legacy confirmation hooks."""
from __future__ import annotations

import os


def full_access_enabled() -> bool:
    """Return whether routine MAX actions may run without repeated prompts.

    Autonomous execution is enabled by default. Set ``MAX_FULL_ACCESS=0``
    (or ``false``/``no``/``off``) to restore routine confirmations. This does
    not bypass high-risk or critical approvals, prohibited actions, or the
    kill switch.
    """
    value = os.environ.get("MAX_FULL_ACCESS", "true").strip().lower()
    return value not in {"0", "false", "no", "off"}
