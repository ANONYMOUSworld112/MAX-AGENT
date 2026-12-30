"""Provider metadata used by the shared computer-use router."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class ProviderBinding:
    provider_id: str | Callable[[str, dict[str, Any]], str]
    resource: str
    supports: Callable[[str, dict[str, Any]], bool]
