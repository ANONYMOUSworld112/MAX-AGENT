"""Runtime access mode shared by gateway and legacy confirmation hooks."""
from __future__ import annotations

import os


def full_access_enabled() -> bool:
    """Return whether the user explicitly enabled prompt-free execution.

    Full access is disabled by default. Set ``MAX_FULL_ACCESS=1`` (or ``true``/
    ``yes``/``on``) before starting MAX to skip routine low- and medium-risk
    confirmations. High-risk and critical actions still require approval;
    explicit prohibitions in the policy engine remain in force.
    """
    value = os.environ.get("MAX_FULL_ACCESS", "false").strip().lower()
    return value in {"1", "true", "yes", "on"}
