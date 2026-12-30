"""Backwards-compatible alias for core.conversation_orchestrator.ConversationOrchestrator."""
from __future__ import annotations

from core.conversation_orchestrator import (
    ConfirmationCallback,
    ConversationOrchestrator,
    IntentKind,
    PreambleCallback,
    build_execution_plan,
    classify_user_intent,
)

AgentLoop = ConversationOrchestrator

__all__ = [
    "AgentLoop",
    "ConfirmationCallback",
    "ConversationOrchestrator",
    "IntentKind",
    "PreambleCallback",
    "build_execution_plan",
    "classify_user_intent",
]
