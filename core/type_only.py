"""Deterministic guard for explicit type-only user requests."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

_LEAD = re.compile(
    r"^\s*(?:(?:please|could you|can you|would you)\s+)*(?:(?:just|only|simply)\s+)?(?:type|write|enter|fill)\b",
    re.IGNORECASE,
)
_EXECUTE = re.compile(
    r"\b(?:(?:and|then)\s+(?:then\s+)?(?:execute|run|press\s+enter|submit|send|search|save|confirm)|"
    r"execute\s+(?:it|the command)|run\s+(?:it|the command))\b",
    re.IGNORECASE,
)
_QUOTED = re.compile(r"(?:\"([^\"]*)\"|'([^']*)'|`([^`]*)`)")
_TARGET = re.compile(r"\b(?:in|into|on|at)\s+(?:the\s+)?(.+?)\s*[.!?]*$", re.IGNORECASE)
_VERB = re.compile(
    r"^\s*(?:(?:please|could you|can you|would you)\s+)*(?:(?:just|only|simply)\s+)?(?:type|write|enter|fill)\s+",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class TypeOnlyIntent:
    active: bool = False
    payload: str | None = None
    target: str = ""
    fill_field: bool = False


def classify_type_only(text: str) -> TypeOnlyIntent:
    """Recognize explicit imperative typing while rejecting incidental 'type'."""
    source = str(text or "").strip()
    if not _LEAD.match(source):
        return TypeOnlyIntent()
    unquoted = _QUOTED.sub("", source)
    if _EXECUTE.search(unquoted):
        return TypeOnlyIntent()

    target_source = _QUOTED.sub(lambda match: " " * len(match.group(0)), source)
    target_match = _TARGET.search(target_source)
    target = target_match.group(1).strip(" \t\r\n.,?!") if target_match else ""
    is_fill = bool(re.match(r"^\s*(?:please\s+)?fill\b", source, re.IGNORECASE))
    verb_match = _VERB.match(source)
    rest = source[verb_match.end():].lstrip() if verb_match else source
    quoted = _QUOTED.match(rest)
    payload: str | None = None
    if quoted:
        payload = next((part for part in quoted.groups() if part is not None), "")
    elif is_fill:
        fill_match = re.match(r"^\s*(?:please\s+)?fill\s+(.+?)\s+with\s+(.+?)\s*[.!?]*$", source, re.IGNORECASE)
        if fill_match:
            target = fill_match.group(1).strip(" \t\r\n.,?!")
            payload = fill_match.group(2).strip()
            fill_quoted = _QUOTED.fullmatch(payload)
            if fill_quoted:
                payload = next((part for part in fill_quoted.groups() if part is not None), "")
    if payload is None:
        colon = source.find(":")
        if colon >= 0:
            payload = source[colon + 1:].strip()
            if target_match and target_match.start() > colon:
                payload = source[colon + 1:target_match.start()].strip()
        elif target_match:
            payload = source[verb_match.end():target_match.start()].strip()
        else:
            payload = rest.strip() if verb_match else None
    if payload is not None and not quoted:
        payload = payload.strip()
        if target_match is None and ":" not in source:
            payload = payload.rstrip(".!?")
    return TypeOnlyIntent(active=True, payload=payload, target=target, fill_field=is_fill)


class TypeOnlyGuard:
    """Constrains live tool calls after a user explicitly requested typing only."""

    def __init__(self) -> None:
        self.intent = TypeOnlyIntent()
        self.typed = False

    def observe_user_text(self, text: str) -> TypeOnlyIntent:
        self.intent = classify_type_only(text)
        self.typed = False
        return self.intent

    def authorize(self, tool: str, arguments: dict[str, Any]) -> tuple[bool, dict[str, Any], str]:
        args = dict(arguments)
        if not self.intent.active:
            return True, args, ""
        if self.typed:
            return False, args, "TYPE_ONLY is complete: MAX must not perform another action in this request."

        action = str(args.get("action", "")).strip().lower()
        if tool == "open_app":
            app_name = str(args.get("app_name", "")).strip()
            if app_name and self.intent.target and app_name.casefold() in self.intent.target.casefold():
                return True, args, ""
            return False, args, "TYPE_ONLY permits opening only the explicitly named destination app."

        if tool == "computer_control" and action == "focus_window":
            title = str(args.get("title", "")).strip()
            if title and self.intent.target and title.casefold() in self.intent.target.casefold():
                return True, args, ""
            return False, args, "TYPE_ONLY permits focusing only the explicitly named destination window."

        if tool == "computer_control" and action in ({"type", "smart_type"} if self.intent.fill_field else {"type"}):
            text = str(args.get("text", ""))
            if self.intent.payload is not None:
                text = self.intent.payload
            target = (str(args.get("description", "")) + " " + self.intent.target).casefold()
            terminal = any(word in target for word in ("terminal", "command prompt", "cmd", "powershell", "shell"))
            if terminal and ("\n" in text or "\r" in text):
                return False, args, "TYPE_ONLY will not send multiline text to a terminal because Enter could execute it."
            args["text"] = text
            return True, args, ""

        if tool == "browser_control" and action == "type":
            if self.intent.payload is not None:
                args["text"] = self.intent.payload
            args["clear_first"] = bool(self.intent.fill_field)
            return True, args, ""

        return False, args, "TYPE_ONLY allows only locating the requested destination and typing the requested text."

    def mark_typed(self) -> None:
        self.typed = True
